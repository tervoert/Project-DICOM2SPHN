"""
dicom_intent_reader.py:
    Part of the example dicom2sphn package.
    It contains the functions for reading the DICOM metadata for the SPHN Intent of the SPHN ImagingProcedure:
    the Reason For Performed Procedure Code Sequence, and the Reason for the Requested Procedure and
    Reason for Requested Procedure Code Sequence of the Request Attributes Sequence.
    See docs/Intent.md.
"""

import re

from pydicom import Dataset

from .context import Context
from .data_converter import DataConverter
from .dicom_code_sequence_tags_reader import (
    get_code_meaning_from_dicom,
    get_code_value_from_dicom,
    get_coding_scheme_designator_from_dicom,
)
from .sphn_concepts.sphn_code import SPHNCode
from .sphn_concepts.sphn_intent import SPHNIntent
from .tools import (
    get_lookup_coding_scheme_designator,
    is_valid_string,
)

type CodeTuple = tuple[str, str, str]  # (coding scheme designator, code value, description) as used in the DataConverter dictionaries
type IntentCandidate = tuple[int, CodeTuple, str]  # (source rank, SNOMED CT intent code, source description)


# SNOMED CT 363675004 | Intents (nature of procedure values) (qualifier value) |: the SPHN Intent code must be a descendant
SNOMED_CT_INTENTS_CODE = "363675004"

# The descendants of SNOMED CT 363675004 (SNOMED CT CH release 2025-12-07) with their parents within the intents,
# used to check the codes and to find the more specific code when no SNOMED CT terminology is configured
SNOMED_CT_INTENT_CODES: dict[str, tuple[str, tuple[str, ...]]] = {
    "261004008":  ("Diagnostic intent",                            (SNOMED_CT_INTENTS_CODE,)),
    "373825000":  ("Staging - procedure intent",                   ("261004008",)),
    "262202000":  ("Therapeutic intent",                           (SNOMED_CT_INTENTS_CODE,)),
    "1279505009": ("Combined diagnostic and therapeutic intent",   ("262202000", "261004008")),
    "421974008":  ("Adjunct - intent",                             ("262202000",)),
    "373846009":  ("Adjuvant - intent",                            ("262202000",)),
    "373808002":  ("Curative - procedure intent",                  ("262202000",)),
    "1290527003": ("Life-sustaining intent",                       ("262202000",)),
    "373847000":  ("Neoadjuvant intent",                           ("262202000",)),
    "399707004":  ("Supportive - procedure intent",                ("262202000",)),
    "360271000":  ("Prophylaxis - procedure intent",               ("262202000", "129428001")),
    "129428001":  ("Preventive - procedure intent",                (SNOMED_CT_INTENTS_CODE,)),
    "360156006":  ("Screening - procedure intent",                 (SNOMED_CT_INTENTS_CODE,)),
    "429892002":  ("Guidance intent",                              (SNOMED_CT_INTENTS_CODE,)),
    "363676003":  ("Palliative - procedure intent",                (SNOMED_CT_INTENTS_CODE,)),
    "447295008":  ("Forensic intent",                              (SNOMED_CT_INTENTS_CODE,)),
}

DIAGNOSTIC_INTENT_CODE = "261004008"
THERAPEUTIC_INTENT_CODE = "262202000"
GUIDANCE_INTENT_CODE = "429892002"
COMBINED_DIAGNOSTIC_AND_THERAPEUTIC_INTENT_CODE = "1279505009"

# The sources of the intent, in the order of preference (the lowest rank is preferred when the intents differ)
SOURCE_RANK_PERFORMED_CODE = 0          # Reason For Performed Procedure Code Sequence (0040,1012)
SOURCE_RANK_REQUESTED_CODE = 1          # Request Attributes Sequence (0040,0275) > Reason for Requested Procedure Code Sequence (0040,100A)
SOURCE_RANK_REQUESTED_TEXT = 2          # Request Attributes Sequence (0040,0275) > Reason for the Requested Procedure (0040,1002)
SOURCE_RANK_PROCEDURE_CODE_MEANING = 3  # The Code Meanings of the procedure and protocol code sequences
SOURCE_RANK_PROCEDURE_DESCRIPTION = 4   # Study Description, Performed Procedure Step Description, Requested Procedure Description

