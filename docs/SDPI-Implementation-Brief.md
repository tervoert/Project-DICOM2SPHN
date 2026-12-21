# Implementation brief: whole-slide imaging and the SDPI classes

This is the plan for implementing the whole-slide imaging (WSI) support and the Python classes of the SDPI pathology extension in DICOM2SPHN. It was written on 2026-12-21 for the Claude session that implements it; read [CLAUDE.md](../CLAUDE.md) first. Nothing of it is implemented yet.

## Goal

DICOM VL Whole Slide Microscopy instances (modality `SM`) become:

- one SDPI Whole Slide Imaging Series per DICOM series, with its optical paths, focus method, extended depth of field and slide;
- one SDPI Whole Slide Imaging Frame per selected pyramid level (not per tile);
- the slide, the tissue section and block, and the staining, as far as the Specimen module describes them.

Today a whole-slide instance gives one SPHN ImagingFrame per tile, and none of the WSI attributes is read (see "Current state in DICOM2SPHN" in [Whole-Slide-Imaging.md](Whole-Slide-Imaging.md#current-state-in-dicom2sphn)).

## Sources

| What | Where |
|---|---|
| Design of the mapping, the DICOM attribute table and the proposed configuration | [Whole-Slide-Imaging.md](Whole-Slide-Imaging.md) |
| Staining, antibody, probe, marker panel, molecular test and result | [Staining-and-Markers.md](Staining-and-Markers.md) |
| Sample Processing predecessors, `model_rebuild()` | [Sample-Processing.md](Sample-Processing.md) |
| SDPI schema (classes, properties, cardinalities, value sets) | `C:\Users\Edwin\myData\UZH\BMI2\Project-Pathology\SDPI - docs - 2026-12-18\SDPI_dataset_2027_2_v01.ttl` |
| SDPI dataset workbook (descriptions, standards, value sets) | `...\SDPI - docs - 2026-12-18\SPHN-v2027-1-prerelease-template-and-SDPI-dataset_2026-12-18_v06.xlsx` |
| SPHN schema | the official `sphn_rdf_schema_pre2027-1.ttl`, path in `config.toml` |
| Test data | 1. The DICOM WG-26 (Pathology) connectathon and sample data on the Orthanc server of `config.toml`; patient lists in `scripts/patient_ids_wsi.txt` and `scripts/patient_ids_wsi_subset.txt` (git-ignored, see [below](#test-data-on-orthanc)). The same files are on the Orthanc workstation. 2. CPTAC-LUAD slides from the NCI Imaging Data Commons, downloaded by the user outside the repository (ask for the folder) |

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

**Known schema issue.** Optical Filter *has type* and Probe *has type* point to `sphn:OpticalFilter_type` and `sphn:Probe_type`. Because of a Dataset2RDF bug (reported to SPHN on 2026-12-19), these value sets are only in the regenerated SPHN file, not in the official SPHN schema that the code loads. With the official schema plus the SDPI TTL the value set check for these two properties finds no members. Do not load the regenerated SPHN file to get around it. Ask the user how to handle it (e.g. skip the member check for these two properties with a comment that names the issue) before you implement Optical Filter *has type*.

## Decisions already made

- **One frame per pyramid level**, not per tile. By default only the base level of the `VOLUME` images; see the proposed `[whole_slide_imaging]` configuration in [Whole-Slide-Imaging.md](Whole-Slide-Imaging.md#configuration). `LABEL` and `OVERVIEW` images are off by default, because the slide label can show patient identifiers.
- **Image dimensions** come from the Total Pixel Matrix (Columns, Rows, Focal Planes), not from the tile Rows and Columns. Pixel dimensions from the Pixel Measures as today. The Imaged Volume is only checked, with a warning when it does not match Total Pixel Matrix × Pixel Spacing; it is not stored.
- **Focus method and optical paths are on the series**, although DICOM has them per instance. Collect them over the instances of the series; when instances disagree, log a warning.
- **Optical paths may be deduplicated by their content**; the Optical Path Identifier (0048,0106) is only used internally to match items.
- **Focus method stays SNOMED-coded**: `AUTO` → 570101010000100 |Automated technique| (a Swiss extension concept), `MANUAL` → 362943005 |Manual method|. The user rejected a qualitative Auto/Manual value set.
- **Staining is a Sample Processing**; the slide stainer is a Medical Device (*has medical device*), not a Lab Analyzer.
- **Dimensionless quantities** (magnification, numerical aperture) use the unit `{#}`, as SPHN advised.

## Steps

Do the steps in order. Each step ends with tests, `python -m pytest` green (and `ruff check src tests`, where Ruff is available), the docs updated, and a short report to the user. Commit only when the user asks.

### 1. Load the SDPI schema

- Add the namespaces `SDPI` and `SDPI_IND` to `sphn_schema_graph.py` (next to `SPHN`, `SPHN_IND`).
- Add an optional configuration key for the SDPI TTL file, and parse it into the same graph as the SPHN schema. Without it, the WSI series stay general SPHN ImagingSeries/ImagingFrame as today. Propose the key name to the user (e.g. `[SDPI] sdpi_rdf_schema_file_path`) and add it to `config-example.toml`.
- Tests: find the SDPI TTL like the other files (environment variable, e.g. `DICOM2SPHN_SDPI_SCHEMA`, else `config.toml`) and skip when it is not found. Update [tests/README.md](../tests/README.md).
- Decide with the user where the SDPI classes go. Proposal: `src/dicom2sphn/sdpi_concepts/sdpi_<snake_case>.py`, class names `SDPI<ClassName>`, so they are apart from the SPHN classes.

### 2. Whole Slide Imaging Series and Frame

- `SDPIWholeSlideImagingSeries(SPHNImagingSeries)` and `SDPIWholeSlideImagingFrame(SPHNImagingFrame)`, like the CT/MR/PET/X-ray subclasses. In this step without the optical paths and the slide (fields can come in step 3 and 4).
- Recognize whole-slide instances by the SOP Class UID 1.2.840.10008.5.1.4.1.1.77.1.6 and read Image Type value 3 (`VOLUME`, `THUMBNAIL`, `LABEL`, `OVERVIEW`).
- Skip the tile loop for these instances: one frame per selected instance. Find the base level (largest Total Pixel Matrix) per pyramid (Pyramid UID (0008,0019) when present, else per series and optical path).
- Implement the `[whole_slide_imaging]` options in `import_config_settings.py` with the defaults of the doc.
- Image Dimensions from the Total Pixel Matrix; the Imaged Volume check.
- Focus method and extended depth of field (with the Extended Depth Of Field class).
- Tests with synthetic WSI datasets in `tests/synthetic.py` (a few instances: base level, one lower level, a thumbnail and a label), no pixel data needed.
- **Mind the metadata size.** The WADO-RS metadata of a whole-slide series is slow from Orthanc: reading the full metadata of all 310 SM series on the server did not finish in 1 h 40 min. A `TILED_SPARSE` instance has a Per-Frame Functional Groups item for every tile. Ask Orthanc for as little as possible (e.g. the instance list with QIDO-RS first, then the metadata only of the instances that are converted), and measure the time on the large series (patient `PID_666` has series of about 190 instances).

### 3. Optical paths

- Optical Path, Illuminator, Optical Lens, Optical Filter from the Optical Path Sequence (0048,0105), following the table in [Whole-Slide-Imaging.md](Whole-Slide-Imaging.md#other-dicom-attributes-for-the-sdpi-extension). One Optical Path can have filters in both the light path group (0022,0017/0001/0002) and the image path group (0022,0018/0003/0004); each group gives its own Optical Filter with *has optical path location* `Light Path` or `Image Path`.
- Wavelengths in nm (UCUM `nm`), the two values of the pass band are cut-on and cut-off.
- Brightfield H&E slides usually have one optical path with few attributes; a multiplexed immunofluorescence slide has one per channel. Test both with synthetic data.

### 4. Slide, tissue and staining

- Histology Slide from the Specimen module: Container Identifier (0040,0512), Container Type Code Sequence (0040,0518), Barcode Value (2200,0005); the series links to it with *has slide*.
- Tissue Section, Tissue Block and Staining from the Specimen Description Sequence (0040,0560) and its Specimen Preparation Sequence (0040,0610) (DICOM TID 8001): one Sample per specimen, Sample Processing steps with predecessors, the staining step as Staining with the stain codes. Real data often has only the stain, or nothing; handle every attribute as optional.
- A stain in DICOM is a substance code (e.g. hematoxylin, eosin), not an antibody or a probe. Map it to the Staining *has code* only if the value set allows it; leave Antibody and Probe empty. Ask the user when the mapping is not clear.

### 5. Check with real data

- Run on the WG-26 data on Orthanc, first `scripts/patient_ids_wsi_subset.txt`, then `scripts/patient_ids_wsi.txt` (see [Test data on Orthanc](#test-data-on-orthanc)). Report per vendor which attributes of the table in Whole-Slide-Imaging.md are filled in, and every case the code cannot handle.
- Then the CPTAC-LUAD slides from IDC (converted from SVS; the user has the folder, outside the repository and not on Orthanc unless the user loads them).
- Run the regression comparison on the radiology test patients (see [tests/README.md](../tests/README.md#regression-comparison-on-real-data)) to show that CT, MR, PET and X-ray output did not change.

### Test data on Orthanc

Inventory of 2026-12-21 (QIDO-RS, series level):

- 251 studies with SM series: **310 SM series**, 62 annotation (ANN) and 3 SR series, about 3,700 instances, 140 PatientIDs.
- Manufacturers (SM series): 3DHISTECH 105, Hamamatsu 54, Leica/Aperio 61 (6 + 8 converted from SVS by PixelMed), Roche Ventana 28, Philips 16, Huron 12, Pramana 10, Objective Imaging 6, Hologic 4, Grundium 3, SYI 3, Motic 2, generic-tiff 2, and one each of PathQA, Google, SamanTree and Nference.
- `scripts/patient_ids_wsi.txt`: all 140 PatientIDs, each with a comment that lists its SM series, other modalities and scanners. `scripts/patient_ids_wsi_subset.txt`: 13 PatientIDs that together cover all 18 manufacturer names. Both files are git-ignored (`scripts/patient_ids*.txt`).
- 30 studies (30 SM series, about 100 GB) had no PatientID. On 2026-12-21 they got the fake PatientIDs `WG26-NOPID-01` to `WG26-NOPID-30` (PatientName `WG26^NoPID01` …) on Orthanc, with a study modify that kept the Study, Series and SOP Instance UIDs. The files on the Orthanc workstation still have no PatientID. The code should still handle an empty PatientID; ask the user how (skip with a warning is the safe default).
- Patient `95369d6b1530df5c` collects 47 SM series of many vendors (the WG-26 NOLIS data); one run of it is long.
- Patient `Aliza-test-0035` of the radiology list `scripts/patient_ids.txt` also has 2 SM series (Aperio converted by PixelMed). After step 2 its output changes, which the regression comparison must expect.
- The deep attributes (optical paths, focus, specimen) were not read over DICOMweb, because that was too slow. A read-only script that reads only the headers of the files on the Orthanc workstation and writes CSV files is in the session scratchpad of 2026-12-21; ask the user for its output (`wsi_instances.csv`, `wsi_optical_paths.csv`).

### Later, not in this brief

Antibody, Probe, Marker Panel, Molecular Test, Molecular Test Result and Variant Finding have no source in the DICOM whole-slide image; they come from the laboratory system. Molecular Test and Molecular Test Result also need Python classes for their SPHN parents (sphn:LabTest, sphn:LabResult) and for some ranges (e.g. sphn:Organism, sphn:LabAnalyzer, sphn:ReferenceValue), which the code does not have yet. Start them only when the user asks.

## Updating the docs

- [Whole-Slide-Imaging.md](Whole-Slide-Imaging.md): "Current state in DICOM2SPHN", the steps (mark the done ones) and "Configuration" (no longer "proposed").
- [Supported_DICOM_SOP_Classes.md](Supported_DICOM_SOP_Classes.md): the whole-slide SOP class maps to the SDPI classes when the SDPI schema is loaded.
- [README.md](../README.md): features and configuration.
- [tests/README.md](../tests/README.md): the new test files and the SDPI schema file.
- This brief: mark the steps that are done, or remove it when everything is implemented.
