"""Tests of writing the output JSON file: the output folder is created if it does not exist."""
import pytest

from dicom2sphn.data_store import DataStore


def make_store() -> DataStore:
    store = DataStore.__new__(DataStore)   # Without __init__: no configuration, no DICOMweb connection
    store.patient_id = "P1"
    store.file_id = "F1"
    return store


def test_missing_output_folders_are_created(tmp_path):
    specification = str(tmp_path / "a" / "b" / "output_patient_{patient_id}_{file_id}.json")
    make_store().write_json_string_to_file('{"x": 1}', specification)
    assert (tmp_path / "a" / "b" / "output_patient_P1_F1.json").read_text(encoding="utf-8") == '{"x": 1}'


def test_existing_output_folder_is_used(tmp_path):
    make_store().write_json_string_to_file("{}", str(tmp_path / "output_patient_{patient_id}_{file_id}.json"))
    assert (tmp_path / "output_patient_P1_F1.json").is_file()


def test_existing_output_file_is_not_overwritten(tmp_path):
    (tmp_path / "output_patient_P1_F1.json").write_text("old", encoding="utf-8")
    with pytest.raises(FileExistsError):
        make_store().write_json_string_to_file("{}", str(tmp_path / "output_patient_{patient_id}_{file_id}.json"))
    assert (tmp_path / "output_patient_P1_F1.json").read_text(encoding="utf-8") == "old"
