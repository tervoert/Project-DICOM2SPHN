# Tests

Two kinds of tests:

- **Unit tests** (`tests/unit/`, pytest). They run the readers on synthetic DICOM datasets that the tests build in code with pydicom. They need no Orthanc server and no patient data.
- **Regression comparison** (`tests/regression/`, a script). It compares the output of a full run on real data with a baseline output, so that a change in the code can be checked on real data.

## Running the unit tests

From the project folder:

```bash
python -m pytest
```

`pyproject.toml` sets up pytest: it collects the tests in `tests/` and puts `src/` and `tests/` on the Python path. The package does not have to be installed. pytest is in the conda environment, and in the `dev` dependency group of `pyproject.toml`.

Useful options:

```bash
python -m pytest tests/unit/test_contrast_agent_context.py   # One file
python -m pytest -k "PerFrame"                               # Tests whose name contains PerFrame
python -m pytest -rs                                         # Show why tests were skipped
```

### The SPHN schema, the SDPI schema and the terminologies

Most tests need the SPHN RDF schema, and some need the SDPI RDF schema (the pathology extension) or the SPHN UCUM or SNOMED CT terminology. These files are not in the repository (the SNOMED CT terminology has license restrictions). The tests find them like this:

1. the environment variables `DICOM2SPHN_SCHEMA`, `DICOM2SPHN_SDPI_SCHEMA`, `DICOM2SPHN_UCUM` and `DICOM2SPHN_SNOMED`, with the path of the file;
2. else the configuration file: `DICOM2SPHN_CONFIG`, or `config.toml` in the project folder. The tests read only the paths `[SPHN] sphn_rdf_schema_file_path`, `[SDPI] sdpi_rdf_schema_file_path` and `[SPHN.external_terminologies] ucum_file_path` and `snomed-ct-CH_file_path`.

The fixture `sphn_schema` is the SPHN schema alone. The fixture `sphn_sdpi_schema` is a separate graph with the SDPI schema added (`SPHNSchemaGraph.add_sdpi_schema`); a test that needs it is skipped when either file is not found.

A test that needs a file that is not found is skipped. Without any of the files, only the tests of the pure text and code logic run (the guesses from the Series Description, the software version split, ...).

The intent and imaging procedure code tests run with SNOMED CT if it is found, else without it. Some imaging procedure codes then have a different expected result, because without SNOMED CT the codes are not checked and more general codes are not removed.

The tests expect the SPHN schema 2027.1 (pre-release), the version that the code supports, and the SDPI schema 2027.2 (draft, `SDPI_dataset_2027_2_v01.ttl`), which imports it.

## Structure

