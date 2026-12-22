"""
Tests of the SPHN Sample and SPHN SampleProcessing concepts: validation of the value sets, codes and identifiers,
content equality and the JSON output for the SPHN Connector.
"""

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from dicom2sphn.sphn_concepts.sphn_body_site import SPHNBodySite
from dicom2sphn.sphn_concepts.sphn_code import SPHNCode
from dicom2sphn.sphn_concepts.sphn_data_file import SPHNDataFile
from dicom2sphn.sphn_concepts.sphn_data_provider import SPHNDataProvider
from dicom2sphn.sphn_concepts.sphn_quality_control_metric import (
    SPHNQualityControlMetric,
)
from dicom2sphn.sphn_concepts.sphn_quantity import SPHNQuantity
from dicom2sphn.sphn_concepts.sphn_sample import SPHNSample
from dicom2sphn.sphn_concepts.sphn_sample_processing import SPHNSampleProcessing
from dicom2sphn.sphn_concepts.sphn_source_system import SPHNSourceSystem
from dicom2sphn.sphn_concepts.sphn_standard_operating_procedure import (
    SPHNStandardOperatingProcedure,
)
from dicom2sphn.sphn_concepts.sphn_subject_pseudo_identifier import (
    SPHNSubjectPseudoIdentifier,
)
from dicom2sphn.sphn_concepts.sphn_unit import SPHNUnit
from dicom2sphn.sphn_schema_graph import SPHN, SPHN_IND

COLLECTION = datetime(2026, 3, 4, 8, 30, tzinfo=UTC)


@pytest.fixture
def subject(sphn_schema):
    return SPHNSubjectPseudoIdentifier.model_construct(
        sphn_schema=sphn_schema, id="subject", has_identifier="P1",
        has_data_provider=SPHNDataProvider.model_construct(
            sphn_schema=sphn_schema, id="dp", has_institution_code=SPHNCode.model_construct(sphn_schema=sphn_schema, id="c")))


@pytest.fixture
def source_system(sphn_schema):
    return SPHNSourceSystem(sphn_schema=sphn_schema, has_name="test")


@pytest.fixture
def make_sample(sphn_schema, subject, source_system):
    def make(**kwargs):
        kwargs.setdefault("has_collection_datetime", COLLECTION)
        return SPHNSample(sphn_schema=sphn_schema, has_subject_pseudo_identifier=subject,
                          has_source_system_list=[source_system], **kwargs)
    return make


def snomed(sphn_schema, identifier, name=None):
    return SPHNCode(sphn_schema=sphn_schema, has_coding_system_and_version="SNOMED", has_identifier=identifier, has_name=name)


# ---------------------------------------------------------------------------------------------------------------------
# SPHN Sample
# ---------------------------------------------------------------------------------------------------------------------

def test_sample_value_sets(make_sample):
    sample = make_sample(has_fixation_type="NeutralBufferedFormalin", has_primary_container="PotassiumEDTA")
    assert sample.has_fixation_type == "NeutralBufferedFormalin"
    assert sample.has_primary_container == "PotassiumEDTA"


@pytest.mark.parametrize("field, value", [
    ("has_fixation_type", "PotassiumEDTA"),      # a primary container, not a fixation type
    ("has_primary_container", "SnapFreezing"),   # a fixation type, not a primary container
    ("has_fixation_type", "Formalin"),
    ("has_primary_container", "Neutral Buffered"),
])
def test_sample_rejects_wrong_value_set_member(make_sample, field, value):
    with pytest.raises(ValidationError):
        make_sample(**{field: value})


def test_sample_needs_collection_datetime(sphn_schema, subject, source_system):
    with pytest.raises(ValidationError):
        SPHNSample(sphn_schema=sphn_schema, has_subject_pseudo_identifier=subject, has_source_system_list=[source_system])


def test_sample_needs_a_source_system(sphn_schema, subject):
    with pytest.raises(ValidationError):
        SPHNSample(sphn_schema=sphn_schema, has_collection_datetime=COLLECTION, has_subject_pseudo_identifier=subject,
                   has_source_system_list=[])


@pytest.mark.parametrize("value", [[], ["not a uri"], ["no-scheme"], [" https://example.org/s/1"]])
def test_sample_rejects_invalid_shared_identifiers(make_sample, value):
    with pytest.raises(ValidationError):
        make_sample(has_shared_identifier_list=value)


@pytest.mark.parametrize("value", [[], [""], [" S-1"]])
def test_sample_rejects_invalid_identifiers(make_sample, value):
    with pytest.raises(ValidationError):
        make_sample(has_identifier_list=value)


def test_sample_material_type_code_must_be_snomed(sphn_schema, make_sample):
    ucum = SPHNCode(sphn_schema=sphn_schema, has_coding_system_and_version="UCUM", has_identifier="mL")
    with pytest.raises(ValidationError):
        make_sample(has_material_type_code_list=[ucum])
    with pytest.raises(ValidationError):
        make_sample(has_material_type_code_list=[])


