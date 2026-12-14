"""
dicom_instance_reader.py:
    Part of the example dicom2sphn package.
    It contains functions for reading DICOM Instance level metadata (metadata that applies to all frames of an instance)
    for the SPHN ImagingFrame concept.
"""

import itertools

import numpy as np
import pydicom
from pydicom import Dataset

from .context import Context
from .data_converter import DataConverter
from .dicom_anatomical_projection_reader import (
    convert_code_sequence_item_to_code,
    get_column_angulation_from_dicom,
    get_image_orientation_from_dicom,
    get_patient_head_or_feet_first_from_dicom,
    get_patient_orientation_from_dicom,
    get_positioner_angle_increment_list_from_dicom,
    get_positioner_angles_from_dicom,
    get_positioner_motion_from_dicom,
    get_positioner_type_from_dicom,
    get_view_code_sequence_from_dicom,
    get_view_modifier_code_sequence_from_dicom,
    get_view_position_from_dicom,
)
from .dicom_body_site_reader import (
    convert_body_part_examined_term_to_code,
    get_anatomy_code_list_from_dicom,
    get_body_part_examined_from_dicom,
    get_laterality_from_dicom,
)
from .dicom_contrast_bolus_module_reader import process_dicom_contrast_information
from .dicom_frame_datetime_reader import get_acquisition_duration_from_dicom
from .dicom_image_and_frame_type_reader import get_image_type_list_from_dicom
from .dicom_imaging_metric_reader import (
    get_imaging_metric_from_real_world_value_mapping_sequence,
    get_pet_imaging_metric_from_dicom,
    get_rescale_type_from_dicom,
)
from .dicom_number_of_slices_reader import (
    get_number_of_slices_from_dicom,
    get_stack_number_of_slices_per_frame_from_dicom,
)
from .dicom_pet_isotope_module_reader import process_dicom_pet_isotope_information
from .dicom_physiologic_state_reader import get_physiological_state_from_dicom
from .dicom_synchronization_reader import create_sphn_synchronization_list_from_dicom
from .sphn_concepts.sphn_code import SPHNCode
from .sphn_concepts.sphn_data_compression_algorithm import SPHNDataCompressionAlgorithm
from .sphn_concepts.sphn_pixel_dimensions import SPHNPixelDimensions
from .sphn_concepts.sphn_quantity import SPHNQuantity
from .sphn_concepts.sphn_unit import SPHNUnit
from .tools import (
    combine_dicom_date_and_time,
    complete_dicom_datetime,
    get_dicom_timezone,
    is_clean_string,
    is_valid_string,
)

type SPHN_ImageFrame_content_qualification_ValueSet_Member = str

