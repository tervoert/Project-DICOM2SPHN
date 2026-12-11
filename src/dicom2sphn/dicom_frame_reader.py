"""
dicom_frame_reader.py: 
    Part of the example dicom2sphn package.
    It contains functions for reading DICOM Frame metadata for the SPHN ImagingFrame concept.
"""

import numpy as np
import pydicom
from pydicom import Dataset
from pydicom.sequence import Sequence

from .context import Context
from .data_converter import DataConverter
from .dicom_imaging_metric_reader import (
    ImagingMetricTuple,
    get_imaging_metric_from_real_world_value_mapping_sequence,
    get_pixel_value_transformation_dataset_from_functional_group_item,
    get_imaging_metric_from_rescale_type,
    get_rescale_type_from_dicom,
)
from .dicom_instance_reader import (
    CodeTuple,
    ImageOrientation,
    convert_dicom_type_values_to_sphn_imagingframe_type_list,
    create_sphn_pixel_dimensions,
    create_sphn_quantity_for_distance_in_mm,
    create_sphn_quantity_for_number_of_items,
    get_anatomy_code_list_from_dicom,
    get_column_angulation_from_dicom,
    get_image_orientation_from_dicom,
    get_laterality_from_dicom,
    get_patient_orientation_from_dicom,
    get_pixel_measures_from_dicom,
    get_positioner_angles_from_dicom,
)
from .sphn_concepts.sphn_anatomical_projection import SPHNAnatomicalProjection
from .sphn_concepts.sphn_body_site import SPHNBodySite
from .sphn_concepts.sphn_code import SPHNCode
from .sphn_concepts.sphn_image_dimensions import SPHNImageDimensions
from .sphn_concepts.sphn_imaging_metric import SPHNImagingMetric
from .sphn_concepts.sphn_laterality import SPHNLaterality
from .sphn_concepts.sphn_pixel_dimensions import SPHNPixelDimensions
from .sphn_concepts.sphn_unit import SPHNUnit
from .tools import (
    is_valid_string,
)

type SPHN_ImagingFrame_type_ValueSet_Member = str

# The maximum angle (in degrees) between an image plane and the closest primary imaging plane (axial, coronal or sagittal)
# for which the primary imaging plane code is used for the SPHN AnatomicalProjection: more oblique image planes get the code for oblique
IMAGING_PLANE_MAXIMUM_OBLIQUE_ANGLE_DEGREES: float = 30.0

# The tolerance (in degrees) around 0, 90 and 180 degrees of the C-arm PositionerPrimaryAngle for the frontal and lateral projections,
# and around 0 degrees of the PositionerSecondaryAngle for no cranial or caudal angulation
POSITIONER_ANGLE_TOLERANCE_DEGREES: float = 5.0

