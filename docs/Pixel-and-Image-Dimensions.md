# Pixel and Image Dimensions

The image dimensions describe the size and the resolution of an image: the number of rows and columns, the physical distance between the pixels, the thickness of a slice and the distance between slices.

This document describes how DICOM2SPHN extracts the SPHN ImageDimensions and SPHN PixelDimensions from the DICOM metadata, and the design decisions that were made.


## SPHN ImageDimensions and PixelDimensions

The SPHN schema (release 2026.1) links the SPHN ImageDimensions from every imaging frame through *has image dimensions*:

| SPHN ImagingFrame | Has image dimensions |
|---|---|
| SPHN Computed Tomography Imaging Frame | yes |
| SPHN Magnetic Resonance Imaging Frame | yes |
| SPHN Positron Emission Tomography Imaging Frame | yes |
| SPHN X-Ray Imaging Frame | yes |
| SPHN Imaging Frame (general) | yes |

An SPHN ImageDimensions has (each cardinality 0:1):

| Property | Type | DICOM source |
|---|---|---|
| *has number of rows* | SPHN Quantity, unit `{#}` | Rows (0028,0010) |
| *has number of columns* | SPHN Quantity, unit `{#}` | Columns (0028,0011) |
| *has number of slices* | SPHN Quantity, unit `{#}` | the number of slices of the frame's stack (enhanced multi-frame), else Number of Slices (0054,0081) (PET, NM); see [Number of slices](#number-of-slices) |
| *has slice thickness* | SPHN Quantity, unit `mm` | Slice Thickness (0018,0050) |
| *has slice spacing* | SPHN Quantity, unit `mm` | Spacing Between Slices (0018,0088) |
| *has pixel dimensions* | SPHN PixelDimensions | Pixel Spacing (0028,0030) |

An SPHN PixelDimensions has *has row spacing* and *has column spacing* (each an SPHN Quantity with unit `mm`, cardinality 0:1), from the two values of the Pixel Spacing.

The pydantic models are `SPHNImageDimensions` in [sphn_image_dimensions.py](../src/dicom2sphn/sphn_concepts/sphn_image_dimensions.py) and `SPHNPixelDimensions` in [sphn_pixel_dimensions.py](../src/dicom2sphn/sphn_concepts/sphn_pixel_dimensions.py).

`SPHNImageDimensions` also has `has_number_of_samples_per_pixel`, from Samples per Pixel (0028,0002) (e.g. 1 for grayscale, 3 for color). It is **not part of the SPHN schema** and is not written to the JSON output; it is kept for a possible future SPHN property.


## DICOM sources

| Attribute | Tag | Instance level | Shared / PerFrame functional groups |
|---|---|---|---|
| Rows | (0028,0010) | yes | – |
| Columns | (0028,0011) | yes | – |
| Samples per Pixel | (0028,0002) | yes | – |
| Pixel Spacing | (0028,0030) | yes (legacy single-frame) | Pixel Measures Sequence (0028,9110) |
| Slice Thickness | (0018,0050) | yes (legacy single-frame) | Pixel Measures Sequence (0028,9110) |
| Spacing Between Slices | (0018,0088) | yes (legacy single-frame) | Pixel Measures Sequence (0028,9110) |
| Number of Slices | (0054,0081) | yes (PET, NM) | – |
| Stack ID, In-Stack Position Number | (0020,9056), (0020,9057) | – | PerFrame: Frame Content Sequence (0020,9111) |

* **Rows, Columns and Samples per Pixel** are always at the instance level (Image Pixel module): all frames of an instance have the same size.
* **Pixel Spacing, Slice Thickness and Spacing Between Slices** are at the instance level in legacy single-frame instances (e.g. CT Image, MR Image). In enhanced multi-frame instances (e.g. Enhanced CT, Enhanced MR) they are in the Pixel Measures macro: the Pixel Measures Sequence in the item of the SharedFunctionalGroupsSequence (5200,9229) when they are the same for all frames, or in the frame's item of the PerFrameFunctionalGroupsSequence (5200,9230) when they differ per frame.

The Pixel Spacing is the physical distance in the patient between the centers of adjacent pixels, in mm: value 1 is the distance between adjacent **rows** (the vertical spacing), value 2 the distance between adjacent **columns** (the horizontal spacing). Value 1 becomes *has row spacing*, value 2 *has column spacing*.


## How the dimensions are extracted

### At the instance level

In `get_instance_metadata_from_dicom()` ([dicom_instance_reader.py](../src/dicom2sphn/dicom_instance_reader.py)), once per instance:

