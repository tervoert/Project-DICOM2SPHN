"""Tests of the JSON form that the SPHN Connector expects (step 12 of docs/SDPI-Implementation-Brief.md):
the target_concept of the frames of a general imaging series (only with SDPI), and the clinical trial study
in 'supporting_concepts'."""
import json
from datetime import UTC, datetime

import pytest

from dicom2sphn.sphn_concepts.sphn_clinical_trial_study import SPHNClinicalTrialStudy
from dicom2sphn.sphn_concepts.sphn_code import SPHNCode
from dicom2sphn.sphn_concepts.sphn_computed_tomography_imaging_series import (
    SPHNComputedTomographyImagingSeries,
)
from dicom2sphn.sphn_concepts.sphn_data_provider import SPHNDataProvider
from dicom2sphn.sphn_concepts.sphn_data_release import SPHNDataRelease
from dicom2sphn.sphn_concepts.sphn_imaging_frame import SPHNImagingFrame
from dicom2sphn.sphn_concepts.sphn_imaging_procedure import SPHNImagingProcedure
from dicom2sphn.sphn_concepts.sphn_imaging_series import SPHNImagingSeries


def series(cls, context):
    """An imaging series of the class cls with two frames"""
    store = context.data_store
    schema = store.sphn_schema
    frames = [SPHNImagingFrame(sphn_schema=schema, has_start_datetime=datetime(2026, 1, 1, 9, 0, second, tzinfo=UTC)) for second in (1, 2)]
    return cls.model_construct(sphn_schema=schema, has_subject_pseudo_identifier=store.sphn_subject_pseudo_identifier,
                               has_source_system_list=[store.sphn_source_system], has_imaging_frame_list=frames)


def written_frames(imaging_series) -> list[dict]:
    content = {}
    imaging_series.get_json_dict(content, "src")
    [written] = next(subject_list for subject_list in content.values() if subject_list[0]["id"] == imaging_series.id)
    return written["sphn:hasImagingFrame"]


# ---------------------------------------------------------------------------------------------------------------------
# Part A: target concept of the frames
# ---------------------------------------------------------------------------------------------------------------------


def test_frames_of_a_general_series_without_sdpi_have_no_target_concept(context):
    assert all("target_concept" not in frame for frame in written_frames(series(SPHNImagingSeries, context)))


def test_frames_of_a_general_series_with_sdpi_have_a_target_concept(sdpi_context):
    written = written_frames(series(SPHNImagingSeries, sdpi_context))
    assert len(written) == 2
    assert all(str(frame["target_concept"]) == "https://biomedit.ch/rdf/sphn-schema/sphn#ImagingFrame" for frame in written)
    assert list(written[0])[:2] == ["id", "target_concept"]


def test_frames_of_a_ct_series_with_sdpi_have_no_target_concept(sdpi_context):
    assert all("target_concept" not in frame for frame in written_frames(series(SPHNComputedTomographyImagingSeries, sdpi_context)))


# ---------------------------------------------------------------------------------------------------------------------
# Part B: the clinical trial study in 'supporting_concepts'
# ---------------------------------------------------------------------------------------------------------------------


def procedure(context, day: int) -> SPHNImagingProcedure:
    store = context.data_store
    return SPHNImagingProcedure.model_construct(
        sphn_schema=store.sphn_schema, has_start_datetime=datetime(2026, 1, day, 9, 0, tzinfo=UTC), has_code_list=[],
        has_subject_pseudo_identifier=store.sphn_subject_pseudo_identifier, has_source_system_list=[store.sphn_source_system])


def output(context, trials: list[SPHNClinicalTrialStudy], procedures: list[SPHNImagingProcedure]) -> dict:
    store = context.data_store
    store.file_id = "F1"
    store.sphn_data_release = SPHNDataRelease.model_construct(sphn_schema=store.sphn_schema, id="dr", has_extraction_datetime=None)
    store.sphn_data_provider = SPHNDataProvider.model_construct(sphn_schema=store.sphn_schema, id="dp", has_institution_code=SPHNCode.model_construct(
        sphn_schema=store.sphn_schema, id="c", has_coding_system_and_version="UID", has_identifier="1.2.3"))
    store.sphn_imaging_procedure_list = procedures
    store.sphn_clinical_trial_study_dict = {trial.has_identifier: trial for trial in trials}
    return json.loads(store.generate_json_string_for_sphn_connector())


@pytest.mark.parametrize("schema_fixture", ["context", "sdpi_context"])
def test_trial_is_written_in_supporting_concepts(request, schema_fixture):
    context = request.getfixturevalue(schema_fixture)
    schema = context.data_store.sphn_schema
    first, second, third = procedure(context, 1), procedure(context, 2), procedure(context, 3)
    trial_a = SPHNClinicalTrialStudy(sphn_schema=schema, has_identifier="A", has_imaging_procedure_list=[first, second])
    trial_b = SPHNClinicalTrialStudy(sphn_schema=schema, has_identifier="B", has_imaging_procedure_list=[second])
    result = output(context, [trial_a, trial_b], [first, second, third])
    assert list(result)[-2:] == ["content", "supporting_concepts"]
    assert "sphn:ClinicalTrialStudy" not in result["content"]
    assert list(result["supporting_concepts"]) == ["sphn:ClinicalTrialStudy"]
    written = {trial["sphn:hasIdentifier"]: trial for trial in result["supporting_concepts"]["sphn:ClinicalTrialStudy"]}
    assert written["A"]["sphn:hasImagingProcedure"] == [{"id": first.id}, {"id": second.id}]
    assert written["B"]["sphn:hasImagingProcedure"] == [{"id": second.id}]
    # Each Imaging Procedure is written once, in 'content'
    assert sorted(item["id"] for item in result["content"]["sphn:ImagingProcedure"]) == sorted([first.id, second.id, third.id])


def test_without_a_trial_there_are_no_supporting_concepts(context):
    result = output(context, [], [procedure(context, 1)])
    assert "supporting_concepts" not in result
    assert list(result)[-1] == "content"
    assert len(result["content"]["sphn:ImagingProcedure"]) == 1