# The directions of the DICOM PatientOrientation (0020,0020) letters in the DICOM LPS patient coordinate system
PATIENT_ORIENTATION_LETTER_DIRECTIONS: dict[str, tuple[float, float, float]] = {
    "L": ( 1.0,  0.0,  0.0),    # Left
    "R": (-1.0,  0.0,  0.0),    # Right
    "P": ( 0.0,  1.0,  0.0),    # Posterior
    "A": ( 0.0, -1.0,  0.0),    # Anterior
    "H": ( 0.0,  0.0,  1.0),    # Head
    "F": ( 0.0,  0.0, -1.0),    # Foot
}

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

        data_store.shared_frame_type_found, type_list = get_frame_type_list_from_functional_group_item(
            shared_functional_groups_sequence_dataset, "SharedFunctionalGroupsSequence", context, indent=indent+2)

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

        data_store.perframe_frame_type_found, type_list = get_frame_type_list_from_functional_group_item(
            per_frame_functional_groups_sequence_dataset, "PerFrameFunctionalGroupsSequence", context, indent=indent+2)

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
    # Shared PixelMeasures and PlaneOrientation (multi-frame instances)
    #

    # Only read once per instance (the values and the flag are reset for every instance)
    if not data_store.shared_frame_functional_groups_read:

        data_store.shared_frame_functional_groups_read = True

        if shared_functional_groups_sequence_dataset is not None:

            pixel_measures_dataset = get_pixel_measures_dataset_from_functional_group_item(
                shared_functional_groups_sequence_dataset, "SharedFunctionalGroupsSequence", context, indent=indent+2)

            if pixel_measures_dataset is not None:
                (
                    data_store.shared_frame_pixel_spacing,
                    data_store.shared_frame_slice_thickness,
                    data_store.shared_frame_spacing_between_slices
                ) = get_pixel_measures_from_dicom(pixel_measures_dataset, "Shared frame", context, indent=indent+2)

            plane_orientation_dataset = get_plane_orientation_dataset_from_functional_group_item(
                shared_functional_groups_sequence_dataset, "SharedFunctionalGroupsSequence", context, indent=indent+2)

            if plane_orientation_dataset is not None:
                data_store.shared_frame_image_orientation = get_image_orientation_from_dicom(plane_orientation_dataset, context, indent=indent+2)
                logger.debug(" "*(indent+0) + f"Shared frame ImageOrientationPatient: '{data_store.shared_frame_image_orientation}'")

            patient_orientation_dataset = get_patient_orientation_in_frame_dataset_from_functional_group_item(
                shared_functional_groups_sequence_dataset, "SharedFunctionalGroupsSequence", context, indent=indent+2)

            if patient_orientation_dataset is not None:
                data_store.shared_frame_patient_orientation = get_patient_orientation_from_dicom(patient_orientation_dataset, context, indent=indent+2)
                logger.debug(" "*(indent+0) + f"Shared frame PatientOrientation: '{data_store.shared_frame_patient_orientation}'")

            frame_anatomy_dataset = get_frame_anatomy_dataset_from_functional_group_item(
                shared_functional_groups_sequence_dataset, "SharedFunctionalGroupsSequence", context, indent=indent+2)

            if frame_anatomy_dataset is not None:
                (
                    data_store.shared_frame_anatomic_region_list,
                    data_store.shared_frame_primary_anatomic_structure_list,
                    data_store.shared_frame_laterality
                ) = get_frame_anatomy_from_dicom(frame_anatomy_dataset, "Shared frame", context, indent=indent+2)

            # Imaging metric: Real World Value Mapping and Pixel Value Transformation functional groups
            data_store.shared_frame_real_world_value_metric = get_imaging_metric_from_real_world_value_mapping_sequence(
                shared_functional_groups_sequence_dataset, "Shared frame", context, indent=indent+2)

            pixel_value_transformation_dataset = get_pixel_value_transformation_dataset_from_functional_group_item(
                shared_functional_groups_sequence_dataset, "SharedFunctionalGroupsSequence", context, indent=indent+2)

            if pixel_value_transformation_dataset is not None:
                data_store.shared_frame_rescale_type = get_rescale_type_from_dicom(pixel_value_transformation_dataset, context, indent=indent+2)
                logger.debug(" "*(indent+0) + f"Shared frame RescaleType: '{data_store.shared_frame_rescale_type}'")

            # X-Ray Positioner Macro in the Shared functional groups: the positioner did not move during the acquisition
            if data_store.instance_level_positioner_angles_applicable or data_store.instance_level_column_angulation_applicable:

                positioner_position_dataset = get_positioner_position_dataset_from_functional_group_item(
                    shared_functional_groups_sequence_dataset, "SharedFunctionalGroupsSequence", context, indent=indent+2)

                if positioner_position_dataset is not None:

                    # C-arm
                    if data_store.instance_level_positioner_angles_applicable:
                        (
                            data_store.shared_frame_positioner_primary_angle,
                            data_store.shared_frame_positioner_secondary_angle
                        ) = get_positioner_angles_from_dicom(positioner_position_dataset, "Shared frame", context, indent=indent+2)

                    # Column (patient-based)
                    if data_store.instance_level_column_angulation_applicable:
                        data_store.shared_frame_column_angulation = get_column_angulation_from_dicom(
                            positioner_position_dataset, "ColumnAngulationPatient", context, indent=indent+2)

    #
    # PerFrame PixelMeasures and PlaneOrientation (multi-frame instances)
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

        plane_orientation_dataset = get_plane_orientation_dataset_from_functional_group_item(
            per_frame_functional_groups_sequence_dataset, "PerFrameFunctionalGroupsSequence", context, indent=indent+2)

        if plane_orientation_dataset is not None:
            data_store.perframe_frame_image_orientation = get_image_orientation_from_dicom(plane_orientation_dataset, context, indent=indent+2)
            logger.debug(" "*(indent+0) + f"PerFrame ImageOrientationPatient: '{data_store.perframe_frame_image_orientation}'")

        patient_orientation_dataset = get_patient_orientation_in_frame_dataset_from_functional_group_item(
            per_frame_functional_groups_sequence_dataset, "PerFrameFunctionalGroupsSequence", context, indent=indent+2)

        if patient_orientation_dataset is not None:
            data_store.perframe_frame_patient_orientation = get_patient_orientation_from_dicom(patient_orientation_dataset, context, indent=indent+2)
            logger.debug(" "*(indent+0) + f"PerFrame PatientOrientation: '{data_store.perframe_frame_patient_orientation}'")

        frame_anatomy_dataset = get_frame_anatomy_dataset_from_functional_group_item(
            per_frame_functional_groups_sequence_dataset, "PerFrameFunctionalGroupsSequence", context, indent=indent+2)

        if frame_anatomy_dataset is not None:
            (
                data_store.perframe_frame_anatomic_region_list,
                data_store.perframe_frame_primary_anatomic_structure_list,
                data_store.perframe_frame_laterality
            ) = get_frame_anatomy_from_dicom(frame_anatomy_dataset, "PerFrame", context, indent=indent+2)

        # Imaging metric: Real World Value Mapping and Pixel Value Transformation functional groups
        data_store.perframe_frame_real_world_value_metric = get_imaging_metric_from_real_world_value_mapping_sequence(
            per_frame_functional_groups_sequence_dataset, "PerFrame", context, indent=indent+2)

        pixel_value_transformation_dataset = get_pixel_value_transformation_dataset_from_functional_group_item(
            per_frame_functional_groups_sequence_dataset, "PerFrameFunctionalGroupsSequence", context, indent=indent+2)

        if pixel_value_transformation_dataset is not None:
            data_store.perframe_frame_rescale_type = get_rescale_type_from_dicom(pixel_value_transformation_dataset, context, indent=indent+2)
            logger.debug(" "*(indent+0) + f"PerFrame RescaleType: '{data_store.perframe_frame_rescale_type}'")

        # X-Ray Positioner Macro in the PerFrame functional groups: the positioner moved during the acquisition (DYNAMIC)
        if data_store.instance_level_positioner_angles_applicable or data_store.instance_level_column_angulation_applicable:

            positioner_position_dataset = get_positioner_position_dataset_from_functional_group_item(
                per_frame_functional_groups_sequence_dataset, "PerFrameFunctionalGroupsSequence", context, indent=indent+2)

            if positioner_position_dataset is not None:

                # C-arm
                if data_store.instance_level_positioner_angles_applicable:
                    (
                        data_store.perframe_frame_positioner_primary_angle,
                        data_store.perframe_frame_positioner_secondary_angle
                    ) = get_positioner_angles_from_dicom(positioner_position_dataset, "PerFrame", context, indent=indent+2)

                # Column (patient-based)
                if data_store.instance_level_column_angulation_applicable:
                    data_store.perframe_frame_column_angulation = get_column_angulation_from_dicom(
                        positioner_position_dataset, "ColumnAngulationPatient", context, indent=indent+2)

    # -------------------------------------------------------------------------------------------------------------

    #
    # SPHN PixelDimensions and SPHN ImageDimensions (created for every frame)
    #

    data_store.sphn_pixel_dimensions, data_store.sphn_image_dimensions = create_sphn_image_dimensions_for_frame(context, indent=indent+2)

    if data_store.sphn_image_dimensions is not None:
        logger.debug(" "*(indent+0) + "SPHN ImageDimensions created and added to the data_store")
    else:
        logger.debug(" "*(indent+0) + "No SPHN ImageDimensions metadata found")

    # -------------------------------------------------------------------------------------------------------------

    #
    # SPHN AnatomicalProjection (created for every frame)
    #

    data_store.sphn_anatomical_projection = create_sphn_anatomical_projection_for_frame(frame_number, context, indent=indent+2)

    if data_store.sphn_anatomical_projection is not None:
        logger.debug(" "*(indent+0) + "SPHN AnatomicalProjection created and added to the data_store")
    else:
        logger.debug(" "*(indent+0) + "No SPHN AnatomicalProjection metadata found")

    # -------------------------------------------------------------------------------------------------------------

    #
    # SPHN BodySites (created for every frame, shared with the SPHN ImagingProcedure)
    #

    data_store.sphn_body_site_list_frame = create_sphn_body_site_list_for_frame(context, indent=indent+2)

    if data_store.sphn_body_site_list_frame is not None:
        logger.debug(" "*(indent+0) + f"{len(data_store.sphn_body_site_list_frame)} SPHN BodySite(s) added to the data_store")
    else:
        logger.debug(" "*(indent+0) + "No SPHN BodySite metadata found")

    # -------------------------------------------------------------------------------------------------------------

    #
    # SPHN ImagingMetric (created for every frame, shared by the frames of the instance with the same values)
    #

    data_store.sphn_imaging_metric = create_sphn_imaging_metric_for_frame(context, indent=indent+2)

    if data_store.sphn_imaging_metric is not None:
        logger.debug(" "*(indent+0) + "SPHN ImagingMetric added to the data_store")
    else:
        logger.debug(" "*(indent+0) + "No SPHN ImagingMetric metadata found")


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


