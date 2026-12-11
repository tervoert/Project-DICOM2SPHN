"""
dicom_instance_reader.py:
    Part of the example dicom2sphn package.
    It contains functions for reading DICOM Instance level metadata (metadata that applies to all frames of an instance)
    for the SPHN ImagingFrame concept.
"""

import itertools
from collections.abc import Mapping

import numpy as np
import pydicom
from pydicom import Dataset
from pydicom.sequence import Sequence

from .context import Context
from .data_converter import DataConverter, normalize_dicom_term
from .dicom_code_sequence_tags_reader import (
    get_code_meaning_from_dicom,
    get_code_value_from_dicom,
    get_coding_scheme_designator_from_dicom,
)
from .dicom_contrast_bolus_module_reader import process_dicom_contrast_information
from .dicom_imaging_metric_reader import (
    get_imaging_metric_from_real_world_value_mapping_sequence,
    get_pet_imaging_metric_from_dicom,
    get_rescale_type_from_dicom,
)
from .dicom_pet_isotope_module_reader import process_dicom_pet_isotope_information
from .dicom_series_reader import (
    convert_patient_equipment_relationship_code_sequence_to_codes,
    convert_patient_gantry_relationship_code_sequence_to_codes,
    get_patient_equipment_relationship_code_sequence_from_dicom,
    get_patient_gantry_relationship_code_sequence_from_dicom,
    get_patient_position_from_dicom,
)
from .sphn_concepts.sphn_code import SPHNCode
from .sphn_concepts.sphn_data_compression_algorithm import SPHNDataCompressionAlgorithm
from .sphn_concepts.sphn_pixel_dimensions import SPHNPixelDimensions
from .sphn_concepts.sphn_quantity import SPHNQuantity
from .sphn_concepts.sphn_unit import SPHNUnit
from .tools import (
    combine_dicom_date_and_time,
    complete_dicom_datetime,
    get_dicom_timezone,
    get_lookup_coding_scheme_designator,
    is_clean_string,
    is_valid_string,
)

type CodeTuple = tuple[str, str, str]  # (coding scheme designator, code value, description) as used in the DataConverter dictionaries
type SPHN_ImagingFrame_type_ValueSet_Member = str
type SPHN_ImageFrame_content_qualification_ValueSet_Member = str

type ImagePosition = tuple[tuple[float, float, float], str]  # ((x, y, z), unit)
type ImageOrientation = tuple[tuple[float, float, float], tuple[float, float, float]]  # ((row_x, row_y, row_z), (column_x, column_y, column_z))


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


#
#  Edwin 2026-10-22, changed 2026-12-10
#
def convert_body_part_examined_term_to_code(body_part_examined_term: str, context: Context, indent: int=0) -> CodeTuple|None:
    """
    Returns the SNOMED CT code (coding scheme designator, code value, description) for the given BodyPartExamined term
        (DICOM PS3.16 Annex L), or None if the term is not known
    Parameters:
        - body_part_examined_term: The term obtained from the DICOM BodyPartExamined tag
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    assert is_valid_string(body_part_examined_term)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    normalized_term = normalize_dicom_term(body_part_examined_term)

    # The terms without a body structure (e.g. "PHANTOM") give no body site
    if normalized_term in DataConverter.dicom_body_part_examined_terms_without_body_site_normalized_key:
        logger.info(" "*(indent+0) + f"DICOM BodyPartExamined Term: '{body_part_examined_term}' is not a body structure, no body site is used")
        return None

    # Check if it is in the dictionary and convert to a corresponding SNOMED-CT code
    # (using the normalized key, e.g. "ABDOMEN PELVIS" -> "abdomenpelvis")
    result = DataConverter.dicom_body_part_examined_terms_dict_normalized_key.get(normalized_term, None)

    if result is None:
        logger.warning(" "*(indent+0) + f"DICOM BodyPartExamined Term: '{body_part_examined_term}' could not be converted to a corresponding code")
        return None

    # Check if conversion is ok
    assert isinstance(result, tuple) and len(result) == 3
    assert all(is_valid_string(item) for item in result)

    # SPHN BodySite: the code must be a body structure
    if not is_valid_sphn_body_site_code(result, f"DICOM BodyPartExamined Term '{body_part_examined_term}'", context, indent=indent):
        return None

    return result


#
# Edwin 2026-12-10
#
def convert_anatomy_code_item_to_code(dataset: Dataset, sequence_name: str, context: Context, indent: int=0) -> CodeTuple|None:
    """
    Returns the SNOMED CT code (coding scheme designator, code value, description) of a DICOM anatomy code sequence item
        (e.g. an AnatomicRegionSequence item), or None if it is not a SNOMED code:
        - SNOMED CT ("SCT"): used as is
        - SNOMED-RT ("SRT", or the retired "SNM3"): converted to SNOMED CT with DataConverter.snomed_rt_to_snomed_ct_dict
        - other coding schemes: not used
    The description is the DICOM Code Meaning.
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

    if coding_scheme_designator is None or code_value is None or code_meaning is None:
        logger.warning(" "*(indent+0) + f"DICOM {sequence_name} item has no coding scheme designator, code value or code meaning")
        return None

    lookup_coding_scheme_designator = get_lookup_coding_scheme_designator(coding_scheme_designator)

    if lookup_coding_scheme_designator == "SCT":
        snomed_ct_code_value = code_value
    elif lookup_coding_scheme_designator == "SRT":
        snomed_ct_code_value = DataConverter.snomed_rt_to_snomed_ct_dict.get(code_value, None)
        if snomed_ct_code_value is None:
            logger.warning(" "*(indent+0) + f"DICOM {sequence_name} item SNOMED-RT code '{(coding_scheme_designator, code_value, code_meaning)}'" +
                           " has no known SNOMED CT code")
            return None
    else:
        logger.warning(" "*(indent+0) + f"DICOM {sequence_name} item code '{(coding_scheme_designator, code_value, code_meaning)}'" +
                       " is not a SNOMED code and is not used")
        return None

    code = ("SNOMED", snomed_ct_code_value, f"| {code_meaning} |")
    logger.debug(" "*(indent+0) + f"DICOM {sequence_name} item code '{(coding_scheme_designator, code_value, code_meaning)}' converted to: '{code}'")

    # SPHN BodySite: the code must be a body structure
    if not is_valid_sphn_body_site_code(code, f"DICOM {sequence_name} item", context, indent=indent):
        return None

    return code


