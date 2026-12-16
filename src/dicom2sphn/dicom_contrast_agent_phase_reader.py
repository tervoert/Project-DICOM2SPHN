"""
dicom_contrast_agent_phase_reader.py:
    Part of the example dicom2sphn package.
    It contains the functions that read the DICOM Contrast/Bolus Usage functional group (0018,9341), and create the
    SPHN ContrastAgentContexts of the SPHN CT, MR and X-ray ImagingFrame: each context links an SPHN
    ContrastAgentAdministrationEvent to the SPHN ContrastAgentPhase (timing code and localization) of the frame.
    Optionally, the phase is guessed from the Series Description when DICOM has no phase.
    See docs/Contrast-Agent-Phase.md.
"""
import re
from functools import lru_cache
from typing import NamedTuple

from pydicom import Dataset
from pydicom.multival import MultiValue
from pydicom.sequence import Sequence

from .context import Context
from .data_converter import DataConverter
from .dicom_contrast_bolus_module_reader import (
    get_contrast_bolus_agent_number_from_dicom,
)
from .sphn_concepts.sphn_body_site import SPHNBodySite
from .sphn_concepts.sphn_code import SPHNCode
from .sphn_concepts.sphn_contrast_agent_administration_event import (
    SPHNContrastAgentAdministrationEvent,
)
from .sphn_concepts.sphn_contrast_agent_context import SPHNContrastAgentContext
from .sphn_concepts.sphn_contrast_agent_phase import SPHNContrastAgentPhase
from .tools import is_valid_string
from .value_selection import select_first_available_value

type CodeTuple = tuple[str, str, str]  # (coding system, code value, description) as used in the DataConverter dictionaries
type ContrastAgentPhaseValue = tuple[CodeTuple|None, CodeTuple|None]  # (timing code, localization body site code)


class ContrastBolusUsage(NamedTuple):
    """One item of the DICOM Contrast/Bolus Usage Sequence (0018,9341): one contrast agent used for the frame(s)"""
    agent_number: int|None          # Contrast/Bolus Agent Number (0018,9337): refers to the item of the Contrast/Bolus Agent Sequence (0018,0012)
    timing_code: CodeTuple|None     # From the Contrast/Bolus Agent Phase (0018,9344) timing terms
    localization_code: CodeTuple|None  # From the Contrast/Bolus Agent Phase (0018,9344) localization terms


TIMING = "timing"
LOCALIZATION = "localization"


# -----------------------------------------------------------------------------------------------------------------
# Create the SPHN ContrastAgentContexts of the frame
# -----------------------------------------------------------------------------------------------------------------

