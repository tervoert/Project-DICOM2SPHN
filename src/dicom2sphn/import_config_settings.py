"""
import_config_settings.py:
    Part of the example dicom2sphn package.
    It contains the functions for importing configuration settings.
"""
import tomllib
from datetime import UTC, datetime
from pathlib import Path
from time import time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydicom.uid import UID
from pynetdicom import sop_class
from pynetdicom.service_class import StorageServiceClass

from .api_users import DicomwebAPIUser, OrthancRestAPIUser
from .context import Context
from .data_store import DataStore
from .dicom_whole_slide_imaging_reader import (
    WSI_ALLOWED_IMAGE_TYPES,
    WSI_ALLOWED_VOLUME_PYRAMID_LEVELS,
    WSI_DEFAULT_INCLUDE_IMAGE_TYPES,
    WSI_DEFAULT_VOLUME_PYRAMID_LEVELS,
)
from .snomed_ct_terminology import SNOMEDCTTerminology
from .sphn_concepts.sphn_code import CodingSystemList, SPHNCode
from .sphn_concepts.sphn_data_provider import SPHNDataProvider
from .sphn_concepts.sphn_data_release import SPHNDataRelease
from .sphn_concepts.sphn_department import SPHNDepartment
from .sphn_concepts.sphn_healthcare_primary_information_system import (
    SPHNHealthcarePrimaryInformationSystem,
)
from .sphn_concepts.sphn_source_system import SPHNSourceSystem
from .sphn_schema_graph import SPHNSchemaGraph
from .tools import is_clean_string, is_valid_string
from .ucum_terminology import UCUMTerminology


#
# Edwin 2026-07-14
#
class ImportConfigSettingsError(Exception):
    """Custom exception for errors in the import_config_settings module."""


