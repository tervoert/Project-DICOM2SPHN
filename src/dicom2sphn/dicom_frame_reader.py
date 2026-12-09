"""
dicom_frame_reader.py: 
    Part of the example dicom2sphn package.
    It contains functions for reading DICOM Frame metadata for the SPHN ImagingFrame concept.
"""

import pydicom
from pydicom import Dataset
from pydicom.sequence import Sequence

from .context import Context
from .dicom_instance_reader import (
    convert_dicom_type_values_to_sphn_imagingframe_type_list,
    create_sphn_pixel_dimensions,
    create_sphn_quantity_for_distance_in_mm,
    create_sphn_quantity_for_number_of_items,
    get_pixel_measures_from_dicom,
)
from .sphn_concepts.sphn_image_dimensions import SPHNImageDimensions
from .sphn_concepts.sphn_pixel_dimensions import SPHNPixelDimensions
from .tools import (
    is_valid_string,
)

type SPHN_ImagingFrame_type_ValueSet_Member = str

#
# Edwin 2026-08-09
# 
def get_frame_metadata_from_dicom(dataset: Dataset, frame_number: int, context: Context, indent: int=0) -> None:
    """
    Get the metadata related to SPHN ImagingFrame from the dataset
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - frame_number: The frame number (1-based index) for single- and multi-frame DICOM instances
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Checks
    assert isinstance(dataset, Dataset)
    assert isinstance(frame_number, int) and frame_number>0
    assert isinstance(context, Context)
    assert isinstance(indent, int) and indent>=0

    logger = context.logger
    data_store = context.data_store

    # -------------------------------------------------------------------------------------------------------------

    #
    # SharedFunctionalGroupsSequence
    # 

    shared_functional_groups_sequence_dataset = get_shared_functional_groups_sequence_dataset_from_dicom(dataset, context, indent=indent)
    
    if shared_functional_groups_sequence_dataset is not None:
        logger.debug(" "*(indent+0) + "Found SharedFunctionalGroupsSequence dataset")
    else:
        logger.debug(" "*(indent+0) + "No SharedFunctionalGroupsSequence dataset found")

    # -------------------------------------------------------------------------------------------------------------

    # 
    # PerFrameFunctionalGroupsSequence
    # 

    per_frame_functional_groups_sequence_dataset = get_perframe_functional_groups_sequence_dataset_from_dicom(dataset, frame_number, context, indent=indent)

    if per_frame_functional_groups_sequence_dataset is not None:
        logger.debug(" "*(indent+0) + f"Found PerFrameFunctionalGroupsSequence dataset for frame {frame_number}")
    else:
        logger.debug(" "*(indent+0) + f"No PerFrameFunctionalGroupsSequence dataset found for frame {frame_number}")


    # -------------------------------------------------------------------------------------------------------------

    # 
    # FrameAcquisitionDateTime
    #

    # ToDo by Edwin:

    # frame_acquisition_datetime_str = self.get_frame_acquisition_datetime_from_dicom_instance(file_dataset, indent=indent)

    # if frame_acquisition_datetime_str is not None:
    #     # Log
    #     logger.debug(" "*(indent+0) + f"FrameAcquisitionDateTime: '{frame_acquisition_datetime_str}'")
    #     logger.debug("")
    # else:
    #     # Log
    #     logger.debug(" "*(indent+0) + f"FrameAcquisitionDateTime not defined")
    #     logger.debug("")

    # -------------------------------------------------------------------------------------------------------------

    #
    # Shared FrameType (multi-frame instances)
    #

    # Only read when not yet read for this instance (the list is reset to None for every instance)
    if data_store.shared_frame_types_sphn_valuesset_members_list is None \
       and shared_functional_groups_sequence_dataset is not None:

        type_list = get_frame_type_list_from_functional_group_item(shared_functional_groups_sequence_dataset, "SharedFunctionalGroupsSequence",context, indent=indent+2)

        # Set to an (empty) list, so the Shared FrameType is not read again for this instance
        data_store.shared_frame_types_sphn_valuesset_members_list = []

        if type_list is not None:

            assert len(type_list) > 0

            # Add only unique values
            for type_item in type_list:
                if type_item not in data_store.shared_frame_types_sphn_valuesset_members_list:
                    data_store.shared_frame_types_sphn_valuesset_members_list.append(type_item)

            logger.debug(" "*(indent+0) + "Found SPHN ImagingFrame_type ValueSet member list from Shared FrameType:" +
                         f" '{data_store.shared_frame_types_sphn_valuesset_members_list}'")
        else:
            logger.debug(" "*(indent+0) + "No SPHN ImagingFrame_type ValueSet members found from Shared FrameType")

    #
    # PerFrame FrameType (multi-frame instances)
    #

    # Only read when not yet read for this frame (the list is reset to None for every frame)
    if data_store.perframe_frame_types_sphn_valuesset_members_list is None \
       and per_frame_functional_groups_sequence_dataset is not None:

        type_list = get_frame_type_list_from_functional_group_item(per_frame_functional_groups_sequence_dataset, "PerFrameFunctionalGroupsSequence", context, indent=indent+2)

        # Set to an (empty) list, so the PerFrame FrameType is not read again for this frame
        data_store.perframe_frame_types_sphn_valuesset_members_list = []

        if type_list is not None:

            assert len(type_list) > 0

            # Add only unique values
            for type_item in type_list:
                if type_item not in data_store.perframe_frame_types_sphn_valuesset_members_list:
                    data_store.perframe_frame_types_sphn_valuesset_members_list.append(type_item)

            logger.debug(" "*(indent+0) + "Found SPHN ImagingFrame_type ValueSet member list from PerFrame FrameType:" +
                         f" '{data_store.perframe_frame_types_sphn_valuesset_members_list}'")
        else:
            logger.debug(" "*(indent+0) + "No SPHN ImagingFrame_type ValueSet members found from PerFrame FrameType")

    # -------------------------------------------------------------------------------------------------------------

    #
    # Shared PixelMeasures (multi-frame instances)
    #

    # Only read once per instance (the values and the flag are reset for every instance)
    if not data_store.shared_frame_pixel_measures_read:

        data_store.shared_frame_pixel_measures_read = True

        if shared_functional_groups_sequence_dataset is not None:

            pixel_measures_dataset = get_pixel_measures_dataset_from_functional_group_item(
                shared_functional_groups_sequence_dataset, "SharedFunctionalGroupsSequence", context, indent=indent+2)

            if pixel_measures_dataset is not None:
                (
                    data_store.shared_frame_pixel_spacing,
                    data_store.shared_frame_slice_thickness,
                    data_store.shared_frame_spacing_between_slices
                ) = get_pixel_measures_from_dicom(pixel_measures_dataset, "Shared frame", context, indent=indent+2)

    #
    # PerFrame PixelMeasures (multi-frame instances)
    #

    # Read for every frame (the values are reset for every frame)
    if per_frame_functional_groups_sequence_dataset is not None:

        pixel_measures_dataset = get_pixel_measures_dataset_from_functional_group_item(
            per_frame_functional_groups_sequence_dataset, "PerFrameFunctionalGroupsSequence", context, indent=indent+2)

        if pixel_measures_dataset is not None:
            (
                data_store.perframe_frame_pixel_spacing,
                data_store.perframe_frame_slice_thickness,
                data_store.perframe_frame_spacing_between_slices
            ) = get_pixel_measures_from_dicom(pixel_measures_dataset, "PerFrame", context, indent=indent+2)

    # -------------------------------------------------------------------------------------------------------------

    #
    # SPHN PixelDimensions and SPHN ImageDimensions (created for every frame)
    #

    data_store.sphn_pixel_dimensions, data_store.sphn_image_dimensions = create_sphn_image_dimensions_for_frame(context, indent=indent+2)

    if data_store.sphn_image_dimensions is not None:
        logger.debug(" "*(indent+0) + "SPHN ImageDimensions created and added to the data_store")
    else:
        logger.debug(" "*(indent+0) + "No SPHN ImageDimensions metadata found")


# -----------------------------------------------------------------------------------------------------------------
# Create SPHN objects from DICOM data
# -----------------------------------------------------------------------------------------------------------------

#
# Edwin 2026-12-09
#
def select_first_available_value[T](
        values: tuple[tuple[str, T|None], ...],
        name: str,
        context: Context,
        indent: int=0
    ) -> T|None:
    """
    Returns the first value that is not None from the given (level, value) pairs, or None if no value is available
    Parameters:
        - values: The (level, value) pairs in order of preference, e.g. (("PerFrame", ...), ("Shared frame", ...), ("Instance level", ...))
        - name: The name of the value (used for logging), e.g. "PixelSpacing"
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert isinstance(values, tuple)
    assert is_valid_string(name)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    for level, value in values:
        if value is not None:
            logger.debug(" "*(indent+0) + f"Using {level} {name}: '{value}'")
            return value

    logger.debug(" "*(indent+0) + f"No {name} available")
    return None


