"""Shared fixtures for the dicom2sphn tests.

The SPHN RDF schema and the SPHN terminologies are not part of the repository. Their paths come from, in this order:
1. the environment variables DICOM2SPHN_SCHEMA, DICOM2SPHN_SDPI_SCHEMA, DICOM2SPHN_UCUM and DICOM2SPHN_SNOMED;
2. the configuration file given by DICOM2SPHN_CONFIG, else config.toml in the project folder:
   [SPHN] sphn_rdf_schema_file_path, [SDPI] sdpi_rdf_schema_file_path, and [SPHN.external_terminologies]
   ucum_file_path and snomed-ct-CH_file_path.
   A relative path is relative to the folder of the configuration file.
A test that needs a file that is not found is skipped.
"""
import logging
import os
import tomllib
from collections.abc import Callable
from datetime import UTC, datetime, tzinfo
from pathlib import Path

import pytest

from dicom2sphn.context import Context
from dicom2sphn.data_store import DataStore
from dicom2sphn.snomed_ct_terminology import SNOMEDCTTerminology
from dicom2sphn.sphn_concepts.sphn_code import SPHNCode
from dicom2sphn.sphn_concepts.sphn_data_provider import SPHNDataProvider
from dicom2sphn.sphn_concepts.sphn_imaging_procedure import SPHNImagingProcedure
from dicom2sphn.sphn_concepts.sphn_imaging_series import SPHNImagingSeries
from dicom2sphn.sphn_concepts.sphn_source_system import SPHNSourceSystem
from dicom2sphn.sphn_concepts.sphn_subject_pseudo_identifier import (
    SPHNSubjectPseudoIdentifier,
)
from dicom2sphn.sphn_schema_graph import SPHNSchemaGraph
from dicom2sphn.ucum_terminology import UCUMTerminology

PROJECT_DIR = Path(__file__).resolve().parent.parent

# The start of the contrast agent and radiopharmaceutical administration events when the DICOM data has no time
SERIES_START_DATETIME = datetime(2026, 1, 2, 10, 0, tzinfo=UTC)

# The counting dicts of the DataStore that the contrast agent readers update
CONTRAST_AGENT_COUNTING_DICTS = (
    "contrast_bolus_agent_dict", "known_contrast_bolus_ingredient_dict", "unknown_contrast_bolus_ingredient_dict",
    "known_contrast_bolus_agent_sequence_codes_dict", "unknown_contrast_bolus_agent_sequence_codes_dict",
    "known_contrast_bolus_administration_route_sequence_codes_dict", "unknown_contrast_bolus_administration_route_sequence_codes_dict",
    "known_contrast_bolus_routes_dict", "unknown_contrast_bolus_routes_dict", "contrast_bolus_routes_dict",
)


def _configured_path(environment_variable: str, section: tuple[str, ...], key: str) -> Path | None:
    """The path from the environment variable, else from the configuration file, or None"""
    value = os.environ.get(environment_variable)
    if value:
        return Path(value)
    config_file = Path(os.environ.get("DICOM2SPHN_CONFIG", PROJECT_DIR / "config.toml"))
    if not config_file.is_file():
        return None
    with config_file.open("rb") as f:
        settings = tomllib.load(f)   # Only the path settings are used: the credentials in the file are never shown
    for name in section:
        settings = settings.get(name, {})
    value = settings.get(key)
    if not value:
        return None
    path = Path(value)
    return path if path.is_absolute() else config_file.parent / path


def _existing_path_or_skip(environment_variable: str, section: tuple[str, ...], key: str, description: str) -> Path:
    path = _configured_path(environment_variable, section, key)
    if path is None or not path.is_file():
        pytest.skip(f"{description} not found: set {environment_variable} or the path in config.toml")
    return path


@pytest.fixture(scope="session")
def sphn_schema_path() -> Path:
    return _existing_path_or_skip("DICOM2SPHN_SCHEMA", ("SPHN",), "sphn_rdf_schema_file_path", "SPHN RDF schema")


@pytest.fixture(scope="session")
def sphn_schema(sphn_schema_path: Path) -> SPHNSchemaGraph:
    return SPHNSchemaGraph(sphn_schema_path)


@pytest.fixture(scope="session")
def sdpi_schema_path() -> Path:
    return _existing_path_or_skip("DICOM2SPHN_SDPI_SCHEMA", ("SDPI",), "sdpi_rdf_schema_file_path", "SDPI RDF schema")


@pytest.fixture(scope="session")
def sphn_sdpi_schema(sphn_schema_path: Path, sdpi_schema_path: Path) -> SPHNSchemaGraph:
    """The SPHN schema with the SDPI schema added: a graph of its own, the 'sphn_schema' fixture stays without SDPI"""
    schema = SPHNSchemaGraph(sphn_schema_path)
    schema.add_sdpi_schema(sdpi_schema_path)
    return schema


