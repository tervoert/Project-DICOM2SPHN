"""
dicom_frame_datetime_reader.py:
    Part of the example dicom2sphn package.
    It contains the functions that read the acquisition start datetime and duration of a frame from DICOM, and create
    the start and end datetime of the SPHN ImagingFrame (and its CT, MR, PET and X-ray child concepts).
    The datetimes are only read when add_only_unique_sphn_imaging_frames is false, as they make almost every frame unique.
    See docs/Frame-DateTime.md.
"""
from datetime import datetime, timedelta, tzinfo

from pydicom import Dataset
from pydicom.sequence import Sequence

from .context import Context
from .tools import complete_dicom_datetime, is_valid_string

type FrameDateTimeDuration = tuple[datetime|None, float|None]   # (start datetime, duration in seconds)


# -----------------------------------------------------------------------------------------------------------------
# Create the SPHN ImagingFrame start and end datetime
# -----------------------------------------------------------------------------------------------------------------

#
# Edwin 2026-12-13
#
def create_frame_start_and_end_datetime(frame_number: int, context: Context, indent: int=0) -> tuple[datetime|None, datetime|None]:
    """
    Returns the (start datetime, end datetime) of the current frame, each None if not available, from the values in the data_store.
    The start datetime and the duration are taken from the same level, in order of preference:
        1. PerFrame:  PerFrameFunctionalGroupsSequence > FrameContentSequence > FrameAcquisitionDateTime and FrameAcquisitionDuration
        2. Shared:    SharedFunctionalGroupsSequence > FrameContentSequence > FrameAcquisitionDateTime and FrameAcquisitionDuration
        3. Instance:  AcquisitionDateTime (or AcquisitionDate and AcquisitionTime) and AcquisitionDuration; only for
                      single-frame instances and the first frame of a multi-frame instance (start), and only for single-frame
                      instances (end), as these describe the acquisition of the whole instance.
    A PerFrame or Shared duration without a start datetime at the same level is combined with the first available start datetime
    of a frame level (PerFrame, then Shared). The end datetime is the start datetime plus the duration.
    Returns (None, None) when add_only_unique_sphn_imaging_frames is true.
    Parameters:
        - frame_number: The frame number (1-based index)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """
    # Check
    assert isinstance(frame_number, int) and frame_number>0
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger
    data_store = context.data_store

    if context.add_only_unique_sphn_imaging_frames:
        return None, None

    perframe_start, perframe_duration = data_store.perframe_frame_acquisition_datetime_duration or (None, None)
    shared_start, shared_duration = data_store.shared_frame_acquisition_datetime_duration or (None, None)

    start_datetime: datetime|None = None
    duration: float|None = None
    level: str|None = None

    # 1. and 2. Frame level (Frame Content macro)
    if perframe_start is not None or shared_start is not None:
        start_datetime, level = (perframe_start, "PerFrame") if perframe_start is not None else (shared_start, "Shared frame")
        duration = perframe_duration if perframe_duration is not None else shared_duration

    # 3. Instance level
    elif data_store.acquisition_start_datetime is not None:

        if data_store.number_of_frames_in_instance <= 1 or frame_number == 1:
            start_datetime, level = data_store.acquisition_start_datetime, "Instance level"
            if data_store.number_of_frames_in_instance <= 1:
                duration = data_store.instance_level_acquisition_duration
        else:
            logger.debug(" "*(indent+0) + f"No frame acquisition datetime for frame {frame_number}: the instance level AcquisitionDateTime"
                                          " is only used for the first frame of a multi-frame instance")

    if start_datetime is None:
        logger.debug(" "*(indent+0) + "No frame start datetime available")
        return None, None

    end_datetime = start_datetime + timedelta(seconds=duration) if duration is not None else None

    logger.debug(" "*(indent+0) + f"Using {level} frame start datetime: '{start_datetime.isoformat()}'" +
                 (f", duration {duration} s, end datetime: '{end_datetime.isoformat()}'" if end_datetime is not None else ", no end datetime"))

    return start_datetime, end_datetime


# -----------------------------------------------------------------------------------------------------------------
# DICOM tag reading functions
# -----------------------------------------------------------------------------------------------------------------

