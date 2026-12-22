#!/usr/bin/env python
"""List the DICOM studies on a DICOMweb server that DICOM2SPHN cannot process because of their PatientID.

DICOM2SPHN finds the studies of a patient with a DICOMweb search on the PatientID. It cannot process:
    - a study without a PatientID, or with an empty PatientID (only spaces):
      no search on a PatientID finds it, and no SPHN SubjectPseudoIdentifier can be made for it;
    - a study whose PatientID contains a DICOM query special character ('*', '?' or '\\'):
      dicom2sphn rejects such a PatientID, because the server reads it as a wildcard or as several values.

The script reads all studies with QIDO-RS (GET <base_url>/studies), page by page with 'limit' and 'offset',
and asks only for the attributes it needs. It reads nothing else and changes nothing on the server.

The DICOMweb URL, user and timeout come from the [dicomweb_api_user] section of the configuration file.
The password is never printed.

Output: one line per study found, with the reason, StudyInstanceUID, StudyDate, ModalitiesInStudy and
the number of series and instances. With --csv, the same lines are also written to a CSV file.
The output can identify studies: keep it outside the repository.

Exit codes:
    0  every study has a PatientID that dicom2sphn can process
    1  error (configuration or DICOMweb request)
    2  at least one study was found

Examples:
    python scripts/find_studies_without_patient_id.py -c config.toml
    python scripts/find_studies_without_patient_id.py -c config.toml --page_size 500 --csv D:/checks/studies_without_patient_id.csv
"""

import argparse
import csv
import sys
import time
import tomllib
from datetime import timedelta
from pathlib import Path

import requests

# The same characters as DICOM_QUERY_SPECIAL_CHARACTERS in src/dicom2sphn/tools.py
DICOM_QUERY_SPECIAL_CHARACTERS = ("*", "?", "\\")

# Attributes asked from the server, as hex tags
TAG_PATIENT_ID = "00100020"
TAG_STUDY_INSTANCE_UID = "0020000D"
TAG_STUDY_DATE = "00080020"
TAG_MODALITIES_IN_STUDY = "00080061"
TAG_NUMBER_OF_STUDY_RELATED_SERIES = "00201206"
TAG_NUMBER_OF_STUDY_RELATED_INSTANCES = "00201208"
INCLUDE_FIELDS = [TAG_PATIENT_ID, TAG_STUDY_DATE, TAG_MODALITIES_IN_STUDY,
                  TAG_NUMBER_OF_STUDY_RELATED_SERIES, TAG_NUMBER_OF_STUDY_RELATED_INSTANCES]

CSV_COLUMNS = ["reason", "patient_id", "study_instance_uid", "study_date", "modalities_in_study",
               "number_of_series", "number_of_instances"]


def read_dicomweb_settings(config_file: Path) -> tuple[str, str, str, int]:
    """Return (base_url, username, password, timeout_seconds) from the [dicomweb_api_user] section."""
    with config_file.open("rb") as f:
        settings = tomllib.load(f)
    user = settings.get("dicomweb_api_user")
    if not isinstance(user, dict):
        raise ValueError(f"No [dicomweb_api_user] section in '{config_file}'.")
    for key in ("base_url", "username", "password"):
        if not isinstance(user.get(key), str) or not user[key]:
            raise ValueError(f"[dicomweb_api_user] '{key}' is missing or empty in '{config_file}'.")
    timeout_seconds = user.get("timeout_seconds", 300)
    if not isinstance(timeout_seconds, int) or timeout_seconds < 20:
        timeout_seconds = 300
    return user["base_url"].rstrip("/"), user["username"], user["password"], timeout_seconds


def get_values(study: dict, tag: str) -> list:
    """Return the values of a tag in a DICOM JSON study, or an empty list."""
    return study.get(tag, {}).get("Value") or []


def get_first_value(study: dict, tag: str) -> str:
    """Return the first value of a tag as a string, or an empty string."""
    values = get_values(study, tag)
    return "" if not values or values[0] is None else str(values[0])


