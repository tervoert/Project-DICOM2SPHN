# CLAUDE.md

Guidance for Claude sessions in this repository (desktop app, VS Code or terminal).

## The project

DICOM2SPHN reads imaging metadata from a DICOMweb server (PACS) and writes JSON for the SPHN Connector, which turns it into RDF of the **SPHN RDF schema 2027.1 (pre-release)**. See [README.md](README.md).

The pathology extension **SDPI** (release 2027.2, draft) adds whole-slide imaging, tissue samples, microscope optics, staining and biomarker results. The classes for the whole-slide series and frame, optical paths, slide, tissue block and section, staining and antibody are implemented in `sdpi_concepts/` (the antibody target is an SPHN Protein in `sphn_concepts/`). **Not implemented**: Probe, Marker Panel, Molecular Test, Molecular Test Result and Variant Finding. The SDPI schema is optional (`[SDPI]` in `config.toml`). The state of each step is in [docs/SDPI-Implementation-Brief.md](docs/SDPI-Implementation-Brief.md).

## Layout

```
src/dicom2sphn/
├── dw_*_processor.py        Walk Patient → Study → Series → Instance → Frame over DICOMweb
├── dicom_*_reader.py        Read one DICOM module or topic into the data store
├── data_store.py            Holds the SPHN concept objects of the current patient
├── data_converter.py        DICOM values → SPHN codes, quantities, units
├── sphn_concepts/           One pydantic class per SPHN concept (sphn_<snake_case>.py)
├── sdpi_concepts/           One pydantic class per SDPI concept (sdpi_<snake_case>.py, class SDPI<ClassName>)
├── sphn_schema_graph.py     Loads the SPHN RDF schema (rdflib), value set and code checks, namespaces
├── snomed_ct_terminology.py, ucum_terminology.py
└── import_config_settings.py  Reads config.toml
tests/                       See tests/README.md
docs/                        One design note per topic
```

## Commands

The conda environment is in the project folder: `conda activate .\.conda`.

```powershell
python -m pytest              # unit tests (needs no PACS, see tests/README.md)
ruff check src tests          # lint; the config is in pyproject.toml
```

Ruff is not installed in `.conda`. When no `ruff` command is found, say that the lint did not run; do not install packages into the environment without asking.

Run both before you say a change is done. Tests that need the schema or a terminology are skipped when the file is not found; run with `-rs` to see what was skipped, and say so in your report.

## How an SPHN concept class looks

Follow the existing classes, e.g. `sphn_concepts/sphn_sample_processing.py` and `sphn_concepts/sphn_imaging_series.py`:

- A pydantic model derived from `SPHNConcept` (or from the Python class of the SPHN parent, as `SPHNComputedTomographyImagingSeries(SPHNImagingSeries)`).
- One field per schema property, named `has_<snake_case>`, with `_list` for 0:n / 1:n, and a comment with the cardinality and the range: `# (0:n) SPHN Sample`.
- `sphn_schema: SPHNSchemaGraph` and `id: str = Field(default_factory=lambda: generate_id())`.
- `field_validator`s: lists are non-empty or `None`, items have the right type, strings pass `is_valid_string`, value set members are checked against the schema graph.
- `__eq__` compares the content, with `UnorderedList(...)` for lists. The generated `id` is not compared.
- `get_json_dict(content, source_concept_id, write_target_concept)` returns a reference `{"id": ...}` and adds the instance once to the subject list in `content`. Property keys are written with `<NAMESPACE>.<property>.n3(self.sphn_schema.namespace_manager())`; values in alphabetical order of the property.
- A class that refers to itself needs `Model.model_rebuild()` at the end of the module (see [docs/Sample-Processing.md](docs/Sample-Processing.md)).
- Methods have a header comment `# Edwin YYYY-MM-DD` with the date of the change, as in the existing code.

Cardinalities, ranges and value sets come from the schema (TTL), not from memory. When the schema and a doc disagree, the schema wins; tell the user about the difference.

## Rules

- **No real patient data in the repository**: no DICOM files, outputs or logs. Tests build synthetic DICOM datasets in code (`tests/synthetic.py`). Downloaded test data (e.g. IDC whole-slide images) stays outside the repository folder.
- **No code workarounds for units missing from SPHN UCUM** (e.g. `{propcounts}`, `ml/100ml`): SPHN will add them. A warning for these units is expected.
- **The SPHN schema file is the official pre-release** `sphn_rdf_schema_pre2027-1.ttl` (path in `config.toml`). Do not use `sphn_rdf_schema_2027_1_prerelease.ttl` from the SDPI docs folder: Dataset2RDF regenerated it and it has 45 extra triples (`sphn:Probe_type`, `sphn:OpticalFilter_type`), a known tool issue reported to SPHN.
- **Files outside the repository are read-only** for Claude: the SDPI workbook (`.xlsx`), the draw.io diagrams and the TTL files in `C:\Users\Edwin\myData\UZH\BMI2\Project-Pathology\SDPI - docs - 2026-12-18\`. The user edits them. Read them with read-only tools; never save them.
- **One Claude session edits `src/` and `tests/` at a time.** Other sessions on this computer work on the docs and the SDPI design; check `git status` before you start and do not overwrite changes you did not make.
- **Commit or push only when the user asks.** Branch `master`. Commit messages are one sentence in the past tense that names the files or the feature, e.g. "Added the SPHN Sample, SampleProcessing and MedicalDevice concepts and aligned the concepts with SPHN 2027.1".
- Keep the docs in step with the code: when you implement something a doc calls "not implemented" or "proposed", update that doc (e.g. "Current state in DICOM2SPHN" in [docs/Whole-Slide-Imaging.md](docs/Whole-Slide-Imaging.md)).

## Writing style for docs and comments

English, short sentences, plain words. Say what is true now and what is not done or not verified. Docs link to each other with relative links; check that the links and anchors resolve after an edit.

## Where the design is

| Topic | Doc |
|---|---|
| Whole-slide DICOM, pyramid, mapping to SPHN, SDPI attribute table, `[whole_slide_imaging]` config | [docs/Whole-Slide-Imaging.md](docs/Whole-Slide-Imaging.md) |
| Staining, antibody, probe, marker panel, molecular test and result, marker database | [docs/Staining-and-Markers.md](docs/Staining-and-Markers.md) |
| Sample Processing predecessors and `model_rebuild()` | [docs/Sample-Processing.md](docs/Sample-Processing.md) |
| Image and pixel dimensions | [docs/Pixel-and-Image-Dimensions.md](docs/Pixel-and-Image-Dimensions.md) |
| Supported SOP classes | [docs/Supported_DICOM_SOP_Classes.md](docs/Supported_DICOM_SOP_Classes.md) |
| Clinical trial study (all image types), `add_clinical_trial_study` | [docs/Clinical-Trial-Study.md](docs/Clinical-Trial-Study.md) |
| Plan and state of the SDPI implementation, decisions, test data | [docs/SDPI-Implementation-Brief.md](docs/SDPI-Implementation-Brief.md) |