#
# Edwin 2026-12-14
#
def create_sphn_contrast_agent_context_list_for_frame(context: Context, indent: int=0) -> list[SPHNContrastAgentContext]|None:
    """
    Returns the SPHN ContrastAgentContexts of the current frame, or None if the frame has no contrast agent administration
    event and no contrast agent phase. Each context links an SPHN ContrastAgentAdministrationEvent of the instance to the
    SPHN ContrastAgentPhase of the frame:
        - Enhanced multi-frame (a Contrast/Bolus Usage Sequence, PerFrame else Shared): one context per item of the sequence,
          with the event of the same Contrast/Bolus Agent Number (0018,9337) and the phase of the item.
        - Otherwise (legacy, or no usage sequence): one context per event of the instance, without a phase.
        - When no phase is found in DICOM, the phase can be guessed from the Series Description (see the setting
          guess_contrast_agent_phase_from_series_description): it is then the phase of every context, or of a context
          without an event when the instance has no event.
    Parameters:
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """
    # Check
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger
    data_store = context.data_store

    events = data_store.instance_level_contrast_agent_administration_event_list or []

    usage_list: list[ContrastBolusUsage]|None = select_first_available_value((
        ("PerFrame", data_store.perframe_frame_contrast_bolus_usage_list),
        ("Shared frame", data_store.shared_frame_contrast_bolus_usage_list),
    ), "ContrastBolusUsageSequence", context, indent=indent)

    # The (event, phase value) pairs of the frame
    pairs: list[tuple[SPHNContrastAgentAdministrationEvent|None, ContrastAgentPhaseValue|None]] = []

    if usage_list:
        for usage in usage_list:
            event = next((event for number, event in events if usage.agent_number is not None and number == usage.agent_number), None)
            if event is None and usage.agent_number is not None:
                logger.debug(" "*(indent+0) + f"No SPHN ContrastAgentAdministrationEvent for the Contrast/Bolus Agent Number '{usage.agent_number}'")
            phase = (usage.timing_code, usage.localization_code) \
                if usage.timing_code is not None or usage.localization_code is not None else None
            pairs.append((event, phase))
    else:
        pairs = [(event, None) for _, event in events]

    # Fallback: guess the phase from the Series Description (optional, see the setting
    # guess_contrast_agent_phase_from_series_description in the [data_processing] section of the configuration)
    if all(phase is None for _, phase in pairs) and context.guess_contrast_agent_phase_from_series_description:
        guessed_phase = get_contrast_agent_phase_guess_from_series_description(context, indent=indent)
        if guessed_phase is not None:
            pairs = [(event, guessed_phase) for event, _ in pairs] or [(None, guessed_phase)]

    sphn_contrast_agent_context_list: list[SPHNContrastAgentContext] = []

    for event, phase in pairs:
        if event is None and phase is None:
            continue
        sphn_contrast_agent_context = SPHNContrastAgentContext(
            sphn_schema=data_store.sphn_schema,
            has_contrast_agent_administration_event=event,
            has_contrast_agent_phase=create_sphn_contrast_agent_phase(phase, context) if phase is not None else None
        )
        if sphn_contrast_agent_context not in sphn_contrast_agent_context_list:
            sphn_contrast_agent_context_list.append(sphn_contrast_agent_context)

    logger.debug(" "*(indent+0) + f"SPHN ContrastAgentContexts of the frame: '{len(sphn_contrast_agent_context_list)}' "
                                  f"(events of the instance: '{len(events)}', usage items: '{len(usage_list) if usage_list else 0}')")

    return sphn_contrast_agent_context_list or None


#
# Edwin 2026-12-13
#
def create_sphn_contrast_agent_phase(phase: ContrastAgentPhaseValue, context: Context) -> SPHNContrastAgentPhase:
    """
    Returns a new SPHN ContrastAgentPhase from the (timing code, localization code) of the DataConverter
    Parameters:
        - phase: The (timing code, localization body site code), at least one of them is not None
        - context: The Context object that holds the data_store, logger and other relevant information
    """
    # Check
    assert isinstance(phase, tuple) and len(phase) == 2 and (phase[0] is not None or phase[1] is not None)
    assert isinstance(context, Context)

    sphn_schema = context.data_store.sphn_schema
    timing_code, localization_code = phase

    def create_sphn_code(code: CodeTuple) -> SPHNCode:
        return SPHNCode(
            sphn_schema=sphn_schema,
            has_coding_system_and_version=code[0],
            has_identifier=code[1],
            has_name=code[2]
        )

    return SPHNContrastAgentPhase(
        sphn_schema=sphn_schema,
        has_timing_code=create_sphn_code(timing_code) if timing_code is not None else None,
        has_localization=SPHNBodySite(sphn_schema=sphn_schema, has_code=create_sphn_code(localization_code)) \
            if localization_code is not None else None
    )


# -----------------------------------------------------------------------------------------------------------------
# No contrast agent given in the study: no contrast agent phase
# -----------------------------------------------------------------------------------------------------------------

#
# Edwin 2026-12-13
#
def update_study_contrast_agent_given(context: Context, indent: int=0) -> None:
    """
    Sets data_store.study_contrast_agent_given to True when the current frame shows that a contrast agent was given in the study:
        - the series has an SPHN ContrastAgentAdministrationEvent (from the DICOM Contrast/Bolus module), or
        - a contrast agent phase of the frame (from DICOM or guessed) is other than only the timing PRE_CONTRAST.
    Parameters:
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """
    # Check
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    data_store = context.data_store

    if data_store.study_contrast_agent_given:
        return

    if data_store.sphn_contrast_agent_administration_event_list:
        data_store.study_contrast_agent_given = True
        context.logger.debug(" "*(indent+0) + "Contrast agent given in the study: SPHN ContrastAgentAdministrationEvent found")
        return

    pre_dose_code = DataConverter.dicom_contrast_agent_phase_dict["PRE_CONTRAST"][1][1]

    for sphn_contrast_agent_context in data_store.sphn_contrast_agent_context_list or []:
        phase = sphn_contrast_agent_context.has_contrast_agent_phase
        if phase is None:
            continue
        if phase.has_localization is not None or (phase.has_timing_code is not None and phase.has_timing_code.has_identifier != pre_dose_code):
            data_store.study_contrast_agent_given = True
            context.logger.debug(" "*(indent+0) + "Contrast agent given in the study: a contrast agent phase other than pre-contrast found")
            return