#
# Edwin 2026-12-10
#
def get_closest_patient_axis_of_image_plane(
        row_direction: tuple[float, float, float],
        column_direction: tuple[float, float, float]
    ) -> tuple[int, float]|None:
    """
    Returns a tuple with the index of the patient axis (0: x Left-Right, 1: y Anterior-Posterior, 2: z Head-Foot) closest to
        the normal of the image plane, and the angle in degrees between the normal and that axis (0 degrees: not oblique),
        or None if the row and column directions do not define a valid image plane (not (nearly) orthogonal unit vectors).
    The normal of the image plane is the cross product of the row and column directions (in the DICOM LPS patient coordinate system).
    Parameters:
        - row_direction: The direction of the rows (x, y, z)
        - column_direction: The direction of the columns (x, y, z)
    """

    # Check
    assert isinstance(row_direction, tuple) and len(row_direction) == 3
    assert isinstance(column_direction, tuple) and len(column_direction) == 3

    normal_np = np.cross(np.array(row_direction, dtype=float), np.array(column_direction, dtype=float))
    normal_length = float(np.linalg.norm(normal_np))

    if normal_length < 0.5:
        return None

    normal_np = normal_np / normal_length
    axis_index = int(np.argmax(np.abs(normal_np)))

    # Angle between the image plane normal and the closest patient axis
    angle_degrees = float(np.degrees(np.arccos(min(1.0, abs(float(normal_np[axis_index]))))))

    return (axis_index, angle_degrees)


#
# Edwin 2026-12-10
#
def get_imaging_plane_code_from_image_orientation(image_orientation: ImageOrientation, context: Context, indent: int=0) -> CodeTuple|None:
    """
    Returns the SNOMED-CT code of the primary imaging plane (axial, coronal or sagittal) closest to the image plane
        defined by the DICOM ImageOrientationPatient, or None if the orientation is not valid.
    If the image plane is too oblique (more than IMAGING_PLANE_MAXIMUM_OBLIQUE_ANGLE_DEGREES from the closest primary plane),
        the SNOMED-CT code for oblique is returned (DataConverter.imaging_plane_oblique_code).
    The normal of the image plane is the cross product of the row and column direction cosines:
        its largest absolute component (in the DICOM LPS patient coordinate system) indicates the closest primary plane:
        - x (Left-Right):           Sagittal
        - y (Anterior-Posterior):   Coronal
        - z (Superior-Inferior):    Axial
    Parameters:
        - image_orientation: The ImageOrientationPatient ((row_x, row_y, row_z), (column_x, column_y, column_z))
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert isinstance(image_orientation, tuple) and len(image_orientation) == 2
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    closest_axis = get_closest_patient_axis_of_image_plane(image_orientation[0], image_orientation[1])

    # The row and column direction cosines should be (nearly) orthogonal unit vectors
    if closest_axis is None:
        logger.warning(" "*(indent+0) + f"DICOM ImageOrientationPatient: '{image_orientation}' does not define a valid image plane")
        return None

    axis_index, angle_degrees = closest_axis

    plane_code = (
        DataConverter.imaging_plane_sagittal_code,
        DataConverter.imaging_plane_coronal_code,
        DataConverter.imaging_plane_axial_code
    )[axis_index]

    # Too oblique for a primary imaging plane: use the code for oblique
    # (a small tolerance avoids floating point rounding deciding the outcome exactly at the maximum angle)
    if angle_degrees > IMAGING_PLANE_MAXIMUM_OBLIQUE_ANGLE_DEGREES + 1e-6:
        logger.debug(" "*(indent+0) + f"Image plane is oblique: {angle_degrees:.1f} degrees from the closest primary plane '{plane_code}'" +
                     f" (maximum: {IMAGING_PLANE_MAXIMUM_OBLIQUE_ANGLE_DEGREES} degrees), using: '{DataConverter.imaging_plane_oblique_code}'")
        return DataConverter.imaging_plane_oblique_code

    logger.debug(" "*(indent+0) + f"Imaging plane derived from ImageOrientationPatient: '{plane_code}'" +
                 f" (angle to the primary plane: {angle_degrees:.1f} degrees)")

    return plane_code


#
# Edwin 2026-12-10
#
def get_projection_code_from_patient_orientation(patient_orientation: tuple[str, str], context: Context, indent: int=0) -> CodeTuple|None:
    """
    Returns the SNOMED-CT code of the projection axis (frontal, lateral or axial) derived from the DICOM PatientOrientation,
        or None if the PatientOrientation does not define a valid image plane (e.g. 'L\\R').
    The PatientOrientation gives the patient directions of the rows and the columns: the normal of the image plane
        (their cross product) is the projection axis:
        - x (Left-Right):           lateral
        - y (Anterior-Posterior):   frontal
        - z (Head-Foot):            axial
    The direction of the X-ray beam (e.g. AP or PA) can not be derived: an AP and a PA chest radiograph are both displayed as 'L\\F'.
    A value with more than one letter (e.g. 'LP') is oblique: each letter is given the same weight.
    If the projection is too oblique (more than IMAGING_PLANE_MAXIMUM_OBLIQUE_ANGLE_DEGREES from the closest axis),
        the SNOMED-CT code for oblique is returned (DataConverter.patient_orientation_oblique_code).
    Parameters:
        - patient_orientation: The PatientOrientation (row direction, column direction), e.g. ('L', 'F')
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert isinstance(patient_orientation, tuple) and len(patient_orientation) == 2
    assert all(is_valid_string(item) and all(letter in PATIENT_ORIENTATION_LETTER_DIRECTIONS for letter in item) for item in patient_orientation)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    def get_direction(orientation_value: str) -> tuple[float, float, float]:
        direction_np = np.sum([PATIENT_ORIENTATION_LETTER_DIRECTIONS[letter] for letter in orientation_value], axis=0)
        direction_np = direction_np / np.linalg.norm(direction_np)
        return (float(direction_np[0]), float(direction_np[1]), float(direction_np[2]))

    closest_axis = get_closest_patient_axis_of_image_plane(get_direction(patient_orientation[0]), get_direction(patient_orientation[1]))

    # E.g. 'L\R' or 'L\LP': the rows and columns are (nearly) parallel
    if closest_axis is None:
        logger.warning(" "*(indent+0) + f"DICOM PatientOrientation: '{patient_orientation}' does not define a valid image plane")
        return None

    axis_index, angle_degrees = closest_axis

    projection_code = (
        DataConverter.patient_orientation_lateral_code,
        DataConverter.patient_orientation_frontal_code,
        DataConverter.patient_orientation_axial_code
    )[axis_index]

    # Too oblique for one of the projection axes: use the code for oblique
    if angle_degrees > IMAGING_PLANE_MAXIMUM_OBLIQUE_ANGLE_DEGREES + 1e-6:
        logger.debug(" "*(indent+0) + f"PatientOrientation is oblique: {angle_degrees:.1f} degrees from the closest projection '{projection_code}'" +
                     f" (maximum: {IMAGING_PLANE_MAXIMUM_OBLIQUE_ANGLE_DEGREES} degrees), using: '{DataConverter.patient_orientation_oblique_code}'")
        return DataConverter.patient_orientation_oblique_code

    logger.debug(" "*(indent+0) + f"Projection derived from PatientOrientation: '{projection_code}'" +
                 f" (angle to the projection axis: {angle_degrees:.1f} degrees)")

    return projection_code


