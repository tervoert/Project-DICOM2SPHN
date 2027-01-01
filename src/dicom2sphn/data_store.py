"""
data_store.py:
    Part of the example dicom2sphn package.
    It contains the DataStore class, which handles data storage.
"""

import json
from datetime import datetime
from pathlib import Path

from pathvalidate import sanitize_filepath
from pydicom import Dataset

from dicom2sphn.protocols import LoggerProtocol

from .sdpi_concepts.sdpi_antibody import SDPIAntibody
from .sdpi_concepts.sdpi_histology_slide import SDPIHistologySlide
from .sdpi_concepts.sdpi_optical_path import SDPIOpticalPath
from .sphn_concepts.sphn_anatomical_projection import SPHNAnatomicalProjection
from .sphn_concepts.sphn_body_site import SPHNBodySite
from .sphn_concepts.sphn_clinical_trial_study import SPHNClinicalTrialStudy
from .sphn_concepts.sphn_code import SPHNCode
from .sphn_concepts.sphn_contrast_agent_administration_event import (
    SPHNContrastAgentAdministrationEvent,
)
from .sphn_concepts.sphn_contrast_agent_context import SPHNContrastAgentContext
from .sphn_concepts.sphn_data_compression_algorithm import SPHNDataCompressionAlgorithm
from .sphn_concepts.sphn_data_provider import SPHNDataProvider
from .sphn_concepts.sphn_data_release import SPHNDataRelease
from .sphn_concepts.sphn_image_dimensions import SPHNImageDimensions
from .sphn_concepts.sphn_imaging_device import SPHNImagingDevice
from .sphn_concepts.sphn_imaging_frame import SPHNImagingFrame
from .sphn_concepts.sphn_imaging_metric import SPHNImagingMetric
from .sphn_concepts.sphn_imaging_procedure import SPHNImagingProcedure
from .sphn_concepts.sphn_imaging_series import SPHNImagingSeries
from .sphn_concepts.sphn_physiologic_state import SPHNPhysiologicState
from .sphn_concepts.sphn_pixel_dimensions import SPHNPixelDimensions
from .sphn_concepts.sphn_radiopharmaceutical_administration_event import (
    SPHNRadiopharmaceuticalAdministrationEvent,
)
from .sphn_concepts.sphn_sample import SPHNSample
from .sphn_concepts.sphn_sample_processing import SPHNSampleProcessing
from .sphn_concepts.sphn_software import SPHNSoftware
from .sphn_concepts.sphn_source_system import SPHNSourceSystem
from .sphn_concepts.sphn_subject_pseudo_identifier import SPHNSubjectPseudoIdentifier
from .sphn_concepts.sphn_synchronization import SPHNSynchronization
from .sphn_schema_graph import SPHN, SPHNSchemaGraph
from .tools import generate_id, is_valid_string


