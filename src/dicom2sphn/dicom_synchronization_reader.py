"""
dicom_synchronization_reader.py:
    Part of the example dicom2sphn package.
    It contains the functions that read the cardiac and respiratory synchronization of a DICOM instance, and create the
    SPHN CardiacSynchronization and SPHN RespiratorySynchronization of the SPHN CT, MR, PET and X-ray ImagingFrame.
    See docs/Synchronization.md.
"""
import re
from functools import lru_cache

from pydicom import Dataset
from pydicom.multival import MultiValue

from .context import Context
from .data_converter import DataConverter
from .sphn_concepts.sphn_cardiac_synchronization import SPHNCardiacSynchronization
from .sphn_concepts.sphn_respiratory_synchronization import (
    SPHNRespiratorySynchronization,
)
from .sphn_concepts.sphn_synchronization import SPHNSynchronization

CARDIAC = "cardiac"
RESPIRATORY = "respiratory"

type SynchronizationValue = tuple[str, str|None, str|None]  # (kind, method member or None, signal source member or None)


# -----------------------------------------------------------------------------------------------------------------
# Create the SPHN Synchronizations
# -----------------------------------------------------------------------------------------------------------------

#
# Edwin 2026-12-13
#
def create_sphn_synchronization_list_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> list[SPHNSynchronization]|None:
    """
    Returns the SPHN CardiacSynchronization and/or SPHN RespiratorySynchronization of a DICOM instance (the same for all
    its frames), or None if no synchronization was applied.
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) of the instance
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """
    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger
    sphn_schema = context.data_store.sphn_schema

    sphn_synchronization_list: list[SPHNSynchronization] = []

    synchronization_values = get_synchronization_values_from_dicom(dataset, context, indent=indent)

    # Fallback: guess the synchronization from the Series Description (0008,103E) or Protocol Name (0018,1030) (optional, see the setting
    # guess_synchronization_from_text in the [data_processing] section of the configuration)
    if context.guess_synchronization_from_text:
        synchronization_values += get_synchronization_guess_from_series_description(dataset, synchronization_values, context, indent=indent)

    for kind, method, signal_source in synchronization_values:

        sphn_class = SPHNCardiacSynchronization if kind == CARDIAC else SPHNRespiratorySynchronization
        sphn_synchronization = sphn_class(sphn_schema=sphn_schema, has_method=method, has_signal_source=signal_source)
        sphn_synchronization_list.append(sphn_synchronization)

        logger.debug(" "*(indent+0) + f"SPHN {sphn_class.__name__[4:]}: method '{method}', signal source '{signal_source}'")

    return sphn_synchronization_list if len(sphn_synchronization_list) > 0 else None


# -----------------------------------------------------------------------------------------------------------------
# Guess the synchronization from the Series Description or Protocol Name
# -----------------------------------------------------------------------------------------------------------------

# Word boundaries: no letter or digit before / after (an underscore is a boundary, e.g. t1_vibe_fs_cor_p3_bh)
_B = r"(?<![^\W_])"
_E = r"(?![^\W_])"

_TRIGGERED = r"(?:TRIG|TRIGGER|TRIGGERED|TRIGGERING|GETRIGGERTE?|GATE|GATED|GATING)"

# The keywords (on the upper case Series Description), per guessed (kind, method, signal source).
# Not used on purpose: RT (right, radiotherapy or respiratory triggering), CINE, GATED alone (cardiac or respiratory),
# PACE, 4D (see docs/Synchronization.md).
SYNCHRONIZATION_KEYWORD_PATTERNS: dict[str, tuple[str, str|None, str|None, list[str]]] = {
    "BREATH_HOLD": (RESPIRATORY, "BreathHold", None, [
        _B + r"M?BH" + _E,                                                      # BH, MBH (multiple breath-hold)
        _B + r"(?:BREATH|BREATHE)[- ]?HOLD(?:ING)?" + _E,                       # BREATH HOLD, BREATHHOLD
        _B + r"(?:ATEMANHALT(?:E|EN|UNG)?|ATEMSTOPP)" + _E,                     # German
        _B + r"(?:APNEA|APNOEA|APNOE|APN[EÉ]E)" + _E,               # English, German, French, Italian
    ]),
    "NAVIGATOR": (RESPIRATORY, None, "Navigator", [
        _B + r"(?:NAV|NAVIGATOR|NAVIGATED|NAVIGATORS)" + _E,
    ]),
    "RESPIRATORY_TRIGGER": (RESPIRATORY, None, None, [
        _B + r"(?:RESP|RESPIRATORY|RESPIRATION)[- ]?" + _TRIGGERED + _E,        # RESP TRIG, RESPIRATORY GATED
        _B + r"(?:ATEM|ATMUNGS)[- ]?" + _TRIGGERED + _E,                        # German: ATEMGETRIGGERT, ATEMTRIGGER
    ]),
    "CARDIAC_RECONSTRUCTION_PHASE": (CARDIAC, None, "Electrocardiogram", [
        _B + r"BEST[- ]?(?:DIAST|SYST)(?:OLE|OLIC)?" + _E,                     # Siemens CT: BestDiast 70 %, BestSyst (ECG-gated)
    ]),
    "ECG_TRIGGER": (CARDIAC, None, "Electrocardiogram", [
        _B + r"(?:ECG|EKG)[- ]?" + _TRIGGERED + _E,                             # ECG GATED, EKG-TRIGGERED, EKG-GETRIGGERT
        _B + _TRIGGERED + r"[- ]?(?:ECG|EKG)" + _E,                             # GATED ECG
    ]),
}

