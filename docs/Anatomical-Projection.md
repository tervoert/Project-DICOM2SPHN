# Anatomical Projection

The anatomical projection describes from which direction, or in which plane, an image shows the patient. Examples are *antero-posterior* (the X-ray beam passes from the front to the back of the patient), *left lateral*, *left anterior oblique* with a *cranial* angulation, and the *axial*, *coronal* and *sagittal* imaging planes of cross-sectional images.

This document describes how DICOM2SPHN derives the SPHN AnatomicalProjection from the DICOM metadata, and the design decisions that were made.


## SPHN AnatomicalProjection

The SPHN schema (release 2026.1) has the SPHN AnatomicalProjection concept. In DICOM2SPHN it is linked from every imaging frame through *has anatomical projection*:

| SPHN ImagingFrame | Has anatomical projection |
|---|---|
| SPHN Computed Tomography Imaging Frame | yes |
| SPHN Magnetic Resonance Imaging Frame | yes |
| SPHN Positron Emission Tomography Imaging Frame | yes |
| SPHN X-Ray Imaging Frame | yes |
| SPHN Imaging Frame (general) | yes |

An SPHN AnatomicalProjection has:

* **one code** (*has code*, cardinality 1:1). SPHN allows descendants of the SNOMED CT codes `260419006 | Projection |`, `103339001 | Long axis |`, `103340004 | Short axis |`, `24422004 | Axial |`, `30730003 | Sagittal |`, `32185000 | Lateral decubitus position |`, `62824007 | Transverse |` and `81654009 | Coronal |`;
* **zero or more modifier codes** (*has modifier code*, cardinality 0:n). SPHN allows descendants of the SNOMED CT codes `118438002`, `260419006`, `286866000`, `3583002 | Caudal |`, `399295001` and `66787007 | Cephalic |`, and the DICOM code `DCM 111069 | Crosstable |`.

The pydantic model is `SPHNAnatomicalProjection` in [sphn_anatomical_projection.py](../src/dicom2sphn/sphn_concepts/sphn_anatomical_projection.py). It requires a code, and the modifier code list must be either non-empty or `None`.

Because the code is required, no SPHN AnatomicalProjection is created when no projection can be derived.


## DICOM sources

DICOM2SPHN uses the following DICOM attributes. Every value is read at up to three levels. A legacy single-frame instance only has the **instance level**. An enhanced multi-frame instance can also have the **Shared** and the **PerFrame** functional groups:

| Attribute | Tag | Instance level | Shared / PerFrame functional groups | Used for |
|---|---|---|---|---|
| View Code Sequence | (0054,0220) | yes | – | The projection code |
| &nbsp;&nbsp;&nbsp;&nbsp;> View Modifier Code Sequence | (0054,0222) | nested in the (first) View Code Sequence item | – | The modifier codes |
| View Position | (0018,5101) | yes (CR, DX) | – | The projection code |
| Positioner Type | (0018,1508) | yes | – | When to use the positioner angles and the column angulation |
| Positioner Primary Angle | (0018,1510) | yes | Positioner Position Sequence (0018,9405) | C-arm projection (LAO, RAO, lateral, ...) |
| Positioner Secondary Angle | (0018,1511) | yes | Positioner Position Sequence (0018,9405) | C-arm cranial or caudal modifier |
| Positioner Motion | (0018,1500) | yes | – | `DYNAMIC`: the angle changes per frame |
| Positioner Primary/Secondary Angle Increment | (0018,1520), (0018,1521) | yes | – | The angles of the other frames of a moving C-arm |
| Column Angulation | (0018,1450) | yes | – | Column cranial or caudal modifier (equipment-based) |
| Column Angulation (Patient) | (0018,9447) | – | Positioner Position Sequence (0018,9405) | Column cranial or caudal modifier (patient-based) |
| Image Orientation (Patient) | (0020,0037) | yes | Plane Orientation Sequence (0020,9116) | The imaging plane (axial, coronal, sagittal, oblique) |
| Patient Orientation | (0020,0020) | yes | Patient Orientation in Frame Sequence (0020,9450) | The projection axis (frontal, lateral, axial, oblique) |
| Patient Position | (0018,5100) | yes | – | Head-first or feet-first, to convert the Column Angulation |
| Patient Gantry / Equipment Relationship Code Sequence | (0054,0414), (3010,0030) | yes | – | Head-first or feet-first, when Patient Position is not available |

