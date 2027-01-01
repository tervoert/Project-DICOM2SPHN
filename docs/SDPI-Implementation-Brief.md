# Implementation brief: whole-slide imaging and the SDPI classes

This is the plan for implementing the whole-slide imaging (WSI) support and the Python classes of the SDPI pathology extension in DICOM2SPHN. It was written on 2026-12-21 for the Claude session that implements it; read [CLAUDE.md](../CLAUDE.md) first. Steps 1 to 5 are done (2026-12-22), step 6 (check with real data), step 7 (optional fallback collection date), step 8 (preparation steps without a Value Type) and step 9 (clinical trial study, for all image types) on 2026-12-23. Step 10 (antibody, probe and marker panel) is done on 2026-12-23: the Antibody is built, the Probe and the Marker Panel are not. Step 11 (gaps found with new IDC slides) is planned and done on 2026-12-31. Step 12 (two errors in the JSON for the SPHN Connector) is planned on 2026-12-31 and done on 2027-01-01.

## Goal

DICOM VL Whole Slide Microscopy instances (modality `SM`) become:

- one SDPI Whole Slide Imaging Series per DICOM series, with its optical paths, focus method, extended depth of field and slide;
- one SDPI Whole Slide Imaging Frame per selected pyramid level (not per tile);
- the slide, the tissue section and block, and the staining, as far as the Specimen module describes them.

