"""Tests of the PatientID checks: no DICOM query wildcards in the requested PatientID, and studies without the
requested PatientID are skipped with a warning (an SPHN SubjectPseudoIdentifier needs the PatientID)."""
import logging

import pytest
from pydicom import Dataset
from synthetic import dataset

from dicom2sphn.dw_patient_processor import DWPatientProcessor
from dicom2sphn.dw_study_processor import DWStudyProcessor
from dicom2sphn.main import main
from dicom2sphn.tools import get_dicom_query_special_characters

# ---------------------------------------------------------------------------------------------------------------------
# The requested PatientID
# ---------------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(("patient_id", "expected"), [
    ("PX7832548325932", []),
    ("C3L-00422", []),
    ("*", ["*"]),
    ("PX78*", ["*"]),
    ("PX7?", ["?"]),
    ("P1\\P2", ["\\"]),
    ("P*?\\", ["*", "?", "\\"]),
])
def test_dicom_query_special_characters(patient_id, expected):
    assert get_dicom_query_special_characters(patient_id) == expected


@pytest.mark.parametrize("patient_id", ["*", "PX78*", "PX7?", "P1\\P2"])
def test_main_rejects_wildcards_and_multiple_values(patient_id, caplog):
    # The check comes before the configuration file is read: the file does not need to exist
    with caplog.at_level(logging.ERROR):
        exit_code = main(patient_id, "output/output_patient_{patient_id}_{file_id}.json", "does-not-exist.toml")
    assert exit_code == 1
    assert "DICOM query special character" in caplog.text


@pytest.mark.parametrize("patient_id", ["", " P1", "P1 "])
def test_main_rejects_empty_patient_id(patient_id, caplog):
    with caplog.at_level(logging.ERROR):
        exit_code = main(patient_id, "output/output_patient_{patient_id}_{file_id}.json", "does-not-exist.toml")
    assert exit_code == 1
    assert "is not a valid string" in caplog.text


# ---------------------------------------------------------------------------------------------------------------------
# The PatientID of each study that the server returns
# ---------------------------------------------------------------------------------------------------------------------


class FakeDICOMwebClient:
    """Answers the QIDO-RS study search with a fixed list of studies, whatever the search filter"""

    def __init__(self, studies: list[Dataset]):
        self.studies = studies
        self.search_filters: list[dict] = []

    def search_for_studies(self, search_filters=None, get_remaining=False):
        self.search_filters.append(search_filters)
        return [d.to_json_dict() for d in self.studies]


def study(study_instance_uid: str, **attributes) -> Dataset:
    return dataset(StudyInstanceUID=study_instance_uid, **attributes)


def run_patient(context, studies: list[Dataset], monkeypatch, patient_id: str = "P1") -> list[str]:
    """Runs the patient processor; returns the StudyInstanceUIDs given to the study processor"""
    processed: list[str] = []

    def fake_process(self, study_ds, current_study_number, context, indent=0):
        processed.append(study_ds.StudyInstanceUID)

    monkeypatch.setattr(DWStudyProcessor, "process", fake_process)
    store = context.data_store
    store.sphn_imaging_procedure_list = []
    store.sphn_imaging_series_list = []
    context.dw_client = FakeDICOMwebClient(studies)
    DWPatientProcessor().process(patient_id, context)
    assert context.dw_client.search_filters == [{"PatientID": patient_id}]
    return processed


def test_study_with_the_requested_patient_id_is_processed(context, monkeypatch, caplog):
    with caplog.at_level(logging.WARNING):
        processed = run_patient(context, [study("1.1", PatientID="P1"), study("1.2", PatientID="P1")], monkeypatch)
    assert processed == ["1.1", "1.2"]
    assert context.data_store.skipped_study_patient_id_dict == {}
    assert "PatientID" not in caplog.text