#
# Edwin 2026-12-10
#
def get_positioner_angle_for_frame(
        angle: float|None,
        increment_list: list[float]|None,
        frame_number: int,
        keyword: str,
        context: Context,
        indent: int=0
    ) -> float|None:
    """
    Returns the instance level positioner angle (in degrees) for the given frame, or None if not available.
    The instance level PositionerPrimaryAngle and PositionerSecondaryAngle apply to the first frame;
        for a moving C-arm (Positioner Motion DYNAMIC) the angle increments give the angles of the other frames
        (DICOM PS3.3 C.8.7.5.1.3):
        - one increment per frame: the offsets from the (initial) angle
        - a single increment: the average angular change per frame (an approximation of the angle of each frame)
    Parameters:
        - angle: The instance level angle (the first frame), or None
        - increment_list: The angle increments, or None (no DYNAMIC motion)
        - frame_number: The frame number (1-based index)
        - keyword: The DICOM keyword of the angle (used for logging), e.g. "PositionerPrimaryAngle"
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert angle is None or isinstance(angle, float)
    assert increment_list is None or (isinstance(increment_list, list) and len(increment_list) > 0)
    assert isinstance(frame_number, int) and frame_number>0
    assert keyword in ("PositionerPrimaryAngle", "PositionerSecondaryAngle")
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger
    number_of_frames = context.data_store.number_of_frames_in_instance

    if angle is None:
        return None

    if increment_list is None:
        return angle

    if len(increment_list) == number_of_frames:
        frame_angle = angle + increment_list[frame_number-1]
    elif len(increment_list) == 1:
        frame_angle = angle + (frame_number-1) * increment_list[0]
    else:
        logger.warning(" "*(indent+0) + f"DICOM {keyword}Increment has {len(increment_list)} values" +
                       f" for {number_of_frames} frames: the angle is only known for the first frame")
        return angle if frame_number == 1 else None

    # Keep the primary angle within the range -180 to +180 degrees
    if keyword == "PositionerPrimaryAngle":
        frame_angle = ((frame_angle + 180.0) % 360.0) - 180.0

    logger.debug(" "*(indent+0) + f"{keyword} for frame {frame_number}: '{frame_angle}' degrees")

    return frame_angle


#
# Edwin 2026-12-10
#
def get_projection_codes_from_positioner_angles(
        primary_angle: float,
        secondary_angle: float|None,
        context: Context,
        indent: int=0
    ) -> tuple[CodeTuple, CodeTuple|None]:
    """
    Returns a tuple with the SNOMED-CT projection code derived from the C-arm PositionerPrimaryAngle
        and the cranial or caudal modifier code derived from the PositionerSecondaryAngle (None if not angulated or not available).
    The angles are the position of the image intensifier (detector) with respect to the patient (DICOM PS3.3 C.8.7.5.1.2),
        within POSITIONER_ANGLE_TOLERANCE_DEGREES of 0, 90 or 180 degrees the frontal or lateral projection is used:
        - Primary angle   0:          postero-anterior (the patient faces the detector)
        - Primary angle   0 to +90:   left anterior oblique (LAO)       - Primary angle   0 to -90:   right anterior oblique (RAO)
        - Primary angle  +90:         left lateral                      - Primary angle  -90:         right lateral
        - Primary angle +90 to +180:  left posterior oblique (LPO)      - Primary angle -90 to -180:  right posterior oblique (RPO)
        - Primary angle 180:          antero-posterior
        - Secondary angle > 0:        cranial (cephalic)                - Secondary angle < 0:        caudal
    Parameters:
        - primary_angle: The PositionerPrimaryAngle in degrees (-180 to +180)
        - secondary_angle: The PositionerSecondaryAngle in degrees (-90 to +90), or None
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert isinstance(primary_angle, float) and -180.0 <= primary_angle <= 180.0
    assert secondary_angle is None or isinstance(secondary_angle, float)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger
    tolerance = POSITIONER_ANGLE_TOLERANCE_DEGREES

    #
    # Projection from the PositionerPrimaryAngle
    #

    left = primary_angle > 0
    absolute_angle = abs(primary_angle)

    if absolute_angle <= tolerance:
        code = DataConverter.positioner_postero_anterior_code
    elif absolute_angle >= 180.0 - tolerance:
        code = DataConverter.positioner_antero_posterior_code
    elif abs(absolute_angle - 90.0) <= tolerance:
        code = DataConverter.positioner_left_lateral_code if left else DataConverter.positioner_right_lateral_code
    elif absolute_angle < 90.0:
        code = DataConverter.positioner_left_anterior_oblique_code if left else DataConverter.positioner_right_anterior_oblique_code
    else:
        code = DataConverter.positioner_left_posterior_oblique_code if left else DataConverter.positioner_right_posterior_oblique_code

    #
    # Cranial or caudal modifier from the PositionerSecondaryAngle
    #

    modifier_code = get_cranio_caudal_modifier_code_from_angle(secondary_angle) if secondary_angle is not None else None

    logger.debug(" "*(indent+0) + f"Projection derived from PositionerPrimaryAngle: '{primary_angle}' degrees: '{code}'" +
                 f", modifier derived from PositionerSecondaryAngle: '{secondary_angle}' degrees: '{modifier_code}'")

    return (code, modifier_code)


