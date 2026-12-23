"""Tests of the SPHN ClinicalTrialStudy from the DICOM Clinical Trial Subject Module (docs/Clinical-Trial-Study.md):
the setting, the rules per instance, study and patient, and the JSON output."""
import logging
from datetime import UTC, datetime

import pytest
from pydicom import Dataset
from pydicom.sequence import Sequence
from synthetic import dataset

from dicom2sphn.dicom_clinical_trial_reader import (
    get_clinical_trial_metadata_from_dicom,
)
from dicom2sphn.dw_patient_processor import DWPatientProcessor
from dicom2sphn.dw_study_processor import DWStudyProcessor
from dicom2sphn.import_config_settings import (
    ImportConfigSettingsError,
    read_add_clinical_trial_study_setting,
)
from dicom2sphn.sphn_concepts.sphn_clinical_trial_study import SPHNClinicalTrialStudy
from dicom2sphn.sphn_concepts.sphn_imaging_procedure import SPHNImagingProcedure
from dicom2sphn.sphn_schema_graph import SPHN


class FakeDICOMwebClient:
    """Answers the QIDO-RS study search with one study per item of studies"""

    def __init__(self, number_of_studies: int):
        self.number_of_studies = number_of_studies

    def search_for_studies(self, search_filters=None, get_remaining=False):
        return [dataset(StudyInstanceUID=f"1.{i}", PatientID="P1").to_json_dict() for i in range(1, self.number_of_studies + 1)]


def procedure(context, day: int = 1) -> SPHNImagingProcedure:
    """An SPHN ImagingProcedure; two with the same day are equal"""
    store = context.data_store
    return SPHNImagingProcedure.model_construct(
        sphn_schema=store.sphn_schema, has_start_datetime=datetime(2026, 1, day, 9, 0, tzinfo=UTC), has_code_list=[],
        has_subject_pseudo_identifier=store.sphn_subject_pseudo_identifier, has_source_system_list=[store.sphn_source_system])


def trial_instance(protocol_id: str | None = None, protocol_name: str | None = None, **attributes) -> Dataset:
    """An instance with the Clinical Trial Subject Module (only the attributes that are not None)"""
    values = {"ClinicalTrialProtocolID": protocol_id, "ClinicalTrialProtocolName": protocol_name, **attributes}
    return dataset(**{key: value for key, value in values.items() if value is not None})


def run_patient(context, monkeypatch, studies: list[tuple[list[Dataset], SPHNImagingProcedure | None]],
                unique_procedures: bool = False, enabled: bool = True) -> list[SPHNClinicalTrialStudy]:
    """Runs the patient processor; each study reads its instances and has the given Imaging Procedure (or none).
    Returns the SPHN ClinicalTrialStudies of the patient."""
    numbers = iter(range(len(studies)))

    def fake_process(self, study_ds, current_study_number, context, indent=0):
        instances, imaging_procedure = studies[next(numbers)]
        for instance_ds in instances:
            get_clinical_trial_metadata_from_dicom(instance_ds, context)
        context.data_store.sphn_imaging_procedure = imaging_procedure

    monkeypatch.setattr(DWStudyProcessor, "process", fake_process)
    store = context.data_store
    store.sphn_imaging_procedure_list = []
    context.add_clinical_trial_study = enabled
    context.add_only_unique_sphn_imaging_procedures = unique_procedures
    context.dw_client = FakeDICOMwebClient(len(studies))
    DWPatientProcessor().process("P1", context)
    return list(store.sphn_clinical_trial_study_dict.values())


# ---------------------------------------------------------------------------------------------------------------------
# The setting
# ---------------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(("settings", "expected"), [
    ({}, False), ({"add_clinical_trial_study": True}, True), ({"add_clinical_trial_study": False}, False),
    ({"add_clinical_trial_study": " True "}, True), ({"add_clinical_trial_study": "false"}, False),
])
def test_setting(context, settings, expected):
    assert read_add_clinical_trial_study_setting(settings, context) is expected


@pytest.mark.parametrize("value", ["yes", 1, None])
def test_setting_with_a_wrong_value_stops(context, value):
    with pytest.raises(ImportConfigSettingsError, match="add_clinical_trial_study"):
        read_add_clinical_trial_study_setting({"add_clinical_trial_study": value}, context)