# A word boundary that also works for words with "/" or "." (e.g. "R/O", "V.a."): no letter or digit before or after
_WORD_START = r"(?<![^\W_])"
_WORD_END = r"(?![^\W_])"

# The keywords (regular expressions, matched on the upper case text) and the SNOMED CT intent code they indicate.
# English, German (with the adjective endings), French and Italian. "THERAPY" and "TREATMENT" are not used: e.g. "post-therapy follow-up" or
# "treatment response" are diagnostic imaging.
INTENT_KEYWORD_PATTERNS: tuple[tuple[str, str], ...] = (
    # Diagnostic intent: the words, and the diagnostic questions ("rule out", "suspected", ...)
    ("261004008", r"DIAGNOS(?:TIC|TICS|IS|TIK|TISCH(?:E|EN|ER|ES)?|TIQUE|TICO|TICA)"),
    ("261004008", r"R/O|RULE OUT|RULED OUT|RULING OUT"),
    ("261004008", r"EXCLUDE|EXCLUDED|EXCLUSION|AUSSCHLUSS|EXCLURE|ESCLUDERE|ESCLUSIONE"),
    ("261004008", r"SUSPECTED|SUSPICION|SUSP\.|V\. ?A\.|VERDACHT|SOSPETTO|SOSPETTA"),
    ("261004008", r"DD"),
    # Staging (a diagnostic intent)
    ("373825000", r"STAGING"),
    # Therapeutic intent
    ("262202000", r"THERAPEUTIC|THERAPEUTISCH(?:E|EN|ER|ES)?|TH[EÉ]RAPEUTIQUE|TERAPEUTICO|TERAPEUTICA"),
    # Guidance intent (e.g. "CT-guided biopsy")
    ("429892002", r"GUIDANCE|GUIDED|GESTEUERT(?:E|EN|ER|ES)?|GUIDAGE|GUIDATO|GUIDATA"),
    # Guidance intent: the imaging of a biopsy (e.g. "CT BIOPSY LUNG"), but not after a biopsy (e.g. "post-biopsy follow-up")
    ("429892002", r"(?<!POST-)(?<!POST )(?<!NACH )(?<!APR[EÈ]S )BIOPS(?:Y|IES|IE|IEN|IA)"),
    # Screening intent
    ("360156006", r"SCREENING|D[EÉ]PISTAGE"),
    # Preventive intent
    ("129428001", (
        r"PREVENTIVE|PREVENTION|PR[AÄ]VENTIV(?:E|EN|ER|ES)?|PR[EÉ]VENTIF|PR[EÉ]VENTIVE|PREVENTIVO|PREVENTIVA|"
        r"PROPHYLACTIC|PROPHYLAKTISCH(?:E|EN|ER|ES)?|PROPHYLACTIQUE|PROFILATTICO|PROFILATTICA"
    )),
)

_INTENT_KEYWORD_REGEXES: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (code_value, re.compile(_WORD_START + "(?:" + pattern + ")" + _WORD_END)) for code_value, pattern in INTENT_KEYWORD_PATTERNS
)

# A "?" before a word (e.g. "?PE", "? appendicitis", "(?PE)") or at the end of the text (e.g. "Pneumonia?"): a diagnostic question
_QUESTION_MARK_BEFORE_WORD_REGEX = re.compile(r"(?<![^\W_])\?+ ?(?=[^\W\d_])")
_QUESTION_MARK_AT_END_REGEX = re.compile(r"[^\W_]\s*\?+\s*$")
# A "?" between two letters (e.g. "Th?rax"): the text has characters that could not be decoded, the "?" is not used
_QUESTION_MARK_IN_WORD_REGEX = re.compile(r"[^\W\d_]\?+[^\W\d_]")