* Rows, Columns and Samples per Pixel are stored in `DataStore.instance_level_rows`, `instance_level_columns` and `instance_level_samples_per_pixel`;
* `get_pixel_measures_from_dicom(dataset, "Instance level", ...)` reads Pixel Spacing, Slice Thickness and Spacing Between Slices from the instance dataset into `instance_level_pixel_spacing`, `instance_level_slice_thickness` and `instance_level_spacing_between_slices`.
* `get_number_of_slices_from_dicom()` reads Number of Slices into `instance_level_number_of_slices`, and `get_stack_number_of_slices_per_frame_from_dicom()` the number of slices of each frame's stack into `instance_level_stack_number_of_slices_per_frame` (see [Number of slices](#number-of-slices)).

### Per frame

In `get_frame_metadata_from_dicom()` ([dicom_frame_reader.py](../src/dicom2sphn/dicom_frame_reader.py)):

1. **Shared**, once per instance (at the first frame, guarded by `DataStore.shared_frame_functional_groups_read`): the Pixel Measures Sequence item of the Shared functional groups is read with the same `get_pixel_measures_from_dicom()` into `shared_frame_pixel_spacing`, `shared_frame_slice_thickness` and `shared_frame_spacing_between_slices`.
2. **PerFrame**, for every frame: the Pixel Measures Sequence item of the frame's PerFrame functional group item is read into `perframe_frame_pixel_spacing`, `perframe_frame_slice_thickness` and `perframe_frame_spacing_between_slices`.
3. **New SPHN objects for every frame:** `create_sphn_image_dimensions_for_frame()` selects each value separately (`select_first_available_value()`):
   * Pixel Spacing, Slice Thickness and Spacing Between Slices: the **PerFrame** value, else the **Shared** value, else the **instance level** value;
   * Rows, Columns and Samples per Pixel: the instance level value.

   It then creates a new SPHN PixelDimensions (when a Pixel Spacing is available) and a new SPHN ImageDimensions. When none of the SPHN properties has a value, no SPHN ImageDimensions is created.
4. The results are stored in `DataStore.sphn_pixel_dimensions` and `DataStore.sphn_image_dimensions`, and set as *has image dimensions* of the SPHN ImagingFrame in [dw_frame_processor.py](../src/dicom2sphn/dw_frame_processor.py).

### Reset levels

| Fields | Reset by |
|---|---|
| `instance_level_*`, `shared_frame_*` and `shared_frame_functional_groups_read` | `reset_imaging_instance_level()`, for every instance |
| `perframe_frame_*`, `sphn_pixel_dimensions` and `sphn_image_dimensions` | `reset_imaging_frame_level()`, before and after every frame |

### Checks on the values

| Attribute | Not used when | Remark |
|---|---|---|
| Rows, Columns, Samples per Pixel | not an integer, or negative | |
| Pixel Spacing | not exactly 2 numbers, or a negative value | |
| Slice Thickness | not a number, or negative | Type 2: an empty value means unknown |
| Spacing Between Slices | not a number, or 0 | A negative value is allowed in some IODs (e.g. NM), where the sign gives the stacking direction; SPHN stores a distance, so the absolute value is used |

A value that is not used is logged as a warning.

### Functions

In [dicom_instance_reader.py](../src/dicom2sphn/dicom_instance_reader.py):

| Function | Purpose |
|---|---|
| `get_rows_from_dicom()` | Reads Rows (0028,0010) |
| `get_columns_from_dicom()` | Reads Columns (0028,0011) |
| `get_samples_per_pixel_from_dicom()` | Reads Samples per Pixel (0028,0002) |
| `get_pixel_measures_from_dicom()` | Reads the three pixel measures from an instance dataset or a Pixel Measures Sequence item |
| `get_pixel_spacing_from_dicom()` | Reads Pixel Spacing (0028,0030) |
| `get_slice_thickness_from_dicom()` | Reads Slice Thickness (0018,0050) |
| `get_spacing_between_slices_from_dicom()` | Reads Spacing Between Slices (0018,0088) |
| `create_sphn_pixel_dimensions()` | Creates an SPHN PixelDimensions (row and column spacing in mm) |
| `create_sphn_quantity_for_number_of_items()` | Creates an SPHN Quantity with the UCUM unit `{#}` |
| `create_sphn_quantity_for_distance_in_mm()` | Creates an SPHN Quantity with the UCUM unit `mm` |

In [dicom_frame_reader.py](../src/dicom2sphn/dicom_frame_reader.py):

| Function | Purpose |
|---|---|
| `get_shared_functional_groups_sequence_dataset_from_dicom()` | The SharedFunctionalGroupsSequence item |
| `get_perframe_functional_groups_sequence_dataset_from_dicom()` | The PerFrameFunctionalGroupsSequence item of a frame |
| `get_pixel_measures_dataset_from_functional_group_item()` | The Pixel Measures Sequence (0028,9110) item of a functional group item |
| `select_first_available_value()` | The PerFrame → Shared → instance level fallback ([value_selection.py](../src/dicom2sphn/value_selection.py)) |
| `create_sphn_image_dimensions_for_frame()` | Creates the SPHN PixelDimensions and ImageDimensions for the current frame |