#
# Edwin 2026-07-15
#
def import_config_settings(config_file: Path, context: Context, indent: int=0) -> Context:
    """Import settings from a TOML configuration file and add them to the context."""

    # Checks
    assert isinstance(config_file,Path)
    assert isinstance(context,Context)
    assert isinstance(indent,int) and indent>=0

    # -----------------------------------------------------------------------------------------------------------------
    # Load settings from the configuration file
    # -----------------------------------------------------------------------------------------------------------------

    context.logger.info(" "*(indent+0) + "Trying to load settings from file.")

    settings = load_settings_from_configuration_file(config_file, context, indent=indent+2)

    context.logger.info(" "*(indent+0) + "Successfully loaded settings from file.")

    # -----------------------------------------------------------------------------------------------------------------
    # Process the SPHN settings
    # -----------------------------------------------------------------------------------------------------------------

    context.logger.info(" "*(indent+0) + "Trying to select the SPHN settings.")

    # SPHN Settings
    if "SPHN" not in settings:
        raise ImportConfigSettingsError("No 'SPHN' settings found.")

    sphn_settings = settings["SPHN"]

    if not isinstance(sphn_settings, dict):
        raise ImportConfigSettingsError("The 'SPHN' settings have the wrong format.")

    context.logger.info(" "*(indent+0) + "Successfully selected the SPHN settings.")

    # -----------------------------------------------------------------------------------------------------------------
    # Process the SPHN settings: RDF Schema
    # -----------------------------------------------------------------------------------------------------------------

    context.logger.info(" "*(indent+0) + "Trying to process the SPHN RDF schema file path settings.")

    sphn_rdf_schema_file_path = read_sphn_rdf_schema_file_path_settings(sphn_settings, context, indent=indent+2)

    context.logger.info(" "*(indent+0) + "Successfully processed the SPHN RDF schema file path settings.")

    context.logger.info(" "*(indent+0) + f"Trying to load SPHN RDF schema file '{sphn_rdf_schema_file_path}'.")

    if not sphn_rdf_schema_file_path.is_file():
        raise ImportConfigSettingsError(f"The 'sphn_rdf_schema_file_path' setting points to a non-existing file: '{sphn_rdf_schema_file_path}'.")

    sphn_schema = SPHNSchemaGraph(sphn_rdf_schema_file_path)

    sphn_schema_version = sphn_schema.get_version()

    context.sphn_schema = sphn_schema

    context.logger.info(" "*(indent+0) + f"Successfully loaded the SPHN RDF schema file, version: '{sphn_schema_version!s}'.")

    # -----------------------------------------------------------------------------------------------------------------
    # Process the SDPI settings: RDF Schema (optional)
    # -----------------------------------------------------------------------------------------------------------------

    context.logger.info(" "*(indent+0) + "Trying to process the SDPI RDF schema file path settings.")

    sdpi_rdf_schema_file_path = read_sdpi_rdf_schema_file_path_settings(settings, context, indent=indent+2)

    context.logger.info(" "*(indent+0) + "Successfully processed the SDPI RDF schema file path settings.")

    if sdpi_rdf_schema_file_path is None:
        context.logger.info(" "*(indent+0) + "No SDPI RDF schema configured: whole-slide images give general SPHN ImagingSeries and ImagingFrames.")
    else:
        context.logger.info(" "*(indent+0) + f"Trying to load SDPI RDF schema file '{sdpi_rdf_schema_file_path}'.")

        if not sdpi_rdf_schema_file_path.is_file():
            raise ImportConfigSettingsError(f"The 'sdpi_rdf_schema_file_path' setting points to a non-existing file: '{sdpi_rdf_schema_file_path}'.")

        try:
            sphn_schema.add_sdpi_schema(sdpi_rdf_schema_file_path)
        except ValueError as e:
            raise ImportConfigSettingsError(f"The SDPI RDF schema file could not be used: {e}") from e

        context.logger.info(" "*(indent+0) + f"Successfully loaded the SDPI RDF schema file, version: '{sphn_schema.get_sdpi_version()!s}'.")

    # -----------------------------------------------------------------------------------------------------------------
    # Process the SPHN settings: External terminologies (SNOMED CT)
    # -----------------------------------------------------------------------------------------------------------------

    context.logger.info(" "*(indent+0) + "Trying to process the SNOMED CT file path settings.")

    snomed_ct_file_path = read_external_terminology_file_path_settings(sphn_settings, "snomed-ct-CH_file_path", context, indent=indent+2)

    context.logger.info(" "*(indent+0) + "Successfully processed the SNOMED CT file path settings.")

    if snomed_ct_file_path is None:
        context.snomed_ct = None
        context.logger.warning(" "*(indent+0) + "No SNOMED CT file configured: the SNOMED CT codes are not checked against the SNOMED CT hierarchy.")
    else:
        context.logger.info(" "*(indent+0) + f"Trying to load SNOMED CT file '{snomed_ct_file_path}'.")

        if not snomed_ct_file_path.is_file():
            raise ImportConfigSettingsError(f"The 'snomed-ct-CH_file_path' setting points to a non-existing file: '{snomed_ct_file_path}'.")

        context.snomed_ct = SNOMEDCTTerminology(snomed_ct_file_path)

        context.logger.info(" "*(indent+0) + f"Successfully loaded the SNOMED CT file, version: '{context.snomed_ct.get_version()}', "
                            f"{context.snomed_ct.get_number_of_concepts()} concepts.")

    # -----------------------------------------------------------------------------------------------------------------
    # Process the SPHN settings: External terminologies (UCUM)
    # -----------------------------------------------------------------------------------------------------------------

    context.logger.info(" "*(indent+0) + "Trying to process the UCUM file path settings.")

    ucum_file_path = read_external_terminology_file_path_settings(sphn_settings, "ucum_file_path", context, indent=indent+2)

    context.logger.info(" "*(indent+0) + "Successfully processed the UCUM file path settings.")

    if ucum_file_path is None:
        context.ucum = None
        context.logger.warning(" "*(indent+0) + "No UCUM file configured: the UCUM units are converted to SPHN UCUM identifiers without a check.")
    else:
        context.logger.info(" "*(indent+0) + f"Trying to load UCUM file '{ucum_file_path}'.")

        if not ucum_file_path.is_file():
            raise ImportConfigSettingsError(f"The 'ucum_file_path' setting points to a non-existing file: '{ucum_file_path}'.")

        context.ucum = UCUMTerminology(ucum_file_path)

        context.logger.info(" "*(indent+0) + f"Successfully loaded the UCUM file, {context.ucum.get_number_of_units()} units.")

    # -----------------------------------------------------------------------------------------------------------------
    # Process the SPHN settings: SPHN DataProvider
    # -----------------------------------------------------------------------------------------------------------------

    context.logger.info(" "*(indent+0) + "Trying to process the SPHN DataProvider settings.")

    sphn_data_provider = read_sphn_data_provider_settings(sphn_settings, context, indent=indent+2)

    context.logger.info(" "*(indent+0) + "Successfully processed the SPHN DataProvider settings.")

    # -----------------------------------------------------------------------------------------------------------------
    # Process the SPHN settings: SPHN SourceSystem
    # -----------------------------------------------------------------------------------------------------------------

    context.logger.info(" "*(indent+0) + "Trying to process the SPHN SourceSystem settings.")

    sphn_source_system = read_sphn_source_system_settings(sphn_settings, sphn_data_provider, context, indent=indent+2)

    context.logger.info(" "*(indent+0) + "Successfully processed the SPHN SourceSystem settings.")

    # -----------------------------------------------------------------------------------------------------------------
    # Process the SPHN settings: SPHN DataRelease
    # -----------------------------------------------------------------------------------------------------------------

    context.logger.info(" "*(indent+0) + "Trying to create the SPHN DataRelease concept.")

    # Timestamp: The time in seconds since the epoch. The epoch is: 1 January 1970 at 00:00:00 UTC.
    timestamp = time()
    # Convert to dateTime string
    extraction_datetime = datetime.fromtimestamp(timestamp, tz=UTC)
    # extraction_datetime_str = extraction_datetime.strftime("%Y-%m-%dT%H:%M:%S")
    # extraction_datetime_str = extraction_datetime.isoformat(timespec='milliseconds')

    context.logger.info(" "*(indent+2) + f"Using the extraction date/time: '{extraction_datetime.isoformat(timespec='milliseconds')}'.")

    # Get the SPHN Schema version, like: "https://biomedit.ch/rdf/sphn-schema/sphn/2026/1"
    sphn_schema_version = context.sphn_schema.get_version()

    sphn_data_release = SPHNDataRelease(
        has_data_provider=sphn_data_provider,
        conforms_to=sphn_schema_version,
        has_extraction_datetime=extraction_datetime,
        sphn_schema=context.sphn_schema)

    context.logger.info(" "*(indent+0) + "Successfully created the SPHN DataRelease concept.")

    # -----------------------------------------------------------------------------------------------------------------
    # Process the DICOM settings: Allowed SOP Classes
    # -----------------------------------------------------------------------------------------------------------------

    context.logger.info(" "*(indent+0) + "Trying to process the allowed SOP Classes settings.")

    sop_classes_specified = get_allowed_sop_classes_from_dicom_options_settings(settings, context, indent=indent+2)

    context.logger.info(" "*(indent+2) + f"Found {len(sop_classes_specified)} valid SOP class settings.")

    context.logger.info(" "*(indent+0) + "Successfully processed the allowed SOP Classes settings.")

    # -----------------------------------------------------------------------------------------------------------------
    # Process the DICOM settings: TimeZone and StudyDate and StudyTime for DICOM Studies without a date/time
    # -----------------------------------------------------------------------------------------------------------------

    context.logger.info(" "*(indent+0) + "Trying to process the local timezone setting.")

    context.local_timezone = get_local_timezone_from_dicom_options_settings(settings, context, indent=indent+2)

    context.logger.info(" "*(indent+2) + f"Using local timezone: '{context.local_timezone}' for DICOM dates and times without a TimezoneOffsetFromUTC.")

    context.logger.info(" "*(indent+0) + "Successfully processed the local timezone setting.")

    context.logger.info(" "*(indent+0) + "Trying to process the StudyDate and StudyTime settings for DICOM Studies without a date/time.")

    fallback_study_datetime = get_fallback_study_datetime_from_dicom_options_settings(settings, context, indent=indent+2)
    fallback_contrast_agent_datetime = get_fallback_contrast_agent_datetime_from_dicom_options_settings(settings, context, indent=indent+2)

    context.logger.info(" "*(indent+2) + f"Using StudyDateTime: '{fallback_study_datetime}' for DICOM Studies without a date/time.")
    context.logger.info(" "*(indent+2) + f"Using Contrast Agent Administration DateTime: '{fallback_contrast_agent_datetime}' for DICOM Studies without a date/time.")

    fallback_sample_collection_datetime = get_fallback_sample_collection_datetime_from_dicom_options_settings(settings, context, indent=indent+2)

    if fallback_sample_collection_datetime is None:
        context.logger.info(" "*(indent+2) + "No fallback sample collection DateTime: whole-slide samples without a collection date are not created.")
    else:
        context.logger.info(" "*(indent+2) + f"Using sample collection DateTime: '{fallback_sample_collection_datetime}' for whole-slide samples without a collection date.")

    context.logger.info(" "*(indent+0) + "Successfully processed the StudyDate and StudyTime settings.")

    # -----------------------------------------------------------------------------------------------------------------
    # Create the DataStore
    # -----------------------------------------------------------------------------------------------------------------

    context.logger.info(" "*(indent+0) + "Trying to create the DataStore.")

    data_store = DataStore(
        sphn_data_release=sphn_data_release,
        sphn_data_provider=sphn_data_provider,
        sphn_source_system=sphn_source_system,
        sphn_schema=context.sphn_schema,
        valid_sop_classes=sop_classes_specified,
        fallback_study_datetime=fallback_study_datetime,
        fallback_contrast_agent_datetime=fallback_contrast_agent_datetime,
        fallback_sample_collection_datetime=fallback_sample_collection_datetime
        )

    context.data_store = data_store

    context.logger.info(" "*(indent+0) + "Successfully created the DataStore.")

    # -----------------------------------------------------------------------------------------------------------------
    # Process the Orthanc REST API user settins
    # -----------------------------------------------------------------------------------------------------------------

    # context.logger.info(" "*(indent+0) + "Trying to process the Orthanc REST API user settings.")

    # orthanc_rest_api_user = get_orthanc_rest_api_user_from_settings(settings, context, indent=indent+2)
    # context.logger.info(" "*(indent+2) + "Orthanc REST API user settings found.")
    # context.orthanc_rest_api_user = orthanc_rest_api_user

    # context.logger.info(" "*(indent+0) + "Successfully processed the Orthanc REST API user settings.")

    # -----------------------------------------------------------------------------------------------------------------
    # Process the DICOMweb API user settings
    # -----------------------------------------------------------------------------------------------------------------

    context.logger.info(" "*(indent+0) + "Trying to process the DICOMweb API user settings.")

    dicomweb_api_user = get_dicomweb_api_user_from_settings(settings, context, indent=indent+2)

    context.dicomweb_api_user = dicomweb_api_user

    context.logger.info(" "*(indent+0) + "Successfully processed the DICOMweb API user settings.")

    # -----------------------------------------------------------------------------------------------------------------
    # Process the data processing settings
    # -----------------------------------------------------------------------------------------------------------------

    bool_map = {"true": True, "false": False}

    data_processing_settings = get_data_processing_options_from_settings(settings, context, indent=indent+2)

    result_1 = data_processing_settings.get("add_only_unique_sphn_imaging_procedures", None)
    result_2 = data_processing_settings.get("add_only_unique_sphn_imaging_series", None)
    result_3 = data_processing_settings.get("add_only_unique_sphn_imaging_frames", None)

    result_1_bool = result_1 if isinstance(result_1, bool) else None
    result_2_bool = result_2 if isinstance(result_2, bool) else None
    result_3_bool = result_3 if isinstance(result_3, bool) else None

    result_1_bool = bool_map.get(result_1.strip().lower()) if isinstance(result_1, str) else result_1_bool
    result_2_bool = bool_map.get(result_2.strip().lower()) if isinstance(result_2, str) else result_2_bool
    result_3_bool = bool_map.get(result_3.strip().lower()) if isinstance(result_3, str) else result_3_bool

    # The *_bool results are None if the setting is missing, has a wrong type, or is a string other than 'true'/'false'
    if result_1_bool is None:
        raise ImportConfigSettingsError(f"The setting 'add_only_unique_sphn_imaging_procedures' must be a boolean or string ('True'/'False'), got: '{result_1}'.")
    if result_2_bool is None:
        raise ImportConfigSettingsError(f"The setting 'add_only_unique_sphn_imaging_series' must be a boolean or string ('True'/'False'), got: '{result_2}'.")
    if result_3_bool is None:
        raise ImportConfigSettingsError(f"The setting 'add_only_unique_sphn_imaging_frames' must be a boolean or string ('True'/'False'), got: '{result_3}'.")

    assert isinstance(result_1_bool, bool)
    assert isinstance(result_2_bool, bool)
    assert isinstance(result_3_bool, bool)

    context.add_only_unique_sphn_imaging_procedures = result_1_bool
    context.add_only_unique_sphn_imaging_series = result_2_bool
    context.add_only_unique_sphn_imaging_frames = result_3_bool

    # Optional: guess the contrast agent phase from the Series Description when DICOM has no phase (default: false)
    result_4 = data_processing_settings.get("guess_contrast_agent_phase_from_series_description", False)
    result_4_bool = result_4 if isinstance(result_4, bool) else None
    result_4_bool = bool_map.get(result_4.strip().lower()) if isinstance(result_4, str) else result_4_bool
    if result_4_bool is None:
        raise ImportConfigSettingsError(f"The setting 'guess_contrast_agent_phase_from_series_description' must be a boolean or string ('True'/'False'), got: '{result_4}'.")
    context.guess_contrast_agent_phase_from_series_description = result_4_bool

    # Optional: guess the cardiac and respiratory synchronization from the text of the Series Description (0008,103E),
    # or else the Protocol Name (0018,1030) (default: false)
    result_5 = data_processing_settings.get("guess_synchronization_from_text", False)
    result_5_bool = result_5 if isinstance(result_5, bool) else None
    result_5_bool = bool_map.get(result_5.strip().lower()) if isinstance(result_5, str) else result_5_bool
    if result_5_bool is None:
        raise ImportConfigSettingsError(f"The setting 'guess_synchronization_from_text' must be a boolean or string ('True'/'False'), got: '{result_5}'.")
    context.guess_synchronization_from_text = result_5_bool

    # Optional: the SPHN ClinicalTrialStudy from the DICOM Clinical Trial Subject Module (default: false; Edwin 2026-12-23)
    context.add_clinical_trial_study = read_add_clinical_trial_study_setting(data_processing_settings, context, indent=indent+2)

    context.logger.info(" "*(indent+0) + "Successfully processed the data processing settings.")

    # -----------------------------------------------------------------------------------------------------------------
    # Process the optional whole-slide imaging settings (see docs/Whole-Slide-Imaging.md)
    # -----------------------------------------------------------------------------------------------------------------

    include_image_types, volume_pyramid_levels = read_whole_slide_imaging_settings(settings, context, indent=indent+2)
    context.wsi_include_image_types = include_image_types
    context.wsi_volume_pyramid_levels = volume_pyramid_levels

    context.logger.info(" "*(indent+0) + f"Whole-slide imaging: include_image_types = {include_image_types}, volume_pyramid_levels = '{volume_pyramid_levels}'.")

    # -----------------------------------------------------------------------------------------------------------------

    # Return the updated context
    return context