#
# Edwin 2026-12-10
#
def is_valid_sphn_body_site_code(code: CodeTuple, source_name: str, context: Context, indent: int=0) -> bool:
    """
    Checks if the SNOMED CT code is valid for an SPHN BodySite: an active descendant of
        SNOMED CT 123037004 | Body structure (body structure) |, checked with the SNOMED CT terminology (context.snomed_ct).
    Returns True when no SNOMED CT terminology is configured (no check possible).
    Parameters:
        - code: The code (coding system, identifier, name), e.g. ("SNOMED", "818981001", "| Abdomen |")
        - source_name: The source of the code (for logging), e.g. "DICOM AnatomicRegionSequence item"
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert isinstance(code, tuple) and len(code) == 3
    assert is_valid_string(source_name)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    snomed_ct = context.snomed_ct

    if snomed_ct is None:
        return True

    code_value = code[1]

    if not snomed_ct.has_concept(code_value):
        context.logger.warning(" "*(indent+0) + f"{source_name} code '{code}' is not an active SNOMED CT concept" +
                               f" (SNOMED CT version {snomed_ct.get_version()}), no body site is used")
        return False

    if not snomed_ct.is_body_structure(code_value):
        context.logger.warning(" "*(indent+0) + f"{source_name} code '{code}' ('{snomed_ct.get_label(code_value)}')" +
                               " is not a body structure (SNOMED CT 123037004), no body site is used")
        return False

    return True


#
# Edwin 2026-12-10
#
def get_laterality_code_from_modifier_sequence(dataset: Dataset, modifier_sequence_keyword: str, context: Context, indent: int=0) -> CodeTuple|None:
    """
    Returns the SPHN Laterality code of the first laterality modifier (DICOM CID 244 Laterality) in the given modifier sequence
        of an anatomy code sequence item (e.g. the AnatomicRegionModifierSequence of an AnatomicRegionSequence item),
        or None if there is none. Other modifiers (e.g. "Upper", "Medial") are not a laterality and are not used.
    Parameters:
        - dataset: The DICOM anatomy code sequence item (Dataset)
        - modifier_sequence_keyword: The keyword of the modifier sequence, e.g. "AnatomicRegionModifierSequence"
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tags:                 (0008,2220) AnatomicRegionModifierSequence
    #                       (0008,2230) PrimaryAnatomicStructureModifierSequence
    # Value Representation: Sequence (SQ)
    # Type:	                Optional (3)
    # Value Multiplicity:   1 (one or more items)

    # Check
    assert isinstance(dataset, Dataset)
    assert modifier_sequence_keyword in ("AnatomicRegionModifierSequence", "PrimaryAnatomicStructureModifierSequence")
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = dataset.get(modifier_sequence_keyword, None)
    if value is None or (isinstance(value, Sequence) and len(value) == 0):
        return None

    if not isinstance(value, Sequence):
        logger.warning(" "*(indent+0) + f"DICOM {modifier_sequence_keyword} tag has an unknown format")
        return None

    for item in value:
        coding_scheme_designator = get_coding_scheme_designator_from_dicom(item, context, indent=indent+2)
        code_value = get_code_value_from_dicom(item, context, indent=indent+2)
        if coding_scheme_designator is None or code_value is None:
            continue
        laterality_code = DataConverter.dicom_laterality_modifier_code_dict.get(
            (get_lookup_coding_scheme_designator(coding_scheme_designator), code_value), None)
        if laterality_code is not None:
            return laterality_code
        logger.debug(" "*(indent+0) + f"DICOM {modifier_sequence_keyword} item '{(coding_scheme_designator, code_value)}' is not a laterality")

    return None


