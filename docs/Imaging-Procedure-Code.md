# Imaging Procedure Code

The code of the imaging procedure describes what kind of imaging was done, e.g. *magnetic resonance imaging*, *computed tomography of chest* or *positron emission tomography with computed tomography*.

This document describes how DICOM2SPHN derives the codes of the SPHN ImagingProcedure from the DICOM metadata, and the design decisions that were made.


## SPHN ImagingProcedure code

The SPHN schema (release 2026.1) requires at least one code for the SPHN Imaging Procedure (*has code*, cardinality 1:n): SNOMED CT `363679005 | Imaging (procedure) |` or a descendant. The SPHN SNOMED CT release (2025-12-07) has 7,090 descendants.

The pydantic model is `SPHNImagingProcedure` in [sphn_imaging_procedure.py](../src/dicom2sphn/sphn_concepts/sphn_imaging_procedure.py), with the codes in `has_code_list`.


## DICOM sources

| Rank | DICOM attribute | Level | Content |
|---|---|---|---|
| 1 | Procedure Code Sequence (0008,1032) | Study (General Study module) | The procedure, e.g. `(SCT, 113091000, "Magnetic resonance imaging")` |
| 2 | Request Attributes Sequence (0040,0275) > Requested Procedure Code Sequence (0032,1064) | Series | The requested procedure |
| 3 | Performed Protocol Code Sequence (0040,0260) | Series | The protocol that was used |
| 4 | Request Attributes Sequence (0040,0275) > Scheduled Protocol Code Sequence (0040,0008) | Series | The protocol that was planned |
| 5 | ModalitiesInStudy (0008,0061) of the DICOMweb study search response | Study | The modalities, e.g. `MR`, `CT` |

