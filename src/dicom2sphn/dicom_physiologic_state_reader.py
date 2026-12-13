"""
dicom_physiologic_state_reader.py:
    Part of the example dicom2sphn package.
    It contains the functions for reading the DICOM Patient Physiological State for the SPHN PositronEmissionTomographyImagingFrame:
    the subject physiologic state (resting or cardiac stress) and the cardiac procedural state code (reinjection, redistribution
    or delayed redistribution), from the Patient Physiological State Sequence in the PerFrame and Shared functional groups.
    See docs/Physiologic-State.md.
"""

from pydicom import Dataset

from .context import Context
from .data_converter import DataConverter
from .dicom_code_sequence_tags_reader import (
    get_code_meaning_from_dicom,
    get_code_value_from_dicom,
    get_coding_scheme_designator_from_dicom,
)
from .sphn_concepts.sphn_code import SPHNCode
from .sphn_concepts.sphn_physiologic_state import SPHNPhysiologicState
from .tools import (
    get_lookup_coding_scheme_designator,
    is_valid_string,
)
from .value_selection import select_first_available_value

type CodeTuple = tuple[str, str, str]  # (coding scheme designator, code value, description) as used in the DataConverter dictionaries
type PhysiologicalState = tuple[str, CodeTuple]  # ("physiologic state" or "cardiac procedural state", SPHN code)

PHYSIOLOGIC_STATE = "physiologic state"
CARDIAC_PROCEDURAL_STATE = "cardiac procedural state"


# -----------------------------------------------------------------------------------------------------------------
# Create SPHN objects from DICOM data
# -----------------------------------------------------------------------------------------------------------------


#
# Edwin 2026-12-13
#
def create_sphn_physiologic_state_for_frame(context: Context, indent: int=0) -> tuple[SPHNPhysiologicState|None, SPHNCode|None]:
    """
    Returns a tuple with the SPHN PhysiologicState (has subject physiologic state) and the SPHN Code
        (has cardiac procedural state code) of the current frame, each None if not found.
    The Patient Physiological State of the frame: the PerFrame functional group, else the Shared functional group,
        else the instance level (not in the DICOM standard, but used when present).
    The Patient Physiological State Sequence has only one item, so a frame has a physiologic state or a cardiac procedural state.
    Parameters:
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    data_store = context.data_store
    sphn_schema = data_store.sphn_schema

    physiological_state = select_first_available_value((
        ("PerFrame", data_store.perframe_frame_physiological_state),
        ("Shared frame", data_store.shared_frame_physiological_state),
        ("Instance level", data_store.instance_level_physiological_state)
    ), "PatientPhysiologicalStateSequence", context, indent=indent)

    if physiological_state is None:
        return None, None

    kind, code = physiological_state

    sphn_code = SPHNCode(
        sphn_schema=sphn_schema,
        has_coding_system_and_version=code[0],
        has_identifier=code[1],
        has_name=code[2]
    )

    if kind == PHYSIOLOGIC_STATE:
        return SPHNPhysiologicState(sphn_schema=sphn_schema, has_code=sphn_code), None

    assert kind == CARDIAC_PROCEDURAL_STATE
    return None, sphn_code


# -----------------------------------------------------------------------------------------------------------------
# Physiological state code conversion functions
# -----------------------------------------------------------------------------------------------------------------


#
# Edwin 2026-12-13
#
def convert_physiological_state_code_item(dataset: Dataset, level_name: str, context: Context, indent: int=0) -> PhysiologicalState|None:
    """
    Returns the SPHN property and code ("physiologic state" or "cardiac procedural state", SPHN code) of a
        Patient Physiological State Code Sequence (0018,9772) item, or None if the code is not known
        (DataConverter.dicom_physiological_state_code_dict: DICOM CID 3101, and the codes of the older CID 3102)
    Parameters:
        - dataset: The DICOM code sequence item (Dataset)
        - level_name: The level (for logging), e.g. "PerFrame", "Shared frame" or "Instance level"
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert isinstance(dataset, Dataset)
    assert is_valid_string(level_name)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    coding_scheme_designator = get_coding_scheme_designator_from_dicom(dataset, context, indent=indent+2)
    code_value = get_code_value_from_dicom(dataset, context, indent=indent+2)
    code_meaning = get_code_meaning_from_dicom(dataset, context, indent=indent+2)
    dicom_code = (coding_scheme_designator, code_value, code_meaning)

    if coding_scheme_designator is None or code_value is None:
        logger.warning(" "*(indent+0) + f"{level_name} PatientPhysiologicalStateCodeSequence item '{dicom_code}'" +
                       " has no coding scheme designator or code value")
        return None

    result = DataConverter.dicom_physiological_state_code_dict.get((get_lookup_coding_scheme_designator(coding_scheme_designator), code_value), None)

    if result is None:
        logger.warning(" "*(indent+0) + f"{level_name} PatientPhysiologicalStateCodeSequence item code '{dicom_code}'" +
                       " is not a physiologic state or cardiac procedural state allowed by SPHN, it is not used")
        return None

    assert isinstance(result, tuple) and len(result) == 2 and result[0] in (PHYSIOLOGIC_STATE, CARDIAC_PROCEDURAL_STATE)
    assert isinstance(result[1], tuple) and len(result[1]) == 3 and all(is_valid_string(item) for item in result[1])

    logger.debug(" "*(indent+0) + f"{level_name} PatientPhysiologicalStateCodeSequence item code '{dicom_code}' converted to {result[0]}: '{result[1]}'")

    return result


