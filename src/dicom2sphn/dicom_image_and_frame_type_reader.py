"""
dicom_image_and_frame_type_reader.py:
    Part of the example dicom2sphn package.
    It contains the functions for reading the DICOM Image Type (0008,0008) and Frame Type (0008,9007) for the SPHN ImagingFrame type.
    See docs/Image-and-Frame-Type.md.
"""

import pydicom
from pydicom import Dataset
from pydicom.sequence import Sequence

from .context import Context
from .data_converter import (
    DataConverter,
    normalize_dicom_term,
)
from .tools import (
    is_clean_string,
    is_valid_string,
)

type SPHN_ImagingFrame_type_ValueSet_Member = str

#
# Edwin 2026-12-07
#
# The functional group macros that contain the FrameType tag, per (enhanced) modality
FRAME_TYPE_SEQUENCE_KEYWORDS: tuple[str, ...] = (
    "MRImageFrameTypeSequence",                     #   - MR Image Frame Type Sequence                      (0018,9226)
    "CTImageFrameTypeSequence",                     #   - CT Image Frame Type Sequence                      (0018,9329)
    "PETFrameTypeSequence",                         #   - PET Frame Type Sequence                           (0018,9751)
    "FramePixelDataPropertiesSequence",             #   - Frame Pixel Data Properties Sequence              (0028,9443) # X-rax related like: Enhanced XRF Image CIOD
    "MRSpectroscopyFrameTypeSequence",              #   - MR Spectroscopy Frame Type Sequence               (0018,9227)
    "ParametricMapFrameTypeSequence",               #   - Parametric Map Frame Type Sequence                (0040,9092)
    "USImageDescriptionSequence",                   #   - US Image Description Sequence                     (0018,9806)
    "XRay3DFrameTypeSequence",                      #   - X-Ray 3D Frame Type Sequence                      (0018,9504)
    "RTImageFrameGeneralContentSequence",           #   - RT Image Frame General Content Sequence           (3002,0102)
    "ConfocalMicroscopyImageFrameTypeSequence",     #   - Confocal Microscopy Image Frame Type Sequence     (0048,0116)
    "WholeSlideMicroscopyImageFrameTypeSequence",   #   - Whole Slide Microscopy Image Frame Type Sequence  (0040,0710)
    "IntravascularOCTFrameTypeSequence",            #   - Intravascular OCT Frame Type Sequence             (0052,0025)
)


# -----------------------------------------------------------------------------------------------------------------
# Image Type (instance level)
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

        # Convert to SPHN ImagingFrame_type ValueSet member (using the normalized key, e.g. "MAX_IP" -> "maxip")
        type_value_set_member = DataConverter.dicom_image_and_frame_type_dict_normalized_key.get(
            normalize_dicom_term(type_item), None)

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


# -----------------------------------------------------------------------------------------------------------------
# Frame Type (functional groups of enhanced instances)
# -----------------------------------------------------------------------------------------------------------------


#
# Edwin 2026-12-07
#
def get_frame_type_list_from_functional_group_item(
        functional_group_item: Dataset,
        functional_group_keyword: str,
        context: Context,
        indent: int=0
    ) -> tuple[bool, list[SPHN_ImagingFrame_type_ValueSet_Member]|None]:
    """
    Returns a tuple with:
        - True if a DICOM FrameType tag (with a valid format) was found, even if none of its values could be converted, else False
        - a list with unique SPHN ImagingFrame_type ValueSet members corresponding to the values of the DICOM FrameType tag(s)
          found in the frame type sequences (e.g. MRImageFrameTypeSequence) of a Shared or Per-Frame functional group item,
          or None if no values could be converted
    Parameters:
        - functional_group_item: An item of the SharedFunctionalGroupsSequence or PerFrameFunctionalGroupsSequence
        - functional_group_keyword: The keyword of the functional groups sequence (used for logging)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0008,9007)
    # Keyword:              FrameType
    # Value Representation: Code String (CS)
    # Type:	                Required (1)
    # Value Multiplicity:   4

    # Location:
    #   [Shared|PerFrame]FunctionalGroupsSequence > [MR|CT|PET] FrameTypeSequence > FrameType

    # Check
    assert isinstance(functional_group_item, Dataset)
    assert is_valid_string(functional_group_keyword)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    # Set initial values
    frame_type_found = False
    type_value_set_member_list = []

    for frame_type_sequence_keyword in FRAME_TYPE_SEQUENCE_KEYWORDS:

        frame_type_sequence = functional_group_item.get(frame_type_sequence_keyword, None)
        if frame_type_sequence is None:
            continue

        # It should be a sequence with exactly one item
        if not isinstance(frame_type_sequence, Sequence) or len(frame_type_sequence) != 1:
            logger.warning(" "*(indent+0) + f"DICOM {functional_group_keyword} > {frame_type_sequence_keyword} tag has an unknown format")
            continue

        value = frame_type_sequence[0].get("FrameType", None)
        if value is None:
            logger.debug(" "*(indent+0) + f"DICOM {functional_group_keyword} > {frame_type_sequence_keyword} > FrameType tag was not found or empty")
            continue

        # It should be a multi-valued tag with 4 values
        if not isinstance(value, pydicom.multival.MultiValue) or len(value) != 4:
            logger.warning(" "*(indent+0) + f"DICOM {functional_group_keyword} > {frame_type_sequence_keyword} > FrameType tag has an unknown format")
            continue

        frame_type_found = True

        type_list = convert_dicom_type_values_to_sphn_imagingframe_type_list(value, "FrameType", context, indent=indent)
        if type_list is None:
            continue

        # Add to the list (unique values only)
        for type_item in type_list:
            if type_item not in type_value_set_member_list:
                type_value_set_member_list.append(type_item)

    return (frame_type_found, type_value_set_member_list if len(type_value_set_member_list)>0 else None)