type ImagePosition = tuple[tuple[float, float, float], str]  # ((x, y, z), unit)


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
    sphn_schema = data_store.sphn_schema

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

    #
    # AcquisitionDuration (used for the end datetime of the SPHN ImagingFrame, only when not adding only unique frames)
    #

    if not context.add_only_unique_sphn_imaging_frames:
        data_store.instance_level_acquisition_duration = get_acquisition_duration_from_dicom(dataset, context, indent=indent+2)
        logger.debug(" "*(indent+0) + f"Instance level AcquisitionDuration: '{data_store.instance_level_acquisition_duration}' s")

    # -------------------------------------------------------------------------------------------------------------

    #
    # Rows, Columns and SamplesPerPixel (always at instance level)
    #

    # Stored as plain values in the data_store: the SPHN ImageDimensions are created per frame in dicom_frame_reader.py

    data_store.instance_level_rows = get_rows_from_dicom(dataset, context, indent=indent+2)
    data_store.instance_level_columns = get_columns_from_dicom(dataset, context, indent=indent+2)
    data_store.instance_level_samples_per_pixel = get_samples_per_pixel_from_dicom(dataset, context, indent=indent+2)

    logger.debug(" "*(indent+0) + f"Instance level Rows: '{data_store.instance_level_rows}'" +
                 f", Columns: '{data_store.instance_level_columns}'" +
                 f", SamplesPerPixel: '{data_store.instance_level_samples_per_pixel}'")

    #
    # Number of slices of the volume (stack): NumberOfSlices (PET, NM), and the stacks of enhanced multi-frame instances
    # (see docs/Pixel-and-Image-Dimensions.md)
    #

    data_store.instance_level_number_of_slices = get_number_of_slices_from_dicom(dataset, context, indent=indent+2)
    data_store.instance_level_stack_number_of_slices_per_frame = get_stack_number_of_slices_per_frame_from_dicom(dataset, context, indent=indent+2)

    logger.debug(" "*(indent+0) + f"Instance level NumberOfSlices: '{data_store.instance_level_number_of_slices}'")

    #
    # PixelSpacing, SliceThickness and SpacingBetweenSlices (instance level: legacy single-frame instances)
    #

    # For enhanced multi-frame instances these are found in the Shared or PerFrame PixelMeasuresSequence (see dicom_frame_reader.py)
    (
        data_store.instance_level_pixel_spacing,
        data_store.instance_level_slice_thickness,
        data_store.instance_level_spacing_between_slices
    ) = get_pixel_measures_from_dicom(dataset, "Instance level", context, indent=indent+2)

    # -------------------------------------------------------------------------------------------------------------

    #
    # Body site: BodyPartExamined, Anatomic Region Sequence, Primary Anatomic Structure Sequence and Laterality
    #

    # Note:
    #   Stored as codes in the data_store: the SPHN BodySites are created per frame in dicom_frame_reader.py
    #   Enhanced multi-frame: the FrameAnatomySequence (0020,9071) in the Shared or PerFrame functional groups is read in dicom_frame_reader.py

    body_part_examined_term = get_body_part_examined_from_dicom(dataset, context, indent=indent+2)

    if body_part_examined_term is not None:
        logger.debug(" "*(indent+0) + f"BodyPartExamined term: '{body_part_examined_term}'")
        data_store.instance_level_body_part_examined_code = convert_body_part_examined_term_to_code(body_part_examined_term, context, indent=indent+2)

    data_store.instance_level_anatomic_region_list = get_anatomy_code_list_from_dicom(
        dataset, "AnatomicRegionSequence", "AnatomicRegionModifierSequence", context, indent=indent+2)

    data_store.instance_level_primary_anatomic_structure_list = get_anatomy_code_list_from_dicom(
        dataset, "PrimaryAnatomicStructureSequence", "PrimaryAnatomicStructureModifierSequence", context, indent=indent+2)

    # The Image Laterality of the image, else the Laterality of the series (an ImageLaterality "U" (unpaired) is also used)
    data_store.instance_level_laterality = get_laterality_from_dicom(dataset, "ImageLaterality", context, indent=indent+2)
    if data_store.instance_level_laterality is None:
        data_store.instance_level_laterality = get_laterality_from_dicom(dataset, "Laterality", context, indent=indent+2)

    logger.debug(" "*(indent+0) + f"Instance level BodyPartExamined code: '{data_store.instance_level_body_part_examined_code}'" +
                 f", anatomic regions: '{data_store.instance_level_anatomic_region_list}'" +
                 f", primary anatomic structures: '{data_store.instance_level_primary_anatomic_structure_list}'" +
                 f", laterality: '{data_store.instance_level_laterality}'")

    # -------------------------------------------------------------------------------------------------------------

    #
    # Patient Physiological State at the instance level (a functional group macro, used when present at the instance level)
    #

    data_store.instance_level_physiological_state = get_physiological_state_from_dicom(dataset, "Instance level", context, indent=indent+2)

    if data_store.instance_level_physiological_state is not None:
        logger.debug(" "*(indent+0) + f"Instance level Patient Physiological State: '{data_store.instance_level_physiological_state}'")

    #
    # Cardiac and respiratory synchronization (the same for all frames of the instance)
    #

    data_store.sphn_synchronization_list = create_sphn_synchronization_list_from_dicom(dataset, context, indent=indent+2)

    if data_store.sphn_synchronization_list is not None:
        logger.debug(" "*(indent+0) + f"{len(data_store.sphn_synchronization_list)} SPHN Synchronization(s) added to the data_store")

    # -------------------------------------------------------------------------------------------------------------

    #
    # Imaging metric: Real World Value Mapping, PET Units and SUV Type, Rescale Type
    #

    # Note:
    #   Stored as values in the data_store: the SPHN ImagingMetric is created per frame in dicom_frame_reader.py
    #   Enhanced multi-frame: the Real World Value Mapping and Pixel Value Transformation functional groups are read in dicom_frame_reader.py

    data_store.instance_level_real_world_value_metric = get_imaging_metric_from_real_world_value_mapping_sequence(
        dataset, "Instance level", context, indent=indent+2)
    data_store.instance_level_pet_metric = get_pet_imaging_metric_from_dicom(dataset, context, indent=indent+2)
    data_store.instance_level_rescale_type = get_rescale_type_from_dicom(dataset, context, indent=indent+2)

    logger.debug(" "*(indent+0) + f"Instance level imaging metric: RealWorldValueMapping: '{data_store.instance_level_real_world_value_metric}'" +
                 f", PET: '{data_store.instance_level_pet_metric}'" +
                 f", RescaleType: '{data_store.instance_level_rescale_type}'")

    # -------------------------------------------------------------------------------------------------------------

    # 
    # LossyImageCompression
    #

    has_lossy_compression = get_lossy_image_compression_from_dicom(dataset, context, indent=indent+2) 

    if has_lossy_compression is not None:
        logger.debug(" "*(indent+0) + f"LossyImageCompression: '{has_lossy_compression}'")
    else:
        logger.debug(" "*(indent+0) + "LossyImageCompression not found")

    # 
    # LossyImageCompressionMethod
    #

    lossy_compression_method_list = get_lossy_image_compression_method_list_from_dicom(dataset, context, indent=indent+2) 

    if lossy_compression_method_list is not None:
        logger.debug(" "*(indent+0) + f"LossyImageCompressionMethod list: '{lossy_compression_method_list}'")
    else:
        logger.debug(" "*(indent+0) + "LossyImageCompressionMethod not found")

    # 
    # LossyImageCompressionRatio
    #

    lossy_compression_ratio_list = get_lossy_image_compression_ratio_list_from_dicom(dataset, context, indent=indent+2) 

    if lossy_compression_ratio_list is not None:
        logger.debug(" "*(indent+0) + f"LossyImageCompressionRatio list: '{lossy_compression_ratio_list}'")
    else:
        logger.debug(" "*(indent+0) + "LossyImageCompressionRatio not found")

    # 
    # Convert LossyImageCompression data to a list of SPHN DataCompressionAlgorithm
    #

    image_compression_algorithm_list = convert_to_data_compression_algorithm_list(has_lossy_compression, lossy_compression_method_list, lossy_compression_ratio_list, context, indent=indent+2)

    if image_compression_algorithm_list is not None:

        assert len(image_compression_algorithm_list) > 0

        if data_store.sphn_data_compression_algorithm_list is None:
            data_store.sphn_data_compression_algorithm_list = image_compression_algorithm_list
            n = len(image_compression_algorithm_list)
        else:
            n = 0
            for image_compression_algorithm in image_compression_algorithm_list:
                # Add if not similar to a previous SPHN ImagingFrame in the list (to avoid duplicates)
                if image_compression_algorithm not in data_store.sphn_data_compression_algorithm_list:
                    data_store.sphn_data_compression_algorithm_list.append(image_compression_algorithm)
                    n += 1
                else:
                    logger.debug(" "*(indent+2) + "SPHN DataCompressionAlgorithm is already in the list")

        logger.debug(" "*(indent+0) + f"Added {n} SPHN DataCompressionAlgorithm instances to the data_store.")
    else:
        logger.debug(" "*(indent+0) + "No SPHN DataCompressionAlgorithm metadatafound.")


    # -------------------------------------------------------------------------------------------------------------

    # 
    # ContentQualification
    #

    if data_store.sphn_imagingframe_content_qualification_valueset_member is None:

        content_qualification = get_content_qualification_from_dicom(dataset, context, indent=indent+2)

        if content_qualification is not None:
            logger.debug(" "*(indent+0) + f"SPHN ImagingFrame ContentQualification ValueSet member: '{content_qualification}'")
            data_store.sphn_imagingframe_content_qualification_valueset_member = content_qualification
        else:
            logger.debug(" "*(indent+0) + "No SPHN ImagingFrame ContentQualification metadata found")


    # -------------------------------------------------------------------------------------------------------------

    # 
    # Image Position (Patient)
    #

    # Note:
    #   Not available in CR, DX
    #   Available in CT, MR, PT, enhanced CT, enhanced MR, enhanced PT

    image_position = get_image_position_from_dicom(dataset, context, indent=indent+2) 

    if image_position is not None:

        # Create a NumPy array
        image_position_np = np.array([image_position[0][0], image_position[0][1], image_position[0][2]])

        # The image_position_np will be used later to calculate the slice location

        logger.debug(" "*(indent+0) + f"ImagePositionPatient vector: '[{image_position[0][0]}, {image_position[0][1]}, {image_position[0][2]}]', Unit UCUM code: '{image_position[1]}'")
    else:
        logger.debug(" "*(indent+0) + "ImagePositionPatient not found")

    # 
    # Image Orientation (Patient)
    #

    # Note:
    #   Not available in CR, DX
    #   Available in CT, MR, PT, enhanced CT, enhanced MR, enhanced PT

    image_orientation = get_image_orientation_from_dicom(dataset, context, indent=indent+2)

    # Store for the SPHN AnatomicalProjection (the imaging plane is derived per frame in dicom_frame_reader.py)
    data_store.instance_level_image_orientation = image_orientation

    if image_orientation is not None:
    
        # Create NumPy arrays
        image_orientation_row_np = np.array([image_orientation[0][0], image_orientation[0][1], image_orientation[0][2]])
        image_orientation_column_np = np.array([image_orientation[1][0], image_orientation[1][1], image_orientation[1][2]])

        # The image_orientation_row_np and image_orientation_column_np will be used later to calculate the slice location

        logger.debug(" "*(indent+0) + f"ImageOrientationPatient row vector:    '[{image_orientation[0][0]}, {image_orientation[0][1]}, {image_orientation[0][2]}]'")
        logger.debug(" "*(indent+0) + f"ImageOrientationPatient column vector: '[{image_orientation[1][0]}, {image_orientation[1][1]}, {image_orientation[1][2]}]'")
    else:
        logger.debug(" "*(indent+0) + "ImageOrientationPatient not defined")

    # 
    # Calculate the Normal and slice location to be able to sort the image slices in a 3D image volume
    #

    # Set initial value
    image_orientation_normal_np = None
    slice_location = None

    if image_position is not None and image_orientation is not None:
        
        # Check
        assert isinstance(image_position_np, np.ndarray)
        assert isinstance(image_orientation_row_np, np.ndarray)
        assert isinstance(image_orientation_column_np, np.ndarray)

        # Caluculate the normal to the imaging plane
        image_orientation_normal_np = np.cross(image_orientation_row_np, image_orientation_column_np)

        # Calculate the projection. The projection gives the ‘distance’ of each slice along the normal imaging axis. Also known as the slice location
        slice_location = np.dot(image_position_np, image_orientation_normal_np)

        logger.debug(" "*(indent+0) + f"SliceLocation (calculated): '{slice_location}'")

    else:
        logger.debug(" "*(indent+0) + "SliceLocation could not be calculated")

    # -------------------------------------------------------------------------------------------------------------

    #
    # View Code Sequence and View Modifier Code Sequence (Anatomical Projection)
    #

    # Note:
    #   Available in DX, MG, IO, CR (optional), CT, MR, PET, NM, US and others
    #   The SPHN AnatomicalProjection is created per frame in dicom_frame_reader.py

    view_code_sequence = get_view_code_sequence_from_dicom(dataset, context, indent=indent+2)

    if view_code_sequence is not None:

        view_code_item = view_code_sequence[0]

        data_store.instance_level_view_code = convert_code_sequence_item_to_code(
            view_code_item, DataConverter.dicom_view_code_dict, "ViewCodeSequence", context, indent=indent+2)

        view_modifier_code_sequence = get_view_modifier_code_sequence_from_dicom(view_code_item, context, indent=indent+2)

        if view_modifier_code_sequence is not None:

            view_modifier_code_list = []

            for view_modifier_code_item in view_modifier_code_sequence:
                code = convert_code_sequence_item_to_code(
                    view_modifier_code_item, DataConverter.dicom_view_modifier_code_dict, "ViewModifierCodeSequence", context, indent=indent+2)
                if code is not None and code not in view_modifier_code_list:
                    view_modifier_code_list.append(code)

            data_store.instance_level_view_modifier_code_list = view_modifier_code_list if len(view_modifier_code_list) > 0 else None

    logger.debug(" "*(indent+0) + f"Instance level view code: '{data_store.instance_level_view_code}'" +
                 f", view modifier codes: '{data_store.instance_level_view_modifier_code_list}'")

    #
    # View Position (Anatomical Projection)
    #

    # Note:
    #   Available in CR and DX: the ViewCodeSequence replaces the function of the ViewPosition

    view_position = get_view_position_from_dicom(dataset, context, indent=indent+2)

    if view_position is not None:

        data_store.instance_level_view_position_code = DataConverter.dicom_view_position_dict.get(view_position.upper(), None)

        if data_store.instance_level_view_position_code is None:
            logger.warning(" "*(indent+0) + f"DICOM ViewPosition: '{view_position}' could not be mapped to a known code")

    logger.debug(" "*(indent+0) + f"Instance level view position code: '{data_store.instance_level_view_position_code}'")

    #
    # Positioner Primary Angle and Positioner Secondary Angle (Anatomical Projection)
    #

    # Note:
    #   The C-arm angles with respect to the patient: XA Positioner Module (XA, RF) and DX Positioning Module (Positioner Type CARM)
    #   Not used for MG and Positioner Type MAMMOGRAPHIC: the same tags then have a different meaning (DICOM PS3.3 C.8.11.7)
    #   Enhanced XA/XRF: the X-Ray Positioner Macro in the Shared or PerFrame functional groups is read in dicom_frame_reader.py

    modality = dataset.get("Modality", None)
    positioner_type = get_positioner_type_from_dicom(dataset, context, indent=indent+2)

    data_store.instance_level_positioner_angles_applicable = \
        modality != "MG" and positioner_type != "MAMMOGRAPHIC" and (modality in ("XA", "RF") or positioner_type == "CARM")

    if data_store.instance_level_positioner_angles_applicable:

        (
            data_store.instance_level_positioner_primary_angle,
            data_store.instance_level_positioner_secondary_angle
        ) = get_positioner_angles_from_dicom(dataset, "Instance level", context, indent=indent+2)

        # Multi-frame instances with a moving C-arm: the angles above apply to the first frame
        if get_positioner_motion_from_dicom(dataset, context, indent=indent+2) == "DYNAMIC":
            data_store.instance_level_positioner_primary_angle_increment_list = \
                get_positioner_angle_increment_list_from_dicom(dataset, "PositionerPrimaryAngleIncrement", context, indent=indent+2)
            data_store.instance_level_positioner_secondary_angle_increment_list = \
                get_positioner_angle_increment_list_from_dicom(dataset, "PositionerSecondaryAngleIncrement", context, indent=indent+2)

            logger.debug(" "*(indent+0) + "Positioner Motion: 'DYNAMIC'" +
                         f", primary angle increments: '{data_store.instance_level_positioner_primary_angle_increment_list}'" +
                         f", secondary angle increments: '{data_store.instance_level_positioner_secondary_angle_increment_list}'")
    else:
        logger.debug(" "*(indent+0) + f"Positioner angles are not used (Modality: '{modality}', Positioner Type: '{positioner_type}')")

    #
    # Column Angulation (Anatomical Projection: cranial or caudal modifier)
    #

    # Note:
    #   The tilt of the X-ray beam of a column positioner: DX Positioning Module (Positioner Type COLUMN) and XRF Positioner Module (RF)
    #   ColumnAngulation (0018,1450) is equipment-based: positive values are tilted towards the head of the table,
    #   it is converted to the patient-based coordinate system with the head-first or feet-first position of the patient
    #   Enhanced XA/XRF: the patient-based ColumnAngulationPatient (0018,9447) in the X-Ray Positioner Macro is read in dicom_frame_reader.py

    data_store.instance_level_column_angulation_applicable = \
        modality != "MG" and (positioner_type == "COLUMN" or (modality == "RF" and positioner_type is None))

    if data_store.instance_level_column_angulation_applicable:

        column_angulation = get_column_angulation_from_dicom(dataset, "ColumnAngulation", context, indent=indent+2)

        if column_angulation is not None:

            head_or_feet_first = get_patient_head_or_feet_first_from_dicom(dataset, context, indent=indent+2)

            if head_or_feet_first == "HEAD":
                data_store.instance_level_column_angulation = column_angulation
            elif head_or_feet_first == "FEET":
                data_store.instance_level_column_angulation = -column_angulation
            else:
                logger.debug(" "*(indent+0) + f"ColumnAngulation: '{column_angulation}' degrees is not used:" +
                             " it is not known if the patient is positioned head-first or feet-first on the table")

            logger.debug(" "*(indent+0) + f"Instance level column angulation (patient-based): '{data_store.instance_level_column_angulation}' degrees")

    #
    # Patient Orientation (Anatomical Projection)
    #

    # Note:
    #   The patient directions of the rows and columns of the image, e.g. 'L\F' for a frontal chest radiograph
    #   Mainly used in projection images (CR, DX, MG, XA, RF, IO, ...) that have no ImageOrientationPatient
    #   Enhanced multi-frame: the PatientOrientationInFrameSequence (0020,9450) is read in dicom_frame_reader.py

    data_store.instance_level_patient_orientation = get_patient_orientation_from_dicom(dataset, context, indent=indent+2)

    if data_store.instance_level_patient_orientation is not None:
        logger.debug(" "*(indent+0) + f"Instance level PatientOrientation: '{data_store.instance_level_patient_orientation}'")
    else:
        logger.debug(" "*(indent+0) + "PatientOrientation not defined")

    # -------------------------------------------------------------------------------------------------------------

    #
    # Contrast/Bolus
    #
    
    # Only for CT, X-rax, MR images , etc.
    if dataset.get("Modality", None) in ["CT", "MR", "XA", "RF", "US", "MG", "RTIMAGE",     # Both Legacy and Enhanced Module
                                         "CR", "DX", "IO", "ES", "GM", "XC", "OT", "SC",    # Only Legacy Module (SC only multi-frame)
                                         "OP", "OPT", "IVOCT" ]:                            # Only Enhanced Module

        logger.debug(" "*(indent+0) + "Start processing Contrast/Bolus information from DICOM dataset")

        process_dicom_contrast_information(dataset, context, indent=indent+2)

        if data_store.sphn_contrast_agent_administration_event_list is not None:
            logger.debug(" "*(indent+0) + f"SPHN Contrast Agent Administration Event list in the data_store contains {len(data_store.sphn_contrast_agent_administration_event_list)} event(s)")
        else:
            logger.debug(" "*(indent+0) + "No SPHN Contrast Agent Administration Event metadata found")

    # -------------------------------------------------------------------------------------------------------------

    #
    # PET Isotope (Radiopharmaceutical and Radionuclide)
    #

    # Only for PET images (Modality "PT"): NM images have a similar NM Isotope module, but use other DICOM code tables (CID 25 and CID 18)
    if dataset.get("Modality", None) == "PT":

        logger.debug(" "*(indent+0) + "Start processing PET Isotope information from DICOM dataset")

        process_dicom_pet_isotope_information(dataset, context, indent=indent+2)

        if data_store.sphn_radiopharmaceutical_administration_event_list is not None:
            logger.debug(" "*(indent+0) + f"SPHN Radiopharmaceutical Administration Event list in the data_store contains {len(data_store.sphn_radiopharmaceutical_administration_event_list)} event(s)")
        else:
            logger.debug(" "*(indent+0) + "No SPHN Radiopharmaceutical Administration Event metadata found")


    # -------------------------------------------------------------------------------------------------------------

    #
    # Real World Value Mapping Sequence for SPHN Imaging Metric
    #


    # -------------------------------------------------------------------------------------------------------------


