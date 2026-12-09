"""
dicom_series_reader.py: 
    Part of the example dicom2sphn package.
    It contains functions for reading DICOM Series metadata for the SPHN ImagingSeries concept.
"""

from collections.abc import Mapping

from pydicom import Dataset
from pydicom.sequence import Sequence

from .context import Context
from .data_converter import DataConverter
from .dicom_code_sequence_tags_reader import (
    get_code_meaning_from_dicom,
    get_code_value_from_dicom,
    get_coding_scheme_designator_from_dicom,
)
from .sphn_concepts.sphn_body_position import SPHNBodyPosition
from .sphn_concepts.sphn_code import SPHNCode
from .sphn_concepts.sphn_computed_tomography_imaging_series import (
    SPHNComputedTomographyImagingSeries,
)
from .sphn_concepts.sphn_imaging_series import SPHNImagingSeries
from .sphn_concepts.sphn_magnetic_resonance_imaging_series import (
    SPHNMagneticResonanceImagingSeries,
)
from .sphn_concepts.sphn_positron_emission_tomography_imaging_series import (
    SPHNPositronEmissionTomographyImagingSeries,
)
from .sphn_concepts.sphn_xray_imaging_series import SPHNXRayImagingSeries
from .tools import (
    combine_dicom_date_and_time,
    get_dicom_timezone,
    get_lookup_coding_scheme_designator,
    is_valid_string,
)

type CodeTuple = tuple[str, str, str]  # (coding scheme designator, code value, description) as used in the DataConverter dictionaries

# The SPHN ImagingSeries subclasses that have the has_body_position_list property
SERIES_WITH_BODY_POSITION = (
    SPHNComputedTomographyImagingSeries,
    SPHNMagneticResonanceImagingSeries,
    SPHNPositronEmissionTomographyImagingSeries,
    SPHNXRayImagingSeries
)