#
# Edwin 2026-12-09
#
def create_sphn_image_dimensions_for_frame(context: Context, indent: int=0) -> tuple[SPHNPixelDimensions|None, SPHNImageDimensions|None]:
    """
    Returns a tuple with a new SPHN PixelDimensions and a new SPHN ImageDimensions for the current frame
        (each None if no metadata is available), created from the values in the data_store:
        - Rows, Columns and SamplesPerPixel: instance level
        - PixelSpacing, SliceThickness and SpacingBetweenSlices: PerFrame, with Shared frame and instance level as fallbacks (per value)
    Parameters:
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    data_store = context.data_store

    #
    # Select the values: PerFrame first, then Shared frame, then instance level
    #

    pixel_spacing = select_first_available_value((
        ("PerFrame", data_store.perframe_frame_pixel_spacing),
        ("Shared frame", data_store.shared_frame_pixel_spacing),
        ("Instance level", data_store.instance_level_pixel_spacing)
    ), "PixelSpacing", context, indent=indent)

    slice_thickness = select_first_available_value((
        ("PerFrame", data_store.perframe_frame_slice_thickness),
        ("Shared frame", data_store.shared_frame_slice_thickness),
        ("Instance level", data_store.instance_level_slice_thickness)
    ), "SliceThickness", context, indent=indent)

    spacing_between_slices = select_first_available_value((
        ("PerFrame", data_store.perframe_frame_spacing_between_slices),
        ("Shared frame", data_store.shared_frame_spacing_between_slices),
        ("Instance level", data_store.instance_level_spacing_between_slices)
    ), "SpacingBetweenSlices", context, indent=indent)

    #
    # Create the SPHN Quantities and SPHN PixelDimensions
    #

    sphn_pixel_dimensions = create_sphn_pixel_dimensions(pixel_spacing, context, indent=indent+2) \
        if pixel_spacing is not None else None

    sphn_quantity_rows = create_sphn_quantity_for_number_of_items(data_store.instance_level_rows, context, indent=indent+2) \
        if data_store.instance_level_rows is not None else None

    sphn_quantity_columns = create_sphn_quantity_for_number_of_items(data_store.instance_level_columns, context, indent=indent+2) \
        if data_store.instance_level_columns is not None else None

    sphn_quantity_samples_per_pixel = create_sphn_quantity_for_number_of_items(data_store.instance_level_samples_per_pixel, context, indent=indent+2) \
        if data_store.instance_level_samples_per_pixel is not None else None

    sphn_quantity_slice_thickness = create_sphn_quantity_for_distance_in_mm(slice_thickness, context, indent=indent+2) \
        if slice_thickness is not None else None

    sphn_quantity_slice_spacing = create_sphn_quantity_for_distance_in_mm(spacing_between_slices, context, indent=indent+2) \
        if spacing_between_slices is not None else None

    #
    # Create the SPHN ImageDimensions
    #

    if sphn_pixel_dimensions is None \
        and sphn_quantity_rows is None \
        and sphn_quantity_columns is None \
        and sphn_quantity_slice_spacing is None \
        and sphn_quantity_slice_thickness is None:
        # ToDo: Edwin, and sphn_quantity_samples_per_pixel is None: (not an SPHN property yet)
        return (sphn_pixel_dimensions, None)

    sphn_image_dimensions = SPHNImageDimensions(
        sphn_schema=data_store.sphn_schema,
        has_number_of_rows=sphn_quantity_rows,
        has_number_of_columns=sphn_quantity_columns,
        has_number_of_slices=None,
        has_slice_spacing=sphn_quantity_slice_spacing,
        has_slice_thickness=sphn_quantity_slice_thickness,
        has_pixel_dimensions=sphn_pixel_dimensions,
        has_number_of_samples_per_pixel=sphn_quantity_samples_per_pixel
    )

    return (sphn_pixel_dimensions, sphn_image_dimensions)


# -----------------------------------------------------------------------------------------------------------------
# DICOM tag reading functions for SPHN ImagingFrame metadata
# -----------------------------------------------------------------------------------------------------------------

#
# Edwin 2026-12-07
#
def get_shared_functional_groups_sequence_dataset_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> Dataset|None:
    """
    Returns the DICOM functional group item (Dataset) from the SharedFunctionalGroupsSequence, or None if not available
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (5200,9229)
    # Keyword:              SharedFunctionalGroupsSequence
    # Value Representation: Sequence (SQ)
    # Type:	                Required (1) for enhanced multi-frame instances
    # Value Multiplicity:   1 (exactly one item)

    # Note:
    #   Not available in single-frame instances (CR, DX, CT, MR, PT)
    #   Available in enhanced CT, enhanced MR, enhanced PT

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = dataset.get("SharedFunctionalGroupsSequence", None)
    if value is None:
        logger.debug(" "*(indent+0) + "DICOM SharedFunctionalGroupsSequence tag was not found or empty")
        return None

    # It should be a sequence with exactly one item
    if not isinstance(value, Sequence) or len(value) != 1:
        logger.warning(" "*(indent+0) + "DICOM SharedFunctionalGroupsSequence tag has an unknown format")
        return None

    return value[0]