#
# Edwin 2026-12-10
#
def get_cranio_caudal_modifier_code_from_angle(angle: float) -> CodeTuple|None:
    """
    Returns the cranial (cephalic) or caudal modifier code for a patient-based cranio-caudal angle in degrees
        (positive: towards the head of the patient), or None if the angle is within POSITIONER_ANGLE_TOLERANCE_DEGREES of 0 degrees.
    Used for the C-arm PositionerSecondaryAngle and for the column angulation.
    Parameters:
        - angle: The cranio-caudal angle in degrees
    """

    # Check
    assert isinstance(angle, float)

    if angle > POSITIONER_ANGLE_TOLERANCE_DEGREES:
        return DataConverter.positioner_cranial_modifier_code
    if angle < -POSITIONER_ANGLE_TOLERANCE_DEGREES:
        return DataConverter.positioner_caudal_modifier_code
    return None


#
# Edwin 2026-12-10
#
def create_sphn_anatomical_projection_for_frame(frame_number: int, context: Context, indent: int=0) -> SPHNAnatomicalProjection|None:
    """
    Returns a new SPHN AnatomicalProjection for the current frame, or None if no projection could be determined,
        created from the values in the data_store, in the following order of preference for the code:
        1) ViewCodeSequence (instance level)
        2) ViewPosition (instance level)
        3) The C-arm projection derived from the PositionerPrimaryAngle (with a cranial/caudal modifier from the PositionerSecondaryAngle):
           PerFrame, with Shared frame and instance level (including the DYNAMIC angle increments) as fallbacks
        4) The imaging plane (axial, coronal, sagittal or oblique) derived from the ImageOrientationPatient:
           PerFrame, with Shared frame and instance level as fallbacks
        5) The projection axis (frontal, lateral, axial or oblique) derived from the PatientOrientation:
           PerFrame (PatientOrientationInFrameSequence), with Shared frame and instance level as fallbacks
    The modifier codes (ViewModifierCodeSequence) are only added when the code is taken from the ViewCodeSequence or ViewPosition,
        as they describe the same view.
    For a column positioner (Positioner Type COLUMN, RF) a cranial or caudal modifier derived from the column angulation
        is added to the ViewCodeSequence or ViewPosition code (PerFrame, with Shared frame and instance level as fallbacks),
        unless the ViewModifierCodeSequence already contains a cranial or caudal modifier.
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
    sphn_schema = data_store.sphn_schema

    #
    # Select the code
    #

    code = None
    modifier_code_list = None

    # 1) ViewCodeSequence
    if data_store.instance_level_view_code is not None:
        code = data_store.instance_level_view_code
        modifier_code_list = data_store.instance_level_view_modifier_code_list
        logger.debug(" "*(indent+0) + f"Using the ViewCodeSequence code: '{code}'")

    # 2) ViewPosition
    if code is None and data_store.instance_level_view_position_code is not None:
        code = data_store.instance_level_view_position_code
        modifier_code_list = data_store.instance_level_view_modifier_code_list
        logger.debug(" "*(indent+0) + f"Using the ViewPosition code: '{code}'")

    # Column angulation: a cranial or caudal modifier for the ViewCodeSequence or ViewPosition code
    # (not added when the ViewModifierCodeSequence already contains a cranial or caudal modifier)
    if code is not None and data_store.instance_level_column_angulation_applicable:

        column_angulation = select_first_available_value((
            ("PerFrame", data_store.perframe_frame_column_angulation),
            ("Shared frame", data_store.shared_frame_column_angulation),
            ("Instance level", data_store.instance_level_column_angulation)
        ), "column angulation (patient-based)", context, indent=indent)

        column_modifier_code = get_cranio_caudal_modifier_code_from_angle(column_angulation) if column_angulation is not None else None

        if column_modifier_code is not None:
            if modifier_code_list is not None and any(item in DataConverter.cranio_caudal_modifier_codes for item in modifier_code_list):
                logger.debug(" "*(indent+0) + f"Column angulation modifier: '{column_modifier_code}' not added:" +
                             " the ViewModifierCodeSequence already contains a cranial or caudal modifier")
            else:
                # A new list: the instance level modifier code list is used by all frames
                modifier_code_list = (list(modifier_code_list) if modifier_code_list is not None else []) + [column_modifier_code]
                logger.debug(" "*(indent+0) + f"Column angulation modifier added: '{column_modifier_code}'")

    # 3) C-arm positioner angles
    if code is None and data_store.instance_level_positioner_angles_applicable:

        primary_angle = select_first_available_value((
            ("PerFrame", data_store.perframe_frame_positioner_primary_angle),
            ("Shared frame", data_store.shared_frame_positioner_primary_angle),
            ("Instance level", get_positioner_angle_for_frame(
                data_store.instance_level_positioner_primary_angle,
                data_store.instance_level_positioner_primary_angle_increment_list,
                frame_number, "PositionerPrimaryAngle", context, indent=indent+2))
        ), "PositionerPrimaryAngle", context, indent=indent)

        secondary_angle = select_first_available_value((
            ("PerFrame", data_store.perframe_frame_positioner_secondary_angle),
            ("Shared frame", data_store.shared_frame_positioner_secondary_angle),
            ("Instance level", get_positioner_angle_for_frame(
                data_store.instance_level_positioner_secondary_angle,
                data_store.instance_level_positioner_secondary_angle_increment_list,
                frame_number, "PositionerSecondaryAngle", context, indent=indent+2))
        ), "PositionerSecondaryAngle", context, indent=indent)

        if primary_angle is not None:
            code, positioner_modifier_code = get_projection_codes_from_positioner_angles(primary_angle, secondary_angle, context, indent=indent+2)
            modifier_code_list = [positioner_modifier_code] if positioner_modifier_code is not None else None

    # 4) Imaging plane from the ImageOrientationPatient
    if code is None:

        image_orientation = select_first_available_value((
            ("PerFrame", data_store.perframe_frame_image_orientation),
            ("Shared frame", data_store.shared_frame_image_orientation),
            ("Instance level", data_store.instance_level_image_orientation)
        ), "ImageOrientationPatient", context, indent=indent)

        if image_orientation is not None:
            code = get_imaging_plane_code_from_image_orientation(image_orientation, context, indent=indent+2)

    # 5) Projection axis from the PatientOrientation
    if code is None:

        patient_orientation = select_first_available_value((
            ("PerFrame", data_store.perframe_frame_patient_orientation),
            ("Shared frame", data_store.shared_frame_patient_orientation),
            ("Instance level", data_store.instance_level_patient_orientation)
        ), "PatientOrientation", context, indent=indent)

        if patient_orientation is not None:
            code = get_projection_code_from_patient_orientation(patient_orientation, context, indent=indent+2)

    if code is None:
        return None

    #
    # Create the SPHN Codes and the SPHN AnatomicalProjection
    #

    def create_sphn_code(code_tuple: CodeTuple) -> SPHNCode:
        assert isinstance(code_tuple, tuple) and len(code_tuple) == 3 and all(is_valid_string(item) for item in code_tuple)
        return SPHNCode(
            sphn_schema=sphn_schema,
            has_coding_system_and_version=code_tuple[0],
            has_identifier=code_tuple[1],
            has_name=code_tuple[2]
        )

    sphn_anatomical_projection = SPHNAnatomicalProjection(
        sphn_schema=sphn_schema,
        has_code=create_sphn_code(code),
        has_modifier_code_list=[create_sphn_code(modifier_code) for modifier_code in modifier_code_list] \
            if modifier_code_list is not None and len(modifier_code_list) > 0 else None
    )

    return sphn_anatomical_projection


#
# Edwin 2026-12-10
#
def create_sphn_body_site_list_for_frame(context: Context, indent: int=0) -> list[SPHNBodySite]|None:
    """
    Returns the SPHN BodySites of the current frame, or None if no body site could be determined, created from the values in the data_store:
        - Anatomic regions: the AnatomicRegionSequence (PerFrame, with Shared frame and instance level as fallbacks),
          or else the BodyPartExamined (instance level)
        - Primary anatomic structures: the PrimaryAnatomicStructureSequence (PerFrame, with Shared frame and instance level as fallbacks),
          added to the anatomic regions
        - Laterality: the laterality modifier of the code itself, or else the FrameLaterality (PerFrame, then Shared frame)
          or the ImageLaterality or Laterality (instance level)
    A body site with the same code and laterality is used only once.
    The SPHN BodySites are shared with the SPHN ImagingProcedure: a body site that already exists for the imaging study is reused
        (DataStore.get_procedure_level_sphn_body_site()).
    Parameters:
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger
    data_store = context.data_store
    sphn_schema = data_store.sphn_schema

    #
    # Select the codes
    #

    anatomic_region_list = select_first_available_value((
        ("PerFrame", data_store.perframe_frame_anatomic_region_list),
        ("Shared frame", data_store.shared_frame_anatomic_region_list),
        ("Instance level", data_store.instance_level_anatomic_region_list)
    ), "AnatomicRegionSequence", context, indent=indent)

    # The BodyPartExamined only when no anatomic region is coded
    if anatomic_region_list is None and data_store.instance_level_body_part_examined_code is not None:
        anatomic_region_list = [(data_store.instance_level_body_part_examined_code, None)]
        logger.debug(" "*(indent+0) + f"Using the BodyPartExamined code: '{data_store.instance_level_body_part_examined_code}'")

    primary_anatomic_structure_list = select_first_available_value((
        ("PerFrame", data_store.perframe_frame_primary_anatomic_structure_list),
        ("Shared frame", data_store.shared_frame_primary_anatomic_structure_list),
        ("Instance level", data_store.instance_level_primary_anatomic_structure_list)
    ), "PrimaryAnatomicStructureSequence", context, indent=indent)

    # The laterality of the image ("L", "R", "B" or "U"): "U" (unpaired) also stops the fallback, and has no SPHN Laterality
    image_laterality = select_first_available_value((
        ("PerFrame", data_store.perframe_frame_laterality),
        ("Shared frame", data_store.shared_frame_laterality),
        ("Instance level", data_store.instance_level_laterality)
    ), "laterality", context, indent=indent)

    image_laterality_code = DataConverter.dicom_laterality_dict.get(image_laterality, None) if image_laterality is not None else None

    #
    # Create the SPHN BodySites
    #

    def create_sphn_code(code_tuple: CodeTuple) -> SPHNCode:
        assert isinstance(code_tuple, tuple) and len(code_tuple) == 3 and all(is_valid_string(item) for item in code_tuple)
        return SPHNCode(
            sphn_schema=sphn_schema,
            has_coding_system_and_version=code_tuple[0],
            has_identifier=code_tuple[1],
            has_name=code_tuple[2]
        )

    sphn_body_site_list: list[SPHNBodySite] = []
    used_keys: list[tuple[str, str|None]] = []

    for code, own_laterality_code in (anatomic_region_list or []) + (primary_anatomic_structure_list or []):

        laterality_code = own_laterality_code if own_laterality_code is not None else image_laterality_code

        # A body site with the same code and laterality only once (e.g. the same code in the region and structure sequences)
        key = (code[1], laterality_code[1] if laterality_code is not None else None)
        if key in used_keys:
            continue
        used_keys.append(key)

        sphn_body_site = SPHNBodySite(
            sphn_schema=sphn_schema,
            has_code=create_sphn_code(code),
            has_laterality=SPHNLaterality(sphn_schema=sphn_schema, has_code=create_sphn_code(laterality_code)) \
                if laterality_code is not None else None
        )

        # Use the SPHN BodySite of the imaging study (procedure level) if it already exists
        sphn_body_site_list.append(data_store.get_procedure_level_sphn_body_site(sphn_body_site, logger, indent=indent+2))

    return sphn_body_site_list if len(sphn_body_site_list) > 0 else None


