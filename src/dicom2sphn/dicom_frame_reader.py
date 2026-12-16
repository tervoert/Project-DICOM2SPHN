"""
dicom_frame_reader.py:
    Part of the example dicom2sphn package.
    It contains functions for reading DICOM Frame metadata for the SPHN ImagingFrame concept.
"""

from pydicom import Dataset
from pydicom.sequence import Sequence

from .context import Context
from .dicom_anatomical_projection_reader import (
    create_sphn_anatomical_projection_for_frame,
    get_column_angulation_from_dicom,
    get_image_orientation_from_dicom,
    get_patient_orientation_from_dicom,
    get_patient_orientation_in_frame_dataset_from_functional_group_item,
    get_plane_orientation_dataset_from_functional_group_item,
    get_positioner_angles_from_dicom,
    get_positioner_position_dataset_from_functional_group_item,
)
from .dicom_body_site_reader import (
    create_sphn_body_site_list_for_frame,
    get_frame_anatomy_dataset_from_functional_group_item,
    get_frame_anatomy_from_dicom,
)
from .dicom_contrast_agent_phase_reader import (
    create_sphn_contrast_agent_context_list_for_frame,
    get_contrast_bolus_usage_list_from_dicom,
    update_study_contrast_agent_given,
)
from .dicom_frame_datetime_reader import (
    create_frame_start_and_end_datetime,
    get_frame_acquisition_datetime_and_duration_from_dicom,
    get_frame_content_dataset_from_functional_group_item,
)
from .dicom_image_and_frame_type_reader import (
    get_frame_type_list_from_functional_group_item,
)
from .dicom_imaging_metric_reader import (
    ImagingMetricTuple,
    get_imaging_metric_from_real_world_value_mapping_sequence,
    get_imaging_metric_from_rescale_type,
    get_pixel_value_transformation_dataset_from_functional_group_item,
    get_rescale_type_from_dicom,
)
from .dicom_instance_reader import (
    create_sphn_pixel_dimensions,
    create_sphn_quantity_for_distance_in_mm,
    create_sphn_quantity_for_number_of_items,
    get_pixel_measures_from_dicom,
)
from .dicom_number_of_slices_reader import select_number_of_slices_for_frame
from .dicom_physiologic_state_reader import (
    create_sphn_physiologic_state_for_frame,
    get_physiological_state_from_dicom,
)
from .dicom_radiopharmaceutical_usage_reader import (
    get_radiopharmaceutical_usage_agent_number_list_from_dicom,
    select_sphn_radiopharmaceutical_administration_events_for_frame,
)
from .sphn_concepts.sphn_code import SPHNCode
from .sphn_concepts.sphn_image_dimensions import SPHNImageDimensions
from .sphn_concepts.sphn_imaging_metric import SPHNImagingMetric
from .sphn_concepts.sphn_pixel_dimensions import SPHNPixelDimensions
from .sphn_concepts.sphn_unit import SPHNUnit
from .tools import get_dicom_timezone, is_valid_string
from .value_selection import select_first_available_value