#
# Edwin 2026-12-07
#
def get_perframe_functional_groups_sequence_dataset_from_dicom(dataset: Dataset, frame_number: int, context: Context, indent: int=0) -> Dataset|None:
    """
    Returns a DICOM functional group item (Dataset) from the PerFrameFunctionalGroupsSequence corresponding to the given frame number, or None if not available
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - frame_number: The frame number (1-based index) for single- and multi-frame DICOM instances
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (5200,9230)
    # Keyword:              PerFrameFunctionalGroupsSequence
    # Value Representation: Sequence (SQ)
    # Type:	                Required (1) for enhanced multi-frame instances
    # Value Multiplicity:   1 (one item per frame)

    # Note:
    #   Not available in single-frame instances (CR, DX, CT, MR, PT)
    #   Available in enhanced CT, enhanced MR, enhanced PT

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(frame_number, int) and frame_number>0
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = dataset.get("PerFrameFunctionalGroupsSequence", None)
    if value is None:
        logger.debug(" "*(indent+0) + "DICOM PerFrameFunctionalGroupsSequence tag was not found or empty")
        return None

    # It should be a sequence with one item per frame
    if not isinstance(value, Sequence):
        logger.warning(" "*(indent+0) + "DICOM PerFrameFunctionalGroupsSequence tag has an unknown format")
        return None

    if frame_number > len(value):
        logger.warning(" "*(indent+0) + f"DICOM PerFrameFunctionalGroupsSequence tag has no item for frame number: '{frame_number}'")
        return None

    return value[frame_number-1]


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

#
# Edwin 2026-12-07
#
def get_frame_type_list_from_functional_group_item(
        functional_group_item: Dataset,
        functional_group_keyword: str,
        context: Context,
        indent: int=0
    ) -> list[SPHN_ImagingFrame_type_ValueSet_Member]|None:
    """
    Returns a list with unique SPHN ImagingFrame_type ValueSet members corresponding to the values of the DICOM FrameType tag(s)
        found in the frame type sequences (e.g. MRImageFrameTypeSequence) of a Shared or Per-Frame functional group item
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

    # Set initial value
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

        type_list = convert_dicom_type_values_to_sphn_imagingframe_type_list(value, "FrameType", context, indent=indent)
        if type_list is None:
            continue

        # Add to the list (unique values only)
        for type_item in type_list:
            if type_item not in type_value_set_member_list:
                type_value_set_member_list.append(type_item)

    return type_value_set_member_list if len(type_value_set_member_list)>0 else None