#
# Edwin 2026-12-13
#
def get_frame_content_dataset_from_functional_group_item(
        functional_group_item: Dataset,
        functional_group_keyword: str,
        context: Context,
        indent: int=0
    ) -> Dataset|None:
    """
    Returns the DICOM FrameContentSequence item (Dataset) of a Shared or Per-Frame functional group item, or None if not available.
    Parameters:
        - functional_group_item: An item of the SharedFunctionalGroupsSequence or PerFrameFunctionalGroupsSequence
        - functional_group_keyword: The keyword of the functional groups sequence (used for logging)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0020,9111)
    # Keyword:              FrameContentSequence
    # Value Representation: Sequence (SQ)
    # Type:	                Required (1) in the Frame Content macro
    # Value Multiplicity:   1 (exactly one item)

    # Location:
    #   [Shared|PerFrame]FunctionalGroupsSequence > FrameContentSequence > FrameAcquisitionDateTime (0018,9074)
    #                                                                    > FrameAcquisitionDuration (0018,9220)

    # Note:
    #   The Frame Content macro is normally in the PerFrame functional groups of enhanced multi-frame instances.

    # Check
    assert isinstance(functional_group_item, Dataset)
    assert is_valid_string(functional_group_keyword)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = functional_group_item.get("FrameContentSequence", None)
    if value is None:
        logger.debug(" "*(indent+0) + f"DICOM {functional_group_keyword} > FrameContentSequence tag was not found or empty")
        return None

    # It should be a sequence with exactly one item
    if not isinstance(value, Sequence) or len(value) != 1:
        logger.warning(" "*(indent+0) + f"DICOM {functional_group_keyword} > FrameContentSequence tag has an unknown format")
        return None

    item = value[0]
    if not isinstance(item, Dataset):
        logger.warning(" "*(indent+0) + f"DICOM {functional_group_keyword} > FrameContentSequence item has an unknown format")
        return None

    return item


#
# Edwin 2026-12-13
#
def get_frame_acquisition_datetime_and_duration_from_dicom(
        frame_content_dataset: Dataset,
        level: str,
        dicom_timezone: tzinfo,
        context: Context,
        indent: int=0
    ) -> FrameDateTimeDuration:
    """
    Returns the (FrameAcquisitionDateTime, FrameAcquisitionDuration in seconds) of a FrameContentSequence item, each None if not available.
    Parameters:
        - frame_content_dataset: The FrameContentSequence item
        - level: The level of the values (used for logging), e.g. "PerFrame" or "Shared frame"
        - dicom_timezone: The timezone of the DICOM datetimes without a timezone offset (see get_dicom_timezone())
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0018,9074)
    # Keyword:              FrameAcquisitionDateTime
    # Value Representation: DateTime (DT)
    # Type:	                Required if Frame Type (0008,9007) Value 1 is ORIGINAL (1C), may be present otherwise

    # Tag:                  (0018,9220)
    # Keyword:              FrameAcquisitionDuration
    # Value Representation: Floating Point Double (FD)
    # Unit:                 milliseconds
    # Type:	                Required if Frame Type (0008,9007) Value 1 is ORIGINAL (1C), may be present otherwise

    # Check
    assert isinstance(frame_content_dataset, Dataset)
    assert is_valid_string(level)
    assert isinstance(dicom_timezone, tzinfo)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    # FrameAcquisitionDateTime
    start_datetime: datetime|None = None

    value = frame_content_dataset.get("FrameAcquisitionDateTime", None)
    if value is not None and str(value).strip():
        start_datetime = complete_dicom_datetime(str(value), dicom_timezone, logger=logger, indent=indent)
        if start_datetime is None:
            logger.warning(" "*(indent+0) + f"DICOM {level} FrameAcquisitionDateTime '{value}' is not a valid DICOM datetime")
    else:
        logger.debug(" "*(indent+0) + f"DICOM {level} FrameAcquisitionDateTime tag was not found or empty")

    # FrameAcquisitionDuration (milliseconds)
    duration_ms = get_duration_from_dicom(frame_content_dataset, "FrameAcquisitionDuration", f"{level} ", context, indent=indent)
    duration = duration_ms / 1000.0 if duration_ms is not None else None

    logger.debug(" "*(indent+0) + f"{level} FrameAcquisitionDateTime: '{start_datetime}', FrameAcquisitionDuration: '{duration}' s")

    return start_datetime, duration


#
# Edwin 2026-12-13
#
def get_acquisition_duration_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> float|None:
    """
    Returns the value of the DICOM AcquisitionDuration tag in seconds, or None if not available.
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0018,9073)
    # Keyword:              AcquisitionDuration
    # Value Representation: Floating Point Double (FD)
    # Unit:                 seconds
    # Type:	                Optional (3) in the CT, MR and PET Image modules, Required (1C/2C) in the enhanced CT, MR and PET modules

    return get_duration_from_dicom(dataset, "AcquisitionDuration", "", context, indent=indent)


#
# Edwin 2026-12-13
#
def get_duration_from_dicom(dataset: Dataset, keyword: str, level_prefix: str, context: Context, indent: int=0) -> float|None:
    """
    Returns the non-negative numeric value of a DICOM duration tag (in the unit of the tag), or None if not available or invalid.
    Parameters:
        - dataset: The DICOM Dataset that contains the tag
        - keyword: The DICOM keyword, e.g. "AcquisitionDuration" or "FrameAcquisitionDuration"
        - level_prefix: A prefix for logging, e.g. "PerFrame " or ""
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """
    assert isinstance(dataset, Dataset)
    assert is_valid_string(keyword)
    assert isinstance(level_prefix, str)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = dataset.get(keyword, None)
    if value is None or (isinstance(value, str) and not value.strip()):
        logger.debug(" "*(indent+0) + f"DICOM {level_prefix}{keyword} tag was not found or empty")
        return None

    try:
        duration = float(value)
    except (TypeError, ValueError):
        logger.warning(" "*(indent+0) + f"DICOM {level_prefix}{keyword} tag value '{value}' is not a number")
        return None

    if duration != duration or duration < 0 or duration == float("inf"):
        logger.warning(" "*(indent+0) + f"DICOM {level_prefix}{keyword} tag value '{value}' is not a valid duration")
        return None

    return duration
