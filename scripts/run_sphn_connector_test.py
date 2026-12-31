#!/usr/bin/env python
"""Load DICOM2SPHN output files in a new test project of an SPHN Connector, and save the results.

The script (see docs/SPHN-Connector-Test.md):
    1. shows what it will upload and where, and asks for a confirmation;
    2. asks for the user name and password of the SPHN Connector (never printed, never saved);
    3. creates a new project with the SPHN schema and, if configured, the SDPI schema;
    4. uploads the terminologies (each one packed in a ZIP file);
    5. loads the first patient and runs the pipeline, then loads the other patients and runs it again;
    6. saves the status, logs, validation report, JSON schema and RDF files.

It only adds: it stops when the project already exists, and it deletes or resets nothing on the SPHN Connector.

The paths of the schemas and of the SNOMED CT and UCUM files come from the configuration file. The DICOM
terminology ('*dcm*.ttl') is taken from the folder of the UCUM file, unless --terminology is used.

Certificate: when the certificate of the server is not trusted by this computer (e.g. self-signed), the script
shows its SHA-256 fingerprint and asks if it is right. It then accepts only this certificate, and it checks it
before anything is sent.

Use public or synthetic test data only. The results are written to the output folder, which is not in the repository.

Exit codes:
    0  the pipeline has finished and no step has failed (the validation report can still contain errors)
    1  error, or stopped by the user
    2  a step of the pipeline has failed, or was not ready in time

Examples:
    python scripts/run_sphn_connector_test.py --url https://my-server:1443 --project sdpi-test-01 --file_list output/sphn-connector-tests/files.txt
    python scripts/run_sphn_connector_test.py --url https://my-server:1443 --project sdpi-test-01 --results_only
"""

import argparse
import getpass
import hashlib
import json
import re
import socket
import ssl
import sys
import tempfile
import time
import tomllib
import zipfile
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

import requests
from requests.adapters import HTTPAdapter

PIPELINE_STEPS = ("Pre-check/De-ID", "Integration", "Validation")
LONG_TIMEOUT = (20, 3600)       # seconds (connect, read): creating a project and loading a terminology take minutes
SHORT_TIMEOUT = (20, 300)


class ConnectorError(Exception):
    """An error that is shown to the user without a traceback."""


# Edwin 2026-12-31
class PinnedCertificateAdapter(HTTPAdapter):
    """Accepts only the server certificate with the given SHA-256 fingerprint."""

    def __init__(self, fingerprint: str):
        self.fingerprint = fingerprint
        super().__init__()

    def init_poolmanager(self, *args, **kwargs):
        super().init_poolmanager(*args, assert_fingerprint=self.fingerprint, **kwargs)


# Edwin 2026-12-31
class Connector:
    """The few endpoints of the SPHN Connector API that this script needs."""

    def __init__(self, url: str, fingerprint: str|None):
        self.url = url.rstrip("/")
        self.session = requests.Session()
        self.session.trust_env = False      # No proxy, .netrc or certificate settings from the environment
        if fingerprint:
            self.session.mount("https://", PinnedCertificateAdapter(fingerprint))
            self.session.verify = False     # The fingerprint is checked instead

    def request(self, method: str, endpoint: str, allowed: tuple[int, ...]=(), timeout: tuple[int, int]=SHORT_TIMEOUT, **kwargs) -> requests.Response:
        """Sends a request; a status code that is not 2xx and not in 'allowed' is an error"""
        try:
            response = self.session.request(method, self.url + endpoint, timeout=timeout, allow_redirects=False, **kwargs)
        except requests.exceptions.RequestException as exc:
            raise ConnectorError(f"{endpoint}: no answer from the server ({type(exc).__name__}: {str(exc)[:200]})") from None
        if not 200 <= response.status_code < 300 and response.status_code not in allowed:
            raise ConnectorError(f"{endpoint}: status {response.status_code}: {response.text[:1500]}")
        return response

    def sign_in(self, user: str, password: str):
        response = self.request("POST", "/token", allowed=(401,), data={"username": user, "password": password})
        if response.status_code == 401:
            raise ConnectorError("The user name or password is not right.")
        self.session.headers["Authorization"] = f"Bearer {response.json()['access_token']}"

    def project_names(self) -> list[str]:
        response = self.request("GET", "/Get_projects", allowed=(404,))
        return [] if response.status_code == 404 else [project["project-name"] for project in response.json()["projects"]]