def test_setting_off_reads_nothing(context, monkeypatch):
    trials = run_patient(context, monkeypatch, [([trial_instance("HTAN-HMS")], procedure(context))], enabled=False)
    assert trials == []
    assert context.data_store.sphn_imaging_procedure_list != []


# ---------------------------------------------------------------------------------------------------------------------
# One study
# ---------------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(("protocol_id", "protocol_name", "identifier", "name"), [
    ("HTAN-HMS", "HTAN Atlas", "HTAN-HMS", "HTAN Atlas"),
    ("HTAN-HMS", None, "HTAN-HMS", None),
    ("HTAN-HMS", "", "HTAN-HMS", None),            # Protocol Name is type 2: empty when unknown
    (None, "Lung screening", None, "Lung screening"),
    ("  ACRIN-6698 ", "  ", "ACRIN-6698", None),   # white space is stripped, only white space is empty
])
def test_protocol_id_and_name(context, monkeypatch, protocol_id, protocol_name, identifier, name):
    imaging_procedure = procedure(context)
    [trial] = run_patient(context, monkeypatch, [([trial_instance(protocol_id, protocol_name)], imaging_procedure)])
    assert (trial.has_identifier, trial.has_name) == (identifier, name)
    assert trial.has_imaging_procedure_list == [imaging_procedure]
    assert trial.has_imaging_procedure_list[0] is imaging_procedure


@pytest.mark.parametrize("instance", [trial_instance(), trial_instance("", ""), trial_instance("   ", " ")])
def test_without_protocol_no_trial_and_no_warning(context, monkeypatch, caplog, instance):
    with caplog.at_level(logging.WARNING):
        trials = run_patient(context, monkeypatch, [([instance], procedure(context))])
    assert trials == []
    assert caplog.text == ""


def test_other_protocol_ids_are_logged_not_stored(context, monkeypatch, caplog):
    other = dataset(ClinicalTrialProtocolID="NCT01234567", IssuerOfClinicalTrialProtocolID="ClinicalTrials.gov")
    instance = trial_instance("HTAN-HMS", OtherClinicalTrialProtocolIDsSequence=Sequence([other]))
    with caplog.at_level(logging.DEBUG):
        [trial] = run_patient(context, monkeypatch, [([instance], procedure(context))])
    assert trial.has_identifier == "HTAN-HMS"
    assert "other Protocol ID 'NCT01234567' (issuer 'ClinicalTrials.gov')" in caplog.text


def test_subject_id_is_not_logged(context, monkeypatch, caplog):
    instance = trial_instance("HTAN-HMS", ClinicalTrialSubjectID="SUBJECT-4711", ClinicalTrialSponsorName="NCI")
    with caplog.at_level(logging.DEBUG):
        run_patient(context, monkeypatch, [([instance, instance], procedure(context))])
    assert "SUBJECT-4711" not in caplog.text
    assert "Sponsor 'NCI'" in caplog.text


def test_two_protocols_in_one_study(context, monkeypatch, caplog):
    imaging_procedure = procedure(context)
    with caplog.at_level(logging.WARNING):
        trials = run_patient(context, monkeypatch, [([trial_instance("A"), trial_instance("B"), trial_instance("A")], imaging_procedure)])
    assert sorted(trial.has_identifier for trial in trials) == ["A", "B"]
    assert all(trial.has_imaging_procedure_list == [imaging_procedure] for trial in trials)
    assert caplog.text.count("The DICOM study has 2 clinical trial protocols") == 1


def test_the_same_id_with_different_names_keeps_the_first(context, monkeypatch, caplog):
    instances = [trial_instance("A", None), trial_instance("A", "First"), trial_instance("A", "Second"), trial_instance("A", "Second")]
    with caplog.at_level(logging.WARNING):
        [trial] = run_patient(context, monkeypatch, [(instances, procedure(context))])
    assert trial.has_name == "First"
    assert caplog.text.count("has different Protocol Names ('First' and 'Second'); the first is used") == 1


def test_study_without_imaging_procedure_gives_no_trial(context, monkeypatch):
    assert run_patient(context, monkeypatch, [([trial_instance("A")], None)]) == []