Before step 2 a whole-slide instance gave one SPHN ImagingFrame per tile, and none of the WSI attributes was read (for the state now see "Current state in DICOM2SPHN" in [Whole-Slide-Imaging.md](Whole-Slide-Imaging.md#current-state-in-dicom2sphn)).

## Sources

| What | Where |
|---|---|
| Design of the mapping, the DICOM attribute table and the configuration | [Whole-Slide-Imaging.md](Whole-Slide-Imaging.md) |
| Staining, antibody, probe, marker panel, molecular test and result | [Staining-and-Markers.md](Staining-and-Markers.md) |
| Sample Processing predecessors, `model_rebuild()` | [Sample-Processing.md](Sample-Processing.md) |
| SDPI schema (classes, properties, cardinalities, value sets) | `C:\Users\Edwin\myData\UZH\BMI2\Project-Pathology\SDPI - docs - 2026-12-18\SDPI_dataset_2027_2_v01.ttl` |
| SDPI dataset workbook (descriptions, standards, value sets) | `...\SDPI - docs - 2026-12-18\SPHN-v2027-1-prerelease-template-and-SDPI-dataset_2026-12-18_v06.xlsx` |
| SPHN schema | the official `sphn_rdf_schema_pre2027-1.ttl`, path in `config.toml` |
| Test data | 1. The DICOM WG-26 (Pathology) connectathon and sample data on the Orthanc server of `config.toml`; patient lists in `scripts/patient_ids_wsi.txt` and `scripts/patient_ids_wsi_subset.txt` (git-ignored, see [below](#test-data-on-orthanc)). The same files are on the Orthanc workstation. 2. Slides of eight collections of the NCI Imaging Data Commons (IDC) on the same Orthanc server, all there since 2026-12-22: CPTAC-LUAD, `TCGA-38-4628`, `HTMCP-01-16-00266`, `HTA12_1`, `HTA7_940` and three blood and bone marrow smears (see [step 5](#5-sample-retrieval-and-cytology-slides-done-2026-12-22)); patient list in `scripts/patient_ids_wsi_idc.txt` (git-ignored, see [Other IDC collections](#other-idc-collections)). 3. Slides of 7 more IDC patients, since 2026-12-31 (see [More IDC slides](#more-idc-slides-added-2026-12-31)) |

The files in the SDPI docs folder are read-only: the user edits them. The TTL is the reference for the classes; when it and a doc disagree, report it to the user instead of choosing.

## The SDPI classes

From `SDPI_dataset_2027_2_v01.ttl` (namespace `sdpi:` = `https://biomedit.ch/rdf/sphn-schema/sdpi#`, individuals `sdpi-individual:` = `https://biomedit.ch/rdf/sphn-schema/sdpi/individual#`). New properties are in `sdpi:`, inherited ones stay in `sphn:`. Check the cardinalities against the TTL when you implement a class; the workbook may have changed.

| SDPI class | Parent | Own properties (cardinality) |
|---|---|---|
| Whole Slide Imaging Series | sphn:ImagingSeries | sdpi:hasExtendedDepthOfField 0:1, sdpi:hasFocusMethodCode 0:1, sdpi:hasOpticalPath 0:n, sdpi:hasSlide 0:1 |
| Whole Slide Imaging Frame | sphn:ImagingFrame | none |
| Extended Depth Of Field | sdpi:SDPIConcept | sdpi:hasNumberOfFocalPlanes 0:1, sdpi:hasFocalPlaneSpacing 0:1 |
| Optical Path | sdpi:SDPIConcept | sphn:hasDescription 0:1, sdpi:hasIlluminationTypeCode 0:n, sdpi:hasIlluminator 0:1, sdpi:hasOpticalLens 0:n, sdpi:hasOpticalFilter 0:n |
| Illuminator | sdpi:SDPIConcept | sphn:hasTypeCode 0:1, sdpi:hasColorCode 0:n, sdpi:hasWavelength 0:1 |
| Optical Lens | sdpi:SDPIConcept | sphn:hasTypeCode 0:1, sdpi:hasOpticalMagnification 0:1, sdpi:hasNumericalAperture 0:1 |
| Optical Filter | sdpi:SDPIConcept | sphn:hasType 0:n, sdpi:hasOpticalPathLocation 0:1, sdpi:hasCentralWavelength 0:1, sdpi:hasCutOnWavelength 0:1, sdpi:hasCutOffWavelength 0:1 |
| Histology Slide | sdpi:SDPIConcept | sphn:hasIdentifier 0:n, sphn:hasTypeCode 0:1, sdpi:hasBarcode 0:1, sphn:hasDescription 0:1, sphn:hasSample 0:n, sphn:hasAdministrativeCase 0:1, sphn:hasSubjectPseudoIdentifier 1:1, sphn:hasSourceSystem 1:n |
| Tissue Block | sphn:Sample | sdpi:hasNumberOfTissueSections 0:1 |
| Tissue Section | sphn:Sample | sdpi:hasLevel 0:1, sphn:hasSliceThickness 0:1 |
| Staining | sphn:SampleProcessing | sdpi:hasAntibody 0:n, sdpi:hasProbe 0:n, sdpi:hasMarkerPanel 0:1, sphn:hasMedicalDevice 0:1 |
| Antibody, Probe, Marker Panel | sdpi:SDPIConcept | see the TTL and [Staining-and-Markers.md](Staining-and-Markers.md) |
| Molecular Test | sphn:LabTest | see the TTL |
| Molecular Test Result | sphn:LabResult | see the TTL |
| Variant Finding | sdpi:SDPIConcept | sdpi:hasVariant 1:1, sdpi:hasAlleleFrequency 0:1 |

Value sets in `sdpi:`: `sdpi:OpticalFilter_opticalPathLocation` (Light Path, Image Path) and `sdpi:MolecularTestResult_compartment` (Tumor, Stroma, Immune Infiltrate).

**Known schema issue.** Optical Filter *has type* and Probe *has type* point to `sphn:OpticalFilter_type` and `sphn:Probe_type`. Because of a Dataset2RDF bug (reported to SPHN on 2026-12-19), these value sets are only in the regenerated SPHN file, not in the official SPHN schema that the code loads. With the official schema plus the SDPI TTL the value set check for these two properties finds no members. Do not load the regenerated SPHN file to get around it. Decision (2026-12-22): Optical Filter *has type* is left out until SPHN fixes the schema; a filter type other than "No filter" gives a warning. Ask the user again before you implement Probe *has type*.

## Decisions already made

- **One frame per pyramid level**, not per tile. By default only the base level of the `VOLUME` images; see the `[whole_slide_imaging]` configuration in [Whole-Slide-Imaging.md](Whole-Slide-Imaging.md#configuration). `LABEL` and `OVERVIEW` images are off by default, because the slide label can show patient identifiers.
- **Image dimensions** come from the Total Pixel Matrix (Columns, Rows, Focal Planes), not from the tile Rows and Columns. Pixel dimensions from the Pixel Measures as today. The Imaged Volume is only checked, with a warning when it does not match Total Pixel Matrix × Pixel Spacing; it is not stored.
- **Focus method and optical paths are on the series**, although DICOM has them per instance. Collect them over the instances of the series; when instances disagree, log a warning.
- **Optical paths may be deduplicated by their content**; the Optical Path Identifier (0048,0106) is only used internally to match items.
- **Focus method stays SNOMED-coded**: `AUTO` → 570101010000100 |Automated technique| (a Swiss extension concept), `MANUAL` → 362943005 |Manual method|. The user rejected a qualitative Auto/Manual value set.
- **Staining is a Sample Processing**; the slide stainer is a Medical Device (*has medical device*), not a Lab Analyzer.
- **Dimensionless quantities** (magnification, numerical aperture) use the unit `{#}`, as SPHN advised.
- **"No filter" gives no Optical Filter** (2026-12-22): a filter type code DCM 111609 |No filter| in the light path or image path group does not create an Optical Filter for that group.
- **The full specimen chain is mapped** (2026-12-22), not only the staining: Sample → Tissue Block → Tissue Section → Staining, as far as the preparation steps state it. A **Tissue Block is only created for a specimen whose container is a tissue cassette** (SCT 434464009). The sampling method "Block sectioning" alone is not enough: in the HTAN slides its parent is the whole collected specimen (see [Other IDC collections](#other-idc-collections)). Without a cassette the parent stays a general SPHN Sample.
- **Samples only with a collection date** (2026-12-22): *has collection datetime* is required (1:1) for every Sample. The Tissue Section and its parent samples are created only when a collection step of the specimen has a DateTime of processing (DCM 111702). All samples of the chain get the earliest of these dates. Without it they are left out with a warning; the Histology Slide and the Stainings are still created, the Stainings without an input sample. Step 7 adds an optional exception.
- **Optional fallback collection date** (2026-12-23, implemented in step 7): a setting, off by default, gives samples without a collection date a fixed artificial date such as 1800-01-01. The study, series, acquisition or scan date is never used: a slide can be scanned years after the collection, so that date would be wrong but look plausible. See [step 7](#7-optional-fallback-collection-date-done-2026-12-23).
- **Staining code from the stain substances** (2026-12-22): hematoxylin with water or spirit soluble eosin → 104210008 \|Hematoxylin and eosin stain method\|. One other substance of DICOM CID 8112 "Specimen Stain" → the SNOMED CT staining method of the same name, from a fixed table of 191 substances (e.g. 406951002 silver stain → 117041003 \|Silver stain method\|). Several substances that are not H&E or Wright-Giemsa, the 26 substances without a method of the same name, texts and LOINC codes give no code, with a warning.
- **Wright-Giemsa** (2026-12-22): a staining step with exactly the two substances Wright stain (373682001) and Giemsa stain (373646006) → 104215003 \|Wright-Giemsa stain method (procedure)\|. One of the two alone keeps its own method from the table.
- **Material type of a liquid-based cytology slide** (2026-12-22): it comes from the preparation technique, not from the specimen type in the file. A slide made with a liquid-based technique (SCT 726444000 or a descendant, e.g. ThinPrep) gives an SPHN Sample with 430346005 \|Liquid based cytologic material (specimen)\|, also when the file says "Tissue specimen".
- **A specimen and its parent with the same identifier are two samples** (2026-12-22): when a sampling step gives its own Specimen Identifier as the Parent Specimen Identifier, the parent and the child are still two samples, linked by the sampling step. Both get the same *has identifier*.
- **EDTA without an embedding medium is not a Tissue Section** (2026-12-22): a slide with EDTA (SCT 69519002) as fixative, without an embedding medium, a specimen type or a sampling method, gives an SPHN Sample without *has material type code*. With an embedding medium it stays a Tissue Section (EDTA also decalcifies bone).
- **A collection method makes a step a collection step** (2026-12-22): a preparation step with the content item 17636008 \|Specimen collection\| counts as a collection step, also when the Processing type is missing.

## Steps

Do the steps in order. In a finished step, "Done" says what was built and what was found; the text after "The plan was" is the plan as it was written before, so "today" and "not yet" there mean the time before the step. Each step ends with tests, `python -m pytest` green (and `ruff check src tests`, where Ruff is available), the docs updated, and a short report to the user. Commit only when the user asks.

### 1. Load the SDPI schema (done 2026-12-22)

Done:

- `SDPI`, `SDPI_IND` (and `SPHN_ONTOLOGY`, `SDPI_ONTOLOGY`) in `sphn_schema_graph.py`. `SPHNSchemaGraph.add_sdpi_schema(path)` parses the SDPI TTL into the graph of the SPHN schema; `has_sdpi_schema()` and `get_sdpi_version()` tell whether and which version was added. The SDPI file must have an `owl:versionIRI` and import the loaded SPHN version with `owl:imports`, else the program stops at start-up. The SPHN prefixes are kept (the SDPI file binds the empty prefix to `sdpi#`).
- The configuration key, chosen by the user: `[SDPI] sdpi_rdf_schema_file_path` (optional), in `import_config_settings.py` and `config-example.toml`.
- Tests: `tests/unit/test_sdpi_schema.py`, the fixtures `sdpi_schema_path` and `sphn_sdpi_schema` (environment variable `DICOM2SPHN_SDPI_SCHEMA`, else `config.toml`), [tests/README.md](../tests/README.md).
- Folder of the SDPI classes, chosen by the user: `src/dicom2sphn/sdpi_concepts/sdpi_<snake_case>.py`, classes `SDPI<ClassName>`. The folder is created with the first class in step 2.

The plan was:

- Add the namespaces `SDPI` and `SDPI_IND` to `sphn_schema_graph.py` (next to `SPHN`, `SPHN_IND`).
- Add an optional configuration key for the SDPI TTL file, and parse it into the same graph as the SPHN schema. Without it, the WSI series stay general SPHN ImagingSeries/ImagingFrame as today. Propose the key name to the user (e.g. `[SDPI] sdpi_rdf_schema_file_path`) and add it to `config-example.toml`.
- Tests: find the SDPI TTL like the other files (environment variable, e.g. `DICOM2SPHN_SDPI_SCHEMA`, else `config.toml`) and skip when it is not found. Update [tests/README.md](../tests/README.md).
- Decide with the user where the SDPI classes go. Proposal: `src/dicom2sphn/sdpi_concepts/sdpi_<snake_case>.py`, class names `SDPI<ClassName>`, so they are apart from the SPHN classes.

### 2. Whole Slide Imaging Series and Frame (done 2026-12-22)

Done:

- `sdpi_concepts/`: `SDPIConcept` (base class), `SDPIWholeSlideImagingSeries(SPHNImagingSeries)` with *has focus method code* and *has extended depth of field*, `SDPIWholeSlideImagingFrame(SPHNImagingFrame)` and `SDPIExtendedDepthOfField`. They need the SDPI schema. The focus method code is checked against the codes the SDPI schema allows.
- `dicom_whole_slide_imaging_reader.py`: the selection of the instances, the Total Pixel Matrix, the Imaged Volume check, the focus method and the extended depth of field. Wired into the series, instance and frame processors. Without the SDPI schema the same selection applies, with general SPHN ImagingSeries and ImagingFrames (decided by the user).
- The `[whole_slide_imaging]` options in `import_config_settings.py`, `Context` and `config-example.toml`, with all seven image types (decided by the user). The base level is the largest Total Pixel Matrix per pyramid, not Image Type value 4.
- Metadata requests: a second QIDO-RS with `includefield` for the whole-slide series, then WADO-RS metadata only for the selected instances. An instance that the server lists but whose metadata gives an error (HTTP 404, seen on Orthanc for patient `PX7832548325932`) is skipped with a warning.
- Concatenations: some scanners split one pyramid level into several instances (Concatenation UID (0020,9161)). Only the first part (In-concatenation Number (0020,9162)) is converted.
- Measured on 2026-12-22 for patient `PID_666` (6 series; three with 46 instances, three with 189 to 198): the instances are concatenations, 11 per series at full size. Before the concatenation rule every part of the base level was converted: 407 instances in 4 min 3 s. With it: 66 instances (11 per series) in 1 min 19 s; the QIDO-RS of a series took 0.4 to 3.7 s. What separates the 11 full-size concatenations of a series (e.g. focal planes) was not checked. Patient `PX7832548325932` (Aperio): 4 series, one frame each, in 10 s.
- Tests: `tests/unit/test_whole_slide_imaging.py` and `whole_slide_instance` / `whole_slide_series` in `tests/synthetic.py`.
- Docs: [Whole-Slide-Imaging.md](Whole-Slide-Imaging.md#current-state-in-dicom2sphn), [Supported_DICOM_SOP_Classes.md](Supported_DICOM_SOP_Classes.md), [README.md](../README.md), [tests/README.md](../tests/README.md).

The plan was:

- `SDPIWholeSlideImagingSeries(SPHNImagingSeries)` and `SDPIWholeSlideImagingFrame(SPHNImagingFrame)`, like the CT/MR/PET/X-ray subclasses. In this step without the optical paths and the slide (fields can come in step 3 and 4).
- Recognize whole-slide instances by the SOP Class UID 1.2.840.10008.5.1.4.1.1.77.1.6 and read Image Type value 3 (`VOLUME`, `THUMBNAIL`, `LABEL`, `OVERVIEW`).
- Skip the tile loop for these instances: one frame per selected instance. Find the base level (largest Total Pixel Matrix) per pyramid (Pyramid UID (0008,0019) when present, else per series and optical path).
- Implement the `[whole_slide_imaging]` options in `import_config_settings.py` with the defaults of the doc.
- Image Dimensions from the Total Pixel Matrix; the Imaged Volume check.
- Focus method and extended depth of field (with the Extended Depth Of Field class).
- Tests with synthetic WSI datasets in `tests/synthetic.py` (a few instances: base level, one lower level, a thumbnail and a label), no pixel data needed.
- **Mind the metadata size.** The WADO-RS metadata of a whole-slide series is slow from Orthanc: reading the full metadata of all 310 SM series on the server did not finish in 1 h 40 min. A `TILED_SPARSE` instance has a Per-Frame Functional Groups item for every tile. Ask Orthanc for as little as possible (e.g. the instance list with QIDO-RS first, then the metadata only of the instances that are converted), and measure the time on the large series (patient `PID_666` has series of about 190 instances).

### 3. Optical paths (done 2026-12-22)

Done:

- `sdpi_concepts/`: `SDPIOpticalPath`, `SDPIIlluminator`, `SDPIOpticalLens` and `SDPIOpticalFilter`, and *has optical path* (0:n) on `SDPIWholeSlideImagingSeries`. They need the SDPI schema. The classes check the codes that the schema lists without subclasses (illumination type, lens type), the filter location value set and the units.
- `dicom_whole_slide_imaging_reader.py`: the Optical Path Sequence of each converted instance, collected for the series without duplicates. The rules are in [Whole-Slide-Imaging.md](Whole-Slide-Imaging.md#current-state-in-dicom2sphn).
- Optical Filter *has type* is not stored (decided by the user, see [Known schema issue](#the-sdpi-classes)).
- Tests: `tests/unit/test_optical_path.py`, and `brightfield_optical_path` / `fluorescence_optical_path` in `tests/synthetic.py`.
- Run on Orthanc on 2026-12-22 (brightfield slides only):
  - `PX7832548325932` (Aperio, 4 series, 7 s), `3f54b6373d0a6e20` (8 series of several vendors, 42 s) and `95369d6b1530df5c` (21 series with a base level, 132 s): one optical path per series. Illumination type DCM 111744 or 111741, color full spectrum (also from the SRT code R-102C0), the LED illuminator SCT 445683001 and lenses with 40x where the files give them.
  - `2581674` (4 series): the illumination type `SRT R-102C0` (SNOMED CT 414298005, a color) and the color `DCM 11744` are left out, one warning per series. `100000` (1 series): the illumination type `DCM T0001` is left out.
  - Not run on real data: fluorescence slides with several channels (3DHISTECH, HTAN), filters with wavelengths and the numerical aperture `075`. They are tested with synthetic data only. Step 6 ran them on the HTAN slides `HTA12_1` and `HTA7_940`.

The plan was:

- Optical Path, Illuminator, Optical Lens, Optical Filter from the Optical Path Sequence (0048,0105), following the table in [Whole-Slide-Imaging.md](Whole-Slide-Imaging.md#other-dicom-attributes-for-the-sdpi-extension). One Optical Path can have filters in both the light path group (0022,0017/0001/0002) and the image path group (0022,0018/0003/0004); each group gives its own Optical Filter with *has optical path location* `Light Path` or `Image Path`.
- Wavelengths in nm (UCUM `nm`), the two values of the pass band are cut-on and cut-off.
- Brightfield H&E slides usually have one optical path with few attributes; a multiplexed immunofluorescence slide has one per channel. Test both with synthetic data.

### 4. Slide, tissue and staining (done 2026-12-22)

Done:

- `sdpi_concepts/`: `SDPIHistologySlide`, `SDPITissueSection(SPHNSample)`, `SDPITissueBlock(SPHNSample)` and `SDPIStaining(SPHNSampleProcessing)`, and *has slide* (0:1) on `SDPIWholeSlideImagingSeries`. They need the SDPI schema. Antibody, Probe and Marker Panel are not implemented (comments in `sdpi_staining.py`).
- `SPHNSample` and `SPHNSampleProcessing` have two new methods, `get_rdf_class()` and `get_json_property_dict()`, so the SDPI subclasses reuse their JSON code; all properties are still written in alphabetical order of the local name. *has input*, *has output* and *has predecessor* now write a `target_concept`, because the sample or step can be of an SDPI subclass. An SPHN Sample is never equal to an SDPI subclass with the same content.
- `dicom_specimen_reader.py`: the Specimen Module of the first converted instance of a series (a warning when a later instance shows another slide). The rules are in [Whole-Slide-Imaging.md](Whole-Slide-Imaging.md#current-state-in-dicom2sphn).
- `data_converter.py`: the table `specimen_stain_substance_2_staining_method` (191 substances) and the H&E rule. A test checks every method against the SNOMED CT release.
- `data_store.py`: the slides, samples and processing steps of the patient, without duplicates, so a slide in several series is written once. The sampling steps and Stainings are written at patient level in the JSON; the slides and samples through the series and the steps.
- Tests: `tests/unit/test_specimen.py`, and `he_slide_specimen`, `specimen_description`, `specimen_step` and `slide_attributes` in `tests/synthetic.py`.
- A slide in several series is recognized by its Container Identifier, Barcode Value and Specimen Identifiers, and reused with its samples and steps. A slide without any of these cannot be recognized: each such series gets its own slide. Stainings are not merged by content: two H&E stainings without samples on different slides have the same content, but are two steps.
- Run on Orthanc on 2026-12-22 (exit code 0 for all):
  - `AN000000648` (1 series): a slide with identifier, barcode and type, a Tissue Section with the collection date, and an H&E Staining (104210008) with the section as input.
  - `95369d6b1530df5c` (21 series, 94 s): 9 slides (one slide is in 9 series), 1 Tissue Section, 4 H&E Stainings. The other specimens have no collection date, so no samples (a warning per slide).
  - `3f54b6373d0a6e20` (8 series): 8 slides, 1 Tissue Section, 2 H&E Stainings. `PX7832548325932` (4 series): 1 slide, 1 H&E Staining.
  - `2581674` (4 series): 2 slides, one H&E and one silver stain (117041003). The container type `SRT G-8439` (430856003 \|Tissue section\|, with the meaning "Microscope slide") is left out with a warning.
  - No file of these patients has a tissue cassette or a sampling step with a collection date, so the Tissue Block, the parent samples and the sampling steps were tested with synthetic data only. Step 6 found none with a collection date; step 7 ran them on `TCGA-38-4628` with the fallback date.

The plan was:

- Histology Slide from the Specimen module: Container Identifier (0040,0512), Container Type Code Sequence (0040,0518), Barcode Value (2200,0005); the series links to it with *has slide*.
- Tissue Section, Tissue Block and Staining from the Specimen Description Sequence (0040,0560) and its Specimen Preparation Sequence (0040,0610) (DICOM TID 8001): one Sample per specimen, Sample Processing steps with predecessors, the staining step as Staining with the stain codes. Real data often has only the stain, or nothing; handle every attribute as optional.
- A routine stain in DICOM is a substance code (e.g. hematoxylin, eosin). Map it to the Staining *has code* only if the value set allows it. The same "Using substance" item can also hold an immunostain, an antibody or a probe (see [Other IDC collections](#other-idc-collections)): recognize these and log them, but leave Antibody and Probe empty until the user decides to implement those classes. Ask the user when the mapping is not clear.

### 5. Sample retrieval and cytology slides (done 2026-12-22)

Done:

- `dicom_specimen_reader.py`: the sample retrieval (one SPHN SampleProcessing without input per collection step), the collection method from the content item Specimen Collection (SCT, SRT or `DCM` concept name) or the Sampling method, the five cytology rules (`get_slide_specimen_type`), and two samples for a specimen and its parent with the same identifier (`get_specimen_nodes`). A step that uses a sample has the steps that made it (retrieval or sampling) as predecessors. The rules are in [Whole-Slide-Imaging.md](Whole-Slide-Imaging.md#current-state-in-dicom2sphn).
- `data_converter.py`: the Wright-Giemsa rule (373682001 with 373646006 → 104215003).
- Tests: in `tests/unit/test_specimen.py`; `he_slide_specimen` has the collection method in the usual place, with options for the other places, and `specimen_description` takes a Specimen Type.
- Run on Orthanc on 2026-12-22 (exit code 0 for all):
  - `3f54b6373d0a6e20` (8 series, 21 s): as in step 4, plus one sample retrieval with Biopsy (86273004) before the H&E Staining.
  - `PRAMANAPATIENT2` (1 series): a Tissue Section, a retrieval with Excision (65801008, from the `DCM` concept name) and two Stainings (hematoxylin 406866000 and eosin 406889008, two steps). The fixative Formaldehyde (111095003) has no SPHN fixation type (a warning).
  - `HOL202503`: rule 1 (ThinPrep), with a warning about the Specimen Type "Tissue specimen". No collection date, so no sample; no Staining (Hologic has no Processing type).
  - `A1D0C6E83F027327D8461063F4AC58A6` (bone marrow smear): rule 2, a Staining with 117235004 (May-Grunwald Giemsa). No collection date, so no samples: the two samples with the same identifier are tested with synthetic data only.
  - `MSB-07473` and `MSB-05702` ("EDTA  WG"): rule 4, a Staining with 104215003 \|Wright-Giemsa stain method\|. No collection date.

The plan was:

**Sample retrieval**

The first step of the chain is missing: how the tissue was taken from the patient. In the SDPI relationships diagram this is an SPHN Sample Processing **without an input**, with the first SPHN Sample as output and the retrieval procedure as code, e.g. 86273004 \|Biopsy (procedure)\| or 38102005 \|Cholecystectomy (procedure)\| (see [Sample-Processing.md](Sample-Processing.md#has_predecessor_list-the-order-of-the-processing-steps)). Today `dicom_specimen_reader.py` only takes the date from the collection step.

What to build:

- One `SPHNSampleProcessing` per collection step (Processing type SCT 17636008 \|Specimen collection\|) of a specimen in the chain:
  - *has output*: the sample of the specimen that the step names (Specimen Identifier); normally the first sample of the chain. *has input* stays empty.
  - *has start datetime*: the DateTime of processing (DCM 111702) of the step.
  - *has code*: the collection method, if it is 118292001 \|Removal (procedure)\| or a descendant (the rule of the SDPI diagram, checked with the SNOMED CT terminology); else no code, with a warning.
  - patient and source system as for the sampling steps.
- *has predecessor*: the step that uses this sample next gets the retrieval as predecessor. This is the sampling step that has the sample as input, or the Staining when the collected specimen is the one on the slide (no sampling step).
- Only when the samples are created, so only with a collection date (see [Decisions already made](#decisions-already-made)). Without a date there is no sample to link to: no retrieval step.
- Write it once when a slide is in several series, like the sampling steps.

Where the collection method is, in the WG-26 files (109 series have a collection step):

| Where | Series | Values |
|---|---|---|
| Content item with the concept name SCT 17636008 (or SRT P3-02000) \|Specimen Collection\|, the place that DICOM TID 8001 gives | 98 | Excision (65801008), Biopsy (86273004), Removal (118292001) |
| The same, but with the concept name coded as `DCM:17636008` | 1 | Excision |
| Sampling method (DCM 111704) in the collection step | 10 | Excision |

- The code does not read the first two yet: add the concept name to `parse_specimen_step`, and use the sampling method only as a fallback. The values are SCT or retired SRT codes (`P1-03000` Excision, `P1-03100` Biopsy); the existing SRT → SCT mapping converts them.
- 16 of the 98 series give the collection method without a Processing type. Such a step counts as a collection step (see [Decisions already made](#decisions-already-made)).
- One series has the code of Excision with the meaning "Tissue section": use the code value, not the meaning.
- **Only 18 of the 109 series have a collection date** (17 with Biopsy, among them patient `3f54b6373d0a6e20`; 1 with Excision, `PRAMANAPATIENT2`, the one with the `DCM` concept name). Only these give a retrieval step.

**Cytology slides**

Today the specimen on the slide always becomes a Tissue Section. That is wrong for a smear or another cytology slide: it is not cut from a block. It must become a general SPHN Sample. The Histology Slide can point to it, because *has sample* allows every SPHN Sample (see [Sample-Processing.md](Sample-Processing.md#has_predecessor_list-the-order-of-the-processing-steps)).

Proposed rules for the specimen on the slide, in this order:

1. A preparation step names a liquid-based technique, SCT 726444000 \|Liquid-based preparation technique\| or a descendant (e.g. 726445004 \|ThinPrep cytology technique\|): an SPHN Sample with *has material type code* 430346005 \|Liquid based cytologic material\|, whatever the specimen type says.
2. The sampling method (DCM 111704) of the slide is SCT 448895004 \|Sampling for smear (procedure)\| or a descendant: an SPHN Sample with *has material type code* 258433009 \|Smear specimen (specimen)\|.
3. The Specimen Type Code Sequence (0040,059A) of the specimen is cytologic material (SCT 48469005), a smear (258433009), a fluid (258442002) or blood (119297000), or a descendant of these: an SPHN Sample with this code as *has material type code*.
4. EDTA (SCT 69519002) as fixative, and no embedding medium, specimen type or sampling method: an SPHN Sample without *has material type code*.
5. Everything else, also a missing specimen type: a Tissue Section, as today.

- Rule 1 comes first because the files can contradict themselves: the Hologic slide that was read has the specimen type `SCT:119376003 Tissue specimen`, but is a ThinPrep Pap slide. The material type therefore follows from the technique (see [Decisions already made](#decisions-already-made)). Log a warning, once per series, when the specimen type in the file is another one.
- Do not decide on texts such as the Study Description ("Papanicolaou smear") or the Specimen Short Description; log them at most.
- The code does not read the Specimen Type Code Sequence yet. Read on 2026-12-22 for one instance of each of the 340 slide series on Orthanc that are not CPTAC-LUAD (before the IDC smears were added): 253 have none, 51 say `Excision` (a procedure; 6 of them with the code value `658101` instead of `65801008`), 27 `SRT:G-8439` tissue section, 8 tissue specimen (4 of them the Hologic slides) and 1 `Slide`. **No file on Orthanc states a cytology type.**
- Hologic does not write the content items as the standard says: the technique and the stains are the concept *names* (e.g. name `SCT:726445004 ThinPrep`, text value `ThinPrep`), and there is no Processing type. So rule 1 must look at the names and the values, and no Staining is created from these steps today.
- The retrieval, the sampling steps and the Stainings link to this sample in the same way as to a Tissue Section.
- Real data on Orthanc: the 4 Hologic series (`HOL202501` to `HOL202504`) and the three IDC smears below. None of the headers that were read has a collection date, so **no sample is created for these slides**, and the rules cannot be seen in their output. Log which rule applied (debug level), so a run on them still shows it, and test the output with synthetic data.

Cytology slides in IDC (release v26, checked on 2026-12-22; the header of one slide per row was read, all CC BY 4.0):

| Collection | Slides | What the header says |
|---|---|---|
| `bonemarrowwsi_pediatricleukemia` | 246 bone marrow aspirate smears | The full chain: collection by aspiration (14766002), sampling method smear (448895004), May-Grunwald Giemsa stain (255803006). Specimen type `SCT:1179252003 Slide`, parent type `SCT:119295008 Aspirate` |
| `cmb_mml` | 368 slides "EDTA  WG" | Only the stains Wright (373682001) and Giemsa (373646006), and EDTA (69519002) as fixative; anatomic structure bone marrow; no specimen type |
| `cmb_aml` | 29 slides "EDTA  WG" | The same, with the anatomic structure whole blood |

What these slides add:

- **The specimen and its parent have the same identifier** in the bone marrow smears: the vial and the slide are both called by the patient's identifier. The code matches samples by Specimen Identifier, so the aspirate and the smear become one sample. Create two samples (see [Decisions already made](#decisions-already-made)): the parent (the aspirate, with the material type from the parent specimen type) and the specimen on the slide. The Specimen Identifier alone is then not enough as a key: the collection step belongs to the parent, the staining to the specimen on the slide. Two samples with otherwise the same content must not be merged as duplicates.
- **The "EDTA  WG" slides are the reason for rule 4**: without it they would become a Tissue Section, which is wrong. EDTA is an anticoagulant for blood and marrow, but it is also used to decalcify bone: `cmb_mml` has one slide that is EDTA and paraffin embedded, so EDTA alone is not proof and rule 4 also looks at the embedding medium.
- **Wright + Giemsa are two substances**, so the Staining gets no code today. Give it 104215003 \|Wright-Giemsa stain method (procedure)\|, with a rule like the one for H&E (see [Decisions already made](#decisions-already-made)). This covers the 397 slides of `cmb_mml` and `cmb_aml`. Add it to `data_converter.py`, with a test for both orders of the two substances.
- **One slide per row of the table is on Orthanc** since 2026-12-22, with only the lower pyramid levels (7 instances, 143 MB; the full slides are 2.5 to 4.9 GB each): `A1D0C6E83F027327D8461063F4AC58A6` (bone marrow smear), `MSB-07473` (`cmb_mml`) and `MSB-05702` (`cmb_aml`). They are in `scripts/patient_ids_wsi_idc.txt`. As for `HTA7_940`, the real base level is missing, so do not use them to test the size of the slide.

**Tests and docs**

- Synthetic, cytology: a ThinPrep step with the specimen type "Tissue specimen", a smear as sampling method, each specimen type of rule 3, EDTA with and without an embedding medium, a parent with the same identifier, no specimen type, and a collection date in each. The Tissue Section cases of step 4 must not change.
- Synthetic, retrieval: the method in each of the three places, no method, a method without a Processing type, no date, a specimen with a parent chain, and a collected specimen that is the slide itself. `he_slide_specimen` in `tests/synthetic.py` has the method only as Sampling method; add the usual place.
- Run `3f54b6373d0a6e20`, `PRAMANAPATIENT2`, `HOL202503` and the three IDC smears on Orthanc.
- Update the rules in [Whole-Slide-Imaging.md](Whole-Slide-Imaging.md#current-state-in-dicom2sphn), and the sentence in [Sample-Processing.md](Sample-Processing.md) that says the conversion does not write the sample retrieval yet.

### 6. Check with real data (done 2026-12-23)

Done (outputs and logs in the git-ignored `output/step6/`):

- **WG-26** (`scripts/patient_ids_wsi.txt`, 140 patients, 2 jobs, 37 min): 136 exported, no error. 4 exported nothing, correctly: `WG26-NOPID-04`, `-06` and `-08` have only a LABEL, OVERVIEW or LOCALIZER image (not in the default configuration), and in `Aliza-test-0035` the server returns HTTP 404 for the metadata of the base level (the study that is stored for two patients, see [Test data on Orthanc](#test-data-on-orthanc)). 277 whole-slide series of 20 manufacturer names (18 without the different spellings `Aperio`/`aperio` and `Philips`/`PHILIPS`).
- **IDC** (`scripts/patient_ids_wsi_idc.txt`, 251 patients): all exported, no error. 1,172 whole-slide series: 1,150 with one H&E Staining each (1,137 CPTAC-LUAD, 5 TCGA, 1 CGCI, 7 HTAN-WUSTL) and 22 others (10 CGCI immunostains and EBER probes, 9 HTAN fluorescence, 3 smear and EDTA slides). The CPTAC-LUAD patients also have CT on Orthanc, which made the run slow (one patient took more than 10 min); the last 178 patients were run with a temporary configuration that allows only the whole-slide SOP class.
- **Regression** (`scripts/patient_ids_subset.txt`, 97 radiology patients, none with slides on Orthanc): the output of commit `4dc2270` (before step 2) and of the current code are identical for all 97 patients (`tests/regression/compare_outputs.py`).
- **Per manufacturer** (WG-26, number of series with the attribute):
  - Always filled in: the frames, columns and rows, pixel spacing and focus method, for every manufacturer.
  - Optical path: every series but Huron (12 series). Huron swaps the codes: the illumination type is a color (`SRT R-102C0 FULL Spectrum`) and the color is an illumination type with a wrong code (`DCM 11744`). Both are left out with a warning, so the optical path is empty and not written.
  - Illumination color in 223 of 277 series; illuminator type only Leica (35 of 41), Aperio, Objective Imaging, Grundium and generic-tiff; lens type only Leica (35); magnification in 79; numerical aperture only Leica (16) and Grundium (3); wavelength only Motic, SamanTree and two 3DHISTECH series; no filter in any WG-26 file. Path description in 98: Hamamatsu, Pramana, Aperio (PixelMed), generic-tiff, Nference, Google and 21 of the 3DHISTECH series.
  - Extended depth of field: 7 series (Hologic, Pramana, 3DHISTECH). In 19 series of 17 patients (mostly 3DHISTECH) the series has a pyramid with and one without extended depth of field, so the value is not stored (a warning).
  - Slide identifier in 262 of 277, slide type in 171 (Hamamatsu only 2 of 54, Huron 1 of 12), barcode in 108.
  - Fluorescence (IDC): `HTA12_1` 27 optical paths per series, `HTA7_940` 36, with wavelengths and filters; the 692 nm light path filter and the numerical aperture `075` give the warnings planned in [Other IDC collections](#other-idc-collections).
- **Specimen**: 199 slides (WG-26) and 1,172 (IDC), but only **18 Tissue Sections** (all WG-26) with 18 sample retrievals (17 Biopsy, 1 Excision). No Tissue Block, parent sample or sampling step on real data: the files with the full chain (TCGA, Huron) have no collection date. Stainings: 57 H&E, 2 silver, hematoxylin and eosin as two steps (WG-26); 1,150 H&E, 2 Wright-Giemsa, 1 May-Grunwald Giemsa and 19 without code (LOINC, NCIt and RRID immunostains, an EBER probe, steps without substance) in IDC.
- **Fixed during the check**:
  - `scripts/run_patient_list.py` took the comment after the PatientID (`PX123  # Aperio`) as part of the ID, so the WSI lists found no patient. A comment after whitespace is now removed (test in `tests/unit/test_patient_id.py`).
  - Orthanc answers the instance search with the Optical Path Sequence with HTTP 400 "Bad file format" for 22 series (21 `WG26-NOPID` studies that were modified on the server, and the SamanTree slide); their run stopped with an error. The search is now repeated without the Optical Path Sequence, with a warning (`search_whole_slide_instances`, test in `tests/unit/test_whole_slide_imaging.py`).
- **Cases the code cannot handle, left as they are** (each gives a warning): the Primary Anatomic Structure Sequence written as a text (`SCT:41216001 "Prostate"`, 3 Leica slides); the illumination color SCT 134223000 \|Narrow\| (fluorescence channels of HTAN), which is not a color and is not in DICOM CID 8122, so it is left out on purpose and the SDPI value set stays as it is (HTA7_940 also gives the wavelength, HTA12_1 does not); the container type `SRT G-8439`; annotations (ANN, Microscopy Bulk Simple Annotations) are not supported; the vendor compression method `PHILIPS_DP_1_0`; two CPTAC CT instances whose SOP Instance UID ends with a dot (HTTP 404).
- **Speed**: Orthanc can take about 100 s for the plain instance list of one SM series (CPTAC-LUAD). Not a problem of the code.

The plan was:

- Run on the WG-26 data on Orthanc, first `scripts/patient_ids_wsi_subset.txt`, then `scripts/patient_ids_wsi.txt` (see [Test data on Orthanc](#test-data-on-orthanc)). Report per vendor which attributes of the table in Whole-Slide-Imaging.md are filled in, and every case the code cannot handle.
- Then the CPTAC-LUAD slides from IDC (converted from SVS; in `scripts/patient_ids_wsi_idc.txt`). They are good for the pyramid and H&E, not for the specimen chain: IDC lists no fixative or embedding medium for any of the 1,137 series, and the one header that was read has only a staining step.
- For the full block and section chain, use the TCGA slides of `TCGA-38-4628`; for immunostains `HTMCP-01-16-00266`, for fluorescence channels `HTA12_1` and `HTA7_940` (see [Other IDC collections](#other-idc-collections)). They are at the top of `scripts/patient_ids_wsi_idc.txt`; run them before the CPTAC-LUAD patients.
- Run the regression comparison on the radiology test patients (see [tests/README.md](../tests/README.md#regression-comparison-on-real-data)) to show that CT, MR, PET and X-ray output did not change.

### 7. Optional fallback collection date (done 2026-12-23)

Done:

- `import_config_settings.py`: `get_fallback_sample_collection_datetime_from_dicom_options_settings` reads the two optional keys (UTC); `DataStore.fallback_sample_collection_datetime` keeps the value (None: off). The keys are in `config-example.toml` and the local `config.toml`, commented out.
- `dicom_specimen_reader.py` (`create_specimen_description_concepts`): without a valid DateTime of processing of a collection step, the samples get the fallback, with a warning once per series. The retrieval and sampling steps then have no start.
- Tests in `tests/unit/test_specimen.py`: the setting (no keys, both keys, one key, wrong formats), a real date wins, the full chain with a cassette without a date, no collection step, and an "EDTA  WG" slide.
- Run on Orthanc with the setting on in a temporary configuration (outputs and logs in the git-ignored `output/step7/`): 14 patients, all exported, no error.
  - `TCGA-38-4628`: 5 Tissue Sections, 3 Tissue Blocks (cassette), 5 parent samples, 2 retrievals (Removal 118292001), 11 sampling steps and 5 Stainings, all linked.
  - Huron (`1473695`, `2581674`, `8528631`): Tissue Sections with the fixation type and a parent sample "Tissue specimen". No Tissue Block: the files name no cassette. **The files give every step, also the collection step, the Specimen Identifier of the slide**, so the retrieval has the section as output, and the sampling step from the parent has no predecessor. The code follows the file.
  - Huron `HDP202505`: two Tissue Sections without fixation type, parent, steps or Staining. One slide has no steps in the file; the steps of the other, which name a cassette, were lost; step 8 fixed this (see [step 8](#8-preparation-steps-without-a-value-type-done-2026-12-23)).
  - `HOL202501` to `HOL202504`: rule 1, an SPHN Sample with 430346005 \|Liquid based cytologic material\|.
  - `A1D0C6E83F027327D8461063F4AC58A6`: rule 2, the smear (258433009) and its parent aspirate (119295008) with the same identifier, the retrieval (Aspiration) and the sampling step.
  - `MSB-07473`, `MSB-05702`: rule 4, an SPHN Sample without material type, and the Wright-Giemsa Staining with this sample as input.
  - `3f54b6373d0a6e20`: the slide with a real date keeps it (2017-11-16); 7 slides without it get the fallback. `PRAMANAPATIENT2` (real date) is identical to step 6.
  - No sample has the same identifier with two different dates, so no slide in several series had the real date in only some of them.
- Without the setting the output does not change: `3f54b6373d0a6e20` run with `config.toml` is identical to the step 6 output (`tests/regression/compare_outputs.py`).

The plan was:

Decision of 2026-12-23: samples without a collection date can be created with an artificial date, but only when the user of DICOM2SPHN switches it on.

Why: *has collection datetime* is required for every Sample, and Tissue Block and Tissue Section inherit this. Most files have no date: step 6 gave 18 Tissue Sections for 1,371 slides. Without the sample, the fixation type, the parent samples, the block, the sample retrieval and the sampling steps are lost too.

**Configuration**, in `[dicom_options]` next to the other fallback dates, commented out in `config-example.toml`:

```toml
# Optional: the collection date and time of samples (whole-slide images) without a collection date in DICOM.
# Use a date that is clearly artificial. Commented out: these samples are not created (default).
# fallback_sample_collection_date = "1800-01-01" # "YYYY-MM-DD"
# fallback_sample_collection_time = "12:00:00"   # "HH:MM:SS"
```

- Unlike the study and contrast agent fallbacks, both keys are optional. Neither key: no fallback. Only one of the two, or a wrong format: an `ImportConfigSettingsError`.
- Use UTC, as for the other fallback dates: before about 1894 a local timezone has an offset with seconds, which is not a valid `xsd:dateTime`.

**Rules**

- A real date always wins: the fallback is used only when no collection step of the specimen has a valid DateTime of processing (DCM 111702). All samples of the chain then get the fallback.
- The fallback goes only into *has collection datetime*. The sample retrieval, the sampling steps and the Staining never get it as *has start datetime* (0:1): without a DateTime of processing they have no start.
- A sample retrieval is still created only for a collection step in the file, not because of the fallback.
- A warning, once per series, says that the fallback was used.
- Without the setting the output does not change.
- Check a slide that is in several series, where only some have the real date: the content differs, so `get_or_add_concept` would keep two versions of one sample. Report such a case to the user; do not merge without a decision.

**Tests**

- Synthetic: no keys, both keys, one key, a wrong format; a file with a real date (the fallback is not used); a chain with block and parent sample without a date; a collection step without a date (a retrieval without a start); a file without a collection step (samples, no retrieval).
- Real data, with the setting on in a temporary configuration: `TCGA-38-4628` and the Huron slides (Tissue Block and parent samples), `HOL202501` to `HOL202504` and the three IDC smears (the cytology rules in the output). Steps 4 to 6 could test these only with synthetic data.
- Run one of the WG-26 patients without the setting and compare the output with the one of step 6.

**Docs**: the setting in [README.md](../README.md), and the collection date rule in [Whole-Slide-Imaging.md](Whole-Slide-Imaging.md#current-state-in-dicom2sphn). Say there that:

- a date around 1800 means "unknown". The schema marks the property as subject to de-identification, so a date shift can change the exact day. How the SPHN Connector handles this date is not checked.
- the pathology system (LIS) is the better source: the same sample may also come from there, with its real date.

### 8. Preparation steps without a Value Type (done 2026-12-23)

Done:

- `dicom_specimen_reader.py`: `parse_specimen_step` uses the value that is present when the Value Type is missing (Concept Code Sequence, else Text Value) and counts the values it read. `create_specimen_description_concepts` takes the Specimen Identifier from the steps when they all name the same one, and gives a warning, once per series, for each of the three cases of the rules below.
- Tests in `tests/unit/test_specimen.py`: an H&E chain without any Value Type, and with one item without it, gives the same concepts as with them; a present Value Type keeps its meaning; the Specimen Identifier from one identifier and not from three; a step with only a concept name and an empty step.
- `HDP202505` on Orthanc (outputs and logs in the git-ignored `output/step8/`):
  - Without the fallback date: the H&E Staining (104210008) is new, without input (no collection date). The two new warnings are logged.
  - With the fallback date: one Tissue Section `HDP25-005-E5` (the same sample for both slides of the patient), its parent `HDP202505` (119376003 \|Tissue specimen\|), a retrieval (Removal 118292001), a sampling step (433465004) and the Staining with the retrieval and the sampling step as predecessors. **No Tissue Block**, as expected: the cassette is a container of `HDP25-005-E5` itself. As in the other Huron files, the collection step names the slide's specimen, so the retrieval has the section as output. Formaldehyde has no SPHN fixation type (a warning).
- WG-26 list again (140 patients, 3 jobs, 23 min, without the fallback date): 136 exported, no error, the same 4 without export as in step 6. **135 patients are identical to step 6**; only `HDP202505` differs (the new Staining). The new warnings:
  - No Value Type, and the Specimen Identifier from the steps: only `HDP202505`.
  - A step without a readable value: `SYI202501` to `SYI202503` (SYI Soranus-05). Their Specimen Preparation Sequence holds a code item SCT 10200004 \|Liver\| instead of a step with content items. Nothing is lost.

The plan was:

Found on 2026-12-23 when step 7 was checked. The error is in the code of step 4, not in the fallback date.

**What happens**: the base level of one slide of `HDP202505` (Huron TissueScope LE3.0, series ending in `1745273963.31`) has 7 preparation steps, among them a collection (Removal 118292001), a tissue cassette, formaldehyde, paraffin and an H&E staining. The output has only a Tissue Section without identifier: no retrieval, no sampling step, no Staining, and no warning. Two causes:

1. The content items have no Value Type (0040,A040). `parse_specimen_step` reads a code only with `CODE` and a text only with `TEXT`, so it drops every value.
2. The Specimen Description item has no Specimen Identifier (0040,0551), but all its steps name `HDP25-005-E5`. Also with cause 1 fixed, the steps would belong to another specimen than the one on the slide.

**Proposed rules**

- Value Type missing or empty: use the value that is present (Concept Code Sequence → code, Text Value → text), with a warning once per series. A Value Type that is present keeps its meaning.
- Specimen Identifier missing in the Specimen Description item: when all steps with an identifier name the same one, use it for the specimen on the slide, with a warning once per series. With different identifiers, do not guess: warn only.
- A step from which no value could be read gives a warning, so that steps are never lost silently again.

**What to expect for this slide**: the parent is `HDP202505`, "Tissue specimen". The cassette, a vial and the slide are all given as containers of `HDP25-005-E5` itself, the specimen on the slide, and three steps name the same parent. So by the rule for the Tissue Block (the container of a parent specimen is a cassette) there is probably **no Tissue Block**. Follow the file and report the result to the user. Formaldehyde has no SPHN fixation type yet (a warning). The second slide of this patient (series ending in `1744061771.962`) has the identifier but no steps, so its output does not change.

**Tests**

- Synthetic: the steps of a normal slide without any Value Type give the same concepts as with it; one item without a Value Type; no Specimen Identifier with one and with two different identifiers in the steps; a step without a readable value (a warning).
- Real data: `HDP202505` with and without the fallback date of step 7.
- **How many other series have this is not known**: a count over the server was stopped because Orthanc was too slow. Of the 28 series with steps that were read (first content item of one instance), none had it. Run the WG-26 list again with the new warnings and count them. Outputs without these warnings must be the same as in step 6.

### 9. Clinical trial study (done 2026-12-23)

Done:

- `sphn_concepts/sphn_clinical_trial_study.py` (`SPHNClinicalTrialStudy`), the reader `dicom_clinical_trial_reader.py`, the setting `add_clinical_trial_study = false` in `[data_processing]` (chosen by the user), and the calls in `dw_instance_processor.py` and `dw_patient_processor.py`. The trials are written in the JSON after the Imaging Procedures. The rules below are implemented as proposed. See [Clinical-Trial-Study.md](Clinical-Trial-Study.md).
- 29 tests in `tests/unit/test_clinical_trial_study.py`.
- Real data, setting on (104 patients: the 97 radiology patients of `scripts/patient_ids_subset.txt` and 7 IDC patients; outputs in the git-ignored `output/step9/`): 13 patients have a protocol. Each gets one ClinicalTrialStudy, and that is the only difference to step 6. The values:
  - Radiology (ACRIN/I-SPY collections): `6657` "MRI EVALUATION OF STAGE III BREAST PATIENTS" (ISPY1, 2 patients), `6698` "BREAST DWI-MRI BIOMARKERS FOR RESPONSE TO NEOADJUVANT TREATMENT" (2 patients), `6668` (2 ACRIN-NSCLC-FDG-PET patients). Up to 5 Imaging Procedures per trial.
  - `6668` comes with two names, "POSITRON EMISSION TOMOGRAPHY PRE-AND POST-TREATMENT" and "Positron_Emission_Tomography_Pre-_and_Post-treatment_Assessment_". For `ACRIN-NSCLC-FDG-PET-131` both are in the patient's studies: the first is kept, with the warning.
  - Whole-slide (IDC): `HTAN-HMS` and `HTAN-WUSTL` without a name, `TCGA-LUAD`, `CGCI-HTMCP-DLBCL`, `CMB-AML` and `CMB-MML` with a longer name (e.g. "TCGA Lung adenocarcinoma"), and `BoneMarrowWSI-PediatricLeukemia` with the same text as ID and name. Their other Protocol IDs are DOIs of the IDC collections (issuer `DOI`), logged at debug level. No NCT number was found.
  - No value looks like a placeholder. The values name collections of TCIA and IDC, not trials of a hospital.
  - No study with two protocols was found.
- Setting off: the 13 patients are identical to step 6, and their logs have no trial lines.
- The JSON schema of the SPHN Connector does not accept the concept in `content` (checked 2026-12-31): see step 12, part B.

The plan was:

Asked by the user on 2026-12-23. This step is about **all image types** (CT, MR, PET, X-ray and whole-slide), not only whole-slide images, and does not need the SDPI schema.

**The SPHN concept**: `sphn:ClinicalTrialStudy` ("describes a study, research or clinical trial") in the official SPHN 2027.1 schema has only these properties. All three can come from DICOM:

| SPHN property | Cardinality | DICOM source |
|---|---|---|
| *has identifier* | 0:1 | Clinical Trial Protocol ID (0012,0020) |
| *has name* | 0:1 | Clinical Trial Protocol Name (0012,0021), type 2, so it can be empty |
| *has imaging procedure* | 0:n, SPHN ImagingProcedure | the Imaging Procedures of the DICOM studies that name this protocol |

- No other concept points to it, and it has no *has subject pseudo identifier* or *has source system*. It is linked to the patient only through the Imaging Procedure.
- The attributes are in the Clinical Trial Subject Module (DICOM PS3.3 C.7.1.3), which is on patient level in the information model but is written in every instance.

**Proposed rules**

- **When**: create the concept when the Protocol ID or the Protocol Name has a value. White space only counts as empty. With neither: no concept, no warning.
- **Research collections count too**: the SPHN definition includes "study, research", so e.g. `HTAN-HMS` in the IDC files is accepted. Do not try to tell a trial from a collection.
- **One identifier**: the main Protocol ID. DICOM can list more in the Other Clinical Trial Protocol IDs Sequence (0012,0023), e.g. an NCT number with the issuer (0012,0022) `ClinicalTrials.gov`, but SPHN allows only one. Log the others and the issuer (debug level); do not store them.
- **One concept per protocol and patient**: DICOM studies with the same Protocol ID share one ClinicalTrialStudy that lists all their Imaging Procedures. Without a Protocol ID the name is the key. When the same Protocol ID comes with different names, keep the first name that is not empty, with a warning.
- **Different protocols in one DICOM study** (between its series or instances): one concept per protocol, each linked to the Imaging Procedure, with a warning.
- **Only stored Imaging Procedures**: with `add_only_unique_sphn_imaging_procedures = true` a duplicate Imaging Procedure is not stored. Link the stored one, not the duplicate. A study without an Imaging Procedure in the output gives no link, and a trial without any link is not written.
- **Not stored**, because the concept has no property for it: sponsor (0012,0010), site (0012,0030 and 0031), subject ID in the trial (0012,0040), time point (0012,0050) and the consent for trial use (0012,0083). Do not write the trial subject ID to the log: it identifies the person in the trial.

**Configuration**: an optional setting, **off by default**, so the output of existing patients does not change. The DICOM de-identification profile (PS3.15 Table E.1-1) replaces the Protocol ID, possibly with a dummy value, so the value can be sensitive or without meaning. Proposed name, to confirm with the user: `add_clinical_trial_study = false` in `[data_processing]`.

**What to build**

- `sphn_concepts/sphn_clinical_trial_study.py`: `SPHNClinicalTrialStudy`, as the other concept classes. Check the cardinalities against the TTL.
- A reader for the attributes, called for each DICOM study, and a list in `data_store.py` that is cleared per patient. Nothing in the code reads these attributes yet.
- Write it at patient level in the JSON, after the Imaging Procedures, so that the references exist.

**Tests**

- Synthetic: ID and name, only one of the two, neither, white space, other protocol IDs, two studies with the same protocol, two protocols in one study, the same ID with different names, a duplicate Imaging Procedure with the unique setting on, and the setting off.
- Real data: `HTA7_940` (the header that was read has Protocol ID `HTAN-HMS`, sponsor `NCI`, an empty Protocol Name) and one or more CT, MR or PET patients. **Which other patients on Orthanc have these attributes is not known**: count them in the run and report the values to the user, because some may be placeholders.
- The regression comparison with the setting off must show no difference.
- Whether the SPHN Connector accepts the concept is not checked.

**Docs**: a short design note `docs/Clinical-Trial-Study.md` with the table and the rules, the setting in [README.md](../README.md) and `config-example.toml`, the new test file in [tests/README.md](../tests/README.md), and the doc in the table of [CLAUDE.md](../CLAUDE.md).

### 10. Antibody, probe and marker panel (done 2026-12-23)

Done:

- **Part A** (a staining step per channel): `add_specimen_steps_of_instance` in `dicom_specimen_reader.py` adds the steps of later instances, as in the rule below. The first instance's Specimen Module is copied, so the datasets are not changed. 7 tests at the end of `tests/unit/test_specimen.py`.
- **Part A, real data**: the WG-26 list (136 exported patients) is identical to step 8. In the IDC list (251 patients) 220 are identical to step 6. `HTA7_940` has 36 Stainings (35 more), and `HTA12_1` has 224 (216 more). 29 CPTAC patients differed only in radiology items, because the step 6 IDC run used a config that read only the whole-slide SOP class; the code is not the cause.
- **Correction to the table below**: `HTA12_1` has 8 multiplexed series with 28 channels each, not "8 images with one marker each". The first instance of a series shows only one channel.
- **Part B**: `sphn_concepts/sphn_protein.py` (`SPHNProtein`, code UniProtKB only) and `sdpi_concepts/sdpi_antibody.py` (`SDPIAntibody`, product code RRID only). Both are written inline in the JSON. `SDPIStaining` has *has antibody* (0:n). `SPHNCode` accepts `UniProtKB` and `RRID`. Equal Antibodies of a patient are one object (`data_store.sdpi_antibody_list`).
- **Marker table** in `data_converter.py`: 28 markers with 31 codes (30 codes and one text entry for "Lamin B1" under `NCIt:C17307`). Also the immunostain codes, the antibody substance codes, the markers without one protein target (secondary antibodies, DNA, cytokeratin, collagen IV) and the EBER probe. 15 accessions are from the marker database v0.1. 13 were looked up in UniProtKB, checked at UniProt (all reviewed human entries) and approved by the user on 2026-12-31: CD4 P01730, CD8a P01732, CD11b P11215, CD31 P16284, CD79a P11912, CD163 Q86VB7, E-cadherin P12830, FOXP3 Q9BZS1, granzyme B P10144, lamin B1 P20700, PCNA P12004, PD-1 Q15116, PD-L2 Q9BQ51.
- **Staining code**: the substance first (H&E and the others of step 4), then a Staining Technique under 127790008 or 426329006, then an immunostain → 13269000. A Staining Technique that is not a staining method gives a warning. The EBER probe gives no code and a warning.
- 23 tests in `tests/unit/test_antibody.py`.
- **Real data, part B** (outputs in the git-ignored `output/step10/`):
  - `HTA7_940`: 36 Stainings with 406858009 \|Fluorescent staining\|; 19 with an Antibody, 19 different (Ki-67 twice). Pan-cytokeratin and collagen IV give a warning.
  - `HTMCP-01-16-00266`: 9 Stainings with 13269000 and an Antibody, 1 H&E, 1 EBER without a code and with the probe warning.
  - `HTA12_1`: 231 Stainings (224 with 406858009, 7 H&E). 56 have an Antibody: the multiplexed steps name an NCIt antibody concept for CD20, CD3, CD4, CD45, Ki-67, SMA and vimentin, so 7 different Antibodies, in 8 series each, without a product code. The plan expected 1; that number was wrong (see the correction above). CD45RA and CD45RO are not in the marker table: a warning per series (8 each), no Antibody.
- **Regression, part B against part A**: WG-26 140 patients, 136 exported, 4 with nothing to export, no errors: 136 identical. IDC 251 patients, all exported, no errors: 248 identical; only the 3 patients above differ, by their Stainings.
- **Decisions on the open points** (the user, 2026-12-31; only comments and docs changed, the output stays the same):
  - **CD45RA and CD45RO** stay without an Antibody, with the warning. They are not mapped to CD45 (P08575): without a product, clone or vendor, the three antibodies would become one object. Open point for the SDPI team: may a target be a UniProtKB isoform? CD45RO is P08575-4; CD45RA has no single exact isoform. See open point 10 in [Staining-and-Markers.md](Staining-and-Markers.md#open-points).
  - **Has type code** stays empty, and NCIT is not added to `SPHNCode` for it. The value set is ncit:C16295 \|Antibody\| or snomed:68498002 \|Antibody\|, but the NCIt concepts of `HTA12_1` C70798, C112883, C112884 and C158687 are children of ncit:C20401 \|Monoclonal Antibody\|, which is not under C16295.
  - **SCT 21122009** \|Smooth muscle antibody\| stays in `staining_antibody_substance_codes`, only to recognize the antibody in the input. It is never written to the output. It is not in the SNOMED CT CH release nor in the SNOMED CT International Edition 2026-07.
- The JSON schema of the SPHN Connector accepts the UniProtKB and RRID codes (checked 2026-12-31). **Not checked**: its validation of the RDF.

The plan was:

Asked by the user on 2026-12-23. It has two parts: **part A** corrects an error in step 4 and does not need any decision; **part B** adds the Antibody class; its open questions were decided by the user on 2026-12-23. Do part A first. Probe and Marker Panel are not built in this step (decisions 3 to 5).

**What the files have**: read on 2026-12-23 from Orthanc for `HTA7_940` (all 72 instances), `HTMCP-01-16-00266` and `HTA12_1` (the first instance of each series). The WG-26 files name no antibody or probe.

| Patient | Staining steps with a marker | What the step gives |
|---|---|---|
| `HTA7_940` (1 series, 36 channels) | 21 channels with a primary antibody (20 markers, Ki-67 twice with different clones), 6 with only a secondary antibody, 9 with Hoechst 33342 (DNA) | component investigated (SCT 246094008, a code and a text), the product as an RRID code in Using substance, Clone (NCIt C37925), Manufacturer Name (UMLS C0947322), Brand Name (DCM 111529, holds the catalog number), Dilution, fluorophore, Channel (NCIt C44170), Cycle (NCIt C25472), Staining Technique (SCT 703857004) |
| `HTMCP-01-16-00266` (11 series) | 9 immunostains and 1 EBER probe | only one code in Using substance: LOINC, and for IRF4/MUM1 the private code `99PMP:315003` |
| `HTA12_1` (15 series) | 8 fluorescence images with one marker each | component investigated, Channel, Staining Technique; only Ki-67 also has an antibody (`NCIt:C118803 Anti-KI-67 Antibody`) |

#### Part A: a staining step per channel

**What happens now**: `collect_whole_slide_specimen` keeps the Specimen Module of the first converted instance of a series. In `HTA7_940` each instance is one channel, and its Specimen Preparation Sequence has only the staining step of **its own** channel (3 steps: 2 shared ones and 1 staining). So the output has **1 Staining instead of 36**, for a secondary antibody. There is no warning, because all instances have the same slide and specimen identifiers.

**Rule**

- For each specimen, collect the preparation steps over all converted instances of the series. A step of a later instance is added when no step that was kept has the same content items. A step that occurs twice in one instance stays as it is today.
- Match the specimens by Specimen Identifier. Without an identifier, match by position, only when the number of specimens is the same.
- An instance with another slide still gives the warning of step 4, and its steps are not added.
- The Staining steps of one specimen all get the same input and predecessors, as today. The cycle is not used to link them.

**What to expect**: 36 Stainings for `HTA7_940`. Every other patient of step 6 must have the same output as before; report the ones that do not.

#### Part B: the Antibody class

**Schema** (`SDPI_dataset_2027_2_v01.ttl`):

| Class | Properties |
|---|---|
| Antibody | **sdpi:hasTarget 1:1** (Protein, Gene or Variant Descriptor), sphn:hasTypeCode 0:1, sphn:hasProductCode 0:1, sdpi:hasVendorName 0:1, sphn:hasIdentifier 0:1, sphn:hasOrganism 0:1, sdpi:hasReactiveOrganism 0:n, sdpi:hasClonalityCode 0:1 (49616005 or 35310003), sdpi:hasClone 0:1 |
| Probe | **sdpi:hasTarget 1:n** (Gene or Variant Descriptor), sphn:hasType 0:1, sphn:hasProductCode 0:1, sdpi:hasVendorName 0:1, sphn:hasIdentifier 0:1 |
| Marker Panel | sphn:hasIdentifier 0:1, sdpi:hasLotNumber 0:1, sdpi:hasAntibody 0:n, sphn:hasCode 0:n |
| sphn:Protein, sphn:Gene | sphn:hasCode **1:1**; Protein: hasOrganism 0:1; Gene: hasOrganism 0:1, hasProtein 0:n, hasTranscript 0:n |

**The main problem is the target.** It is required and needs a code, e.g. UniProtKB, but no file has one. The files name the marker with LOINC, SNOMED CT, NCIt, UMLS or FMA codes, or as text. So a **marker table** is needed: the code in the file → the UniProtKB accession.

- The marker database v0.1 (see [Staining-and-Markers.md](Staining-and-Markers.md#version-03-draft-2026-12-31)) has the accession for 15 of the markers in these files: BCL2, BCL6, CD3, CD10, CD20, CD45, CD68, CDX2, desmin, IRF4/MUM1, Ki-67, p53, PD-L1, smooth muscle actin and vimentin.
- 13 are not in it, but have one protein: CD4, CD8a, CD11b, CD31, CD79a, CD163, E-cadherin, FOXP3, granzyme B, lamin B1, PCNA, PD-1 and PD-L2. Take the reviewed human entry of UniProtKB and give the list to the user to check. Do not fill them in from memory.
- Pan-cytokeratin (AE1/AE3), collagen type IV and histone H3 are not one protein: they get no Antibody.
- Look up the code first. Lamin B1 needs the text as well: its code is the general `NCIt:C17307 Lamin`, only the text says "Lamin B1" (and the Optical Path Description says "Lamin-A/B/C"). Include it in the list for the user.

**Rules**

- **When an Antibody is created**: the staining step names an antibody product or an immunostain in Using substance, and its marker is in the table. Otherwise the Staining is written without an Antibody, with a warning once per series that names the marker.
- **Do not guess an antibody**: 7 images of `HTA12_1` give a marker and "Fluorescent staining", but no antibody. They get no Antibody.
- **An RRID is not proof of an antibody**: Hoechst 33342 has `RRID:AB_10626776`. The marker (here DNA) decides.
- **Secondary antibodies** give no Antibody: their "component" is rat, rabbit or mouse protein. In channels 5 to 7 the Optical Path Description names the real marker (CD3, Na/K ATPase, CD45RO), but the staining step does not name the primary antibody. Do not combine the two; log it.
- **Antibody fields**: *has clone* from Clone, *has vendor name* from Manufacturer Name, *has identifier* (the catalog number) from Brand Name, *has product code* from the RRID. Type code, clonality, organism and reactive organism stay empty: the files do not give them as a code.
- **One Antibody per product and patient**: equal ones are written once.
- **Staining code**: an "Immune stain" code of the marker table (LOINC, or `99PMP:315003`) → 13269000 \|Immunocytochemical stain\|. A Staining Technique code is used when it is allowed for the Staining (406858009 \|Fluorescent staining\| is under 127790008). An EBER probe gives no code: there is no SNOMED CT procedure for CISH, and the file does not say which technique was used.
- **Probe *has type*** (when Probe is built later) is left out: the value set is not in the official SPHN schema (see the known schema issue in [The SDPI classes](#the-sdpi-classes)), and no file gives the type.
- **Not stored**: the fluorophore, the channel, the cycle and the dilution. SDPI has no property for them (see [Fluorophore and chromogen](Staining-and-Markers.md#fluorophore-and-chromogen)). Log them (debug level).

**Decisions** (the user agreed with all five on 2026-12-23)

| # | Question | Decision |
|---|---|---|
| 1 | Where does the marker table live? | A fixed table in the code, as for the stain substances. The marker database is a draft outside the repository and pathologists have not reviewed it |
| 2 | Is the RRID the *product code*? | Yes, as a Code with the coding system `RRID`. The catalog number is the *identifier*, as in the design |
| 3 | How is the target of the EBER probe coded? | Not yet: it is a viral RNA, HGNC has only human genes, and the marker database has no code. No Probe until there is a code; the Staining is written with a warning. A code from NCBI Gene is possible, but was not looked up |
| 4 | Is the Marker Panel built now? | No. No file names a panel, an identifier or a lot number. The 36 channels of `HTA7_940` are separate staining steps, each with its own reagent |
| 5 | Is the Probe class built now? | No. It waits for a code for question 3; without it no file fills the class |

**What to build**

- `sphn_concepts/sphn_protein.py` and `sdpi_concepts/sdpi_antibody.py`. The target is a Protein only: Gene and Variant Descriptor are not needed, because no file has a mutation-specific antibody.
- *has antibody* (0:n) on `SDPIStaining`, also in `__eq__` and in the JSON.
- `SPHNCode` accepts only a fixed list of coding systems: add `UniProtKB` and `RRID` as a Code. How the SPHN Connector wants a UniProtKB code is not checked.
- The new content items in `parse_specimen_step`, and the marker table in `data_converter.py`.

**Tests**

- Part A, synthetic: one staining step per instance gives one Staining each; the same steps in every instance give no duplicates; two specimens; another slide in a later instance.
- Part B, synthetic: a LOINC immunostain, an RRID with clone and vendor, a marker that is not in the table, a secondary antibody, Hoechst with an RRID, a marker without an antibody, an EBER probe (no Probe, a warning), the same antibody on two slides.
- Real data: `HTA7_940`, `HTMCP-01-16-00266` and `HTA12_1`. Expected with the rules above: 19 stainings with an Antibody in `HTA7_940` (21 without pan-cytokeratin and collagen), 9 in `HTMCP-01-16-00266` and 1 in `HTA12_1`.
- Regression: the WG-26 list and the H&E slides must not change.

**Docs**: "Current state" in [Whole-Slide-Imaging.md](Whole-Slide-Imaging.md#current-state-in-dicom2sphn), the DICOM chapter of [Staining-and-Markers.md](Staining-and-Markers.md#dicom), [CLAUDE.md](../CLAUDE.md) (the list of classes that are not implemented), [README.md](../README.md) and [tests/README.md](../tests/README.md).

### 11. Immunostains, unstained slides and antibodies in the new IDC slides (done 2026-12-31)

Done:

- **Part A**: `staining_immunostain_codes` in `data_converter.py` (25 codes) no longer depends on the marker table. It has the codes listed below. `staining_immunostain_codes_without_marker` has `UMLS:C4317108`: it gives 13269000 and the warning "the marker is missing".
- **Part B**: a staining step whose only substance is SCT 262001002 \|None used\| gives no Staining, and an info message "the slide is not stained" (`create_specimen_description_concepts` in `dicom_specimen_reader.py`).
- **Part C**: the 5 NCIt antibody substances, the anti-ds DNA antibody and the marker codes of the tables below. SCT 13925004 (ds DNA) and LOINC 99086-1 (p40) are in `staining_marker_without_target`, with a warning. The marker table now has 39 markers with 47 codes (46 codes and the text entry for lamin B1), with 38 accessions.
- **Part D**: `get_staining_antibody` also accepts a substance text with a Clone. The Clones `NA` and `n/a` mean "no antibody"; `polyclonal` is not stored as *clone*. `staining_immunostain_clone` gives the clone MOC-31 for `99PMP:315001` and Ber-EP4 for `LN:47010-4`.
- **Part E**: `SPECIMEN_FIXATIVE_2_FIXATION_TYPE` is keyed by coding system and code: 434162003 → NeutralBufferedFormalin, 431510009 → AldehydeBased, `NCIT:C185113` → PAXgeneTissue.
- 32 new tests: 27 in `tests/unit/test_antibody.py` (section "Step 11") and 5 in `tests/unit/test_specimen.py`. `test_marker_table` also checks the new tables. 882 tests in all.
- **Real data** (normal configuration, outputs in the git-ignored `output/step11/`): all 7 patients exported, no errors. The numbers are as expected in the table below:
  - `HTMCP-02-06-01032`: 5 Stainings with a code, 3 Antibodies (TTF-1, synaptophysin, chromogranin A).
  - `HTMCP-03-06-02026`: 13 with a code, 10 Antibodies, 9 different (p16 twice). MOC-31 and Ber-EP4 are two Antibodies.
  - `MSB-04347`: 1 with 13269000, no Antibody, the warning "the marker is missing". `MSB-00440`: no Staining, the info message.
  - `MSB-07686` (1, H&E) and `GTEX-17HHY` (31, H&E): no change.
  - `HTA9_1`: 79 with 406858009, 25 Antibodies, 24 different. The 13 CyCIF Antibodies have no clone. The 12 multiplex IHC Antibodies have their clone (e.g. PD-L1 E1L3N).
- **Warnings** in these patients: p40 (once in each HTMCP patient); pan-cytokeratin and ds DNA in `HTA9_1`; 9 `HTA9_1` markers not in the table: CCR2 (NCIt C101577), CD11c (SCT 46959001), CD169 and CD208 (both `UMLS:C0142251`), CD66b (SCT 8164002), EOMES (NCIt C102928), HLA class I (NCIt C20706), HLA class II (NCIt C20705) and T-bet (NCIt C104249); the known Narrow illumination color.
- **Part E, real data** (a temporary configuration with the fallback date 1800-01-01, deleted after use): the 31 samples of `GTEX-17HHY` have the fixation type PAXgeneTissue. `HTMCP-03-06-02026` names no fixative. No fixative warnings.
- **Regression against step 10**: WG-26 140 patients, 136 exported, 4 with nothing to export, no errors: 136 identical. IDC 258 patients, all exported, no errors: the 251 old patients are identical; the 7 new ones are the same as in the separate run. So no patient in the two lists showed the general formalin with a collection date.
- **Not done**: `MSB-07686` was not run with the radiology list `scripts/patient_ids.txt`; its output in the IDC list did not change.

The plan was:

The user added 7 IDC patients to Orthanc on 2026-12-31 (see [More IDC slides](#more-idc-slides-added-2026-12-31)). All 7 are exported without an error, but the output has four gaps (parts A to D). Part E is a small addition. The user decided the open questions on 2026-12-31 (see the table below), so all parts can be built.

**What the output has now** (normal configuration, code of commit `17ed3a1`):

| Patient | Stainings | With a code | With an Antibody |
|---|---|---|---|
| `HTMCP-02-06-01032` | 5 | 1 (H&E) | 0 |
| `HTMCP-03-06-02026` | 13 | 3 (2 H&E, p53) | 1 (p53) |
| `MSB-04347` | 1 | 0 | 0 |
| `MSB-00440` | 1 (wrong, the slide is not stained) | 0 | 0 |
| `MSB-07686` | 1 | 1 (H&E) | 0 |
| `GTEX-17HHY` | 31 | 31 (H&E) | 0 |
| `HTA9_1` | 79 (55 CyCIF, 24 multiplex IHC) | 79 (406858009) | 11 (7 and 4) |

#### Part A: every immunostain gets a staining code

**What happens now**: `staining_immunostain_codes` has only the 9 immunostains of the marker table. Any other immunostain gives a Staining without a code, also when its target is known by another code (vimentin). This affects 15 of the 16 single-marker immunostains of the new slides.

**Rule**: the list of immunostain codes does not depend on the marker table. A code in this list gives 13269000 \|Immunocytochemical stain\|, with or without a target. Add:

- LOINC: `49556-4` p16INK4a, `47010-4` Ber-EP4, `99086-1` p40, `40557-1` progesterone receptor, `40556-3` estrogen receptor, `10519-7` vimentin, `10469-5` carcinoembryonic antigen, `10514-8` synaptophysin, `10472-9` chromogranin, `40564-7` TTF-1;
- the private codes of the CGCI files: `99PMP:315001` MOC-31 anti-EpCAM, `99PMP:315002` p63;
- `UMLS:C4317108` Immunohistochemical stain, which names no marker (`MSB-04347`);
- LOINC codes of other CGCI patients in the IDC index, not on Orthanc: `10442-2` CD56, `29603-8` CD5, `50309-4` CD138.

Match on the codes, not on the text "Immune stain". An immunostain without a target gives no Antibody and the existing warning "not in the marker table". For `C4317108` the warning must say that the marker is missing. The EBER probe stays as it is.

#### Part B: no Staining for an unstained slide

`MSB-00440` has a staining step with "Using substance" = `SCT:262001002 None used`; its series description is "FF PE Unstained". The output has a Staining without a code and a warning.

**Rule**: a staining step whose only substance is 262001002 gives no Staining, and an info message instead of the warning. The slide, the sample and the other steps stay the same.

#### Part C: more antibody codes and marker codes

**What happens now**: `HTA9_1` names antibodies with NCIt codes that are not in `staining_antibody_substance_codes`. The step then counts as a step without an antibody, which is only a debug message. The marker codes of these channels are not in the marker table either.

Add the antibody substances (only to recognize the antibody, as in step 10) and the marker codes:

| Antibody substance (NCIt) | Marker code in "Component investigated" | UniProtKB |
|---|---|---|
| C112888 Anti-CD8 Monoclonal Antibody | SCT 54237000 CD8 | P01732 (CD8a, as in the table) |
| C118801 Anti-BCL2 Antibody | LN LP37239-8 BCL2 Antigen | P10415 (as in the table) |
| C118805 Anti-Estrogen Receptor Antibody | NCIt C17069 Estrogen Receptor | P03372 |
| C129670 ERBB2 Antibody | NCIt C17319 ERBB2 | P04626 |
| C122777 EGFR Antibody | SCT 86960007 Epidermal growth factor-urogastrone receptor | P00533 |

`NCIt:C114565 Anti-ds DNA Antibody` is an antibody against DNA, not against a protein: no Antibody. Add it to the substances and its marker SCT 13925004 to `staining_marker_without_target`, with a warning.

The immunostains of part A need a target too:

| Immunostain | UniProtKB | Source |
|---|---|---|
| Vimentin | P08670 | in the marker table |
| Estrogen receptor | P03372 | marker database v0.2 |
| Progesterone receptor | P06401 | marker database v0.2 |
| p63 | Q9H3D4 | marker database v0.2 |
| TTF-1 (NKX2-1) | P43699 | marker database v0.2 |
| Synaptophysin | P08247 | marker database v0.2 |
| Chromogranin (as chromogranin A) | P10645 | marker database v0.2 |
| p16INK4a (CDKN2A) | P42771 | UniProt |
| Carcinoembryonic antigen (CEACAM5) | P06731 | UniProt |
| MOC-31, Ber-EP4 (EpCAM) | P16422 | UniProt |
| p40 | none, see decision 2 | |

HER2 (P04626) is in the marker database v0.2, EGFR (P00533) is not (it was added in v0.3). All accessions of both tables were looked up at UniProt on 2026-12-31 (gene name, human, reviewed). The user approved them on the same day.

#### Part D: an antibody that is named only in text

**What happens now**: in the multiplex IHC series of `HTA9_1` most channels name the antibody as text in "Using substance" (e.g. `anti PD-L1`), with a Clone (`E1L3N`), a Manufacturer Name and a catalog number, but without a code. The step gives no Antibody and only a debug message.

**Rule**: a staining step also names an antibody when "Using substance" has a text and the step has a Clone (NCIt C37925) with a value other than `NA`. The target still comes from the coded marker, never from the text. Steps without a Clone stay as they are.

- The hematoxylin step has the Clone `NA` and must give no Antibody.
- EOMES has the Clone `polyclonal`. That is not a clone: do not store it as *clone*. (EOMES is not in the marker table, so there is no Antibody now.)
- The pan-cytokeratin channel (AE1/AE3) gives the warning of step 10 and no Antibody.
- **CD169 has the wrong code**: the file uses `UMLS:C0142251` for both CD208 and CD169. Do not add this code to the marker table.

#### Part E: the fixatives PAXgene and formalin

`GTEX-17HHY` has the fixative `NCIt:C185113 PAXgene Tissue System`. The SPHN value set `sphn:Sample_fixationType` has the member `PAXgeneTissue`, but `SPECIMEN_FIXATIVE_2_FIXATION_TYPE` has only SNOMED CT codes. Add the coding system to its key and map this code. Map the general formalin `SCT 431510009` to `AldehydeBased` (decision 5). Both are only visible in the output when there is a sample, so with a (fallback) collection date.

**Decisions** (the user agreed with all five on 2026-12-31)

| # | Question | Decision |
|---|---|---|
| 1 | Is the rule of part D enough to create an Antibody? | Yes: the file names the product, and nothing is guessed |
| 2 | Does p40 get the target p63 (Q9H3D4)? | No. p40 is the ΔNp63 form of p63. In these files nothing else tells the two antibodies apart, so they would become one object, as with CD45RO (step 10). It gets 13269000 and a warning, no Antibody |
| 3 | MOC-31 and Ber-EP4 are two clones against EpCAM, but the file gives them only in the code. Is the clone filled from the code? | Yes, for these two codes. Without it the two antibodies become one object |
| 4 | Are the accessions of part C correct? | Yes, approved |
| 5 | Formalin without "buffered" (`SCT 431510009`) is not stored now. Is it `AldehydeBased`? | Yes: it is true for both kinds of formalin, and the value set has no general formalin |

**What to expect**:

| Patient | Stainings | With a code | With an Antibody |
|---|---|---|---|
| `HTMCP-02-06-01032` | 5 | 5 | 3 (TTF-1, synaptophysin, chromogranin A) |
| `HTMCP-03-06-02026` | 13 | 13 | 10 of the 11 immunostains (not p40; p16 is on two slides) |
| `MSB-04347` | 1 | 1 | 0 |
| `MSB-00440` | 0 | – | – |
| `HTA9_1` | 79 | 79 | 25: 13 CyCIF (CD8 is in two channels) and 12 multiplex IHC |

The 12 of the multiplex IHC series are CD45, CD20, CD3, Ki-67 and CD8 (with a code), and PD-L1, granzyme B, CD68, FOXP3, PD-1, CD163 and CD11b (part D). `MSB-07686` and `GTEX-17HHY` do not change without a collection date.

**Tests**

- Synthetic: an immunostain without a target; `C4317108`; "None used" alone; each new antibody code; a text with a Clone, with the Clone `NA`, and without a Clone; the two EpCAM clones on two slides (two Antibodies); p40; PAXgene and the general formalin with a collection date.
- Real data: the 7 new patients. Add them to `scripts/patient_ids_wsi_idc.txt` (git-ignored).
- Regression against step 10 (`output/step10/b_wg26_all` and `output/step10/b_idc`): no change is expected, except the fixation type of samples with the general formalin (decision 5): only patients with a collection date have samples. Check that nothing else differs in them, and report every patient that differs. `MSB-07686` is also in the radiology list `scripts/patient_ids.txt`.

**Docs**: "Current state" in [Whole-Slide-Imaging.md](Whole-Slide-Imaging.md#current-state-in-dicom2sphn) (also the fixation type), and the DICOM chapter of [Staining-and-Markers.md](Staining-and-Markers.md#dicom).

**Not part of this step**

- All slides of a CGCI patient have the same Specimen Identifier. With a fallback collection date, the 13 slides of `HTMCP-03-06-02026` share one Tissue Section, although they are 13 sections. The file does not say more.
- The Illumination Color `SCT 134223000 Narrow` of `HTA9_1` is not in the SDPI value set: a warning, not stored.
- `HTA9_1` calls the multiplex IHC series fluorescent (Staining Technique 406858009). The code writes what the file says.

### 12. JSON format for the SPHN Connector (done 2027-01-01)

Done:

- **Part A**: `get_json_dict` of `sphn_concepts/sphn_imaging_series.py` writes the frames with `write_target_concept=self.sphn_schema.has_sdpi_schema()`. The CT, MR, PET, X-ray and whole-slide series are not changed.
- **Part B**: `generate_json_string_for_sphn_connector` of `data_store.py` writes the trials with `content` as before, so that the Imaging Procedures are written once, and then moves the list `sphn:ClinicalTrialStudy` to `supporting_concepts`. This object comes after `content`, and only when it is not empty.
- 6 tests in `tests/unit/test_connector_json.py`. 888 tests in all.
- **Regression against step 11** (outputs in the git-ignored `output/step12/`; `tests/regression/compare_outputs.py` always ignores `target_concept`, so it was counted separately):
  - WG-26: 140 patients, 136 exported, 4 with nothing to export, no errors: 136 identical. IDC: 258 patients, all exported, no errors: 258 identical. In the IDC output, all 1,984 frames of general imaging series (38 files) now have a `target_concept`; in step 11 none had one.
  - The 97 radiology patients of `scripts/patient_ids_subset.txt`, each run with the committed code of step 11 (a baseline, in a temporary worktree) and with the new code, all exported without an error:
    - Normal configuration (SPHN + SDPI, setting off): 97 identical. All 58 frames of general imaging series (14 files) now have a `target_concept`.
    - SPHN + SDPI with `add_clinical_trial_study` on: 91 identical. The 6 that differ (`ACRIN-6698-284443`, `ACRIN-6698-412296`, `ACRIN-NSCLC-FDG-PET-082`, `ACRIN-NSCLC-FDG-PET-131`, `ISPY1_1002`, `ISPY1_1147`) have their one trial in `supporting_concepts` instead of `content`, with the same identifier, name and Imaging Procedures. The references point to the Imaging Procedures in `content`.
    - SPHN only with the setting on: the same 6 patients, the same difference. No frame has a `target_concept`.
  - The full radiology list `scripts/patient_ids.txt` (8,390 patients, about 65 hours per run) was not run. The user chose the subset on 2027-01-01.
- **JSON schema of the Connector** (the schemas and the validator of [SPHN-Connector-Test.md](SPHN-Connector-Test.md#checked-without-the-connector)): all files of step 12 are valid. The 394 whole-slide files (SPHN + SDPI): 394. The 97 radiology files: 97 in each of the three configurations (before: 83, 81 and 91).
- **Not checked**: the upload of these files to the Connector.

The plan was:

The output was compared with the JSON schema that the SPHN Connector makes for SPHN 2027.1 and SDPI (how: [SPHN-Connector-Test.md](SPHN-Connector-Test.md#checked-without-the-connector)). Two errors were found. The Connector rejects a file with one of them. **Start after step 11 is finished and committed**, so that its regression run is not disturbed.

#### Part A: target concept of the frames in a general imaging series

- **Error**: with SDPI, *has imaging frame* of `sphn:ImagingSeries` can point to `sphn:ImagingFrame` or to its child `sdpi:WholeSlideImagingFrame`. The Connector then requires `target_concept` in each frame. We do not write it.
- **Fix**: in `get_json_dict` of `sphn_concepts/sphn_imaging_series.py`, call the `get_json_dict` of the frames with `write_target_concept=self.sphn_schema.has_sdpi_schema()`. The frame class already supports this argument.
- **Only with SDPI**: without the SDPI schema the field is not allowed, so the output must stay as it is now.
- **Do not change** the CT, MR, PET, X-ray and whole-slide series. Their frames have one possible class, and the field is not allowed there.

#### Part B: the clinical trial study is a supporting concept

- **Error**: `sphn:ClinicalTrialStudy` is written in `content`. No concept of the patient points to it and it has no *has subject pseudo identifier*, so the Connector expects it in `supporting_concepts`. That is a separate object next to `content`, with the same form: a list per concept. This error is there with and without SDPI, but only when `add_clinical_trial_study` is on (default: off).
- **Fix**: in `generate_json_string_for_sphn_connector` of `data_store.py`, write the trials to a dict `supporting_concepts`, and add it to the output after `content` only when it is not empty.
- **Keep the references clean**: `get_json_dict` of the trial also passes its dict to the Imaging Procedures. They must not be written a second time in `supporting_concepts`; there the trial has only their `id`.

**What to expect** (both fixes were tested on copies of the output files, not in the code):

| Files | Project | Valid now | Valid with both fixes |
|---|---|---|---|
| Step 9 with the setting on (104), step 10 (387) and step 11 (7) | SPHN + SDPI | 437 of 498 | 498 |
| The 97 radiology patients of step 9 with the setting on | SPHN only | 91 of 97 | 97 |

**Tests**

- Synthetic: a general imaging series with and without the SDPI schema; a CT series with the SDPI schema (no `target_concept` in its frames); the output with a trial (in `supporting_concepts`, not in `content`, and each Imaging Procedure written once); the output without a trial (no `supporting_concepts`).
- Regression against step 11: the only difference is the `target_concept` in the frames of `sphn:ImagingSeries`. With the setting on, also the place of the trial. Report every other difference.
- The new files are then compared with the JSON schema of the Connector again.

**Docs**: "Known errors" in [SPHN-Connector-Test.md](SPHN-Connector-Test.md#known-errors), and "The SPHN concept" and "Not checked" in [Clinical-Trial-Study.md](Clinical-Trial-Study.md).

## Test data

### Test data on Orthanc

Inventory of 2026-12-21 (QIDO-RS, series level):

- 251 studies with SM series: **310 SM series** (308 on a second count on 2026-12-22: the QIDO-RS list had two series twice, because one study is stored for two patients, `PX7832548325932` and `Aliza-test-0035`; 295 different Series Instance UIDs), 62 annotation (ANN) and 3 SR series, about 3,700 instances, 140 PatientIDs.
- Manufacturers (SM series): 3DHISTECH 105, Hamamatsu 54, Leica/Aperio 61 (6 + 8 converted from SVS by PixelMed), Roche Ventana 28, Philips 16, Huron 12, Pramana 10, Objective Imaging 6, Hologic 4, Grundium 3, SYI 3, Motic 2, generic-tiff 2, and one each of PathQA, Google, SamanTree and Nference.
- `scripts/patient_ids_wsi.txt`: all 140 PatientIDs, each with a comment that lists its SM series, other modalities and scanners. `scripts/patient_ids_wsi_subset.txt`: 13 PatientIDs that together cover all 18 manufacturer names (upper and lower case not counted apart). Both files are git-ignored (`scripts/patient_ids*.txt`).
- 30 studies (30 SM series, about 100 GB) had no PatientID. On 2026-12-21 they got the fake PatientIDs `WG26-NOPID-01` to `WG26-NOPID-30` (PatientName `WG26^NoPID01` …) on Orthanc, with a study modify that kept the Study, Series and SOP Instance UIDs. The files on the Orthanc workstation still have no PatientID. Decision (2026-12-22): empty PatientIDs are not expected, but the code handles them. A study that the server returns without the requested PatientID (missing, empty or another one) is skipped with a warning, because no SPHN SubjectPseudoIdentifier can be made without it. A PatientID with `*`, `?` or `\` is rejected with exit code 1. `scripts/find_studies_without_patient_id.py` lists the studies on the server that cannot be processed; on 2026-12-22 it found none among 21,548 studies. See [README.md](../README.md#the-patientid).
- Patient `95369d6b1530df5c` collects 47 SM series of many vendors (the WG-26 NOLIS data); one run of it is long.
- Patient `Aliza-test-0035` of the radiology list `scripts/patient_ids.txt` also has 2 SM series (Aperio converted by PixelMed). After step 2 its output changes, which the regression comparison must expect.
- **CPTAC-LUAD slides and the radiology list**: 38 of the 244 CPTAC-LUAD patients with slides in IDC are also in `scripts/patient_ids.txt`, among them `C3L-00422`, the default patient of the command line. Their slides are on Orthanc since 2026-12-22, so a run of these patients also finds SM series, and the regression comparison must expect new output for them. Since step 2 the code writes one frame per selected instance, not one per tile, so the extra time is limited. Compare only the other series, or use a baseline made before 2026-12-22. The same holds for `TCGA-38-4628`, which is also in the radiology list.
- The deep attributes (optical paths, focus, specimen) were not read over DICOMweb, because that was too slow; see the next section.

### What the files fill in

On 2026-12-21 the user ran a read-only header inventory on the WG-26 files on the Orthanc workstation: **3,736 whole-slide instances in 295 series, 4,942 optical path items** (the files are a slightly different set than the 310 SM series on Orthanc, and the 30 files of the `WG26-NOPID` studies still have no PatientID there). What it means for the implementation:

**Image type and organization**

- Image Type value 3 has more values than the four of the first proposal for the configuration (all seven are allowed since step 2): `VOLUME` 3,216, `LABEL` 244, `OVERVIEW` 113, **`LOCALIZER` 71, `REGIONLOCALIZER` 54**, `THUMBNAIL` 36, **`MACRO` 2**. Skip values that the configuration does not list, and say in the docs which values exist.
- Dimension Organization Type: `TILED_FULL` 2,024, **empty 1,495**, `3D` 169, `TILED_SPARSE` 48. Do not depend on it.
- **Pyramid UID is almost never present** (only Leica, Philips and Google, 49 instances). Find the pyramid levels without it (per series, optical path and focal planes, the largest Total Pixel Matrix is the base).
- Total Pixel Matrix Focal Planes is missing in 1,504 instances; where present it is 1 to 65. Extended Depth of Field is `YES` in 271 instances, with 5 to 14 focal planes.
- Focus Method is always present (`AUTO` 2,307, `MANUAL` 1,429).

**Size and resolution**

- The Total Pixel Matrix is missing in 48 instances, the Pixel Spacing in 61, and in 8 Aperio instances the Pixel Spacing is `0.000`. Handle missing and zero values.
- **The Imaged Volume is often wrong**: in 298 of the `VOLUME` instances it differs by more than 1 % from Total Pixel Matrix × Pixel Spacing. Roche, Grundium and Aperio differ by 1 to 4 % (rounded Pixel Spacing); Huron writes it in a unit about 0.1 mm per pixel whatever the level; SYI about 1,000 times too large; Philips and Leica scale it wrongly at the lower pyramid levels. This confirms the decision to only check it: use a tolerance of a few percent and log the warning once per series, not per instance.

**Optical paths**

- 1 optical path per instance, except 3DHISTECH fluorescence instances with 3 (603 instances), so one instance gives three optical paths. Which frames belong to which path is given by the dimension organization or the Optical Path Identification Sequence per frame; check this in the files before relying on it.
- Illumination type is always present: epifluorescence 1,812, transmission 1,582, brightfield 1,449; sometimes two codes in one item (0:n fits). There are wrong codes: `SRT:R-102C0 FULL Spectrum` (a color, 58 items) and a placeholder `DCM:T0001 ConceptCodeMeaning` (16 items) as illumination type, and `DCM:11744 Brightfield illumination` as illumination color (184 items). Check codes against the value set and leave out the ones that do not fit, with a warning.
- Illumination color: `Full Spectrum` (3,052, SRT or SCT). Illuminator type (LED, 345 items), lenses (171), objective power (605, also as `40.000000`) and numerical aperture (132) are rare.
- **Illumination Wave Length is `0.0` in 1,599 items**: treat 0 as no value. Real values: 440, 521, 607, 500, 488 nm.
- Filters: only `DCM:111609 No filter` (72 light path, 138 image path items), and **no filter wavelength or pass band in any file**. "No filter" gives no Optical Filter (see [Decisions already made](#decisions-already-made)).
- Optical Path Description (3,246 items): `Brightfield`, `Transmitted Light` and channel names (`DAPI`, `FITC`, `TRITC`, `Rhodamine`, also misspelt `TRICT`, and in other cases `Dapi`). An ICC profile is in 4,632 items (not in the SDPI model).

**Slide and specimen**

- Container Identifier is nearly always present; the Container Type Code in 48 % (`Microscope slide`, as SCT 433466003 and as the retired SRT codes A-0101B and G-8439). The Barcode Value is in 32 %.
- Every instance but 3 has exactly one Specimen Description item, but **only 121 of the 269 series (`VOLUME` images) have preparation steps**; the others give only a Specimen Identifier, often the same as the Container Identifier, or a placeholder (`?`, `Unknown`, `xyz`).
- **Block and section**: DICOM has no Block ID or Section ID attribute; each step names the specimen it applies to (Specimen Identifier), with its Parent Specimen Identifier, parent specimen type and container. Only **4 series** (3 Leica TCGA, 1 Huron) give the full chain *part (vial) → block (Tissue cassette) → slide (Block sectioning)*, e.g. `TCGA-AF-2687-01Z` → `TCGA-AF-2687-01Z-00` (cassette) → `TCGA-AF-2687-01Z-00-DX1` (slide). In 45 series (Leica, 3DHISTECH, Huron) a slide has a parent specimen identifier such as `D19-1001 A-1` for the slide `D19-1001 A-1-1`, with the type "Tissue specimen" and no container, so it is not stated that the parent is a block. The Huron chain repeats the slide identifier in every step, also in the one with the cassette, and names the parent `HDP202505`, so it gives no Tissue Block (checked in [step 8](#8-preparation-steps-without-a-value-type-done-2026-12-23)). Section thickness, level and number of sections are in no file. Create a Tissue Block only when the parent's container is a tissue cassette (see [Decisions already made](#decisions-already-made)); do not guess it from the sampling method or the shape of an identifier. The Tissue Section is the specimen on the slide (the Specimen Description item).
- **Limits of this test data for block and section**: the WG-26 data can test the full block and section mapping on only these 4 series, so use TCGA slides from IDC as well (see [Other IDC collections](#other-idc-collections)) and cover the other cases with synthetic datasets. For real block and section data (block and section identifiers, thickness, level, number of sections) the laboratory information system (LIS) is the better source; DICOM2SPHN does not read a LIS.
- Typical content of the steps: processing type (specimen processing, staining, sampling), collection (excision, biopsy), sampling method (dissection), fixative (neutral buffered formalin, formalin, formaldehyde), embedding medium (paraffin wax), and the stains (**hematoxylin and eosin** in most, also spirit-soluble eosin and silver stain), with parent specimen identifiers and types.
- **The same concept comes with SCT codes, retired SRT codes and DCM codes** (e.g. "Using substance" as SCT 424361007 and SRT G-C350; "Fixative" as SCT 430864009 and SRT F-6221B, also with the meaning "Tissue Fixative"), and with errors: `DCM:111797` instead of 111707, `SRT:F6221B` without the hyphen, `SRT:111726` with a DCM code value, a concept name meaning ending in `")`, and the code meaning as the value (`Fixative`, `Tissue stain`). Match on code values through the existing SRT → SCT mapping, never on the meaning, and log what is not recognized.
- Fixative and embedding medium belong to the Sample (*has fixation type*, a value set); the stains to Staining.

**Codes in general**: a large part of the files uses retired SNOMED-RT (SRT) codes (colors, illuminator, lenses, container type, specimen concepts). Use the SRT → SNOMED CT mapping of pydicom that `data_converter.py` already uses for radiology; a code that is not in it gives a warning.

### Other IDC collections

Checked on 2026-12-22 with the IDC API v3 (IDC release v26): the slide index of all collections, and the header of **one slide per type**, so other slides may differ. A few patients are enough. The four patients of the table are on Orthanc:

| Collection | Useful for | Suggested patient | Size of the slides |
|---|---|---|---|
| TCGA-LUAD (`tcga_luad`) | Full specimen chain, paraffin and frozen slides, CT of the same patient | `TCGA-38-4628` (1 FFPE, 4 frozen slides, CT) | 0.5 GB |
| CGCI-HTMCP-DLBCL (`cgci_htmcp_dlbcl`) | Single-marker immunostains and an EBER probe | `HTMCP-01-16-00266` (11 slides, one of them H&E) | 0.7 GB |
| HTAN-WUSTL (`htan_wustl`) | Multiplexed images, one optical path per marker | `HTA12_1` (15 series) | 0.1 GB |
| HTAN-HMS (`htan_hms`) | Antibody details, fluorophore, wavelengths | `HTA7_940` (36 channels) | 53 GB; about 0.4 GB for the two smallest pyramid levels only |

TCGA is CC BY 3.0, the other three are CC BY 4.0.

**On Orthanc** (checked on 2026-12-22 against the IDC index): all 1,137 CPTAC-LUAD series of 244 patients, and the 5, 11 and 15 SM series of `TCGA-38-4628`, `HTMCP-01-16-00266` and `HTA12_1`, each with the number of instances of the index. `HTA7_940` has 72 of its 216 instances, as planned.

The part of `HTA7_940` on Orthanc has 72 files: 36 channels at 1169 × 1698 and 585 × 849 pixels. The real base level (18698 × 27161) is not in it, so the code takes the 1169 × 1698 level as the base. Use it to test channels, antibodies and optics, not the size of the slide.

What the headers show:

- **TCGA** (one FFPE and one frozen slide read): both have the full chain *specimen → vial → Tissue cassette → Microscope slide (Block sectioning)*, with the fixative and embedding on the block and the staining on the slide. The frozen block has the embedding medium SCT 433469005 |Tissue freezing medium| and no fixative.
- **CGCI** (one BCL2 and one EBER slide read): one staining step, no block. "Using substance" is a **LOINC** code for the marker, e.g. `LN:33054-8 BCL2 Ag Immune stain` and `LN:68466-2 Epstein-Barr virus-encoded RNA (EBER) probe`. It names the target, not the antibody product.
- **HTAN** (one slide each of WUSTL, OHSU and HMS read): one instance per channel and pyramid level, so the base level of `HTA7_940` alone has 36 instances with one optical path each. The marker is in Optical Path Description, and the staining step repeats it with a `Channel` item equal to the Optical Path Identifier. This links a marker to its optical path.
- **HTAN-HMS** has the most detail. The CD8a channel gives the antibody (`RRID:AB_2574149`), Clone `AMC908`, Manufacturer Name, Brand Name (it holds the catalog number `50-0008-82`), Dilution, `Using Fluorophore` (text, `eFluor 660`), the cycle, the Illumination Wave Length 651 nm and a filter pass-through wavelength of 692 nm.

Points to watch:

- That 692 nm is in the **Light Path** Filter attribute (0022,0001), but it is longer than the illumination wavelength, so it is probably the emission filter, which belongs in the image path. Map it as the file says and log a warning; ask the user before correcting it.
- The Numerical Aperture in the same file is `075`, probably meant as 0.75. Do not correct it silently: an aperture above 1.7 is not plausible and gives a warning (immersion oil allows up to about 1.52, special objectives up to about 1.7; limit raised from 1.5 on 2026-12-22).
- In HTAN the slide is made by Block sectioning, but its parent is the collected specimen itself (type "Gross specimen", no cassette). That parent is not a Tissue Block but a general SPHN Sample, because there is no cassette (see [Decisions already made](#decisions-already-made)).

### More IDC slides (added 2026-12-31)

The user added these slides to Orthanc on 2026-12-31: 54 slide series, each with the number of instances of the IDC index (release v26), except `HTA9_1`, which has the two parts below. `GTEX-17HHY` has all 31 slides. The headers were read on the same day (one instance per series, 6 of the 31 GTEx slides, all channels of `HTA9_1`); what they show is in [step 11](#11-immunostains-unstained-slides-and-antibodies-in-the-new-idc-slides-done-2026-12-31). No slide gives a collection date. All are CC BY 4.0. The text below is the plan for the download.

| Patient (collection) | Size | What it adds |
|---|---|---|
| `HTMCP-02-06-01032` (`cgci_htmcp_lc`) | 0.5 GB | 5 slides: H&E, TTF-1, p40, synaptophysin, chromogranin |
| `HTMCP-03-06-02026` (`cgci_htmcp_cc`) | 4.6 GB | 13 slides: H&E, ER, PR, p16, p53, p63, p40, CEA, EpCAM (MOC-31 and Ber-EP4), vimentin |
| `MSB-04347` (`cmb_lca`) | 0.06 GB | "Immunohistochemical stain" without a marker |
| `MSB-00440` (`cmb_mml`) | 0.2 GB for the slide | A slide with "None used" as stain; the CT is already on Orthanc |
| `MSB-07686` (`cmb_lca`) | 0.2 GB for the slide | A slide of a patient whose CT and PET are already on Orthanc; the index gives no fixative for the slide |
| `GTEX-17HHY` (`gtex`) | 11 MB for the smallest slide, 7.3 GB for all 31 | PAXgene as fixative |
| `HTA9_1` (`htan_ohsu`) | 0.33 GB for the two parts below, 332 GB for all | Multiplexed images: one small series, and one with 55 channels and antibodies against ER, HER2, EGFR and BCL2 |

- Start with the first five, about 5.6 GB. For `GTEX-17HHY` and `HTA9_1`, download single series only. For `MSB-00440` and `MSB-07686`, download only the slide series: `1.3.6.1.4.1.5962.99.1.3900475390.676943277.1756247164926.4.0` and `1.3.6.1.4.1.5962.99.1.4005369985.556154057.1756352059521.4.0`.
- For `HTA9_1`, take two parts:
  - The complete series `1.3.6.1.4.1.5962.99.1.2001435088.1627843431.1655563876816.4.0` (multiplex IHC, 120 instances, 200 MB): CD3, CD8, CD20, CD45, Ki-67, ds DNA and hematoxylin.
  - The three smallest pyramid levels of `1.3.6.1.4.1.5962.99.1.2013779705.1546490180.1655576221433.4.0` (CyCIF, 165 of 330 instances, 132 MB of 9.8 GB). This is the smallest series with an antibody against ER. The real base level (7627 × 7614) is then missing, so the code takes 953 × 951 as the base, as for `HTA7_940`. Do not use it to test the size of the slide.
- **Expect warnings and no Antibody** for most markers of the two CGCI patients: they are not in the marker table of `data_converter.py`. Several (e.g. ER, PR, p40, p63, TTF1, synaptophysin, chromogranin A) are in the marker database v0.2.
- Not chosen: the other H&E collections (more of the same), `cgci_blgsp` (almost only markers that are already tested), and more of `htan_hms` and `htan_tnp_sardana` (43 GB or more per fluorescence series, similar to `HTA7_940`).
- These slides do not add scanner variety: nearly all IDC slides were converted with the same software (PixelMed). The slide index has no collection date and no block or section details.
- The output of `MSB-00440` and `MSB-07686` now also has their slide. `MSB-07686` is in the radiology list `scripts/patient_ids.txt`, so a regression comparison must expect that.
- Download with the Python package `idc-index` in a separate environment, to a folder outside the repository, e.g. `idc download HTMCP-02-06-01032`. This command was not tried. The AWS command line tool also works without an account: `aws s3 cp --recursive --no-sign-request` with the `series_aws_url` of the IDC index (tried as a dry run for `HTA9_1`).

## Later, not in this brief

**Probe and Marker Panel**: not built in [step 10](#10-antibody-probe-and-marker-panel-done-2026-12-23). Probe waits for a code for the EBER target, Marker Panel for a file that names a panel.

**Molecular Test, Molecular Test Result and Variant Finding** describe results. No source for them was found in the whole-slide images; they come from the laboratory system. Molecular Test and Molecular Test Result also need Python classes for their SPHN parents (sphn:LabTest, sphn:LabResult) and for some ranges (e.g. sphn:Organism, sphn:LabAnalyzer, sphn:ReferenceValue), which the code does not have yet. Start them only when the user asks.

## Updating the docs

- [Whole-Slide-Imaging.md](Whole-Slide-Imaging.md): "Current state in DICOM2SPHN", the steps (mark the done ones) and "Configuration".
- [Supported_DICOM_SOP_Classes.md](Supported_DICOM_SOP_Classes.md): the whole-slide SOP class maps to the SDPI classes when the SDPI schema is loaded.
- [README.md](../README.md): features and configuration.
- [tests/README.md](../tests/README.md): the new test files and the SDPI schema file.
- This brief: mark the steps that are done, also in the first paragraph, or remove it when everything is implemented.