#
# Edwin 2026-08-09
# 
def get_series_metadata_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> None:
    """
    Get the metadata related to SPHN ImagingSeries from the dataset
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Checks
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent, int) and indent>=0

    assert context.logger is not None
    assert context.data_store is not None

    logger = context.logger
    data_store = context.data_store

    # The SPHN ImagingSeries must be available in the data store
    assert isinstance(data_store.sphn_imaging_series, SPHNImagingSeries)            

    # -------------------------------------------------------------------------------------------------------------

    # 
    # SeriesDate and SeriesTime
    #

    if data_store.series_start_datetime is None:

        # Date
        series_date = get_series_date_from_dicom(dataset, context, indent=indent+2)

        if series_date is not None:
            assert isinstance(series_date, str)
            logger.debug(" "*(indent+0) + f"SeriesDate string from DICOM: '{series_date}'")
        else:
            logger.debug(" "*(indent+0) + "SeriesDate not found")

        # Time
        series_time = get_series_time_from_dicom(dataset, context, indent=indent+2)

        if series_time is not None:
            assert isinstance(series_time, str)
            logger.debug(" "*(indent+0) + f"SeriesTime string from DICOM: '{series_time}'")
        else:
            logger.debug(" "*(indent+0) + "SeriesTime not found")

        # DICOM dates and times are local times: get the timezone (TimezoneOffsetFromUTC or the configured local timezone)
        assert context.local_timezone is not None
        dicom_timezone = get_dicom_timezone(dataset, context.local_timezone, logger, indent=indent+2)

        # Combine SeriesDate and SeriesTime
        series_start_datetime_obj = None
        if series_date and series_time:

            # Combine the SeriesDate and SeriesTime strings into a single complete DICOM datetime (DT) object
            # - series datetime is completed by filling in missing components for Month, Day, Hour, Minute, Second
            series_start_datetime_obj = combine_dicom_date_and_time(series_date, series_time, dicom_timezone, logger, indent=indent+2)

        elif series_date and not series_time:

            # Combine the SeriesDate and SeriesTime strings into a single complete DICOM datetime (DT) object
            # - series datetime is completed by filling in missing components for Month, Day, Hour, Minute, Second
            series_start_datetime_obj = combine_dicom_date_and_time(series_date, "", dicom_timezone, logger, indent=indent+2)
        else:
            logger.debug(" "*(indent+0) + "Could not combine SeriesDate and SeriesTime: Series Date not defined")
        
        if series_start_datetime_obj is not None:
            # Set the series start datetime in the data store
            data_store.series_start_datetime = series_start_datetime_obj
            logger.debug(" "*(indent+0) + f"Combined Series Date and Time: '{series_start_datetime_obj!s}'")

            # Update the SPHN ImagingSeries start datetime
            assert isinstance(data_store.sphn_imaging_series, SPHNImagingSeries)            
            data_store.sphn_imaging_series.has_start_datetime = series_start_datetime_obj
            logger.debug(" "*(indent+0) + f"Updated SPHN ImagingSeries has_start_datetime: '{series_start_datetime_obj.isoformat(timespec='milliseconds')}'")
        else:
            logger.debug(" "*(indent+0) + "Could not combine SeriesDate and SeriesTime")

    # -------------------------------------------------------------------------------------------------------------

    # 
    # SeriesDescription
    #

    if data_store.sphn_imaging_series.has_description is None:

        series_description = get_series_description_from_dicom(dataset, context, indent=indent+2)

        if series_description is not None:

            assert is_valid_string(series_description)

            # Set the ImagingSeries property
            data_store.sphn_imaging_series.has_description = series_description
            logger.debug(" "*(indent+0) + f"Added SPHN ImagingSeries has_description: '{series_description}'")
        else:
            logger.debug(" "*(indent+0) + "SPHN ImagingSeries has_description not defined")

    # -------------------------------------------------------------------------------------------------------------

    # 
    # ProtocolName
    #

    if data_store.sphn_imaging_series.has_protocol_name is None:

        protocol_name = get_protocol_name_from_dicom(dataset, context, indent=indent+2)

        if protocol_name is not None:

            assert is_valid_string(protocol_name)

            # Set the ImagingSeries property
            data_store.sphn_imaging_series.has_protocol_name = protocol_name
            logger.debug(" "*(indent+0) + f"Added SPHN ImagingSeries has_protocol_name: '{protocol_name}'")
        else:
            logger.debug(" "*(indent+0) + "SPHN ImagingSeries has_protocol_name not defined")

    # -------------------------------------------------------------------------------------------------------------

    #
    # PatientOrientationCodeSequence, PatientGantryRelationshipCodeSequence, PatientEquipmentRelationshipCodeSequence and PatientPosition
    #

    # Only the CT, MR, PET and X-Ray SPHN ImagingSeries have the has_body_position_list property
    if isinstance(data_store.sphn_imaging_series, SERIES_WITH_BODY_POSITION) \
        and data_store.sphn_imaging_series.has_body_position_list is None:

        body_position_code_list: list[CodeTuple] = []

        # PatientOrientationCodeSequence (with the nested PatientOrientationModifierCodeSequence)
        patient_orientation_code_sequence = get_patient_orientation_code_sequence_from_dicom(dataset, context, indent=indent+2)

        if patient_orientation_code_sequence is not None:
            body_position_code_list.extend(convert_patient_orientation_code_sequence_to_codes(patient_orientation_code_sequence, context, indent=indent+2))

        # PatientGantryRelationshipCodeSequence
        patient_gantry_relationship_code_sequence = get_patient_gantry_relationship_code_sequence_from_dicom(dataset, context, indent=indent+2)

        if patient_gantry_relationship_code_sequence is not None:
            body_position_code_list.extend(convert_patient_gantry_relationship_code_sequence_to_codes(patient_gantry_relationship_code_sequence, context, indent=indent+2))

        # PatientEquipmentRelationshipCodeSequence (Enhanced Patient Orientation Module)
        patient_equipment_relationship_code_sequence = get_patient_equipment_relationship_code_sequence_from_dicom(dataset, context, indent=indent+2)

        if patient_equipment_relationship_code_sequence is not None:
            body_position_code_list.extend(convert_patient_equipment_relationship_code_sequence_to_codes(patient_equipment_relationship_code_sequence, context, indent=indent+2))

        # PatientPosition
        patient_position = get_patient_position_from_dicom(dataset, context, indent=indent+2)

        if patient_position is not None:
            logger.debug(" "*(indent+0) + f"PatientPosition from DICOM: '{patient_position}'")
            patient_position_codes = convert_patient_position_to_codes(patient_position, context, indent=indent+2)
            if patient_position_codes is not None:
                body_position_code_list.extend(patient_position_codes)

        # Keep only the unique codes (unique coding scheme designator and code value, the first description is kept)
        # (e.g. supine may be found in both the PatientOrientationModifierCodeSequence and the PatientPosition,
        #  and headfirst in both the PatientGantryRelationshipCodeSequence or PatientEquipmentRelationshipCodeSequence and the PatientPosition)
        unique_code_dict: dict[tuple[str, str], CodeTuple] = {}
        for code in body_position_code_list:
            unique_code_dict.setdefault((code[0], code[1]), code)

        # Create an SPHN BodyPosition for every unique code
        sphn_body_position_list: list[SPHNBodyPosition] = []
        for code in unique_code_dict.values():
            sphn_body_position_list.append(create_sphn_body_position(code, context, indent=indent+2))

        if len(sphn_body_position_list) > 0:
            # Set the ImagingSeries property
            data_store.sphn_imaging_series.has_body_position_list = sphn_body_position_list
            logger.debug(" "*(indent+0) + f"Added SPHN ImagingSeries has_body_position_list: '{list(unique_code_dict.values())}'")
        else:
            logger.debug(" "*(indent+0) + "SPHN ImagingSeries has_body_position_list not defined")

    # -------------------------------------------------------------------------------------------------------------

    # 
    # Modality
    #

    assert data_store.sphn_imaging_series.has_imaging_modality_code is not None

    # -------------------------------------------------------------------------------------------------------------

    # 
    # NumberOfFrames
    #

    # assert data_store.sphn_imaging_series.has_number_of_frames is not None

    # -------------------------------------------------------------------------------------------------------------

    #
    # DataFile list
    #

    # ToDo by Edwin:
    #  - Not implemented yet


# -----------------------------------------------------------------------------------------------------------------
# Functions for converting DICOM values to codes and creating SPHN objects
# -----------------------------------------------------------------------------------------------------------------

#
# Edwin 2026-12-05
#
def convert_patient_position_to_codes(patient_position: str, context: Context, indent: int=0) -> list[CodeTuple]|None:
    """
    Returns the codes corresponding to the DICOM PatientPosition term (e.g. "HFS"):
    a code for the patient-equipment relationship (e.g. Headfirst position) and a code for the body position (e.g. Supine body position).
    The term is mapped with DataConverter.dicom_patient_position_code_dict.
    Parameters:
        - patient_position: The term obtained from the DICOM PatientPosition tag
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert is_valid_string(patient_position)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    # Convert to the codes (using upper case key)
    result = DataConverter.dicom_patient_position_code_dict.get(patient_position.upper(), None)

    if result is None:
        logger.warning(" "*(indent+0) + f"DICOM PatientPosition term: '{patient_position}' could not be converted to corresponding codes")
        return None

    # Check if conversion is ok
    assert isinstance(result, tuple) and len(result) == 2
    assert all(isinstance(code, tuple) and len(code) == 3 and all(is_valid_string(item) for item in code) for code in result)

    logger.debug(" "*(indent+0) + f"Converted DICOM PatientPosition term: '{patient_position}' to the codes: '{result}'")

    return list(result)