#
# Edwin 2026-07-13
#
def load_settings_from_configuration_file(config_file: Path, context: Context, indent: int=0) -> dict:
    """Load settings from a TOML configuration file and return them as a dictionary."""

    # Checks
    assert isinstance(config_file,Path)
    assert isinstance(context,Context)
    assert isinstance(indent,int) and indent>=0

    context.logger.info(" "*(indent+0) + f"Trying to load settings from configuration file '{config_file}'.")

    try:
        with open(config_file, "rb") as f:
            settings = tomllib.load(f)
            context.logger.info(" "*(indent+0) + f"Successfully loaded settings from configuration file '{config_file}'.")
    except (OSError, FileNotFoundError, ValueError) as e:
        raise ImportConfigSettingsError(f"Error reading configuration file '{config_file}': '{e}'") from e

    if not isinstance(settings, dict):
        raise ImportConfigSettingsError(f"The settings loaded from configuration file '{config_file}' have the wrong format.")

    return settings


#
# Edwin 2026-07-06
#
def read_sphn_rdf_schema_file_path_settings(sphn_settings: dict, context: Context, indent: int=0) -> Path:
    """
    Reads the SPHN RDF schema settings from the configuration settings and returns the path to the SPHN RDF schema file.
    Input: settings in dictionary format
    Output: Path object
    """

    # Checks
    assert isinstance(sphn_settings, dict)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    if "sphn_rdf_schema_file_path" not in sphn_settings:
        raise ImportConfigSettingsError("The 'SPHN' settings are missing the 'sphn_rdf_schema_file_path' field.")

    sphn_rdf_schema_file_path_str = sphn_settings["sphn_rdf_schema_file_path"]

    if not is_valid_string(sphn_rdf_schema_file_path_str):
        raise ImportConfigSettingsError("The 'sphn_rdf_schema_file_path' setting has an invalid string value.")

    assert isinstance(sphn_rdf_schema_file_path_str, str)

    sphn_rdf_schema_file_path = Path(sphn_rdf_schema_file_path_str)

    return sphn_rdf_schema_file_path


