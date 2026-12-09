"""
dicom_instance_reader.py:
    Part of the example dicom2sphn package.
    It contains functions for reading DICOM Instance level metadata (metadata that applies to all frames of an instance)
    for the SPHN ImagingFrame concept.
"""

import pydicom
from pydicom import Dataset

from .context import Context
from .data_converter import DataConverter
from .tools import (
    combine_dicom_date_and_time,
    complete_dicom_datetime,
    get_dicom_timezone,
    is_clean_string,
    is_valid_string,
)

type SPHN_ImagingFrame_type_ValueSet_Member = str


#
# Edwin 2026-12-07
#
def get_instance_metadata_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> None:
    """
    Get the instance level metadata related to SPHN ImagingFrame from the dataset
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Checks
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent, int) and indent>=0

    logger = context.logger
    data_store = context.data_store

    # -------------------------------------------------------------------------------------------------------------

    #
    # ImageType
    #

    # Only read when not yet read for this instance (the list is reset to None for every instance)
    if data_store.image_types_sphn_valueset_members_list is None:

        type_list = get_image_type_list_from_dicom(dataset, context, indent=indent+2)

        # Set to an (empty) list, so the ImageType is not read again for this instance
        data_store.image_types_sphn_valueset_members_list = []

        if type_list is not None:

            assert len(type_list) > 0

            # Add only unique values
            for type_item in type_list:
                if type_item not in data_store.image_types_sphn_valueset_members_list:
                    data_store.image_types_sphn_valueset_members_list.append(type_item)

            logger.debug(" "*(indent+0) + "Found SPHN ImagingFrame_type ValueSet member list from ImageType:" +
                         f" '{data_store.image_types_sphn_valueset_members_list}'")
        else:
            logger.debug(" "*(indent+0) + "No SPHN ImagingFrame_type ValueSet members found from ImageType")

    # -------------------------------------------------------------------------------------------------------------

    #
    # Timezone
    #

    # DICOM dates and times are local times: get the timezone (TimezoneOffsetFromUTC or the configured local timezone)
    assert context.local_timezone is not None
    dicom_timezone = get_dicom_timezone(dataset, context.local_timezone, logger, indent=indent+2)

    #
    # AcquisitionDateTime
    #

    if data_store.acquisition_start_datetime is None:

        acquisition_datetime_str = get_acquisition_datetime_from_dicom(dataset, context, indent=indent+2)
        
        if acquisition_datetime_str is not None:

            assert isinstance(acquisition_datetime_str, str)

            logger.debug(" "*(indent+0) + f"AcquisitionDateTime string from DICOM: '{acquisition_datetime_str}'")

            # Convert the AcquisitionDateTime string into a complete DICOM datetime (DT) object
            # - acquisition datetime is completed by filling in missing components for Month, Day, Hour, Minute, Second
            acquisition_datetime_obj = complete_dicom_datetime(acquisition_datetime_str, dicom_timezone, logger=logger, indent=indent+2)

            if acquisition_datetime_obj is not None:
                # Set the acquisition start datetime in the data store
                data_store.acquisition_start_datetime = acquisition_datetime_obj

                logger.debug(" "*(indent+2) + f"AcquisitionDateTime: '{acquisition_datetime_obj!s}'")
            else:
                logger.debug(" "*(indent+2) + "AcquisitionDateTime could not be created")
        else:
            logger.debug(" "*(indent+0) + "AcquisitionDateTime not found")

    # 
    # AcquisitionDate and AcquisitionTime
    #
    
    if data_store.acquisition_start_datetime is None:

        # Date
        acquisition_date = get_acquisition_date_from_dicom(dataset, context, indent=indent+2)
        
        if acquisition_date is not None:
            assert isinstance(acquisition_date, str)
            logger.debug(" "*(indent+0) + f"AcquisitionDate string from DICOM: '{acquisition_date}'")
        else:
            logger.debug(" "*(indent+0) + "AcquisitionDate not found")

        # Time
        acquisition_time = get_acquisition_time_from_dicom(dataset, context, indent=indent+2)
        
        if acquisition_time is not None:
            assert isinstance(acquisition_time, str)
            logger.debug(" "*(indent+0) + f"AcquisitionTime string from DICOM: '{acquisition_time}'")
        else:
            logger.debug(" "*(indent+0) + "AcquisitionTime not found")

        # Combine AcquisitionDate and AcquisitionTime
        acquisition_start_datetime_obj = None
        if acquisition_date and acquisition_time:

            # Combine the AcquisitionDate and AcquisitionTime strings into a single complete DICOM datetime (DT) object
            # - acquisition datetime is completed by filling in missing components for Month, Day, Hour, Minute, Second
            acquisition_start_datetime_obj = combine_dicom_date_and_time(acquisition_date, acquisition_time, dicom_timezone, logger, indent=indent+2)
        
        elif acquisition_date and not acquisition_time:

            # Combine the AcquisitionDate and a missing or empty AcquisitionTime strings into a single complete DICOM datetime (DT) object
            # - acquisition datetime is completed by filling in missing components for Month, Day, Hour, Minute, Second
            acquisition_start_datetime_obj = combine_dicom_date_and_time(acquisition_date, "", dicom_timezone, logger, indent=indent+2)
        else:
            logger.debug(" "*(indent+0) + "Could not combine AcquisitionDate and AcquisitionTime: Acquisition Date not defined")
        
        if acquisition_start_datetime_obj is not None:
            # Set the acquisition start datetime in the data store
            data_store.acquisition_start_datetime = acquisition_start_datetime_obj

            logger.debug(" "*(indent+0) + f"Combined Acquisition Date and Time: '{acquisition_start_datetime_obj!s}'")
        else:
            logger.debug(" "*(indent+0) + "Could not combine AcquisitionDate and AcquisitionTime")

    # -------------------------------------------------------------------------------------------------------------


# -----------------------------------------------------------------------------------------------------------------
# DICOM tag reading functions for SPHN ImagingFrame metadata at instance level
# -----------------------------------------------------------------------------------------------------------------

#
# Edwin 2026-12-07
#
def get_image_type_list_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> list[SPHN_ImagingFrame_type_ValueSet_Member]|None:
    """
    Returns a list with SPHN ImagingFrame_type ValueSet members corresponding to the values of the DICOM ImageType tag
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0008,0008)
    # Keyword:              ImageType
    # Value Representation: Code String (CS)
    # Type:	                Optional (3)
    # Value Multiplicity:   2-n

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = dataset.get("ImageType", None)
    if value is None:
        logger.debug(" "*(indent+0) + "DICOM ImageType tag was not found or empty")
        return None

    # It should be a multi-valued tag with at least 2 values
    if not isinstance(value, pydicom.multival.MultiValue) or len(value) < 2:
        logger.warning(" "*(indent+0) + "DICOM ImageType tag has an unknown format")
        return None

    return convert_dicom_type_values_to_sphn_imagingframe_type_list(value, "ImageType", context, indent=indent)