#
# Edwin 2026-12-10
#
def get_anatomy_code_list_from_dicom(
        dataset: Dataset,
        sequence_keyword: str,
        modifier_sequence_keyword: str,
        context: Context,
        indent: int=0
    ) -> list[tuple[CodeTuple, CodeTuple|None]]|None:
    """
    Returns a list of (SNOMED CT body structure code, SPHN Laterality code or None) pairs for the items of a DICOM
        AnatomicRegionSequence or PrimaryAnatomicStructureSequence, or None if not available or no item could be converted.
    The laterality is taken from the laterality modifier of the item itself (e.g. AnatomicRegionModifierSequence "Left").
    The dataset can be the instance level dataset or a FrameAnatomySequence item (enhanced multi-frame).
    Parameters:
        - dataset: The DICOM Dataset that contains the code sequence
        - sequence_keyword: "AnatomicRegionSequence" or "PrimaryAnatomicStructureSequence"
        - modifier_sequence_keyword: "AnatomicRegionModifierSequence" or "PrimaryAnatomicStructureModifierSequence"
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tags:                 (0008,2218) AnatomicRegionSequence
    #                       (0008,2228) PrimaryAnatomicStructureSequence
    # Value Representation: Sequence (SQ)
    # Type:	                Optional (3) in the General Image module, Required (1) in the General Anatomy Mandatory macro
    # Value Multiplicity:   1 (one or more items)

    # Note:
    #   The codes are SNOMED CT codes (DICOM CID 4 Anatomic Region and others), legacy SNOMED-RT codes in older DICOM data

    # Check
    assert (sequence_keyword, modifier_sequence_keyword) in (
        ("AnatomicRegionSequence", "AnatomicRegionModifierSequence"),
        ("PrimaryAnatomicStructureSequence", "PrimaryAnatomicStructureModifierSequence"))
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = dataset.get(sequence_keyword, None)
    if value is None or (isinstance(value, Sequence) and len(value) == 0):
        logger.debug(" "*(indent+0) + f"DICOM {sequence_keyword} tag was not found or empty")
        return None

    if not isinstance(value, Sequence):
        logger.warning(" "*(indent+0) + f"DICOM {sequence_keyword} tag has an unknown format")
        return None

    code_list: list[tuple[CodeTuple, CodeTuple|None]] = []

    for item in value:
        code = convert_anatomy_code_item_to_code(item, sequence_keyword, context, indent=indent+2)
        if code is None:
            continue
        laterality_code = get_laterality_code_from_modifier_sequence(item, modifier_sequence_keyword, context, indent=indent+2)
        if (code, laterality_code) not in code_list:
            code_list.append((code, laterality_code))

    return code_list if len(code_list) > 0 else None


#
# Edwin 2026-12-10
#
def get_laterality_from_dicom(dataset: Dataset, keyword: str, context: Context, indent: int=0) -> str|None:
    """
    Returns the value of the DICOM Laterality, ImageLaterality or FrameLaterality tag: "L" (left), "R" (right), "B" (both)
        or "U" (unpaired), or None if not available or unknown.
    The value is converted to an SPHN Laterality code with DataConverter.dicom_laterality_dict ("U" has no SPHN Laterality).
    "U" is returned (not None), so that an unpaired body part is not given the laterality of a less specific level.
    Parameters:
        - dataset: The DICOM Dataset that contains the tag (the instance level dataset or a FrameAnatomySequence item)
        - keyword: "Laterality", "ImageLaterality" or "FrameLaterality"
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tags:                 (0020,0060) Laterality          (General Series module: the laterality of a paired body part, R or L)
    #                       (0020,0062) ImageLaterality     (e.g. DX, MG, IO: R, L, U unpaired or B both)
    #                       (0020,9072) FrameLaterality     (FrameAnatomySequence of enhanced multi-frame: R, L, U or B)
    # Value Representation: Code String (CS)
    # Value Multiplicity:   1

    # Check
    assert isinstance(dataset, Dataset)
    assert keyword in ("Laterality", "ImageLaterality", "FrameLaterality")
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = dataset.get(keyword, None)
    if value is None or value == "":
        logger.debug(" "*(indent+0) + f"DICOM {keyword} tag was not found or empty")
        return None

    if not isinstance(value, str):
        logger.warning(" "*(indent+0) + f"DICOM {keyword} tag has an unknown format")
        return None

    laterality_value = value.strip().upper()

    if laterality_value not in ("L", "R", "B", "U"):
        logger.warning(" "*(indent+0) + f"DICOM {keyword}: '{value}' is not a known laterality")
        return None

    return laterality_value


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
#  Edwin 2026-10-22
#
def get_body_part_examined_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> str|None:
    """
    Returns the DICOM Term corresponding to the value of the DICOM BodyPartExamined tag
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0018,0015)
    # Keyword:              BodyPartExamined
    # Value Representation: Code String (CS)
    # Type:	                Optional (3)
    # Value Multiplicity:   1

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = dataset.get("BodyPartExamined", None)
    if value is None:
        logger.debug(" "*(indent+0) + "DICOM BodyPartExamined tag was not found or empty")  
        return None
    
    # It should be a string
    if not isinstance(value, str):
        logger.warning(" "*(indent+0) + "DICOM BodyPartExamined tag has an unknown format")
        return None

    # Remove whitespace and convert to uppercase
    body_part_examined_term = value.strip().upper()

    # Check if value is not empty
    if len(body_part_examined_term) == 0:
        logger.debug(" "*(indent+0) + "DICOM BodyPartExamined tag value contains only whitespace")
        return None

    assert is_valid_string(body_part_examined_term)

    return body_part_examined_term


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


#
# Edwin 2026-08-02
#
def get_image_orientation_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> ImageOrientation | None:
    """
    Returns the values corresponding to the values of the DICOM ImageOrientationPatient tag,
        specifies the direction cosines of the first row and the first column with respect to the patient,
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0020,0037)
    # Keyword:              ImageOrientationPatient
    # Value Representation: Decimal String (DS)
    # Type:	                Required (1)
    # Value Multiplicity:   6

    # Note:
    #   Not available in CR, DX
    #   Available in CT, MR, PT, enhanced CT, enhanced MR, enhanced PT

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = dataset.get("ImageOrientationPatient", None)
    if value is None:
        logger.debug(" "*(indent+0) + "DICOM ImageOrientationPatient tag was not found or empty")
        return None

    # It should be a multi-valued tag with 6 values
    if not isinstance(value, pydicom.multival.MultiValue) or len(value) != 6 or \
        not isinstance(value[0], pydicom.valuerep.DSfloat) or \
        not isinstance(value[1], pydicom.valuerep.DSfloat) or \
        not isinstance(value[2], pydicom.valuerep.DSfloat) or \
        not isinstance(value[3], pydicom.valuerep.DSfloat) or \
        not isinstance(value[4], pydicom.valuerep.DSfloat) or \
        not isinstance(value[5], pydicom.valuerep.DSfloat):
        logger.warning(" "*(indent+0) + "DICOM ImageOrientationPatient tag has an unknown format")
        return None
            
    # Try to convert DSfloat to float
    try:
        row_x_value = float(value[0])
        row_y_value = float(value[1])
        row_z_value = float(value[2])
        column_x_value = float(value[3])
        column_y_value = float(value[4])
        column_z_value = float(value[5])
    except (ValueError, TypeError):
        logger.warning(" "*(indent+0) + "DICOM ImageOrientationPatient tag values could not be converted to float values")
        return None

    return ((row_x_value, row_y_value, row_z_value), (column_x_value, column_y_value, column_z_value))