#
# Edwin 2026-12-05
#
def convert_patient_orientation_code_sequence_to_codes(sequence: Sequence, context: Context, indent: int=0) -> list[CodeTuple]:
    """
    Returns the SNOMED-CT codes corresponding to the codes in the DICOM PatientOrientationCodeSequence items (DICOM CID 19)
    and in their nested PatientOrientationModifierCodeSequence items (DICOM CID 20).
    The codes are mapped with DataConverter.dicom_patient_orientation_code_dict.
    Parameters:
        - sequence: The DICOM PatientOrientationCodeSequence
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert isinstance(sequence, Sequence)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    code_list: list[CodeTuple] = []

    for item in sequence:

        # The patient orientation (e.g. recumbent)
        code = convert_code_sequence_item_to_body_position_code(item, DataConverter.dicom_patient_orientation_code_dict, "PatientOrientationCodeSequence", context, indent=indent+2)
        if code is not None:
            code_list.append(code)

        # The patient orientation modifier (e.g. supine)
        modifier_sequence = get_patient_orientation_modifier_code_sequence_from_dicom(item, context, indent=indent+2)
        if modifier_sequence is not None:
            for modifier_item in modifier_sequence:
                code = convert_code_sequence_item_to_body_position_code(modifier_item, DataConverter.dicom_patient_orientation_code_dict, "PatientOrientationModifierCodeSequence", context, indent=indent+2)
                if code is not None:
                    code_list.append(code)

    logger.debug(" "*(indent+0) + f"Converted DICOM PatientOrientationCodeSequence to the codes: '{code_list}'")

    return code_list


#
# Edwin 2026-12-05
#
def convert_patient_gantry_relationship_code_sequence_to_codes(sequence: Sequence, context: Context, indent: int=0) -> list[CodeTuple]:
    """
    Returns the codes corresponding to the codes in the DICOM PatientGantryRelationshipCodeSequence items (DICOM CID 21).
    The codes are mapped with DataConverter.dicom_patient_gantry_relationship_code_dict.
    Parameters:
        - sequence: The DICOM PatientGantryRelationshipCodeSequence
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert isinstance(sequence, Sequence)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    code_list: list[CodeTuple] = []

    for item in sequence:

        # The patient-equipment relationship (e.g. headfirst)
        code = convert_code_sequence_item_to_body_position_code(item, DataConverter.dicom_patient_gantry_relationship_code_dict, "PatientGantryRelationshipCodeSequence", context, indent=indent+2)
        if code is not None:
            code_list.append(code)

    logger.debug(" "*(indent+0) + f"Converted DICOM PatientGantryRelationshipCodeSequence to the codes: '{code_list}'")

    return code_list