# -----------------------------------------------------------------------------------------------------------------
# Create SPHN objects from DICOM data
# -----------------------------------------------------------------------------------------------------------------


#
# Edwin 2026-12-13
#
def create_sphn_intent_for_procedure(context: Context, indent: int=0) -> SPHNIntent|None:
    """
    Returns the SPHN Intent of the current imaging study (SPHN ImagingProcedure), or None if no intent was found,
        selected from the intent candidates collected from all instances of the study (DataStore.intent_candidate_list)
        with select_intent_code().
    Parameters:
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger
    data_store = context.data_store

    intent_code = select_intent_code(data_store.intent_candidate_list or [], context, indent=indent)

    if intent_code is None:
        logger.debug(" "*(indent+0) + "SPHN ImagingProcedure has_intent not defined")
        return None

    sphn_intent = SPHNIntent(
        sphn_schema=data_store.sphn_schema,
        has_code=SPHNCode(
            sphn_schema=data_store.sphn_schema,
            has_coding_system_and_version=intent_code[0],
            has_identifier=intent_code[1],
            has_name=intent_code[2]
        )
    )
    logger.debug(" "*(indent+0) + f"Added SPHN ImagingProcedure has_intent: '{intent_code}'")

    return sphn_intent


#
# Edwin 2026-12-13
#
def select_intent_code(intent_candidate_list: list[IntentCandidate], context: Context, indent: int=0) -> CodeTuple|None:
    """
    Returns the one SNOMED CT intent code that best matches the intent candidates, or None if there are none:
        1. A diagnostic and a therapeutic intent: 1279505009 | Combined diagnostic and therapeutic intent |
        2. An intent and a more specific intent (descendant, e.g. Staging under Diagnostic): the more specific intent
        3. A guidance intent and a diagnostic intent (e.g. Diagnostic, Staging, but not the combined intent): the guidance intent
        4. Other different intents: the intent of the preferred source (performed code, requested code, requested text),
           and the first one found; the other intents are logged as a warning
    Parameters:
        - intent_candidate_list: The intent candidates (source rank, SNOMED CT intent code, source description)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert isinstance(intent_candidate_list, list)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    if len(intent_candidate_list) == 0:
        return None

    # The best (lowest) source rank per code, in the order found
    best_rank: dict[str, int] = {}
    code_dict: dict[str, CodeTuple] = {}
    for rank, code, _ in intent_candidate_list:
        if code[1] not in best_rank or rank < best_rank[code[1]]:
            best_rank[code[1]] = rank
        code_dict.setdefault(code[1], code)

    code_values = list(code_dict.keys())

    # 1. Diagnostic and therapeutic: combined
    has_diagnostic = any(is_intent_descendant_of(code_value, DIAGNOSTIC_INTENT_CODE, context) for code_value in code_values)
    has_therapeutic = any(is_intent_descendant_of(code_value, THERAPEUTIC_INTENT_CODE, context) for code_value in code_values)
    if has_diagnostic and has_therapeutic and COMBINED_DIAGNOSTIC_AND_THERAPEUTIC_INTENT_CODE not in code_values:
        # The best source rank of the diagnostic and therapeutic intents
        combined_rank = min(best_rank[code_value] for code_value in code_values
                            if is_intent_descendant_of(code_value, DIAGNOSTIC_INTENT_CODE, context)
                            or is_intent_descendant_of(code_value, THERAPEUTIC_INTENT_CODE, context))
        code_values = [COMBINED_DIAGNOSTIC_AND_THERAPEUTIC_INTENT_CODE] + code_values
        best_rank[COMBINED_DIAGNOSTIC_AND_THERAPEUTIC_INTENT_CODE] = combined_rank
        code_dict[COMBINED_DIAGNOSTIC_AND_THERAPEUTIC_INTENT_CODE] = get_intent_code_tuple(COMBINED_DIAGNOSTIC_AND_THERAPEUTIC_INTENT_CODE, context)
        logger.debug(" "*(indent+0) + f"Diagnostic and therapeutic intents found: {code_values[1:]}, using the combined intent")

    # 2. Keep the most specific intents: remove the intents that have a more specific intent (descendant) in the list
    specific_code_values = [code_value for code_value in code_values
                            if not any(other != code_value and is_intent_descendant_of(other, code_value, context) for other in code_values)]

    # 3. Guidance before diagnostic: a diagnostic intent (e.g. Diagnostic, Staging, but not the combined intent)
    #    is not used when there is a guidance intent (e.g. "CT-guided biopsy" for a diagnostic question)
    if any(is_intent_descendant_of(code_value, GUIDANCE_INTENT_CODE, context) for code_value in specific_code_values):
        diagnostic_code_values = [code_value for code_value in specific_code_values
                                  if is_intent_descendant_of(code_value, DIAGNOSTIC_INTENT_CODE, context)
                                  and not is_intent_descendant_of(code_value, THERAPEUTIC_INTENT_CODE, context)]
        if len(diagnostic_code_values) > 0:
            logger.debug(" "*(indent+0) + f"Guidance and diagnostic intents found, the guidance intent is used, not: {diagnostic_code_values}")
            specific_code_values = [code_value for code_value in specific_code_values if code_value not in diagnostic_code_values]

    # 4. The preferred source, then the first found
    selected_code_value = min(specific_code_values, key=lambda code_value: best_rank[code_value])

    dropped_code_values = [code_value for code_value in specific_code_values if code_value != selected_code_value]
    if len(dropped_code_values) > 0:
        logger.warning(" "*(indent+0) + f"More than one intent found, using '{code_dict[selected_code_value]}'," +
                       f" not used: {[code_dict[code_value] for code_value in dropped_code_values]}")

    return code_dict[selected_code_value]