#
# Edwin 2026-12-13
#
def remove_sphn_contrast_agent_phases_if_no_contrast_agent_given(context: Context, indent: int=0) -> None:
    """
    Called after the last series of a study: when no contrast agent was given in the study (see update_study_contrast_agent_given),
    the SPHN ContrastAgentPhase is removed from the SPHN ContrastAgentContexts of all frames of the SPHN ImagingProcedure
    (e.g. a 'PRE' or 'NON-CONTRAST' phase in a study without contrast agent). A context that is then empty (no administration
    event) is removed. When only unique frames (or series) are added, the frames (or series) that became equal are then removed.
    Parameters:
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """
    # Check
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger
    data_store = context.data_store
    sphn_imaging_procedure = data_store.sphn_imaging_procedure

    if data_store.study_contrast_agent_given or sphn_imaging_procedure is None or not sphn_imaging_procedure.has_imaging_series_list:
        return

    def remove_equal(items: list) -> list:
        unique = []
        for item in items:
            if item not in unique:
                unique.append(item)
        return unique

    number_of_phases_removed = 0

    for sphn_imaging_series in sphn_imaging_procedure.has_imaging_series_list:

        if not sphn_imaging_series.has_imaging_frame_list:
            continue

        series_changed = False
        for sphn_imaging_frame in sphn_imaging_series.has_imaging_frame_list:
            sphn_contrast_agent_context_list = getattr(sphn_imaging_frame, "has_contrast_agent_context_list", None)
            if not sphn_contrast_agent_context_list:
                continue

            number_of_phases = sum(1 for item in sphn_contrast_agent_context_list if item.has_contrast_agent_phase is not None)
            if number_of_phases == 0:
                continue

            # Keep the contexts with an administration event, without their phase (a new context: an empty one is not valid)
            remaining_contexts: list[SPHNContrastAgentContext] = []
            for item in sphn_contrast_agent_context_list:
                if item.has_contrast_agent_administration_event is None:
                    continue
                remaining_context = SPHNContrastAgentContext(
                    sphn_schema=item.sphn_schema,
                    has_contrast_agent_administration_event=item.has_contrast_agent_administration_event
                )
                if remaining_context not in remaining_contexts:
                    remaining_contexts.append(remaining_context)

            sphn_imaging_frame.has_contrast_agent_context_list = remaining_contexts or None
            number_of_phases_removed += number_of_phases
            series_changed = True

        if series_changed and context.add_only_unique_sphn_imaging_frames:
            sphn_imaging_series.has_imaging_frame_list = remove_equal(sphn_imaging_series.has_imaging_frame_list)

    if number_of_phases_removed == 0:
        return

    if context.add_only_unique_sphn_imaging_series:
        sphn_imaging_procedure.has_imaging_series_list = remove_equal(sphn_imaging_procedure.has_imaging_series_list)

    logger.info(" "*(indent+0) + f"No contrast agent given in the study: removed {number_of_phases_removed} SPHN ContrastAgentPhase(s) from the frames")


# -----------------------------------------------------------------------------------------------------------------
# Fallback: guess the contrast agent phase from the Series Description
# -----------------------------------------------------------------------------------------------------------------

# Word boundaries: not preceded / followed by a letter or digit (an underscore, space, dot, slash, ... is a boundary)
_B = r"(?<![^\W_])"
_E = r"(?![^\W_])"

# Words after PRE / POST that do not refer to the contrast agent (pre-procedure, post-operative, post-therapy, ...)
_NOT_CONTRAST_AFTER_PRE_POST = r"(?![- ]?(?:PROC|OP(?![^\W_])|OPERAT|SURG|TREAT|THERAP|BIOPS|RADI|CHEMO|MONITOR|BOLUS|SCAN))"