#
# Edwin 2026-12-06
#
def convert_patient_equipment_relationship_code_sequence_to_codes(sequence: Sequence, context: Context, indent: int=0) -> list[CodeTuple]:
    """
    Returns the codes corresponding to the codes in the DICOM PatientEquipmentRelationshipCodeSequence items (DICOM CID 21).
    The codes are mapped with DataConverter.dicom_patient_gantry_relationship_code_dict,
    because the PatientGantryRelationshipCodeSequence uses the same DICOM CID 21 Patient Equipment Relationship.
    Parameters:
        - sequence: The DICOM PatientEquipmentRelationshipCodeSequence
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert isinstance(sequence, Sequence)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    code_list: list[CodeTuple] = []

    for item in sequence:

        # The patient-equipment relationship (e.g. headfirst)
        code = convert_code_sequence_item_to_body_position_code(item, DataConverter.dicom_patient_gantry_relationship_code_dict, "PatientEquipmentRelationshipCodeSequence", context, indent=indent+2)
        if code is not None:
            code_list.append(code)

    logger.debug(" "*(indent+0) + f"Converted DICOM PatientEquipmentRelationshipCodeSequence to the codes: '{code_list}'")

    return code_list


#
# Edwin 2026-12-05
#
def convert_code_sequence_item_to_body_position_code(
        dataset: Dataset,
        mapping: Mapping[tuple[str, str], CodeTuple],
        sequence_name: str,
        context: Context,
        indent: int=0
    ) -> CodeTuple|None:
    """
    Returns the code for SPHN BodyPosition corresponding to the code in a DICOM PatientOrientationCodeSequence, 
    PatientOrientationModifierCodeSequence, PatientGantryRelationshipCodeSequence or PatientEquipmentRelationshipCodeSequence item.
    The code is mapped with the given mapping dictionary (e.g. DataConverter.dicom_patient_orientation_code_dict).
    Parameters:
        - dataset: The DICOM code sequence item (Dataset)
        - mapping: The mapping dictionary: (DICOM coding scheme designator, code value) -> (coding scheme designator, code value, description)
        - sequence_name: The name of the DICOM code sequence (for logging)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(mapping, Mapping)
    assert is_valid_string(sequence_name)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    # Get the coded info from DICOM
    coding_scheme_designator = get_coding_scheme_designator_from_dicom(dataset, context, indent=indent+2)
    code_value = get_code_value_from_dicom(dataset, context, indent=indent+2)
    code_descr = get_code_meaning_from_dicom(dataset, context, indent=indent+2)

    if coding_scheme_designator is None or code_value is None:
        logger.debug(" "*(indent+0) + f"DICOM {sequence_name} item has no coding scheme designator or code value")
        return None

    # Map the DICOM code to the code for SPHN BodyPosition
    # (older DICOM data may use "SNM3" instead of "SRT"; the case is kept, as some DataConverter mappings use mixed case designators, e.g. "NCIt")
    result = mapping.get((get_lookup_coding_scheme_designator(coding_scheme_designator), code_value), None)

    if result is None:
        logger.warning(" "*(indent+0) + f"DICOM {sequence_name} item code '{(coding_scheme_designator, code_value, code_descr)}' could not be mapped to a known code")
        return None

    assert isinstance(result, tuple) and len(result) == 3 and all(is_valid_string(item) for item in result)

    logger.debug(" "*(indent+0) + f"Successfully mapped the DICOM coding: '{(coding_scheme_designator, code_value, code_descr)}' to the coding: '{result}'")

    return result