#
# Edwin 2026-12-11
#
def create_sphn_imaging_metric_for_frame(context: Context, indent: int=0) -> SPHNImagingMetric|None:
    """
    Returns the SPHN ImagingMetric of the current frame, or None if there are no values, created from the values in the data_store,
        in this order of preference:
        1. the Real World Value Mapping: PerFrame, else Shared frame, else instance level (type code, unit, description)
        2. the PET Units and SUV Type (instance level): the SUV type code and the unit
        3. the Rescale Type: PerFrame, else Shared frame (Pixel Value Transformation), else instance level
           (Rescale Type, Modality LUT Type, or HU for an original CT Image): the unit only
    The frames of an instance with the same values share one SPHN ImagingMetric (DataStore.sphn_imaging_metric_dict).
    Parameters:
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger
    data_store = context.data_store
    sphn_schema = data_store.sphn_schema

    #
    # Select the values
    #

    metric: ImagingMetricTuple|None = select_first_available_value((
        ("PerFrame", data_store.perframe_frame_real_world_value_metric),
        ("Shared frame", data_store.shared_frame_real_world_value_metric),
        ("Instance level", data_store.instance_level_real_world_value_metric),
        ("PET", data_store.instance_level_pet_metric)
    ), "imaging metric", context, indent=indent)

    if metric is None:
        rescale_type = select_first_available_value((
            ("PerFrame", data_store.perframe_frame_rescale_type),
            ("Shared frame", data_store.shared_frame_rescale_type),
            ("Instance level", data_store.instance_level_rescale_type)
        ), "RescaleType", context, indent=indent)

        if rescale_type is not None:
            metric = get_imaging_metric_from_rescale_type(rescale_type, context, indent=indent+2)

    if metric is None:
        return None

    #
    # Create the SPHN ImagingMetric, or use the one of the instance with the same values
    #

    if data_store.sphn_imaging_metric_dict is None:
        data_store.sphn_imaging_metric_dict = {}

    sphn_imaging_metric = data_store.sphn_imaging_metric_dict.get(metric, None)

    if sphn_imaging_metric is None:

        type_code, unit_code, description = metric

        def create_sphn_code(code_tuple: CodeTuple) -> SPHNCode:
            assert isinstance(code_tuple, tuple) and len(code_tuple) == 3 and all(is_valid_string(item) for item in code_tuple)
            return SPHNCode(
                sphn_schema=sphn_schema,
                has_coding_system_and_version=code_tuple[0],
                has_identifier=code_tuple[1],
                has_name=code_tuple[2]
            )

        sphn_imaging_metric = SPHNImagingMetric(
            sphn_schema=sphn_schema,
            has_type_code=create_sphn_code(type_code) if type_code is not None else None,
            has_unit=SPHNUnit(sphn_schema=sphn_schema, has_code=create_sphn_code(unit_code)) if unit_code is not None else None,
            # The description only when there is no type code
            has_description=description if type_code is None else None
        )

        data_store.sphn_imaging_metric_dict[metric] = sphn_imaging_metric

        logger.debug(" "*(indent+0) + f"SPHN ImagingMetric created: type code '{type_code}', unit '{unit_code}', description '{description}'")

    return sphn_imaging_metric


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


#
# Edwin 2026-12-10
#
def get_plane_orientation_dataset_from_functional_group_item(
        functional_group_item: Dataset,
        functional_group_keyword: str,
        context: Context,
        indent: int=0
    ) -> Dataset|None:
    """
    Returns the DICOM PlaneOrientationSequence item (Dataset) of a Shared or Per-Frame functional group item, or None if not available.
    The returned item can contain the ImageOrientationPatient tag.
    Parameters:
        - functional_group_item: An item of the SharedFunctionalGroupsSequence or PerFrameFunctionalGroupsSequence
        - functional_group_keyword: The keyword of the functional groups sequence (used for logging)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0020,9116)
    # Keyword:              PlaneOrientationSequence
    # Value Representation: Sequence (SQ)
    # Type:	                Required (1) in the Plane Orientation (Patient) Macro
    # Value Multiplicity:   1 (exactly one item)

    # Location:
    #   [Shared|PerFrame]FunctionalGroupsSequence > PlaneOrientationSequence > ImageOrientationPatient (0020,0037)

    # Note:
    #   The Plane Orientation (Patient) Macro is either in the SharedFunctionalGroupsSequence or in the PerFrameFunctionalGroupsSequence

    # Check
    assert isinstance(functional_group_item, Dataset)
    assert is_valid_string(functional_group_keyword)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = functional_group_item.get("PlaneOrientationSequence", None)
    if value is None:
        logger.debug(" "*(indent+0) + f"DICOM {functional_group_keyword} > PlaneOrientationSequence tag was not found or empty")
        return None

    # It should be a sequence with exactly one item
    if not isinstance(value, Sequence) or len(value) != 1:
        logger.warning(" "*(indent+0) + f"DICOM {functional_group_keyword} > PlaneOrientationSequence tag has an unknown format")
        return None

    return value[0]


