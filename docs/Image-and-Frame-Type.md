# Image and Frame Type

The DICOM Image Type and Frame Type describe what kind of image an imaging frame is. For example: is it *original* (acquired directly) or *derived* (calculated from other images)? Is it a *primary* image or a *secondary* one? Is it a *localizer*, an *angio*, a *maximum intensity projection*, a *diffusion* image?

This document describes how DICOM2SPHN converts them to the SPHN ImagingFrame type, and the design decisions that were made.


## SPHN ImagingFrame type

The SPHN schema (release 2026.1) has the property *has type* on every imaging frame (cardinality 0:n). Its values are members of the SPHN value set `ImagingFrame_type`:

| SPHN ImagingFrame | Has type |
|---|---|
| SPHN Computed Tomography Imaging Frame | yes |
| SPHN Magnetic Resonance Imaging Frame | yes |
| SPHN Positron Emission Tomography Imaging Frame | yes |
| SPHN X-Ray Imaging Frame | yes |
| SPHN Imaging Frame (general) | yes |

The value set has 171 members, e.g. `Original`, `Derived`, `Primary`, `Secondary`, `Axial`, `Localizer`, `Angio`, `MaxIP`, `Diffusion` and `2DImaging`. They follow the DICOM defined terms of the Image Type and Frame Type values, written in CamelCase.

In DICOM2SPHN the property is `has_type_list` of the imaging frame models (e.g. [sphn_imaging_frame.py](../src/dicom2sphn/sphn_concepts/sphn_imaging_frame.py)). It must be a non-empty list or `None`, and every item must be a member of the SPHN value set; this is checked against the SPHN schema with `SPHNSchemaGraph.is_sphn_imaging_frame_type_value_set_member()`.


## DICOM sources

| Attribute | Tag | Where | Values |
|---|---|---|---|
| Image Type | (0008,0008) | Instance level, all image IODs | 2 or more values |
| Frame Type | (0008,9007) | In a frame type sequence of the Shared or PerFrame functional groups (enhanced multi-frame) | exactly 4 values |

The values of both attributes have the same meaning:

| Value | Meaning | Defined terms (examples) |
|---|---|---|
| 1 | Pixel data characteristics | `ORIGINAL`, `DERIVED` (Image Type of an enhanced image also: `MIXED`) |
| 2 | Patient examination characteristics | `PRIMARY`, `SECONDARY` |
| 3 | Legacy: modality specific; enhanced: Image Flavor | `AXIAL`, `LOCALIZER`, `ANGIO`, `DIFFUSION`, ... |
| 4 and further | Legacy: implementation specific; enhanced: Derived Pixel Contrast (value 4 only) | `NONE`, `ADDITION`, `MAX_IP`, `SUBTRACTION`, ... |

The Frame Type is found in one of these sequences, in the items of the SharedFunctionalGroupsSequence (5200,9229) or the PerFrameFunctionalGroupsSequence (5200,9230) (`FRAME_TYPE_SEQUENCE_KEYWORDS`):

| Sequence | Tag | Used in |
|---|---|---|
| MR Image Frame Type Sequence | (0018,9226) | Enhanced MR |
| CT Image Frame Type Sequence | (0018,9329) | Enhanced CT |
| PET Frame Type Sequence | (0018,9751) | Enhanced PET |
| Frame Pixel Data Properties Sequence | (0028,9443) | Enhanced XA, Enhanced XRF |
| MR Spectroscopy Frame Type Sequence | (0018,9227) | MR Spectroscopy |
| Parametric Map Frame Type Sequence | (0040,9092) | Parametric Map |
| US Image Description Sequence | (0018,9806) | Enhanced US Volume |
| X-Ray 3D Frame Type Sequence | (0018,9504) | X-Ray 3D Angiographic and Craniofacial |
| RT Image Frame General Content Sequence | (3002,0102) | Enhanced RT Image |
| Confocal Microscopy Image Frame Type Sequence | (0048,0116) | Confocal Microscopy |
| Whole Slide Microscopy Image Frame Type Sequence | (0040,0710) | VL Whole Slide Microscopy |
| Intravascular OCT Frame Type Sequence | (0052,0025) | Intravascular OCT |