#
# Edwin 2026-12-05
#
def create_sphn_body_position(code: CodeTuple, context: Context, indent: int=0) -> SPHNBodyPosition:
    """
    Returns an SPHN BodyPosition object with the given code
    Parameters:
        - code: The code tuple (coding scheme designator, code value, description)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert isinstance(code, tuple) and len(code) == 3 and all(is_valid_string(item) for item in code)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    assert context.data_store is not None
    data_store = context.data_store
    sphn_schema = context.sphn_schema

    coding_scheme_designator, code_value, code_descr = code

    sphn_code = SPHNCode(
        sphn_schema=sphn_schema,
        has_coding_system_and_version=coding_scheme_designator,
        has_identifier=code_value,
        has_name=code_descr
    )

    sphn_body_position = SPHNBodyPosition(
        sphn_schema=sphn_schema,
        has_code=sphn_code,
        has_subject_pseudo_identifier=data_store.sphn_subject_pseudo_identifier,
        has_source_system_list=[data_store.sphn_source_system]
    )

    context.logger.debug(" "*(indent+0) + f"Created SPHN BodyPosition with code: '{code}'")

    return sphn_body_position


# -----------------------------------------------------------------------------------------------------------------
# DICOM tag reading functions for SPHN ImagingProcedure metadata
# -----------------------------------------------------------------------------------------------------------------

#
# Edwin 2026-11-11
#
def get_series_date_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> str|None:
    """
    Returns the value corresponding to the value of the DICOM SeriesDate tag
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:	                (0008,0021)
    # Type:	                Optional (3)
    # Keyword:              SeriesDate
    # Value Multiplicity:   1
    # Value Representation: Date (DA)

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    # Get the value of the DICOM SeriesDate tag
    value = dataset.get("SeriesDate", None)

    if value is None:
        logger.debug(" "*(indent+0) + "DICOM SeriesDate tag was not found")  
        return None

    # Convert value to str and trim whitespace
    try:
        value_str = str(value).strip()
    except (ValueError, TypeError):
        logger.warning(" "*(indent+0) + "DICOM SeriesDate tag value could not be converted to str")
        return None

    if not value_str:
        logger.debug(" "*(indent+0) + "DICOM SeriesDate tag contains only whitespace")
        return None

    return value_str