#
# Edwin 2026-12-09
#
def get_pixel_measures_dataset_from_functional_group_item(
        functional_group_item: Dataset,
        functional_group_keyword: str,
        context: Context,
        indent: int=0
    ) -> Dataset|None:
    """
    Returns the DICOM PixelMeasuresSequence item (Dataset) of a Shared or Per-Frame functional group item, or None if not available.
    The returned item can contain the PixelSpacing, SliceThickness and SpacingBetweenSlices tags.
    Parameters:
        - functional_group_item: An item of the SharedFunctionalGroupsSequence or PerFrameFunctionalGroupsSequence
        - functional_group_keyword: The keyword of the functional groups sequence (used for logging)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0028,9110)
    # Keyword:              PixelMeasuresSequence
    # Value Representation: Sequence (SQ)
    # Type:	                Required (1) in the Pixel Measures Macro
    # Value Multiplicity:   1 (exactly one item)

    # Location:
    #   [Shared|PerFrame]FunctionalGroupsSequence > PixelMeasuresSequence > PixelSpacing (0028,0030)
    #                                                                     > SliceThickness (0018,0050)
    #                                                                     > SpacingBetweenSlices (0018,0088)

    # Note:
    #   The Pixel Measures Macro is either in the SharedFunctionalGroupsSequence or in the PerFrameFunctionalGroupsSequence

    # Check
    assert isinstance(functional_group_item, Dataset)
    assert is_valid_string(functional_group_keyword)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = functional_group_item.get("PixelMeasuresSequence", None)
    if value is None:
        logger.debug(" "*(indent+0) + f"DICOM {functional_group_keyword} > PixelMeasuresSequence tag was not found or empty")
        return None

    # It should be a sequence with exactly one item
    if not isinstance(value, Sequence) or len(value) != 1:
        logger.warning(" "*(indent+0) + f"DICOM {functional_group_keyword} > PixelMeasuresSequence tag has an unknown format")
        return None

    return value[0]