@pytest.fixture(scope="session")
def ucum_terminology() -> UCUMTerminology:
    path = _existing_path_or_skip("DICOM2SPHN_UCUM", ("SPHN", "external_terminologies"), "ucum_file_path", "SPHN UCUM terminology")
    return UCUMTerminology(path)


@pytest.fixture(scope="session")
def snomed_terminology() -> SNOMEDCTTerminology:
    path = _existing_path_or_skip("DICOM2SPHN_SNOMED", ("SPHN", "external_terminologies"), "snomed-ct-CH_file_path", "SNOMED CT terminology")
    return SNOMEDCTTerminology(path)


@pytest.fixture(scope="session")
def snomed_terminology_or_none() -> SNOMEDCTTerminology | None:
    """The SNOMED CT terminology if it is configured, else None (the code then works without it)"""
    path = _configured_path("DICOM2SPHN_SNOMED", ("SPHN", "external_terminologies"), "snomed-ct-CH_file_path")
    return SNOMEDCTTerminology(path) if path is not None and path.is_file() else None


@pytest.fixture
def make_context(request: pytest.FixtureRequest, sphn_schema: SPHNSchemaGraph) -> Callable[..., Context]:
    """A factory for a Context with a new DataStore, set up as for a study with one series and one instance.
    Arguments: ucum (bool, default True), snomed (SNOMEDCTTerminology or None), local_timezone (default UTC)."""

    def make(ucum: bool = True, snomed: SNOMEDCTTerminology | None = None, local_timezone: tzinfo = UTC) -> Context:
        store = DataStore.__new__(DataStore)   # Without __init__: no configuration, no DICOMweb connection
        store.sphn_schema = sphn_schema
        context = Context(logger=logging.getLogger("dicom2sphn.tests"), sphn_schema=sphn_schema, data_store=store,
                          local_timezone=local_timezone,
                          ucum=request.getfixturevalue("ucum_terminology") if ucum else None, snomed_ct=snomed)
        store.skipped_frame_type_dict = {}
        store.skipped_whole_slide_image_type_dict = {}
        store.skipped_study_patient_id_dict = {}
        store.sdpi_histology_slide_list = []
        store.sdpi_histology_slide_dict = {}
        store.sdpi_antibody_list = []
        store.sphn_sample_list = []
        store.sphn_sample_processing_list = []
        store.sphn_clinical_trial_study_dict = {}
        for name in CONTRAST_AGENT_COUNTING_DICTS:
            setattr(store, name, {})
        store.fallback_contrast_agent_datetime = None
        store.sphn_subject_pseudo_identifier = SPHNSubjectPseudoIdentifier.model_construct(
            sphn_schema=sphn_schema, id="patient", has_identifier="P1",
            has_data_provider=SPHNDataProvider.model_construct(
                sphn_schema=sphn_schema, id="dp", has_institution_code=SPHNCode.model_construct(sphn_schema=sphn_schema, id="c")))
        store.sphn_source_system = SPHNSourceSystem(sphn_schema=sphn_schema, has_name="test")
        store.reset_imaging_study_level()
        store.reset_imaging_series_level()   # Also clears sphn_imaging_series
        store.series_start_datetime = SERIES_START_DATETIME
        store.sphn_imaging_procedure = SPHNImagingProcedure.model_construct(
            sphn_schema=sphn_schema, has_body_site_list=None, has_imaging_series_list=None)
        store.sphn_imaging_series = SPHNImagingSeries.model_construct(
            sphn_schema=sphn_schema, has_description="SERIES", has_imaging_frame_list=None)
        store.reset_imaging_instance_level()
        store.number_of_frames_in_instance = 1
        return context

    return make


@pytest.fixture
def context(make_context: Callable[..., Context]) -> Context:
    """A Context with the UCUM terminology, without SNOMED CT, in UTC"""
    return make_context()


@pytest.fixture
def sdpi_context(make_context: Callable[..., Context], sphn_sdpi_schema: SPHNSchemaGraph) -> Context:
    """A Context whose schema graph has the SDPI schema, without SNOMED CT"""
    context = make_context()
    context.sphn_schema = sphn_sdpi_schema
    context.data_store.sphn_schema = sphn_sdpi_schema
    return context


@pytest.fixture
def sdpi_snomed_context(make_context: Callable[..., Context], sphn_sdpi_schema: SPHNSchemaGraph,
                        snomed_terminology: SNOMEDCTTerminology) -> Context:
    """A Context whose schema graph has the SDPI schema, with the SNOMED CT terminology"""
    context = make_context(snomed=snomed_terminology)
    context.sphn_schema = sphn_sdpi_schema
    context.data_store.sphn_schema = sphn_sdpi_schema
    return context