# DICOM Contrast/Bolus Agent Phase Defined Term -> regular expressions on the upper case Series Description.
# The terms in English, German, French, Italian and Polish, and the common abbreviations found in Series Descriptions.
CONTRAST_AGENT_PHASE_KEYWORD_PATTERNS: dict[str, list[str]] = {
    # Timing
    "PRE_CONTRAST": [
        _B + r"PRE(?:[- ]?CONT(?:RAST)?|[- ]?CON|[- ]?C)?" + _NOT_CONTRAST_AFTER_PRE_POST + _E,  # PRE, PRE-CONTRAST, PRE-CONT
        _B + r"PRE(?=AX|COR|SAG|TRA)",                                          # PREAXIAL
        _B + r"C-(?![^\W_]|-)",                                                 # C- (but not C-A-P: chest-abdomen-pelvis)
        _B + r"NON[- ]?(?:CON(?:TRAST)?|ENHANCED|IV)" + _E,                     # NON-CONTRAST, NON-ENHANCED, NON IV
        _B + r"UN[- ]?ENHANCED" + _E,
        _B + r"(?:WITHOUT|W/O|WO)(?: (?:CONTRAST|CON|IV|C))?" + _E,             # WITHOUT, W/O, WO (Pre Liver WO)
        _B + r"NATIV(?:E)?" + _E,                                               # native (German: nativ)
        _B + r"OHNE (?:KM|KONTRAST(?:MITTEL)?)" + _E,                           # German
        _B + r"SANS (?:INJECTION|INJ|CONTRASTE|PRODUIT DE CONTRASTE)" + _E,     # French
        _B + r"SENZA (?:MDC|CONTRASTO|MEZZO DI CONTRASTO)" + _E,                # Italian
        _B + r"(?:PRZED KONTRASTEM|BEZ KONTRASTU)" + _E,                        # Polish
    ],
    "POST_CONTRAST": [
        _B + r"POST(?:[- ]?CONT(?:RAST)?|[- ]?CON|[- ]?C|[- ]?GAD|[- ]?GD)?" + _NOT_CONTRAST_AFTER_PRE_POST + _E,  # POST, POST-CONTRAST
        _B + r"POST(?=AX|COR|SAG|TRA)",                                         # POSTAXIAL
        r"\+ ?C" + _E,                                                          # +C, Left+C
        _B + r"C ?\+",                                                          # C+, C+3D
        _B + r"I ?\+",                                                          # I+ (iodine)
        _B + r"\+? ?(?:GD|GAD|GADO|GADOLINIUM)" + _E,                           # GAD, Gd
        _B + r"CE" + _E,                                                        # CE: contrast enhanced
        _B + r"(?<!UN)(?<!UN-)(?<!NON)(?<!NON-)(?<!NON )ENHANCED" + _E,         # (contrast) enhanced, not unenhanced
        _B + r"(?:WITH|W/) ?(?:CONTRAST|CON|IV|C)" + _E,                        # WITH CONTRAST, W/ CONTRAST, W/C
        r"^WITH$",                                                              # Series Description "WITH"
        _B + r"(?<!OHNE )(?:MIT )?KM" + _E,                                     # German: (mit) KM (Kontrastmittel)
        _B + r"AVEC (?:INJECTION|INJ|CONTRASTE|PRODUIT DE CONTRASTE)" + _E,     # French
        _B + r"(?:CON|DOPO) (?:MDC|CONTRASTO|MEZZO DI CONTRASTO)" + _E,         # Italian
        _B + r"PO KONTRA[SŚ]CIE" + _E,                                          # Polish
    ],
    "IMMEDIATE": [
        _B + r"(?:IMMEDIATE|IMMEDIAT|IMMEDIATO|SOFORT)" + _E,
    ],
    "DYNAMIC": [
        _B + r"(?:DYNAMIC|DYNAMICS|DYNAMISCH(?:E|ER|EN)?|DYNAMIQUE|DINAMIC[OA]|DYN)" + _E,
        _B + r"(?:DCE|DSC|PERFUSION|PERF)" + _E,                                # dynamic contrast enhanced / susceptibility contrast, perfusion
        _B + r"MULTI[- ]?PHASE",                                                # MultiPhase, multiPhase384
        _B + r"(?:TEST|TIMING) ?BOLUS" + _E,
    ],
    "STEADY_STATE": [
        _B + r"STEADY[- ]?STATE(?! FREE)" + _E,                                 # not: steady state free precession (SSFP)
        _B + r"(?:EQUILIBRIUM|GLEICHGEWICHT(?:SPHASE)?)" + _E,
    ],
    "DELAYED": [
        _B + r"(?:DELAY|DELAYS|DELAYED)" + _E,
        _B + r"LATE(?![- ]?ART)" + _E,                                          # LATE, but not LATE ARTERIAL
        _B + r"(?:SP[ÄA]T|SPAET)(?:PHASE)?" + _E,                               # German
        r"P(?:O|Ó)(?:Z|Ź)N(?:E|A)" + _E,                                        # Polish (MiednicaPOZNE)
        _B + r"(?:TARDIF|TARDIVE|TARDIVO|TARDIVA)" + _E,                        # French, Italian
        _B + r"EXCRET(?:ION|ORY|ORA|ORISCH(?:E|EN)?)?" + _E,                    # excretory (urographic) phase
        _B + r"UROGRA(?:M|PHIC|PHY|FIE|PHIE)" + _E,
        _B + r"(?:WASH[- ]?OUT|HEPATOBILIARY|HBP)" + _E,
    ],
    # Localization
    "ARTERIAL": [
        _B + r"ART(?:ERIAL|ERIELL(?:E|ER|EN)?|ERIEL(?:LE)?|ERIOS[OA]|ERIALE)?(?:\.|" + _E + r")",  # ARTERIAL, art. phase
        _B + r"CTA" + _E,                                                       # CT angiography
    ],
    "CAPILLARY": [
        _B + r"(?:CAPILLARY|CAPILLARIES|KAPILL[ÄA]R(?:E|PHASE)?|CAPILLAIRE|CAPILLARE)" + _E,
        _B + r"(?:PARENCHYMAL|PARENCHYMATOUS|NEPHROGRAPHIC)" + _E,              # parenchymal / nephrographic phase
    ],
    "VENOUS": [
        _B + r"(?:VENOUS|VEN[ÖO]S(?:E|EN)?|VENOES(?:E|EN)?|VENEUX|VEINEUX|VENEUSE|VENOS[OA]|VEN\.?)" + _E,
        _B + r"VEN(?:OGRAM|OGRAPHY|OGRAFIE|OGRAPHIE)" + _E,
        _B + r"(?:CTV|MRV)" + _E,
    ],
    "PORTAL_VENOUS": [
        _B + r"PORT(?:AL|O)(?:[- ]?VEN(?:OUS|[ÖO]S(?:E|EN)?|OES(?:E|EN)?|EUX|OS[OA]))?" + _E,  # PORTAL, PORTAL VENOUS, PORTOVENOUS
        _B + r"P\. ?VEN(?:OUS)?" + _E,                                          # P.Venous
        _B + r"(?:PV|PVP)" + _E,
    ],
}