# -----------------------------------------------------------------------------------------------------------------
# Create SPHN objects from DICOM data
# -----------------------------------------------------------------------------------------------------------------

#
# Edwin 2026-11-11
#
def create_sphn_pixel_dimensions(dicom_pixel_spacing: tuple[float,float], context: Context, indent: int=0) -> SPHNPixelDimensions:
    """
    Creates SPHN Pixel Dimensions object
    Parameters:
        - dicom_pixel_spacing: The DICOM PixelSpacing values as a tuple of two floats [row_spacing, column_spacing]
        - context: The Context object that contains the logger and other relevant information
        - indent: The indentation level for logging messages (default is 0)
    """
    assert isinstance(dicom_pixel_spacing, tuple)
    assert len(dicom_pixel_spacing) == 2 \
        and isinstance(dicom_pixel_spacing[0], float) \
        and isinstance(dicom_pixel_spacing[1], float)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    sphn_schema = context.sphn_schema

    # Set unit using UCUM annotation for row and column spacing
    row_unit_code = ("UCUM", "mm", "millimeter")    # The DICOM unit for PixelSpacing is always "mm"
    column_unit_code = ("UCUM", "mm", "millimeter") # The DICOM unit for PixelSpacing is always "mm"

    sphn_code_row = SPHNCode(
        sphn_schema=sphn_schema,
        has_coding_system_and_version=row_unit_code[0],
        has_identifier=row_unit_code[1],
        has_name=row_unit_code[2]
        )
    sphn_code_col = SPHNCode(
        sphn_schema = sphn_schema,
        has_coding_system_and_version = column_unit_code[0],
        has_identifier = column_unit_code[1],
        has_name = column_unit_code[2]
        )
    sphn_unit_row = SPHNUnit(
        sphn_schema = sphn_schema,
        has_code = sphn_code_row
        )
    sphn_unit_col = SPHNUnit(
        sphn_schema = sphn_schema,
        has_code = sphn_code_col
        )
    sphn_quantity_row = SPHNQuantity(
        sphn_schema = sphn_schema,
        has_value = dicom_pixel_spacing[0],
        has_unit = sphn_unit_row
        )
    sphn_quantity_col = SPHNQuantity(
        sphn_schema = sphn_schema,
        has_value = dicom_pixel_spacing[1],
        has_unit = sphn_unit_col
        )
    sphn_pixel_dimensions = SPHNPixelDimensions(
        sphn_schema = sphn_schema,
        has_row_spacing = sphn_quantity_row,
        has_column_spacing = sphn_quantity_col
        )

    return sphn_pixel_dimensions