Every sequence must have exactly one item; the Frame Type in it must have exactly 4 values.


## How the types are extracted

The types are collected at three levels, and selected per frame:

1. **Image Type (instance level).** Read once per instance in `get_instance_metadata_from_dicom()` ([dicom_instance_reader.py](../src/dicom2sphn/dicom_instance_reader.py)) by `get_image_type_list_from_dicom()`. Stored in `DataStore.image_types_sphn_valueset_members_list`.
2. **Shared Frame Type.** Read once per instance, at the first frame, in `get_frame_metadata_from_dicom()` ([dicom_frame_reader.py](../src/dicom2sphn/dicom_frame_reader.py)) by `get_frame_type_list_from_functional_group_item()`. Stored in `DataStore.shared_frame_types_sphn_valuesset_members_list`.
3. **PerFrame Frame Type.** Read for every frame, from the PerFrame functional group item of that frame, by the same function. Stored in `DataStore.perframe_frame_types_sphn_valuesset_members_list`.
4. **Selection.** Before the SPHN ImagingFrame is created, `DWFrameProcessor._merge_imagingframe_type_lists()` ([dw_frame_processor.py](../src/dicom2sphn/dw_frame_processor.py)) sets `DataStore.sphn_imagingframe_type_valueset_member_list`:
   * **Frame Type found:** when the frame has a Shared or a PerFrame Frame Type, the values of the Shared and the PerFrame Frame Type are used. The Image Type is not used. When none of the Frame Type values can be converted, the frame has no type.
   * **No Frame Type found:** the values of the Image Type of the instance are used. This is the case for legacy single-frame instances.

   Whether a Frame Type was found (with a valid format: 4 values) is kept in `DataStore.shared_frame_type_found` (reset per instance) and `DataStore.perframe_frame_type_found` (reset per frame), because an empty list cannot tell "no Frame Type" from "no convertible values".

   A value is used only once. An empty result is `None`.
5. **SPHN ImagingFrame.** The selected list is set as `has_type_list` of the SPHN ImagingFrame.

Each list is set to an empty list once it has been read, so that it is not read again for the same instance (Image Type, Shared) or frame (PerFrame). The Image Type and Shared lists are reset to `None` by `reset_imaging_instance_level()`, the PerFrame list and the selected list by `reset_imaging_frame_level()`.

### Converting the values

All three sources use `convert_dicom_type_values_to_sphn_imagingframe_type_list()` ([dicom_image_and_frame_type_reader.py](../src/dicom2sphn/dicom_image_and_frame_type_reader.py)). For every value:

1. Values that are not text, or only whitespace, are skipped.
2. The value is looked up in `DataConverter.dicom_image_and_frame_type_dict` ([data_converter.py](../src/dicom2sphn/data_converter.py)), which maps a DICOM term (e.g. `"2D Imaging"`) to its SPHN value set member (e.g. `"2DImaging"`). Both the value and the keys are normalized first by `normalize_dicom_term()`: lower case, without spaces, underscores and hyphens. So the DICOM spelling `2D_IMAGING` matches the key `"2D Imaging"` (see [Normalized lookup](#normalized-lookup)).
3. A value that is not in the table is skipped, and counted in `DataStore.skipped_frame_type_dict`. At the end of a run, `main.py` logs every skipped term with its count (`Skipped Frame Type term: '...' with count: '...'`), so that missing mappings can be found.
4. A value is used only once per list.

All values are converted, not only value 3: values 1 and 2 (e.g. `Original`, `Primary`) and value 4 (e.g. `None`, `Addition`) are also members of the SPHN value set.

### Functions

| Function | File | Purpose |
|---|---|---|
| `get_image_type_list_from_dicom()` | [dicom_image_and_frame_type_reader.py](../src/dicom2sphn/dicom_image_and_frame_type_reader.py) | Reads the Image Type (0008,0008) and converts its values |
| `convert_dicom_type_values_to_sphn_imagingframe_type_list()` | [dicom_image_and_frame_type_reader.py](../src/dicom2sphn/dicom_image_and_frame_type_reader.py) | Converts the values of an Image Type or Frame Type |
| `get_frame_type_list_from_functional_group_item()` | [dicom_image_and_frame_type_reader.py](../src/dicom2sphn/dicom_image_and_frame_type_reader.py) | Reads the Frame Type (0008,9007) from the frame type sequences of a Shared or PerFrame functional group item; returns whether a Frame Type was found, and its converted values |
| `get_shared_functional_groups_sequence_dataset_from_dicom()` | [dicom_frame_reader.py](../src/dicom2sphn/dicom_frame_reader.py) | The SharedFunctionalGroupsSequence item |
| `get_perframe_functional_groups_sequence_dataset_from_dicom()` | [dicom_frame_reader.py](../src/dicom2sphn/dicom_frame_reader.py) | The PerFrameFunctionalGroupsSequence item of a frame |
| `DWFrameProcessor._merge_imagingframe_type_lists()` | [dw_frame_processor.py](../src/dicom2sphn/dw_frame_processor.py) | Selects the Frame Type values when a Frame Type was found, else the Image Type values, for the current frame |


## Example

An enhanced MR instance with two frames:

| Attribute | Value |
|---|---|
| Image Type | `ORIGINAL\PRIMARY\MIXED\NONE` |
| Frame 1: MR Image Frame Type Sequence > Frame Type | `ORIGINAL\PRIMARY\LOCALIZER\NONE` |
| Frame 2: MR Image Frame Type Sequence > Frame Type | `DERIVED\PRIMARY\ANGIO\MAX_IP` |

gives:

| Frame | *has type* |
|---|---|
| 1 | `Original`, `Primary`, `Localizer`, `None` |
| 2 | `Derived`, `Primary`, `Angio`, `MaxIP` |

Each frame gets only its own Frame Type. The Image Type (with `MIXED`) is not used, because Frame Type values are available.


## Design decisions

### The Frame Type before the Image Type

An SPHN ImagingFrame describes one frame, so it gets the Frame Type of that frame when available, and the Image Type of the instance only otherwise.

The Image Type of an enhanced instance summarizes all its frames: when the frames differ, its values are `MIXED`. Combining it with the Frame Type would give contradicting types, e.g. both `Original` (from the Image Type) and `Derived` (from the frame's own Frame Type), and `Mixed` for every frame.

The Frame Type is in the Shared or the PerFrame functional groups, depending on whether it is the same for all frames. Both are used when available.

When a Frame Type is found but none of its values can be converted (e.g. only implementation specific terms), the frame has no type. The Image Type is not used as a fallback then: it describes the instance, not the frame, and could give the frame a type that does not apply to it.

### Only members of the SPHN value set

Only DICOM terms that are in the mapping table are converted, and every result is checked against the SPHN schema. Other terms, including the many implementation specific terms that manufacturers use in values 3 and 4 (e.g. `M`, `P`, `NORM`, `DIS2D`), are skipped and logged, never passed on as free text.

### Normalized lookup

The DICOM Code String values are upper case and write multi-word terms with underscores (e.g. `MAX_IP`, `CARDIAC_GATED`, `COLOR_M_MODE`). The table keys are readable, in title case with spaces and sometimes hyphens (e.g. `"Max IP"`, `"Cardiac Gated"`, `"Color M-Mode"`).

`normalize_dicom_term()` makes both lower case and removes spaces, underscores and hyphens (`MAX_IP` and `"Max IP"` both become `maxip`). The lookup uses `DataConverter.dicom_image_and_frame_type_dict_normalized_key`, so every spelling matches. The 171 normalized keys are all different, so no two terms are confused.

Older versions only matched upper or lower case, so every multi-word term with an underscore was skipped. In the same fix, the target of `"Cardiac Cta"` was corrected from `CardiacCta` to the SPHN value set member `CardiacCTA`.

### Read once, reset per level

The Image Type and the Shared Frame Type are the same for every frame of an instance, and are read only once per instance. The PerFrame Frame Type is read for every frame. The lists are reset at the matching level, so that no value of one instance or frame is passed on to the next.

### One function for all frame type sequences

The modality specific frame type sequences all contain the same Frame Type attribute. One function looks in all of them (`FRAME_TYPE_SEQUENCE_KEYWORDS`), so that a new enhanced IOD only needs its sequence to be added to the list.