def get_reason(study: dict) -> str | None:
    """Return why dicom2sphn cannot process the study, or None."""
    values = get_values(study, TAG_PATIENT_ID)
    if TAG_PATIENT_ID not in study:
        return "PatientID missing"
    if not values or values[0] is None or not str(values[0]).strip():
        return "PatientID empty"
    if len(values) > 1:
        return "PatientID has several values"
    special_characters = [c for c in DICOM_QUERY_SPECIAL_CHARACTERS if c in str(values[0])]
    if special_characters:
        return "PatientID contains " + ", ".join(repr(c) for c in special_characters)
    return None


def search_all_studies(session: requests.Session, base_url: str, page_size: int, timeout_seconds: int):
    """Yield every study of the server, page by page."""
    offset = 0
    while True:
        response = session.get(
            f"{base_url}/studies",
            params={"includefield": INCLUDE_FIELDS, "limit": page_size, "offset": offset},
            headers={"Accept": "application/dicom+json"},
            timeout=timeout_seconds,
        )
        response.raise_for_status()
        page = response.json() if response.content else []   # Some servers answer '204 No Content' after the last page
        yield from page
        if len(page) < page_size:
            return
        offset += len(page)


def main() -> int:
    parser = argparse.ArgumentParser(description="List the DICOM studies without a PatientID that dicom2sphn can process.")
    parser.add_argument("-c", "--config_file", type=Path, default=Path("config.toml"), help="Configuration file (default: config.toml)")
    parser.add_argument("--page_size", type=int, default=1000, help="Studies per QIDO-RS request (default: 1000)")
    parser.add_argument("--csv", type=Path, default=None, help="Also write the studies found to this CSV file")
    args = parser.parse_args()

    if args.page_size < 1:
        print("Error: --page_size must be at least 1.")
        return 1

    try:
        base_url, username, password, timeout_seconds = read_dicomweb_settings(args.config_file)
    except (OSError, ValueError, tomllib.TOMLDecodeError) as error:
        print(f"Error: {error}")
        return 1

    print(f"Searching all studies on '{base_url}' (page size {args.page_size}) ...")
    start = time.perf_counter()

    session = requests.Session()
    session.auth = (username, password)

    found: list[dict[str, str]] = []
    number_of_studies = 0
    try:
        for study in search_all_studies(session, base_url, args.page_size, timeout_seconds):
            number_of_studies += 1
            reason = get_reason(study)
            if reason is None:
                continue
            found.append({
                "reason": reason,
                "patient_id": "\\".join(str(v) for v in get_values(study, TAG_PATIENT_ID) if v is not None),
                "study_instance_uid": get_first_value(study, TAG_STUDY_INSTANCE_UID),
                "study_date": get_first_value(study, TAG_STUDY_DATE),
                "modalities_in_study": "\\".join(str(v) for v in get_values(study, TAG_MODALITIES_IN_STUDY)),
                "number_of_series": get_first_value(study, TAG_NUMBER_OF_STUDY_RELATED_SERIES),
                "number_of_instances": get_first_value(study, TAG_NUMBER_OF_STUDY_RELATED_INSTANCES),
            })
    except requests.RequestException as error:
        print(f"Error: the DICOMweb request failed after {number_of_studies} studies: {error}")
        return 1

    elapsed = time.perf_counter() - start
    print(f"Searched {number_of_studies} studies in {timedelta(seconds=round(elapsed))}.")

    if not found:
        print("Every study has a PatientID that dicom2sphn can process.")
        return 0

    print(f"Found {len(found)} studies that dicom2sphn cannot process because of their PatientID:")
    for item in found:
        print(f"  {item['reason']}: PatientID '{item['patient_id']}', StudyInstanceUID {item['study_instance_uid']},"
              f" StudyDate {item['study_date'] or '-'}, Modalities {item['modalities_in_study'] or '-'},"
              f" {item['number_of_series'] or '?'} series, {item['number_of_instances'] or '?'} instances")

    if args.csv is not None:
        args.csv.parent.mkdir(parents=True, exist_ok=True)
        with args.csv.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
            writer.writeheader()
            writer.writerows(found)
        print(f"Written to '{args.csv}'.")

    return 2


if __name__ == "__main__":
    sys.exit(main())