# -----------------------------------------------------------------------------------------------------------------
# Intent code conversion functions
# -----------------------------------------------------------------------------------------------------------------


#
# Edwin 2026-12-13
#
def is_intent_descendant_of(code_value: str, ancestor_code_value: str, context: Context) -> bool:
    """
    Checks if the SNOMED CT intent code is the ancestor code or one of its descendants, with the SNOMED CT terminology
        (context.snomed_ct) if configured, or else with SNOMED_CT_INTENT_CODES
    Parameters:
        - code_value: The SNOMED CT code, e.g. "373825000"
        - ancestor_code_value: The SNOMED CT code of the ancestor, e.g. "261004008"
        - context: The Context object that holds the snomed_ct terminology
    """

    assert is_valid_string(code_value)
    assert is_valid_string(ancestor_code_value)
    assert isinstance(context, Context)

    if context.snomed_ct is not None and context.snomed_ct.has_concept(code_value):
        return context.snomed_ct.is_descendant_of(code_value, ancestor_code_value, include_self=True)

    # Without SNOMED CT terminology: the parents in SNOMED_CT_INTENT_CODES
    to_visit = [code_value]
    while len(to_visit) > 0:
        current = to_visit.pop()
        if current == ancestor_code_value:
            return True
        to_visit.extend(SNOMED_CT_INTENT_CODES.get(current, ("", ()))[1])
    return False


#
# Edwin 2026-12-13
#
def is_valid_sphn_intent_code(code_value: str, context: Context) -> bool:
    """
    Checks if the SNOMED CT code is valid for an SPHN Intent: a descendant of
        SNOMED CT 363675004 | Intents (nature of procedure values) (qualifier value) |, checked with the SNOMED CT terminology
        (context.snomed_ct) if configured, or else with SNOMED_CT_INTENT_CODES
    Parameters:
        - code_value: The SNOMED CT code, e.g. "261004008"
        - context: The Context object that holds the snomed_ct terminology
    """

    assert is_valid_string(code_value)
    assert isinstance(context, Context)

    if context.snomed_ct is not None:
        return context.snomed_ct.is_descendant_of(code_value, SNOMED_CT_INTENTS_CODE, include_self=False)

    return code_value in SNOMED_CT_INTENT_CODES