In [dicom_number_of_slices_reader.py](../src/dicom2sphn/dicom_number_of_slices_reader.py):

| Function | Purpose |
|---|---|
| `get_number_of_slices_from_dicom()` | Reads Number of Slices (0054,0081) |
| `get_stack_number_of_slices_per_frame_from_dicom()` | The number of slices of each frame's stack (enhanced multi-frame) |
| `select_number_of_slices_for_frame()` | The stack value of the frame, else Number of Slices |


## Example

An Enhanced CT instance with two frames:

| Attribute | Value |
|---|---|
| Rows, Columns | `512`, `512` |
| Shared: Pixel Measures Sequence | Pixel Spacing `0.7\0.7`, Slice Thickness `1.0`, Spacing Between Slices `1.0` |
| Frame 1: PerFrame Pixel Measures Sequence | – |
| Frame 2: PerFrame Pixel Measures Sequence | Slice Thickness `2.0` |

gives:

| Frame | Rows × Columns | Row × column spacing | Slice thickness | Slice spacing |
|---|---|---|---|---|
| 1 | 512 × 512 | 0.7 × 0.7 mm (Shared) | 1.0 mm (Shared) | 1.0 mm (Shared) |
| 2 | 512 × 512 | 0.7 × 0.7 mm (Shared) | 2.0 mm (PerFrame) | 1.0 mm (Shared) |

Frame 2 has a PerFrame Pixel Measures Sequence with only a Slice Thickness: its Pixel Spacing and Spacing Between Slices still come from the Shared functional groups.


## Design decisions

### Raw values per level, SPHN objects per frame

The DICOM values are stored as plain values per level (instance level, Shared, PerFrame), and new SPHN objects are created for every frame. Creating the SPHN objects per level and choosing one whole object would lose values: for example, a PerFrame Pixel Measures Sequence with only a Slice Thickness would hide the Shared Pixel Spacing, and the Rows and Columns, which are only at the instance level.

### Fallback per value

Each value is chosen separately, from the most specific level that has it: PerFrame, then Shared, then instance level. In DICOM a functional group macro is either in the Shared or in the PerFrame functional groups, so for a valid enhanced instance only one of the two has the value; the order also gives a sensible result for data that does not follow this strictly.

### Rows, Columns and Samples per Pixel only at the instance level

These describe the pixel data of the whole instance (Image Pixel module), and are the same for every frame. They are not in the functional groups.

### Read once per instance where possible

The instance level and Shared values are the same for all frames and are read once per instance. Only the PerFrame values are read for every frame. This matters for instances with thousands of frames.

### Units

DICOM always gives these distances in mm, so the unit is fixed: the UCUM code `mm`. The number of rows and columns has the SPHN UCUM unit `{#}` (number).

### Negative Spacing Between Slices

In some IODs the sign of the Spacing Between Slices gives the stacking direction. SPHN stores a distance, so the absolute value is used. A value of 0 has no meaning and is ignored.


## Number of slices

An SPHN ImagingFrame is "a medical image slice or frame", so its number of slices is the number of slices of the volume (stack) the frame belongs to. It is filled from explicit DICOM attributes only:

1. **Enhanced multi-frame instances** (Enhanced CT, MR, PET, ...): the frames are grouped in stacks by the Stack ID (0020,9056) in the PerFrame Frame Content Sequence, and numbered within the stack by the In-Stack Position Number (0020,9057), from 1. The number of slices of a frame is the highest In-Stack Position Number of the frames with the same Stack ID. This also holds when a stack has more than one temporal position (dynamic, multi-phase): the positions repeat for every time point. A frame without a stack gets the value of 2.
2. **PET and NM**: Number of Slices (0054,0081), the number of slices in each separate volume of the series (PET Series module, NM Multi-frame module), at the instance level.

The PerFrame functional groups are read once per instance; the frames of a stack all get the same value, so this does not make frames unique.

Not filled for **legacy single-frame CT and MR** images: there, each slice is a separate instance, and the number of slices would have to be counted over the instances of the series. That count is wrong when a series has more than one stack (e.g. a 3-plane localizer, or several acquisitions in one series), and it is only known after the last instance.

## Not implemented

* **Imager Pixel Spacing** (0018,1164) and **Nominal Scanned Pixel Spacing** (0018,2010) of projection images (CR, DX, MG, XA) are not used. They give the spacing at the detector, not in the patient. The Pixel Spacing is used only when it is present.
* **Samples per Pixel** is read, but not part of the SPHN schema, so it is not written to the output.