# Edwin 2026-12-31
def get_untrusted_fingerprint(url: str) -> str|None:
    """
    Gets the SHA-256 fingerprint of the server certificate, or None when this computer trusts the certificate.
    No user data is sent.
    """
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname:
        raise ConnectorError("The URL must start with https://, because a password is sent.")
    address = (parts.hostname, parts.port or 443)
    try:
        try:
            with socket.create_connection(address, timeout=20) as sock, \
                 ssl.create_default_context(cafile=requests.certs.where()).wrap_socket(sock, server_hostname=parts.hostname):
                return None
        except ssl.SSLCertVerificationError:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            context.check_hostname = False
            context.verify_mode = ssl.CERT_NONE
            with socket.create_connection(address, timeout=20) as sock, context.wrap_socket(sock, server_hostname=parts.hostname) as tls:
                return hashlib.sha256(tls.getpeercert(binary_form=True)).hexdigest()
    except OSError as exc:
        raise ConnectorError(f"The server {address[0]}:{address[1]} cannot be reached: {exc}") from None


# Edwin 2026-12-31
def confirm(question: str):
    if input(f"{question} Type yes to go on: ").strip().lower() != "yes":
        raise ConnectorError("Stopped by the user.")


# Edwin 2026-12-31
def read_file_list(file_list: Path) -> list[Path]:
    """One path per line; empty lines and lines that start with '#' are ignored"""
    lines = [line.strip() for line in file_list.read_text(encoding="utf-8").splitlines()]
    return [Path(line) for line in lines if line and not line.startswith("#")]


# Edwin 2026-12-31
def get_data_provider_id(json_files: list[Path]) -> str:
    """Checks the output files, and gets the identifier of their data provider"""
    identifiers = set()
    for path in json_files:
        try:
            content = json.loads(path.read_text(encoding="utf-8"))
            identifiers.add(content["sphn:DataProvider"]["sphn:hasInstitutionCode"]["sphn:hasIdentifier"])
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise ConnectorError(f"{path} is not a DICOM2SPHN output file ({type(exc).__name__}: {exc})") from None
    if len(identifiers) != 1:
        raise ConnectorError(f"The files must have the same data provider, found: {sorted(identifiers)}")
    return identifiers.pop()


# Edwin 2026-12-31
def get_schemas_and_terminologies(config_file: Path, terminologies: list[Path]|None) -> tuple[Path, Path|None, list[Path]]:
    """Gets the paths from the configuration file; nothing else in it is used"""
    with open(config_file, "rb") as file:
        config = tomllib.load(file)
    sphn_schema = Path(config["SPHN"]["sphn_rdf_schema_file_path"])
    sdpi_path = config.get("SDPI", {}).get("sdpi_rdf_schema_file_path")
    if not terminologies:
        external = config["SPHN"].get("external_terminologies", {})
        try:
            terminologies = [Path(external["snomed-ct-CH_file_path"]), Path(external["ucum_file_path"])]
        except KeyError as exc:
            raise ConnectorError(f"{exc} is missing in {config_file}: use --terminology") from None
        dcm_files = sorted(terminologies[1].parent.glob("*dcm*.ttl"))
        if len(dcm_files) != 1:
            raise ConnectorError(f"Expected one '*dcm*.ttl' file in {terminologies[1].parent}, found {len(dcm_files)}: use --terminology")
        terminologies.append(dcm_files[0])
    sdpi_schema = Path(sdpi_path) if sdpi_path else None
    for path in [sphn_schema, *([sdpi_schema] if sdpi_schema else []), *terminologies]:
        if not path.is_file():
            raise ConnectorError(f"File not found: {path}")
    return sphn_schema, sdpi_schema, terminologies


# Edwin 2026-12-31
def create_project(connector: Connector, project: str, data_provider_id: str, sphn_schema: Path, sdpi_schema: Path|None):
    files = {"sphn_schema": (sphn_schema.name, sphn_schema.read_bytes(), "text/turtle")}
    if sdpi_schema:
        files["project_specific_schema"] = (sdpi_schema.name, sdpi_schema.read_bytes(), "text/turtle")
    print(f"Creating project '{project}'. This can take several minutes ...", flush=True)
    connector.request("POST", "/Create_project", timeout=LONG_TIMEOUT, files=files,
                      params={"project": project, "output_format": "Turtle", "data_provider_id": data_provider_id})


