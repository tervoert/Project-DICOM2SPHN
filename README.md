# DICOM2SPHN

**DICOM2SPHN** is a Python example package that reads medical imaging metadata from a DICOMweb server (PACS) and exports it as JSON for the [SPHN Connector](https://sphn-semantic-framework.readthedocs.io/en/latest/sphn_framework/sphn_connector.html#). The SPHN Connector converts this JSON into RDF data that follows the **SPHN RDF schema, release 2027.1** (pre-release).

The aim is to make imaging metadata available for secondary use in research, in a semantically interoperable and FAIR way, following the Swiss Personalized Health Network ([SPHN](https://sphn.ch/)) Semantic Interoperability Framework.

> **Status:** Alpha (version 0.1.0). This is an example and research implementation, not a certified clinical product.

---

## Features

- **DICOMweb input**: queries a DICOMweb server (e.g. Orthanc) for one patient and walks through all their studies, series, instances and frames.
- **SPHN concepts**: maps DICOM metadata to more than 60 SPHN concepts, among others:
  - `ImagingProcedure`, `ImagingSeries` and `ImagingFrame`, plus the modality-specific variants for **CT**, **MR**, **PET** and **X-ray**;
  - with the optional SDPI pathology extension: `WholeSlideImagingSeries`, `WholeSlideImagingFrame`, `ExtendedDepthOfField`, `OpticalPath`, `Illuminator`, `OpticalLens`, `OpticalFilter`, `HistologySlide`, `TissueSection`, `TissueBlock`, `Staining` and `Antibody` for **whole-slide microscopy**, with the SPHN `Sample` and `SampleProcessing` for the sample retrieval, the sampling steps and cytology slides, and the SPHN `Protein` as the target of an antibody;
  - `ContrastAgentAdministrationEvent`, `ContrastAgent`, `ContrastAgentActiveIngredient` and `FlowProfileInterval`;
  - `RadiopharmaceuticalAdministrationEvent`, `Radiopharmaceutical` and `Radionuclide`;
  - `CardiacSynchronization` and `RespiratorySynchronization`, `ImagingDevice`, `DataFile`, `BodySite`, `Laterality`, `BodyPosition`, `AnatomicalProjection`;
  - patient context: `SubjectPseudoIdentifier`, `AdministrativeSex`, `Age`, `BodyWeight`, `BodyHeight` and `BodyMassIndex`;
  - optional: `ClinicalTrialStudy` from the DICOM Clinical Trial Protocol ID and Name (see [Clinical-Trial-Study.md](docs/Clinical-Trial-Study.md)).
- **Coded terminologies**: maps DICOM coded values (DCM, SNOMED CT, including the retired SNOMED-RT/SRT codes found in older data) to SNOMED CT and UCUM codes. Examples are contrast agents and ingredients (DICOM Tables CID 12/13), administration routes (DICOM Table CID 11), and radiopharmaceuticals and radionuclides (DICOM Tables CID 25/18, 4020/4021).
- **Legacy and enhanced DICOM**: reads both the legacy and the enhanced Contrast/Bolus module, the PET Isotope module, and per-frame functional groups of enhanced multi-frame objects.
- **Timezones**: DICOM local dates and times become ISO 8601 date-times, using `TimezoneOffsetFromUTC` when it is present and a configurable IANA timezone otherwise.
- **Whole-slide images**: one SPHN ImagingFrame per selected instance (pyramid level), not per tile, with the image size from the Total Pixel Matrix. By default only the base level of the `VOLUME` images (see [Whole-Slide-Imaging.md](docs/Whole-Slide-Imaging.md)).
- **Optional de-duplication**: can store only unique imaging procedures, series and/or frames, to reduce redundant metadata.
- **Validated models**: every SPHN concept is a [pydantic](https://docs.pydantic.dev/) model that checks its values against the SPHN RDF schema (value sets, cardinalities, units).

---

## How it works

```
 DICOMweb server (PACS)
          │  QIDO-RS / WADO-RS
          ▼
 Patient ─► Study ─► Series ─► Instance ─► Frame       (dw_*_processor.py)
          │
          ▼
 DICOM module readers                                  (dicom_*_reader.py)
          │  contrast/bolus, PET isotope, device, frame, code sequences, ...
          ▼
 SPHN concept objects (pydantic)                        (sphn_concepts/)
          │
          ▼
 JSON for the SPHN Connector ──► SPHN Connector ──► RDF (SPHN schema 2027.1)
```

---

## Requirements

- Python **3.14** or newer
- Access to a **DICOMweb** server (for example [Orthanc](https://www.orthanc-server.com/) with the DICOMweb plugin)
- The **SPHN RDF schema** file (`.ttl`) of release **2027.1** (pre-release `sphn_rdf_schema_pre2027-1.ttl`). The output does not fit the 2026.1 schema: the CT, MR and X-ray imaging frames use the new SPHN ContrastAgentContext, and contrast agents and PET frames can have several active ingredients and administration events (see [Contrast-Agent-Phase.md](docs/Contrast-Agent-Phase.md))

Python dependencies: `click`, `pydicom`, `pynetdicom`, `dicomweb-client`, `numpy`, `rdflib`, `pydantic` and `tzdata`.

---

## Installation

### With conda (recommended)

```powershell
git clone https://github.com/tervoert/Project-DICOM2SPHN.git
cd Project-DICOM2SPHN
conda env create --prefix .\.conda -f .\environment.yaml
conda activate .\.conda
pip install -e .
```

See [README-setup-conda-locally.md](docs/README-setup-conda-locally.md) for more details on activating, updating and deactivating the environment.

### With pip

```bash
git clone https://github.com/tervoert/Project-DICOM2SPHN.git
cd Project-DICOM2SPHN
pip install -e .
```

---

## Configuration

Copy the example configuration and adapt it to your environment:

```bash
cp config-example.toml config.toml
```

The main sections are:

| Section | Purpose |
|---|---|
| `[SPHN]` | Path to the SPHN RDF schema file (`sphn_rdf_schema_file_path`) |
| `[SDPI]` | Optional path to the SDPI RDF schema file (`sdpi_rdf_schema_file_path`), the pathology extension of SPHN (draft 2027.2). It is added to the SPHN schema and must import the same SPHN version. With it, whole-slide series become SDPI `WholeSlideImagingSeries` with their optical paths, slide, samples, stainings and antibodies (see [SDPI-Implementation-Brief.md](docs/SDPI-Implementation-Brief.md)) |
| `[SPHN.external_terminologies]` | Optional paths to the SPHN SNOMED CT release (`snomed-ct-CH_file_path`), used to check that the body site codes are SNOMED CT body structures (see [BodySite.md](docs/BodySite.md)), and to the SPHN UCUM release (`ucum_file_path`), used to find and check the units of the imaging metric (see [Imaging-Metric.md](docs/Imaging-Metric.md)) |
| `[SPHN.data_provider]` | Category, department and institution code of the data provider |
| `[SPHN.source_system]` | Name, purpose and category of the source system (e.g. the PACS) |
| `[dicomweb_api_user]` | DICOMweb base URL, username, password and request timeout |
| `[dicom_options]` | Allowed SOP classes (by default all image SOP classes, see [Supported DICOM SOP Classes](docs/Supported_DICOM_SOP_Classes.md)), local timezone, and fallback dates and times for studies and contrast administrations. Optional: `fallback_sample_collection_date` and `fallback_sample_collection_time`, an artificial collection date for whole-slide samples without one (off by default; see [Whole-Slide-Imaging.md](docs/Whole-Slide-Imaging.md#current-state-in-dicom2sphn)) |
| `[data_processing]` | Store only unique imaging procedures, series and/or frames (the frame start and end datetimes are only added when frames are not de-duplicated, see [Frame-DateTime.md](docs/Frame-DateTime.md)); optionally guess the contrast agent phase (see [Contrast-Agent-Phase.md](docs/Contrast-Agent-Phase.md)) and the cardiac and respiratory synchronization (see [Synchronization.md](docs/Synchronization.md)) from the Series Description; optionally add an SPHN ClinicalTrialStudy (`add_clinical_trial_study`, off by default, see [Clinical-Trial-Study.md](docs/Clinical-Trial-Study.md)) |
| `[whole_slide_imaging]` | Optional. The whole-slide instances to convert: `include_image_types` (Image Type value 3, default `["VOLUME"]`) and `volume_pyramid_levels` (`"base"`, the default, or `"all"`); see [Whole-Slide-Imaging.md](docs/Whole-Slide-Imaging.md#configuration) |

> **Note:** `config.toml` contains credentials. Do not commit it to version control.

---

## Usage

```bash
dicom2sphn --patient_id <DICOM PatientID> --config_file config.toml
```

or

```bash
python -m dicom2sphn -p <DICOM PatientID> -c config.toml
```

| Option | Short | Default | Description |
|---|---|---|---|
| `--patient_id` | `-p` | `C3L-00422` | The DICOM PatientID to export |
| `--output_file_path_specification` | `-o` | `output/output_patient_{patient_id}_{file_id}.json` | Output file path. It must contain `{patient_id}` and `{file_id}`. The folder is created if it does not exist |
| `--config_file` | `-c` | `config.toml` | The configuration file |

The default patient comes from the CPTAC-LUAD collection of [The Cancer Imaging Archive (TCIA)](https://www.cancerimagingarchive.net/).

### The PatientID

- The PatientID must not be empty and must not contain the DICOM query characters `*`, `?` or `\`. The studies are found with a DICOMweb search on the PatientID, and the server reads these characters as wildcards or as several values. Such a PatientID gives exit code `1`.
- The SPHN SubjectPseudoIdentifier is made from the PatientID. A study that the server returns without a PatientID, with an empty PatientID or with another PatientID is skipped with a warning, and counted at the end of the run ("Skipped DICOM Study because of its PatientID").
- A study without a PatientID is never found by a search on a PatientID. To find such studies on the server, use [`scripts/find_studies_without_patient_id.py`](#finding-studies-without-a-usable-patientid).

**Exit codes**

| Code | Meaning |
|---|---|
| `0` | Success, the JSON was exported |
| `1` | Error: invalid input parameters or configuration |
| `2` | Nothing exported: no subject pseudo identifier and/or no imaging procedures found |

---

## Processing a list of patients

The script `scripts/run_patient_list.py` runs DICOM2SPHN for every DICOM PatientID in a text file. The file contains one PatientID per line. Empty lines and lines starting with `#` are ignored, a comment after the PatientID (spaces, then `#`) is removed, and a PatientID that appears more than once is processed only once.

```bash
python scripts/run_patient_list.py patient_ids.txt -c config.toml
```

Process four patients at a time and write the output of each patient to its own log file:

```bash
python scripts/run_patient_list.py patient_ids.txt -c config.toml --jobs 4 --log_dir output/logs
python scripts/run_patient_list.py patient_ids.txt -c config.toml --output_dir D:/sphn_export
```

| Option | Short | Default | Description |
|---|---|---|---|
| `patient_id_file` | | (required) | Text file with one DICOM PatientID per line |
| `--config_file` | `-c` | `config.toml` | The configuration file |
| `--output_file_path_specification` | `-o` | `output/output_patient_{patient_id}_{file_id}.json` | Output file path. It must contain `{patient_id}` and `{file_id}` |
| `--output_dir` | `-d` | (none) | Folder for the output JSON files. Replaces the folder part of `-o`; the file name pattern is kept. The folder is created if it does not exist |
| `--jobs` | `-j` | `1` | Number of patients processed in parallel |
| `--log_dir` | | (none) | Write the output of each patient to `<log_dir>/<PatientID>.log` instead of the console |
| `--stop_on_error` | | off | Stop at the first patient that returns an error. With `--jobs` > 1, patients that are already running are finished first |

Each patient runs in a separate `python -m dicom2sphn` process. The script works even if the package was not installed with `pip install -e .`. Without `--log_dir`, the output is printed to the console. With `--jobs` > 1, the output of each patient is printed as one block when that patient is finished, so the output of different patients is not mixed.

At the end, the script prints a summary of how many patients were exported, had an error or had nothing to export, and lists the PatientIDs that failed. The script returns exit code `1` if at least one patient had an error, and `0` otherwise.

> **Note:** each parallel job opens its own DICOMweb session. Keep `--jobs` small (for example 2 to 4), so that the DICOMweb server is not overloaded.

### Making a patient list from an Orthanc server

The examples below write all PatientIDs on an [Orthanc](https://www.orthanc-server.com/) server to `patient_ids.txt`. Replace the URL, username and password (`orthanc:orthanc`) with your own.

With the DICOMweb API (QIDO-RS) and [jq](https://jqlang.org/):

```bash
curl -s -u orthanc:orthanc "http://localhost:8042/dicom-web/studies?includefield=00100020" \
  | jq -r '[.[]."00100020".Value[]?] | unique | .[]' > patient_ids.txt
```

With the Orthanc REST API and jq:

```bash
curl -s -u orthanc:orthanc "http://localhost:8042/patients?expand" \
  | jq -r '.[].MainDicomTags.PatientID' | sort -u > patient_ids.txt
```

With PowerShell on Windows (no jq needed):

```powershell
$cred = Get-Credential   # for example: orthanc / orthanc
(Invoke-RestMethod -Uri "http://localhost:8042/patients?expand" -Credential $cred -AllowUnencryptedAuthentication).MainDicomTags.PatientID |
  Sort-Object -Unique | Set-Content -Encoding utf8 patient_ids.txt
```

You can edit the file afterwards, for example to remove patients or to add `#` comments.

> **Note:** a DICOMweb server can limit the number of results of one QIDO-RS query. If the list seems too short, check the server settings, or use the Orthanc REST API example.

### Finding studies without a usable PatientID

The script `scripts/find_studies_without_patient_id.py` lists the studies on the DICOMweb server that DICOM2SPHN cannot process because of their PatientID: no PatientID, an empty PatientID, several values, or a PatientID with `*`, `?` or `\`. It reads all studies with QIDO-RS, page by page, and changes nothing on the server. The URL, user and timeout come from the `[dicomweb_api_user]` section of the configuration file.

```bash
python scripts/find_studies_without_patient_id.py -c config.toml
python scripts/find_studies_without_patient_id.py -c config.toml --csv D:/checks/studies_without_patient_id.csv
```

| Option | Short | Default | Description |
|---|---|---|---|
| `--config_file` | `-c` | `config.toml` | The configuration file |
| `--page_size` | | `1000` | Number of studies per QIDO-RS request |
| `--csv` | | (none) | Also write the studies found to this CSV file |

The script prints one line per study found, with the reason, StudyInstanceUID, StudyDate, modalities and the number of series and instances. It returns exit code `0` if every study can be processed, `2` if at least one study was found, and `1` on an error. The output can identify studies: keep it outside the repository. On the test Orthanc server (21,548 studies) one run took about 1.5 minutes and found no study (2026-12-22).

---

## Output

The program writes one JSON file per patient, in the *PatientRecord* format of the SPHN Connector. It contains:

- the `sphn:DataRelease`, `sphn:DataProvider` and `sphn:SubjectPseudoIdentifier`;
- a `content` section with, per SPHN core concept, the list of instances (e.g. `sphn:ImagingProcedure`, `sphn:ComputedTomographyImagingSeries`, `sphn:ContrastAgentAdministrationEvent`, `sphn:RadiopharmaceuticalAdministrationEvent`, `sphn:SourceSystem`);
- references between instances by `id`, with a `target_concept` wherever the schema allows more than one concept type (for example `hasImagingSeries`, `hasDataFile` and `hasSynchronization`).

The output can be validated against the JSON schema that the SPHN Connector generates for a project, before it is loaded.

---

## Tests

The unit tests run the readers on synthetic DICOM datasets; they need no Orthanc server and no patient data. From the project folder:

```bash
python -m pytest
```

Most tests need the SPHN RDF schema, and some the SPHN UCUM or SNOMED CT terminology. The tests take their paths from `config.toml` (or from the environment variables `DICOM2SPHN_SCHEMA`, `DICOM2SPHN_SDPI_SCHEMA`, `DICOM2SPHN_UCUM` and `DICOM2SPHN_SNOMED`), and skip the tests whose file is not found. `tests/regression/compare_outputs.py` compares the output of a run on real data with a baseline. See [tests/README.md](tests/README.md).

---

## Project structure

```
Project-DICOM2SPHN/
├── config-example.toml               Example configuration
├── environment.yaml                  Conda environment
├── pyproject.toml                    Package definition
├── README.md                         This document
├── docs/                             Documentation
│   ├── README-setup-conda-locally.md Setting up the conda environment locally
│   ├── Contrast-Agents.md            Background on contrast agents
│   ├── Contrast-Agent-Trade-Names-and-Ingredients.md
│   ├── Radiopharmaceuticals.md       Background on radiopharmaceuticals
│   ├── BodyPosition.md               Extraction of the SPHN BodyPosition
│   ├── BodySite.md                   Extraction of the SPHN BodySite
│   ├── Intent.md                     Derivation of the SPHN Intent of the ImagingProcedure
│   ├── Imaging-Procedure-Code.md     Derivation of the codes of the SPHN ImagingProcedure
│   ├── Physiologic-State.md          Extraction of the physiologic and cardiac procedural state of PET frames
│   ├── Software-Version.md           Splitting the DICOM Software Versions into SPHN Software name and version
│   ├── Frame-DateTime.md             Start and end datetime of the SPHN ImagingFrame
│   ├── Contrast-Agent-Phase.md       Contrast agent context and phase (timing and localization) of CT, MR and X-ray frames
│   ├── Synchronization.md            Cardiac and respiratory synchronization of CT, MR, PET and X-ray frames
│   ├── Clinical-Trial-Study.md       The optional SPHN ClinicalTrialStudy from the Clinical Trial Subject Module
│   ├── Anatomical-Projection.md      Derivation of the SPHN AnatomicalProjection
│   ├── Image-and-Frame-Type.md       Conversion of the DICOM Image and Frame Type
│   ├── Imaging-Metric.md             Derivation of the SPHN ImagingMetric
│   ├── Pixel-and-Image-Dimensions.md Extraction of the SPHN ImageDimensions and PixelDimensions
│   ├── Sample-Processing.md          Predecessors, self reference and model_rebuild() of the SPHN SampleProcessing
│   ├── Supported_DICOM_SOP_Classes.md
│   │                                 The DICOM SOP Classes that can be processed
│   └── dicom_vendors_scanners_tag_mappings.md
│                                     DICOM tags of vendors and scanners for the imaging device and software
├── scripts/
│   ├── run_patient_list.py           Runs DICOM2SPHN for every PatientID in a text file
│   └── find_studies_without_patient_id.py
│                                     Lists the studies on the server without a PatientID that DICOM2SPHN can process
├── tests/                            Unit tests (pytest, synthetic DICOM data) and the regression comparison; see tests/README.md
└── src/dicom2sphn/
    ├── cli.py, main.py               Command line interface and main program
    ├── import_config_settings.py     Reads and checks the configuration
    ├── dw_*_processor.py             DICOMweb processing per level (patient, study, series, instance, frame)
    ├── dicom_*_reader.py             Readers per level (series, instance, frame) and per topic (body position, body site,
    │                                 anatomical projection, image and frame type, imaging metric, intent, imaging procedure code, physiologic state, frame datetime, contrast agent phase, synchronization,
    │                                 contrast/bolus, PET isotope, device, software version, clinical trial, ...)
    ├── value_selection.py            Selects a frame value: PerFrame, else Shared, else instance level
    ├── data_converter.py             DICOM-to-SPHN code mappings (SNOMED CT, UCUM, DCM)
    ├── data_store.py                 Collects the SPHN concepts and writes the JSON
    ├── sphn_schema_graph.py          Loads the SPHN RDF schema (rdflib)
    ├── snomed_ct_terminology.py      Loads the SNOMED CT hierarchy (concepts, parents, labels)
    ├── ucum_terminology.py           Loads the SPHN UCUM units and converts UCUM codes to SPHN UCUM identifiers
    └── sphn_concepts/                One pydantic model per SPHN concept
```

---

## Background documentation

- [Contrast-Agents.md](docs/Contrast-Agents.md): how contrast agents, their ingredients and administrations are represented.
- [Contrast-Agent-Trade-Names-and-Ingredients.md](docs/Contrast-Agent-Trade-Names-and-Ingredients.md): trade names and active ingredients of contrast agents.
- [Radiopharmaceuticals.md](docs/Radiopharmaceuticals.md): how radiopharmaceuticals, their radionuclides and administrations are represented.
- [BodyPosition.md](docs/BodyPosition.md): how the body position of the patient is extracted from DICOM (Patient Position, Patient Orientation, Patient Gantry Relationship and Patient Equipment Relationship) and mapped to SNOMED CT and DCM codes.
- [BodySite.md](docs/BodySite.md): how the SPHN BodySite, with its laterality, is derived per frame from the DICOM Anatomic Region Sequence, Primary Anatomic Structure Sequence, Body Part Examined and (Image, Frame) Laterality, including enhanced multi-frame instances, and linked to the SPHN ImagingProcedure.
- [Imaging-Procedure-Code.md](docs/Imaging-Procedure-Code.md): how the codes of the SPHN ImagingProcedure are derived from the DICOM Procedure Code Sequence, Requested Procedure Code Sequence, Performed and Scheduled Protocol Code Sequences and the ModalitiesInStudy, keeping the most specific SNOMED CT imaging procedure codes.
- [Physiologic-State.md](docs/Physiologic-State.md): how the subject physiologic state (resting, cardiac stress) and the cardiac procedural state code (reinjection, redistribution) of the SPHN PET ImagingFrame are extracted from the DICOM Patient Physiological State Sequence in the PerFrame and Shared functional groups.
- [Synchronization.md](docs/Synchronization.md): how the SPHN CardiacSynchronization and RespiratorySynchronization (method and signal source) of the SPHN CT, MR, PET and X-ray ImagingFrame are derived from the DICOM Cardiac and Respiratory Synchronization modules, or the Scan Options and Trigger Source or Type of legacy images, with an optional guess from the Series Description or Protocol Name (`guess_synchronization_from_text`).
- [Contrast-Agent-Phase.md](docs/Contrast-Agent-Phase.md): how the SPHN ContrastAgentContexts of the SPHN CT, MR and X-ray ImagingFrame link each SPHN ContrastAgentAdministrationEvent to its SPHN ContrastAgentPhase (timing code and localization) through the Contrast/Bolus Agent Number, and how the phase is derived from the DICOM Contrast/Bolus Agent Phase in the PerFrame and Shared Contrast/Bolus Usage Sequence, mapped to the SNOMED CT codes allowed by SPHN, with an optional guess from the Series Description for legacy images (`guess_contrast_agent_phase_from_series_description`).
- [Clinical-Trial-Study.md](docs/Clinical-Trial-Study.md): how the optional SPHN ClinicalTrialStudy is made from the DICOM Clinical Trial Protocol ID and Name, one per protocol and patient, linked to the stored SPHN ImagingProcedures (`add_clinical_trial_study`, off by default).
- [Frame-DateTime.md](docs/Frame-DateTime.md): how the start and end datetime of the SPHN ImagingFrame are derived from the DICOM Frame Acquisition DateTime and Duration (PerFrame and Shared Frame Content Sequence) or the Acquisition DateTime, Date, Time and Duration; only added when `add_only_unique_sphn_imaging_frames` is false.
- [Software-Version.md](docs/Software-Version.md): how the DICOM Software Versions of the SPHN ImagingDevice are split into the name and version of the SPHN Software with a lookup table of known vendor patterns (Siemens syngo, GE MR releases, GE CT build names, `<name>:<version>`, ...); other values are used as both name and version.
- [Intent.md](docs/Intent.md): how the SPHN Intent of the SPHN ImagingProcedure is derived from the DICOM Reason For Performed Procedure Code Sequence, the Reason for the Requested Procedure (code and free text) and the procedure descriptions, with keywords and diagnostic questions mapped to SNOMED CT intent codes.
- [Anatomical-Projection.md](docs/Anatomical-Projection.md): how the SPHN AnatomicalProjection of every frame is derived from DICOM (View Code Sequence, View Position, C-arm positioner angles, column angulation, Image Orientation (Patient) and Patient Orientation), including enhanced multi-frame instances.
- [Image-and-Frame-Type.md](docs/Image-and-Frame-Type.md): how the DICOM Image Type and Frame Type are converted to the SPHN ImagingFrame type value set.
- [Imaging-Metric.md](docs/Imaging-Metric.md): how the SPHN ImagingMetric of every frame (the physical quantity of the pixel values, with its unit) is derived from the DICOM Real World Value Mapping, the PET Units and SUV Type, and the Rescale Type, including enhanced multi-frame instances.
- [Pixel-and-Image-Dimensions.md](docs/Pixel-and-Image-Dimensions.md): how the SPHN ImageDimensions and PixelDimensions of every frame are extracted (Rows, Columns, Pixel Spacing, Slice Thickness and Spacing Between Slices), including enhanced multi-frame instances.
- [Whole-Slide-Imaging.md](docs/Whole-Slide-Imaging.md): design note on whole-slide microscopy in DICOM: the images of a series (volume, thumbnail, label, overview, optical paths), the resolution pyramid with one multi-frame instance per level and tiles as frames, the Total Pixel Matrix, Imaged Volume and Pixel Spacing attributes and their levels, the mapping to the SPHN ImageDimensions and the SDPI pathology extension, and the `[whole_slide_imaging]` configuration. The series and frames, the Focus Method, the Extended Depth of Field, the optical paths, the slide, tissue and staining, the sample retrieval, the cytology slides and the antibodies are implemented; probes and marker panels are not yet.
- [Sample-Processing.md](docs/Sample-Processing.md): how the SPHN SampleProcessing links its processing steps with `has_predecessor_list` (order of the steps, cycles, JSON output), how the class refers to itself (`from __future__ import annotations`, forward references) and what `model_rebuild()` does.
- [Supported_DICOM_SOP_Classes.md](docs/Supported_DICOM_SOP_Classes.md): the DICOM SOP Classes that can be processed, with their modality, IOD and SPHN ImagingSeries and ImagingFrame.

---

## License

This project is licensed under the **GNU General Public License v3.0 or later** (GPL-3.0-or-later). See [LICENSE](LICENSE).

## Author

Edwin ter Voert

---

### Keywords

Medical Imaging, Metadata, Imaging Data, Secondary Use, SPHN Framework, SPHN Connector, Semantic Interoperability, RDF Schema, FAIR Principles, DICOM, DICOMweb, Python, Ontology, International Standards, SNOMED CT, UCUM, DICOM DCM