# ---------------------------------------------------------------------------------------------------------------------
# Several studies of the patient
# ---------------------------------------------------------------------------------------------------------------------


def test_two_studies_with_the_same_protocol_share_one_trial(context, monkeypatch):
    first, second = procedure(context, 1), procedure(context, 2)
    [trial] = run_patient(context, monkeypatch, [([trial_instance("A")], first), ([trial_instance("A")], second)])
    assert trial.has_imaging_procedure_list[0] is first and trial.has_imaging_procedure_list[1] is second


def test_a_later_study_gives_the_missing_name(context, monkeypatch, caplog):
    with caplog.at_level(logging.WARNING):
        [trial] = run_patient(context, monkeypatch, [([trial_instance("A")], procedure(context, 1)),
                                                     ([trial_instance("A", "Name")], procedure(context, 2)),
                                                     ([trial_instance("A", "Other")], procedure(context, 3))])
    assert trial.has_name == "Name"
    assert "has different Protocol Names ('Name' and 'Other'); the first is used" in caplog.text


def test_name_is_the_key_without_protocol_id(context, monkeypatch):
    trials = run_patient(context, monkeypatch, [([trial_instance(None, "X")], procedure(context, 1)),
                                                ([trial_instance(None, "X")], procedure(context, 2)),
                                                ([trial_instance(None, "Y")], procedure(context, 3))])
    assert sorted((trial.has_name, len(trial.has_imaging_procedure_list)) for trial in trials) == [("X", 2), ("Y", 1)]


@pytest.mark.parametrize("unique_procedures", [True, False])
def test_duplicate_imaging_procedure(context, monkeypatch, unique_procedures):
    # Two equal Imaging Procedures: with the unique setting only the first is stored, and the trial links it
    first, duplicate = procedure(context, 1), procedure(context, 1)
    [trial] = run_patient(context, monkeypatch, [([trial_instance("A")], first), ([trial_instance("A")], duplicate)],
                          unique_procedures=unique_procedures)
    stored = context.data_store.sphn_imaging_procedure_list
    assert all(any(linked is item for item in stored) for linked in trial.has_imaging_procedure_list)
    if unique_procedures:
        assert len(stored) == 1 and len(trial.has_imaging_procedure_list) == 1
        assert trial.has_imaging_procedure_list[0] is first
    else:
        assert len(stored) == 2 and len(trial.has_imaging_procedure_list) == 2


# ---------------------------------------------------------------------------------------------------------------------
# The concept and the JSON output
# ---------------------------------------------------------------------------------------------------------------------


def test_json_refers_to_the_imaging_procedures(context, monkeypatch):
    first, second = procedure(context, 1), procedure(context, 2)
    [trial] = run_patient(context, monkeypatch, [([trial_instance("A", "Name")], first), ([trial_instance("A")], second)])
    content = {}
    for imaging_procedure in context.data_store.sphn_imaging_procedure_list:
        imaging_procedure.get_json_dict(content)
    reference = trial.get_json_dict(content)
    trial.get_json_dict(content)
    assert reference == {"id": trial.id}
    [written] = content["sphn:ClinicalTrialStudy"]
    assert list(written) == ["id", "sphn:hasIdentifier", "sphn:hasImagingProcedure", "sphn:hasName"]
    assert written["sphn:hasImagingProcedure"] == [{"id": first.id}, {"id": second.id}]
    assert len(content["sphn:ImagingProcedure"]) == 2


def test_concept_checks(context):
    schema = context.data_store.sphn_schema
    with pytest.raises(ValueError):
        SPHNClinicalTrialStudy(sphn_schema=schema, has_identifier="")
    with pytest.raises(ValueError):
        SPHNClinicalTrialStudy(sphn_schema=schema, has_identifier="A", has_imaging_procedure_list=[])
    a = SPHNClinicalTrialStudy(sphn_schema=schema, has_identifier="A", has_name="N")
    assert a == SPHNClinicalTrialStudy(sphn_schema=schema, has_identifier="A", has_name="N")
    assert a != SPHNClinicalTrialStudy(sphn_schema=schema, has_identifier="B", has_name="N")
    assert SPHN.ClinicalTrialStudy.n3(schema.namespace_manager()) == "sphn:ClinicalTrialStudy"