#
# Edwin 2026-10-22
#
def create_sphn_quantity_for_number_of_items(number_of_items: int, context: Context, indent: int=0) -> SPHNQuantity:
    """
    Creates SPHN Quantity object for the number of items
    Parameters:
        - number_of_items: The number of items as an integer
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """
    assert isinstance(number_of_items, int)
    assert number_of_items >= 0
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    sphn_schema = context.sphn_schema

    # Set unit using UCUM annotation
    unit_code = ("UCUM", "cblnbcbr", "{#}") # SPHN UCUM unit code, label: "{#}", comment: "number"

    sphn_code = SPHNCode( 
        sphn_schema = sphn_schema,
        has_coding_system_and_version = unit_code[0],
        has_identifier = unit_code[1],
        has_name = unit_code[2]
        )
    sphn_unit = SPHNUnit(
        sphn_schema = sphn_schema,
        has_code = sphn_code
        )
    sphn_quantity = SPHNQuantity(
        sphn_schema = sphn_schema,
        has_value = number_of_items,
        has_unit = sphn_unit
        )

    return sphn_quantity

#
# Edwin 2026-10-22
#
def create_sphn_quantity_for_distance_in_mm(distance: float, context: Context, indent: int=0) -> SPHNQuantity:
    """
    Creates SPHN Quantity object for the distance in millimeters
    Parameters:
        - distance: The distance in millimeters as a float
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """
    assert isinstance(distance, (int, float))
    assert distance >= 0
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    sphn_schema = context.sphn_schema

    # Set unit using UCUM annotation
    unit_code = ("UCUM", "mm", "mm") # SPHN UCUM unit code, label: "mm", comment: "millimeters"

    sphn_code = SPHNCode( 
        sphn_schema = sphn_schema,
        has_coding_system_and_version = unit_code[0],
        has_identifier = unit_code[1],
        has_name = unit_code[2]
        )
    sphn_unit = SPHNUnit(
        sphn_schema = sphn_schema,
        has_code = sphn_code
        )
    sphn_quantity = SPHNQuantity(
        sphn_schema = sphn_schema,
        has_value = distance,
        has_unit = sphn_unit
        )

    return sphn_quantity