#
# Edwin 2026-12-10
#
def get_patient_orientation_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> tuple[str, str] | None:
    """
    Returns the two values of the DICOM PatientOrientation tag (the patient directions of the rows and the columns of the image),
        e.g. ('L', 'F'), or None if not available or not valid
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0020,0020)
    # Keyword:              PatientOrientation
    # Value Representation: Code String (CS)
    # Type:	                Conditionally required (2C), (1) in some projection IODs (e.g. DX, MG)
    # Value Multiplicity:   2

    # Note:
    #   The first value is the direction of the rows (from left to right), the second value the direction of the columns (from top to bottom)
    #   Each value consists of one or more of the letters: A (anterior), P (posterior), R (right), L (left), H (head), F (foot),
    #   the letters ordered by their contribution to the direction, e.g. 'LP' (oblique: mostly left and partly posterior)
    #   Quadrupeds use other letters (e.g. CR, CD, D, V, ...): these are not supported
    #   Also read from the PatientOrientationInFrameSequence (0020,9450) items of enhanced multi-frame instances

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = dataset.get("PatientOrientation", None)
    if value is None or value == "" or (isinstance(value, pydicom.multival.MultiValue) and len(value) == 0):
        logger.debug(" "*(indent+0) + "DICOM PatientOrientation tag was not found or empty")
        return None

    # It should be a multi-valued tag with 2 values
    if not isinstance(value, pydicom.multival.MultiValue) or len(value) != 2 or \
        not all(isinstance(item, str) for item in value):
        logger.warning(" "*(indent+0) + f"DICOM PatientOrientation tag has an unknown format: '{value}'")
        return None

    orientation_values = tuple(str(item).strip().upper() for item in value)

    for orientation_value in orientation_values:
        # Only the letters A, P, R, L, H and F, each letter only once, and no opposite directions in the same value
        if orientation_value == "" or \
            any(letter not in "APRLHF" for letter in orientation_value) or \
            len(set(orientation_value)) != len(orientation_value) or \
            any(first in orientation_value and second in orientation_value for first, second in (("A", "P"), ("R", "L"), ("H", "F"))):
            logger.warning(" "*(indent+0) + f"DICOM PatientOrientation tag has unknown or unsupported values: '{value}'")
            return None

    return (orientation_values[0], orientation_values[1])


#
# Edwin 2026-12-10
#
def get_view_code_sequence_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> Sequence|None:
    """
    Returns the DICOM ViewCodeSequence, or None if not available
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0054,0220)
    # Keyword:              ViewCodeSequence
    # Value Representation: Sequence (SQ)
    # Type:	                Optional (3) or Required (1/2) depending on the IOD (e.g. DX, MG, IO)
    # Value Multiplicity:   1 (one item)

    # Defined terms (SNOMED-CT): DICOM CID 26, 27, 4010, 4014 (depending on the IOD)

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = dataset.get("ViewCodeSequence", None)
    if value is None or (isinstance(value, Sequence) and len(value) == 0):
        logger.debug(" "*(indent+0) + "DICOM ViewCodeSequence tag was not found or empty")
        return None

    if not isinstance(value, Sequence):
        logger.warning(" "*(indent+0) + "DICOM ViewCodeSequence tag has an unknown format")
        return None

    # Only a single item is permitted: use the first item
    if len(value) > 1:
        logger.warning(" "*(indent+0) + f"DICOM ViewCodeSequence tag has {len(value)} items, only the first item is used")

    return value