# A Series Description with one of these words gets no guess: no contrast phase (time-of-flight angiography),
# or a CT for the attenuation correction or fusion of a PET (where e.g. DELAY is the PET time point)
CONTRAST_AGENT_PHASE_EXCLUDE_PATTERNS: list[str] = [
    _B + r"(?:TOF|TIME[- ]OF[- ]FLIGHT|CTAC|FUSION|PET|ATTENUATION|AC FOR PET)" + _E,
]

_CONTRAST_AGENT_PHASE_KEYWORD_REGEXES = {term: [re.compile(pattern) for pattern in patterns]
                                         for term, patterns in CONTRAST_AGENT_PHASE_KEYWORD_PATTERNS.items()}
_CONTRAST_AGENT_PHASE_EXCLUDE_REGEXES = [re.compile(pattern) for pattern in CONTRAST_AGENT_PHASE_EXCLUDE_PATTERNS]

_SPECIFIC_TIMING_TERMS = ("IMMEDIATE", "DYNAMIC", "STEADY_STATE", "DELAYED")


#
# Edwin 2026-12-13
#
@lru_cache(maxsize=4096)
def guess_contrast_agent_phase_terms_from_text(text: str) -> tuple[str|None, str|None, str]:
    """
    Guesses the DICOM Contrast/Bolus Agent Phase Defined Terms from a free text (the Series Description).
    Returns (timing term or None, localization term or None, explanation for the log).
    Rules:
        - A text with an exclusion word (TOF, CTAC, FUSION, PET, ...) gets no guess.
        - PRE_CONTRAST together with any other phase (e.g. a subtraction POST-PRE) is ambiguous: no guess.
        - POST_CONTRAST is dropped when a more specific timing (IMMEDIATE, DYNAMIC, STEADY_STATE, DELAYED) is found.
        - VENOUS is dropped when PORTAL_VENOUS is found.
        - Two remaining timing terms (or two localization terms) are ambiguous: that part is not guessed.
        - text: The free text
    """
    assert isinstance(text, str)

    text_upper = " ".join(text.upper().split())
    if not text_upper:
        return None, None, "empty text"

    for regex in _CONTRAST_AGENT_PHASE_EXCLUDE_REGEXES:
        match = regex.search(text_upper)
        if match is not None:
            return None, None, f"excluded by '{match.group(0)}'"

    found = [term for term, regexes in _CONTRAST_AGENT_PHASE_KEYWORD_REGEXES.items() if any(regex.search(text_upper) for regex in regexes)]

    if not found:
        return None, None, "no contrast phase keyword found"

    timing_terms = [term for term in found if DataConverter.dicom_contrast_agent_phase_dict[term][0] == TIMING]
    localization_terms = [term for term in found if DataConverter.dicom_contrast_agent_phase_dict[term][0] == LOCALIZATION]

    if "PRE_CONTRAST" in timing_terms and len(found) > 1:
        return None, None, f"ambiguous: {found}"

    if "POST_CONTRAST" in timing_terms and any(term in timing_terms for term in _SPECIFIC_TIMING_TERMS):
        timing_terms.remove("POST_CONTRAST")

    if "PORTAL_VENOUS" in localization_terms and "VENOUS" in localization_terms:
        localization_terms.remove("VENOUS")

    explanation = f"found {found}"

    timing_term = timing_terms[0] if len(timing_terms) == 1 else None
    if len(timing_terms) > 1:
        explanation += f", ambiguous timing {timing_terms}"

    localization_term = localization_terms[0] if len(localization_terms) == 1 else None
    if len(localization_terms) > 1:
        explanation += f", ambiguous localization {localization_terms}"

    return timing_term, localization_term, explanation