def test_sample_equality_ignores_ids_and_order(sphn_schema, make_sample):
    a = make_sample(has_identifier_list=["S-1", "S-2"],
                    has_material_type_code_list=[snomed(sphn_schema, "119376003"), snomed(sphn_schema, "122555007")])
    b = make_sample(has_identifier_list=["S-2", "S-1"],
                    has_material_type_code_list=[snomed(sphn_schema, "122555007"), snomed(sphn_schema, "119376003")])
    assert a.id != b.id
    assert a == b
    assert a != make_sample(has_identifier_list=["S-1"])
    assert a != make_sample(has_identifier_list=["S-1", "S-2"], has_fixation_type="SnapFreezing",
                            has_material_type_code_list=[snomed(sphn_schema, "119376003"), snomed(sphn_schema, "122555007")])


def test_sample_json(sphn_schema, make_sample):
    body_site = SPHNBodySite(sphn_schema=sphn_schema, has_code=snomed(sphn_schema, "71854001", "Colon structure"))
    sample = make_sample(has_identifier_list=["S-1"],
                         has_shared_identifier_list=["https://example.org/sample/1"],
                         has_material_type_code_list=[snomed(sphn_schema, "119376003", "Tissue specimen")],
                         has_body_site=body_site,
                         has_fixation_type="NeutralBufferedFormalin",
                         has_primary_container="Glass")
    content = {}
    ref = sample.get_json_dict(content, write_target_concept=True)

    assert ref["id"] == sample.id
    assert str(ref["target_concept"]).endswith("#Sample")
    [item] = content["sphn:Sample"]
    assert item["id"] == sample.id
    assert item["sphn:hasCollectionDateTime"] == "2026-03-04T08:30:00.000+00:00"
    assert item["sphn:hasIdentifier"] == ["S-1"]
    assert item["sphn:hasSharedIdentifier"] == ["https://example.org/sample/1"]
    assert item["sphn:hasFixationType"] == {"iri": SPHN_IND + "NeutralBufferedFormalin"}
    assert item["sphn:hasPrimaryContainer"] == {"iri": SPHN_IND + "Glass"}
    assert item["sphn:hasMaterialTypeCode"][0]["iri"] == "http://snomed.info/id/119376003"
    assert "sphn:hasBodySite" in item
    assert len(item["sphn:hasSourceSystem"]) == 1

    # Written once, also when it is referenced again
    sample.get_json_dict(content)
    assert len(content["sphn:Sample"]) == 1


# ---------------------------------------------------------------------------------------------------------------------
# SPHN SampleProcessing
# ---------------------------------------------------------------------------------------------------------------------

def test_sample_processing_json_links_samples_and_predecessor(sphn_schema, make_sample, source_system, subject):
    tissue = make_sample(has_identifier_list=["S-1"])
    block = make_sample(has_identifier_list=["S-1-A"], has_fixation_type="NeutralBufferedFormalin")
    section = make_sample(has_identifier_list=["S-1-A-1"])

    embedding = SPHNSampleProcessing(sphn_schema=sphn_schema, has_source_system_list=[source_system],
                                     has_input_list=[tissue], has_output_list=[block],
                                     has_subject_pseudo_identifier_list=[subject])
    sectioning = SPHNSampleProcessing(sphn_schema=sphn_schema, has_source_system_list=[source_system],
                                      has_input_list=[block], has_output_list=[section],
                                      has_predecessor_list=[embedding],
                                      has_start_datetime=datetime(2026, 3, 5, 9, 0, tzinfo=UTC),
                                      has_code=snomed(sphn_schema, "1234567"))
    content = {}
    ref = sectioning.get_json_dict(content)

    processings = {item["id"]: item for item in content["sphn:SampleProcessing"]}
    assert set(processings) == {sectioning.id, embedding.id}
    item = processings[ref["id"]]
    # The samples and predecessors are written with their target concept (their class can be an SDPI subclass)
    assert item["sphn:hasInput"] == [{"id": block.id, "target_concept": SPHN.Sample}]
    assert item["sphn:hasOutput"] == [{"id": section.id, "target_concept": SPHN.Sample}]
    assert item["sphn:hasPredecessor"] == [{"id": embedding.id, "target_concept": SPHN.SampleProcessing}]
    assert item["sphn:hasStartDateTime"] == "2026-03-05T09:00:00.000+00:00"
    assert "sphn:hasCode" in item
    assert {sample["id"] for sample in content["sphn:Sample"]} == {tissue.id, block.id, section.id}


def test_sample_processing_cycle_does_not_recurse_forever(sphn_schema, source_system):
    first = SPHNSampleProcessing(sphn_schema=sphn_schema, has_source_system_list=[source_system])
    second = SPHNSampleProcessing(sphn_schema=sphn_schema, has_source_system_list=[source_system], has_predecessor_list=[first])
    first.has_predecessor_list = [second]   # a wrong cycle

    content = {}
    first.get_json_dict(content)
    assert len(content["sphn:SampleProcessing"]) == 2


@pytest.mark.parametrize("field", ["has_input_list", "has_output_list", "has_predecessor_list",
                                   "has_subject_pseudo_identifier_list", "has_administrative_case_list"])
