"""
dw_frame_processor.py:
    Part of the example dicom2sphn package.
    It processes the DICOM(web) Frame level data.
"""
import time
from datetime import timedelta

import pydicom
from pydicom import Dataset

from .context import Context
from .dicom_frame_reader import get_frame_metadata_from_dicom
from .dicom_whole_slide_imaging_reader import WSI_SOP_CLASS_UID
from .sdpi_concepts.sdpi_whole_slide_imaging_frame import SDPIWholeSlideImagingFrame
from .sphn_concepts.sphn_computed_tomography_imaging_frame import (
    SPHNComputedTomographyImagingFrame,
)
from .sphn_concepts.sphn_imaging_frame import SPHNImagingFrame
from .sphn_concepts.sphn_magnetic_resonance_imaging_frame import (
    SPHNMagneticResonanceImagingFrame,
)
from .sphn_concepts.sphn_positron_emission_tomography_imaging_frame import (
    SPHNPositronEmissionTomographyImagingFrame,
)
from .sphn_concepts.sphn_xray_imaging_frame import SPHNXRayImagingFrame


class DWFrameProcessor:

    def __init__(self):
        """
        Initializes the instance
        """

    # -----------------------------------------------------------------------------------------------------------------
    # Public functions
    # -----------------------------------------------------------------------------------------------------------------

    def process(self, instance_ds: Dataset, current_frame_number: int, context: Context, indent: int=0) -> None:
        """
        Processes the Instance level data by traversing the DICOM Patient - Study - Series - Instance hierarchical tree using
        the DICOMweb API and collecting the metadata related to the SPHN ImagingFrame and its related SPHN concepts.
        """

        # Checks
        assert isinstance(instance_ds, Dataset)
        assert isinstance(current_frame_number, int) and current_frame_number > 0
        assert isinstance(context, Context)
        assert isinstance(indent,int) and indent>=0

        # Get the logger, data_store, and dw_client from the context
        logger = context.logger
        data_store = context.data_store
        sop_class_uid = data_store.sop_class_uid

        logger.debug(" "*(indent+0) + "FrameProcessor: Start processing...")
        start_time_t1 = time.perf_counter()

        # Update the DataStore
        data_store.current_frame_number = current_frame_number

        # -------------------------------------------------------------------------------------------------------------
        # Start collecting metadata from the entire DICOM Instance dataset for the current SPHN ImagingFrame
        # -------------------------------------------------------------------------------------------------------------

        logger.debug(" "*(indent+2) + "Start collecting more DICOM metadata from instance_ds for the current ImagingFrame")

        # Get SPHN ImagingFrame metadata from the entire DICOM SOP Instance Header
        get_frame_metadata_from_dicom(instance_ds, current_frame_number, context, indent=indent+4)

        logger.debug(" "*(indent+2) + "Done  collecting more DICOM metadata from instance_ds for the current ImagingFrame")

        # -------------------------------------------------------------------------------------------------------------
        # Done  collecting metadata from the entire DICOM Instance dataset for the current SPHN ImagingFrame
        # -------------------------------------------------------------------------------------------------------------

        # ---------------------------------------------------------------------------------------------------------
        # Creating the SPHN ImagingFrame
        # ---------------------------------------------------------------------------------------------------------

        logger.debug(" "*(indent+2) + "Start creating the SPHN ImagingFrame")

        assert data_store.sphn_imaging_frame is None
        assert data_store.sphn_schema is not None
        assert sop_class_uid is not None

        # The SPHN ImagingFrame_type ValueSet members: from the Shared and PerFrame FrameType when available, otherwise from the ImageType
        self._merge_imagingframe_type_lists(context, indent=indent+4)

        # Reference for DICOM UIDs: https://pydicom.github.io/pydicom/stable/reference/uid.html

        # Selecting the general or one of the specific SPHN ImagingFrames based on the SOP Class UID of the DICOM Instance dataset
        if sop_class_uid in [
            pydicom.uid.CTImageStorage,
            pydicom.uid.EnhancedCTImageStorage,
            pydicom.uid.LegacyConvertedEnhancedCTImageStorage
            ]:
            # Create a specific SPHN ComputedTomographyImagingFrame
            logger.debug(" "*(indent+4) + "Creating an SPHN CT-ImagingFrame")
            sphn_imaging_frame = SPHNComputedTomographyImagingFrame(
                sphn_schema = data_store.sphn_schema,
                has_start_datetime = data_store.frame_start_datetime,
                has_end_datetime = data_store.frame_end_datetime,
                has_type_list = data_store.sphn_imagingframe_type_valueset_member_list,
                has_image_dimensions = data_store.sphn_image_dimensions,
                has_body_site_list = data_store.sphn_body_site_list_frame,
                has_algorithm_list = data_store.sphn_data_compression_algorithm_list,
                has_content_qualification = data_store.sphn_imagingframe_content_qualification_valueset_member,
                has_imaging_metric = data_store.sphn_imaging_metric,
                has_anatomical_projection = data_store.sphn_anatomical_projection,
                has_contrast_agent_context_list = data_store.sphn_contrast_agent_context_list,
                has_synchronization_list = data_store.sphn_synchronization_list
            )
        elif sop_class_uid in [
            pydicom.uid.MRImageStorage,
            pydicom.uid.EnhancedMRImageStorage,
            pydicom.uid.EnhancedMRColorImageStorage,
            pydicom.uid.LegacyConvertedEnhancedMRImageStorage
            ]:
            # Create a specific SPHN MagneticResonanceImagingFrame
            logger.debug(" "*(indent+4) + "Creating an SPHN MR-ImagingFrame")
            sphn_imaging_frame = SPHNMagneticResonanceImagingFrame(
                sphn_schema = data_store.sphn_schema,
                has_start_datetime = data_store.frame_start_datetime,
                has_end_datetime = data_store.frame_end_datetime,
                has_type_list = data_store.sphn_imagingframe_type_valueset_member_list,
                has_image_dimensions = data_store.sphn_image_dimensions,
                has_body_site_list = data_store.sphn_body_site_list_frame,
                has_algorithm_list = data_store.sphn_data_compression_algorithm_list,
                has_content_qualification = data_store.sphn_imagingframe_content_qualification_valueset_member,
                has_imaging_metric = data_store.sphn_imaging_metric,
                has_anatomical_projection = data_store.sphn_anatomical_projection,
                has_contrast_agent_context_list = data_store.sphn_contrast_agent_context_list,
                has_synchronization_list = data_store.sphn_synchronization_list
            )
        elif sop_class_uid in [
            pydicom.uid.PositronEmissionTomographyImageStorage,
            pydicom.uid.LegacyConvertedEnhancedPETImageStorage,
            pydicom.uid.EnhancedPETImageStorage
            ]:
            # Create a specific SPHN PositronEmissionTomographyImagingFrame
            logger.debug(" "*(indent+4) + "Creating an SPHN PET-ImagingFrame")
            sphn_imaging_frame = SPHNPositronEmissionTomographyImagingFrame(
                sphn_schema = data_store.sphn_schema,
                has_start_datetime = data_store.frame_start_datetime,
                has_end_datetime = data_store.frame_end_datetime,
                has_type_list = data_store.sphn_imagingframe_type_valueset_member_list,
                has_image_dimensions = data_store.sphn_image_dimensions,
                has_body_site_list = data_store.sphn_body_site_list_frame,
                has_algorithm_list = data_store.sphn_data_compression_algorithm_list,
                has_content_qualification = data_store.sphn_imagingframe_content_qualification_valueset_member,
                has_imaging_metric = data_store.sphn_imaging_metric,
                has_anatomical_projection = data_store.sphn_anatomical_projection,
                has_radiopharmaceutical_administration_event_list = data_store.sphn_radiopharmaceutical_administration_event_list_frame,
                has_subject_physiologic_state = data_store.sphn_subject_physiologic_state,
                has_cardiac_procedural_state_code = data_store.sphn_cardiac_procedural_state_code,
                has_synchronization_list = data_store.sphn_synchronization_list
            )
        elif sop_class_uid in [
            pydicom.uid.ComputedRadiographyImageStorage,
            pydicom.uid.DigitalXRayImageStorageForPresentation,
            pydicom.uid.DigitalXRayImageStorageForProcessing,
            pydicom.uid.DigitalMammographyXRayImageStorageForPresentation,
            pydicom.uid.DigitalMammographyXRayImageStorageForProcessing,
            pydicom.uid.DigitalIntraOralXRayImageStorageForPresentation,
            pydicom.uid.DigitalIntraOralXRayImageStorageForProcessing,
            pydicom.uid.XRayAngiographicImageStorage,
            pydicom.uid.EnhancedXAImageStorage,
            pydicom.uid.XRayRadiofluoroscopicImageStorage,
            pydicom.uid.EnhancedXRFImageStorage,
            pydicom.uid.XRay3DAngiographicImageStorage,
            pydicom.uid.XRay3DCraniofacialImageStorage,
            pydicom.uid.BreastTomosynthesisImageStorage,
            pydicom.uid.BreastProjectionXRayImageStorageForPresentation,
            pydicom.uid.BreastProjectionXRayImageStorageForProcessing,
            ]:
            # Create a specific SPHN XRayImagingFrame
            logger.debug(" "*(indent+4) + "Creating an SPHN XRay-ImagingFrame")
            sphn_imaging_frame = SPHNXRayImagingFrame(
                sphn_schema = data_store.sphn_schema,
                has_start_datetime = data_store.frame_start_datetime,
                has_end_datetime = data_store.frame_end_datetime,
                has_type_list = data_store.sphn_imagingframe_type_valueset_member_list,
                has_image_dimensions = data_store.sphn_image_dimensions,
                has_body_site_list = data_store.sphn_body_site_list_frame,
                has_algorithm_list = data_store.sphn_data_compression_algorithm_list,
                has_content_qualification = data_store.sphn_imagingframe_content_qualification_valueset_member,
                has_imaging_metric = data_store.sphn_imaging_metric,
                has_anatomical_projection = data_store.sphn_anatomical_projection,
                has_contrast_agent_context_list = data_store.sphn_contrast_agent_context_list,
                has_synchronization_list = data_store.sphn_synchronization_list
            )
        elif sop_class_uid == WSI_SOP_CLASS_UID and data_store.sphn_schema.has_sdpi_schema():
            # Create a specific SDPI WholeSlideImagingFrame (needs the SDPI schema, else a general SPHN ImagingFrame)
            logger.debug(" "*(indent+4) + "Creating an SDPI WholeSlideImagingFrame")
            sphn_imaging_frame = SDPIWholeSlideImagingFrame(
                sphn_schema = data_store.sphn_schema,
                has_start_datetime = data_store.frame_start_datetime,
                has_end_datetime = data_store.frame_end_datetime,
                has_type_list = data_store.sphn_imagingframe_type_valueset_member_list,
                has_image_dimensions = data_store.sphn_image_dimensions,
                has_body_site_list = data_store.sphn_body_site_list_frame,
                has_algorithm_list = data_store.sphn_data_compression_algorithm_list,
                has_content_qualification = data_store.sphn_imagingframe_content_qualification_valueset_member,
                has_imaging_metric = data_store.sphn_imaging_metric,
                has_anatomical_projection = data_store.sphn_anatomical_projection
            )
        else:
            # Create a general SPHN ImagingFrame
            logger.debug(" "*(indent+4) + "Creating a general SPHN ImagingFrame")
            sphn_imaging_frame = SPHNImagingFrame(
                sphn_schema = data_store.sphn_schema,
                has_start_datetime = data_store.frame_start_datetime,
                has_end_datetime = data_store.frame_end_datetime,
                has_type_list = data_store.sphn_imagingframe_type_valueset_member_list,
                has_image_dimensions = data_store.sphn_image_dimensions,
                has_body_site_list = data_store.sphn_body_site_list_frame,
                has_algorithm_list = data_store.sphn_data_compression_algorithm_list,
                has_content_qualification = data_store.sphn_imagingframe_content_qualification_valueset_member,
                has_imaging_metric = data_store.sphn_imaging_metric,
                has_anatomical_projection = data_store.sphn_anatomical_projection
            )

        # Add the SPHN ImagingFrame to the DataStore
        data_store.sphn_imaging_frame = sphn_imaging_frame

        logger.debug(" "*(indent+2) + "Done  creating the SPHN ImagingFrame")


        # ---------------------------------------------------------------------------------------------------------
        # ---------------------------------------------------------------------------------------------------------

        stop_time_t1 = time.perf_counter()
        logger.debug(" "*(indent+0) + "FrameProcessor: Done processing..." +
                    f" in '{stop_time_t1 - start_time_t1:.2f}' seconds" +
                    f" ({timedelta(seconds=(stop_time_t1 - start_time_t1))!s})"
        )
        logger.debug("")

        # Statistics
        data_store.increment_dicom_frames_processed_counter()

    # -----------------------------------------------------------------------------------------------------------------
    # Private functions - related to processing the DICOM Instance dataset and collecting the metadata related to the SPHN ImagingFrame and its related SPHN concepts
    # -----------------------------------------------------------------------------------------------------------------

    #
    # Edwin 2026-12-07
    #
    def _merge_imagingframe_type_lists(self, context: Context, indent: int=0) -> None:
        """
        Sets data_store.sphn_imagingframe_type_valueset_member_list (unique values only, None when empty) for the current frame:
            - the SPHN ImagingFrame_type ValueSet members of the DICOM Shared and PerFrame FrameType, when a FrameType was found
              (None when none of its values could be converted),
            - otherwise the SPHN ImagingFrame_type ValueSet members of the DICOM ImageType of the instance.
        The ImageType of an enhanced multi-frame instance summarizes all its frames (e.g. MIXED),
            the FrameType describes the frame itself.
        Parameters:
            - context: The Context object that holds the data_store, logger and other relevant information
            - indent: The indentation level for logging (default is 0)
        """

        # Checks
        assert isinstance(context, Context)
        assert isinstance(indent,int) and indent>=0

        logger = context.logger
        data_store = context.data_store

        frame_type_lists = (
            data_store.shared_frame_types_sphn_valuesset_members_list,
            data_store.perframe_frame_types_sphn_valuesset_members_list,
        )

        # The FrameType is used when it was found, even if none of its values could be converted (the frame then has no type)
        if data_store.shared_frame_type_found or data_store.perframe_frame_type_found:
            selected_type_lists = frame_type_lists
            logger.debug(" "*(indent+0) + "Using the SPHN ImagingFrame_type ValueSet members of the Shared and PerFrame FrameType")
        else:
            selected_type_lists = (data_store.image_types_sphn_valueset_members_list,)
            logger.debug(" "*(indent+0) + "No FrameType found: using the SPHN ImagingFrame_type ValueSet members of the ImageType")

        merged_type_list: list[str] = []

        for type_list in selected_type_lists:
            if type_list is None:
                continue

            for type_item in type_list:
                if type_item not in merged_type_list:
                    merged_type_list.append(type_item)

        data_store.sphn_imagingframe_type_valueset_member_list = merged_type_list if len(merged_type_list) > 0 else None

        logger.debug(" "*(indent+0) + "Merged SPHN ImagingFrame_type ValueSet member list:" +
                     f" '{data_store.sphn_imagingframe_type_valueset_member_list}'")