# A Series Description with one of these words gets no breath-hold guess (a navigator or trigger is still guessed)
SYNCHRONIZATION_BREATH_HOLD_NEGATION_PATTERNS: list[str] = [
    _B + r"(?:NON|NO|W/O|WO|WITHOUT|OHNE)[- ]?(?:M?BH|BREATH[- ]?HOLD|ATEMANHALT(?:E|EN|UNG)?)" + _E,  # NON BH, NO BREATH HOLD
    _B + r"(?:FB|FREE[- ]?BREATH(?:ING)?|FREIATMUNG|FREIE ATMUNG|RESPIRATION LIBRE)" + _E,          # free breathing
]

_SYNCHRONIZATION_KEYWORD_REGEXES = {name: [re.compile(pattern) for pattern in patterns]
                                    for name, (_, _, _, patterns) in SYNCHRONIZATION_KEYWORD_PATTERNS.items()}
_SYNCHRONIZATION_BREATH_HOLD_NEGATION_REGEXES = [re.compile(pattern) for pattern in SYNCHRONIZATION_BREATH_HOLD_NEGATION_PATTERNS]


#
# Edwin 2026-12-13
#
@lru_cache(maxsize=4096)
def guess_synchronization_values_from_text(text: str) -> tuple[tuple[SynchronizationValue, ...], bool, str]:
    """
    Guesses the cardiac and respiratory synchronization from a free text (the Series Description or Protocol Name).
    Returns ((kind, method, signal source), ...) with at most one of each kind, whether the text mentions a
    synchronization at all (a keyword or a negation such as NON BH), and an explanation for the log.
    Rules:
        - A negated breath hold (NON BH, NO BREATH HOLD) or free breathing (FB, FREE BREATHING) gives no breath hold,
          and does not block a navigator or respiratory trigger.
        - The respiratory keywords are combined: e.g. 'MBH NAV' gives method BreathHold with signal source Navigator.
    Parameters:
        - text: The free text
    """
    assert isinstance(text, str)

    text_upper = " ".join(text.upper().split())
    if not text_upper:
        return (), False, "empty text"

    found = [name for name, regexes in _SYNCHRONIZATION_KEYWORD_REGEXES.items() if any(regex.search(text_upper) for regex in regexes)]

    explanation = f"found {found}" if found else "no synchronization keyword found"
    mentioned = len(found) > 0

    negation = next((match.group(0) for regex in _SYNCHRONIZATION_BREATH_HOLD_NEGATION_REGEXES
                     if (match := regex.search(text_upper)) is not None), None)
    if negation is not None:
        mentioned = True
        explanation += f", no breath hold: '{negation}'"
        found = [name for name in found if name != "BREATH_HOLD"]

    values: list[SynchronizationValue] = []
    for kind in (CARDIAC, RESPIRATORY):
        entries = [SYNCHRONIZATION_KEYWORD_PATTERNS[name] for name in found if SYNCHRONIZATION_KEYWORD_PATTERNS[name][0] == kind]
        if entries:
            method = next((entry[1] for entry in entries if entry[1] is not None), None)
            signal_source = next((entry[2] for entry in entries if entry[2] is not None), None)
            values.append((kind, method, signal_source))

    return tuple(values), mentioned, explanation