#
# Edwin 2026-12-06
#
def convert_dicom_type_values_to_sphn_imagingframe_type_list(
        value: pydicom.multival.MultiValue,
        keyword: str,
        context: Context,
        indent: int=0
    ) -> list[SPHN_ImagingFrame_type_ValueSet_Member]|None:
    """
    Returns a list with unique SPHN ImagingFrame_type ValueSet members corresponding to the values of
        a DICOM ImageType or FrameType tag
    Parameters:
        - value: The multi-valued value of the DICOM ImageType or FrameType tag
        - keyword: The DICOM keyword of the tag (used for logging), e.g. "ImageType" or "FrameType"
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert isinstance(value, pydicom.multival.MultiValue)
    assert is_valid_string(keyword)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger
    data_store = context.data_store
    sphn_schema = context.sphn_schema

    # Set initial value
    type_value_set_member_list = []

    # For each value in the multi-value list
    for value_item in value:

        if not isinstance(value_item, str):
            logger.warning(" "*(indent+0) + f"DICOM {keyword} tag value-item has an unknown format")
            continue

        # Remove whitespace
        type_item = value_item.strip()

        # Check if not empty
        if len(type_item) == 0:
            logger.debug(" "*(indent+0) + f"DICOM {keyword} tag value-item contains only whitespace")
            continue

        # Convert to SPHN ImagingFrame_type ValueSet member (using lower case key)
        type_value_set_member = DataConverter.dicom_image_and_frame_type_dict_lower_case_key.get(type_item.lower(), None)

        if type_value_set_member is None:
            logger.debug(" "*(indent+0) + f"DICOM {keyword} tag value-item: '{type_item}' could not be converted to a corresponding SPHN ImagingFrame_type ValueSet member.")
            data_store.add_skipped_frame_type_to_dict(type_item)
            continue

        # Check if it is a valid SPHN ImagingFrame_type ValueSet member
        assert is_clean_string(type_value_set_member)
        assert sphn_schema.is_sphn_imaging_frame_type_value_set_member(type_value_set_member)

        # Add to the list (unique values only)
        if type_value_set_member not in type_value_set_member_list:
            type_value_set_member_list.append(type_value_set_member)

    return type_value_set_member_list if len(type_value_set_member_list)>0 else None


#
# Edwin 2026-10-13
#
def get_acquisition_date_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> str|None:
    """
    Returns the value corresponding to the value of the DICOM AcquisitionDate tag
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0008,0022)
    # Type:	                Optional (3)
    # Keyword:              AcquisitionDate
    # Value Multiplicity:   1
    # Value Representation: Date (DA)

    # Note:
    # The DICOM date format is specified in the DICOM standard as Date (DA) in:
    # https://dicom.nema.org/medical/dicom/current/output/chtml/part05/sect_6.2.html

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    # Get the value of the DICOM AcquisitionDate tag
    aq_date = dataset.get("AcquisitionDate", None)

    if aq_date is None:
        logger.debug(" "*(indent+0) + "DICOM AcquisitionDate tag was not found or empty")  
        return None

    # Convert a possible DICOM DA object to a string representation
    aq_date_str = str(aq_date)

    return aq_date_str