#
# Edwin 2026-07-16
#
class DataStore:
    """
    A class to handle data storage.
    """
    # -----------------------------------------------------------------------------------------------------------------------------
    # Class variables set during init, obtained from the settings in the configuration file
    # -----------------------------------------------------------------------------------------------------------------------------
    sphn_data_release: SPHNDataRelease
    sphn_data_provider: SPHNDataProvider
    sphn_source_system: SPHNSourceSystem
    sphn_schema: SPHNSchemaGraph
    valid_sop_classes: dict[str, str]
    fallback_study_datetime: datetime
    fallback_contrast_agent_datetime: datetime
    # Optional: the collection datetime of whole-slide samples without a collection date in DICOM (None: no fallback)
    fallback_sample_collection_datetime: datetime|None = None

    # -----------------------------------------------------------------------------------------------------------------------------
    # Class variables set during the processing of the DICOM Patient - Study - Series - Instance hierarchical tree
    # -----------------------------------------------------------------------------------------------------------------------------

    #
    # Statistics
    #
    total_number_of_dicom_studies_processed: int=0
    total_number_of_dicom_studies_skipped: int=0
    total_number_of_dicom_series_processed: int=0
    total_number_of_dicom_series_skipped: int=0
    total_number_of_dicom_instances_processed: int=0
    total_number_of_dicom_instances_skipped: int=0
    total_number_of_dicom_frames_processed: int=0

    number_of_dicom_studies_processed: int=0
    number_of_dicom_studies_skipped: int=0
    number_of_dicom_series_processed: int=0
    number_of_dicom_series_skipped: int=0
    number_of_dicom_instances_processed: int=0
    number_of_dicom_instances_skipped: int=0
    number_of_dicom_frames_processed: int=0

    number_of_sphn_imaging_frames_stored: int=0

    total_number_of_sphn_imaging_procedures_stored: int=0
    total_number_of_sphn_imaging_series_stored: int=0
    total_number_of_sphn_imaging_frames_stored: int=0

    number_of_sphn_imaging_frames_added_to_sphn_imaging_series: int=0
    number_of_sphn_imaging_series_added_to_sphn_imaging_procedure: int=0


    # Dictionary to keep track of skipped SOPClassUIDs and their names
    skipped_sop_class_uid_dict: dict[str, tuple[int, str]]  # Key: SOPClassUID, Value: (Count, SOPClassUIDName)
    skipped_frame_type_dict: dict[str, int] # Key: FrameType, Value: Count

    # Dictionary to keep track of the skipped whole-slide instances (see docs/Whole-Slide-Imaging.md)
    skipped_whole_slide_image_type_dict: dict[str, int] # Key: Image Type value 3 (e.g. 'LABEL', 'VOLUME (not the base level)'), Value: Count

    # Dictionary to keep track of the studies skipped because of their PatientID
    skipped_study_patient_id_dict: dict[str, int] # Key: reason (e.g. 'PatientID missing or empty'), Value: Count


    # Dictionary to keep track of DICOM contrast bolus agent
    contrast_bolus_agent_dict: dict[str, int] # Key: ContrastBolusAgent, Value: Count

    # Dictionary to keep track of DICOM contrast bolus ingredients
    known_contrast_bolus_ingredient_dict: dict[str, int] # Key: ContrastBolusIngredient, Value: Count
    unknown_contrast_bolus_ingredient_dict: dict[str, int] # Key: ContrastBolusIngredient, Value: Count

    # Dictionary to keep track of DICOM contrast bolus agent sequence codes
    known_contrast_bolus_agent_sequence_codes_dict: dict[tuple[str, str, str], int]  # Key: (coding_scheme_designator, code_value, code_descr), Value: Count
    unknown_contrast_bolus_agent_sequence_codes_dict: dict[tuple[str, str, str], int]  # Key: (coding_scheme_designator, code_value, code_descr), Value: Count

    # Dictionary to keep track of DICOM contrast bolus administration route sequence codes
    known_contrast_bolus_administration_route_sequence_codes_dict: dict[tuple[str, str, str], int]  # Key: (coding_scheme_designator, code_value, code_descr), Value: Count
    unknown_contrast_bolus_administration_route_sequence_codes_dict: dict[tuple[str, str, str], int]  # Key: (coding_scheme_designator, code_value, code_descr), Value: Count

    # Dictionary to keep track of DICOM contrast bolus routes
    known_contrast_bolus_routes_dict: dict[str, int] # Key: ContrastBolusRoute, Value: Count
    unknown_contrast_bolus_routes_dict: dict[str, int] # Key: ContrastBolusRoute, Value: Count
    contrast_bolus_routes_dict: dict[tuple[str, list[str]], int] # Key: Tuple of (ContrastBolusRoute, list of matched routes), Value: Count

    #
    # Patient level
    #
    patient_id: str|None=None
    file_id: str|None=None

    sphn_imaging_procedure_list: list[SPHNImagingProcedure]

    # Whole-slide imaging (SDPI schema only): the slides, samples and processing steps of the patient, without duplicates
    sdpi_histology_slide_list: list[SDPIHistologySlide]                             # Written through the series (sdpi:hasSlide)
    sdpi_histology_slide_dict: dict[tuple, SDPIHistologySlide]                      # Key: the Specimen Module key of the slide (dicom_specimen_reader.get_specimen_module_key)
    sphn_sample_list: list[SPHNSample]                                              # Written through the slides and the steps
    sphn_sample_processing_list: list[SPHNSampleProcessing]                         # The sampling steps and the SDPI Stainings, written at patient level
    sdpi_antibody_list: list[SDPIAntibody]                                          # One per product, written through the Stainings (Edwin 2026-12-23)

    # Clinical trial studies (only with add_clinical_trial_study, see docs/Clinical-Trial-Study.md): one per protocol,
    # written at patient level after the Imaging Procedures
    sphn_clinical_trial_study_dict: dict[tuple[str, str], SPHNClinicalTrialStudy]  # Key: ('id', Protocol ID) or ('name', Protocol Name)

    #
    # Study level
    #
    current_study_number: int|None=None
    study_instance_uid: str|None=None
    number_of_study_related_series: int|None=None
    number_of_study_related_instances: int|None=None
    modalities_in_study_code_list: list[tuple[str, str, str]]|None=None                  # ToDo: Edwin: Not Used Yet
    modality_based_imaging_procedure_code_list: list[tuple[str, str, str]]|None=None
    intent_candidate_list: list[tuple[int, tuple[str, str, str], str]]|None=None       # The SPHN Intent candidates of the imaging study (dicom_intent_reader.py)
    intent_checked_text_list: list[tuple[int, str, str]]|None=None                    # The texts already checked for intent keywords in the imaging study
    imaging_procedure_code_candidate_list: list[tuple[int, tuple[str, str, str], str]]|None=None  # The DICOM imaging procedure codes of the study (dicom_imaging_procedure_code_reader.py)
    # The clinical trial protocols of the study (dicom_clinical_trial_reader.py): key as in sphn_clinical_trial_study_dict,
    # value (Protocol ID, the first Protocol Name that is not empty)
    clinical_trial_protocol_dict: dict[tuple[str, str], tuple[str|None, str|None]]|None=None
    clinical_trial_logged_message_set: set[str]|None=None                         # Messages already logged in the study

    sphn_imaging_series_list: list[SPHNImagingSeries]


    #
    # Series level
    #
    current_series_number: int|None=None
    series_instance_uid: str|None=None
    number_of_series_related_instances: int|None=None

    modality_coding_scheme_designator: str|None=None
    modality_dcm_code: str|None=None
    modality_dcm_description: str|None=None

    number_of_frames_in_series: int=0

    # Whole-slide imaging: values of the instances of the series, set on the series after the last instance
    whole_slide_focus_method_list: list[str]                                        # DICOM Focus Method (0048,0011) per instance
    whole_slide_extended_depth_of_field_list: list[tuple[int|None, float|None]]     # (Number of Focal Planes, Distance Between Focal Planes in um) per instance with Extended Depth of Field YES
    whole_slide_extended_depth_of_field_no_count: int=0                             # Instances with Extended Depth of Field NO or not given
    whole_slide_imaged_volume_warning_logged: bool=False                            # The Imaged Volume check warns once per series
    whole_slide_optical_path_list: list[SDPIOpticalPath]                            # The SDPI OpticalPaths of the instances (with SDPI schema only)
    whole_slide_logged_message_set: set[str]                                        # Messages already logged as a warning in this series
    whole_slide_specimen_ds: Dataset|None=None                                      # The Specimen Module of the first instance (dicom_specimen_reader.py)
    whole_slide_specimen_key: tuple|None=None                                       # Its key (Container Identifier, Barcode Value, Specimen Identifiers)


    #
    # Imaging Device related
    #
    manufacturer_name: str|None=None
    manufacturer_model_name: str|None=None
    device_serial_number: str|None=None
    software_list: list[SPHNSoftware]|None=None

    sphn_imaging_device: SPHNImagingDevice|None=None

    #
    # Instance level
    #
    current_instance_number: int|None=None
    sop_instance_uid: str|None=None
    sop_class_uid: str|None=None
    sop_class_uid_name: str|None=None
    number_of_frames_in_instance: int=0
    is_whole_slide_instance: bool=False             # VL Whole Slide Microscopy Image: one SPHN ImagingFrame per instance
    whole_slide_number_of_tiles: int|None=None      # DICOM Number of Frames (0028,0008) of a whole-slide instance (the tiles)

    instance_ds: Dataset|None=None

    sphn_subject_pseudo_identifier: SPHNSubjectPseudoIdentifier|None=None
    sphn_imaging_procedure: SPHNImagingProcedure|None=None
    sphn_imaging_series: SPHNImagingSeries|None=None


    #
    # Frame level - Values are set by the dw_frame_processor.py module
    #
    current_frame_number: int|None=None
    sphn_imaging_frame: SPHNImagingFrame|None=None
    sphn_pixel_dimensions: SPHNPixelDimensions|None=None    # Created for every frame from the values below
    sphn_image_dimensions: SPHNImageDimensions|None=None    # Created for every frame from the values below

    # Image dimension values: Instance level (read once per instance by dicom_instance_reader.py)
    instance_level_rows: int|None=None
    instance_level_columns: int|None=None
    instance_level_samples_per_pixel: int|None=None
    instance_level_pixel_spacing: tuple[float,float]|None=None
    instance_level_slice_thickness: float|None=None
    instance_level_spacing_between_slices: float|None=None
    instance_level_number_of_slices: int|None=None                                  # DICOM NumberOfSlices (PET, NM)
    instance_level_stack_number_of_slices_per_frame: list[int|None]|None=None       # Enhanced multi-frame: number of slices of each frame's stack

    # Image dimension values: SharedFunctionalGroupsSequence > PixelMeasuresSequence (read once per instance by dicom_frame_reader.py)
    shared_frame_functional_groups_read: bool=False     # Set when the Shared functional group values (pixel measures, plane orientation) were read
    shared_frame_pixel_spacing: tuple[float,float]|None=None
    shared_frame_slice_thickness: float|None=None
    shared_frame_spacing_between_slices: float|None=None

    # Image dimension values: PerFrameFunctionalGroupsSequence > PixelMeasuresSequence (read for every frame by dicom_frame_reader.py)
    perframe_frame_pixel_spacing: tuple[float,float]|None=None
    perframe_frame_slice_thickness: float|None=None
    perframe_frame_spacing_between_slices: float|None=None

    # Anatomical projection: created for every frame from the values below
    sphn_anatomical_projection: SPHNAnatomicalProjection|None=None

    # Anatomical projection values: Instance level (read once per instance by dicom_instance_reader.py)
    instance_level_view_code: tuple[str,str,str]|None=None                          # ViewCodeSequence (0054,0220)
    instance_level_view_modifier_code_list: list[tuple[str,str,str]]|None=None      # ViewCodeSequence > ViewModifierCodeSequence (0054,0222)
    instance_level_view_position_code: tuple[str,str,str]|None=None                 # ViewPosition (0018,5101)
    instance_level_image_orientation: tuple[tuple[float,float,float],tuple[float,float,float]]|None=None    # ImageOrientationPatient (0020,0037)

    # Anatomical projection values: Shared and PerFrame functional groups > PlaneOrientationSequence (0020,9116) > ImageOrientationPatient (0020,0037)
    shared_frame_image_orientation: tuple[tuple[float,float,float],tuple[float,float,float]]|None=None      # Read once per instance
    perframe_frame_image_orientation: tuple[tuple[float,float,float],tuple[float,float,float]]|None=None    # Read for every frame

    # Anatomical projection values: C-arm positioner angles (XA, RF, DX with Positioner Type CARM)
    instance_level_positioner_angles_applicable: bool=False                         # Not for MG: the same tags have a different meaning there
    instance_level_positioner_primary_angle: float|None=None                        # PositionerPrimaryAngle (0018,1510): the first frame
    instance_level_positioner_secondary_angle: float|None=None                      # PositionerSecondaryAngle (0018,1511): the first frame
    instance_level_positioner_primary_angle_increment_list: list[float]|None=None   # PositionerPrimaryAngleIncrement (0018,1520): Positioner Motion DYNAMIC
    instance_level_positioner_secondary_angle_increment_list: list[float]|None=None # PositionerSecondaryAngleIncrement (0018,1521): Positioner Motion DYNAMIC
    shared_frame_positioner_primary_angle: float|None=None                          # Shared X-Ray Positioner Macro: read once per instance
    shared_frame_positioner_secondary_angle: float|None=None
    perframe_frame_positioner_primary_angle: float|None=None                        # PerFrame X-Ray Positioner Macro: read for every frame
    perframe_frame_positioner_secondary_angle: float|None=None

    # Anatomical projection values: Column Angulation of a column positioner (Positioner Type COLUMN, RF), in the patient-based coordinate system:
    # positive values: the X-ray beam is tilted towards the head of the patient
    instance_level_column_angulation_applicable: bool=False
    instance_level_column_angulation: float|None=None                               # ColumnAngulation (0018,1450): converted from table-based to patient-based
    shared_frame_column_angulation: float|None=None                                 # Shared X-Ray Positioner Macro > ColumnAngulationPatient (0018,9447)
    perframe_frame_column_angulation: float|None=None                               # PerFrame X-Ray Positioner Macro > ColumnAngulationPatient (0018,9447)

    # Anatomical projection values: Patient Orientation (0020,0020), the patient directions of the rows and columns, e.g. ('L', 'F')
    instance_level_patient_orientation: tuple[str,str]|None=None                    # PatientOrientation (0020,0020)
    shared_frame_patient_orientation: tuple[str,str]|None=None                      # Shared PatientOrientationInFrameSequence (0020,9450): read once per instance
    perframe_frame_patient_orientation: tuple[str,str]|None=None                    # PerFrame PatientOrientationInFrameSequence (0020,9450): read for every frame
    sphn_imagingframe_content_qualification_valueset_member: str|None=None

    sphn_body_site_list_procedure: list[SPHNBodySite]|None=None                     # The SPHN BodySites of the imaging study (reset per study)
    sphn_body_site_list_frame: list[SPHNBodySite]|None=None                         # The SPHN BodySites of the current frame (reset per frame)

    # Body site values: (SNOMED CT body structure code, SPHN Laterality code or None) pairs, see dicom_instance_reader.py and dicom_frame_reader.py
    instance_level_body_part_examined_code: tuple[str,str,str]|None=None                                    # BodyPartExamined (0018,0015)
    instance_level_anatomic_region_list: list[tuple[tuple[str,str,str],tuple[str,str,str]|None]]|None=None  # AnatomicRegionSequence (0008,2218)
    instance_level_primary_anatomic_structure_list: list[tuple[tuple[str,str,str],tuple[str,str,str]|None]]|None=None  # PrimaryAnatomicStructureSequence (0008,2228)
    instance_level_laterality: str|None=None                                                                # ImageLaterality (0020,0062), else Laterality (0020,0060): L, R, B or U
    # Shared and PerFrame functional groups > FrameAnatomySequence (0020,9071)
    shared_frame_anatomic_region_list: list[tuple[tuple[str,str,str],tuple[str,str,str]|None]]|None=None    # Read once per instance
    shared_frame_primary_anatomic_structure_list: list[tuple[tuple[str,str,str],tuple[str,str,str]|None]]|None=None
    shared_frame_laterality: str|None=None                                                                  # FrameLaterality (0020,9072): L, R, B or U
    perframe_frame_anatomic_region_list: list[tuple[tuple[str,str,str],tuple[str,str,str]|None]]|None=None  # Read for every frame
    perframe_frame_primary_anatomic_structure_list: list[tuple[tuple[str,str,str],tuple[str,str,str]|None]]|None=None
    perframe_frame_laterality: str|None=None                                                                # FrameLaterality (0020,9072): L, R, B or U
    sphn_data_compression_algorithm_list: list[SPHNDataCompressionAlgorithm]|None=None

    # Imaging metric: created for every frame from the values below, see dicom_imaging_metric_reader.py and docs/Imaging-Metric.md
    sphn_imaging_metric: SPHNImagingMetric|None=None                                # The SPHN ImagingMetric of the current frame (reset per frame)
    sphn_imaging_metric_dict: dict[tuple, SPHNImagingMetric]|None=None              # The SPHN ImagingMetrics of the instance, by their values (reset per instance)

    # Imaging metric values: (type code or None, unit code or None, description or None)
    instance_level_real_world_value_metric: tuple|None=None     # RealWorldValueMappingSequence (0040,9096) at the instance level
    shared_frame_real_world_value_metric: tuple|None=None       # Shared RealWorldValueMappingSequence (0040,9096): read once per instance
    perframe_frame_real_world_value_metric: tuple|None=None     # PerFrame RealWorldValueMappingSequence (0040,9096): read for every frame
    instance_level_pet_metric: tuple|None=None                  # PET Units (0054,1001) and SUV Type (0054,1006)
    # Imaging metric values: Rescale Type, e.g. "HU"
    instance_level_rescale_type: str|None=None                  # RescaleType (0028,1054), else ModalityLUTSequence > ModalityLUTType (0028,3004), else HU for CT Image
    shared_frame_rescale_type: str|None=None                    # Shared PixelValueTransformationSequence (0028,9145) > RescaleType: read once per instance
    perframe_frame_rescale_type: str|None=None                  # PerFrame PixelValueTransformationSequence (0028,9145) > RescaleType: read for every frame

    # Patient physiological state (PET imaging frame): created for every frame, see dicom_physiologic_state_reader.py and docs/Physiologic-State.md
    sphn_subject_physiologic_state: SPHNPhysiologicState|None=None                  # The SPHN PhysiologicState of the current frame (reset per frame)
    sphn_cardiac_procedural_state_code: SPHNCode|None=None                          # The SPHN cardiac procedural state code of the current frame (reset per frame)
    # Patient physiological state values: ("physiologic state" or "cardiac procedural state", SPHN code)
    instance_level_physiological_state: tuple|None=None         # PatientPhysiologicalStateSequence (0018,9771) at the instance level (not standard)

    # Synchronization (CT, MR, PET and X-ray imaging frame): created once per instance, see dicom_synchronization_reader.py and docs/Synchronization.md
    sphn_synchronization_list: list[SPHNSynchronization]|None=None  # The SPHN Cardiac- and RespiratorySynchronization of the current instance (reset per instance)
    shared_frame_physiological_state: tuple|None=None           # Shared PatientPhysiologicalStateSequence (0018,9771): read once per instance
    perframe_frame_physiological_state: tuple|None=None         # PerFrame PatientPhysiologicalStateSequence (0018,9771): read for every frame

    # Contrast agent context (CT, MR and X-ray imaging frame): created for every frame, see dicom_contrast_agent_phase_reader.py and docs/Contrast-Agent-Phase.md
    study_contrast_agent_given: bool=False                                          # A contrast agent was given in the study (reset per study): else the phases are removed
    sphn_contrast_agent_context_list: list[SPHNContrastAgentContext]|None=None      # The SPHN ContrastAgentContexts of the current frame (reset per frame)
    shared_frame_contrast_bolus_usage_list: list[tuple]|None=None                   # Shared ContrastBolusUsageSequence (0018,9341): (agent number, timing, localization) per item, read once per instance
    perframe_frame_contrast_bolus_usage_list: list[tuple]|None=None                 # PerFrame ContrastBolusUsageSequence (0018,9341): (agent number, timing, localization) per item, read for every frame

    # Frame start and end datetime: created for every frame from the values below, see dicom_frame_datetime_reader.py and docs/Frame-DateTime.md
    # (only read when add_only_unique_sphn_imaging_frames is false)
    frame_start_datetime: datetime|None=None                    # The start datetime of the current frame (reset per frame)
    frame_end_datetime: datetime|None=None                      # The end datetime of the current frame (reset per frame)
    instance_level_acquisition_duration: float|None=None        # AcquisitionDuration (0018,9073) in seconds: read once per instance
    shared_frame_acquisition_datetime_duration: tuple|None=None     # Shared FrameContentSequence (0020,9111): (datetime, duration in s), read once per instance
    perframe_frame_acquisition_datetime_duration: tuple|None=None   # PerFrame FrameContentSequence (0020,9111): (datetime, duration in s), read for every frame

    image_types_sphn_valueset_members_list: list[str]|None=None
    shared_frame_types_sphn_valuesset_members_list: list[str]|None=None
    perframe_frame_types_sphn_valuesset_members_list: list[str]|None=None
    shared_frame_type_found: bool=False             # A Shared FrameType (0008,9007) was found (even if none of its values could be converted)
    perframe_frame_type_found: bool=False           # A PerFrame FrameType (0008,9007) was found (even if none of its values could be converted)
    sphn_imagingframe_type_valueset_member_list: list[str]|None=None

    # The administration events of the series (reset per series), and of the current instance (reset per instance) for its frames
    sphn_contrast_agent_administration_event_list: list[SPHNContrastAgentAdministrationEvent]|None=None
    sphn_radiopharmaceutical_administration_event_list: list[SPHNRadiopharmaceuticalAdministrationEvent]|None=None
    instance_level_contrast_agent_administration_event_list: list[tuple[int|None, SPHNContrastAgentAdministrationEvent]]|None=None  # (Contrast/Bolus Agent Number (0018,9337) or None (legacy), event)
    instance_level_radiopharmaceutical_administration_event_list: list[tuple[int|None, SPHNRadiopharmaceuticalAdministrationEvent]]|None=None  # (Radiopharmaceutical Agent Number (0018,9729) or None (legacy), event)

    # Radiopharmaceutical administration events of the PET imaging frame: see dicom_radiopharmaceutical_usage_reader.py and docs/Radiopharmaceuticals.md
    sphn_radiopharmaceutical_administration_event_list_frame: list[SPHNRadiopharmaceuticalAdministrationEvent]|None=None  # The events of the current frame (reset per frame)
    shared_frame_radiopharmaceutical_agent_number_list: list[int]|None=None     # Shared RadiopharmaceuticalUsageSequence (0018,9737): the agent numbers, read once per instance
    perframe_frame_radiopharmaceutical_agent_number_list: list[int]|None=None   # PerFrame RadiopharmaceuticalUsageSequence (0018,9737): the agent numbers, read for every frame

    study_start_datetime: datetime|None = None
    series_start_datetime: datetime|None = None
    acquisition_start_datetime: datetime|None = None

    #
    # Edwin 2026-12-23
    #
    def __init__(self,
                 sphn_data_release: SPHNDataRelease,
                 sphn_data_provider: SPHNDataProvider,
                 sphn_source_system: SPHNSourceSystem,
                 sphn_schema: SPHNSchemaGraph,
                 valid_sop_classes: dict[str, str],
                 fallback_study_datetime: datetime,
                 fallback_contrast_agent_datetime: datetime,
                 fallback_sample_collection_datetime: datetime|None = None):
        """
        Initializes the DataStore instance.
        """

        # Checks
        assert isinstance(sphn_data_release, SPHNDataRelease)
        assert isinstance(sphn_data_provider, SPHNDataProvider)
        assert isinstance(sphn_source_system, SPHNSourceSystem)
        assert isinstance(sphn_schema, SPHNSchemaGraph)
        assert isinstance(valid_sop_classes, dict) and all(isinstance(k, str) and isinstance(v, str) for k, v in valid_sop_classes.items())
        assert isinstance(fallback_study_datetime, datetime)
        assert isinstance(fallback_contrast_agent_datetime, datetime)
        assert fallback_sample_collection_datetime is None or isinstance(fallback_sample_collection_datetime, datetime)

        self.sphn_data_release = sphn_data_release
        self.sphn_data_provider = sphn_data_provider
        self.sphn_source_system = sphn_source_system
        self.sphn_schema = sphn_schema
        self.valid_sop_classes = valid_sop_classes

        self.fallback_study_datetime = fallback_study_datetime
        self.fallback_contrast_agent_datetime = fallback_contrast_agent_datetime
        self.fallback_sample_collection_datetime = fallback_sample_collection_datetime
        self.study_start_datetime = None


        self.sphn_imaging_procedure_list = []
        self.sphn_imaging_series_list = []
        self.sdpi_histology_slide_list = []
        self.sdpi_histology_slide_dict = {}
        self.sdpi_antibody_list = []
        self.sphn_sample_list = []
        self.sphn_sample_processing_list = []
        self.sphn_clinical_trial_study_dict = {}

        self.skipped_sop_class_uid_dict = {}
        self.skipped_frame_type_dict = {}
        self.skipped_whole_slide_image_type_dict = {}
        self.skipped_study_patient_id_dict = {}

        self.whole_slide_focus_method_list = []
        self.whole_slide_extended_depth_of_field_list = []
        self.whole_slide_optical_path_list = []
        self.whole_slide_logged_message_set = set()

        self.contrast_bolus_agent_dict = {}

        self.known_contrast_bolus_ingredient_dict = {}
        self.unknown_contrast_bolus_ingredient_dict = {}

        self.known_contrast_bolus_agent_sequence_codes_dict = {}
        self.unknown_contrast_bolus_agent_sequence_codes_dict = {}

        self.known_contrast_bolus_administration_route_sequence_codes_dict = {}
        self.unknown_contrast_bolus_administration_route_sequence_codes_dict = {}

        self.known_contrast_bolus_routes_dict = {}
        self.unknown_contrast_bolus_routes_dict = {}
        self.contrast_bolus_routes_dict = {}

        self.file_id = generate_id()

    # -----------------------------------------------------------------------------------------------------------------
    # JSON Generation for SPHN Connector
    # -----------------------------------------------------------------------------------------------------------------

    #
    # Edwin 2026-07-16, 2026-12-31
    #
    def generate_json_string_for_sphn_connector(self, indent: int=0) -> str:
        """
        Generates a JSON string intended for the SPHN Connector.
        The SPHN ClinicalTrialStudies are written in 'supporting_concepts', not in 'content':
        no concept of the patient refers to them. 'supporting_concepts' is left out when it is empty.
        """

        # Checks
        assert isinstance(indent, int) and indent>=0
        assert self.sphn_data_release is not None and isinstance(self.sphn_data_release, SPHNDataRelease)
        assert self.sphn_data_provider is not None and isinstance(self.sphn_data_provider, SPHNDataProvider)
        assert self.sphn_subject_pseudo_identifier is not None and isinstance(self.sphn_subject_pseudo_identifier, SPHNSubjectPseudoIdentifier)
        assert self.file_id is not None and is_valid_string(self.file_id)

        # Get the sphn:DataRelease output (for the special concepts)
        data_release_dict = self.sphn_data_release.get_json_dict()
        assert data_release_dict is not None and isinstance(data_release_dict, dict)

        # Get the sphn:DataProvider output (for the special concepts)
        data_provider_dict = self.sphn_data_provider.get_json_dict()
        assert data_provider_dict is not None and isinstance(data_provider_dict, dict)

        # Get the sphn:SubjectPseudoIdentifier output (for the special concepts)
        subject_pseudo_identifier_dict = self.sphn_subject_pseudo_identifier.get_json_dict()
        assert subject_pseudo_identifier_dict is not None and isinstance(subject_pseudo_identifier_dict, dict)

        # Get "content" by calling get_json_dict for each SPHNImagingProcedure in the list
        content = {}
        for imaging_procedure in self.sphn_imaging_procedure_list:

            #assert isinstance(imaging_procedure, SPHNImagingProcedure)

            # Get the JSON dict for the imaging procedure and add it to the content
            # The returned Reference ID is ignored
            # The source_concept_id is set to 'fake_id' because it is not used in the content
            imaging_procedure.get_json_dict(content,'fake_id')

        # The SPHN SampleProcessings and SDPI Stainings of the whole-slide specimens: no other concept refers to a staining
        # (the samples and slides are written through the steps and the series)
        for sample_processing in self.sphn_sample_processing_list:
            sample_processing.get_json_dict(content, 'fake_id')

        # The SPHN ClinicalTrialStudies: they refer to the Imaging Procedures written above (Edwin 2026-12-23).
        # They are written with 'content', so that the Imaging Procedures are not written a second time,
        # and then moved to 'supporting_concepts' (Edwin 2026-12-31)
        supporting_concepts = {}
        for clinical_trial_study in self.sphn_clinical_trial_study_dict.values():
            clinical_trial_study.get_json_dict(content, 'fake_id')
        clinical_trial_study_subject = SPHN.ClinicalTrialStudy.n3(self.sphn_schema.namespace_manager())
        if clinical_trial_study_subject in content:
            supporting_concepts[clinical_trial_study_subject] = content.pop(clinical_trial_study_subject)

        # Create the final output dictionary
        output_dict = {
            "id": self.file_id,
            "schema": self.sphn_schema.get_version(),
            "title": "PatientRecord",
            "targetType": "RDF",
            "license": "",
            "sphn:DataRelease": data_release_dict,
            "sphn:DataProvider": data_provider_dict,
            "sphn:SubjectPseudoIdentifier": subject_pseudo_identifier_dict,
            "content": content,
        }
        if len(supporting_concepts)>0:
            output_dict["supporting_concepts"] = supporting_concepts

        json_output_string = json.dumps(output_dict, indent=4)
        return json_output_string


    #
    # Edwin 2026-07-16, 2026-12-22
    #
    def write_json_string_to_file(self, json_string: str, output_file_path_specification: str="output_patient_{patient_id}-file_{file_id}.json", indent: int=0) -> None:
        """
        Writes the JSON string to file
        input: json_string: str - The JSON string to write to file
               file_path_with_patient_id_indicator: str - The file path with the '{patient_id}' indicator to be replaced with the actual patient_id
        """

        # Checks
        assert isinstance(json_string, str)
        assert isinstance(output_file_path_specification, str)
        assert isinstance(indent, int) and indent>=0

        assert self.patient_id is not None and is_valid_string(self.patient_id)
        assert self.file_id is not None and is_valid_string(self.file_id)
        assert "{patient_id}" in Path(output_file_path_specification).name
        assert "{file_id}" in Path(output_file_path_specification).name

        file_path_replaced = output_file_path_specification.replace("{patient_id}", f"{self.patient_id}").replace("{file_id}", f"{self.file_id}")

        file_path_sanitized = sanitize_filepath(file_path=file_path_replaced, replacement_text="_")

        file_path = Path(file_path_sanitized)

        if file_path.is_file():
            raise FileExistsError(f"Output file path:'{file_path}' already exists.")

        # Create the output folder if it does not exist (Edwin 2026-12-22)
        file_path.parent.mkdir(parents=True, exist_ok=True)

        # Writing
        with open(file_path, "w", encoding="utf-8") as outfile:
            outfile.write(json_string)


    # -----------------------------------------------------------------------------------------------------------------
    # Imaging Patient levelSPHN SubjectPseudoIdentifier
    # -----------------------------------------------------------------------------------------------------------------

    #
    # Edwin 2026-08-04
    # not used
    def reset_patient_level(self) -> None:
        """
        Resets the patient level data
        """
        self.sphn_subject_pseudo_identifier = None
        self.patient_id = None
        self.file_id = None
        self.sphn_imaging_procedure_list = []
        self.sdpi_histology_slide_list = []
        self.sdpi_histology_slide_dict = {}
        self.sdpi_antibody_list = []
        self.sphn_sample_list = []
        self.sphn_sample_processing_list = []
        self.sphn_clinical_trial_study_dict = {}

    # -----------------------------------------------------------------------------------------------------------------
    # Imaging Study level - SPHN ImagingProcedure
    # -----------------------------------------------------------------------------------------------------------------

    #
    # Edwin 2026-08-04
    #
    def reset_imaging_study_level(self) -> None:
        """
        Resets the imaging study level data
        """
        self.sphn_imaging_procedure = None
        self.current_study_number = None
        self.study_instance_uid = None
        self.number_of_study_related_series = None
        self.number_of_study_related_instances = None

        self.sphn_body_site_list_procedure = None
        self.modalities_in_study_code_list = None
        self.modality_based_imaging_procedure_code_list = None
        self.intent_candidate_list = None
        self.intent_checked_text_list = None
        self.imaging_procedure_code_candidate_list = None
        self.clinical_trial_protocol_dict = {}
        self.clinical_trial_logged_message_set = set()
        self.study_contrast_agent_given = False
        self.sphn_imaging_series_list = []

        self.number_of_dicom_series_processed = 0
        self.number_of_dicom_series_skipped = 0

        self.number_of_sphn_imaging_series_added_to_sphn_imaging_procedure = 0

        self.study_start_datetime = None

    # -----------------------------------------------------------------------------------------------------------------
    # Imaging Series level - SPHNImagingSeries
    # -----------------------------------------------------------------------------------------------------------------

    #
    # Edwin 2026-08-04
    #
    def reset_imaging_series_level(self) -> None:
        """
        Resets the imaging series level data
        """
        self.sphn_imaging_series = None
        self.current_series_number = None
        self.series_instance_uid = None
        self.number_of_series_related_instances = None
        self.modality_coding_scheme_designator = None
        self.modality_dcm_code = None
        self.modality_dcm_description = None

        self.manufacturer_name = None
        self.manufacturer_model_name = None
        self.device_serial_number = None
        self.software_list = None
        self.sphn_imaging_device = None

        self.number_of_frames_in_series = 0

        self.whole_slide_focus_method_list = []
        self.whole_slide_extended_depth_of_field_list = []
        self.whole_slide_extended_depth_of_field_no_count = 0
        self.whole_slide_imaged_volume_warning_logged = False
        self.whole_slide_optical_path_list = []
        self.whole_slide_logged_message_set = set()
        self.whole_slide_specimen_ds = None
        self.whole_slide_specimen_key = None

        self.number_of_dicom_instances_processed = 0
        self.number_of_dicom_instances_skipped = 0
        self.number_of_sphn_imaging_frames_stored = 0

        self.sphn_contrast_agent_administration_event_list = None
        self.sphn_radiopharmaceutical_administration_event_list = None

        self.series_start_datetime = None


    # -----------------------------------------------------------------------------------------------------------------
    # Imaging Instance level
    # -----------------------------------------------------------------------------------------------------------------

    #
    # Edwin 2026-08-04
    #
    def reset_imaging_instance_level(self) -> None:
        """
        Resets the imaging instance level data
        """
        self.sphn_imaging_instance = None
        self.current_instance_number = None
        self.sop_instance_uid = None
        self.sop_class_uid = None
        self.sop_class_uid_name =None
        self.number_of_frames_in_instance = 0
        self.is_whole_slide_instance = False
        self.whole_slide_number_of_tiles = None
        self.instance_ds = None

        self.number_of_dicom_frames_processed = 0
        self.number_of_sphn_imaging_frames_added_to_sphn_imaging_series = 0

        self.acquisition_start_datetime = None

        self.image_types_sphn_valueset_members_list = None
        self.shared_frame_types_sphn_valuesset_members_list = None
        self.shared_frame_type_found = False

        # Read once per instance (by dicom_instance_reader.py, and the Shared frame values by dicom_frame_reader.py) and used by all frames of the instance
        self.instance_level_rows = None
        self.instance_level_columns = None
        self.instance_level_samples_per_pixel = None
        self.instance_level_pixel_spacing = None
        self.instance_level_slice_thickness = None
        self.instance_level_spacing_between_slices = None
        self.instance_level_number_of_slices = None
        self.instance_level_stack_number_of_slices_per_frame = None
        self.shared_frame_functional_groups_read = False
        self.shared_frame_pixel_spacing = None
        self.shared_frame_slice_thickness = None
        self.shared_frame_spacing_between_slices = None
        self.instance_level_view_code = None
        self.instance_level_view_modifier_code_list = None
        self.instance_level_view_position_code = None
        self.instance_level_image_orientation = None
        self.shared_frame_image_orientation = None
        self.instance_level_positioner_angles_applicable = False
        self.instance_level_positioner_primary_angle = None
        self.instance_level_positioner_secondary_angle = None
        self.instance_level_positioner_primary_angle_increment_list = None
        self.instance_level_positioner_secondary_angle_increment_list = None
        self.shared_frame_positioner_primary_angle = None
        self.shared_frame_positioner_secondary_angle = None
        self.instance_level_column_angulation_applicable = False
        self.instance_level_column_angulation = None
        self.shared_frame_column_angulation = None
        self.instance_level_patient_orientation = None
        self.shared_frame_patient_orientation = None
        self.sphn_imagingframe_content_qualification_valueset_member = None
        self.instance_level_body_part_examined_code = None
        self.instance_level_anatomic_region_list = None
        self.instance_level_primary_anatomic_structure_list = None
        self.instance_level_laterality = None
        self.shared_frame_anatomic_region_list = None
        self.shared_frame_primary_anatomic_structure_list = None
        self.shared_frame_laterality = None
        self.sphn_data_compression_algorithm_list = None
        self.sphn_imaging_metric_dict = None
        self.instance_level_real_world_value_metric = None
        self.shared_frame_real_world_value_metric = None
        self.instance_level_pet_metric = None
        self.instance_level_rescale_type = None
        self.shared_frame_rescale_type = None
        self.instance_level_physiological_state = None
        self.sphn_synchronization_list = None
        self.shared_frame_physiological_state = None
        self.instance_level_acquisition_duration = None
        self.shared_frame_acquisition_datetime_duration = None
        self.shared_frame_contrast_bolus_usage_list = None
        self.instance_level_contrast_agent_administration_event_list = None
        self.instance_level_radiopharmaceutical_administration_event_list = None
        self.shared_frame_radiopharmaceutical_agent_number_list = None

    # -----------------------------------------------------------------------------------------------------------------
    # Imaging Frame level - SPHNImagingFrame
    # -----------------------------------------------------------------------------------------------------------------

    #
    # Edwin 2026-08-04
    #
    def reset_imaging_frame_level(self) -> None:
        """
        Resets the imaging frame level data
        """
        self.sphn_imaging_frame = None
        self.current_frame_number = None
        self.sphn_pixel_dimensions = None
        self.sphn_image_dimensions = None
        self.perframe_frame_pixel_spacing = None
        self.perframe_frame_slice_thickness = None
        self.perframe_frame_spacing_between_slices = None
        self.sphn_anatomical_projection = None
        self.perframe_frame_image_orientation = None
        self.perframe_frame_positioner_primary_angle = None
        self.perframe_frame_positioner_secondary_angle = None
        self.perframe_frame_column_angulation = None
        self.perframe_frame_patient_orientation = None
        self.sphn_body_site_list_frame = None
        self.perframe_frame_anatomic_region_list = None
        self.perframe_frame_primary_anatomic_structure_list = None
        self.perframe_frame_laterality = None
        self.sphn_imaging_metric = None
        self.perframe_frame_real_world_value_metric = None
        self.perframe_frame_rescale_type = None
        self.sphn_subject_physiologic_state = None
        self.sphn_cardiac_procedural_state_code = None
        self.perframe_frame_physiological_state = None
        self.frame_start_datetime = None
        self.frame_end_datetime = None
        self.perframe_frame_acquisition_datetime_duration = None
        self.sphn_contrast_agent_context_list = None
        self.perframe_frame_contrast_bolus_usage_list = None
        self.sphn_radiopharmaceutical_administration_event_list_frame = None
        self.perframe_frame_radiopharmaceutical_agent_number_list = None

        self.perframe_frame_types_sphn_valuesset_members_list = None
        self.perframe_frame_type_found = False
        self.sphn_imagingframe_type_valueset_member_list = None

    # -----------------------------------------------------------------------------------------------------------------
    # Functions for adding to lists
    # -----------------------------------------------------------------------------------------------------------------

    #
    # Edwin 2026-10-22
    #
    def add_sphn_contrast_agent_administration_event_to_list(self, sphn_contrast_agent_administration_event: SPHNContrastAgentAdministrationEvent, logger: LoggerProtocol, indent=0) -> SPHNContrastAgentAdministrationEvent:
        """
        Adds the event to the series list, unless an equal event is already in it.
        Returns the stored event: the given one, or the equal one that was already in the list (so that all frames reference the same event)
        """

        # Check
        assert isinstance(sphn_contrast_agent_administration_event, SPHNContrastAgentAdministrationEvent)
        assert logger is not None and isinstance(logger, LoggerProtocol)
        assert isinstance(indent, int) and indent >= 0

        if self.sphn_contrast_agent_administration_event_list is None:
            self.sphn_contrast_agent_administration_event_list = []

        for stored_event in self.sphn_contrast_agent_administration_event_list:
            if stored_event == sphn_contrast_agent_administration_event:
                logger.debug(" "*(indent+0) + "SPHN Contrast Agent Administration Event object already in the list")
                return stored_event

        self.sphn_contrast_agent_administration_event_list.append(sphn_contrast_agent_administration_event)
        logger.debug(" "*(indent+0) + "SPHN Contrast Agent Administration Event object added to the list")
        return sphn_contrast_agent_administration_event

    #
    # Edwin 2026-11-13
    #
    def add_sphn_radiopharmaceutical_administration_event_to_list(self, sphn_radiopharmaceutical_administration_event: SPHNRadiopharmaceuticalAdministrationEvent, logger: LoggerProtocol, indent=0) -> SPHNRadiopharmaceuticalAdministrationEvent:
        """
        Adds the event to the series list, unless an equal event is already in it.
        Returns the stored event: the given one, or the equal one that was already in the list (so that all frames reference the same event)
        """

        # Check
        assert isinstance(sphn_radiopharmaceutical_administration_event, SPHNRadiopharmaceuticalAdministrationEvent)
        assert logger is not None and isinstance(logger, LoggerProtocol)
        assert isinstance(indent, int) and indent >= 0

        if self.sphn_radiopharmaceutical_administration_event_list is None:
            self.sphn_radiopharmaceutical_administration_event_list = []

        for stored_event in self.sphn_radiopharmaceutical_administration_event_list:
            if stored_event == sphn_radiopharmaceutical_administration_event:
                logger.debug(" "*(indent+0) + "SPHN Radiopharmaceutical Administration Event object already in the list")
                return stored_event

        self.sphn_radiopharmaceutical_administration_event_list.append(sphn_radiopharmaceutical_administration_event)
        logger.debug(" "*(indent+0) + "SPHN Radiopharmaceutical Administration Event object added to the list")
        return sphn_radiopharmaceutical_administration_event

    #
    # Edwin 2026-12-14
    #
    def add_sphn_contrast_agent_administration_event_of_instance(self, agent_number: int|None, sphn_contrast_agent_administration_event: SPHNContrastAgentAdministrationEvent, logger: LoggerProtocol, indent=0) -> None:
        """
        Adds the event to the series list (see add_sphn_contrast_agent_administration_event_to_list), and the stored event to the list of
        the current instance, with its Contrast/Bolus Agent Number (0018,9337) (enhanced) or None (legacy), to link it to the frames.
        """
        # Check
        assert agent_number is None or isinstance(agent_number, int)

        stored_event = self.add_sphn_contrast_agent_administration_event_to_list(sphn_contrast_agent_administration_event, logger, indent=indent)

        if self.instance_level_contrast_agent_administration_event_list is None:
            self.instance_level_contrast_agent_administration_event_list = []

        if all(number != agent_number or event is not stored_event for number, event in self.instance_level_contrast_agent_administration_event_list):
            self.instance_level_contrast_agent_administration_event_list.append((agent_number, stored_event))

    #
    # Edwin 2026-12-14
    #
    def add_sphn_radiopharmaceutical_administration_event_of_instance(self, agent_number: int|None, sphn_radiopharmaceutical_administration_event: SPHNRadiopharmaceuticalAdministrationEvent, logger: LoggerProtocol, indent=0) -> None:
        """
        Adds the event to the series list (see add_sphn_radiopharmaceutical_administration_event_to_list), and the stored event to the list of
        the current instance, with its Radiopharmaceutical Agent Number (0018,9729) (enhanced) or None (legacy), to link it to the frames.
        """
        # Check
        assert agent_number is None or isinstance(agent_number, int)

        stored_event = self.add_sphn_radiopharmaceutical_administration_event_to_list(sphn_radiopharmaceutical_administration_event, logger, indent=indent)

        if self.instance_level_radiopharmaceutical_administration_event_list is None:
            self.instance_level_radiopharmaceutical_administration_event_list = []

        if all(number != agent_number or event is not stored_event for number, event in self.instance_level_radiopharmaceutical_administration_event_list):
            self.instance_level_radiopharmaceutical_administration_event_list.append((agent_number, stored_event))

    #
    # Edwin 2026-10-22
    #
    def get_procedure_level_sphn_body_site(self, sphn_body_site: SPHNBodySite, logger: LoggerProtocol, indent=0) -> SPHNBodySite:
        """
        Returns the SPHN BodySite of the imaging study (procedure level) with the same code and laterality as sphn_body_site:
            the existing one if there is one, otherwise sphn_body_site itself, which is then added to the procedure level list
            and to the SPHN ImagingProcedure (has body site).
        Body sites are compared by their coding system, code identifier and laterality code identifier (not by the code names,
            as the same code can have different names in different DICOM sources).
        Edwin 2026-10-22, changed 2026-12-10
        """

        # Check
        assert isinstance(sphn_body_site, SPHNBodySite)
        assert isinstance(logger, LoggerProtocol)
        assert isinstance(indent, int) and indent >= 0

        def get_key(body_site: SPHNBodySite) -> tuple[str, str, str|None]:
            return (
                body_site.has_code.has_coding_system_and_version,
                body_site.has_code.has_identifier,
                body_site.has_laterality.has_code.has_identifier if body_site.has_laterality is not None else None
            )

        if self.sphn_body_site_list_procedure is None:
            self.sphn_body_site_list_procedure = []

        # An SPHN BodySite with the same code and laterality already exists at the procedure level: use that one
        key = get_key(sphn_body_site)
        for body_site in self.sphn_body_site_list_procedure:
            if get_key(body_site) == key:
                logger.debug(" "*(indent+0) + f"SPHN BodySite '{key}' already exists at the procedure level")
                return body_site

        # A new SPHN BodySite for the procedure level
        self.sphn_body_site_list_procedure.append(sphn_body_site)

        if self.sphn_imaging_procedure is not None:
            self.sphn_imaging_procedure.add_body_site(sphn_body_site)
            logger.debug(" "*(indent+0) + f"SPHN BodySite '{key}' added to the procedure level list and the SPHN ImagingProcedure")
        else:
            logger.debug(" "*(indent+0) + f"SPHN BodySite '{key}' added to the procedure level list (no SPHN ImagingProcedure yet)")

        return sphn_body_site


    # -----------------------------------------------------------------------------------------------------------------
    # Statistics
    # -----------------------------------------------------------------------------------------------------------------

    #
    # Edwin 2026-07-30
    #
    def add_skipped_frame_type_to_dict(self, frame_type: str) -> None:
        """
        Adds a skipped frame (or image) type to the dictionary for statistics.
        """

        # Checks
        assert is_valid_string(frame_type)
        assert self.skipped_frame_type_dict is not None and isinstance(self.skipped_frame_type_dict, dict)

        if frame_type not in self.skipped_frame_type_dict:
            self.skipped_frame_type_dict[frame_type] = 1
        else:
            self.skipped_frame_type_dict[frame_type] += 1


    #
    # Edwin 2026-12-22
    #
    def add_skipped_whole_slide_image_type_to_dict(self, image_type: str) -> None:
        """
        Adds a skipped whole-slide image type (Image Type value 3, or a reason) to the dictionary for statistics.
        """

        # Checks
        assert is_valid_string(image_type)
        assert self.skipped_whole_slide_image_type_dict is not None and isinstance(self.skipped_whole_slide_image_type_dict, dict)

        self.skipped_whole_slide_image_type_dict[image_type] = self.skipped_whole_slide_image_type_dict.get(image_type, 0) + 1


    #
    # Edwin 2026-12-22
    #
    def add_skipped_study_patient_id_reason_to_dict(self, reason: str) -> None:
        """
        Adds the reason why a study was skipped because of its PatientID to the dictionary for statistics.
        """

        # Checks
        assert is_valid_string(reason)
        assert self.skipped_study_patient_id_dict is not None and isinstance(self.skipped_study_patient_id_dict, dict)

        self.skipped_study_patient_id_dict[reason] = self.skipped_study_patient_id_dict.get(reason, 0) + 1


    #
    # Edwin 2026-07-24
    #
    def add_skipped_sop_class_uid_to_dict(self, sop_class_uid: str, sop_class_uid_name: str) -> None:
        """
        Adds a skipped SOPClassUID and its name to the dictionary for statistics.
        """

        # Checks
        assert is_valid_string(sop_class_uid)
        assert is_valid_string(sop_class_uid_name)
        assert self.skipped_sop_class_uid_dict is not None and isinstance(self.skipped_sop_class_uid_dict, dict)

        if sop_class_uid not in self.skipped_sop_class_uid_dict:
            self.skipped_sop_class_uid_dict[sop_class_uid] = (1, sop_class_uid_name)
        else:
            self.skipped_sop_class_uid_dict[sop_class_uid] = (self.skipped_sop_class_uid_dict[sop_class_uid][0] + 1, sop_class_uid_name)


    #
    # Edwin 2026-08-24
    #
    def add_contrast_bolus_agent_to_dict(self, contrast_bolus_agent: str) -> None:
        """
        Adds a contrast bolus agent to the dictionary for statistics.
        """

        # Checks
        assert is_valid_string(contrast_bolus_agent)
        assert self.contrast_bolus_agent_dict is not None and isinstance(self.contrast_bolus_agent_dict, dict)

        if contrast_bolus_agent in self.contrast_bolus_agent_dict:
            self.contrast_bolus_agent_dict[contrast_bolus_agent] += 1
        else:
            self.contrast_bolus_agent_dict[contrast_bolus_agent] = 1

    #
    # Edwin 2026-09-24
    #
    def add_known_contrast_bolus_ingredient_to_dict(self, contrast_bolus_ingredient_term: str) -> None:
        """
        Adds a known contrast bolus ingredient term to the dictionary for statistics.
        """

        # Checks
        assert is_valid_string(contrast_bolus_ingredient_term)
        assert self.known_contrast_bolus_ingredient_dict is not None and isinstance(self.known_contrast_bolus_ingredient_dict, dict)

        if contrast_bolus_ingredient_term in self.known_contrast_bolus_ingredient_dict:
            self.known_contrast_bolus_ingredient_dict[contrast_bolus_ingredient_term] += 1
        else:
            self.known_contrast_bolus_ingredient_dict[contrast_bolus_ingredient_term] = 1

    #
    # Edwin 2026-09-24
    #
    def add_unknown_contrast_bolus_ingredient_to_dict(self, contrast_bolus_ingredient_term: str) -> None:
        """
        Adds an unknown contrast bolus ingredient term to the dictionary for statistics.
        """

        # Checks
        assert is_valid_string(contrast_bolus_ingredient_term)
        assert self.unknown_contrast_bolus_ingredient_dict is not None and isinstance(self.unknown_contrast_bolus_ingredient_dict, dict)

        if contrast_bolus_ingredient_term in self.unknown_contrast_bolus_ingredient_dict:
            self.unknown_contrast_bolus_ingredient_dict[contrast_bolus_ingredient_term] += 1
        else:
            self.unknown_contrast_bolus_ingredient_dict[contrast_bolus_ingredient_term] = 1


    #
    # Edwin 2026-09-24
    #
    def add_known_contrast_bolus_agent_sequence_code_to_dict(self, coding_scheme_designator: str|None, code_value: str|None, code_meaning: str|None = None) -> None:

        # Checks
        assert coding_scheme_designator is None or is_valid_string(coding_scheme_designator)
        assert code_value is None or is_valid_string(code_value)
        assert code_meaning is None or is_valid_string(code_meaning)
        assert self.known_contrast_bolus_agent_sequence_codes_dict is not None and isinstance(self.known_contrast_bolus_agent_sequence_codes_dict, dict)

        key = (coding_scheme_designator, code_value, code_meaning)
        if key in self.known_contrast_bolus_agent_sequence_codes_dict:
            self.known_contrast_bolus_agent_sequence_codes_dict[key] += 1
        else:
            self.known_contrast_bolus_agent_sequence_codes_dict[key] = 1

    #
    # Edwin 2026-09-24
    #
    def add_unknown_contrast_bolus_agent_sequence_code_to_dict(self, coding_scheme_designator: str|None, code_value: str|None, code_meaning: str | None = None) -> None:
        """
        Adds an unknown contrast bolus agent sequence code to the dictionary for statistics.
        """

        # Checks
        assert coding_scheme_designator is None or is_valid_string(coding_scheme_designator)
        assert code_value is None or is_valid_string(code_value)
        assert code_meaning is None or is_valid_string(code_meaning)
        assert self.unknown_contrast_bolus_agent_sequence_codes_dict is not None and isinstance(self.unknown_contrast_bolus_agent_sequence_codes_dict, dict)

        key = (coding_scheme_designator, code_value, code_meaning)
        if key in self.unknown_contrast_bolus_agent_sequence_codes_dict:
            self.unknown_contrast_bolus_agent_sequence_codes_dict[key] += 1
        else:
            self.unknown_contrast_bolus_agent_sequence_codes_dict[key] = 1


    #
    # Edwin 2026-09-29
    #
    def add_known_contrast_bolus_administration_route_sequence_code_to_dict(self, coding_scheme_designator: str|None, code_value: str|None, code_meaning: str|None = None) -> None:

        # Checks
        assert coding_scheme_designator is None or is_valid_string(coding_scheme_designator)
        assert code_value is None or is_valid_string(code_value)
        assert code_meaning is None or is_valid_string(code_meaning)
        assert self.known_contrast_bolus_administration_route_sequence_codes_dict is not None and isinstance(self.known_contrast_bolus_administration_route_sequence_codes_dict, dict)

        key = (coding_scheme_designator, code_value, code_meaning)
        if key in self.known_contrast_bolus_administration_route_sequence_codes_dict:
            self.known_contrast_bolus_administration_route_sequence_codes_dict[key] += 1
        else:
            self.known_contrast_bolus_administration_route_sequence_codes_dict[key] = 1

    #
    # Edwin 2026-09-29
    #
    def add_unknown_contrast_bolus_administration_route_sequence_code_to_dict(self, coding_scheme_designator: str|None, code_value: str|None, code_meaning: str|None = None) -> None:

        # Checks
        assert coding_scheme_designator is None or is_valid_string(coding_scheme_designator)
        assert code_value is None or is_valid_string(code_value)
        assert code_meaning is None or is_valid_string(code_meaning)
        assert self.unknown_contrast_bolus_administration_route_sequence_codes_dict is not None and isinstance(self.unknown_contrast_bolus_administration_route_sequence_codes_dict, dict)

        key = (coding_scheme_designator, code_value, code_meaning)
        if key in self.unknown_contrast_bolus_administration_route_sequence_codes_dict:
            self.unknown_contrast_bolus_administration_route_sequence_codes_dict[key] += 1
        else:
            self.unknown_contrast_bolus_administration_route_sequence_codes_dict[key] = 1


    #
    # Edwin 2026-10-28
    #
    def add_contrast_bolus_route_to_dict(self, route: str, routes_found: list[str]) -> None:

        # Checks
        assert is_valid_string(route)
        assert isinstance(routes_found, list) and all(is_valid_string(item) for item in routes_found)
        assert self.contrast_bolus_routes_dict is not None and isinstance(self.contrast_bolus_routes_dict, dict)

        key = (route, str(routes_found))
        if key in self.contrast_bolus_routes_dict:
            self.contrast_bolus_routes_dict[key] += 1
        else:
            self.contrast_bolus_routes_dict[key] = 1


    #
    # Edwin 2026-10-28
    #
    def add_unknown_contrast_bolus_route_to_dict(self, route: str) -> None:

        # Checks
        assert is_valid_string(route)
        assert self.unknown_contrast_bolus_routes_dict is not None and isinstance(self.unknown_contrast_bolus_routes_dict, dict)

        if route in self.unknown_contrast_bolus_routes_dict:
            self.unknown_contrast_bolus_routes_dict[route] += 1
        else:
            self.unknown_contrast_bolus_routes_dict[route] = 1

    #
    # Edwin 2026-10-28
    #
    def add_known_contrast_bolus_route_to_dict(self, route: str) -> None:

        # Checks
        assert is_valid_string(route)
        assert self.known_contrast_bolus_routes_dict is not None and isinstance(self.known_contrast_bolus_routes_dict, dict)

        if route in self.known_contrast_bolus_routes_dict:
            self.known_contrast_bolus_routes_dict[route] += 1
        else:
            self.known_contrast_bolus_routes_dict[route] = 1


    #
    # Edwin 2026-07-20
    #
    def increment_dicom_studies_processed_counter(self, value: int=1) -> None:
        """
        Increments the studies processed counter
        For statistics only
        """

        # Checks
        assert isinstance(value, int) and value>0

        # Increment number
        self.number_of_dicom_studies_processed += value
        self.total_number_of_dicom_studies_processed += value

    #
    # Edwin 2026-07-20
    #
    def increment_dicom_studies_skipped_counter(self, value: int=1) -> None:
        """
        Increments the studies skipped counter
        For statistics only
        """

        # Checks
        assert isinstance(value, int) and value>0

        # Increment number
        self.number_of_dicom_studies_skipped += value
        self.total_number_of_dicom_studies_skipped += value

    #
    # Edwin 2026-07-20
    #
    def increment_dicom_series_processed_counter(self, value: int=1) -> None:
        """
        Increments the series processed counter
        For statistics only
        """

        # Checks
        assert isinstance(value, int) and value>0

        # Increment number
        self.number_of_dicom_series_processed += value
        self.total_number_of_dicom_series_processed += value

    #
    # Edwin 2026-07-20
    #
    def increment_dicom_series_skipped_counter(self, value: int=1) -> None:
        """
        Increments the series skipped counter
        For statistics only
        """

        # Checks
        assert isinstance(value, int) and value>0

        # Increment number
        self.number_of_dicom_series_skipped += value
        self.total_number_of_dicom_series_skipped += value

    #
    # Edwin 2026-07-20
    #
    def increment_dicom_instances_processed_counter(self, value: int=1) -> None:
        """
        Increments the instances processed counter
        For statistics only
        """

        # Checks
        assert isinstance(value, int) and value>0

        # Increment number
        self.number_of_dicom_instances_processed += value
        self.total_number_of_dicom_instances_processed += value


    #
    # Edwin 2026-07-20
    #
    def increment_dicom_instances_skipped_counter(self, value: int=1) -> None:
        """
        Increments the instances skipped counter
        For statistics only
        """

        # Checks
        assert isinstance(value, int) and value>0

        # Increment number
        self.number_of_dicom_instances_skipped += value
        self.total_number_of_dicom_instances_skipped += value

    #
    # Edwin 2026-07-20
    #
    def increment_dicom_frames_processed_counter(self, value: int=1) -> None:
        """
        Increments the frames processed counter
        For statistics only
        """

        # Checks
        assert isinstance(value, int) and value>0

        # Increment number
        self.number_of_dicom_frames_processed += value
        self.total_number_of_dicom_frames_processed += value

    #
    # Edwin 2026-07-20
    # Not used
    def increment_sphn_imaging_frames_added_counter(self, value: int=1) -> None:
        """
        Increments the SPHN ImagingFrames added counter
        For statistics only
        """

        # Checks
        assert isinstance(value, int) and value>0

        # Increment number
        self.number_of_sphn_imaging_frames_stored += value
        self.total_number_of_sphn_imaging_frames_stored += value

    #
    # Edwin 2026-08-14
    #
    def increment_sphn_imaging_frames_added_to_sphn_imaging_series_counter(self, value: int=1) -> None:
        """
        Increments the SPHN ImagingFrames added to SPHN ImagingSeries counter
        For statistics only
        """

        # Checks
        assert isinstance(value, int) and value>0

        # Increment number
        self.number_of_sphn_imaging_frames_added_to_sphn_imaging_series += value

    #
    # Edwin 2026-08-15
    #
    def increment_sphn_imaging_series_added_to_sphn_imaging_procedure_counter(self, value: int=1) -> None:
        """
        Increments the SPHN ImagingSeries added to SPHN ImagingProcedure counter
        For statistics only
        """

        # Checks
        assert isinstance(value, int) and value>0

        # Increment number
        self.number_of_sphn_imaging_series_added_to_sphn_imaging_procedure += value


    #
    # Edwin 2026-08-04
    #
    def get_number_of_sphn_procedures_series_frames_stored(self) -> tuple[int,int,int]:
        """
        Returns the number of SPHN ImagingProcedures, ImagingSeries, and ImagingFrames stored.
        For statistics only
        """

        assert self.sphn_imaging_procedure_list is not None and isinstance(self.sphn_imaging_procedure_list, list)

        #n_procedures = len(self.sphn_imaging_procedure_list)
        #n_series = sum(len(proc.has_imaging_series_list) if proc.has_imaging_series_list is not None else 0 for proc in self.sphn_imaging_procedure_list)
        #n_frames = sum(len(series.has_imaging_frame_list) if series.has_imaging_frame_list is not None else 0 for proc in self.sphn_imaging_procedure_list for series in proc.has_imaging_series_list if proc.has_imaging_series_list is not None)
        #return n_procedures, n_series, n_frames

        n_procedures = len(self.sphn_imaging_procedure_list)
        n_series = 0
        n_frames = 0
        for proc in self.sphn_imaging_procedure_list:
            if proc.has_imaging_series_list is not None:
                n_series += len(proc.has_imaging_series_list)
                for series in proc.has_imaging_series_list:
                    if series.has_imaging_frame_list is not None:
                        n_frames += len(series.has_imaging_frame_list)

        return n_procedures, n_series, n_frames
