"""
dicom_imaging_procedure_code_reader.py:
    Part of the example dicom2sphn package.
    It contains the functions for reading the DICOM metadata for the codes of the SPHN ImagingProcedure (has code):
    the Procedure Code Sequence, the Requested Procedure Code Sequence, the Performed and Scheduled Protocol Code Sequences,
    and the ModalitiesInStudy of the DICOMweb study search response.
    See docs/Imaging-Procedure-Code.md.
"""

import pydicom
from pydicom import Dataset

from .context import Context
from .data_converter import DataConverter
from .dicom_code_sequence_tags_reader import (
    get_code_meaning_from_dicom,
    get_code_value_from_dicom,
    get_coding_scheme_designator_from_dicom,
)
from .sphn_concepts.sphn_code import SPHNCode
from .tools import (
    get_lookup_coding_scheme_designator,
    is_valid_string,
)

type CodeTuple = tuple[str, str, str]  # (coding scheme designator, code value, description) as used in the DataConverter dictionaries
type ImagingProcedureCodeCandidate = tuple[int, CodeTuple, str]  # (source rank, SNOMED CT imaging procedure code, source description)


# SNOMED CT 363679005 | Imaging (procedure) |: the SPHN ImagingProcedure code must be this code or a descendant
SNOMED_CT_IMAGING_PROCEDURE_CODE = "363679005"

# The sources of the codes, in the order of preference (the lowest rank is preferred for the description of a code)
SOURCE_RANK_PROCEDURE_CODE = 0              # Procedure Code Sequence (0008,1032)
SOURCE_RANK_REQUESTED_PROCEDURE_CODE = 1    # Request Attributes Sequence (0040,0275) > Requested Procedure Code Sequence (0032,1064)
SOURCE_RANK_PERFORMED_PROTOCOL_CODE = 2     # Performed Protocol Code Sequence (0040,0260)
SOURCE_RANK_SCHEDULED_PROTOCOL_CODE = 3     # Request Attributes Sequence (0040,0275) > Scheduled Protocol Code Sequence (0040,0008)
SOURCE_RANK_MODALITY = 4                    # ModalitiesInStudy (0008,0061) of the DICOMweb study search response


# -----------------------------------------------------------------------------------------------------------------
# Create SPHN objects from DICOM data
# -----------------------------------------------------------------------------------------------------------------


#
# Edwin 2026-12-13
#
def create_sphn_imaging_procedure_code_list(context: Context, indent: int=0) -> list[SPHNCode]|None:
    """
    Returns the SPHN Codes of the current imaging study (SPHN ImagingProcedure has code), or None if there are none,
        selected with select_imaging_procedure_code_list() from the DICOM code candidates of the instances read so far
        (DataStore.imaging_procedure_code_candidate_list) and the modality-based codes (DataStore.modality_based_imaging_procedure_code_list).
    Parameters:
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    data_store = context.data_store

    candidate_list: list[ImagingProcedureCodeCandidate] = list(data_store.imaging_procedure_code_candidate_list or [])
    for code in data_store.modality_based_imaging_procedure_code_list or []:
        candidate_list.append((SOURCE_RANK_MODALITY, code, "ModalitiesInStudy"))

    code_list = select_imaging_procedure_code_list(candidate_list, context, indent=indent)

    if code_list is None:
        return None

    return [
        SPHNCode(
            sphn_schema=data_store.sphn_schema,
            has_coding_system_and_version=code[0],
            has_identifier=code[1],
            has_name=code[2]
        )
        for code in code_list
    ]


#
# Edwin 2026-12-13
#
def update_sphn_imaging_procedure_code_list(context: Context, indent: int=0) -> None:
    """
    Sets the final codes of the SPHN ImagingProcedure after the last series of the study (the DICOM codes of all instances),
        if they differ from the codes it was created with (at the first instance).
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

    if sphn_imaging_procedure is None:
        return

    sphn_code_list = create_sphn_imaging_procedure_code_list(context, indent=indent)

    if sphn_code_list is None:
        return

    def get_keys(code_list: list[SPHNCode]) -> list[tuple[str, str, str|None]]:
        return [(code.has_coding_system_and_version, code.has_identifier, code.has_name) for code in code_list]

    if get_keys(sphn_code_list) != get_keys(sphn_imaging_procedure.has_code_list):
        sphn_imaging_procedure.has_code_list = sphn_code_list
        logger.debug(" "*(indent+0) + f"Updated SPHN ImagingProcedure has_code_list: {get_keys(sphn_code_list)}")