# -----------------------------------------------------------------------------------------------------------------
# DICOM tag reading functions for SPHN ImagingFrame metadata at instance level
# -----------------------------------------------------------------------------------------------------------------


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


#
# Edwin 2026-12-09
#
def get_pixel_measures_from_dicom(
        dataset: Dataset,
        level: str,
        context: Context,
        indent: int=0
    ) -> tuple[tuple[float,float]|None, float|None, float|None]:
    """
    Returns a tuple with the values of the DICOM PixelSpacing, SliceThickness and SpacingBetweenSlices tags
        (each None if not available) found directly in the given dataset.
    The dataset can be the instance level dataset (legacy single-frame) or a PixelMeasuresSequence item
        of the Shared or PerFrame functional groups (enhanced multi-frame).
    Parameters:
        - dataset: The DICOM Dataset that contains the DICOM DataElements (tags)
        - level: A description of where the dataset comes from (used for logging), e.g. "Instance level"
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert isinstance(dataset, Dataset)
    assert is_valid_string(level)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    pixel_spacing = get_pixel_spacing_from_dicom(dataset, context, indent=indent)
    slice_thickness = get_slice_thickness_from_dicom(dataset, context, indent=indent)
    spacing_between_slices = get_spacing_between_slices_from_dicom(dataset, context, indent=indent)

    logger.debug(" "*(indent+0) + f"{level} PixelSpacing: '{pixel_spacing}' mm" +
                 f", SliceThickness: '{slice_thickness}' mm" +
                 f", SpacingBetweenSlices: '{spacing_between_slices}' mm")

    return (pixel_spacing, slice_thickness, spacing_between_slices)


#
# Edwin 2026-11-11
#
def get_pixel_spacing_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> tuple[float,float]|None:
    """
    Returns the value corresponding to the value of the DICOM PixelSpacing tag
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0028,0030)
    # Keyword:              PixelSpacing
    # Value Representation: Decimal String (DS)
    # Type:	                Required (1) / Conditionally Required (1C)
    # Value Multiplicity:   2

    # Note:
    #   Maybe available in CR, DX
    #   Available in CT, MR, PT, enhanced CT, enhanced MR, enhanced PT

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    # Get the value of the DICOM PixelSpacing tag
    value = dataset.get("PixelSpacing", None)

    if value is None:
        logger.debug(" "*(indent+0) + "DICOM PixelSpacing tag was not found or empty")
        return None

    if not isinstance(value, pydicom.multival.MultiValue) \
       or len(value) != 2:
        logger.warning(" "*(indent+0) + "DICOM PixelSpacing tag has invalid format")
        return None

    try:
        pixel_spacing = (float(value[0]), float(value[1]))
    except (ValueError, TypeError):
        logger.warning(" "*(indent+0) + "DICOM PixelSpacing values could not be converted to float values")
        return None
    
    if pixel_spacing[0] < 0.0 or pixel_spacing[1] < 0.0:
        logger.warning(" "*(indent+0) + f"DICOM PixelSpacing values: '{pixel_spacing}' are likely not valid")
        return None

    return pixel_spacing

#
# Edwin 2026-10-22
#
def get_rows_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> int|None:
    """
    Returns the number of rows corresponding to the value of the DICOM Rows tag
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0028,0010)
    # Keyword:              Rows
    # Value Representation: Unsigned Short (US)
    # Type:	                Required (1)
    # Value Multiplicity:   1

    # Note:
    #   Available in CR, DX, CT, MR, PT, enhanced CT, enhanced MR, enhanced PT

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = dataset.get("Rows", None)
    if value is None:
        logger.debug(" "*(indent+0) + "DICOM Rows tag was not found or empty")
        return None

    if not isinstance(value, int):
        logger.warning(" "*(indent+0) + "DICOM Rows tag has invalid format")
        return None

    # Should already be int
    number_of_rows = value

    if number_of_rows < 0:
        logger.warning(" "*(indent+0) + f"DICOM Rows tag value: '{number_of_rows}' is likely not a valid value")
        return None

    return number_of_rows


#
# Edwin 2026-10-22
#
def get_columns_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> int|None:
    """
    Returns the number of columns corresponding to the value of the DICOM Columns tag
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0028,0011)
    # Keyword:              Columns
    # Value Representation: Unsigned Short (US)
    # Type:	                Required (1)
    # Value Multiplicity:   1

    # Note:
    #   Available in CR, DX, CT, MR, PT, enhanced CT, enhanced MR, enhanced PT

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = dataset.get("Columns", None)
    if value is None:
        logger.debug(" "*(indent+0) + "DICOM Columns tag was not found or empty")
        return None

    if not isinstance(value, int):
        logger.warning(" "*(indent+0) + "DICOM Columns tag has invalid format")
        return None

    # Should already be int
    number_of_columns = value

    if number_of_columns < 0:
        logger.warning(" "*(indent+0) + f"DICOM Columns tag value: '{number_of_columns}' is likely not a valid value")
        return None

    return number_of_columns