#
# Edwin 2026-12-13
#
def get_synchronization_guess_from_series_description(dataset: Dataset, dicom_values: list[SynchronizationValue],
                                                      context: Context, indent: int=0) -> list[SynchronizationValue]:
    """
    Returns the (kind, method, signal source) guessed from the Series Description (0008,103E) of a DICOM instance, or
    from its Protocol Name (0018,1030) when the Series Description does not mention any synchronization, for
    each kind (cardiac, respiratory) that DICOM does not give: not when DICOM has a synchronization of that kind, and
    not when its (enhanced) Synchronization Technique is present (also NONE: DICOM says no synchronization).
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) of the instance
        - dicom_values: The (kind, method, signal source) read from the DICOM tags
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """
    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    # The Series Description, and the Protocol Name when the Series Description does not mention any synchronization
    # (no keyword and no negation, e.g. 'CHEST-.5' of the protocol '5.12 LUNG BIOPSY -SUPINE WITH BREATH HOLD')
    guessed_values: tuple[SynchronizationValue, ...] = ()
    explanation = "no Series Description or Protocol Name"
    source = None
    for keyword in ("SeriesDescription", "ProtocolName"):
        text = dataset.get(keyword, None)
        text = str(text).strip() if text is not None else ""
        if not text:
            continue
        guessed_values, mentioned, explanation = guess_synchronization_values_from_text(text)
        source = f"{keyword} '{text}'"
        if mentioned:
            break

    if source is None:
        logger.debug(" "*(indent+0) + "No Series Description or Protocol Name to guess the synchronization from")
        return []

    known_kinds = {kind for kind, _, _ in dicom_values}
    if get_code_string_values(dataset, "CardiacSynchronizationTechnique"):
        known_kinds.add(CARDIAC)
    if get_code_string_values(dataset, "RespiratoryMotionCompensationTechnique"):
        known_kinds.add(RESPIRATORY)

    values = [value for value in guessed_values if value[0] not in known_kinds]

    logger.debug(" "*(indent+0) + f"Synchronization guessed from the {source}: "
                                  f"{values} ({explanation}" + (f", known from DICOM: {sorted(known_kinds)}" if known_kinds else "") + ")")

    return values


# -----------------------------------------------------------------------------------------------------------------
# DICOM tag reading functions
# -----------------------------------------------------------------------------------------------------------------

#
# Edwin 2026-12-13
#
def get_synchronization_values_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> list[SynchronizationValue]:
    """
    Returns the (kind, method, signal source) of the cardiac and the respiratory synchronization of a DICOM instance
    (at most one of each kind), with the SPHN value set members:
        Cardiac:
            1. Cardiac Synchronization Technique (0018,9037) and Cardiac Signal Source (0018,9085) of the Cardiac
               Synchronization module (enhanced MR, CT, PET, XA, ...): any technique other than NONE;
            2. otherwise (legacy images): Scan Options (0018,0022) CG or PPG (signal source Peripheral Pulse), or
               Trigger Source or Type (0018,1061) EKG (signal source Electrocardiogram, PET).
        Respiratory:
            1. Respiratory Motion Compensation Technique (0018,9170) and Respiratory Signal Source (0018,9171) of the
               Respiratory Synchronization module: any technique other than NONE;
            2. otherwise (legacy images): Scan Options (0018,0022) RG.
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) of the instance
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """
    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    values: list[SynchronizationValue] = []

    scan_options = get_code_string_values(dataset, "ScanOptions")
    scan_option_kinds = [DataConverter.dicom_scan_options_synchronization_dict[option] for option in scan_options
                         if option in DataConverter.dicom_scan_options_synchronization_dict]

    #
    # Cardiac
    #

    technique = get_code_string_value(dataset, "CardiacSynchronizationTechnique", context, indent=indent)

    if technique is not None:
        # Enhanced: the Cardiac Synchronization module
        if technique != "NONE":
            method = DataConverter.dicom_cardiac_synchronization_technique_dict.get(technique, None)
            if method is None:
                logger.warning(" "*(indent+0) + f"DICOM CardiacSynchronizationTechnique '{technique}' is not a known Defined Term: no method")
            signal_source = get_mapped_code_string_value(dataset, "CardiacSignalSource",
                                                         DataConverter.dicom_cardiac_signal_source_dict, context, indent=indent)
            values.append((CARDIAC, method, signal_source))
        else:
            logger.debug(" "*(indent+0) + "DICOM CardiacSynchronizationTechnique is NONE: no cardiac synchronization")
    else:
        # Legacy: Scan Options CG / PPG, Trigger Source or Type EKG
        cardiac_signal_sources = [signal_source for kind, signal_source in scan_option_kinds if kind == CARDIAC]

        trigger = get_code_string_value(dataset, "TriggerSourceOrType", context, indent=indent)
        if trigger is not None:
            trigger_signal_source = DataConverter.dicom_trigger_source_or_type_dict.get(trigger, None)
            if trigger_signal_source is not None:
                cardiac_signal_sources.append(trigger_signal_source)
            else:
                logger.debug(" "*(indent+0) + f"DICOM TriggerSourceOrType '{trigger}' is not a cardiac trigger")

        if cardiac_signal_sources:
            known = [signal_source for signal_source in cardiac_signal_sources if signal_source is not None]
            if len(set(known)) > 1:
                logger.warning(" "*(indent+0) + f"Different cardiac signal sources {sorted(set(known))} in the ScanOptions and "
                                                f"TriggerSourceOrType: using '{known[0]}'")
            values.append((CARDIAC, None, known[0] if known else None))

    #
    # Respiratory
    #

    technique = get_code_string_value(dataset, "RespiratoryMotionCompensationTechnique", context, indent=indent)

    if technique is not None:
        # Enhanced: the Respiratory Synchronization module
        if technique != "NONE":
            method = DataConverter.dicom_respiratory_synchronization_technique_dict.get(technique, None)
            if method is None:
                logger.warning(" "*(indent+0) + f"DICOM RespiratoryMotionCompensationTechnique '{technique}' is not a known Defined Term: no method")
            signal_source = get_mapped_code_string_value(dataset, "RespiratorySignalSource",
                                                         DataConverter.dicom_respiratory_signal_source_dict, context, indent=indent)
            values.append((RESPIRATORY, method, signal_source))
        else:
            logger.debug(" "*(indent+0) + "DICOM RespiratoryMotionCompensationTechnique is NONE: no respiratory synchronization")
    else:
        # Legacy: Scan Options RG
        if any(kind == RESPIRATORY for kind, _ in scan_option_kinds):
            values.append((RESPIRATORY, None, None))

    return values