#
# Edwin 2026-12-13
#
def select_imaging_procedure_code_list(candidate_list: list[ImagingProcedureCodeCandidate], context: Context, indent: int=0) -> list[CodeTuple]|None:
    """
    Returns the SNOMED CT imaging procedure codes of the candidates, or None if there are none:
        - every code only once, with the description of the preferred source (lowest rank)
        - a code is not used when a more specific code (a descendant) is in the list, e.g. 113091000 | Magnetic resonance imaging |
          (from the modality) is not used when 241615005 | Magnetic resonance imaging of breast | (from the Procedure Code Sequence) is found.
          This is only checked when the SNOMED CT terminology is configured.
        - ordered by source rank, then in the order found
    Parameters:
        - candidate_list: The candidates (source rank, SNOMED CT imaging procedure code, source description)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert isinstance(candidate_list, list)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger
    snomed_ct = context.snomed_ct

    if len(candidate_list) == 0:
        return None

    # The best (lowest) source rank per code value, with its code
    best: dict[str, tuple[int, int, CodeTuple]] = {}
    for order, (rank, code, _) in enumerate(candidate_list):
        if code[1] not in best or rank < best[code[1]][0]:
            best[code[1]] = (rank, best[code[1]][1] if code[1] in best else order, code)

    code_values = sorted(best.keys(), key=lambda code_value: best[code_value][:2])

    # Remove the codes that have a more specific code (descendant) in the list
    if snomed_ct is not None:
        specific_code_values = [code_value for code_value in code_values
                                if not any(other != code_value and snomed_ct.is_descendant_of(other, code_value, include_self=False)
                                           for other in code_values)]
        removed_code_values = [code_value for code_value in code_values if code_value not in specific_code_values]
        if len(removed_code_values) > 0:
            logger.debug(" "*(indent+0) + "Imaging procedure codes not used, a more specific code is used:" +
                         f" {[best[code_value][2] for code_value in removed_code_values]}")
        code_values = specific_code_values

    return [best[code_value][2] for code_value in code_values]


# -----------------------------------------------------------------------------------------------------------------
# Imaging procedure code conversion functions
# -----------------------------------------------------------------------------------------------------------------


#
# Edwin 2026-12-13
#
def is_valid_sphn_imaging_procedure_code(code_value: str, source_name: str, context: Context, indent: int=0) -> bool:
    """
    Checks if the SNOMED CT code is valid for an SPHN ImagingProcedure: SNOMED CT 363679005 | Imaging (procedure) |
        or an active descendant, checked with the SNOMED CT terminology (context.snomed_ct).
        Returns True when no SNOMED CT terminology is configured (no check possible).
    Parameters:
        - code_value: The SNOMED CT code, e.g. "113091000"
        - source_name: The source of the code (for logging), e.g. "DICOM ProcedureCodeSequence item"
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    assert is_valid_string(code_value)
    assert is_valid_string(source_name)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    snomed_ct = context.snomed_ct

    if snomed_ct is None:
        return True

    if not snomed_ct.has_concept(code_value):
        context.logger.warning(" "*(indent+0) + f"{source_name} code '{code_value}' is not an active SNOMED CT concept" +
                               f" (SNOMED CT version {snomed_ct.get_version()}), it is not used")
        return False

    if not snomed_ct.is_descendant_of(code_value, SNOMED_CT_IMAGING_PROCEDURE_CODE, include_self=True):
        context.logger.info(" "*(indent+0) + f"{source_name} code '{code_value}' ('{snomed_ct.get_label(code_value)}')" +
                            " is not an imaging procedure (SNOMED CT 363679005), it is not used")
        return False

    return True