#
# Edwin 2026-07-30
#
def get_spacing_between_slices_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> float|None:
    """
    Returns the spacing corresponding to the value of the DICOM SpacingBetweenSlices tag
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0018,0088) 
    # Keyword:              SpacingBetweenSlices
    # Value Representation: Decimal String (DS)
    # Type:	                Optional (3)
    # Value Multiplicity:   1

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = dataset.get("SpacingBetweenSlices", None)
    if value is None:
        logger.debug(" "*(indent+0) + "DICOM SpacingBetweenSlices tag was not found or empty")  
        return None
    
    if not isinstance(value, pydicom.valuerep.DSfloat):
        logger.warning(" "*(indent+0) + "DICOM SpacingBetweenSlices tag has an unknown format")
        return None
    
    # Try to convert DSfloat to float
    try:
        spacing_between_slices = float(value)
    except (ValueError, TypeError):
        logger.warning(" "*(indent+0) + "DICOM SpacingBetweenSlices tag value could not be converted to a float value")
        return None

    if spacing_between_slices < 0:
        # A negative value is allowed in some IODs (e.g. the NM Reconstruction Module, PS3.3 C.8.4.15),
        # where the sign gives the stacking direction relative to the first slice. SPHN stores the spacing
        # as a distance, so only the magnitude is kept.
        logger.debug(" "*(indent+0) + f"DICOM SpacingBetweenSlices tag value '{spacing_between_slices}' is negative (stacking direction); using its absolute value")
        spacing_between_slices = abs(spacing_between_slices)

    if spacing_between_slices == 0:
        logger.warning(" "*(indent+0) + "DICOM SpacingBetweenSlices tag value is 0 and therefore ignored")
        return None

    return spacing_between_slices


#
# Edwin 2026-10-22
#
def get_slice_thickness_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> float|None:
    """
    Returns the slice thicknes corresponding to the value of the DICOM SliceThickness tag
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0018,0050) 
    # Keyword:              SliceThickness
    # Value Representation: Decimal String (DS)
    # Type:	                Required, Empty if Unknown (2)
    # Value Multiplicity:   1

    # Note:
    #   Not available in CR, DX
    #   Available in CT, MR, PT, enhanced CT, enhanced MR, enhanced PT

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = dataset.get("SliceThickness", None)
    if value is None:
        logger.debug(" "*(indent+0) + "DICOM SliceThickness tag was not found or empty")  
        return None

    if not isinstance(value, pydicom.valuerep.DSfloat):
        logger.warning(" "*(indent+0) + "DICOM SliceThickness tag has an unknown format")
        return None
    
    # Try to convert DSfloat to float
    try:
        slice_thickness = float(value)
    except (ValueError, TypeError):
        logger.warning(" "*(indent+0) + "DICOM SliceThickness tag value could not be converted to a float value")
        return None

    if slice_thickness < 0:
        logger.warning(" "*(indent+0) + f"DICOM SliceThickness tag value: '{slice_thickness}' may not be a valid value")
        return None

    return slice_thickness


#
# Edwin 2026-10-22
#
def get_samples_per_pixel_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> int|None:
    """
    Returns the number of samples per pixel corresponding to the value of the DICOM SamplesPerPixel tag
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0028,0002)
    # Keyword:              SamplesPerPixel
    # Value Representation: Unsigned Short (US)
    # Type:	                Required (1)
    # Value Multiplicity:   1

    # Note:
    #   Available in CR, DX, CT, MR, PT, enhanced CT, enhanced MR, enhanced PT

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = dataset.get("SamplesPerPixel", None)
    if value is None:
        logger.debug(" "*(indent+0) + "DICOM SamplesPerPixel tag was not found or empty")  
        return None

    if not isinstance(value, int):
        logger.warning(" "*(indent+0) + "DICOM SamplesPerPixel tag has an unknown format")
        return None
            
    # Should already be int
    samples_per_pixel = value

    if samples_per_pixel < 0:
        logger.warning(" "*(indent+0) + f"DICOM SamplesPerPixel tag value: '{samples_per_pixel}' is likely not a valid value")
        return None

    return samples_per_pixel


#
# Edwin 2026-07-31
#
def get_lossy_image_compression_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> bool | None:
    """
    Returns the boolean value corresponding to the value of the DICOM LossyImageCompression tag
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0028,2110)
    # Keyword:              LossyImageCompression
    # Value Representation: Code String (CS)
    # Type:	                Optional (3)
    # Value Multiplicity:   1

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = dataset.get("LossyImageCompression", None)
    if value is None:
        logger.debug(" "*(indent+0) + "DICOM LossyImageCompression tag was not found or empty")
        return None

    # It should be a string
    if not isinstance(value, str):
        logger.warning(" "*(indent+0) + "DICOM LossyImageCompression tag has an unknown format")
        return None

    # Remove whitespace
    lossy_image_compression_code = value.strip()

    # Check if value is not empty
    if len(lossy_image_compression_code) == 0:
        logger.debug(" "*(indent+0) + "DICOM LossyImageCompression tag value contains only whitespace")
        return None

    # Check if it is a know DICOM code and convert to a corresponding boolean value
    has_lossy_image_compression = DataConverter.dicom_lossy_image_compression_code_dict.get(lossy_image_compression_code, None)

    if has_lossy_image_compression is None:
        logger.warning(" "*(indent+0) + f"DICOM LossyImageCompression tag value: '{lossy_image_compression_code}' could not be converted to a corresponding boolean value")
        return None
    
    # Check conversion is ok
    assert isinstance(has_lossy_image_compression, bool)

    return has_lossy_image_compression