See the [General Study module](https://dicom.nema.org/medical/dicom/current/output/chtml/part03/sect_C.7.2.html#table_C.7-3), the [General Series module](https://dicom.nema.org/medical/dicom/current/output/chtml/part03/sect_C.7.3.html#table_C.7-5a), the [Request Attributes Macro](https://dicom.nema.org/medical/dicom/current/output/chtml/part03/sect_10.6.html#table_10-9) and [CID 101 Imaging Procedures](https://dicom.nema.org/medical/dicom/current/output/chtml/part16/sect_CID_101.html).

The DICOM code sequences are often not filled, or have LOINC, RadLex, NICIP or local codes. The modality is always available, and gives a general code (e.g. `MR` → `113091000 | Magnetic resonance imaging |`) with `DataConverter.dicom_modality_code_dict`.


## How the codes are determined

### Converting a code

A code sequence item (sources 1 to 4):

* **SNOMED CT** (`SCT`): used when it is `363679005` or a descendant;
* **SNOMED-RT** (`SRT`, `SNM3`): converted to SNOMED CT with `DataConverter.snomed_rt_to_snomed_ct_dict`, then as SNOMED CT;
* **other coding schemes** (LOINC, RadLex, NICIP, local codes): not used (logged as INFO).

The code is checked with the SNOMED CT terminology when it is configured (`snomed-ct-CH_file_path`); without it every SNOMED CT code is used, as for the body site. The description is the SNOMED CT label, or else the DICOM Code Meaning.

### Collecting the candidates

The ModalitiesInStudy codes are read by the study processor (`DWStudyProcessor`) from the study search response. For every instance, the instance processor (`DWInstanceProcessor`) calls `get_imaging_procedure_code_candidates_from_dicom()`, which adds the codes of sources 1 to 4 to the candidates of the study (`DataStore.imaging_procedure_code_candidate_list`, reset per study). Each (source, code) is added only once.

### Selecting the codes

`select_imaging_procedure_code_list()` uses all candidates:

1. Every code only once, with the description of the preferred source (lowest rank).
2. A code is not used when a **more specific code** (a descendant) is in the list. For example the modality code `113091000 | Magnetic resonance imaging |` is not used when the Procedure Code Sequence has `241615005 | Magnetic resonance imaging of breast |`, and `363679005 | Imaging |` (e.g. from the `SEG` modality) is not used next to `77477000 | Computed tomography |`. This needs the SNOMED CT terminology; without it all codes are used.
3. The codes are ordered by source rank, and then in the order found.

### Creating and updating the ImagingProcedure

The ImagingProcedure is created at the first instance of the study with the codes known then (`create_sphn_imaging_procedure_code_list()`): the modality codes and the DICOM codes of that instance. When no modality has a code (e.g. `OT`), the DICOM codes alone are used. Without any code, the instance is skipped, and the next instance tries again.

After the last series of the study, the study processor calls `update_sphn_imaging_procedure_code_list()`, which sets the codes from the candidates of all instances. The codes are only replaced when they differ.

### Functions

The functions are in [dicom_imaging_procedure_code_reader.py](../src/dicom2sphn/dicom_imaging_procedure_code_reader.py).

| Function | Purpose |
|---|---|
| `get_modality_based_imaging_procedure_codes_from_dicomweb_response()` | Converts the ModalitiesInStudy of the study search response to SNOMED CT codes |
| `get_imaging_procedure_code_candidates_from_dicom()` | Reads the four code sequences of an instance and adds the codes to the study |
| `convert_code_sequence_item_to_imaging_procedure_code()` | Converts one code sequence item to a SNOMED CT code (SNOMED-RT converted, other schemes not used) |
| `is_valid_sphn_imaging_procedure_code()` | Checks that a code is `363679005` or an active descendant (when SNOMED CT is configured) |
| `select_imaging_procedure_code_list()` | Selects the codes: once, most specific, ordered by source |
| `create_sphn_imaging_procedure_code_list()` | The SPHN Codes from the candidates and the modality codes |
| `update_sphn_imaging_procedure_code_list()` | Sets the final codes after the last series of the study |


## Examples

| ModalitiesInStudy | DICOM codes | SPHN ImagingProcedure codes |
|---|---|---|
| `MR` | none | `113091000` Magnetic resonance imaging |
| `PT`, `CT` | none | `82918005` Positron emission tomography, `77477000` Computed tomography |
| `CT`, `SEG` | none | `77477000` Computed tomography (`363679005` Imaging is more general) |
| `MR` | (0008,1032) `(SCT, 241615005)` | `241615005` Magnetic resonance imaging of breast |
| `PT`, `CT` | (0008,1032) `(SCT, 443271005)` | `443271005` PET with CT of whole body using FDG (below both PET and CT) |
| `PT`, `CT` | (0008,1032) `(SCT, 169069000)` | `169069000` Computed tomography of chest, `82918005` Positron emission tomography |
| `MR` | (0008,1032) `(LN, 24590-2, "MR Brain")` | `113091000` Magnetic resonance imaging (LOINC not used) |
| `CT` | (0040,0260) `(99PROT, P12, "Chest routine")` | `77477000` Computed tomography (local code not used) |
| `CT` | (0008,1032) `(SCT, 59282003, "Pulmonary embolism")` | `77477000` Computed tomography (not an imaging procedure) |
| `OT` | (0008,1032) `(SCT, 241615005)` | `241615005` Magnetic resonance imaging of breast (created without a modality code) |
| `OT` | none | no ImagingProcedure |


## Design decisions

### All sources, the most specific codes

SPHN allows several codes. The DICOM codes are usually more specific than the modality code, so they are added, and a code is left out when a more specific code is in the list. Two codes that are not related (e.g. CT of chest and PET) are both kept.

### SNOMED CT codes only

LOINC, RadLex and NICIP codes have no reliable mapping to SNOMED CT, and the Code Meanings are not matched to the 7,090 SNOMED CT imaging procedures: a wrong specific code is worse than the correct general code of the modality.

### The protocol codes are used too

The Performed and Scheduled Protocol Code Sequences describe a protocol, usually with a local or RadLex code. When they have a SNOMED CT imaging procedure code, it describes the procedure, so it is used.

### The codes are set after the last series

The Request Attributes Sequence and the Performed Protocol Code Sequence are at the series level, so all series of the study are read before the final codes are set.

### The ImagingProcedure without a modality code

A study whose modalities have no SNOMED CT code (e.g. `OT`) is no longer skipped when an instance has a DICOM imaging procedure code.
