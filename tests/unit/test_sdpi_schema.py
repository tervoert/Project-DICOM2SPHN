"""
Tests of loading the SDPI RDF schema (the pathology extension of SPHN) into the graph of the SPHN schema,
and of the optional [SDPI] sdpi_rdf_schema_file_path setting.
"""

import logging
from pathlib import Path

import pytest
from rdflib import RDFS

from dicom2sphn.context import Context
from dicom2sphn.import_config_settings import (
    ImportConfigSettingsError,
    read_sdpi_rdf_schema_file_path_settings,
)
from dicom2sphn.sphn_schema_graph import SDPI, SDPI_IND, SPHN, SPHNSchemaGraph

# ---------------------------------------------------------------------------------------------------------------------
# The schema graph
# ---------------------------------------------------------------------------------------------------------------------

def test_sdpi_namespaces():
    assert str(SDPI) == "https://biomedit.ch/rdf/sphn-schema/sdpi#"
    assert str(SDPI_IND) == "https://biomedit.ch/rdf/sphn-schema/sdpi/individual#"


def test_sphn_schema_alone_has_no_sdpi(sphn_schema):
    assert not sphn_schema.has_sdpi_schema()
    assert sphn_schema.get_sdpi_version() is None


def test_sdpi_schema_is_added(sphn_sdpi_schema):
    assert sphn_sdpi_schema.has_sdpi_schema()
    assert str(sphn_sdpi_schema.get_sdpi_version()).startswith("https://biomedit.ch/rdf/sphn-schema/sdpi/")
    # The SPHN version stays the version of the SPHN schema
    assert str(sphn_sdpi_schema.get_version()).startswith("https://biomedit.ch/rdf/sphn-schema/sphn/")
    # The SDPI classes are linked to their SPHN parents in the one graph (the private graph is read only in this test)
    assert (SDPI.WholeSlideImagingSeries, RDFS.subClassOf, SPHN.ImagingSeries) in sphn_sdpi_schema._graph
    assert (SDPI.WholeSlideImagingFrame, RDFS.subClassOf, SPHN.ImagingFrame) in sphn_sdpi_schema._graph


def test_prefixes_after_adding_sdpi(sphn_sdpi_schema):
    namespace_manager = sphn_sdpi_schema.namespace_manager()
    # The SPHN prefixes are kept, the SDPI file binds the empty prefix to 'sdpi#' but 'sdpi:' is used
    assert SPHN.hasCode.n3(namespace_manager) == "sphn:hasCode"
    assert SPHN.ImagingSeries.n3(namespace_manager) == "sphn:ImagingSeries"
    assert SDPI.WholeSlideImagingSeries.n3(namespace_manager) == "sdpi:WholeSlideImagingSeries"
    assert SDPI.hasOpticalPath.n3(namespace_manager) == "sdpi:hasOpticalPath"


def test_sphn_value_set_checks_still_work(sphn_sdpi_schema):
    assert sphn_sdpi_schema.is_sphn_sample_fixation_type_value_set_member("NeutralBufferedFormalin")
    assert not sphn_sdpi_schema.is_sphn_sample_fixation_type_value_set_member("Glass")


def test_sdpi_schema_can_be_added_only_once(sphn_sdpi_schema, sdpi_schema_path):
    with pytest.raises(RuntimeError):
        sphn_sdpi_schema.add_sdpi_schema(sdpi_schema_path)


SDPI_HEADER = """@prefix owl: <http://www.w3.org/2002/07/owl#> .
<https://biomedit.ch/rdf/sphn-schema/sdpi> a owl:Ontology {version}{imports} .
"""


@pytest.mark.parametrize("content", [
    "",                                                                                         # empty
    SDPI_HEADER.format(version="", imports="; owl:imports <https://biomedit.ch/rdf/sphn-schema/sphn/2027/1>"),  # no version
    SDPI_HEADER.format(version="; owl:versionIRI <https://biomedit.ch/rdf/sphn-schema/sdpi/2027/2>",
                       imports="; owl:imports <https://biomedit.ch/rdf/sphn-schema/sphn/2020/1>"),  # other SPHN version
])
def test_invalid_sdpi_schema_is_refused(sphn_schema: SPHNSchemaGraph, tmp_path: Path, content: str):
    # The checks run before the triples are merged, so the shared SPHN schema is not changed
    path = tmp_path / "sdpi.ttl"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(ValueError):
        sphn_schema.add_sdpi_schema(path)
    assert not sphn_schema.has_sdpi_schema()


# ---------------------------------------------------------------------------------------------------------------------
# The configuration setting
# ---------------------------------------------------------------------------------------------------------------------

@pytest.fixture
def config_context():
    return Context(logger=logging.getLogger("dicom2sphn.tests"))


@pytest.mark.parametrize("settings", [{}, {"SDPI": {}}])
def test_sdpi_setting_is_optional(config_context, settings):
    assert read_sdpi_rdf_schema_file_path_settings(settings, config_context) is None


def test_sdpi_setting_gives_the_path(config_context):
    settings = {"SDPI": {"sdpi_rdf_schema_file_path": "C:/schemas/SDPI_dataset_2027_2_v01.ttl"}}
    assert read_sdpi_rdf_schema_file_path_settings(settings, config_context) == Path("C:/schemas/SDPI_dataset_2027_2_v01.ttl")


@pytest.mark.parametrize("settings", [
    {"SDPI": "SDPI_dataset_2027_2_v01.ttl"},           # not a section
    {"SDPI": {"sdpi_rdf_schema_file_path": ""}},
    {"SDPI": {"sdpi_rdf_schema_file_path": " SDPI.ttl"}},
    {"SDPI": {"sdpi_rdf_schema_file_path": 3}},
])
def test_invalid_sdpi_setting_is_refused(config_context, settings):
    with pytest.raises(ImportConfigSettingsError):
        read_sdpi_rdf_schema_file_path_settings(settings, config_context)