```
tests/
├── conftest.py              Fixtures: the schema and terminologies, and make_context / context (a Context with a new DataStore),
│                            sdpi_context / sdpi_snomed_context (with the SDPI schema, without and with SNOMED CT)
├── synthetic.py             Builders for synthetic DICOM datasets (also whole_slide_instance / whole_slide_series,
│                            brightfield_optical_path / fluorescence_optical_path),
│                            and read_instance / read_frames / read_first_frame
├── unit/
│   ├── test_contrast_agent_context.py   ContrastAgentContext: events and phases linked by the Contrast/Bolus Agent Number
│   ├── test_contrast_agent_phase.py     ContrastAgentPhase: DICOM phase, Series Description guess, no contrast in the study
│   ├── test_radiopharmaceutical_usage.py PET: events per frame from the Radiopharmaceutical Usage Sequence
│   ├── test_frame_datetime.py           Start and end datetime of the frames
│   ├── test_imaging_metric.py           ImagingMetric (quantity and unit of the pixel values)
│   ├── test_number_of_slices.py         Number of slices (Number of Slices, stacks)
│   ├── test_synchronization.py          Cardiac and respiratory synchronization
│   ├── test_intent.py                   Intent of the imaging procedure
│   ├── test_imaging_procedure_code.py   Codes of the imaging procedure
│   ├── test_clinical_trial_study.py     ClinicalTrialStudy: the setting, protocol ID and name, several studies and protocols,
│   │                                    duplicate imaging procedures, JSON
│   ├── test_physiologic_state.py        Physiologic state and cardiac procedural state of PET frames
│   ├── test_whole_slide_imaging.py      Whole-slide images: [whole_slide_imaging] settings, instance selection, Total Pixel Matrix,
│   │                                    Imaged Volume check, Focus Method, Extended Depth of Field, the SDPI classes, and a series
│   │                                    through the processors with a fake DICOMweb client
│   ├── test_sample.py                   SPHN Sample, SampleProcessing (predecessors), StandardOperatingProcedure, QualityControlMetric
│   ├── test_medical_device.py           SPHN MedicalDevice and ImagingDevice
│   ├── test_schema_2027_conformance.py  Properties and cardinalities changed for the SPHN schema 2027.1
│   ├── test_sdpi_schema.py              Loading the SDPI schema ([SDPI] sdpi_rdf_schema_file_path)
│   ├── test_optical_path.py             Optical paths: SDPI OpticalPath, Illuminator, OpticalLens, OpticalFilter, the codes
│   │                                    the schema allows, filters of both groups, channels, deduplication, JSON
│   ├── test_specimen.py                 Slide, tissue and staining: SDPI HistologySlide, TissueSection, TissueBlock, Staining,
│   │                                    the stain substance table, the sample chain, deduplication over series, JSON,
│   │                                    Wright-Giemsa, the sample retrieval, the cytology rules and the optional
│   │                                    fallback collection date (setting and rules), preparation steps without a
│   │                                    Value Type or Specimen Identifier, the steps of all instances of a series,
│   │                                    and the fixation types (formalin, PAXgene)
│   ├── test_antibody.py                 SDPI Antibody and SPHN Protein: the marker table, RRID, clone and vendor, LOINC
│   │                                    immunostains, markers without an antibody or a target, secondary antibodies,
│   │                                    the EBER probe, the staining code, one Antibody per product, JSON; step 11:
│   │                                    immunostains without a target or a marker, p40, "None used", the antibodies
│   │                                    of HTA9_1 (NCIt codes, a text with a Clone), the two EpCAM clones
│   ├── test_output_file.py              Writing the output JSON: missing folders are created, an existing file is not overwritten
│   ├── test_connector_json.py           JSON form for the SPHN Connector: target_concept of the frames of a general imaging
│   │                                    series (only with SDPI), the clinical trial study in supporting_concepts
│   ├── test_patient_id.py               PatientID: no wildcards in -p, studies without the requested PatientID are skipped,
│   │                                    scripts/find_studies_without_patient_id.py (without a server), and the comments
│   │                                    in the patient list of scripts/run_patient_list.py
│   └── test_software_version.py         Software name and version
└── regression/
    └── compare_outputs.py   Semantic comparison of two output folders
```

### Writing a test

The `context` fixture gives a `Context` with the UCUM terminology, in UTC, with a new `DataStore` that is set up as for a study with one series (`SERIES` as Series Description) and one instance. `make_context(ucum=..., snomed=..., local_timezone=...)` makes one with other settings. Each test gets a new context, so a test can change the options (for example `context.guess_contrast_agent_phase_from_series_description = True`).

A typical frame-level test builds a dataset, runs the instance and frame readers, and checks a value of the data store per frame:

```python
from synthetic import dataset, multiframe, read_frames

def test_example(context):
    ds = multiframe("CT", pydicom.uid.EnhancedCTImageStorage, 2, shared=dataset(...), perframe=[...])
    assert read_frames(ds, context, lambda store: store.sphn_imaging_metric) == [...]
```

Synthetic test data is built in the test code. Do not add real patient data (DICOM files or outputs) to the repository.

## Regression comparison on real data

1. Make a baseline output with the code before the change (for example a git worktree of the last commit), and a new output with the changed code, on the same patients:

   ```bash
   python scripts/run_patient_list.py scripts/patient_ids_subset.txt -c config.toml --jobs 4 --output_dir output/baseline --log_dir logs/baseline
   python scripts/run_patient_list.py scripts/patient_ids_subset.txt -c config.toml --jobs 4 --output_dir output/new --log_dir logs/new
   ```

2. Compare them:

   ```bash
   python tests/regression/compare_outputs.py output/baseline output/new
   ```

   The script compares the content per patient. It resolves the references between the concepts and ignores the generated ids, the order of lists and the extraction datetime. It prints the patients that differ, with a few of the differing items, and exits with 1 if a patient differs.

   - `--ignore sphn:hasStartDateTime sphn:hasEndDateTime`: ignores properties that are expected to change.
   - `--convert-2026-to-2027`: converts a baseline made for the SPHN schema 2026.1 to the structure of 2027.1 (ContrastAgentContext, and lists of active ingredients and of PET radiopharmaceutical events) before the comparison.

The outputs and logs stay in `output/` and `logs/`, which git ignores.