type CodeTuple = tuple[str, str, str]  # (coding scheme designator, code value, description) as used in the DataConverter dictionaries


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
    # FrameAcquisitionDateTime and FrameAcquisitionDuration: read below in the Shared and PerFrame functional groups,
    # only when not adding only unique frames (the datetimes make almost every frame unique)
    #

    read_frame_datetimes = not context.add_only_unique_sphn_imaging_frames
    dicom_timezone = get_dicom_timezone(dataset, context.local_timezone, logger, indent=indent+2) if read_frame_datetimes else None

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

            # Patient Physiological State functional group
            data_store.shared_frame_physiological_state = get_physiological_state_from_dicom(
                shared_functional_groups_sequence_dataset, "Shared frame", context, indent=indent+2)

            # Contrast/Bolus Usage functional group: ContrastBolusAgentNumber and ContrastBolusAgentPhase
            data_store.shared_frame_contrast_bolus_usage_list = get_contrast_bolus_usage_list_from_dicom(
                shared_functional_groups_sequence_dataset, "Shared frame", context, indent=indent+2)

            # Radiopharmaceutical Usage functional group (enhanced PET): RadiopharmaceuticalAgentNumber
            data_store.shared_frame_radiopharmaceutical_agent_number_list = get_radiopharmaceutical_usage_agent_number_list_from_dicom(
                shared_functional_groups_sequence_dataset, "Shared frame", context, indent=indent+2)

            # Frame Content functional group: FrameAcquisitionDateTime and FrameAcquisitionDuration
            if read_frame_datetimes:
                frame_content_dataset = get_frame_content_dataset_from_functional_group_item(
                    shared_functional_groups_sequence_dataset, "SharedFunctionalGroupsSequence", context, indent=indent+2)

                if frame_content_dataset is not None:
                    data_store.shared_frame_acquisition_datetime_duration = get_frame_acquisition_datetime_and_duration_from_dicom(
                        frame_content_dataset, "Shared frame", dicom_timezone, context, indent=indent+2)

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

        # Patient Physiological State functional group
        data_store.perframe_frame_physiological_state = get_physiological_state_from_dicom(
            per_frame_functional_groups_sequence_dataset, "PerFrame", context, indent=indent+2)

        # Contrast/Bolus Usage functional group: ContrastBolusAgentNumber and ContrastBolusAgentPhase
        data_store.perframe_frame_contrast_bolus_usage_list = get_contrast_bolus_usage_list_from_dicom(
            per_frame_functional_groups_sequence_dataset, "PerFrame", context, indent=indent+2)

        # Radiopharmaceutical Usage functional group (enhanced PET): RadiopharmaceuticalAgentNumber
        data_store.perframe_frame_radiopharmaceutical_agent_number_list = get_radiopharmaceutical_usage_agent_number_list_from_dicom(
            per_frame_functional_groups_sequence_dataset, "PerFrame", context, indent=indent+2)

        # Frame Content functional group: FrameAcquisitionDateTime and FrameAcquisitionDuration
        if read_frame_datetimes:
            frame_content_dataset = get_frame_content_dataset_from_functional_group_item(
                per_frame_functional_groups_sequence_dataset, "PerFrameFunctionalGroupsSequence", context, indent=indent+2)

            if frame_content_dataset is not None:
                data_store.perframe_frame_acquisition_datetime_duration = get_frame_acquisition_datetime_and_duration_from_dicom(
                    frame_content_dataset, "PerFrame", dicom_timezone, context, indent=indent+2)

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

    data_store.sphn_pixel_dimensions, data_store.sphn_image_dimensions = create_sphn_image_dimensions_for_frame(frame_number, context, indent=indent+2)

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

    # -------------------------------------------------------------------------------------------------------------

    #
    # SPHN PhysiologicState and cardiac procedural state code (created for every frame, used by the SPHN PET ImagingFrame)
    #

    data_store.sphn_subject_physiologic_state, data_store.sphn_cardiac_procedural_state_code = \
        create_sphn_physiologic_state_for_frame(context, indent=indent+2)

    if data_store.sphn_subject_physiologic_state is not None or data_store.sphn_cardiac_procedural_state_code is not None:
        logger.debug(" "*(indent+0) + "SPHN PhysiologicState or cardiac procedural state code added to the data_store")

    # -------------------------------------------------------------------------------------------------------------

    #
    # SPHN ContrastAgentContexts: the contrast agent administration events and phases (created for every frame,
    # used by the SPHN CT, MR and X-ray ImagingFrame)
    #

    data_store.sphn_contrast_agent_context_list = create_sphn_contrast_agent_context_list_for_frame(context, indent=indent+2)

    if data_store.sphn_contrast_agent_context_list is not None:
        logger.debug(" "*(indent+0) + f"{len(data_store.sphn_contrast_agent_context_list)} SPHN ContrastAgentContext(s) added to the data_store")

    # Remember whether a contrast agent was given in the study (if not, the phases are removed after the last series)
    update_study_contrast_agent_given(context, indent=indent+2)

    # -------------------------------------------------------------------------------------------------------------

    #
    # SPHN RadiopharmaceuticalAdministrationEvents (selected for every frame, used by the SPHN PET ImagingFrame)
    #

    data_store.sphn_radiopharmaceutical_administration_event_list_frame = \
        select_sphn_radiopharmaceutical_administration_events_for_frame(context, indent=indent+2)

    # -------------------------------------------------------------------------------------------------------------

    #
    # Frame start and end datetime (created for every frame, only when not adding only unique frames)
    #

    data_store.frame_start_datetime, data_store.frame_end_datetime = \
        create_frame_start_and_end_datetime(frame_number, context, indent=indent+2)


# -----------------------------------------------------------------------------------------------------------------
# Create SPHN objects from DICOM data
# -----------------------------------------------------------------------------------------------------------------


#
# Edwin 2026-12-09
#
def create_sphn_image_dimensions_for_frame(frame_number: int, context: Context, indent: int=0) -> tuple[SPHNPixelDimensions|None, SPHNImageDimensions|None]:
    """
    Returns a tuple with a new SPHN PixelDimensions and a new SPHN ImageDimensions for the current frame
        (each None if no metadata is available), created from the values in the data_store:
        - Rows, Columns and SamplesPerPixel: instance level
        - PixelSpacing, SliceThickness and SpacingBetweenSlices: PerFrame, with Shared frame and instance level as fallbacks (per value)
        - Number of slices: the stack of the frame (enhanced multi-frame), else NumberOfSlices (PET, NM), see docs/Pixel-and-Image-Dimensions.md
    Parameters:
        - frame_number: The frame number (1-based index)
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

    number_of_slices = select_number_of_slices_for_frame(frame_number, context, indent=indent)
    sphn_quantity_number_of_slices = create_sphn_quantity_for_number_of_items(number_of_slices, context, indent=indent+2) \
        if number_of_slices is not None else None

    #
    # Create the SPHN ImageDimensions
    #

    if sphn_pixel_dimensions is None \
        and sphn_quantity_rows is None \
        and sphn_quantity_columns is None \
        and sphn_quantity_number_of_slices is None \
        and sphn_quantity_slice_spacing is None \
        and sphn_quantity_slice_thickness is None:
        # ToDo: Edwin, and sphn_quantity_samples_per_pixel is None: (not an SPHN property yet)
        return (sphn_pixel_dimensions, None)

    sphn_image_dimensions = SPHNImageDimensions(
        sphn_schema=data_store.sphn_schema,
        has_number_of_rows=sphn_quantity_rows,
        has_number_of_columns=sphn_quantity_columns,
        has_number_of_slices=sphn_quantity_number_of_slices,
        has_slice_spacing=sphn_quantity_slice_spacing,
        has_slice_thickness=sphn_quantity_slice_thickness,
        has_pixel_dimensions=sphn_pixel_dimensions,
        has_number_of_samples_per_pixel=sphn_quantity_samples_per_pixel
    )

    return (sphn_pixel_dimensions, sphn_image_dimensions)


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