#
# Edwin 2026-12-10
#
def get_view_modifier_code_sequence_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> Sequence|None:
    """
    Returns the DICOM ViewModifierCodeSequence nested in a ViewCodeSequence item, or None if not available
    Parameters:
        - dataset: The DICOM ViewCodeSequence item (Dataset)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0054,0222)
    # Keyword:              ViewModifierCodeSequence
    # Value Representation: Sequence (SQ)
    # Type:	                Optional (3) or Required (2C) depending on the IOD
    # Value Multiplicity:   1 (zero or more items)

    # Location:
    #   ViewCodeSequence > ViewModifierCodeSequence

    # Defined terms (SNOMED-CT, DCM): DICOM CID 23, 4011, 4015 (depending on the IOD)

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = dataset.get("ViewModifierCodeSequence", None)
    if value is None or (isinstance(value, Sequence) and len(value) == 0):
        logger.debug(" "*(indent+0) + "DICOM ViewModifierCodeSequence tag was not found or empty")
        return None

    if not isinstance(value, Sequence):
        logger.warning(" "*(indent+0) + "DICOM ViewModifierCodeSequence tag has an unknown format")
        return None

    return value


#
# Edwin 2026-12-10
#
def get_view_position_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> str|None:
    """
    Returns the value of the DICOM ViewPosition tag, or None if not available
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0018,5101)
    # Keyword:              ViewPosition
    # Value Representation: Code String (CS)
    # Type:	                Optional (2) in CR, Required (2) in DX
    # Value Multiplicity:   1

    # Defined terms: AP, PA, LL, RL, RLD, LLD, RLO, LLO

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = dataset.get("ViewPosition", None)
    if value is None or not isinstance(value, str) or len(value.strip()) == 0:
        logger.debug(" "*(indent+0) + "DICOM ViewPosition tag was not found or empty")
        return None

    return value.strip()


