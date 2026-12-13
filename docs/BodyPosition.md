# Body Position

The body position describes how the patient lies (or stands, sits, ...) during an imaging exam, and how the patient is placed relative to the imaging equipment. Examples are *supine* (lying on the back), *prone* (lying on the stomach), *right lateral decubitus* (lying on the right side) and *headfirst* (the head goes into the scanner first).

This document describes how DICOM2SPHN extracts the SPHN BodyPosition from the DICOM metadata, and the design decisions that were made.


## SPHN BodyPosition

The SPHN schema (release 2026.1) has the SPHN BodyPosition concept. In DICOM2SPHN it is linked from the modality specific imaging series, through *has body position* (cardinality 0:n):

| SPHN ImagingSeries | Has body position |
|---|---|
| SPHN Computed Tomography Imaging Series | yes |
| SPHN Magnetic Resonance Imaging Series | yes |
| SPHN Positron Emission Tomography Imaging Series | yes |
| SPHN X-Ray Imaging Series | yes |
| SPHN Imaging Series (general) | no |

An SPHN BodyPosition has one code (*has code*, cardinality 0:1). SPHN allows the following codes:

* descendants of SNOMED CT `9851009 | Body position finding (finding) |`, or
* the DICOM DCM codes `126830` (left first), `126831` (right first), `126832` (posterior first) and `126833` (anterior first).

Because a BodyPosition has only one code, a series with more than one body position aspect (e.g. *headfirst* and *supine*) gets more than one SPHN BodyPosition object.


## DICOM sources

DICOM2SPHN reads the body position from four DICOM attributes, all at the series level:

| Attribute | Tag | Used by | Content |
|---|---|---|---|
| Patient Position | (0018,5100) | CT, MR, Enhanced CT, Enhanced MR, and others | A defined term, e.g. `HFS` (Head First-Supine) |
| Patient Orientation Code Sequence | (0054,0410) | NM, PET (Patient Orientation module) | A code from DICOM [CID 19 Patient Orientation](https://dicom.nema.org/medical/dicom/current/output/chtml/part16/sect_CID_19.html), e.g. *recumbent* |
| &nbsp;&nbsp;&nbsp;&nbsp;> Patient Orientation Modifier Code Sequence | (0054,0412) | nested in an item of (0054,0410) | A code from DICOM [CID 20 Patient Orientation Modifier](https://dicom.nema.org/medical/dicom/current/output/chtml/part16/sect_CID_20.html), e.g. *supine* |
| Patient Gantry Relationship Code Sequence | (0054,0414) | NM, PET (Patient Orientation module) | A code from DICOM [CID 21 Patient Equipment Relationship](https://dicom.nema.org/medical/dicom/current/output/chtml/part16/sect_CID_21.html), e.g. *headfirst* |
| Patient Equipment Relationship Code Sequence | (3010,0030) | CT, Enhanced CT, Legacy Converted Enhanced CT, and some RT objects ([Enhanced Patient Orientation module](https://dicom.nema.org/medical/dicom/current/output/chtml/part03/sect_C.7.6.30.html)) | A code from DICOM CID 21 Patient Equipment Relationship, e.g. *headfirst* |

The Enhanced Patient Orientation module (C.7.6.30) includes the [Patient Orientation and Equipment Relationship macro](https://dicom.nema.org/medical/dicom/current/output/chtml/part03/sect_10.12.html): the Patient Orientation Code Sequence (0054,0410) with its modifier, and the Patient Equipment Relationship Code Sequence (3010,0030). All are Type 1, with a single item. The module is optional (usage U, Image IE) in the [CT Image](https://dicom.nema.org/medical/dicom/current/output/chtml/part03/sect_A.3.3.html), [Enhanced CT Image](https://dicom.nema.org/medical/dicom/current/output/chtml/part03/sect_A.38.html) and [Legacy Converted Enhanced CT Image](https://dicom.nema.org/medical/dicom/current/output/chtml/part03/sect_A.70.3.html) IODs, and is also used in some RT IODs. The Patient Equipment Relationship Code Sequence is the enhanced version of the Patient Gantry Relationship Code Sequence, and uses the same CID 21.

Patient Position is required for CT and MR (and their enhanced variants) when the Patient Orientation Code Sequence is not present. According to DICOM it is "intended for annotation purposes only". See the [Patient Position defined terms](https://dicom.nema.org/medical/dicom/current/output/chtml/part03/sect_C.7.3.html#sect_C.7.3.1.1.2).

### Patient Position defined terms

A Patient Position term combines two parts, "when facing the front of the imaging equipment":

* **the patient-equipment relationship:** `HF` Head First, `FF` Feet First, `LF` Left First, `RF` Right First, `AF` Anterior First, `PF` Posterior First;
* **the body position:** `P` Prone, `S` Supine, `DR` Decubitus Right, `DL` Decubitus Left, `V` Vertical (the patient's feet are in a downward (gravity) direction), `I` Inverted (the patient's head is in a downward (gravity) direction).

DICOM defines 28 combined terms, e.g. `HFS`, `FFP`, `LFDR`, `PFDL`, `HFV` and `FFI`.


## How the metadata is extracted

The extraction is part of `get_series_metadata_from_dicom()` in [dicom_series_reader.py](../src/dicom2sphn/dicom_series_reader.py), which is called for every DICOM instance of a series. The functions it uses are in [dicom_body_position_reader.py](../src/dicom2sphn/dicom_body_position_reader.py). The mapping tables are in [data_converter.py](../src/dicom2sphn/data_converter.py).

For a CT, MR, PET or X-ray series that has no body positions yet:

1. **Patient Orientation Code Sequence:** for every item, the code (CID 19) and the code of the nested Patient Orientation Modifier Code Sequence (CID 20) are mapped with `DataConverter.dicom_patient_orientation_code_dict`.
2. **Patient Gantry Relationship Code Sequence:** for every item, the code (CID 21) is mapped with `DataConverter.dicom_patient_gantry_relationship_code_dict`.
3. **Patient Equipment Relationship Code Sequence:** for every item, the code (CID 21) is mapped with the same `DataConverter.dicom_patient_gantry_relationship_code_dict`.
4. **Patient Position:** the defined term is mapped with `DataConverter.dicom_patient_position_code_dict` to two codes: one for the patient-equipment relationship and one for the body position.
5. **De-duplication:** the codes of all four sources are combined. A code that is found more than once (the same coding system and code value) is used only once.
6. **SPHN BodyPosition:** one SPHN BodyPosition object is created per unique code, and the list is set as *has body position* of the SPHN ImagingSeries.

The functions, in [dicom_body_position_reader.py](../src/dicom2sphn/dicom_body_position_reader.py):

| Function | Purpose |
|---|---|
| `get_patient_position_from_dicom()` | Reads Patient Position (0018,5100) |
| `get_patient_orientation_code_sequence_from_dicom()` | Reads Patient Orientation Code Sequence (0054,0410) |
| `get_patient_orientation_modifier_code_sequence_from_dicom()` | Reads the nested Patient Orientation Modifier Code Sequence (0054,0412) |
| `get_patient_gantry_relationship_code_sequence_from_dicom()` | Reads Patient Gantry Relationship Code Sequence (0054,0414) |
| `get_patient_equipment_relationship_code_sequence_from_dicom()` | Reads Patient Equipment Relationship Code Sequence (3010,0030) |
| `convert_patient_position_to_codes()` | Converts a Patient Position term to its two codes |
| `convert_patient_orientation_code_sequence_to_codes()` | Converts the orientation and orientation modifier codes |
| `convert_patient_gantry_relationship_code_sequence_to_codes()` | Converts the patient-equipment relationship codes of (0054,0414) |
| `convert_patient_equipment_relationship_code_sequence_to_codes()` | Converts the patient-equipment relationship codes of (3010,0030) |
| `convert_code_sequence_item_to_body_position_code()` | Maps one code sequence item with a given mapping table |
| `create_sphn_body_position()` | Creates one SPHN BodyPosition with its SPHN Code |

A value that cannot be converted (an unknown term or code) is logged as a warning and skipped. The other body positions of the series are still added.

### Example

A PET series with the following DICOM attributes:

    Patient Orientation Code Sequence           (0054,0410)  SCT 102538003  "recumbent"
      > Patient Orientation Modifier Code Seq.  (0054,0412)  SCT 40199007   "supine"
    Patient Gantry Relationship Code Sequence   (0054,0414)  SCT 102540008  "headfirst"
    Patient Position                            (0018,5100)  HFS

gives five codes: *recumbent*, *supine*, *headfirst*, and from `HFS` again *headfirst* and *supine*. After de-duplication, the SPHN Positron Emission Tomography Imaging Series gets three SPHN BodyPosition objects:

    SPHN BodyPosition   has code: SNOMED CT 102538003 | Recumbent body position (finding) |
    SPHN BodyPosition   has code: SNOMED CT 40199007  | Supine body position (finding) |
    SPHN BodyPosition   has code: SNOMED CT 102540008 | Headfirst position (finding) |


## Mapping tables

### Patient Position

| DICOM term | First code (patient-equipment relationship) | Second code (body position) |
|---|---|---|
| `HFP`, `HFS`, `HFDR`, `HFDL`, `HFI` | SNOMED CT `102540008 \| Headfirst position (finding) \|` | see below |
| `FFP`, `FFS`, `FFDR`, `FFDL`, `FFI` | SNOMED CT `102541007 \| Feet first position (finding) \|` | see below |
| `LFP`, `LFS`, `LFDR`, `LFDL` | DCM `126830` left first | see below |
| `RFP`, `RFS`, `RFDR`, `RFDL` | DCM `126831` right first | see below |
| `PFP`, `PFS`, `PFDR`, `PFDL` | DCM `126832` posterior first | see below |
| `AFP`, `AFS`, `AFDR`, `AFDL` | DCM `126833` anterior first | see below |

| Second part | Second code |
|---|---|
| `P` Prone | SNOMED CT `1240000 \| Prone body position (finding) \|` |
| `S` Supine | SNOMED CT `40199007 \| Supine body position (finding) \|` |
| `DR` Decubitus Right | SNOMED CT `102535000 \| Right lateral decubitus position (finding) \|` |
| `DL` Decubitus Left | SNOMED CT `102536004 \| Left lateral decubitus position (finding) \|` |
| `I` Inverted | SNOMED CT `272587006 \| Position with tilt (finding) \|` |
| `V` Vertical | not converted (`HFV` and `FFV`, see the design decisions) |

26 of the 28 DICOM terms are converted. The term is matched case-insensitively.

### Patient Orientation (CID 19) and Patient Orientation Modifier (CID 20)

| DICOM code meaning | SNOMED CT code |
|---|---|
| recumbent | `102538003 \| Recumbent body position (finding) \|` |
| semi-erect | `102539006 \| Semi-erect body position (finding) \|` |
| erect | not converted (see the design decisions) |
| prone | `1240000 \| Prone body position (finding) \|` |
| semi-prone | `34026001 \| Semiprone position (finding) \|` |
| lateral decubitus | `32185000 \| Lateral decubitus position (finding) \|` |
| right lateral decubitus | `102535000 \| Right lateral decubitus position (finding) \|` |
| left lateral decubitus | `102536004 \| Left lateral decubitus position (finding) \|` |
| standing | `10904000 \| Orthostatic body position (finding) \|` |
| anatomical | `51845000 \| Anatomical position (finding) \|` |
| kneeling | `55864004 \| Kneeling (finding) \|` |
| knee-chest | `23242002 \| Knee-chest position (finding) \|` |
| supine | `40199007 \| Supine body position (finding) \|` |
| lithotomy | `14205002 \| Lithotomy position (finding) \|` |
| Trendelenburg | `34106002 \| Trendelenburg position (finding) \|` |
| inverse Trendelenburg | `26527006 \| Inverse Trendelenburg position (finding) \|` |
| frog | `34296003 \| Frog-like posture (finding) \|` |
| stooped-over | `87068006 \| Stooped-over position (finding) \|` |
| sitting | `33586001 \| Sitting position (finding) \|` |
| curled-up | `34108001 \| Coiled position (finding) \|` |
| lordotic | not converted (see the design decisions) |

### Patient Equipment Relationship (CID 21)

Used for both the Patient Gantry Relationship Code Sequence (0054,0414) and the Patient Equipment Relationship Code Sequence (3010,0030).

| DICOM code meaning | Code |
|---|---|
| headfirst | SNOMED CT `102540008 \| Headfirst position (finding) \|` |
| feet-first | SNOMED CT `102541007 \| Feet first position (finding) \|` |
| oblique | SNOMED CT `399366008 \| Oblique body position (finding) \|` |
| transverse | SNOMED CT `399220000 \| Transverse body position (finding) \|` |
| left first | DCM `126830` |
| right first | DCM `126831` |
| posterior first | DCM `126832` |
| anterior first | DCM `126833` |


## Design decisions

### One SPHN BodyPosition per code

A Patient Position term such as `HFS` describes two things: the patient-equipment relationship (*headfirst*) and the body position (*supine*). An SPHN BodyPosition has only one code, so DICOM2SPHN creates two SPHN BodyPosition objects for one term. In the same way, a Patient Orientation Code Sequence item with a modifier (e.g. *recumbent* and *supine*) gives two objects.

### All DICOM sources are combined

The four DICOM attributes can be present at the same time, e.g. in a PET series. They are not used as alternatives, because each can add information: only the Patient Orientation Code Sequence has *recumbent*, and only the Patient Gantry Relationship and Patient Equipment Relationship Code Sequences have *oblique* and *transverse*.

The codes are de-duplicated on the coding system and code value, because the same body position is often found in more than one attribute (e.g. *supine* in both the modifier and `HFS`). The description of the first code found is kept. The order is: Patient Orientation Code Sequence, Patient Gantry Relationship Code Sequence, Patient Equipment Relationship Code Sequence, Patient Position.

### Only codes that SPHN allows

Every SNOMED CT code in the mapping tables is a descendant of `9851009 | Body position finding (finding) |`, and every DCM code is one of the four DCM codes that SPHN allows. This was checked on the FHIR terminology server [tx.fhir.org](https://tx.fhir.org) (SNOMED CT International Edition 2026-07-01). Some DICOM codes cannot be converted for this reason:

* **lordotic** (CID 20, SNOMED CT `260450008`, legacy SNOMED-RT `R-40799`): `260450008 | Lordotic projection (qualifier value) |` is a qualifier value and not a body position finding.
* **erect** (CID 19, NCIt `C86043`): erect is ambiguous, as it could mean standing (`10904000 | Orthostatic body position (finding) |`) or sitting (`33586001 | Sitting position (finding) |`).
* **Vertical** (Patient Position `HFV` and `FFV`): ambiguous for the same reason as erect. The patient's feet are downward, but the patient could be standing or sitting.
* **headfirst and feet-first in older DICOM data** (`G-5190` and `G-5191`): these retired codes are not real SNOMED codes.

### Inverted is coded as "Position with tilt"

SNOMED CT has no body position finding for an inverted (head-down, upside-down) position. The Patient Position terms `HFI` and `FFI` are converted to `272587006 | Position with tilt (finding) |`. Note that in SNOMED CT this concept is a child of *Recumbent body position*, with children such as *Trendelenburg position* and *Left lateral tilt*. An inverted patient is therefore described as lying in a tilted position, which is the closest code that SPHN allows.

### SNOMED CT descriptions

The descriptions of the SNOMED CT codes in the mapping tables are the SNOMED CT Fully Specified Names (SNOMED CT International Edition 2026-07-01). DICOM uses shorter or different code meanings (e.g. *curled-up* for `34108001 | Coiled position (finding) |`). The DICOM code meaning is added as a comment behind each line in [data_converter.py](../src/dicom2sphn/data_converter.py). The DCM codes keep their DICOM description.

### Legacy codes in older DICOM data

Older DICOM data may use the retired SNOMED-RT codes (coding scheme designator `SRT`, or `SNM3`), e.g. `F-10340` for supine. The mapping tables contain the SNOMED-RT code next to each SNOMED CT code, and `SNM3` is treated as `SRT`. The coding scheme designator is used with its case as found in DICOM, as in the other DICOM2SPHN code mappings.

### Once per series

The body positions are collected from the first DICOM instance of the series that gives at least one body position. The other instances of the series are not checked again, because the attributes are series level attributes.

### Not implemented

* The *has start datetime* and *has end datetime* of SPHN BodyPosition are not set.
* The exact patient orientation vectors (e.g. Image Orientation (Patient)) are not used. Only the coded attributes of the Enhanced Patient Orientation module are used, at the top level of the dataset (not inside a functional group).
* View Position (0018,5101) of X-ray images is not used. It describes the X-ray projection (e.g. AP, PA, LAT), not the body position.
