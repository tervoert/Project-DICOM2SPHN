"""
Tests of the SPHN concept properties and cardinalities that were changed to follow the SPHN 2027.1 schema:
SourceSystem hasDataProvider (new), TimePattern hasTimeOfDay (new), BodyPosition hasCode (1:1),
Discharge hasDateTime (0:1) and ImagingProcedure hasStartDateTime (1:1).
"""

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from dicom2sphn.sphn_concepts.sphn_body_position import SPHNBodyPosition
from dicom2sphn.sphn_concepts.sphn_code import SPHNCode
from dicom2sphn.sphn_concepts.sphn_data_provider import SPHNDataProvider
from dicom2sphn.sphn_concepts.sphn_discharge import SPHNDischarge
from dicom2sphn.sphn_concepts.sphn_imaging_procedure import SPHNImagingProcedure
from dicom2sphn.sphn_concepts.sphn_source_system import SPHNSourceSystem
from dicom2sphn.sphn_concepts.sphn_subject_pseudo_identifier import (
    SPHNSubjectPseudoIdentifier,
)
from dicom2sphn.sphn_concepts.sphn_time_pattern import SPHNTimePattern


@pytest.fixture
def data_provider(sphn_schema):
    return SPHNDataProvider.model_construct(
        sphn_schema=sphn_schema, id="dp", has_institution_code=SPHNCode.model_construct(sphn_schema=sphn_schema, id="c"))


@pytest.fixture
def subject(sphn_schema, data_provider):
    return SPHNSubjectPseudoIdentifier.model_construct(sphn_schema=sphn_schema, id="subject", has_identifier="P1",
                                                       has_data_provider=data_provider)


def snomed(sphn_schema, identifier):
    return SPHNCode(sphn_schema=sphn_schema, has_coding_system_and_version="SNOMED", has_identifier=identifier)


def test_source_system_data_provider_is_kept_but_not_written(sphn_schema, data_provider):
    # The SPHN Connector adds sphn:hasDataProvider itself, it is not part of its JSON format
    source_system = SPHNSourceSystem(sphn_schema=sphn_schema, has_name="PACS", has_data_provider=data_provider)
    assert source_system.has_data_provider is data_provider
    content = {}
    source_system.get_json_dict(content)
    [item] = content["sphn:SourceSystem"]
    assert "sphn:hasDataProvider" not in item
    assert source_system != SPHNSourceSystem(sphn_schema=sphn_schema, has_name="PACS")


def test_time_pattern_time_of_day(sphn_schema):
    time_of_day = datetime(2026, 3, 4, 7, 30, tzinfo=UTC)
    pattern = SPHNTimePattern(sphn_schema=sphn_schema, has_time_of_day=time_of_day)
    item = pattern.get_json_dict({})
    assert item["sphn:hasTimeOfDay"] == "2026-03-04T07:30:00.000+00:00"
    assert pattern == SPHNTimePattern(sphn_schema=sphn_schema, has_time_of_day=time_of_day)
    assert pattern != SPHNTimePattern(sphn_schema=sphn_schema)


def test_body_position_needs_a_code(sphn_schema, subject):
    source_system = SPHNSourceSystem(sphn_schema=sphn_schema, has_name="PACS")
    with pytest.raises(ValidationError):
        SPHNBodyPosition(sphn_schema=sphn_schema, has_subject_pseudo_identifier=subject, has_source_system_list=[source_system])
    SPHNBodyPosition(sphn_schema=sphn_schema, has_code=snomed(sphn_schema, "102538003"),
                     has_subject_pseudo_identifier=subject, has_source_system_list=[source_system])


def test_discharge_datetime_is_optional(sphn_schema):
    discharge = SPHNDischarge(sphn_schema=sphn_schema)
    assert "sphn:hasDateTime" not in discharge.get_json_dict({})


def test_imaging_procedure_needs_a_start_datetime(sphn_schema, subject):
    source_system = SPHNSourceSystem(sphn_schema=sphn_schema, has_name="PACS")
    kwargs = {"sphn_schema": sphn_schema, "has_code_list": [snomed(sphn_schema, "77477000")],
              "has_subject_pseudo_identifier": subject, "has_source_system_list": [source_system]}
    with pytest.raises(ValidationError):
        SPHNImagingProcedure(**kwargs)
    procedure = SPHNImagingProcedure(has_start_datetime=datetime(2026, 1, 2, tzinfo=UTC), **kwargs)
    with pytest.raises(ValidationError):
        procedure.has_start_datetime = None