#
# Edwin 2026-12-10
#
def convert_code_sequence_item_to_code(
        dataset: Dataset,
        mapping: Mapping[tuple[str, str], CodeTuple],
        sequence_name: str,
        context: Context,
        indent: int=0
    ) -> CodeTuple|None:
    """
    Returns the code corresponding to the code in a DICOM code sequence item (e.g. a ViewCodeSequence item),
        mapped with the given mapping dictionary (e.g. DataConverter.dicom_view_code_dict), or None if it could not be mapped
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

    # Map the DICOM code (older DICOM data may use "SNM3" instead of "SRT")
    result = mapping.get((get_lookup_coding_scheme_designator(coding_scheme_designator), code_value), None)

    if result is None:
        logger.warning(" "*(indent+0) + f"DICOM {sequence_name} item code '{(coding_scheme_designator, code_value, code_descr)}' could not be mapped to a known code")
        return None

    assert isinstance(result, tuple) and len(result) == 3 and all(is_valid_string(item) for item in result)

    logger.debug(" "*(indent+0) + f"Successfully mapped the DICOM coding: '{(coding_scheme_designator, code_value, code_descr)}' to the coding: '{result}'")

    return result


#
# Edwin 2026-12-10
#
def get_positioner_type_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> str|None:
    """
    Returns the value of the DICOM PositionerType tag (upper case), or None if not available
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0018,1508)
    # Keyword:              PositionerType
    # Value Representation: Code String (CS)
    # Type:	                Required (2) in DX Positioning, Required (1) in XA/XRF Acquisition (enhanced)
    # Value Multiplicity:   1

    # Defined terms: CARM, COLUMN, MAMMOGRAPHIC, PANORAMIC, CEPHALOSTAT, RIGID, NONE

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = dataset.get("PositionerType", None)
    if value is None or not isinstance(value, str) or len(value.strip()) == 0:
        logger.debug(" "*(indent+0) + "DICOM PositionerType tag was not found or empty")
        return None

    return value.strip().upper()


#
# Edwin 2026-12-10
#
def get_positioner_motion_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> str|None:
    """
    Returns the value of the DICOM PositionerMotion tag (upper case), or None if not available
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0018,1500)
    # Keyword:              PositionerMotion
    # Value Representation: Code String (CS)
    # Type:	                Conditional (2C) in the XA Positioner Module: required if multi-frame
    # Value Multiplicity:   1

    # Defined terms: DYNAMIC, STATIC

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = dataset.get("PositionerMotion", None)
    if value is None or not isinstance(value, str) or len(value.strip()) == 0:
        logger.debug(" "*(indent+0) + "DICOM PositionerMotion tag was not found or empty")
        return None

    return value.strip().upper()


#
# Edwin 2026-12-10
#
def get_positioner_angle_from_dicom(dataset: Dataset, keyword: str, minimum: float, maximum: float, context: Context, indent: int=0) -> float|None:
    """
    Returns the value of a DICOM positioner angle tag (PositionerPrimaryAngle or PositionerSecondaryAngle) in degrees,
        or None if not available or not within the range [minimum, maximum]
    Parameters:
        - dataset: The DICOM Dataset that contains the tag (the instance level dataset or a PositionerPositionSequence item)
        - keyword: The DICOM keyword of the tag: "PositionerPrimaryAngle" or "PositionerSecondaryAngle"
        - minimum: The minimum allowed value in degrees
        - maximum: The maximum allowed value in degrees
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert isinstance(dataset, Dataset)
    assert keyword in ("PositionerPrimaryAngle", "PositionerSecondaryAngle")
    assert isinstance(minimum, float) and isinstance(maximum, float) and minimum < maximum
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = dataset.get(keyword, None)
    if value is None or (isinstance(value, str) and len(value.strip()) == 0):
        logger.debug(" "*(indent+0) + f"DICOM {keyword} tag was not found or empty")
        return None

    try:
        angle = float(value)
    except (ValueError, TypeError):
        logger.warning(" "*(indent+0) + f"DICOM {keyword} tag value: '{value}' could not be converted to a float value")
        return None

    if not (minimum <= angle <= maximum):
        logger.warning(" "*(indent+0) + f"DICOM {keyword} tag value: '{angle}' is not within the range [{minimum}, {maximum}] degrees")
        return None

    return angle