#
# Edwin 2026-12-13
#
def get_intent_code_tuple(code_value: str, context: Context) -> CodeTuple:
    """
    Returns the SNOMED CT intent code (coding system, code value, description) of the code value,
        with the SNOMED CT label if configured, e.g. ("SNOMED", "261004008", "| Diagnostic intent (qualifier value) |")
    Parameters:
        - code_value: The SNOMED CT intent code, e.g. "261004008"
        - context: The Context object that holds the snomed_ct terminology
    """

    assert is_valid_string(code_value)
    assert isinstance(context, Context)

    label = context.snomed_ct.get_label(code_value) if context.snomed_ct is not None else None
    if label is None:
        label = SNOMED_CT_INTENT_CODES[code_value][0] + " (qualifier value)" if code_value in SNOMED_CT_INTENT_CODES else code_value

    return ("SNOMED", code_value, f"| {label} |")


#
# Edwin 2026-12-13
#
def convert_text_to_intent_code_list(text: str, source_name: str, context: Context, indent: int=0) -> list[CodeTuple]:
    """
    Returns the SNOMED CT intent codes indicated by the keywords in a free text (e.g. the Reason for the Requested Procedure,
        or the Code Meaning of a code that is not an intent code), in the order of INTENT_KEYWORD_PATTERNS,
        or an empty list if no keyword is found:
        - the keywords of INTENT_KEYWORD_PATTERNS (whole words, case insensitive)
        - a "?" before a word (e.g. "?PE", "? appendicitis") or at the end of the text (e.g. "Pneumonia?"): diagnostic intent,
          but not when the text has a "?" between two letters (e.g. "Th?rax", characters that could not be decoded)
    Parameters:
        - text: The free text
        - source_name: The source of the text (for logging), e.g. "DICOM ReasonForTheRequestedProcedure"
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    assert is_valid_string(text)
    assert is_valid_string(source_name)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    normalized_text = " ".join(text.upper().split())

    code_value_list: list[str] = []

    for code_value, regex in _INTENT_KEYWORD_REGEXES:
        match = regex.search(normalized_text)
        if match is not None and code_value not in code_value_list:
            logger.debug(" "*(indent+0) + f"{source_name} '{text}': keyword '{match.group(0)}' indicates intent {code_value}")
            code_value_list.append(code_value)

    if "?" in normalized_text:
        if _QUESTION_MARK_IN_WORD_REGEX.search(normalized_text) is not None:
            logger.debug(" "*(indent+0) + f"{source_name} '{text}' has a '?' between letters (not decoded characters)," +
                         " the '?' is not used as a diagnostic question")
        elif _QUESTION_MARK_BEFORE_WORD_REGEX.search(normalized_text) is not None \
                or _QUESTION_MARK_AT_END_REGEX.search(normalized_text) is not None:
            logger.debug(" "*(indent+0) + f"{source_name} '{text}': '?' indicates a diagnostic question")
            if DIAGNOSTIC_INTENT_CODE not in code_value_list:
                code_value_list.append(DIAGNOSTIC_INTENT_CODE)

    if len(code_value_list) == 0:
        logger.info(" "*(indent+0) + f"{source_name} '{text}': no intent keyword found")

    return [get_intent_code_tuple(code_value, context) for code_value in code_value_list]


#
# Edwin 2026-12-13
#
def convert_code_sequence_item_to_intent_code_list(dataset: Dataset, sequence_name: str, context: Context, indent: int=0) -> list[CodeTuple]:
    """
    Returns the SNOMED CT intent codes of a DICOM code sequence item (e.g. a ReasonForPerformedProcedureCodeSequence item),
        or an empty list:
        - SNOMED CT ("SCT"), or SNOMED-RT ("SRT", "SNM3") converted to SNOMED CT: used as is when it is an intent code
          (a descendant of SNOMED CT 363675004)
        - otherwise: the keywords in the Code Meaning (convert_text_to_intent_code_list())
    Parameters:
        - dataset: The DICOM code sequence item (Dataset)
        - sequence_name: The name of the DICOM code sequence (for logging)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert isinstance(dataset, Dataset)
    assert is_valid_string(sequence_name)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    coding_scheme_designator = get_coding_scheme_designator_from_dicom(dataset, context, indent=indent+2)
    code_value = get_code_value_from_dicom(dataset, context, indent=indent+2)
    code_meaning = get_code_meaning_from_dicom(dataset, context, indent=indent+2)

    if coding_scheme_designator is not None and code_value is not None:

        lookup_coding_scheme_designator = get_lookup_coding_scheme_designator(coding_scheme_designator)

        snomed_ct_code_value = None
        if lookup_coding_scheme_designator == "SCT":
            snomed_ct_code_value = code_value
        elif lookup_coding_scheme_designator == "SRT":
            snomed_ct_code_value = DataConverter.snomed_rt_to_snomed_ct_dict.get(code_value, None)

        if snomed_ct_code_value is not None and is_valid_sphn_intent_code(snomed_ct_code_value, context):
            code = get_intent_code_tuple(snomed_ct_code_value, context)
            logger.debug(" "*(indent+0) + f"DICOM {sequence_name} item code '{(coding_scheme_designator, code_value, code_meaning)}'" +
                         f" is an intent code: '{code}'")
            return [code]

    if code_meaning is None:
        logger.info(" "*(indent+0) + f"DICOM {sequence_name} item code '{(coding_scheme_designator, code_value, code_meaning)}'" +
                    " is not an intent code and has no code meaning")
        return []

    # Not an intent code: the keywords in the Code Meaning
    return convert_text_to_intent_code_list(code_meaning, f"DICOM {sequence_name} item Code Meaning", context, indent=indent)


