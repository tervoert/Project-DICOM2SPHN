# SPHN Connector test

This document describes how to test the DICOM2SPHN output with the SPHN Connector, for a project with the SPHN schema 2027.1 (pre-release) and the SDPI schema 2027.2 (draft).

**State on 2027-01-02:** the JSON format was checked on the development computer, without the Connector. Two errors were found and are fixed since step 12 (2027-01-01), see [Known errors](#known-errors). All output files of step 12 are valid against the JSON schemas. The first run in the Connector (release 2.2.2, on the workstation) passed for 6 patients, with files made before step 12, see [Results of the first run](#results-of-the-first-run-2026-12-31). It found one error in the Connector: the type of the imaging frame is lost. Files made with step 12 were **not uploaded yet**; what is still open is listed in [Still open](#still-open).

## What the Connector does

| Step | What it checks |
|---|---|
| Create project | The project schema imports exactly the uploaded SPHN schema version. The Connector then builds the JSON schema, the RML mapping (JSON to RDF) and the SHACL rules |
| Pre-check / De-ID | The JSON file against the JSON schema |
| Integration | Makes the RDF |
| Validation | The RDF against the SHACL rules, with the external terminologies |

## Checked without the Connector

The JSON schema was built with the schema generator of the Connector (source code of 2026-11-13, `lib/rml_generator.py`; the only differences from release 2.2.2 are two comment lines). `pyoxigraph` and the database class were replaced by small stand-ins. As a control, the same set-up gave exactly the JSON schema that the Connector ships for SPHN 2026.1, apart from the description texts, which were not compared.

The output files were then compared with the new JSON schemas, with a small validator written for the keywords that these schemas use:

| Files | Project | Valid |
|---|---|---|
| 97 radiology patients (step 6, 2026-12-23) | SPHN only | 97 of 97 |
| 97 radiology patients (step 6, 2026-12-23) | SPHN + SDPI | 83 of 97 |
| 387 whole-slide patients (step 10) | SPHN + SDPI | 350 of 387 |
| 394 whole-slide patients (step 11; 396 files, 2 patients also with the fallback date) | SPHN + SDPI | 358 of 396 |
| 394 whole-slide patients (step 12, 2027-01-01) | SPHN + SDPI | 394 of 394 |
| 97 radiology patients (step 12), setting `add_clinical_trial_study` off | SPHN + SDPI | 97 of 97 |
| 97 radiology patients (step 12), setting on | SPHN + SDPI | 97 of 97 |
| 97 radiology patients (step 12), setting on | SPHN only | 97 of 97 |

Before step 12, all files that are not valid have the same single error, the target concept described below. The files with a clinical trial study (13 patients of step 9, setting on) have the second error. With the code of step 12, all files are valid. The codes with the coding system `UniProtKB` are accepted by the JSON schema.

The RDF, the SHACL rules and the terminologies need the Connector, see [Results of the first run](#results-of-the-first-run-2026-12-31).

## Known errors

Both errors are **fixed in the code** since [step 12 of the brief](SDPI-Implementation-Brief.md#12-json-format-for-the-sphn-connector-done-2027-01-01) (2027-01-01). The new output files are valid against the JSON schemas (table above). Files made before step 12 still have the errors. The upload of the new files to the Connector is not done yet.

### Imaging frames need a target concept

In a project with SDPI, *has imaging frame* of the general `sphn:ImagingSeries` can point to two classes: `sphn:ImagingFrame` and its child `sdpi:WholeSlideImagingFrame`. The Connector then requires the field `target_concept` in each frame. Before step 12, DICOM2SPHN did not write it (`get_json_dict` in `sphn_concepts/sphn_imaging_series.py`).

- **Affected:** patients with a general `sphn:ImagingSeries`. The CT, MR, PET, X-ray and whole-slide series are not affected.
- **Fix:** `sphn_imaging_series.py` writes the `target_concept` of the frame, but only when the SDPI schema is loaded (`sphn_schema.has_sdpi_schema()`). Without SDPI the field is not allowed.

### The clinical trial study is in the wrong place

Before step 12, DICOM2SPHN wrote `sphn:ClinicalTrialStudy` in `content`. The Connector expects it in `supporting_concepts`, because nothing on the level of the patient points to it. This is only the case when `add_clinical_trial_study` is on (default: off).

- **Fix:** `generate_json_string_for_sphn_connector` in `data_store.py` writes the trials in `supporting_concepts`, after `content`, and only when there is a trial. The Imaging Procedures stay in `content`; the trial refers to them by `id`.

## Results of the first run (2026-12-31)

Project `sdpi-test-01`, SPHN 2027.1 and SDPI, the six patients of the list below without `C3N-02672`, made with the code before step 12.

| Check | Result |
|---|---|
| JSON schema of the Connector | Identical to the one built on the development computer |
| Pre-check, integration and validation | All 6 patients passed, 0 errors |
| SHACL report | Empty for all 6 patients: no errors, warnings or infos |
| "Patients with warnings": 6 | Only because terminologies in the import list were not uploaded. This was expected |
| Codes | All 49 different codes of the 6 patients exist in the uploaded SNOMED CT, UCUM and DCM files |
| JSON compared with the RDF, every value and link | All are there, **except the type of the imaging frame**. No link points to a missing instance |

The Connector adds the links to the patient and the data provider, and the schema version. That is normal.

### The type of the imaging frame is lost (error in the Connector)

*has type* of the imaging frame (e.g. `Derived`, `Primary`, `Volume`) is in the JSON, but not in the RDF. All 20 frames of the 6 patients lost it: CT, PET and whole-slide. There is **no error or warning**, because the property is optional (0:n).

- **Cause:** `map_value_set` in `lib/rml_generator.py` of the Connector always writes the reference `sphn:hasType.iri`. This works for one value. A property with a list (0:n) needs `sphn:hasType[*].iri`. Lists of other kinds do get the `[*]`.
- **Not an SDPI problem:** the mapping of SPHN 2027.1 alone has the same reference. In SPHN 2026.1 the property is also a list.
- **DICOM2SPHN is correct:** the JSON schema of the Connector requires the list. No change in our code.
- **Not tested:** the fix itself, because it has to be made in the Connector. A report for the Connector team is drafted, not sent.

### Still open

- The SHACL rules were only tested with correct data. A patient with a deliberate error would show that an error is found.
- `C3N-02672` (general imaging series) and a patient with a clinical trial study, after step 12.
- The type of an optical filter: the filters of `HTA7_940` are in the RDF, but DICOM2SPHN does not write their type yet (known issue of Dataset2RDF). This property is also a list (0:n).

## Files to upload

| Field or type | File |
|---|---|
| `sphn_schema` | `sphn_rdf_schema_pre2027-1.ttl` (the official pre-release, not the copy in the SDPI docs folder) |
| `project_specific_schema` | `SDPI_dataset_2027_2_v01.ttl` |
| External Terminology | SNOMED CT CH 2025-12-07, UCUM 2026-1 and DCM 2025e. The files are in the `sphn-terminologies` folder |

- The SDPI schema imports `sphn/2027/1`, which is the version of the SPHN file. The two files fit together.
- In the checked whole-slide files (up to 1.2 MB), all codes with an IRI are from SNOMED CT, UCUM and DCM. The other terminologies in the import list can be left out for this first test. NCIT is in the import list of SDPI, but the file is not on the development computer.

## Test patients

Use public test data only.

| Patient | Output | Why |
|---|---|---|
| `Pediatric-CT-SEG-354` | radiology | CT with contrast agent: a small file without SDPI concepts |
| `TCGA-J2-A4AE` | radiology | PET/CT with radiopharmaceutical and contrast agent |
| `MSB-04347` | step 11 | One slide with one staining: the smallest SDPI test |
| `AN000000260` | step 10, WG-26 | Tissue section and sample processing |
| `HTMCP-03-06-02026` | step 11 | 13 slides, 10 antibodies with UniProtKB targets |
| `HTA7_940` | step 10 | Multiplexed fluorescence: 36 stainings, 19 antibodies |
| `C3N-02672` | step 10 | Slides, CT and general imaging series. **Expected to fail** until the target concept is fixed |

## Steps with the script

[scripts/run_sphn_connector_test.py](../scripts/run_sphn_connector_test.py) does all the steps below:

```powershell
python scripts/run_sphn_connector_test.py --url https://my-server:1443 --project sdpi-test-01 --file_list output/sphn-connector-tests/files.txt
```

- The file list has one DICOM2SPHN output file per line. The schemas and terminologies come from `config.toml`; the DCM file is taken from the folder of the UCUM file.
- The script shows what it will upload and asks for a confirmation. Then it asks for the user name and the password, which are not shown and not saved.
- When the computer does not trust the certificate of the Connector, the script shows its fingerprint first. Compare it with the one on the Connector itself: `openssl s_client -connect localhost:1443 </dev/null | openssl x509 -noout -fingerprint -sha256`.
- It stops when the project already exists. It deletes and resets nothing.
- The results are in `output/sphn-connector-tests/<project>/<date>`: status, logs, validation report, JSON schema and RDF. With `--results_only`, it gets them again from an existing project.

The script was tested against a small mock server and used for the first real run on 2026-12-31.

## Steps by hand

The names are the endpoints on the API page of the Connector.

1. `/Create_project`: a new project, e.g. `sdpi-test-01`, output format Turtle, with the two schema files. Leave `do_not_restrict_unit` off. Set `data_provider_id` to `CHE_888_888_888`, the test data provider in the output files.
2. `/Get_json_schema`: download it, to compare it with the one that was built on the development computer.
3. `/Upload_external_files`: type "External Terminology", the three files.
4. `/Ingest_json`: one file per patient. The `patient_id` is an internal number, e.g. `sdpi-test-01-1`. It should not be the pseudo identifier of the patient.
5. `/Start_pipeline` for the first patient only. When it is ready, load the others.
6. `/Get_status`, `/Get_logs` and `/Get_qc_report`: the result per step.
7. `/Download_data`: the RDF files.

Do not upload a de-identification configuration in this test, so that the dates stay the same and can be compared.

## What to check in the RDF

All points were checked in the first run.

- [x] The numbers of slides, stainings and antibodies are the same as in the JSON.
- [x] Whole-slide series and frames have the SDPI class, not the SPHN parent class.
- [x] Slide → tissue section → sample processing is connected.
- [x] A staining is connected to its tissue section when the file has one (`AN000000260`), and an antibody to its target protein.
- [x] The `UniProtKB` code is an `sphn:Code` with identifier and coding system.
- [x] SNOMED CT, UCUM and DCM codes are found in the terminologies.
- [x] Every SHACL message is listed, with its cause: DICOM2SPHN, the SDPI schema, the SPHN schema or the test data. Messages on units that are missing in SPHN UCUM are expected.