#
# Edwin 2026-12-10
#
def read_external_terminology_file_path_settings(sphn_settings: dict, setting_name: str, context: Context, indent: int=0) -> Path|None:
    """
    Reads a terminology file path from the [SPHN.external_terminologies] settings (e.g. 'snomed-ct-CH_file_path' or 'ucum_file_path')
    and returns the path to the terminology file, or None if not configured (the settings are optional).
    Input: SPHN settings in dictionary format, the name of the setting
    Output: Path object or None
    """

    # Checks
    assert isinstance(sphn_settings, dict)
    assert is_valid_string(setting_name)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    if "external_terminologies" not in sphn_settings:
        context.logger.info(" "*(indent+0) + "The 'SPHN' settings have no 'external_terminologies' settings.")
        return None

    external_terminologies_settings = sphn_settings["external_terminologies"]

    if not isinstance(external_terminologies_settings, dict):
        raise ImportConfigSettingsError("The 'SPHN.external_terminologies' settings have the wrong format.")

    if setting_name not in external_terminologies_settings:
        context.logger.info(" "*(indent+0) + f"The 'SPHN.external_terminologies' settings have no '{setting_name}' field.")
        return None

    file_path_str = external_terminologies_settings[setting_name]

    if not is_valid_string(file_path_str):
        raise ImportConfigSettingsError(f"The '{setting_name}' setting has an invalid string value.")

    assert isinstance(file_path_str, str)

    return Path(file_path_str)


#
# Edwin 2026-07-06
#
def read_sphn_data_provider_settings(sphn_settings:dict, context: Context, indent: int=0) -> SPHNDataProvider:
    """
    Reads the SPHN DataProvider settings from the configuration settings
    Input: SPHN settings in dictionary format
    Output: SPHN DataProvider object
    """

    # Checks
    assert isinstance(sphn_settings,dict)
    assert isinstance(context,Context)
    assert isinstance(indent,int) and indent>=0
    assert context.sphn_schema is not None

    if "data_provider" not in sphn_settings:
        raise ImportConfigSettingsError("The 'SPHN' settings are missing the 'data_provider' field.")

    data_provider_settings = sphn_settings["data_provider"]

    if not isinstance(data_provider_settings, dict):
        raise ImportConfigSettingsError("The 'SPHN data_provider' settings have the wrong format.")

    ## Institution Code (SPHNCode) is mandatory for SPHN DataProvider

    if "institution_code" not in data_provider_settings:
        raise ImportConfigSettingsError("The 'SPHN data_provider' settings are missing the 'institution_code' settings.")

    institution_code_settings = data_provider_settings["institution_code"]

    if not isinstance(institution_code_settings, dict):
        raise ImportConfigSettingsError("The 'SPHN data_provider institution_code' settings have the wrong format.")

    sphn_code = read_sphn_code_settings(institution_code_settings, context, indent=indent+2)

    # SPHN DataProvider Category Value Set Member is optional for SPHN DataProvider

    data_provider_category = data_provider_settings.get("category", None)

    if data_provider_category is not None:
        if not is_clean_string(data_provider_category):
            raise ImportConfigSettingsError("The 'SPHN data_provider category' setting has an invalid string value.")

        assert isinstance(data_provider_category, str)

        if not context.sphn_schema.is_sphn_data_provider_category_value_set_member(data_provider_category):
            raise ImportConfigSettingsError("The 'SPHN data_provider category' setting is not a SPHN DataProvider category value set member.")

    assert data_provider_category is None or isinstance(data_provider_category, str)

    # Optional SPHN Department

    if "department" in data_provider_settings:

        sphn_department_settings = data_provider_settings["department"]

        if not isinstance(sphn_department_settings, dict):
            raise ImportConfigSettingsError("The 'SPHN data_provider department' settings have the wrong format.")

        sphn_department = read_sphn_data_provider_department_settings(sphn_department_settings, context, indent=indent+2)
    else:
        sphn_department = None

    # Create the SPHNDataProvider object
    sphn_data_provider = SPHNDataProvider(
        has_institution_code=sphn_code,
        has_department=sphn_department,
        has_category=data_provider_category,
        sphn_schema=context.sphn_schema)

    return sphn_data_provider


#
# Edwin 2026-07-13
#
def read_sphn_code_settings(code_settings:dict, context: Context, indent: int=0) -> SPHNCode:
    """
    Reads the SPHN Code settings from the configuration settings
    Input: code_settings in dictionary format
    Output: SPHNCode object
    """

    # Checks
    assert isinstance(code_settings,dict)
    assert isinstance(context,Context)
    assert isinstance(indent,int) and indent>=0
    assert context.sphn_schema is not None

    if "coding_system_and_version" not in code_settings:
        raise ImportConfigSettingsError("The 'code' settings are missing the 'coding_system_and_version' field.")

    coding_system = code_settings["coding_system_and_version"]

    if not is_valid_string(coding_system):
        raise ImportConfigSettingsError("The 'coding_system_and_version' setting has an invalid string value.")

    assert isinstance(coding_system, str)

    if coding_system not in CodingSystemList:
        raise ImportConfigSettingsError(f"The 'coding_system_and_version' setting has an unsupported coding system: {coding_system}")

    if "identifier" not in code_settings:
        raise ImportConfigSettingsError("The 'code' settings are missing the 'identifier' field.")

    identifier = code_settings["identifier"]

    if not is_valid_string(identifier):
        raise ImportConfigSettingsError("The 'identifier' setting has an invalid string value.")

    assert isinstance(identifier, str)

    name = code_settings.get("name")

    if name is not None and not is_valid_string(name):
        raise ImportConfigSettingsError("The 'name' setting has an invalid string value.")

    assert name is None or isinstance(name, str)

    # Create the SPHNCode object for UID
    sphn_code = SPHNCode(
        has_coding_system_and_version = coding_system,
        has_identifier = identifier,
        has_name = name,
        sphn_schema = context.sphn_schema)

    return sphn_code


#
# Edwin 2026-07-13
#
def read_sphn_data_provider_department_settings(department_settings:dict, context: Context, indent: int=0) -> SPHNDepartment:
    """
    Reads the SPHN DataProvider Department settings from the configuration settings
    Input: department_settings in dictionary format
    Output: SPHNDepartment object
    """

    # Checks
    assert isinstance(department_settings,dict)
    assert isinstance(context,Context)
    assert isinstance(indent,int) and indent>=0
    assert context.sphn_schema is not None

    # SPHN DataProvider Department Name is mandatory

    if "name" not in department_settings:
        raise ImportConfigSettingsError("The 'SPHN data_provider department' settings are missing the 'name' field.")

    name = department_settings["name"]

    if not is_valid_string(name):
        raise ImportConfigSettingsError("The 'SPHN data_provider department name' setting has an invalid string value.")

    assert isinstance(name, str)

    # Create the SPHNDepartment object
    sphn_department = SPHNDepartment(
        has_name = name,
        sphn_schema = context.sphn_schema)

    return sphn_department