# -----------------------------------------------------------------------------------------------------------------
# DICOM tag reading functions at instance level
# -----------------------------------------------------------------------------------------------------------------


#
# Edwin 2026-12-13
#
def get_intent_candidates_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> None:
    """
    Adds the intent candidates of the DICOM instance to the intent candidates of the imaging study (DataStore.intent_candidate_list),
        each (source rank, SNOMED CT intent code) only once:
        - Reason For Performed Procedure Code Sequence (0040,1012)
        - Request Attributes Sequence (0040,0275) > Reason for Requested Procedure Code Sequence (0040,100A)
        - Request Attributes Sequence (0040,0275) > Reason for the Requested Procedure (0040,1002)
        - the Code Meanings of the Procedure Code Sequence (0008,1032), Performed Protocol Code Sequence (0040,0260), and of the
          Request Attributes Sequence (0040,0275) > Requested Procedure Code Sequence (0032,1064) and Scheduled Protocol Code Sequence (0040,0008)
        - the Study Description (0008,1030), Performed Procedure Step Description (0040,0254) and
          Requested Procedure Description (0032,1060) (also in the Request Attributes Sequence (0040,0275))
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger
    data_store = context.data_store

    found: list[IntentCandidate] = []

    def add_text_candidates(rank: int, source_name: str, text: object) -> None:
        """
        Adds the intent codes of the keywords in a text; every (source rank, source, text) is checked only once per study
            (the texts are usually the same in all instances)
        """
        if not isinstance(text, str) or not text.strip():
            return
        key = (rank, source_name, text.strip())
        if data_store.intent_checked_text_list is None:
            data_store.intent_checked_text_list = []
        if key in data_store.intent_checked_text_list:
            return
        data_store.intent_checked_text_list.append(key)
        for code in convert_text_to_intent_code_list(text.strip(), f"DICOM {source_name}", context, indent=indent+2):
            found.append((rank, code, source_name))

    # Tag:	                (0040,1012)
    # Type:	                Optional (3)
    # Keyword:              ReasonForPerformedProcedureCodeSequence
    # Value Representation: Sequence (SQ)
    for item in dataset.get("ReasonForPerformedProcedureCodeSequence", None) or []:
        for code in convert_code_sequence_item_to_intent_code_list(item, "ReasonForPerformedProcedureCodeSequence", context, indent=indent+2):
            found.append((SOURCE_RANK_PERFORMED_CODE, code, "ReasonForPerformedProcedureCodeSequence"))

    # Tag:	                (0040,0275)
    # Type:	                Optional (3)
    # Keyword:              RequestAttributesSequence
    # Value Representation: Sequence (SQ)
    for request_item in dataset.get("RequestAttributesSequence", None) or []:

        # Tag:	                (0040,100A)
        # Keyword:              ReasonForRequestedProcedureCodeSequence
        for item in request_item.get("ReasonForRequestedProcedureCodeSequence", None) or []:
            for code in convert_code_sequence_item_to_intent_code_list(item, "ReasonForRequestedProcedureCodeSequence", context, indent=indent+2):
                found.append((SOURCE_RANK_REQUESTED_CODE, code, "ReasonForRequestedProcedureCodeSequence"))

        # Tag:	                (0040,1002)
        # Keyword:              ReasonForTheRequestedProcedure
        # Value Representation: Long String (LO)
        add_text_candidates(SOURCE_RANK_REQUESTED_TEXT, "ReasonForTheRequestedProcedure", request_item.get("ReasonForTheRequestedProcedure", None))

    #
    # The procedure: the Code Meanings of the procedure and protocol codes, and the procedure descriptions
    #

    # (0008,1032) ProcedureCodeSequence, (0040,0260) PerformedProtocolCodeSequence
    for sequence_name in ("ProcedureCodeSequence", "PerformedProtocolCodeSequence"):
        for item in dataset.get(sequence_name, None) or []:
            add_text_candidates(SOURCE_RANK_PROCEDURE_CODE_MEANING, f"{sequence_name} item Code Meaning", item.get("CodeMeaning", None))

    # (0040,0275) RequestAttributesSequence > (0032,1064) RequestedProcedureCodeSequence, (0040,0008) ScheduledProtocolCodeSequence
    for request_item in dataset.get("RequestAttributesSequence", None) or []:
        for sequence_name in ("RequestedProcedureCodeSequence", "ScheduledProtocolCodeSequence"):
            for item in request_item.get(sequence_name, None) or []:
                add_text_candidates(SOURCE_RANK_PROCEDURE_CODE_MEANING, f"RequestAttributesSequence > {sequence_name} item Code Meaning",
                                    item.get("CodeMeaning", None))

        # (0032,1060) RequestedProcedureDescription
        add_text_candidates(SOURCE_RANK_PROCEDURE_DESCRIPTION, "RequestAttributesSequence > RequestedProcedureDescription",
                            request_item.get("RequestedProcedureDescription", None))

    # (0008,1030) StudyDescription, (0040,0254) PerformedProcedureStepDescription, (0032,1060) RequestedProcedureDescription
    for keyword in ("StudyDescription", "PerformedProcedureStepDescription", "RequestedProcedureDescription"):
        add_text_candidates(SOURCE_RANK_PROCEDURE_DESCRIPTION, keyword, dataset.get(keyword, None))

    if len(found) == 0:
        return

    if data_store.intent_candidate_list is None:
        data_store.intent_candidate_list = []

    for candidate in found:
        if not any(candidate[0] == other[0] and candidate[1][1] == other[1][1] for other in data_store.intent_candidate_list):
            data_store.intent_candidate_list.append(candidate)
            logger.debug(" "*(indent+0) + f"Added intent candidate: '{candidate}'")