#
# Edwin 2026-12-10
#
def get_positioner_angles_from_dicom(dataset: Dataset, level: str, context: Context, indent: int=0) -> tuple[float|None, float|None]:
    """
    Returns a tuple with the values (in degrees) of the DICOM PositionerPrimaryAngle and PositionerSecondaryAngle tags
        (each None if not available) found directly in the given dataset.
    The dataset can be the instance level dataset (XA Positioner Module, DX Positioning Module) or a PositionerPositionSequence item
        of the Shared or PerFrame functional groups (Enhanced XA/XRF: X-Ray Positioner Macro).
    Parameters:
        - dataset: The DICOM Dataset that contains the DICOM DataElements (tags)
        - level: A description of where the dataset comes from (used for logging), e.g. "Instance level"
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0018,1510)
    # Keyword:              PositionerPrimaryAngle
    # Value Representation: Decimal String (DS)
    # Value Multiplicity:   1
    # Definition:           Position of the X-Ray Image Intensifier about the patient from the RAO to LAO direction
    #                       where movement from RAO to vertical is positive (-180 to +180 degrees)

    # Tag:                  (0018,1511)
    # Keyword:              PositionerSecondaryAngle
    # Value Representation: Decimal String (DS)
    # Value Multiplicity:   1
    # Definition:           Position of the X-Ray Image Intensifier about the patient from the CAU to CRA direction
    #                       where movement from CAU to vertical is positive (-90 to +90 degrees)

    # Note:
    #   The angles are defined with respect to the patient (DICOM PS3.3 C.8.7.5.1.2):
    #   0 and 0 degrees: the patient faces the image intensifier (detector),
    #   primary +90: the patient's left hand side (LAO), primary -90: the patient's right hand side (RAO),
    #   secondary +90: the cranial direction

    # Check
    assert isinstance(dataset, Dataset)
    assert is_valid_string(level)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    primary_angle = get_positioner_angle_from_dicom(dataset, "PositionerPrimaryAngle", -180.0, 180.0, context, indent=indent)
    secondary_angle = get_positioner_angle_from_dicom(dataset, "PositionerSecondaryAngle", -90.0, 90.0, context, indent=indent)

    logger.debug(" "*(indent+0) + f"{level} PositionerPrimaryAngle: '{primary_angle}' degrees" +
                 f", PositionerSecondaryAngle: '{secondary_angle}' degrees")

    return (primary_angle, secondary_angle)


#
# Edwin 2026-12-10
#
def get_positioner_angle_increment_list_from_dicom(dataset: Dataset, keyword: str, context: Context, indent: int=0) -> list[float]|None:
    """
    Returns the values (in degrees) of a DICOM positioner angle increment tag as a list, or None if not available
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - keyword: The DICOM keyword of the tag: "PositionerPrimaryAngleIncrement" or "PositionerSecondaryAngleIncrement"
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0018,1520) PositionerPrimaryAngleIncrement, (0018,1521) PositionerSecondaryAngleIncrement
    # Value Representation: Decimal String (DS)
    # Type:	                Conditional (2C): required if PositionerMotion is DYNAMIC
    # Value Multiplicity:   1-n

    # Note (DICOM PS3.3 C.8.7.5.1.3):
    #   Either a single value: the average angular change per frame,
    #   or one value per frame: the offsets from the (initial) PositionerPrimaryAngle or PositionerSecondaryAngle

    # Check
    assert isinstance(dataset, Dataset)
    assert keyword in ("PositionerPrimaryAngleIncrement", "PositionerSecondaryAngleIncrement")
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = dataset.get(keyword, None)
    if value is None or (isinstance(value, str) and len(value.strip()) == 0):
        logger.debug(" "*(indent+0) + f"DICOM {keyword} tag was not found or empty")
        return None

    values = value if isinstance(value, pydicom.multival.MultiValue) else [value]

    try:
        increment_list = [float(item) for item in values]
    except (ValueError, TypeError):
        logger.warning(" "*(indent+0) + f"DICOM {keyword} tag values could not be converted to float values")
        return None

    return increment_list if len(increment_list) > 0 else None