#
# Edwin 2026-07-31
#
def get_lossy_image_compression_method_list_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> list[str|None] | None:
    """
    Returns a list with method strings corresponding to the values of the DICOM LossyImageCompressionMethod tag
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    Note: The output list with methods can have a corresponding list with ratios. Therefore,
          the order of methods in this list should correspond to the order of ratios in the other list
    """

    # Tag:                  (0028,2114)
    # Keyword:              LossyImageCompressionMethod
    # Value Representation: Code String (CS)
    # Type:	                Optional (3)
    # Value Multiplicity:   1-n

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    # Set initial value
    method_str_list = []

    value = dataset.get("LossyImageCompressionMethod", None)
    if value is None:
        logger.debug(" "*(indent+0) + "DICOM LossyImageCompressionMethod tag was not found or empty")
        return None

    # It could be a multi-valued tag
    if isinstance(value, pydicom.multival.MultiValue):

        # For each value in the multi-value list
        for value_item in value:

            if not isinstance(value_item, str):
                logger.warning(" "*(indent+0) + "DICOM LossyImageCompressionMethod tag value-item has an unknown format")
                
                # Add None to the list, to keep the same order
                method_str_list.append(None)
                continue

            # Remove whitespace
            compression_method = value_item.strip()

            # Check if value is not empty
            if len(compression_method) == 0:
                logger.debug(" "*(indent+0) + "DICOM LossyImageCompressionMethod tag value-item contains only whitespace")
                
                # Add None to the list, to keep the same order
                method_str_list.append(None)
                continue

            # Add to the list
            method_str_list.append(compression_method)

    # It could be a single-valued tag, a string
    elif isinstance(value, str):

        # Remove whitespace
        compression_method = value.strip()

        # Check if value is not empty
        if len(compression_method) == 0:
            logger.debug(" "*(indent+0) + "DICOM LossyImageCompressionMethod tag value contains only whitespace")
            return None
        
        # Add as single item to the list
        method_str_list=[compression_method]

    else:
        logger.warning(" "*(indent+0) + "DICOM LossyImageCompressionMethod tag has an unknown format")
        return None

    return method_str_list if len(method_str_list)>0 else None

#
# Edwin 2026-07-31
#
def get_lossy_image_compression_ratio_list_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> list[float|None] | None:
    """
    Returns a list of ratios corresponding to the values of the DICOM LossyImageCompressionRatio tag
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    Note: The output list with ratios can have a corresponding list with methods. Therefore,
          the order of ratios in this list should correspond to the order of methods in the other list
    """

    # Tag:                  (0028,2112)
    # Keyword:              LossyImageCompressionRatio
    # Value Representation: Decimal String (DS)
    # Type:	                Optional (3)
    # Value Multiplicity:   1-n

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    # Set initial value
    ratio_float_list = []

    value = dataset.get("LossyImageCompressionRatio", None)
    if value is None:
        logger.debug(" "*(indent+0) + "DICOM LossyImageCompressionRatio tag was not found or empty")
        return None

    # It could be a multi-valued tag
    if isinstance(value, pydicom.multival.MultiValue):

        # For each value in the multi-value list
        for value_item in value:
            
            if not isinstance(value_item, pydicom.valuerep.DSfloat):
                logger.warning(" "*(indent+0) + "DICOM LossyImageCompressionRatio tag value-item has an unknown format")
                
                # Add None to the list, to keep the same order
                ratio_float_list.append(None)
                continue

            # Try to convert DSfloat to float
            try:
                algorithm_ratio = float(value_item)
            except (ValueError, TypeError):
                logger.warning(" "*(indent+0) + "DICOM LossyImageCompressionRatio tag value_item could not be converted to a float value")

                # Add None to the list, to keep the same order
                ratio_float_list.append(None)
                continue

            # Add to the list
            ratio_float_list.append(algorithm_ratio)

    # It could be a single-valued tag, a DSfloat
    elif isinstance(value, pydicom.valuerep.DSfloat):

        # Try to convert DSfloat to float
        try:
            algorithm_ratio = float(value)
        except (ValueError, TypeError):
            logger.warning(" "*(indent+0) + "DICOM LossyImageCompressionRatio tag value could not be converted to a float value")
            return None

        # Add single value to a list
        ratio_float_list.append(algorithm_ratio)

    else:
        logger.warning(" "*(indent+0) + "DICOM LossyImageCompressionRatio tag has an unknown format")
        return None

    return ratio_float_list if len(ratio_float_list)>0 else None