#
# Edwin 2026-07-14
#
def read_sphn_source_system_settings(sphn_settings:dict, sphn_data_provider: SPHNDataProvider, context: Context, indent: int=0) -> SPHNSourceSystem:
    """
    Reads the SPHN SourceSystem settings from the configuration settings
    Input: SPHN settings in dictionary format, and the SPHN DataProvider (sphn:hasDataProvider of the SourceSystem)
    Output: SPHNSourceSystem object
    """

    # Checks
    assert isinstance(sphn_settings,dict)
    assert isinstance(sphn_data_provider, SPHNDataProvider)
    assert isinstance(context,Context)
    assert isinstance(indent,int) and indent>=0
    assert context.sphn_schema is not None

    if "source_system" not in sphn_settings:
        raise ImportConfigSettingsError("The 'SPHN' settings are missing the 'source_system' field.")

    source_system_settings = sphn_settings["source_system"]

    if not isinstance(source_system_settings, dict):
        raise ImportConfigSettingsError("The 'SPHN source_system' settings have the wrong format.")

    # SPHM Source System Name is optional

    name = source_system_settings.get("name", None)

    if name is not None and not is_valid_string(name):
        raise ImportConfigSettingsError("The 'SPHN source_system name' setting has an invalid string value.")

    assert name is None or isinstance(name, str)

    # SPHN Source System Purpose Value Set Member is optional for SPHN SourceSystem

    source_system_purpose = source_system_settings.get("purpose", None)

    if source_system_purpose is not None:
        if not is_clean_string(source_system_purpose):
            raise ImportConfigSettingsError("The 'SPHN source_system purpose' setting has an invalid string value.")

        assert isinstance(source_system_purpose, str)

        if not context.sphn_schema.is_sphn_source_system_purpose_value_set_member(source_system_purpose):
            raise ImportConfigSettingsError("The 'SPHN source_system purpose' setting is not a SPHN SourceSystem purpose value set member.")

    assert source_system_purpose is None or isinstance(source_system_purpose, str)

    # SPHN Source System Category Value Set Member is optional for SPHN SourceSystem

    source_system_category = source_system_settings.get("category", None)

    if source_system_category is not None:
        if not is_clean_string(source_system_category):
            raise ImportConfigSettingsError("The 'SPHN source_system category' setting has an invalid string value.")

        assert isinstance(source_system_category, str)

        if not context.sphn_schema.is_sphn_source_system_category_value_set_member(source_system_category):
            raise ImportConfigSettingsError("The 'SPHN source_system category' setting is not a SPHN SourceSystem category value set member.")

    assert source_system_category is None or isinstance(source_system_category, str)

    # SPHN Source System Primary System is optional for SPHN SourceSystem

    source_system_primary_system = read_sphn_source_system_primary_system_settings(source_system_settings, context, indent=indent+2)

    # Create the SPHNSourceSystem object
    sphn_source_system = SPHNSourceSystem(
        has_name = name,
        has_purpose = source_system_purpose,
        has_category = source_system_category,
        has_primary_system = source_system_primary_system,
        has_data_provider = sphn_data_provider,
        sphn_schema = context.sphn_schema)

    return sphn_source_system


#
# Edwin 2026-12-22
#
def read_sdpi_rdf_schema_file_path_settings(settings: dict, context: Context, indent: int=0) -> Path|None:
    """
    Reads the optional SDPI RDF schema file path from the configuration settings:
        [SDPI]
        sdpi_rdf_schema_file_path = "SDPI_dataset_2027_2_v01.ttl"
    Input: all settings in dictionary format
    Output: the path, or None when the [SDPI] section or the key is not given
    """

    # Checks
    assert isinstance(settings,dict)
    assert isinstance(context,Context)
    assert isinstance(indent,int) and indent>=0

    if "SDPI" not in settings:
        return None

    sdpi_settings = settings["SDPI"]

    if not isinstance(sdpi_settings, dict):
        raise ImportConfigSettingsError("The 'SDPI' settings have the wrong format.")

    if "sdpi_rdf_schema_file_path" not in sdpi_settings:
        return None

    sdpi_rdf_schema_file_path_str = sdpi_settings["sdpi_rdf_schema_file_path"]

    if not is_valid_string(sdpi_rdf_schema_file_path_str):
        raise ImportConfigSettingsError("The 'sdpi_rdf_schema_file_path' setting has an invalid string value.")

    assert isinstance(sdpi_rdf_schema_file_path_str, str)

    return Path(sdpi_rdf_schema_file_path_str)


#
# Edwin 2026-07-14
#
def read_sphn_source_system_primary_system_settings(source_system_settings:dict, context: Context, indent: int=0) -> SPHNHealthcarePrimaryInformationSystem:
    """
    Reads the SPHN SourceSystem Primary System settings from the configuration settings
    Input: source_system_settings in dictionary format
    Output: SPHNHealthcarePrimaryInformationSystem object
    """

    # Checks
    assert isinstance(source_system_settings,dict)
    assert isinstance(context,Context)
    assert isinstance(indent,int) and indent>=0
    assert context.sphn_schema is not None

    if "healthcare_primary_information_system" not in source_system_settings:
        raise ImportConfigSettingsError("The 'SPHN source_system' settings are missing the 'healthcare_primary_information_system' field.")

    primary_system_settings = source_system_settings["healthcare_primary_information_system"]

    if not isinstance(primary_system_settings, dict):
        raise ImportConfigSettingsError("The 'SPHN source_system healthcare_primary_information_system' settings have the wrong format.")

    # SPHN Healthcare Primary Information System Name is optional

    name = primary_system_settings.get("name", None)

    if name is not None and not is_valid_string(name):
        raise ImportConfigSettingsError("The 'SPHN source_system healthcare_primary_information_system name' setting has an invalid string value.")

    assert name is None or isinstance(name, str)

    # SPHN Healthcare Primary Information System Code (SPHNCode) is optional for SPHN Healthcare Primary Information System

    code_settings = primary_system_settings.get("code", None)

    if code_settings is not None:
        if not isinstance(code_settings, dict):
            raise ImportConfigSettingsError("The 'SPHN source_system healthcare_primary_information_system code' settings have the wrong format.")

        sphn_code = read_sphn_code_settings(code_settings, context, indent=indent+2)
    else:
        sphn_code = None

    # Create the SPHNHealthcarePrimaryInformationSystem object
    sphn_primary_system = SPHNHealthcarePrimaryInformationSystem(
        has_name = name,
        has_code = sphn_code,
        sphn_schema = context.sphn_schema)

    return sphn_primary_system