#
# Edwin 2026-12-10
#
def get_column_angulation_from_dicom(dataset: Dataset, keyword: str, context: Context, indent: int=0) -> float|None:
    """
    Returns the value of a DICOM column angulation tag (ColumnAngulation or ColumnAngulationPatient) in degrees,
        or None if not available or not within the range -90 to +90 degrees
    Parameters:
        - dataset: The DICOM Dataset that contains the tag (the instance level dataset or a PositionerPositionSequence item)
        - keyword: The DICOM keyword of the tag: "ColumnAngulation" or "ColumnAngulationPatient"
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0018,1450)
    # Keyword:              ColumnAngulation
    # Value Representation: Decimal String (DS)
    # Type:	                Optional (3) in the DX Positioning Module (only meaningful if Positioner Type is COLUMN) and the XRF Positioner Module
    # Value Multiplicity:   1
    # Definition:           Angle of the X-Ray beam in degree relative to an orthogonal axis to the detector plane.
    #                       Positive values indicate that the tilt is toward the head of the table (equipment-based coordinate system)

    # Tag:                  (0018,9447)
    # Keyword:              ColumnAngulationPatient
    # Value Representation: Floating Point Single (FL)
    # Type:	                Conditional (1C) in the X-Ray Positioner Macro: required if Positioner Type is COLUMN
    # Value Multiplicity:   1
    # Definition:           Angle of the X-Ray beam in degree relative to an orthogonal axis to the detector plane.
    #                       Positive values indicate that the tilt is towards the head of the patient (patient-based coordinate system)

    # Note:
    #   The detector plane is assumed to be parallel to the table plane

    # Check
    assert isinstance(dataset, Dataset)
    assert keyword in ("ColumnAngulation", "ColumnAngulationPatient")
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = dataset.get(keyword, None)
    if value is None or (isinstance(value, str) and len(value.strip()) == 0):
        logger.debug(" "*(indent+0) + f"DICOM {keyword} tag was not found or empty")
        return None

    try:
        angle = float(value)
    except (ValueError, TypeError):
        logger.warning(" "*(indent+0) + f"DICOM {keyword} tag value: '{value}' could not be converted to a float value")
        return None

    if not (-90.0 <= angle <= 90.0):
        logger.warning(" "*(indent+0) + f"DICOM {keyword} tag value: '{angle}' is not within the range [-90, 90] degrees")
        return None

    logger.debug(" "*(indent+0) + f"DICOM {keyword}: '{angle}' degrees")

    return angle


#
# Edwin 2026-12-10
#
def get_patient_head_or_feet_first_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> str|None:
    """
    Returns "HEAD" if the patient is positioned head-first on the table, "FEET" if feet-first, or None if not known (or contradictory).
    The position is taken from the DICOM PatientPosition (e.g. "HFS", "FFP", "HFV"), and otherwise from the
        PatientGantryRelationshipCodeSequence and PatientEquipmentRelationshipCodeSequence (headfirst, feet-first)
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

    #
    # PatientPosition: "HF..." or "FF..."
    #

    patient_position = get_patient_position_from_dicom(dataset, context, indent=indent+2)

    if patient_position is not None:
        if patient_position.upper().startswith("HF"):
            logger.debug(" "*(indent+0) + f"Patient is positioned head-first (PatientPosition: '{patient_position}')")
            return "HEAD"
        if patient_position.upper().startswith("FF"):
            logger.debug(" "*(indent+0) + f"Patient is positioned feet-first (PatientPosition: '{patient_position}')")
            return "FEET"

    #
    # PatientGantryRelationshipCodeSequence and PatientEquipmentRelationshipCodeSequence: headfirst or feet-first
    #

    code_list: list[CodeTuple] = []

    gantry_relationship_sequence = get_patient_gantry_relationship_code_sequence_from_dicom(dataset, context, indent=indent+2)
    if gantry_relationship_sequence is not None:
        code_list += convert_patient_gantry_relationship_code_sequence_to_codes(gantry_relationship_sequence, context, indent=indent+2)

    equipment_relationship_sequence = get_patient_equipment_relationship_code_sequence_from_dicom(dataset, context, indent=indent+2)
    if equipment_relationship_sequence is not None:
        code_list += convert_patient_equipment_relationship_code_sequence_to_codes(equipment_relationship_sequence, context, indent=indent+2)

    head_first = DataConverter._patient_position_head_first in code_list
    feet_first = DataConverter._patient_position_feet_first in code_list

    if head_first and not feet_first:
        logger.debug(" "*(indent+0) + "Patient is positioned head-first (Patient Gantry/Equipment Relationship Code Sequence)")
        return "HEAD"
    if feet_first and not head_first:
        logger.debug(" "*(indent+0) + "Patient is positioned feet-first (Patient Gantry/Equipment Relationship Code Sequence)")
        return "FEET"

    logger.debug(" "*(indent+0) + "Not known if the patient is positioned head-first or feet-first")
    return None