#
# Edwin 2026-12-10
#
def get_positioner_position_dataset_from_functional_group_item(
        functional_group_item: Dataset,
        functional_group_keyword: str,
        context: Context,
        indent: int=0
    ) -> Dataset|None:
    """
    Returns the DICOM PositionerPositionSequence item (Dataset) of a Shared or Per-Frame functional group item, or None if not available.
    The returned item can contain the PositionerPrimaryAngle and PositionerSecondaryAngle tags.
    Parameters:
        - functional_group_item: An item of the SharedFunctionalGroupsSequence or PerFrameFunctionalGroupsSequence
        - functional_group_keyword: The keyword of the functional groups sequence (used for logging)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0018,9405)
    # Keyword:              PositionerPositionSequence
    # Value Representation: Sequence (SQ)
    # Type:	                Required (1) in the X-Ray Positioner Macro (DICOM PS3.3 C.8.19.6.10)
    # Value Multiplicity:   1 (exactly one item)

    # Location:
    #   [Shared|PerFrame]FunctionalGroupsSequence > PositionerPositionSequence > PositionerPrimaryAngle (0018,1510)
    #                                                                          > PositionerSecondaryAngle (0018,1511)

    # Note:
    #   In the SharedFunctionalGroupsSequence: no DYNAMIC motion during the acquisition,
    #   in the PerFrameFunctionalGroupsSequence: DYNAMIC motion (Enhanced XA, Enhanced XRF)

    # Check
    assert isinstance(functional_group_item, Dataset)
    assert is_valid_string(functional_group_keyword)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = functional_group_item.get("PositionerPositionSequence", None)
    if value is None:
        logger.debug(" "*(indent+0) + f"DICOM {functional_group_keyword} > PositionerPositionSequence tag was not found or empty")
        return None

    # It should be a sequence with exactly one item
    if not isinstance(value, Sequence) or len(value) != 1:
        logger.warning(" "*(indent+0) + f"DICOM {functional_group_keyword} > PositionerPositionSequence tag has an unknown format")
        return None

    return value[0]


#
# Edwin 2026-12-10
#
def get_patient_orientation_in_frame_dataset_from_functional_group_item(
        functional_group_item: Dataset,
        functional_group_keyword: str,
        context: Context,
        indent: int=0
    ) -> Dataset|None:
    """
    Returns the DICOM PatientOrientationInFrameSequence item (Dataset) of a Shared or Per-Frame functional group item, or None if not available.
    The returned item can contain the PatientOrientation tag.
    Parameters:
        - functional_group_item: An item of the SharedFunctionalGroupsSequence or PerFrameFunctionalGroupsSequence
        - functional_group_keyword: The keyword of the functional groups sequence (used for logging)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0020,9450)
    # Keyword:              PatientOrientationInFrameSequence
    # Value Representation: Sequence (SQ)
    # Type:	                Required (1) in the Patient Orientation in Frame Macro
    # Value Multiplicity:   1 (exactly one item)

    # Location:
    #   [Shared|PerFrame]FunctionalGroupsSequence > PatientOrientationInFrameSequence > PatientOrientation (0020,0020)

    # Note:
    #   Used in enhanced projection multi-frame instances, e.g. Enhanced XA, Enhanced XRF, Breast Tomosynthesis, Breast Projection X-Ray

    # Check
    assert isinstance(functional_group_item, Dataset)
    assert is_valid_string(functional_group_keyword)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = functional_group_item.get("PatientOrientationInFrameSequence", None)
    if value is None:
        logger.debug(" "*(indent+0) + f"DICOM {functional_group_keyword} > PatientOrientationInFrameSequence tag was not found or empty")
        return None

    # It should be a sequence with exactly one item
    if not isinstance(value, Sequence) or len(value) != 1:
        logger.warning(" "*(indent+0) + f"DICOM {functional_group_keyword} > PatientOrientationInFrameSequence tag has an unknown format")
        return None

    return value[0]