#
# Edwin 2026-12-13
#
def get_contrast_agent_phase_guess_from_series_description(context: Context, indent: int=0) -> ContrastAgentPhaseValue|None:
    """
    Returns the (timing code, localization code) guessed from the Series Description of the current SPHN ImagingSeries,
    or None if no phase can be guessed.
    Parameters:
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """
    # Check
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger
    data_store = context.data_store

    series_description = data_store.sphn_imaging_series.has_description if data_store.sphn_imaging_series is not None else None

    if series_description is None or not is_valid_string(series_description):
        logger.debug(" "*(indent+0) + "No Series Description to guess the contrast agent phase from")
        return None

    timing_term, localization_term, explanation = guess_contrast_agent_phase_terms_from_text(series_description)

    logger.debug(" "*(indent+0) + f"Contrast agent phase guessed from the Series Description '{series_description}': "
                                  f"timing '{timing_term}', localization '{localization_term}' ({explanation})")

    if timing_term is None and localization_term is None:
        return None

    return (
        DataConverter.dicom_contrast_agent_phase_dict[timing_term][1] if timing_term is not None else None,
        DataConverter.dicom_contrast_agent_phase_dict[localization_term][1] if localization_term is not None else None
    )


# -----------------------------------------------------------------------------------------------------------------
# DICOM tag reading functions
# -----------------------------------------------------------------------------------------------------------------