The Shared and PerFrame functional groups are the items of the SharedFunctionalGroupsSequence (5200,9229) and the PerFrameFunctionalGroupsSequence (5200,9230).


## How the projection is derived

The SPHN AnatomicalProjection is created **for every frame**, by `create_sphn_anatomical_projection_for_frame()` in [dicom_anatomical_projection_reader.py](../src/dicom2sphn/dicom_anatomical_projection_reader.py). The first source that gives a code is used:

1. **View Code Sequence:** the code of the first item, mapped with `DataConverter.dicom_view_code_dict`. The codes of the nested View Modifier Code Sequence are mapped with `DataConverter.dicom_view_modifier_code_dict` and become the modifier codes.
2. **View Position:** the defined term (e.g. `AP`), mapped with `DataConverter.dicom_view_position_dict`. The View Modifier Code Sequence codes are also used here: when the view code itself could not be mapped, its modifiers still describe the same view.
3. **C-arm positioner angles:** the projection from the Positioner Primary Angle, with a cranial or caudal modifier from the Positioner Secondary Angle.
4. **Image Orientation (Patient):** the imaging plane (axial, coronal, sagittal or oblique).
5. **Patient Orientation:** the projection axis (frontal, lateral, axial or oblique).

For a column positioner, a **cranial or caudal modifier from the column angulation** is added to the code of step 1 or 2.

For steps 3 to 5 and the column angulation, every value is taken from the **PerFrame** functional groups first, then the **Shared** functional groups, then the **instance level** (`select_first_available_value()`). The fallback is per value. For example, a frame can use a PerFrame primary angle and a Shared secondary angle.

### 1) View Code Sequence