def test_sample_processing_rejects_empty_lists(sphn_schema, source_system, field):
    with pytest.raises(ValidationError):
        SPHNSampleProcessing(sphn_schema=sphn_schema, has_source_system_list=[source_system], **{field: []})


def test_sample_processing_rejects_wrong_item_types(sphn_schema, source_system):
    with pytest.raises(ValidationError):
        SPHNSampleProcessing(sphn_schema=sphn_schema, has_source_system_list=[source_system], has_input_list=[source_system])


def test_sample_processing_equality(sphn_schema, make_sample, source_system):
    def processing(identifier):
        return SPHNSampleProcessing(sphn_schema=sphn_schema, has_source_system_list=[source_system],
                                    has_input_list=[make_sample(has_identifier_list=[identifier])])
    assert processing("S-1") == processing("S-1")
    assert processing("S-1") != processing("S-2")


# ---------------------------------------------------------------------------------------------------------------------
# SPHN StandardOperatingProcedure and QualityControlMetric of the SPHN SampleProcessing
# ---------------------------------------------------------------------------------------------------------------------

def sop(sphn_schema, version="2.1", data_file=None):
    return SPHNStandardOperatingProcedure(sphn_schema=sphn_schema, has_name="FFPE embedding", has_version=version,
                                          has_description="Formalin fixation and paraffin embedding", has_data_file=data_file)


def test_standard_operating_procedure_needs_name_version_description(sphn_schema):
    for missing in ("has_name", "has_version", "has_description"):
        kwargs = {"has_name": "SOP", "has_version": "1", "has_description": "Text"}
        del kwargs[missing]
        with pytest.raises(ValidationError):
            SPHNStandardOperatingProcedure(sphn_schema=sphn_schema, **kwargs)
    with pytest.raises(ValidationError):
        SPHNStandardOperatingProcedure(sphn_schema=sphn_schema, has_name=" SOP", has_version="1", has_description="Text")


def test_standard_operating_procedure_json_references_its_data_file(sphn_schema, source_system):
    data_file = SPHNDataFile(sphn_schema=sphn_schema, has_name="sop.pdf", has_source_system_list=[source_system])
    content = {}
    item = sop(sphn_schema, data_file=data_file).get_json_dict(content)
    assert item["sphn:hasName"] == "FFPE embedding"
    assert item["sphn:hasVersion"] == "2.1"
    assert item["sphn:hasDescription"] == "Formalin fixation and paraffin embedding"
    assert item["sphn:hasDataFile"]["id"] == data_file.id
    assert [f["id"] for f in content["sphn:DataFile"]] == [data_file.id]
    assert sop(sphn_schema) == sop(sphn_schema)
    assert sop(sphn_schema) != sop(sphn_schema, version="2.2")


def test_quality_control_metric_json(sphn_schema):
    quantity = SPHNQuantity(sphn_schema=sphn_schema, has_value=7.5,
                            has_unit=SPHNUnit(sphn_schema=sphn_schema,
                                              has_code=SPHNCode(sphn_schema=sphn_schema, has_coding_system_and_version="UCUM", has_identifier="1")))
    metric = SPHNQualityControlMetric(sphn_schema=sphn_schema, has_code=snomed(sphn_schema, "1234567"), has_quantity=quantity)
    item = metric.get_json_dict({})
    assert "sphn:hasCode" in item
    assert "sphn:hasQuantity" in item
    assert metric != SPHNQualityControlMetric(sphn_schema=sphn_schema, has_code=snomed(sphn_schema, "1234567"))


def test_sample_processing_standard_operating_procedure_and_quality_control_metrics(sphn_schema, source_system):
    metrics = [SPHNQualityControlMetric(sphn_schema=sphn_schema, has_code=snomed(sphn_schema, "1111111")),
               SPHNQualityControlMetric(sphn_schema=sphn_schema, has_code=snomed(sphn_schema, "2222222"))]
    processing = SPHNSampleProcessing(sphn_schema=sphn_schema, has_source_system_list=[source_system],
                                      has_standard_operating_procedure=sop(sphn_schema),
                                      has_quality_control_metric_list=metrics)
    content = {}
    processing.get_json_dict(content)
    [item] = content["sphn:SampleProcessing"]
    assert item["sphn:hasStandardOperatingProcedure"]["sphn:hasName"] == "FFPE embedding"
    assert len(item["sphn:hasQualityControlMetric"]) == 2

    same = SPHNSampleProcessing(sphn_schema=sphn_schema, has_source_system_list=[source_system],
                                has_standard_operating_procedure=sop(sphn_schema),
                                has_quality_control_metric_list=list(reversed(metrics)))
    assert processing == same
    assert processing != SPHNSampleProcessing(sphn_schema=sphn_schema, has_source_system_list=[source_system],
                                              has_standard_operating_procedure=sop(sphn_schema, version="3"),
                                              has_quality_control_metric_list=metrics)
    with pytest.raises(ValidationError):
        SPHNSampleProcessing(sphn_schema=sphn_schema, has_source_system_list=[source_system], has_quality_control_metric_list=[])