#
# Edwin 2026-07-06
#
def get_orthanc_rest_api_user_from_settings(settings:dict, context: Context, indent: int=0) -> OrthancRestAPIUser:
    """Get the Orthanc REST API user settings from the configuration settings and return them as an OrthancRestAPIUser object."""

    # Checks
    assert isinstance(settings,dict)
    assert isinstance(context,Context)
    assert isinstance(indent,int) and indent>=0

    if "orthanc_rest_api_user" not in settings:
        raise ImportConfigSettingsError("No 'orthanc_rest_api_user' settings found.")

    orthanc_rest_api_user_settings = settings["orthanc_rest_api_user"]

    if not isinstance(orthanc_rest_api_user_settings, dict):
        raise ImportConfigSettingsError("The 'orthanc_rest_api_user' settings have the wrong format.")

    if "username" not in orthanc_rest_api_user_settings:
        raise ImportConfigSettingsError("Orthanc REST API user settings is missing the 'username' field.")

    if not is_valid_string(orthanc_rest_api_user_settings["username"]):
        raise ImportConfigSettingsError("Orthanc REST API user settings has an invalid 'username' string value.")

    if "password" not in orthanc_rest_api_user_settings:
        raise ImportConfigSettingsError("Orthanc REST API user settings is missing the 'password' field.")

    if not is_valid_string(orthanc_rest_api_user_settings["password"]):
        raise ImportConfigSettingsError("Orthanc REST API user settings has an invalid 'password' string value.")

    if "base_url" not in orthanc_rest_api_user_settings:
        raise ImportConfigSettingsError("Orthanc REST API user settings is missing the 'base_url' field.")

    if not is_valid_string(orthanc_rest_api_user_settings["base_url"]):
        raise ImportConfigSettingsError("Orthanc REST API user settings has an invalid 'base_url' string value.")

    orthanc_rest_api_user = OrthancRestAPIUser(
        base_url=orthanc_rest_api_user_settings["base_url"],
        username=orthanc_rest_api_user_settings["username"],
        password=orthanc_rest_api_user_settings["password"])

    return orthanc_rest_api_user


#
# Edwin 2026-07-14
#
def get_dicomweb_api_user_from_settings(settings:dict, context: Context, indent: int=0) -> DicomwebAPIUser:
    """Get the DICOMweb API user settings from the configuration settings and return them as an DicomwebAPIUser object."""

    # Checks
    assert isinstance(settings,dict)
    assert isinstance(context,Context)
    assert isinstance(indent,int) and indent>=0

    if "dicomweb_api_user" not in settings:
        raise ImportConfigSettingsError("No 'dicomweb_api_user' settings found.")

    dicomweb_api_user_settings = settings["dicomweb_api_user"]

    if not isinstance(dicomweb_api_user_settings, dict):
        raise ImportConfigSettingsError("The 'dicomweb_api_user' settings have the wrong format.")

    if "username" not in dicomweb_api_user_settings:
        raise ImportConfigSettingsError("DICOMweb API user settings is missing the 'username' field.")

    if not is_valid_string(dicomweb_api_user_settings["username"]):
        raise ImportConfigSettingsError("DICOMweb API user settings has an invalid 'username' string value.")

    if "password" not in dicomweb_api_user_settings:
        raise ImportConfigSettingsError("DICOMweb API user settings is missing the 'password' field.")

    if not is_valid_string(dicomweb_api_user_settings["password"]):
        raise ImportConfigSettingsError("DICOMweb API user settings has an invalid 'password' string value.")

    if "base_url" not in dicomweb_api_user_settings:
        raise ImportConfigSettingsError("DICOMweb API user settings is missing the 'base_url' field.")

    if not is_valid_string(dicomweb_api_user_settings["base_url"]):
        raise ImportConfigSettingsError("DICOMweb API user settings has an invalid 'base_url' string value.")

    if "timeout_seconds" not in dicomweb_api_user_settings:
        raise ImportConfigSettingsError("DICOMweb API user settings is missing the 'timeout_seconds' field.")

    if not isinstance(dicomweb_api_user_settings["timeout_seconds"], (int, float)) or dicomweb_api_user_settings["timeout_seconds"] < 20:
        raise ImportConfigSettingsError("DICOMweb API user settings has an invalid 'timeout_seconds' value. It must be a number greater than or equal to 20.")

    try:
        timeout_seconds = float(dicomweb_api_user_settings["timeout_seconds"])
    except ValueError:
        raise ImportConfigSettingsError("DICOMweb API user settings has an invalid 'timeout_seconds' value. It must be a number greater than or equal to 20.") from None

    dicomweb_api_user = DicomwebAPIUser(
        base_url=dicomweb_api_user_settings["base_url"],
        username=dicomweb_api_user_settings["username"],
        password=dicomweb_api_user_settings["password"],
        timeout_seconds=timeout_seconds)

    return dicomweb_api_user


def get_data_processing_options_from_settings(settings:dict, context: Context, indent: int=0) -> dict:
    """Get the data processing options that are specified in the 'data_processing' section of the configuration settings and return them as a dictionary."""

    # Checks
    assert isinstance(settings,dict)
    assert isinstance(context,Context)
    assert isinstance(indent,int) and indent>=0

    if "data_processing" not in settings:
        raise ImportConfigSettingsError("No 'data_processing' settings found in the configuration settings.")

    data_processing_settings = settings["data_processing"]

    if not isinstance(data_processing_settings, dict):
        raise ImportConfigSettingsError("The 'data_processing' settings have the wrong format.")

    return data_processing_settings


#
# Edwin 2026-12-22
#
def read_whole_slide_imaging_settings(settings: dict, context: Context, indent: int=0) -> tuple[list[str], str]:
    """
    Reads the optional whole-slide imaging settings from the configuration settings:
        [whole_slide_imaging]
        include_image_types = ["VOLUME"]
        volume_pyramid_levels = "base"
    Input: all settings in dictionary format
    Output: the image types to include (Image Type value 3, upper case) and the pyramid levels ("base" or "all").
    A missing section or key gives the default. An unknown value raises an ImportConfigSettingsError.
    """

    # Checks
    assert isinstance(settings,dict)
    assert isinstance(context,Context)
    assert isinstance(indent,int) and indent>=0

    include_image_types = list(WSI_DEFAULT_INCLUDE_IMAGE_TYPES)
    volume_pyramid_levels = WSI_DEFAULT_VOLUME_PYRAMID_LEVELS

    if "whole_slide_imaging" not in settings:
        return include_image_types, volume_pyramid_levels

    wsi_settings = settings["whole_slide_imaging"]

    if not isinstance(wsi_settings, dict):
        raise ImportConfigSettingsError("The 'whole_slide_imaging' settings have the wrong format.")

    if "include_image_types" in wsi_settings:
        values = wsi_settings["include_image_types"]
        if not isinstance(values, list) or len(values) == 0:
            raise ImportConfigSettingsError(f"The setting 'include_image_types' must be a non-empty list of strings, got: '{values}'.")
        include_image_types = []
        for value in values:
            if not is_valid_string(value):
                raise ImportConfigSettingsError(f"The setting 'include_image_types' has an invalid value: '{value}'.")
            value_upper = value.strip().upper()
            if value_upper not in WSI_ALLOWED_IMAGE_TYPES:
                raise ImportConfigSettingsError(f"The setting 'include_image_types' has an unknown value: '{value}'. Allowed: {', '.join(WSI_ALLOWED_IMAGE_TYPES)}.")
            if value_upper not in include_image_types:
                include_image_types.append(value_upper)

    if "volume_pyramid_levels" in wsi_settings:
        value = wsi_settings["volume_pyramid_levels"]
        if not is_valid_string(value) or value.strip().lower() not in WSI_ALLOWED_VOLUME_PYRAMID_LEVELS:
            raise ImportConfigSettingsError(f"The setting 'volume_pyramid_levels' must be one of {', '.join(WSI_ALLOWED_VOLUME_PYRAMID_LEVELS)}, got: '{value}'.")
        volume_pyramid_levels = value.strip().lower()

    return include_image_types, volume_pyramid_levels