#
# Edwin 2026-12-13
#
def get_contrast_bolus_usage_list_from_dicom(
        functional_group_item: Dataset,
        level: str,
        context: Context,
        indent: int=0
    ) -> list[ContrastBolusUsage]|None:
    """
    Returns the items of the DICOM Contrast/Bolus Usage Sequence of a Shared or PerFrame functional group item, one per
    contrast agent: (Contrast/Bolus Agent Number, timing code, localization code), or None if the sequence is not present
    or has no item with an agent number or a known Contrast/Bolus Agent Phase.
    The timing terms (PRE_CONTRAST, POST_CONTRAST, IMMEDIATE, DYNAMIC, STEADY_STATE, DELAYED) give the timing code, the
    localization terms (ARTERIAL, CAPILLARY, VENOUS, PORTAL_VENOUS) the localization. The phase has one value (VM 1); if an
    item gives more timing (or localization) terms, the first one is used, with a warning.
    Parameters:
        - functional_group_item: An item of the SharedFunctionalGroupsSequence or PerFrameFunctionalGroupsSequence
        - level: The level of the values (used for logging), e.g. "PerFrame" or "Shared frame"
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0018,9341)
    # Keyword:              ContrastBolusUsageSequence
    # Value Representation: Sequence (SQ)
    # Type:	                Required (1) in the Contrast/Bolus Usage macro, one or more items (one per contrast agent)

    # Tag:                  (0018,9337)
    # Keyword:              ContrastBolusAgentNumber
    # Value Representation: Unsigned Short (US)
    # Value Multiplicity:   1
    # Type:	                Required (1): refers to the item of the Contrast/Bolus Agent Sequence (0018,0012) with the same number

    # Tag:                  (0018,9344)
    # Keyword:              ContrastBolusAgentPhase
    # Value Representation: Code String (CS)
    # Value Multiplicity:   1
    # Type:	                Required if the agent is administered intravenously (2C), may be present otherwise
    # Defined Terms:        PRE_CONTRAST, POST_CONTRAST, IMMEDIATE, DYNAMIC, STEADY_STATE, DELAYED,
    #                       ARTERIAL, CAPILLARY, VENOUS, PORTAL_VENOUS

    # Location:
    #   [Shared|PerFrame]FunctionalGroupsSequence > ContrastBolusUsageSequence > ContrastBolusAgentNumber (0018,9337)
    #                                                                          > ContrastBolusAgentPhase (0018,9344)
    # See https://dicom.nema.org/medical/dicom/current/output/chtml/part03/sect_C.7.6.16.2.html#sect_C.7.6.16.2.12

    # Check
    assert isinstance(functional_group_item, Dataset)
    assert is_valid_string(level)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    usage_sequence = functional_group_item.get("ContrastBolusUsageSequence", None)
    if usage_sequence is None:
        logger.debug(" "*(indent+0) + f"DICOM {level} ContrastBolusUsageSequence tag was not found or empty")
        return None

    if not isinstance(usage_sequence, Sequence):
        logger.warning(" "*(indent+0) + f"DICOM {level} ContrastBolusUsageSequence tag has an unknown format")
        return None

    usage_list: list[ContrastBolusUsage] = []

    for usage_item in usage_sequence:

        if not isinstance(usage_item, Dataset):
            logger.warning(" "*(indent+0) + f"DICOM {level} ContrastBolusUsageSequence item has an unknown format")
            continue

        agent_number = get_contrast_bolus_agent_number_from_dicom(usage_item, context, indent=indent)

        found: dict[str, list[tuple[str, CodeTuple]]] = {TIMING: [], LOCALIZATION: []}

        value = usage_item.get("ContrastBolusAgentPhase", None)
        if value is None:
            logger.debug(" "*(indent+0) + f"DICOM {level} ContrastBolusAgentPhase tag was not found or empty (agent number '{agent_number}')")

        # VM 1, but accept more values
        terms = [] if value is None else list(value) if isinstance(value, MultiValue) else [value]

        for term in terms:
            term_str = str(term).strip().upper()
            if not term_str:
                continue

            kind_code = DataConverter.dicom_contrast_agent_phase_dict.get(term_str, None)
            if kind_code is None:
                logger.warning(" "*(indent+0) + f"DICOM {level} ContrastBolusAgentPhase '{term_str}' is not a known Defined Term, it is not used")
                continue

            kind, code = kind_code
            if all(code != found_code for _, found_code in found[kind]):
                found[kind].append((term_str, code))

        for kind in (TIMING, LOCALIZATION):
            if len(found[kind]) > 1:
                logger.warning(" "*(indent+0) + f"DICOM {level} ContrastBolusAgentPhase of agent number '{agent_number}' has different {kind} phases "
                                                f"{[term for term, _ in found[kind]]}: using '{found[kind][0][0]}'")

        usage = ContrastBolusUsage(
            agent_number=agent_number,
            timing_code=found[TIMING][0][1] if found[TIMING] else None,
            localization_code=found[LOCALIZATION][0][1] if found[LOCALIZATION] else None,
        )

        if usage.agent_number is None and usage.timing_code is None and usage.localization_code is None:
            continue

        logger.debug(" "*(indent+0) + f"{level} contrast bolus usage: agent number '{usage.agent_number}', "
                                      f"timing '{usage.timing_code}', localization '{usage.localization_code}'")
        usage_list.append(usage)

    return usage_list or None