#
# Edwin 2026-11-11
#
def get_series_time_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> str|None:
    """
    Returns the value corresponding to the value of the DICOM SeriesTime tag
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:	                (0008,0031)
    # Type:	                Optional (3)
    # Keyword:              SeriesTime
    # Value Multiplicity:   1
    # Value Representation: Time (TM)

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    # Get the value of the DICOM SeriesTime tag
    value = dataset.get("SeriesTime", None)

    if value is None:
        logger.debug(" "*(indent+0) + "DICOM SeriesTime tag was not found")  
        return None

    # Convert value to str and trim whitespace
    try:
        value_str = str(value).strip()
    except (ValueError, TypeError):
        logger.warning(" "*(indent+0) + "DICOM SeriesTime tag value could not be converted to str")
        return None

    if not value_str:
        logger.debug(" "*(indent+0) + "DICOM SeriesTime tag contains only whitespace")
        return None

    return value_str


#
# Edwin 2026-11-11
#
def get_series_description_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> str|None:
    """
    Returns the value corresponding to the value of the DICOM SeriesDescription tag
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:	                (0008,103E)
    # Type:	                Optional (3)
    # Keyword:              SeriesDescription
    # Value Multiplicity:   1
    # Value Representation: Long String (LO)

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    # Get the value of the DICOM SeriesDescription tag
    value = dataset.get("SeriesDescription", None)

    if value is None:
        logger.debug(" "*(indent+0) + "DICOM SeriesDescription tag was not found")  
        return None

    assert isinstance(value, str)

    # Remove whitespace
    value_str = value.strip()

    if not value_str:
        logger.debug(" "*(indent+0) + "DICOM SeriesDescription tag contains only whitespace")
        return None

    return value_str


#
# Edwin 2026-11-11
#
def get_protocol_name_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> str|None:
    """
    Returns the value corresponding to the value of the DICOM ProtocolName tag
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:	                (0018,1030)
    # Type:	                Optional (3)
    # Keyword:              ProtocolName
    # Value Multiplicity:   1
    # Value Representation: Long String (LO)

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    # Get the value of the DICOM ProtocolName tag
    value = dataset.get("ProtocolName", None)

    if value is None:
        logger.debug(" "*(indent+0) + "DICOM ProtocolName tag was not found")  
        return None

    assert isinstance(value, str)

    # Remove whitespace
    value_str = value.strip()

    if not value_str:
        logger.debug(" "*(indent+0) + "DICOM ProtocolName tag contains only whitespace")
        return None

    return value_str



#
# Edwin 2026-12-05
#
def get_patient_position_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> str|None:
    """
    Returns the value corresponding to the value of the DICOM PatientPosition tag
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:	                (0018,5100)
    # Type:	                Conditionally Required, Empty if Unknown (2C)
    #                       Required for CT, MR, Enhanced CT, Enhanced MR, Enhanced Color MR and MR Spectroscopy 
    #                       when the PatientOrientationCodeSequence (0054,0410) is not present
    # Keyword:              PatientPosition
    # Value Multiplicity:   1
    # Value Representation: Code String (CS)

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    # Get the value of the DICOM PatientPosition tag
    value = dataset.get("PatientPosition", None)

    if value is None:
        logger.debug(" "*(indent+0) + "DICOM PatientPosition tag was not found")  
        return None

    assert isinstance(value, str)

    # Remove whitespace
    value_str = value.strip()

    if not value_str:
        logger.debug(" "*(indent+0) + "DICOM PatientPosition tag contains only whitespace")
        return None

    return value_str