#
# Edwin 2026-12-10
#
def get_frame_anatomy_dataset_from_functional_group_item(
        functional_group_item: Dataset,
        functional_group_keyword: str,
        context: Context,
        indent: int=0
    ) -> Dataset|None:
    """
    Returns the DICOM FrameAnatomySequence item (Dataset) of a Shared or Per-Frame functional group item, or None if not available.
    The returned item can contain the AnatomicRegionSequence, PrimaryAnatomicStructureSequence and FrameLaterality tags.
    Parameters:
        - functional_group_item: An item of the SharedFunctionalGroupsSequence or PerFrameFunctionalGroupsSequence
        - functional_group_keyword: The keyword of the functional groups sequence (used for logging)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0020,9071)
    # Keyword:              FrameAnatomySequence
    # Value Representation: Sequence (SQ)
    # Type:	                Required (1) in the Frame Anatomy macro
    # Value Multiplicity:   1 (exactly one item)

    # Location:
    #   [Shared|PerFrame]FunctionalGroupsSequence > FrameAnatomySequence > AnatomicRegionSequence (0008,2218)
    #                                                                    > PrimaryAnatomicStructureSequence (0008,2228)
    #                                                                    > FrameLaterality (0020,9072)

    # Note:
    #   Used in enhanced multi-frame instances, e.g. Enhanced CT, Enhanced MR, Enhanced XA, Enhanced XRF, Enhanced PET

    # Check
    assert isinstance(functional_group_item, Dataset)
    assert is_valid_string(functional_group_keyword)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = functional_group_item.get("FrameAnatomySequence", None)
    if value is None:
        logger.debug(" "*(indent+0) + f"DICOM {functional_group_keyword} > FrameAnatomySequence tag was not found or empty")
        return None

    # It should be a sequence with exactly one item
    if not isinstance(value, Sequence) or len(value) != 1:
        logger.warning(" "*(indent+0) + f"DICOM {functional_group_keyword} > FrameAnatomySequence tag has an unknown format")
        return None

    return value[0]


#
# Edwin 2026-12-10
#
def get_frame_anatomy_from_dicom(
        frame_anatomy_dataset: Dataset,
        level: str,
        context: Context,
        indent: int=0
    ) -> tuple[list[tuple[CodeTuple, CodeTuple|None]]|None, list[tuple[CodeTuple, CodeTuple|None]]|None, str|None]:
    """
    Returns a tuple with the anatomic region list, the primary anatomic structure list (each a list of
        (SNOMED CT body structure code, SPHN Laterality code or None) pairs, or None) and the FrameLaterality value
        ("L", "R", "B" or "U", or None) of a FrameAnatomySequence item
    Parameters:
        - frame_anatomy_dataset: The FrameAnatomySequence item
        - level: A description of where the item comes from (used for logging), e.g. "Shared frame"
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert isinstance(frame_anatomy_dataset, Dataset)
    assert is_valid_string(level)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    anatomic_region_list = get_anatomy_code_list_from_dicom(
        frame_anatomy_dataset, "AnatomicRegionSequence", "AnatomicRegionModifierSequence", context, indent=indent)
    primary_anatomic_structure_list = get_anatomy_code_list_from_dicom(
        frame_anatomy_dataset, "PrimaryAnatomicStructureSequence", "PrimaryAnatomicStructureModifierSequence", context, indent=indent)
    laterality = get_laterality_from_dicom(frame_anatomy_dataset, "FrameLaterality", context, indent=indent)

    logger.debug(" "*(indent+0) + f"{level} anatomic regions: '{anatomic_region_list}'" +
                 f", primary anatomic structures: '{primary_anatomic_structure_list}'" +
                 f", FrameLaterality: '{laterality}'")

    return (anatomic_region_list, primary_anatomic_structure_list, laterality)