#
# Edwin 2026-07-06
#
def get_allowed_sop_classes_from_dicom_options_settings(settings:dict, context: Context, indent: int=0) -> dict[UID,str]:
    """Get the allowed SOP Classes that are specified in the 'dicom options' in the configuration settings and return them as a dictionary."""

    # Checks
    assert isinstance(settings,dict)
    assert isinstance(context,Context)
    assert isinstance(indent,int) and indent>=0

    if "dicom_options" not in settings:
        raise ImportConfigSettingsError("No 'dicom_options' settings found in the configuration settings.")

    dicom_options_settings = settings["dicom_options"]

    if not isinstance(dicom_options_settings, dict):
        raise ImportConfigSettingsError("The 'dicom_options' settings have the wrong format.")

    if "allowed_sop_classes" not in dicom_options_settings:
        raise ImportConfigSettingsError("No 'allowed_sop_classes' found in the 'dicom_options' settings.")

    if not isinstance(dicom_options_settings["allowed_sop_classes"], list):
        raise ImportConfigSettingsError("The 'allowed_sop_classes' settings have the wrong format. Expected a list of dictionaries with 'UID' and 'Meaning' fields.")

    # Start with an empty dictionary to store the allowed SOP Classes
    allowed_sop_classes = {}

    for i, allowed_sop_class in enumerate(dicom_options_settings["allowed_sop_classes"]):

        if not isinstance(allowed_sop_class, dict):
            raise ImportConfigSettingsError(f"One of the SOP classes (index {i}) in 'allowed_sop_classes' has the wrong format. Expected a dictionary with 'UID' and 'Meaning' fields.")

        if "UID" not in allowed_sop_class or "Meaning" not in allowed_sop_class:
            raise ImportConfigSettingsError(f"One of the SOP classes (index {i}) in 'allowed_sop_classes' is missing the 'UID' or 'Meaning' field.")

        if not is_valid_string(allowed_sop_class["UID"]) or not is_valid_string(allowed_sop_class["Meaning"]):
            raise ImportConfigSettingsError(f"One of the SOP classes (index {i}) in 'allowed_sop_classes' has an invalid 'UID' or 'Meaning' string value.")

        uid = UID(allowed_sop_class["UID"])

        if not uid.is_valid:
            raise ImportConfigSettingsError(f"One of the SOP classes (index {i}) has an invalid SOP Class UID: '{allowed_sop_class['UID']}'.")

        # Check if the UID is a valid UID and corresponds to a Storage Service Class
        if sop_class.uid_to_service_class(uid) != StorageServiceClass:
            raise ImportConfigSettingsError(f"One of the SOP classes (index {i}) has a valid UID format: '{allowed_sop_class['UID']}', but it is not a Storage Service Class UID.")

        allowed_sop_classes[uid] = allowed_sop_class["Meaning"]

    if len(allowed_sop_classes) == 0:
        raise ImportConfigSettingsError("No SOP classes found in the 'allowed_sop_classes' settings.")

    return allowed_sop_classes


#
# Edwin 2026-08-07
#
def get_fallback_study_datetime_from_dicom_options_settings(settings:dict, context: Context, indent: int=0) -> datetime:
    """
    Get the Fallback StudyDate and StudyTime from the 'dicom_options'
    in the configuration settings and return them as a combined datetime.
    """

    # Checks
    assert isinstance(settings,dict)
    assert isinstance(context,Context)
    assert isinstance(indent,int) and indent>=0

    if "dicom_options" not in settings:
        raise ImportConfigSettingsError("No 'dicom_options' settings found in the configuration settings.")

    dicom_options_settings = settings["dicom_options"]

    if not isinstance(dicom_options_settings, dict):
        raise ImportConfigSettingsError("The 'dicom_options' settings have the wrong format.")

    if "fallback_study_date" not in dicom_options_settings:
        raise ImportConfigSettingsError("No 'fallback_study_date' found in the 'dicom_options' settings.")

    if "fallback_study_time" not in dicom_options_settings:
        raise ImportConfigSettingsError("No 'fallback_study_time' found in the 'dicom_options' settings.")

    fallback_study_date = dicom_options_settings["fallback_study_date"]
    fallback_study_time = dicom_options_settings["fallback_study_time"]

    if not isinstance(fallback_study_date, str):
        raise ImportConfigSettingsError("The 'fallback_study_date' must be a string in the 'dicom_options' settings.")

    if not isinstance(fallback_study_time, str):
        raise ImportConfigSettingsError("The 'fallback_study_time' must be a string in the 'dicom_options' settings.")

    # Validate the date and time formats
    try:
        result_date = datetime.strptime(fallback_study_date,"%Y-%m-%d").date()
    except ValueError as e:
        raise ImportConfigSettingsError(f"Failed to parse 'fallback_study_date' in the 'dicom_options' settings (expected format: 'YYYY-MM-DD'): {e}") from e

    try:
        result_time = datetime.strptime(fallback_study_time,"%H:%M:%S").time()
    except ValueError as e:
        raise ImportConfigSettingsError(f"Failed to parse 'fallback_study_time' in the 'dicom_options' settings (expected format: 'HH:MM:SS'): {e}") from e

    # Combine date and time
    # Note: UTC is used on purpose and not the local timezone, as this is a placeholder datetime. For dates before ~1894,
    # IANA timezones use the Local Mean Time with a seconds offset (e.g. +00:34:08 for Europe/Zurich), which is not a valid xsd:dateTime offset.
    result_datetime = datetime.combine(result_date, result_time, tzinfo=UTC)

    return result_datetime

#
# Edwin 2026-11-10
#
def get_local_timezone_from_dicom_options_settings(settings:dict, context: Context, indent: int=0) -> ZoneInfo:
    """
    Get the local timezone (IANA name, e.g. "Europe/Zurich") from the 'dicom_options' in the configuration settings.
    DICOM dates and times are local times, this timezone is used when a dataset has no TimezoneOffsetFromUTC tag.
    """

    # Checks
    assert isinstance(settings,dict)
    assert isinstance(context,Context)
    assert isinstance(indent,int) and indent>=0

    if "dicom_options" not in settings:
        raise ImportConfigSettingsError("No 'dicom_options' settings found in the configuration settings.")

    dicom_options_settings = settings["dicom_options"]

    if not isinstance(dicom_options_settings, dict):
        raise ImportConfigSettingsError("The 'dicom_options' settings have the wrong format.")

    if "local_timezone" not in dicom_options_settings:
        raise ImportConfigSettingsError("No 'local_timezone' found in the 'dicom_options' settings (e.g. local_timezone = \"Europe/Zurich\").")

    local_timezone = dicom_options_settings["local_timezone"]

    if not is_valid_string(local_timezone):
        raise ImportConfigSettingsError("The 'local_timezone' must be a non-empty string in the 'dicom_options' settings (e.g. \"Europe/Zurich\").")

    try:
        result_timezone = ZoneInfo(local_timezone)
    except (ZoneInfoNotFoundError, ValueError) as e:
        raise ImportConfigSettingsError(f"The 'local_timezone' '{local_timezone}' in the 'dicom_options' settings is not a known IANA timezone (e.g. \"Europe/Zurich\"): {e}") from e

    return result_timezone