#
# Edwin 2026-12-13
#
def convert_code_sequence_item_to_imaging_procedure_code(dataset: Dataset, sequence_name: str, context: Context, indent: int=0) -> CodeTuple|None:
    """
    Returns the SNOMED CT imaging procedure code (coding system, code value, description) of a DICOM code sequence item
        (e.g. a ProcedureCodeSequence item), or None:
        - SNOMED CT ("SCT"): used when it is an imaging procedure (SNOMED CT 363679005 or a descendant)
        - SNOMED-RT ("SRT", or the retired "SNM3"): converted to SNOMED CT with DataConverter.snomed_rt_to_snomed_ct_dict, then as SNOMED CT
        - other coding schemes (e.g. LOINC, RadLex, NICIP, local codes): not used
    The description is the SNOMED CT label if the SNOMED CT terminology is configured, or else the DICOM Code Meaning.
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

    if coding_scheme_designator is None or code_value is None:
        # Common in practice (e.g. empty items, or local codes without a coding scheme designator): not a warning
        logger.info(" "*(indent+0) + f"DICOM {sequence_name} item '{(coding_scheme_designator, code_value, code_meaning)}'" +
                    " has no coding scheme designator or code value, it is not used")
        return None

    dicom_code = (coding_scheme_designator, code_value, code_meaning)
    lookup_coding_scheme_designator = get_lookup_coding_scheme_designator(coding_scheme_designator)

    if lookup_coding_scheme_designator == "SCT":
        snomed_ct_code_value = code_value
    elif lookup_coding_scheme_designator == "SRT":
        snomed_ct_code_value = DataConverter.snomed_rt_to_snomed_ct_dict.get(code_value, None)
        if snomed_ct_code_value is None:
            logger.info(" "*(indent+0) + f"DICOM {sequence_name} item SNOMED-RT code '{dicom_code}' has no known SNOMED CT code, it is not used")
            return None
    else:
        logger.info(" "*(indent+0) + f"DICOM {sequence_name} item code '{dicom_code}' is not a SNOMED code, it is not used")
        return None

    if not is_valid_sphn_imaging_procedure_code(snomed_ct_code_value, f"DICOM {sequence_name} item", context, indent=indent):
        return None

    label = context.snomed_ct.get_label(snomed_ct_code_value) if context.snomed_ct is not None else None
    if label is None:
        label = code_meaning if code_meaning is not None else snomed_ct_code_value

    code = ("SNOMED", snomed_ct_code_value, f"| {label} |")
    logger.debug(" "*(indent+0) + f"DICOM {sequence_name} item code '{dicom_code}' converted to: '{code}'")

    return code


# -----------------------------------------------------------------------------------------------------------------
# DICOM tag reading functions at instance level
# -----------------------------------------------------------------------------------------------------------------


#
# Edwin 2026-12-13
#
def get_imaging_procedure_code_candidates_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> None:
    """
    Adds the SNOMED CT imaging procedure codes of the DICOM instance to the code candidates of the imaging study
        (DataStore.imaging_procedure_code_candidate_list), each (source rank, code) only once:
        - Procedure Code Sequence (0008,1032)
        - Request Attributes Sequence (0040,0275) > Requested Procedure Code Sequence (0032,1064)
        - Performed Protocol Code Sequence (0040,0260)
        - Request Attributes Sequence (0040,0275) > Scheduled Protocol Code Sequence (0040,0008)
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

    found: list[ImagingProcedureCodeCandidate] = []

    def add_codes(sequence: object, sequence_name: str, rank: int) -> None:
        for item in sequence or []:
            code = convert_code_sequence_item_to_imaging_procedure_code(item, sequence_name, context, indent=indent+2)
            if code is not None:
                found.append((rank, code, sequence_name))

    # Tag:	                (0008,1032)
    # Type:	                Optional (3)
    # Keyword:              ProcedureCodeSequence
    # Value Representation: Sequence (SQ)
    add_codes(dataset.get("ProcedureCodeSequence", None), "ProcedureCodeSequence", SOURCE_RANK_PROCEDURE_CODE)

    # Tag:	                (0040,0260)
    # Type:	                Optional (3)
    # Keyword:              PerformedProtocolCodeSequence
    # Value Representation: Sequence (SQ)
    add_codes(dataset.get("PerformedProtocolCodeSequence", None), "PerformedProtocolCodeSequence", SOURCE_RANK_PERFORMED_PROTOCOL_CODE)

    # Tag:	                (0040,0275)
    # Type:	                Optional (3)
    # Keyword:              RequestAttributesSequence
    # Value Representation: Sequence (SQ)
    for request_item in dataset.get("RequestAttributesSequence", None) or []:

        # Tag:	                (0032,1064)
        # Keyword:              RequestedProcedureCodeSequence
        add_codes(request_item.get("RequestedProcedureCodeSequence", None),
                  "RequestAttributesSequence > RequestedProcedureCodeSequence", SOURCE_RANK_REQUESTED_PROCEDURE_CODE)

        # Tag:	                (0040,0008)
        # Keyword:              ScheduledProtocolCodeSequence
        add_codes(request_item.get("ScheduledProtocolCodeSequence", None),
                  "RequestAttributesSequence > ScheduledProtocolCodeSequence", SOURCE_RANK_SCHEDULED_PROTOCOL_CODE)

    if len(found) == 0:
        return

    if data_store.imaging_procedure_code_candidate_list is None:
        data_store.imaging_procedure_code_candidate_list = []

    for candidate in found:
        if not any(candidate[0] == other[0] and candidate[1][1] == other[1][1] for other in data_store.imaging_procedure_code_candidate_list):
            data_store.imaging_procedure_code_candidate_list.append(candidate)
            logger.debug(" "*(indent+0) + f"Added imaging procedure code candidate: '{candidate}'")