#
# Edwin 2026-08-01
#
def convert_to_data_compression_algorithm_list(
        has_lossy_compression: bool|None, 
        lossy_compression_method_list: list|None, 
        lossy_compression_ratio_list: list|None,
        context: Context,
        indent: int=0
    ) -> list[SPHNDataCompressionAlgorithm]|None:
    
    """
    Returns a list with unique SPHN DataCompressionAlgorithm instances corresponding to the values of the DICOM LossyImageCompression, LossyImageCompressionMethod and LossyImageCompressionRatio tags
    Parameters:
        - has_lossy_compression is a boolean value corresponding to the DICOM LossyImageCompression tag
        - lossy_compression_method_list is a list of strings corresponding to the DICOM LossyImageCompressionMethod tag
        - lossy_compression_ratio_list is a list of floats corresponding to the DICOM LossyImageCompressionRatio tag
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Checks
    assert has_lossy_compression is None or isinstance(has_lossy_compression,bool)
    assert lossy_compression_method_list is None or isinstance(lossy_compression_method_list,list)
    assert lossy_compression_ratio_list is None or isinstance(lossy_compression_ratio_list,list)
    assert isinstance(context, Context)
    assert isinstance(indent, int) and indent>=0

    logger = context.logger
    sphn_schema = context.sphn_schema

    image_compression_algorithm_list = []

    # Check if there is any usefull info
    if has_lossy_compression is not None \
        or lossy_compression_method_list is not None \
        or lossy_compression_ratio_list is not None:

        # Create empty list when None
        if lossy_compression_method_list is None:
            method_list = []
        else:
            method_list = lossy_compression_method_list

        if lossy_compression_ratio_list is None:
            ratio_list = []
        else:
            ratio_list = lossy_compression_ratio_list

        # Zipping with zip_longest and filling with 'None'
        zipped_list = list(itertools.zip_longest(method_list, ratio_list, fillvalue=None))

        for method, ratio in zipped_list:

            has_method = None
            has_type = None
            has_ratio = None

            # Check if method is a string or None
            if method is not None:

                assert isinstance(method, str)

                result = DataConverter.dicom_data_compression_method_dict.get(method.upper(), None)

                if result is not None:

                    assert len(result) == 3

                    if is_clean_string(result[0]):

                        assert sphn_schema.is_sphn_data_compression_algorithm_method_value_set_member(result[0])

                        has_method = result[0]
                        logger.debug(" "*(indent+0) + f"DICOM LossyImageCompressionMethod tag value-item: '{method}' was converted to"+
                                     f" a corresponding SPHN DataCompressionAlgorithm_method ValueSet member: '{has_method}'")
                    else:
                        logger.warning(" "*(indent+0) + "Expected a clean string for DICOM LossyImageCompressionMethod tag" +
                                       f" value-item: '{method}' but found: '{result[0]}' in conversion table")

                    if is_valid_string(result[1]):

                        assert sphn_schema.is_sphn_data_compression_algorithm_type_value_set_member(result[1])

                        has_type = result[1]
                        logger.debug(" "*(indent+0) + f"DICOM LossyImageCompressionMethod tag value-item: '{method}' was converted to"+
                                     f" a corresponding SPHN DataCompressionAlgorithm_type ValueSet member: '{has_type}'")
                    else:
                        logger.warning(" "*(indent+0) + "Expected a valid string for DICOM LossyImageCompressionMethod tag" +
                                       f" value-item: '{method}' but found: '{result[1]}' in conversion table")
                else:
                    logger.warning(" "*(indent+0) + f"DICOM LossyImageCompressionMethod tag value-item: '{method}'" +
                                   " could not be converted to a corresponding SPHN DataCompressionAlgorithm_method ValueSet member" +
                                   " and SPHN DataCompressionAlgorithm_type ValueSet member")
            if ratio is not None:

                assert isinstance(ratio, float)

                if ratio > 0.00:

                    sphn_code_ratio = SPHNCode( 
                        sphn_schema = sphn_schema,
                        has_identifier = "cblratiocbr",  # SPHN UCUM unit code, label: "{ratio}", comment: "ratio"
                        has_coding_system_and_version = "UCUM"
                        )
                    sphn_unit_ratio = SPHNUnit(
                        sphn_schema = sphn_schema,
                        has_code = sphn_code_ratio
                        )
                    sphn_quantity_ratio = SPHNQuantity(
                        sphn_schema = sphn_schema,
                        has_value = ratio,
                        has_unit = sphn_unit_ratio
                        )

                    has_ratio = sphn_quantity_ratio

                    logger.debug(" "*(indent+0) + f"DICOM LossyImageCompressionRatio tag value-item: '{ratio}'")
                else:
                    logger.warning(" "*(indent+0) + f"Expected a positive float for DICOM LossyImageCompressionRatio tag but found: '{ratio}'")


            # Check if values comply with each other
            if not has_lossy_compression and method is not None:
                logger.warning(" "*(indent+0) + f"DICOM LossyImageCompressionMethod tag has '{method}' indicated, while DICOM LossyImageCompression was set to '{has_lossy_compression}'.")

            # Check if values comply with each other
            if not has_lossy_compression and ratio is not None:
                logger.warning(" "*(indent+0) + f"DICOM LossyImageCompressionRatio tag has '{ratio}' indicated, while DICOM LossyImageCompression was set to '{has_lossy_compression}'.")

            # Check if there is any usefull info to create an SPHN DataCompressionAlgorithm instance
            if has_lossy_compression is not None or has_method is not None or has_type is not None or has_ratio is not None:

                sphn_data_compression_algorithm = SPHNDataCompressionAlgorithm(
                    sphn_schema=sphn_schema,
                    has_name = None,
                    has_version = None,
                    has_description = None,
                    has_uniform_resource_locator = None,
                    has_type=has_type,
                    has_method=has_method,
                    has_ratio=has_ratio
                )

                # Check if it is already in the list
                if sphn_data_compression_algorithm not in image_compression_algorithm_list:
                    image_compression_algorithm_list.append(sphn_data_compression_algorithm)
                else:
                    logger.debug(" "*(indent+2) + "SPHN DataCompressionAlgorithm is already in the list")

    return image_compression_algorithm_list if len(image_compression_algorithm_list)>0 else None

#
# Edwin 2026-08-02
#
def get_content_qualification_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> SPHN_ImageFrame_content_qualification_ValueSet_Member | None:
    """
    Returns the SPHN ImagingSeries_contentQualification ValueSet member corresponding to 
        the value of the DICOM ContentQualification tag
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0018,9004)
    # Keyword:              ContentQualification
    # Value Representation: Code String (CS)
    # Type:	                Optional (3)
    # Value Multiplicity:   1

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger
    sphn_schema = context.sphn_schema

    value = dataset.get("ContentQualification", None)
    if value is None:
        logger.debug(" "*(indent+0) + "DICOM ContentQualification tag was not found or empty")
        return None

    # It should be a string
    if not isinstance(value, str):
        logger.warning(" "*(indent+0) + "DICOM ContentQualification tag has an unknown format")
        return None

    # Remove whitespace
    content_qualification_str = value.strip()

    # Check if value is not empty
    if len(content_qualification_str) == 0:
        logger.debug(" "*(indent+0) + "DICOM ContentQualification tag contains only whitespace")
        return None

    # Check if it is a known DICOM term and convert to a corresponding SPHN ImagingSeries_contentQualification ValueSet member
    content_qualification_valueset_member = DataConverter.dicom_content_qualification_dict_lower_case_key.get(content_qualification_str.lower(), None)

    if content_qualification_valueset_member is None:
        logger.warning(" "*(indent+0) + f"DICOM ContentQualification tag value: '{content_qualification_str}' could not be converted to a corresponding SPHN ImagingSeries_contentQualification ValueSet member")
        return None
    
    # Check conversion is ok
    assert is_valid_string(content_qualification_valueset_member)
    assert sphn_schema is not None
    assert sphn_schema.is_sphn_imaging_frame_content_qualification_value_set_member(content_qualification_valueset_member)

    return content_qualification_valueset_member


#
# Edwin 2026-08-02
#
def get_image_position_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> ImagePosition | None:
    """
    Returns the values corresponding to the values of the DICOM ImagePositionPatient tag,
        it specifies the x, y, and z coordinates of the upper left hand corner of the image; it is the center of the first voxel transmitted,
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0020,0032)
    # Keyword:              ImagePositionPatient
    # Value Representation: Decimal String (DS)
    # Type:	                Required (1)
    # Value Multiplicity:   3

    # Note:
    #   Not available in CR, DX
    #   Available in CT, MR, PT, enhanced CT, enhanced MR, enhanced PT

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    # Set initial value
    ucum_unit = "mm"    # The DICOM unit for ImagePositionPatient is always "mm"

    value = dataset.get("ImagePositionPatient", None)
    if value is None:
        logger.debug(" "*(indent+0) + "DICOM ImagePositionPatient tag was not found or empty")
        return None

    # It should be a multi-valued tag with 3 values
    if not isinstance(value, pydicom.multival.MultiValue) or len(value) != 3 or \
        not isinstance(value[0], pydicom.valuerep.DSfloat) or \
        not isinstance(value[1], pydicom.valuerep.DSfloat) or \
        not isinstance(value[2], pydicom.valuerep.DSfloat):
        logger.warning(" "*(indent+0) + "DICOM ImagePositionPatient tag has an unknown format")
        return None
            
    # Try to convert DSfloat to float
    try:
        x_value = float(value[0])
        y_value = float(value[1])
        z_value = float(value[2])
    except (ValueError, TypeError):
        logger.warning(" "*(indent+0) + "DICOM ImagePositionPatient values could not be converted to float values")
        return None

    return ((x_value, y_value, z_value), ucum_unit)