@pytest.mark.parametrize("patient_id_attribute", [
    {},                         # no PatientID in the response
    {"PatientID": ""},          # empty (DICOM type 2: empty if unknown)
    {"PatientID": "   "},       # only spaces
    {"PatientID": None},
])
def test_study_without_patient_id_is_skipped(context, monkeypatch, caplog, patient_id_attribute):
    studies = [study("1.1", **patient_id_attribute), study("1.2", PatientID="P1")]
    store = context.data_store
    skipped_before = store.total_number_of_dicom_studies_skipped
    with caplog.at_level(logging.WARNING):
        processed = run_patient(context, studies, monkeypatch)
    assert processed == ["1.2"]
    assert store.skipped_study_patient_id_dict == {"PatientID missing or empty": 1}
    assert store.total_number_of_dicom_studies_skipped == skipped_before + 1
    assert "StudyInstanceUID: '1.1' has no PatientID and is skipped" in caplog.text


def test_study_with_another_patient_id_is_skipped(context, monkeypatch, caplog):
    studies = [study("1.1", PatientID="p1"), study("1.2", PatientID="P1"), study("1.3", PatientID="P2")]
    with caplog.at_level(logging.WARNING):
        processed = run_patient(context, studies, monkeypatch)
    assert processed == ["1.2"]
    assert context.data_store.skipped_study_patient_id_dict == {"PatientID differs from the requested PatientID": 2}
    assert "has the PatientID: 'P2' instead of the requested PatientID: 'P1'" in caplog.text


def test_patient_id_with_trailing_space_padding_matches(context, monkeypatch):
    # DICOM pads values to an even length with a space; the reader strips it
    processed = run_patient(context, [study("1.1", PatientID="P12 ")], monkeypatch, patient_id="P12")
    assert processed == ["1.1"]


# ---------------------------------------------------------------------------------------------------------------------
# scripts/find_studies_without_patient_id.py (without a DICOMweb server)
# ---------------------------------------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def find_script():
    import importlib.util
    from pathlib import Path
    path = Path(__file__).resolve().parents[2] / "scripts" / "find_studies_without_patient_id.py"
    spec = importlib.util.spec_from_file_location("find_studies_without_patient_id", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(("study_json", "expected"), [
    ({"00100020": {"vr": "LO", "Value": ["P1"]}}, None),
    ({}, "PatientID missing"),
    ({"00100020": {"vr": "LO"}}, "PatientID empty"),
    ({"00100020": {"vr": "LO", "Value": ["  "]}}, "PatientID empty"),
    ({"00100020": {"vr": "LO", "Value": [None]}}, "PatientID empty"),
    ({"00100020": {"vr": "LO", "Value": ["P1", "P2"]}}, "PatientID has several values"),
    ({"00100020": {"vr": "LO", "Value": ["P*1"]}}, "PatientID contains '*'"),
])
def test_script_reason(find_script, study_json, expected):
    assert find_script.get_reason(study_json) == expected


def test_script_special_characters_match_the_package(find_script):
    from dicom2sphn.tools import DICOM_QUERY_SPECIAL_CHARACTERS
    assert find_script.DICOM_QUERY_SPECIAL_CHARACTERS == DICOM_QUERY_SPECIAL_CHARACTERS


def test_script_reads_all_pages(find_script):
    class Response:
        def __init__(self, page):
            self.page = page
            self.content = b"[]" if page else b""
        def raise_for_status(self):
            pass
        def json(self):
            return self.page

    class Session:
        def __init__(self):
            self.offsets = []
        def get(self, url, params, headers, timeout):
            self.offsets.append(params["offset"])
            studies = [{"0020000D": {"vr": "UI", "Value": [f"1.{i}"]}} for i in range(5)]
            return Response(studies[params["offset"]:params["offset"] + params["limit"]])

    session = Session()
    studies = list(find_script.search_all_studies(session, "http://server/dicom-web", 2, 20))
    assert len(studies) == 5
    assert session.offsets == [0, 2, 4]


def test_run_patient_list_reads_comments(tmp_path):
    # scripts/run_patient_list.py: whole-line comments, comments after the PatientID, duplicates; a '#' inside an ID is kept
    import importlib.util
    from pathlib import Path
    path = Path(__file__).resolve().parents[2] / "scripts" / "run_patient_list.py"
    spec = importlib.util.spec_from_file_location("run_patient_list", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    ids = tmp_path / "ids.txt"
    ids.write_text("# header\n\nPX1  # Aperio, 4 SM\nPX2\t# tab\nPX#3\nPX1\n  PX4  \n", encoding="utf-8")
    assert module.read_patient_ids(ids) == ["PX1", "PX2", "PX#3", "PX4"]