# -----------------------------------------------------------------------------------------------------------------
# DICOMweb study search response reading functions
# -----------------------------------------------------------------------------------------------------------------


#
# Edwin 2026-09-28
#
def get_modality_based_imaging_procedure_codes_from_dicomweb_response(dataset: Dataset, context: Context, indent: int=0) -> list[tuple[str, str, str]]|None:
    """
    Returns a list with SNOMED-CT codes corresponding to the values of the DICOM ModalitiesInStudy tag
    Parameters:
        - dataset is a DICOM dataset (DICOM header) that contains DICOM DataElements (tags)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)

    Note 1: DICOM codes not having a corresponding Imaging Procedure SNOMED-CT code will be skipped.
    Note 2: The DICOM ModalitiesInStudy tag is part of the DICOMweb API "Study Resource Search 
            Response Payload". It's type is '[R]equired'
            For more info see: 
            https://dicom.nema.org/medical/dicom/current/output/html/part18.html#table_10.6.3-3
    """

    # Keyword:              ModalitiesInStudy
    # Value Representation: Code String (CS)
    # Type:	                Required, Empty if Unknown (2)
    # Value Multiplicity:   1-n

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    # Set initial value
    imaging_procedure_code_list = []

    if "ModalitiesInStudy" not in dataset:
        logger.warning(" "*(indent+0) + "DICOM ModalitiesInStudy tag was not found")  
        return None

    # Get the DataElement
    data_element = dataset["ModalitiesInStudy"]

    # Get the value
    value = data_element.value
    
    # Get the Value Multiplicity
    value_multiplicity = data_element.VM
    
    # Check if it is empty
    if value_multiplicity == 0 or value is None:
        logger.debug(" "*(indent+0) + "DICOM ModalitiesInStudy tag value was not provided")
        return None

    # It could be a multi-valued tag
    if value_multiplicity >= 1 and isinstance(value, pydicom.multival.MultiValue):

        # For each value in the multi-value list
        for value_item in value:

            if not isinstance(value_item, str):
                logger.warning(" "*(indent+0) + "DICOM ModalitiesInStudy tag value-item has an unknown format")
                continue

            # Remove whitespace
            modality_code_str = value_item.strip()

            # Check if value is not empty
            if len(modality_code_str) == 0:
                logger.debug(" "*(indent+0) + "DICOM ModalitiesInStudy tag value-item contains only whitespace")
                continue

            # Convert the value to a corresponding SNOMED CT code
            result = DataConverter.dicom_modality_code_dict.get(modality_code_str.upper(), None)

            # Check if it is a know SNOMED-CT code
            if result is None:
                logger.warning(" "*(indent+0) + f"DICOM ModalitiesInStudy tag value-item: '{modality_code_str}' is unknown")
                continue

            assert isinstance(result, tuple) and len(result) == 2
            assert isinstance(result[1], tuple) and len(result[1]) == 3
            assert isinstance(result[1][0], str)
            assert isinstance(result[1][1], str)
            assert isinstance(result[1][2], str)

            # Convert the value to a corresponding Imaging Procedure SNOMED-CT code
            imaging_procedure_coding_scheme_designator = result[1][0]
            imaging_procedure_code_value = result[1][1]
            imaging_procedure_code_descr = result[1][2]

            if imaging_procedure_coding_scheme_designator == "" or imaging_procedure_code_value == "" or imaging_procedure_code_descr == "":
                logger.warning(" "*(indent+0) + f"DICOM ModalitiesInStudy tag value-item: '{modality_code_str}' could not be converted to a corresponding Imaging Procedure code")
                continue

            # Check conversion is ok
            assert is_valid_string(imaging_procedure_coding_scheme_designator)
            assert is_valid_string(imaging_procedure_code_value)
            assert is_valid_string(imaging_procedure_code_descr)

            # Add to the list, ensuring no duplicates
            if (imaging_procedure_coding_scheme_designator, imaging_procedure_code_value, imaging_procedure_code_descr) not in imaging_procedure_code_list:
                imaging_procedure_code_list.append((imaging_procedure_coding_scheme_designator, imaging_procedure_code_value, imaging_procedure_code_descr))

    # It could be a single-valued tag, a string
    elif value_multiplicity == 1 and isinstance(value, str):

        # Remove whitespace
        modality_code_str = value.strip()

        # Check if value is not empty
        if len(modality_code_str) == 0:
            logger.debug(" "*(indent+0) + "DICOM ModalitiesInStudy tag value contains only whitespace")
            return None

        # Convert the value to a corresponding SNOMED CT code
        result = DataConverter.dicom_modality_code_dict.get(modality_code_str.upper(), None)

        # Check if it is a know SNOMED-CT code
        if result is None:
            logger.warning(" "*(indent+0) + f"DICOM ModalitiesInStudy tag value: '{modality_code_str}' is unknown")
            return None

        assert isinstance(result, tuple) and len(result) == 2
        assert isinstance(result[1], tuple) and len(result[1]) == 3
        assert isinstance(result[1][0], str)
        assert isinstance(result[1][1], str)
        assert isinstance(result[1][2], str)

        # Convert the value to a corresponding Imaging Procedure SNOMED-CT code
        imaging_procedure_coding_scheme_designator = result[1][0]
        imaging_procedure_code_value = result[1][1]
        imaging_procedure_code_descr = result[1][2]

        if imaging_procedure_coding_scheme_designator == "" or imaging_procedure_code_value == "" or imaging_procedure_code_descr == "":
            logger.warning(" "*(indent+0) + f"DICOM ModalitiesInStudy tag value: '{modality_code_str}' could not be converted to a corresponding Imaging Procedure code")
            return None

        # Check conversion is ok
        assert is_valid_string(imaging_procedure_coding_scheme_designator)
        assert is_valid_string(imaging_procedure_code_value)
        assert is_valid_string(imaging_procedure_code_descr)

        # Add to the list, ensuring no duplicates
        imaging_procedure_code_list = [(imaging_procedure_coding_scheme_designator, imaging_procedure_code_value, imaging_procedure_code_descr)]

    else:
        logger.warning(" "*(indent+0) + "DICOM ModalitiesInStudy tag has an unknown format")
        return None

    return imaging_procedure_code_list if len(imaging_procedure_code_list)>0 else None