# -----------------------------------------------------------------------------------------------------------------
# DICOM tag reading functions (instance level and functional group items)
# -----------------------------------------------------------------------------------------------------------------


#
# Edwin 2026-12-13
#
def get_physiological_state_from_dicom(dataset: Dataset, level_name: str, context: Context, indent: int=0) -> PhysiologicalState|None:
    """
    Returns the SPHN property and code of the Patient Physiological State Sequence (0018,9771) >
        Patient Physiological State Code Sequence (0018,9772) of the dataset (a functional group item, or the instance), or None
    Parameters:
        - dataset: The DICOM Dataset: a SharedFunctionalGroupsSequence or PerFrameFunctionalGroupsSequence item, or the instance
        - level_name: The level (for logging), e.g. "PerFrame", "Shared frame" or "Instance level"
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:	                (0018,9771)
    # Type:	                Required (1) in the Patient Physiological State Macro (a functional group macro)
    # Keyword:              PatientPhysiologicalStateSequence
    # Value Representation: Sequence (SQ), only a single item
    #
    # Tag:	                (0018,9772)
    # Type:	                Required (1)
    # Keyword:              PatientPhysiologicalStateCodeSequence
    # Value Representation: Sequence (SQ), only a single item, DICOM CID 3101 Cardiac Procedural State Value

    # Check
    assert isinstance(dataset, Dataset)
    assert is_valid_string(level_name)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    state_sequence = dataset.get("PatientPhysiologicalStateSequence", None)

    if state_sequence is None or len(state_sequence) == 0:
        return None

    if len(state_sequence) > 1:
        logger.warning(" "*(indent+0) + f"{level_name} PatientPhysiologicalStateSequence has {len(state_sequence)} items, only the first one is used")

    code_sequence = state_sequence[0].get("PatientPhysiologicalStateCodeSequence", None)

    if code_sequence is None or len(code_sequence) == 0:
        logger.warning(" "*(indent+0) + f"{level_name} PatientPhysiologicalStateSequence item has no PatientPhysiologicalStateCodeSequence")
        return None

    if len(code_sequence) > 1:
        logger.warning(" "*(indent+0) + f"{level_name} PatientPhysiologicalStateCodeSequence has {len(code_sequence)} items, only the first one is used")

    return convert_physiological_state_code_item(code_sequence[0], level_name, context, indent=indent)