#
# Edwin 2026-12-13
#
def get_code_string_values(dataset: Dataset, keyword: str) -> list[str]:
    """
    Returns the values of a DICOM Code String (CS) tag with value multiplicity 1-n (e.g. ScanOptions), in upper case,
    without empty values.
    Parameters:
        - dataset: The DICOM Dataset that contains the tag
        - keyword: The DICOM keyword
    """
    assert isinstance(dataset, Dataset)

    value = dataset.get(keyword, None)
    if value is None:
        return []

    items = list(value) if isinstance(value, (MultiValue, list, tuple)) else str(value).split("\\")

    return [str(item).strip().upper() for item in items if item is not None and str(item).strip()]


#
# Edwin 2026-12-13
#
def get_code_string_value(dataset: Dataset, keyword: str, context: Context, indent: int=0) -> str|None:
    """
    Returns the (first) value of a DICOM Code String (CS) tag in upper case, or None if not present or empty.
    Parameters:
        - dataset: The DICOM Dataset that contains the tag
        - keyword: The DICOM keyword, e.g. "CardiacSynchronizationTechnique"
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """
    values = get_code_string_values(dataset, keyword)

    if not values:
        return None

    if len(values) > 1:
        context.logger.warning(" "*(indent+0) + f"DICOM {keyword} has more than one value {values}: using '{values[0]}'")

    return values[0]


#
# Edwin 2026-12-13
#
def get_mapped_code_string_value(dataset: Dataset, keyword: str, mapping: dict[str, str], context: Context, indent: int=0) -> str|None:
    """
    Returns the SPHN value set member of a DICOM Code String tag via the mapping, or None if the tag is missing, NONE or unknown.
    Parameters:
        - dataset: The DICOM Dataset that contains the tag
        - keyword: The DICOM keyword, e.g. "CardiacSignalSource"
        - mapping: The DICOM Defined Term -> SPHN value set member dictionary
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """
    value = get_code_string_value(dataset, keyword, context, indent=indent)

    if value is None or value == "NONE":
        return None

    if value in DataConverter.dicom_signal_source_without_member_set:
        context.logger.debug(" "*(indent+0) + f"DICOM {keyword} '{value}' has no SPHN value set member: no signal source")
        return None

    member = mapping.get(value, None)
    if member is None:
        context.logger.warning(" "*(indent+0) + f"DICOM {keyword} '{value}' is not a known Defined Term: no signal source")

    return member