#
# Edwin 2026-08-07
#
def get_fallback_contrast_agent_datetime_from_dicom_options_settings(settings:dict, context: Context, indent: int=0) -> datetime:
    """
    Get the Fallback Contrast Agent Administration Date and Time from the 'dicom_options'
    in the configuration settings and return them as a combined datetime.
    """

    # Checks
    assert isinstance(settings,dict)
    assert isinstance(context,Context)
    assert isinstance(indent,int) and indent>=0

    if "dicom_options" not in settings:
        raise ImportConfigSettingsError("No 'dicom_options' settings found in the configuration settings.")

    dicom_options_settings = settings["dicom_options"]

    if not isinstance(dicom_options_settings, dict):
        raise ImportConfigSettingsError("The 'dicom_options' settings have the wrong format.")

    if "fallback_contrast_agent_date" not in dicom_options_settings:
        raise ImportConfigSettingsError("No 'fallback_contrast_agent_date' found in the 'dicom_options' settings.")

    if "fallback_contrast_agent_time" not in dicom_options_settings:
        raise ImportConfigSettingsError("No 'fallback_contrast_agent_time' found in the 'dicom_options' settings.")

    fallback_contrast_agent_date = dicom_options_settings["fallback_contrast_agent_date"]
    fallback_contrast_agent_time = dicom_options_settings["fallback_contrast_agent_time"]

    if not isinstance(fallback_contrast_agent_date, str):
        raise ImportConfigSettingsError("The 'fallback_contrast_agent_date' must be a string in the 'dicom_options' settings.")

    if not isinstance(fallback_contrast_agent_time, str):
        raise ImportConfigSettingsError("The 'fallback_contrast_agent_time' must be a string in the 'dicom_options' settings.")

    # Validate the date and time formats
    try:
        result_date = datetime.strptime(fallback_contrast_agent_date,"%Y-%m-%d").date()
    except ValueError as e:
        raise ImportConfigSettingsError(f"Failed to parse 'fallback_contrast_agent_date' in the 'dicom_options' settings (expected format: 'YYYY-MM-DD'): {e}") from e

    try:
        result_time = datetime.strptime(fallback_contrast_agent_time,"%H:%M:%S").time()
    except ValueError as e:
        raise ImportConfigSettingsError(f"Failed to parse 'fallback_contrast_agent_time' in the 'dicom_options' settings (expected format: 'HH:MM:SS'): {e}") from e

    # Combine date and time
    # Note: UTC is used on purpose and not the local timezone, as this is a placeholder datetime. For dates before ~1894,
    # IANA timezones use the Local Mean Time with a seconds offset (e.g. +00:34:08 for Europe/Zurich), which is not a valid xsd:dateTime offset.
    result_datetime = datetime.combine(result_date, result_time, tzinfo=UTC)

    return result_datetime


#
# Edwin 2026-12-23
#
def get_fallback_sample_collection_datetime_from_dicom_options_settings(settings:dict, context: Context, indent: int=0) -> datetime|None:
    """
    Get the optional Fallback Sample Collection Date and Time from the 'dicom_options' in the configuration settings
    and return them as a combined datetime in UTC: the collection datetime of whole-slide samples without a collection
    date in DICOM. Neither key: None (no fallback). Only one of the two keys, or a wrong format: an ImportConfigSettingsError.
    """

    # Checks
    assert isinstance(settings,dict)
    assert isinstance(context,Context)
    assert isinstance(indent,int) and indent>=0

    if "dicom_options" not in settings:
        raise ImportConfigSettingsError("No 'dicom_options' settings found in the configuration settings.")

    dicom_options_settings = settings["dicom_options"]

    if not isinstance(dicom_options_settings, dict):
        raise ImportConfigSettingsError("The 'dicom_options' settings have the wrong format.")

    has_date = "fallback_sample_collection_date" in dicom_options_settings
    has_time = "fallback_sample_collection_time" in dicom_options_settings

    if not has_date and not has_time:
        return None

    for key, found in (("fallback_sample_collection_date", has_date), ("fallback_sample_collection_time", has_time)):
        if not found:
            raise ImportConfigSettingsError(f"No '{key}' found in the 'dicom_options' settings (set both"
                                            " 'fallback_sample_collection_date' and 'fallback_sample_collection_time', or neither).")

    fallback_sample_collection_date = dicom_options_settings["fallback_sample_collection_date"]
    fallback_sample_collection_time = dicom_options_settings["fallback_sample_collection_time"]

    if not isinstance(fallback_sample_collection_date, str):
        raise ImportConfigSettingsError("The 'fallback_sample_collection_date' must be a string in the 'dicom_options' settings.")

    if not isinstance(fallback_sample_collection_time, str):
        raise ImportConfigSettingsError("The 'fallback_sample_collection_time' must be a string in the 'dicom_options' settings.")

    # Validate the date and time formats
    try:
        result_date = datetime.strptime(fallback_sample_collection_date,"%Y-%m-%d").date()
    except ValueError as e:
        raise ImportConfigSettingsError(f"Failed to parse 'fallback_sample_collection_date' in the 'dicom_options' settings (expected format: 'YYYY-MM-DD'): {e}") from e

    try:
        result_time = datetime.strptime(fallback_sample_collection_time,"%H:%M:%S").time()
    except ValueError as e:
        raise ImportConfigSettingsError(f"Failed to parse 'fallback_sample_collection_time' in the 'dicom_options' settings (expected format: 'HH:MM:SS'): {e}") from e

    # Combine date and time in UTC, as for the other fallback datetimes (see get_fallback_contrast_agent_datetime_from_dicom_options_settings)
    return datetime.combine(result_date, result_time, tzinfo=UTC)


#
# Edwin 2026-12-23
#
def read_add_clinical_trial_study_setting(data_processing_settings: dict, context: Context, indent: int=0) -> bool:
    """
    Returns the optional setting 'add_clinical_trial_study' of the 'data_processing' settings (default: false): add an
    SPHN ClinicalTrialStudy from the DICOM Clinical Trial Subject Module (see docs/Clinical-Trial-Study.md).
    A value that is not a boolean or the string 'true' or 'false' gives an ImportConfigSettingsError.
    """
    assert isinstance(data_processing_settings, dict)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    value = data_processing_settings.get("add_clinical_trial_study", False)
    result = value if isinstance(value, bool) else None
    if isinstance(value, str):
        result = {"true": True, "false": False}.get(value.strip().lower())
    if result is None:
        raise ImportConfigSettingsError(f"The setting 'add_clinical_trial_study' must be a boolean or string ('True'/'False'), got: '{value}'.")
    context.logger.info(" "*(indent+0) + f"add_clinical_trial_study = {result}")
    return result