The View Code Sequence is the coded form of the view, used by DX, MG, IO, CR and others. `DataConverter.dicom_view_code_dict` maps the codes of DICOM [CID 26](https://dicom.nema.org/medical/dicom/current/output/chtml/part16/sect_CID_26.html), [CID 27](https://dicom.nema.org/medical/dicom/current/output/chtml/part16/sect_CID_27.html), [CID 4010 DX View](https://dicom.nema.org/medical/dicom/current/output/chtml/part16/sect_CID_4010.html) and [CID 4014 View for Mammography](https://dicom.nema.org/medical/dicom/current/output/chtml/part16/sect_CID_4014.html): 65 SNOMED CT codes, each also under its legacy SNOMED-RT identifier (130 keys).

`DataConverter.dicom_view_modifier_code_dict` maps the codes of [CID 23 Cranio-Caudad Angulation](https://dicom.nema.org/medical/dicom/current/output/chtml/part16/sect_CID_23.html), [CID 4011 DX View Modifier](https://dicom.nema.org/medical/dicom/current/output/chtml/part16/sect_CID_4011.html) and [CID 4015 View Modifier for Mammography](https://dicom.nema.org/medical/dicom/current/output/chtml/part16/sect_CID_4015.html), and `DCM 111069 | Crosstable |` (45 keys).

Duplicate modifier codes are used only once.

### 2) View Position

The View Position (CR, DX) is a defined term. It is compared in upper case:

| View Position | SNOMED CT code |
|---|---|
| `AP` | `399348003` antero-posterior |
| `PA` | `272479007` postero-anterior |
| `LL` | `399173006` left lateral |
| `RL` | `399198007` right lateral |
| `RLD` | `102535000` right lateral decubitus |
| `LLD` | `102536004` left lateral decubitus |
| `RLO` | `260424009` right lateral oblique |
| `LLO` | `260421001` left lateral oblique |

### Column angulation

A column positioner (an X-ray tube on a column, e.g. a DX room or a fluoroscopy table) can tilt the X-ray beam towards the head or the feet. The column angulation is used when:

* the Positioner Type is `COLUMN`, or
* the modality is `RF` and there is no Positioner Type,

and never for `MG`.

The column angulation has no projection of its own. It only adds a modifier to the View Code Sequence or View Position code:

| Patient-based angle | Modifier |
|---|---|
| more than +5° (towards the head) | `66787007` Cephalic |
| less than -5° (towards the feet) | `3583002` Caudal |
| between -5° and +5° | none |

The modifier is not added when the View Modifier Code Sequence already contains a cranial or caudal modifier (`DataConverter.cranio_caudal_modifier_codes`: CID 23 Cephalic and Caudal, CID 4011 cephalad and caudad).

The two DICOM attributes use different reference systems:

* **Column Angulation (0018,1450)** (DX, XRF) is **equipment-based**: positive values are tilted towards the head of the *table*. It is converted to patient-based with `get_patient_head_or_feet_first_from_dicom()`. Head-first keeps the sign, feet-first negates it. When it is not known how the patient lies on the table, the angle is not used. Head-first or feet-first comes from the `HF`/`FF` prefix of the Patient Position, or else from the Patient Gantry or Equipment Relationship codes.
* **Column Angulation (Patient) (0018,9447)** (X-Ray Positioner macro of the enhanced IODs) is already **patient-based** and is used as it is.

Values outside -90° to +90° are ignored.

### 3) C-arm positioner angles

The Positioner Primary and Secondary Angle are used when:

* the modality is `XA` or `RF`, or the Positioner Type is `CARM`,
* and the modality is not `MG` and the Positioner Type is not `MAMMOGRAPHIC`: in mammography the same attributes have a different meaning (DICOM PS3.3 C.8.11.7).

The angles give the position of the image intensifier (detector) relative to the patient (DICOM PS3.3 C.8.7.5.1.2). With a tolerance of 5° around 0°, ±90° and 180° (`POSITIONER_ANGLE_TOLERANCE_DEGREES`):

| Positioner Primary Angle | Projection |
|---|---|
| 0° (the patient faces the detector) | `272479007` postero-anterior |
| 0° to +90° | `399135007` left anterior oblique (LAO) |
| +90° | `399173006` left lateral |
| +90° to +180° | `399006002` left posterior oblique (LPO) |
| 180° | `399348003` antero-posterior |
| 0° to -90° | `399356000` right anterior oblique (RAO) |
| -90° | `399198007` right lateral |
| -90° to -180° | `399038007` right posterior oblique (RPO) |

The Positioner Secondary Angle gives the modifier, with the same rule as the column angulation: more than +5° is `66787007` Cephalic, less than -5° is `3583002` Caudal.

Values outside -180° to +180° (primary) and -90° to +90° (secondary) are ignored.

**Moving C-arm (legacy XA, XRF).** The instance level angles are the angles of the first frame. When the Positioner Motion is `DYNAMIC`, the angle increments give the angles of the other frames (DICOM PS3.3 C.8.7.5.1.3, `get_positioner_angle_for_frame()`):

* one increment per frame: the angle of frame *n* is the initial angle plus increment *n*;
* a single increment: the average change per frame, so the angle of frame *n* is the initial angle plus (*n* - 1) × increment;
* any other number of increments: the angle is only known for the first frame.

The primary angle is wrapped to the range -180° to +180°.

**Enhanced XA and XRF.** The angles are in the X-Ray Positioner macro (Positioner Position Sequence) in the Shared functional groups (the C-arm did not move) or the PerFrame functional groups (the C-arm moved).

### 4) Image Orientation (Patient)

For cross-sectional images (CT, MR, PET, ...) the imaging plane is derived from the Image Orientation (Patient), by `get_imaging_plane_code_from_image_orientation()`. The normal of the image plane is the cross product of the row and the column direction. Its largest component, in the DICOM LPS patient coordinate system, gives the closest primary plane:

| Largest component of the normal | Imaging plane |
|---|---|
| x (left-right) | `30730003` Sagittal |
| y (anterior-posterior) | `81654009` Coronal |
| z (head-foot) | `24422004` Axial |

When the normal is more than 30° from that axis (`IMAGING_PLANE_MAXIMUM_OBLIQUE_ANGLE_DEGREES`), the code `399182000` oblique (CID 4010) is used. Exactly 30° still counts as the primary plane (a tolerance of 10⁻⁶ degrees avoids floating point rounding deciding the outcome).

An orientation whose row and column directions do not define a plane (not (nearly) orthogonal unit vectors) gives no code.

### 5) Patient Orientation

Projection images (CR, DX, MG, XA, RF, ...) often have no Image Orientation (Patient), but they do have the Patient Orientation. Its two values are the patient directions of the rows and of the columns, e.g. `L\F` for a chest radiograph: the rows run towards the patient's left, the columns towards the feet.

The letters are `A` anterior, `P` posterior, `R` right, `L` left, `H` head and `F` foot. A value with more than one letter is oblique, e.g. `LP`.

`get_projection_code_from_patient_orientation()` converts each value to a direction (`PATIENT_ORIENTATION_LETTER_DIRECTIONS`; combined letters are added, each with the same weight, and normalized). It then uses the same normal and 30° rule as the Image Orientation (Patient):

| Example | Normal (the projection axis) | Code |
|---|---|---|
| `L\F`, `R\F` | anterior-posterior | `399033003` frontal |
| `P\F`, `A\F` | left-right | `399067008` lateral |
| `L\P` | head-foot | `399061009` axial |
| `LP\F` | more than 30° from every axis | `399182000` oblique |

These are the side-neutral codes of CID 4010. The Patient Orientation does not show the direction of the X-ray beam: an antero-posterior and a postero-anterior chest radiograph are both displayed as `L\F`. So it can give *frontal*, but not *antero-posterior* or *postero-anterior*.

Values that cannot be used give no code (`get_patient_orientation_from_dicom()` in [dicom_anatomical_projection_reader.py](../src/dicom2sphn/dicom_anatomical_projection_reader.py)):

* an empty value, or not exactly two values;
* letters other than A, P, R, L, H and F (e.g. the quadruped terms `CR`, `CD`, `D`, `V`);
* a repeated letter, or opposite letters in one value (e.g. `LR`);
* rows and columns in the same direction (e.g. `L\R`).


## Data store fields

The values are kept in the `DataStore` ([data_store.py](../src/dicom2sphn/data_store.py)) at three levels, each reset at a different moment:

| Prefix | Read | Reset |
|---|---|---|
| `instance_level_` | once per instance, in `get_instance_metadata_from_dicom()` | `reset_imaging_instance_level()`, for every instance |
| `shared_frame_` | once per instance, at the first frame (`shared_frame_functional_groups_read`) | `reset_imaging_instance_level()`, for every instance |
| `perframe_frame_` | for every frame, in `get_frame_metadata_from_dicom()` | `reset_imaging_frame_level()`, before and after every frame |

The fields:

* `instance_level_view_code`, `instance_level_view_modifier_code_list`, `instance_level_view_position_code`;
* `instance_level_`, `shared_frame_` and `perframe_frame_image_orientation`;
* `instance_level_`, `shared_frame_` and `perframe_frame_patient_orientation`;
* `instance_level_positioner_angles_applicable`, `instance_level_positioner_primary_angle`, `instance_level_positioner_secondary_angle`, `instance_level_positioner_primary_angle_increment_list`, `instance_level_positioner_secondary_angle_increment_list`, and the `shared_frame_` and `perframe_frame_positioner_primary_angle` and `_secondary_angle`;
* `instance_level_column_angulation_applicable`, and the `instance_level_`, `shared_frame_` and `perframe_frame_column_angulation`;
* `sphn_anatomical_projection`: the result for the current frame.


## Functions

The functions are in [dicom_anatomical_projection_reader.py](../src/dicom2sphn/dicom_anatomical_projection_reader.py). They are called by `get_instance_metadata_from_dicom()` ([dicom_instance_reader.py](../src/dicom2sphn/dicom_instance_reader.py)) and `get_frame_metadata_from_dicom()` ([dicom_frame_reader.py](../src/dicom2sphn/dicom_frame_reader.py)).

Instance level:

| Function | Purpose |
|---|---|
| `get_view_code_sequence_from_dicom()` | Reads the View Code Sequence (0054,0220) |
| `get_view_modifier_code_sequence_from_dicom()` | Reads the nested View Modifier Code Sequence (0054,0222) |
| `get_view_position_from_dicom()` | Reads the View Position (0018,5101) |
| `convert_code_sequence_item_to_code()` | Maps one code sequence item with a given mapping table (legacy `SNM3` is looked up as `SRT`) |
| `get_positioner_type_from_dicom()` | Reads the Positioner Type (0018,1508) |
| `get_positioner_motion_from_dicom()` | Reads the Positioner Motion (0018,1500) |
| `get_positioner_angle_from_dicom()` | Reads one positioner angle and checks its range |
| `get_positioner_angles_from_dicom()` | Reads the Positioner Primary and Secondary Angle |
| `get_positioner_angle_increment_list_from_dicom()` | Reads the angle increments (0018,1520), (0018,1521) |
| `get_column_angulation_from_dicom()` | Reads the Column Angulation (0018,1450) or Column Angulation (Patient) (0018,9447) |
| `get_patient_head_or_feet_first_from_dicom()` | Head-first or feet-first, from the Patient Position or the relationship codes |
| `get_image_orientation_from_dicom()` | Reads the Image Orientation (Patient) (0020,0037) |
| `get_patient_orientation_from_dicom()` | Reads and checks the Patient Orientation (0020,0020) |

Per frame:

| Function | Purpose |
|---|---|
| `get_plane_orientation_dataset_from_functional_group_item()` | The Plane Orientation Sequence (0020,9116) item |
| `get_positioner_position_dataset_from_functional_group_item()` | The Positioner Position Sequence (0018,9405) item |
| `get_patient_orientation_in_frame_dataset_from_functional_group_item()` | The Patient Orientation in Frame Sequence (0020,9450) item |
| `select_first_available_value()` | The PerFrame → Shared → instance level fallback ([value_selection.py](../src/dicom2sphn/value_selection.py)) |
| `get_positioner_angle_for_frame()` | The instance level angle of a frame of a moving C-arm |
| `get_projection_codes_from_positioner_angles()` | The C-arm projection and modifier codes |
| `get_cranio_caudal_modifier_code_from_angle()` | The cranial or caudal modifier from a patient-based angle |
| `get_closest_patient_axis_of_image_plane()` | The patient axis closest to the normal of an image plane, and the angle to it |
| `get_imaging_plane_code_from_image_orientation()` | The imaging plane from the Image Orientation (Patient) |
| `get_projection_code_from_patient_orientation()` | The projection axis from the Patient Orientation |
| `create_sphn_anatomical_projection_for_frame()` | Selects the code and modifiers and creates the SPHN AnatomicalProjection |

The mapping tables and codes are in [data_converter.py](../src/dicom2sphn/data_converter.py), in the section *Anatomical Projection*: `dicom_view_code_dict`, `dicom_view_modifier_code_dict`, `dicom_view_position_dict`, the `imaging_plane_*_code`, `patient_orientation_*_code` and `positioner_*_code` constants, and `cranio_caudal_modifier_codes`.


## Example

A legacy XA run with a moving C-arm:

| Attribute | Value |
|---|---|
| Modality | `XA` |
| Number of Frames | 3 |
| Positioner Motion | `DYNAMIC` |
| Positioner Primary Angle | `30` |
| Positioner Secondary Angle | `20` |
| Positioner Primary Angle Increment | `0\30\60` |
| Positioner Secondary Angle Increment | `0\-20\-40` |

gives, per frame:

| Frame | Primary angle | Secondary angle | SPHN AnatomicalProjection |
|---|---|---|---|
| 1 | 30° | 20° | `399135007` left anterior oblique, modifier `66787007` Cephalic |
| 2 | 60° | 0° | `399135007` left anterior oblique, no modifier |
| 3 | 90° | -20° | `399173006` left lateral, modifier `3583002` Caudal |


## Design decisions

### Created per frame

The projection can change from frame to frame: a moving C-arm, or an enhanced multi-frame instance with a different orientation per frame. Therefore a new SPHN AnatomicalProjection is created for every frame, from values that are read once per instance (instance level, Shared) or per frame (PerFrame).

### Raw values per level, fallback per value

The DICOM values are stored as plain values per level (instance level, Shared, PerFrame), not as finished SPHN objects. The SPHN object is built per frame from the most specific value that is available. This allows mixed cases, such as a PerFrame primary angle with only a Shared secondary angle, and avoids losing a value when another level has only part of the information.

### Order of preference

The explicit, coded description of the view (View Code Sequence) comes first, followed by the View Position, which it replaces in newer data. These are what the operator or the modality says the view is. The sources from which the projection is *calculated* follow, from the most to the least specific: the C-arm angles give the exact projection including the side, the Image Orientation (Patient) gives the exact plane, and the Patient Orientation only gives the axis.

### Modifiers belong to their own source

The View Modifier Code Sequence modifiers are only used with the View Code Sequence or View Position code, because they describe that view. The C-arm modifier only comes from the secondary angle of the same C-arm. The column angulation adds a modifier only to a View Code Sequence or View Position code, because the column angulation does not describe a projection by itself. A second cranial or caudal modifier is never added.

### The instance level modifier list is not changed

The column angulation modifier is added to a new list, not to the instance level list, so that the modifier of one frame is not passed on to the next frames.

### 30° for oblique

An image plane up to 30° from a primary plane is still called by that plane. Slightly angled slices (e.g. a CT gantry tilt, or an MR slice aligned to the anatomy) are clinically still axial, coronal or sagittal. A plane at more than 30° is closer to halfway between two planes, so the `399182000` oblique code is used rather than a misleading primary plane. The same rule is used for the Patient Orientation.

### 5° tolerance for the angles

Positioner angles are rarely exactly 0° or 90°. Within 5° of 0°, ±90° and 180° the frontal or lateral projection is used, and within 5° of 0° no cranial or caudal modifier is added. The value is the constant `POSITIONER_ANGLE_TOLERANCE_DEGREES`.

### Patient-based angles only

SPHN describes the projection relative to the patient. Equipment-based angles are therefore only used when they can be converted: the Column Angulation (0018,1450) is converted with head-first or feet-first, and is not used when this is unknown.

### Only codes that SPHN allows

Only DICOM codes that are, or map to, codes SPHN allows are converted. Not converted:

* CID 4010 `119376003` *tissue specimen* and CID 4014 `127457009` *tissue specimen from breast*: these are not projections;
* CID 26 `49370004` *Lateral*: a direction qualifier, not a descendant of `260419006 | Projection |`;
* retired SNOMED-RT codes without a SNOMED CT code (e.g. `G-5200`), and the SNOMED-RT modifiers `R-102C9` and `R-102CA`.

A code that cannot be mapped is logged as a warning and skipped; the next source is then tried.

### DICOM Code Meanings as descriptions

The descriptions of the codes are the DICOM Code Meanings (DICOM PS3.16 2026e), e.g. `| antero-posterior |`, as these are what readers of DICOM data know.

### Legacy codes in older DICOM data

Older DICOM data use the SNOMED-RT identifiers (e.g. `SRT R-10206`), sometimes with the retired coding scheme designator `SNM3`. The mapping tables have every code under both its SNOMED CT and its SNOMED-RT identifier, and `SNM3` is looked up as `SRT`.


## Not implemented

### Positioner Isocenter Primary and Secondary Angle

The X-Ray Isocenter Reference System macro (DICOM PS3.3 C.8.19.6.13) has the Positioner Isocenter Primary Angle (0018,9463) and Secondary Angle (0018,9464). These are not used:

* They are relative to the isocenter reference system of the equipment, "independent from the patient position on the equipment". Converting them to the patient needs the Patient Orientation Code Sequence (0054,0410) and its modifier.
* In the Enhanced XA Image IOD (PS3.3 Table A.47-2) the isocenter macro may only be used when the C-arm Positioner Tabletop Relationship (0018,9474) is `YES`. In that case the X-Ray Positioner macro, with the patient-based angles, is *required* for an `ORIGINAL` image. The patient-based angles, which are used, are therefore present whenever the isocenter angles could be.
* The Enhanced XRF Image IOD (Table A.48-2) does not use the isocenter macro.

Only a `DERIVED` Enhanced XA image could have the isocenter angles without the patient-based angles. This edge case does not justify the conversion.

### Other

* Only the first item of the View Code Sequence is used (DICOM allows only one item).
* The quadruped Patient Orientation terms (e.g. `CR`, `CD`, `D`, `V`) are not supported.