# Edwin 2026-12-31
def upload_terminology(connector: Connector, project: str, path: Path):
    print(f"Uploading terminology {path.name} ...", flush=True)
    with tempfile.TemporaryDirectory() as folder:
        zip_path = Path(folder) / f"{path.stem}.zip"
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zip_file:
            zip_file.write(path, arcname=path.name)
        with open(zip_path, "rb") as file:
            connector.request("POST", "/Upload_external_files", timeout=LONG_TIMEOUT,
                              params={"project": project, "files_type": "External Terminology"},
                              files={"files": (zip_path.name, file, "application/zip")})


# Edwin 2026-12-31
def is_finished(records: list[dict]) -> bool:
    """
    A run is finished after its validation step, or when a step has failed and no other step is running
    """
    status = {record["pipeline_step"]: record["pipeline_status"] for record in records}
    if "RUNNING" in status.values():
        return False
    return status.get(PIPELINE_STEPS[-1]) is not None or "FAILED" in status.values()


# Edwin 2026-12-31
def run_pipeline(connector: Connector, project: str, max_minutes: float, poll_seconds: float) -> bool:
    """Starts the pipeline and waits. Returns False when a step has failed or the time is over"""
    run_uuid = connector.request("POST", "/Start_pipeline", params={"project": project}).json()["run_uuid"]
    print(f"Pipeline started (run {run_uuid})", flush=True)
    end = time.monotonic() + max_minutes * 60
    shown = None
    finished_polls = 0
    while time.monotonic() < end:
        time.sleep(poll_seconds)
        response = connector.request("GET", "/Get_status", allowed=(404,), params={"project": project})     # 404: no step has started yet
        records = [] if response.status_code == 404 else [record for record in response.json() if record["run_uuid"] == run_uuid]
        line = "; ".join(f"{r['pipeline_step']}: {r['pipeline_status']}, patients {r['patients_processed']}, "
                         f"with warnings {r['patients_with_warnings']}, with errors {r['patients_with_errors']}" for r in reversed(records))
        if line != shown:
            print(f"  {datetime.now():%H:%M:%S} {line or 'waiting for the first step'}", flush=True)
            shown = line
        # The next step can start a moment after a failed one: ask a second time
        finished_polls = finished_polls + 1 if is_finished(records) else 0
        if finished_polls == 2:
            return all(record["pipeline_status"] != "FAILED" for record in records)
    print(f"Not ready after {max_minutes:g} minutes. The pipeline goes on; get the results later with --results_only.")
    return False


# Edwin 2026-12-31
def save_results(connector: Connector, project: str, folder: Path):
    """Saves what is available; a missing result is reported and skipped"""
    results = [("status.json", "/Get_status", {}),
               ("json_schema.json", "/Get_json_schema", {}),
               ("init_logs.zip", "/Get_init_logs", {}),
               ("logs.zip", "/Get_logs", {}),
               ("qc_report.xlsx", "/Get_qc_report", {}),
               ("rdf_validation_ok.zip", "/Download_data", {"validation_status": "OK"}),
               ("rdf_validation_not_ok.zip", "/Download_data", {"validation_status": "NOT-OK"})]
    folder.mkdir(parents=True, exist_ok=True)
    for name, endpoint, params in results:
        try:
            response = connector.request("GET", endpoint, timeout=LONG_TIMEOUT, params={"project": project, **params})
            (folder / name).write_bytes(response.content)
            print(f"Saved {name} ({len(response.content) / 1000:.0f} kB)")
        except ConnectorError as exc:
            print(f"Not saved: {name}: {str(exc)[:300]}")
    print(f"The results are in {folder.resolve()}")


# Edwin 2026-12-31
def ingest(connector: Connector, project: str, patients: list[tuple[str, Path]]):
    for patient_id, path in patients:
        print(f"Loading {patient_id}: {path.name}", flush=True)
        with open(path, "rb") as file:
            connector.request("POST", "/Ingest_json", params={"project": project, "patient_id": patient_id},
                              files={"file": (f"{patient_id}.json", file, "application/json")})


