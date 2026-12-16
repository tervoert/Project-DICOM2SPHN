"""
Tests of the SPHN MedicalDevice concept, its subclass SPHN ImagingDevice and its use in the SPHN Sample.
"""

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from dicom2sphn.sphn_concepts.sphn_code import SPHNCode
from dicom2sphn.sphn_concepts.sphn_data_provider import SPHNDataProvider
from dicom2sphn.sphn_concepts.sphn_imaging_device import SPHNImagingDevice
from dicom2sphn.sphn_concepts.sphn_medical_device import SPHNMedicalDevice
from dicom2sphn.sphn_concepts.sphn_sample import SPHNSample
from dicom2sphn.sphn_concepts.sphn_software import SPHNSoftware
from dicom2sphn.sphn_concepts.sphn_source_system import SPHNSourceSystem
from dicom2sphn.sphn_concepts.sphn_subject_pseudo_identifier import (
    SPHNSubjectPseudoIdentifier,
)


def snomed(sphn_schema, identifier):
    return SPHNCode(sphn_schema=sphn_schema, has_coding_system_and_version="SNOMED", has_identifier=identifier)


def software(sphn_schema, name, version):
    return SPHNSoftware(sphn_schema=sphn_schema, has_name=name, has_version=version)


def test_medical_device_json(sphn_schema):
    device = SPHNMedicalDevice(sphn_schema=sphn_schema, has_type_code=snomed(sphn_schema, "706172005"),
                               has_software_list=[software(sphn_schema, "Scanner", "1.2")])
    item = device.get_json_dict({}, write_target_concept=True)

    assert str(item["target_concept"]).endswith("#MedicalDevice")
    assert item["sphn:hasTypeCode"]["iri"] == "http://snomed.info/id/706172005"
    assert len(item["sphn:hasSoftware"]) == 1
    assert "sphn:hasProductCode" not in item


def test_medical_device_add_software(sphn_schema):
    device = SPHNMedicalDevice(sphn_schema=sphn_schema)
    device.add_sphn_software(software(sphn_schema, "Scanner", "1.2"))
    device.add_sphn_software(software(sphn_schema, "Scanner", "1.2"))   # the same content: not added again
    device.add_sphn_software(software(sphn_schema, "Scanner", "1.3"))
    assert len(device.has_software_list) == 2


def test_medical_device_rejects_empty_software_list(sphn_schema):
    with pytest.raises(ValidationError):
        SPHNMedicalDevice(sphn_schema=sphn_schema, has_software_list=[])


def test_medical_device_equality(sphn_schema):
    a = SPHNMedicalDevice(sphn_schema=sphn_schema, has_type_code=snomed(sphn_schema, "706172005"))
    b = SPHNMedicalDevice(sphn_schema=sphn_schema, has_type_code=snomed(sphn_schema, "706172005"))
    assert a.id != b.id
    assert a == b
    assert a != SPHNMedicalDevice(sphn_schema=sphn_schema, has_type_code=snomed(sphn_schema, "19923001"))


def test_imaging_device_is_a_medical_device_but_not_equal_to_one(sphn_schema):
    imaging = SPHNImagingDevice(sphn_schema=sphn_schema)
    medical = SPHNMedicalDevice(sphn_schema=sphn_schema)
    assert isinstance(imaging, SPHNMedicalDevice)
    assert imaging != medical
    assert medical != imaging
    assert imaging == SPHNImagingDevice(sphn_schema=sphn_schema)
    assert str(imaging.get_json_dict({}, write_target_concept=True)["target_concept"]).endswith("#ImagingDevice")


@pytest.fixture
def make_sample(sphn_schema):
    subject = SPHNSubjectPseudoIdentifier.model_construct(
        sphn_schema=sphn_schema, id="subject", has_identifier="P1",
        has_data_provider=SPHNDataProvider.model_construct(
            sphn_schema=sphn_schema, id="dp", has_institution_code=SPHNCode.model_construct(sphn_schema=sphn_schema, id="c")))
    source_system = SPHNSourceSystem(sphn_schema=sphn_schema, has_name="test")

    def make(**kwargs):
        return SPHNSample(sphn_schema=sphn_schema, has_collection_datetime=datetime(2026, 3, 4, tzinfo=UTC),
                          has_subject_pseudo_identifier=subject, has_source_system_list=[source_system], **kwargs)
    return make


def test_sample_with_medical_device(sphn_schema, make_sample):
    device = SPHNMedicalDevice(sphn_schema=sphn_schema, has_type_code=snomed(sphn_schema, "706172005"))
    sample = make_sample(has_medical_device=device)
    content = {}
    sample.get_json_dict(content)
    [item] = content["sphn:Sample"]
    assert item["sphn:hasMedicalDevice"]["id"] == device.id
    assert make_sample(has_medical_device=device) != make_sample()


def test_sample_rejects_imaging_device(sphn_schema, make_sample):
    # SPHN scope note: for sphn:hasMedicalDevice, instances of sphn:ImagingDevice are not allowed
    with pytest.raises(ValidationError):
        make_sample(has_medical_device=SPHNImagingDevice(sphn_schema=sphn_schema))