#
# Edwin 2026-10-13
#
def get_acquisition_time_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> str|None:
    """
    Returns the value corresponding to the value of the DICOM AcquisitionTime tag
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Keyword:              AcquisitionTime
    # Tag:                  (0008,0032)
    # Value Representation: Time (TM)
    # Type:	                Optional (3)
    # Value Multiplicity:   1

    # Note:
    # The DICOM time format is specified in the DICOM standard as Time (TM) in:
    # https://dicom.nema.org/medical/dicom/current/output/chtml/part05/sect_6.2.html

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    # Get the value of the DICOM AcquisitionTime tag
    aq_time = dataset.get("AcquisitionTime", None)

    if aq_time is None:
        logger.debug(" "*(indent+0) + "DICOM AcquisitionTime tag was not found or empty")  
        return None

    # Convert a possible DICOM TM object to a string representation
    aq_time_str = str(aq_time)

    # The string could be in various DICOM TM formats such as HHMMSS.frac, HHMMSS, HHMM, or HH
    # if len(aq_time_str)<6:
    #     logger.debug(" "*(indent+0) + f"DICOM AcquisitionTime string shorter than expected (6 char) HHMMSS format: '{aq_time_str}'. Padding with zeros.")
    #     aq_time_str = aq_time_str.ljust(6, '0')

    return aq_time_str


#
# Edwin 2026-10-13
#
def get_acquisition_datetime_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> str|None:
    """
    Returns the value corresponding to the value of the DICOM AcquisitionDateTime tag
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Keyword:              AcquisitionDateTime
    # Tag:                  (0008,002A)
    # Value Representation: DateTime (DT)
    # Type:	                Optional (3)
    # Value Multiplicity:   1

    # Note:
    # The DICOM datetime format is specified in the DICOM standard as Date Time (DT) in:
    # https://dicom.nema.org/medical/dicom/current/output/chtml/part05/sect_6.2.html

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    # Get the value of the DICOM AcquisitionDateTime tag
    dt_obj = dataset.get("AcquisitionDateTime", None)

    if dt_obj is None:
        logger.debug(" "*(indent+0) + "DICOM AcquisitionDateTime tag was not found or empty")  
        return None

    # Convert a possible DICOM DT object to a string representation
    dt_str = str(dt_obj)

    return dt_str