#
# Edwin 2026-12-05
#
def get_patient_orientation_code_sequence_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> Sequence|None:
    """
    Returns the DICOM PatientOrientationCodeSequence
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:	                (0054,0410)
    # Type:	                Required, Empty if Unknown (2) in the NM/PET Patient Orientation Module
    # Keyword:              PatientOrientationCodeSequence
    # Value Multiplicity:   1
    # Value Representation: Sequence (SQ)
    # Note: Zero or one item, with a code from DICOM CID 19 Patient Orientation
    #       and a nested PatientOrientationModifierCodeSequence (0054,0412)

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    # Get the value of the DICOM PatientOrientationCodeSequence tag
    value = dataset.get("PatientOrientationCodeSequence", None)

    if value is None:
        logger.debug(" "*(indent+0) + "DICOM PatientOrientationCodeSequence tag was not found")  
        return None

    if not isinstance(value, Sequence):
        logger.warning(" "*(indent+0) + "DICOM PatientOrientationCodeSequence tag is not a sequence")
        return None

    if len(value) == 0:
        logger.debug(" "*(indent+0) + "DICOM PatientOrientationCodeSequence tag is empty")
        return None

    return value


#
# Edwin 2026-12-05
#
def get_patient_orientation_modifier_code_sequence_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> Sequence|None:
    """
    Returns the DICOM PatientOrientationModifierCodeSequence
    Parameters:
        - dataset: The DICOM PatientOrientationCodeSequence item (Dataset)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:	                (0054,0412)
    # Type:	                Conditionally Required (1C), nested in a PatientOrientationCodeSequence (0054,0410) item
    # Keyword:              PatientOrientationModifierCodeSequence
    # Value Multiplicity:   1
    # Value Representation: Sequence (SQ)
    # Note: Only a single item, with a code from DICOM CID 20 Patient Orientation Modifier

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    # Get the value of the DICOM PatientOrientationModifierCodeSequence tag
    value = dataset.get("PatientOrientationModifierCodeSequence", None)

    if value is None:
        logger.debug(" "*(indent+0) + "DICOM PatientOrientationModifierCodeSequence tag was not found")  
        return None

    if not isinstance(value, Sequence):
        logger.warning(" "*(indent+0) + "DICOM PatientOrientationModifierCodeSequence tag is not a sequence")
        return None

    if len(value) == 0:
        logger.debug(" "*(indent+0) + "DICOM PatientOrientationModifierCodeSequence tag is empty")
        return None

    return value


#
# Edwin 2026-12-05
#
def get_patient_gantry_relationship_code_sequence_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> Sequence|None:
    """
    Returns the DICOM PatientGantryRelationshipCodeSequence
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:	                (0054,0414)
    # Type:	                Required, Empty if Unknown (2) in the NM/PET Patient Orientation Module
    # Keyword:              PatientGantryRelationshipCodeSequence
    # Value Multiplicity:   1
    # Value Representation: Sequence (SQ)
    # Note: Zero or one item, with a code from DICOM CID 21 Patient Equipment Relationship

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    # Get the value of the DICOM PatientGantryRelationshipCodeSequence tag
    value = dataset.get("PatientGantryRelationshipCodeSequence", None)

    if value is None:
        logger.debug(" "*(indent+0) + "DICOM PatientGantryRelationshipCodeSequence tag was not found")  
        return None

    if not isinstance(value, Sequence):
        logger.warning(" "*(indent+0) + "DICOM PatientGantryRelationshipCodeSequence tag is not a sequence")
        return None

    if len(value) == 0:
        logger.debug(" "*(indent+0) + "DICOM PatientGantryRelationshipCodeSequence tag is empty")
        return None

    return value


#
# Edwin 2026-12-06
#
def get_patient_equipment_relationship_code_sequence_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> Sequence|None:
    """
    Returns the DICOM PatientEquipmentRelationshipCodeSequence
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:	                (3010,0030)
    # Type:	                Required (1) in the Enhanced Patient Orientation Module (C.7.6.30),
    #                       through the Patient Orientation and Equipment Relationship Macro (Table 10-15a)
    #                       The module is optional (U) in the CT Image, Enhanced CT Image and Legacy Converted Enhanced CT Image IODs,
    #                       and is also used in some RT IODs
    # Keyword:              PatientEquipmentRelationshipCodeSequence
    # Value Multiplicity:   1
    # Value Representation: Sequence (SQ)
    # Note: Only a single item, with a code from DICOM CID 21 Patient Equipment Relationship

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    # Get the value of the DICOM PatientEquipmentRelationshipCodeSequence tag
    value = dataset.get("PatientEquipmentRelationshipCodeSequence", None)

    if value is None:
        logger.debug(" "*(indent+0) + "DICOM PatientEquipmentRelationshipCodeSequence tag was not found")
        return None

    if not isinstance(value, Sequence):
        logger.warning(" "*(indent+0) + "DICOM PatientEquipmentRelationshipCodeSequence tag is not a sequence")
        return None

    if len(value) == 0:
        logger.debug(" "*(indent+0) + "DICOM PatientEquipmentRelationshipCodeSequence tag is empty")
        return None

    return value