# Edwin 2026-12-31
def run(args: argparse.Namespace) -> int:
    if not re.fullmatch(r"[A-Za-z0-9.-]+", args.project):
        raise ConnectorError("A project name can only have letters, numbers, '.' and '-'.")
    folder = args.output_dir / args.project / f"{datetime.now():%Y-%m-%d_%H%M%S}"

    # Check all files before anything is sent
    if not args.results_only:
        json_files = args.json_files + (read_file_list(args.file_list) if args.file_list else [])
        if not json_files:
            raise ConnectorError("No output files: give their paths, or use --file_list.")
        data_provider_id = get_data_provider_id(json_files)
        sphn_schema, sdpi_schema, terminologies = get_schemas_and_terminologies(args.config, args.terminology)
        patients = [(f"{args.project}-{number}", path) for number, path in enumerate(json_files, start=1)]

    fingerprint = get_untrusted_fingerprint(args.url)
    print(f"Server:        {args.url}")
    print(f"Project:       {args.project}" + ("" if args.results_only else " (new)"))
    if not args.results_only:
        print(f"Data provider: {data_provider_id}")
        for label, path in [("SPHN schema:  ", sphn_schema), ("SDPI schema:  ", sdpi_schema or "none"), *[("Terminology:  ", path) for path in terminologies]]:
            print(label, path)
        for patient_id, path in patients:
            print(f"Patient:       {patient_id} = {path.name}")
    if fingerprint:
        print("\nThis computer does not trust the certificate of the server. Its SHA-256 fingerprint is:")
        print("  " + ":".join(fingerprint[i:i + 2] for i in range(0, 64, 2)).upper())
        confirm("Is this the certificate of your SPHN Connector?")
    if not args.results_only:
        confirm("Create this project and upload these files?")

    connector = Connector(args.url, fingerprint)
    connector.sign_in(input("User name of the SPHN Connector: ").strip(), getpass.getpass("Password (not shown): "))
    exists = args.project.lower() in [name.lower() for name in connector.project_names()]

    if args.results_only:
        if not exists:
            raise ConnectorError(f"Project '{args.project}' does not exist, or this user cannot see it.")
        save_results(connector, args.project, folder)
        return 0
    if exists:
        raise ConnectorError(f"Project '{args.project}' already exists. Nothing was changed: use another project name.")

    create_project(connector, args.project, data_provider_id, sphn_schema, sdpi_schema)
    success = False
    try:
        for path in terminologies:
            upload_terminology(connector, args.project, path)
        # The first patient alone, to find an error in the set-up early
        for batch in (patients[:1], patients[1:]):
            if batch:
                ingest(connector, args.project, batch)
                success = run_pipeline(connector, args.project, args.max_minutes, args.poll_seconds)
                if not success:
                    break
    finally:
        save_results(connector, args.project, folder)
        (folder / "patients.json").write_text(json.dumps({patient_id: path.name for patient_id, path in patients}, indent=4), encoding="utf-8")
    print("The pipeline has finished. See the validation report for the errors in the data." if success else "A step has failed or is not ready: see the logs.")
    return 0 if success else 2


# Edwin 2026-12-31
def main(argv: list[str]|None=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("json_files", nargs="*", type=Path, help="DICOM2SPHN output files, one per patient")
    parser.add_argument("--url", required=True, help="Address of the SPHN Connector, without /api, e.g. https://my-server:1443")
    parser.add_argument("--project", required=True, help="Name of the new project, e.g. sdpi-test-01")
    parser.add_argument("--file_list", type=Path, help="Text file with one output file per line")
    parser.add_argument("-c", "--config", type=Path, default=Path("config.toml"), help="Configuration file with the schema and terminology paths")
    parser.add_argument("--terminology", type=Path, action="append", help="Terminology file (can be repeated); replaces the ones from the configuration")
    parser.add_argument("--output_dir", type=Path, default=Path("output/sphn-connector-tests"), help="Folder for the results")
    parser.add_argument("--max_minutes", type=float, default=120, help="Longest time to wait for one pipeline run")
    parser.add_argument("--poll_seconds", type=float, default=15, help="Time between two status requests")
    parser.add_argument("--results_only", action="store_true", help="Only save the results of an existing project")
    try:
        return run(parser.parse_args(argv))
    except ConnectorError as exc:
        print(f"\nERROR: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nStopped. A pipeline that was started goes on; get the results with --results_only.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
