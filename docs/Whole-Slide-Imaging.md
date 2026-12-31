# Whole-Slide Imaging (WSI) in DICOM

Whole-slide imaging is digital pathology: a glass slide with a tissue section is scanned by a slide scanner at microscope resolution. In DICOM such a scan is stored with the **VL Whole Slide Microscopy Image** IOD (SOP Class `1.2.840.10008.5.1.4.1.1.77.1.6`, modality `SM`).

This document explains how a whole-slide scan is stored in DICOM, which attributes describe its size and resolution, how they relate, and how this could be mapped to SPHN (and the SDPI pathology extension, which is being designed with SPHN). It started as a design note. The series and frames, the selection of the instances, the image dimensions, the focus method, the extended depth of field, the optical paths and the slide, tissue and staining are implemented now (see [Current state](#current-state-in-dicom2sphn)). Antibodies, probes and marker panels are not. It was written from the DICOM standard (PS3.3) on 2026-12-15. Whole-slide test data is available since then; what the files really fill in is described in the implementation brief ([WG-26 data](SDPI-Implementation-Brief.md#what-the-files-fill-in), [other IDC collections](SDPI-Implementation-Brief.md#other-idc-collections)). Check the details against these findings and the current standard before implementing.

Main DICOM references:

* [Whole Slide Microscopy Image module](https://dicom.nema.org/medical/dicom/current/output/chtml/part03/sect_C.8.12.4.html) (PS3.3 C.8.12.4)
* [Optical Path module](https://dicom.nema.org/medical/dicom/current/output/chtml/part03/sect_C.8.12.5.html) (PS3.3 C.8.12.5)
* [Specimen module](https://dicom.nema.org/medical/dicom/current/output/chtml/part03/sect_C.7.6.22.html) (PS3.3 C.7.6.22)
* [DICOM WSI overview (Supplement 145)](https://dicom.nema.org/Dicom/DICOMWSI/)


## Why whole-slide images are different

A CT or MR image is a few hundred pixels wide. A whole slide scanned at 40× (about 0.25 µm per pixel) is typically 100 000 × 80 000 pixels, several GB uncompressed. No viewer can load such an image at once, so DICOM stores it:

1. as a **pyramid** of the same image at decreasing resolutions, so a viewer can show an overview first and zoom in;
2. with every resolution **cut into tiles** (e.g. 512 × 512 pixels), so a viewer only loads the tiles it shows.

This changes the meaning of two DICOM basics: an **instance** is one pyramid level (not one slice), and a **frame** is one tile (not one slice or one time point).


## What is in a whole-slide DICOM series

One scan of one slide is usually one DICOM series. All its instances share the Frame of Reference UID (0020,0052), the same slide coordinate system, and the same Container Identifier (0040,0512), the slide ID. The kind of each instance is given by **value 3 of Image Type (0008,0008)**:

| Image Type value 3 | What it is | Typical size |
|---|---|---|
| `VOLUME` | The scanned tissue at one resolution: one level of the pyramid. The base level has the full scan resolution; the other levels are downsampled from it (Image Type value 4 `RESAMPLED`, the base level `NONE`). | 1 000 – 200 000 pixels wide |
| `THUMBNAIL` | A small image of the whole imaged area, made from the volume, for a quick preview. Some scanners store it as the lowest pyramid level instead. | ~ 1 000 pixels |
| `LABEL` | A photo of the slide label: the sticker or printing with the slide ID, barcode, stain and often **patient identifiers**. | small, always color |
| `OVERVIEW` | A low-resolution photo (macro image) of the whole glass slide, taken by the scanner's overview camera to find the tissue. It often also shows the label. | small, always color |

Whether the label is visible in an image is given by Specimen Label in Image (0048,0010) (`YES`/`NO`), and Burned In Annotation (0028,0301). **LABEL and OVERVIEW images are a privacy risk**: de-identification usually removes them or blanks the label.

### Optical paths (channels)

An optical path is the light path of the microscope for one image: illumination, filters and objective lens. It is described in the Optical Path Sequence (0048,0105), one item per path, each with an Optical Path Identifier (0048,0106).

* **Brightfield** (H&E, IHC and other stains, transmitted white light): one optical path, color images (Samples per Pixel 3).
* **Fluorescence** (immunofluorescence, multiplex): one optical path per fluorophore or channel, each a grayscale image (Samples per Pixel 1, often 16 bits).

With several optical paths, a pyramid level is stored either as one instance per optical path (most common), or as one instance with the frames of all optical paths (Number of Optical Paths (0048,0302) > 1; each frame names its path in the Optical Path Identification Sequence (0048,0207) of its per-frame functional group).

A typical brightfield series therefore holds about 5–10 instances: the pyramid levels, a thumbnail, a label and an overview. A fluorescence series holds the pyramid levels for each channel. Other objects of the same slide, such as annotations (modality `ANN`, Microscopy Bulk Simple Annotations) or segmentations (`SEG`), are in separate series.


## The resolution pyramid

```
Level 0 (base)   100 000 × 80 000 px   0.25 µm/px   ≈ 31 000 tiles   ← full scan resolution
Level 1           25 000 × 20 000 px   1.0  µm/px   ≈  2 000 tiles   (÷ 4)
Level 2            6 250 ×  5 000 px   4.0  µm/px   ≈    130 tiles   (÷ 4)
Level 3            1 563 ×  1 250 px  16.0  µm/px   ≈      9 tiles   (÷ 4)
```

* Each level is a **separate multi-frame DICOM instance** with its own SOP Instance UID. A very large level can be split over several instances with a Concatenation UID (0020,9161).
* The downsampling factor between levels is usually 2 or 4.
* All levels show the same tissue area, so they have (about) the same **physical** size, but a different number of pixels and a different Pixel Spacing.
* The levels of one pyramid are grouped by the **Pyramid UID** (0008,0019) (with Pyramid Label (0008,0018) and Pyramid Description (0008,0020)), added to DICOM in 2021. Older data has no Pyramid UID: then the levels are grouped by series, Frame of Reference UID and optical path.

### Tiles are frames

Each level is cut into tiles of the same size. **Rows (0028,0010) and Columns (0028,0011) give the size of one tile**, e.g. 512 × 512; Number of Frames (0028,0008) gives the number of tiles in the instance. The tiles at the right and bottom edge are padded when the image size is not a multiple of the tile size.

How the tiles are placed is given by Dimension Organization Type (0020,9311):

| Dimension Organization Type | Frames | Tile position |
|---|---|---|
| `TILED_FULL` | Every tile is present. Number of Frames = tiles per row × tiles per column × focal planes × optical paths. | Implicit, from the frame number: row by row (left to right, top to bottom), then per focal plane, then per optical path. No per-frame positions. |
| `TILED_SPARSE` | Only the tiles with content (e.g. tissue, no empty glass). | Per frame, in the Plane Position (Slide) Sequence (0048,021A): Column Position In Total Image Pixel Matrix (0048,021E), Row Position In Total Image Pixel Matrix (0048,021F), and X, Y, Z Offset in Slide Coordinate System (0040,072A), (0040,073A), (0040,074A). |

Where the whole image lies on the glass slide is given by the Total Pixel Matrix Origin Sequence (0048,0008) and Image Orientation (Slide) (0048,0102), in the slide coordinate system (mm).


## Size and resolution attributes

| Attribute | Tag | VR | Unit | Level | Meaning |
|---|---|---|---|---|---|
| Rows, Columns | (0028,0010), (0028,0011) | US | pixels | Instance | Size of **one tile** |
| Number of Frames | (0028,0008) | IS | count | Instance | Number of tiles (× focal planes × optical paths) |
| Samples per Pixel | (0028,0002) | US | count | Instance | 3 for brightfield (RGB/YBR), 1 for fluorescence (MONOCHROME2) |
| Total Pixel Matrix Columns | (0048,0006) | UL | pixels | Instance (pyramid level) | Width of the **whole image** at this level |
| Total Pixel Matrix Rows | (0048,0007) | UL | pixels | Instance (pyramid level) | Height of the whole image at this level |
| Total Pixel Matrix Focal Planes | (0048,0303) | UL | count | Instance (pyramid level) | Number of focal planes (z-stack); usually 1. Required for `TILED_FULL`. |
| Imaged Volume Width | (0048,0001) | FL | **mm** | Instance, same for all levels of a pyramid | Physical width of the imaged area |
| Imaged Volume Height | (0048,0002) | FL | **mm** | Instance, same for all levels of a pyramid | Physical height of the imaged area |
| Imaged Volume Depth | (0048,0003) | FL | **µm** | Instance, same for all levels of a pyramid | Physical depth of the imaged volume |
| Pixel Spacing | (0028,0030) | DS | mm | Pixel Measures Sequence (0028,9110), in practice in the **Shared** functional groups: the same for all tiles of the instance | Distance between the centers of adjacent pixels: value 1 between rows (vertical), value 2 between columns (horizontal) |
| Slice Thickness | (0018,0050) | DS | mm | Pixel Measures Sequence | Thickness of one focal plane (depth of field) |
| Spacing Between Slices | (0018,0088) | DS | mm | Pixel Measures Sequence | Distance between focal planes (z-step); only with more than one focal plane |
| Extended Depth of Field | (0048,0012) | CS | – | Instance | `YES` if several focal planes were combined into one image; then Number of Focal Planes (0048,0013) and Distance Between Focal Planes (0048,0014) describe the combination |

Note the units: the Imaged Volume Width and Height are in mm, the Depth in **µm**; the Pixel Spacing, Slice Thickness and Spacing Between Slices are in mm.

### How they relate

For one pyramid level:

```
Imaged Volume Width  (mm) ≈ Total Pixel Matrix Columns × Pixel Spacing[2]   (column spacing)
Imaged Volume Height (mm) ≈ Total Pixel Matrix Rows    × Pixel Spacing[1]   (row spacing)
Imaged Volume Depth  (µm) ≈ Total Pixel Matrix Focal Planes × Spacing Between Slices × 1000
                            (one focal plane: ≈ Slice Thickness (mm) × 1000 µm/mm)

Tiles per row       = ceil(Total Pixel Matrix Columns / Columns)
Tiles per column    = ceil(Total Pixel Matrix Rows / Rows)
Number of Frames    = tiles per row × tiles per column × focal planes × optical paths   (TILED_FULL)
```

Example, level 0 of the pyramid above, tiles of 512 × 512:

| Attribute | Value |
|---|---|
| Rows, Columns | 512, 512 |
| Total Pixel Matrix Columns, Rows | 100 000, 80 000 |
| Total Pixel Matrix Focal Planes | 1 |
| Pixel Spacing | `0.00025\0.00025` (0.25 µm) |
| Imaged Volume Width, Height | 25.0 mm, 20.0 mm |
| Number of Frames | 196 × 157 = 30 772 |

Level 1 has the same Imaged Volume Width and Height, a Total Pixel Matrix of 25 000 × 20 000 and a Pixel Spacing of `0.001\0.001`.

The relation is approximate: scanners round the Imaged Volume, and the padding of the edge tiles is not part of the Total Pixel Matrix.

### At which level

| Level | Attributes |
|---|---|
| Series | Nothing about size or resolution. The series holds all pyramid levels, optical paths and the thumbnail, label and overview images. |
| Pyramid (Pyramid UID) | Imaged Volume Width, Height, Depth: the same physical area at every level. |
| Instance (one pyramid level, one or more optical paths) | Total Pixel Matrix Columns, Rows, Focal Planes; Rows, Columns (tile size); Samples per Pixel; Number of Frames; Pixel Spacing, Slice Thickness, Spacing Between Slices (Shared functional groups). |
| Frame (one tile) | Only its position (`TILED_SPARSE`) and optical path; nothing about size or resolution that differs from the instance. |


## Mapping to SPHN

### One SPHN ImagingFrame per pyramid level, not per tile

An SPHN ImagingFrame is "a medical image slice or frame". For whole-slide images the DICOM frame is a tile: making an SPHN ImagingFrame per tile would give tens of thousands of frames per slide, all with the same values, which describe nothing clinically meaningful.

The mapping (implemented, see [Current state](#current-state-in-dicom2sphn)):

| DICOM | SPHN / SDPI |
|---|---|
| Series | SDPI Whole Slide Imaging Series |
| `VOLUME` instance (one pyramid level, with all its optical paths) | SDPI Whole Slide Imaging Frame |
| Tiles (DICOM frames) | not mapped |
| `THUMBNAIL`, `LABEL`, `OVERVIEW` instances | not mapped by default; optionally a frame with the type of the image (`LABEL` and `OVERVIEW` may contain identifiers) |

By default only the **base level** (the largest Total Pixel Matrix) is mapped: the other levels are copies at a lower resolution and add no information about the acquisition. This gives one frame per slide (per optical path when each optical path has its own instances). All levels can be mapped with `volume_pyramid_levels = "all"`.

The SPHN ImagingSeries *has number of frames* then counts these SPHN frames, **not** the DICOM Number of Frames (the tiles).

### ImageDimensions and PixelDimensions

The SDPI Whole Slide Imaging Frame inherits *has image dimensions* from the SPHN ImagingFrame, so the existing SPHN classes can be used without a schema change:

| SPHN property | DICOM source for whole-slide images | Instead of (CT, MR, ...) |
|---|---|---|
| ImageDimensions *has number of columns* | Total Pixel Matrix Columns (0048,0006) | Columns (0028,0011), here the tile width |
| ImageDimensions *has number of rows* | Total Pixel Matrix Rows (0048,0007) | Rows (0028,0010), here the tile height |
| ImageDimensions *has number of slices* | Total Pixel Matrix Focal Planes (0048,0303) | number of slices of the stack |
| ImageDimensions *has slice thickness* | Slice Thickness (0018,0050), Pixel Measures | same |
| ImageDimensions *has slice spacing* | Spacing Between Slices (0018,0088), Pixel Measures | same |
| PixelDimensions *has row spacing*, *has column spacing* | Pixel Spacing (0028,0030), Pixel Measures (Shared) | same |

The Pixel Spacing, Slice Thickness and Spacing Between Slices are read exactly as for enhanced CT and MR (PerFrame, else Shared, else instance level; see [Pixel-and-Image-Dimensions.md](Pixel-and-Image-Dimensions.md)). Only the rows and columns change: for whole-slide images the Total Pixel Matrix must be used, not the tile size.

The **Imaged Volume** Width, Height and Depth are not stored: they follow from the values above. They are useful as a consistency check (a warning when the computed size differs much from the Imaged Volume), or as a fallback when the Pixel Spacing is missing.

### Why not a volume class linked to the ImagingSeries

A separate class (e.g. "ImagedVolume" with the Total Pixel Matrix and Imaged Volume) linked to the SPHN or SDPI ImagingSeries was considered and is **not** recommended:

1. **A series is not one volume.** A whole-slide series holds several pyramid levels with a different number of pixels and Pixel Spacing, possibly several optical paths, and the thumbnail, label and overview images. One volume per series cannot say which of these it describes; several volumes per series need a way to link each to its instance, which is what the ImagingFrame already is.
2. **The values are at the instance level.** The Total Pixel Matrix and Pixel Spacing differ per pyramid level (instance); only the Imaged Volume is the same for all levels.
3. **The existing classes fit.** The SPHN ImageDimensions and PixelDimensions have exactly these properties (rows, columns, slices, spacing), and the SDPI Whole Slide Imaging Frame inherits them. No schema change is needed; a new class would duplicate them.
4. **It would only be used for microscopy.** CT, MR and PET describe their volume through the ImageDimensions of the frame (*has number of slices* of the stack). A volume class on the series would be a second way to say the same, used by one modality only.
5. **The Imaged Volume is derived data**: Total Pixel Matrix × Pixel Spacing. Storing it separately adds a value that can contradict the others.

If the physical size of the imaged area is needed later (e.g. for queries such as "tissue area > 2 cm²"), a property on the ImageDimensions (e.g. *has imaged width* and *has imaged height*, SPHN Quantity in mm) would fit better than a new class.


## Other DICOM attributes for the SDPI extension

DICOM sources for the SDPI classes and properties in the draft SDPI dataset (release 2027.2, workbook `SPHN-v2027-1-prerelease-template-and-SDPI-dataset_2026-12-18_v06.xlsx`). The optical path rows were run on real brightfield slides on 2026-12-22 (see [step 3](SDPI-Implementation-Brief.md#3-optical-paths-done-2026-12-22)), the slide and specimen rows too (see [step 4](SDPI-Implementation-Brief.md#4-slide-tissue-and-staining-done-2026-12-22)). The vendors fill the optional attributes very differently; see [What the files fill in](SDPI-Implementation-Brief.md#what-the-files-fill-in).

| SDPI class / property | DICOM source | Level |
|---|---|---|
| Whole Slide Imaging Series *has imaging modality code* | Modality (0008,0060) `SM` | Series |
| Whole Slide Imaging Series *has focus method code* | Focus Method (0048,0011): `AUTO` → automated technique, `MANUAL` → manual method | Instance |
| Whole Slide Imaging Series *has extended depth of field* | Extended Depth of Field (0048,0012) `YES` | Instance |
| Extended Depth Of Field *has number of focal planes* | Number of Focal Planes (0048,0013) | Instance |
| Extended Depth Of Field *has focal plane spacing* | Distance Between Focal Planes (0048,0014), µm | Instance |
| Whole Slide Imaging Series *has optical path* (0:n) | Optical Path Sequence (0048,0105), one item per path (one per channel) | Instance |
| Whole Slide Imaging Series *has slide* | the slide of the instance (see Histology Slide) | Instance |
| Optical Path *has description* | Optical Path Description (0048,0107) | Optical path item |
| Optical Path *has illumination type code* | Illumination Type Code Sequence (0022,0016) (e.g. DCM 111741 transmission illumination, 111743 epifluorescence illumination) | Optical path item |
| Illuminator *has type code* | Illuminator Type Code Sequence (0048,0100) | Optical path item |
| Illuminator *has color code* | Illumination Color Code Sequence (0048,0108) | Optical path item |
| Illuminator *has wavelength* | Illumination Wave Length (0022,0055), nm | Optical path item |
| Optical Lens *has type code* | Lenses Code Sequence (0022,0019) | Optical path item |
| Optical Lens *has optical magnification* | Objective Lens Power (0048,0112) | Optical path item |
| Optical Lens *has numerical aperture* | Objective Lens Numerical Aperture (0048,0113) | Optical path item |
| Optical Filter *has type* | Light Path Filter Type Stack Code Sequence (0022,0017) or Image Path Filter Type Stack Code Sequence (0022,0018). Not stored: the value set is missing from the official SPHN schema | Optical path item |
| Optical Filter *has optical path location* | `Light Path` (before the specimen) for the (0022,0017) group, `Image Path` (after the specimen) for the (0022,0018) group | Optical path item |
| Optical Filter *has central wavelength* | Light Path Filter Pass-Through Wavelength (0022,0001) or Image Path Filter Pass-Through Wavelength (0022,0003), nm | Optical path item |
| Optical Filter *has cut on wavelength*, *has cut off wavelength* | Light Path Filter Pass Band (0022,0002) or Image Path Filter Pass Band (0022,0004): the two values, nm | Optical path item |
| Histology Slide *has identifier* | Container Identifier (0040,0512) | Instance (Specimen module) |
| Histology Slide *has type code* | Container Type Code Sequence (0040,0518) | Instance |
| Histology Slide *has barcode* | Barcode Value (2200,0005) | Instance (Slide Label module) |
| Histology Slide *has sample* | the specimens on the slide: Specimen Description Sequence (0040,0560) | Instance |
| Tissue Section, Tissue Block, Staining (a Sample Processing) | Specimen Description Sequence (0040,0560): Specimen Identifier (0040,0551), Specimen UID (0040,0554), Specimen Preparation Sequence (0040,0610) with the sampling, processing and staining steps (TID 8001); see [Sample-Processing.md](Sample-Processing.md) and [Staining-and-Markers.md](Staining-and-Markers.md) | Instance |

Notes:

* The filter pass band gives two wavelengths (cut-on, cut-off) and the pass-through wavelength the central one, in nm. One Optical Path can have filters in both groups; each becomes its own Optical Filter.
* The Specimen Preparation Sequence can describe the whole chain from the sample to the block to the section, with the parent specimen of each step. How completely it is filled depends very much on the scanner and the laboratory system; it is often empty or only has the stain.


## Current state in DICOM2SPHN

Implemented (steps 2 to 5, 7, 8 and 10 of [SDPI-Implementation-Brief.md](SDPI-Implementation-Brief.md), 2026-12-22 and 2026-12-23):

* The VL Whole Slide Microscopy Image Storage SOP Class is allowed by default (see [Supported_DICOM_SOP_Classes.md](Supported_DICOM_SOP_Classes.md)). When the SDPI schema is loaded (`[SDPI] sdpi_rdf_schema_file_path`), a whole-slide series becomes an SDPI WholeSlideImagingSeries with SDPI WholeSlideImagingFrames; without it, a general SPHN ImagingSeries and ImagingFrame. The modality code is DCM `SM`.
* **One SPHN ImagingFrame per instance**, not per tile. The SPHN ImagingSeries *has number of frames* counts these frames.
* **Selection of the instances** with the [configuration](#configuration). When the instance list of a series (QIDO-RS) shows a whole-slide instance, the series is queried again with the Image Type, Pyramid UID, Number of Frames, Total Pixel Matrix and Optical Path Sequence (`includefield`). The metadata (WADO-RS) is then read only for the selected instances. An instance listed twice by the server is converted once, and a concatenation once (see [Rules](#configuration)). The skipped instances are counted per image type in the statistics at the end of the run. When the server cannot answer this query with the Optical Path Sequence (Orthanc answers HTTP 400 "Bad file format" for some series, e.g. the `WG26-NOPID` studies that were modified on the server), the query is repeated without it, with a warning: the pyramid levels are then found without the Optical Path Identifiers. The optical paths of the series still come from the metadata of the converted instances.
* **Image dimensions** from the Total Pixel Matrix Columns, Rows and Focal Planes (number of slices). Without a Total Pixel Matrix, the Rows and Columns are used only when the instance has one frame; else the number of rows and columns is left out, with a warning. The Pixel Spacing and Slice Thickness are read as for the other images.
* **Imaged Volume check**: a warning, once per series, when the Imaged Volume Width or Height differs by more than 5 % from Total Pixel Matrix × Pixel Spacing. It is not checked when a value is missing or 0 (Aperio writes a Pixel Spacing of 0). The Imaged Volume is not stored.
* **Focus Method** (`AUTO` → SNOMED CT 570101010000100, `MANUAL` → 362943005) and **Extended Depth of Field** (an SDPI ExtendedDepthOfField with the Number of Focal Planes and the Distance Between Focal Planes in µm) are collected over the converted instances and set on the SDPI series. When the instances do not agree, the value is not set and a warning is logged. Without the SDPI schema they are not stored.
* **Optical paths**: each item of the Optical Path Sequence becomes an SDPI OpticalPath with its Illuminator, OpticalLenses and OpticalFilters, following the [table](#other-dicom-attributes-for-the-sdpi-extension). The series gets the different optical paths of all its converted instances: one for a brightfield slide, one per channel for a fluorescence slide (3DHISTECH writes three in one instance, HTAN one instance per channel). Two optical paths with the same content are stored once; the Optical Path Identifier is not stored. Without the SDPI schema they are not stored. The rules:
  * Codes are matched on the code value; retired SNOMED-RT (SRT) codes are converted to SNOMED CT. A code that the SDPI schema does not allow is left out with a warning, once per series (e.g. `SRT R-102C0 FULL Spectrum` as illumination type, `DCM 11744` as illumination color).
  * Illumination type: only the DCM codes 111741 to 111749 of the schema. Lens type: only the four SNOMED CT codes of the schema. Illuminator type and illumination color: the SNOMED CT codes of the schema and their descendants, checked with the SNOMED CT terminology; without the terminology these codes are left out with a warning.
  * Wavelengths in nm; a wavelength of 0 means no value. Magnification and numerical aperture with the unit `{#}`. A numerical aperture above 1.7 is not plausible (e.g. `075` for 0.75) and is left out with a warning. The aperture cannot exceed the refractive index of the immersion medium: about 1.52 for immersion oil, up to about 1.7 for special objectives.
  * One lens code (or none): one OpticalLens with the code, the Objective Lens Power and the Numerical Aperture. Several lens codes: one OpticalLens per code, and one more for the power and the aperture.
  * Each filter group (light path, image path) gives its own OpticalFilter with *has optical path location* Light Path or Image Path. A group with only the type DCM 111609 |No filter| gives none. The filter type (*has type*) is not stored: its value set is missing from the official SPHN schema (decision of 2026-12-22). A light path pass-through wavelength longer than the illumination wavelength is probably an emission filter: it gives a warning and is stored as the file says.
* An instance whose metadata the server does not return (e.g. HTTP 404) is skipped with a warning; this applies to all SOP classes.
* **Slide, tissue and staining** from the Specimen Module of the first converted instance of the series, with the preparation steps of all its converted instances (a warning, once per series, when a later instance shows another slide; its steps are not added). Only with the SDPI schema. The rules:
  * **Steps of all instances**: in a multiplexed slide each instance can hold only the staining step of its own channel (HTAN). So for each specimen, a step of a later instance is added when no step that was kept has the same content items. The specimens are matched by Specimen Identifier, or by position when they have none and both instances have the same number. A step that occurs twice in one instance stays twice.
  * **Histology Slide**, always created for a whole-slide series: *has identifier* from the Container Identifier (0040,0512), *has barcode* from the Barcode Value (2200,0005), *has description* from the Container Description (0040,051A), *has type code* from the Container Type Code Sequence (0040,0518) if it is 433466003 \|Microscope slide\| or a descendant (else left out with a warning, e.g. `SRT G-8439 Tissue section`). The series links to it with *has slide*. A slide in several series (the same Container Identifier, Barcode Value and Specimen Identifiers) is written once, with its samples and steps; a slide without any of these gets one per series.
  * **Samples**: each item of the Specimen Description Sequence (0040,0560) is the specimen on the slide: a **Tissue Section**, or an SPHN Sample for a cytology slide (see the next point). Its parents come from the sampling steps (Parent Specimen Identifier, DCM 111705). A parent becomes a **Tissue Block** only when a step states its container (SCT 434711009) as a tissue cassette (434464009 or a descendant); otherwise an SPHN Sample with *has material type code* from the Parent specimen type (DCM 111707) if it is a SNOMED CT specimen (checked with the terminology). *has identifier* is the Specimen Identifier. When a sampling step gives the specimen's own identifier as the parent (e.g. a smear and its vial with the same name), the steps before it belong to the parent: the parent and the child are two samples with the same identifier.
  * **Incomplete preparation steps** (each with a warning, once per series):
    * A content item without a Value Type (0040,A040), as in a Huron file: the value that is present is used, the Concept Code Sequence as a code, else the Text Value as a text. A Value Type that is present keeps its meaning.
    * A Specimen Description item without a Specimen Identifier: when all its steps that name a specimen name the same one, that identifier is used for the specimen on the slide. With different identifiers it is not guessed.
    * A step from which no value could be read (no code, text or DateTime) is ignored.
  * **Cytology slides**: the specimen on the slide is an SPHN Sample, not a Tissue Section, by the first rule that applies:
    1. A step names a liquid-based technique (SCT 726444000 or a descendant, e.g. ThinPrep), as a concept name or as a value: *has material type code* 430346005 \|Liquid based cytologic material\|, whatever the Specimen Type says (a warning when the file says another type, e.g. the Hologic slides say "Tissue specimen").
    2. The sampling method of the specimen is 448895004 \|Sampling for smear\| or a descendant: 258433009 \|Smear specimen\|.
    3. The Specimen Type Code Sequence (0040,059A) is cytologic material (48469005), a smear (258433009), a fluid (258442002) or blood (119297000), or a descendant: this code.
    4. EDTA (69519002) as fixative, without an embedding medium, a Specimen Type or a sampling method: no material type code.
    5. Otherwise, also without a Specimen Type: a Tissue Section.
    The rule is logged (debug level) also when the samples are not created. Texts such as the Study Description are not used. The descendants are checked with the SNOMED CT terminology; without it only the codes themselves count.
  * **Collection date**: *has collection datetime* is required. The samples are created only when a collection step has a DateTime of processing (DCM 111702); all samples of the chain get the earliest. A collection step has the Processing type SCT 17636008 \|Specimen collection\|, or a collection method without a Processing type. Without the date the samples, the sample retrieval and the sampling steps are left out with a warning, once per series. In the real data only a few slides have this date (18 of 1,371 in the check of 2026-12-23).
  * **Fallback collection date** (optional, off by default): with `fallback_sample_collection_date` and `fallback_sample_collection_time` in `[dicom_options]`, the samples of a specimen without a collection date get this date and time (in UTC) as *has collection datetime*, with a warning once per series. Both keys or neither; only one, or a wrong format, stops the program at start-up. A real date always wins. The fallback is never the start of a step: the sample retrieval and the sampling steps of such a specimen have no start. A retrieval is created only for a collection step in the file. The study, series or scan date is never used, because a slide can be scanned years after the collection. Use a date that is clearly artificial, e.g. 1800-01-01: it means "unknown". The schema marks *has collection datetime* as subject to de-identification, so a date shift can change the exact day; how the SPHN Connector handles this date is not checked. The pathology system (LIS) is the better source: the same sample may also come from there, with its real date.
  * **Fixation type**: Neutral buffered formalin (SCT 434162003) → `NeutralBufferedFormalin`, formalin (SCT 431510009) → `AldehydeBased` (true for both kinds of formalin; the value set has no general formalin), PAXgene Tissue System (NCIt C185113, as in the GTEx files) → `PAXgeneTissue`, for the specimen whose step names it and the specimens cut from it. Other fixatives are logged and not stored. The fixation type is only in the output when the samples exist, so with a (fallback) collection date. The embedding medium is not stored (SPHN has no property for it).
  * **Sample retrieval**: one SPHN SampleProcessing without input per collection step, with the sample of the step's specimen as output and the DateTime of processing as start. The code is the collection method if it is 118292001 \|Removal\| or a descendant (e.g. Excision, Biopsy, Aspiration); else no code, with a warning. The method is the content item SCT 17636008 \|Specimen Collection\| (also with the retired SRT code or the wrong scheme `DCM`), else the Sampling method of the collection step. The code value counts, not the meaning. See [Sample-Processing.md](Sample-Processing.md#has_predecessor_list-the-order-of-the-processing-steps).
  * **Sampling steps**: one SPHN SampleProcessing per sampling step, with the parent as input, the child as output, the Sampling method (DCM 111704) as code if it is SNOMED CT, the DateTime of processing as start, and the steps that made the parent (its retrieval or sampling step) as predecessors.
  * **Staining**: one SDPI Staining per staining step (SCT 127790008), with the sample on the slide as input and the steps that made it (its sampling step, or its retrieval when there is no sampling step) as predecessors when the samples exist, the DateTime of processing as start, and the patient. The code comes from the "Using substance" items: hematoxylin with an eosin → 104210008 \|Hematoxylin and eosin stain method\|; Wright stain with Giemsa stain → 104215003 \|Wright-Giemsa stain method\|; one substance of DICOM CID 8112 → the staining method of the same name (191 substances, e.g. silver stain → 117041003 \|Silver stain method\|). Without such a substance: the Staining Technique (SCT 703857004) if it is a staining method that the Staining allows (e.g. 406858009 \|Fluorescent stain method\|), else 13269000 \|Immunocytochemical stain\| for an immunostain (a fixed list of codes in `data_converter.py`: LOINC "... Ag Immune stain", two private codes of the CGCI files and UMLS C4317108 \|Immunohistochemical stain\|, with or without a target in the marker table). Other cases (several substances, a text, a substance without a method of the same name) give no code and a warning. A probe (the EBER probe, LOINC 68466-2) gives no code and its own warning. A staining step whose only substance is SCT 262001002 \|None used\| (an unstained slide) gives no Staining, only an info message; the slide and the samples stay.
  * **Antibody**: one SDPI Antibody per staining step that names an antibody, when its marker is in the marker table of `data_converter.py`. A step names an antibody with an antibody product (an RRID, or an NCIt or SNOMED CT antibody substance) or an immunostain in "Using substance", or with a text in "Using substance" (e.g. `anti PD-L1`) together with a Clone other than `NA` (as in the multiplex IHC series of `HTA9_1`). The marker is the coded "Component investigated" (SCT 246094008), else the immunostain; never the text. *has target* is an SPHN Protein with the UniProtKB accession of the marker (39 markers of the test files, with 47 codes; lamin B1 needs the text, as its NCIt code is the general "Lamin"). *has product code* is the RRID (an SPHN Code with the coding system `RRID`), *has clone* the Clone (NCIt C37925; `NA` and `polyclonal` are not stored), or for MOC-31 and Ber-EP4 the clone that the immunostain code names (both are against EpCAM, so without it the two antibodies would be one object), *has vendor name* the Manufacturer Name (UMLS C0947322), *has identifier* the Brand Name (DCM 111529, which holds the catalog number). Type code, clonality, organism and reactive organism are not filled: the files do not give them as a code. Equal Antibodies of a patient are one object. No Antibody: a marker that is not in the table (a warning, e.g. CD45RA and CD45RO), an immunostain that names no marker (UMLS C4317108, a warning), a cytokeratin cocktail, collagen type IV, double-stranded DNA (an anti-ds DNA antibody) or p40 (the ΔNp63 form of p63, which would be one object with the p63 antibody) (a warning), a secondary antibody or DNA (Hoechst has an RRID; only logged), and a step that names a marker but no antibody (not guessed). Channel, cycle, dilution and fluorophore are only logged (debug level). Probes and marker panels are not built. See [Staining-and-Markers.md](Staining-and-Markers.md#dicom).

### Steps for a whole-slide implementation

This is the first, short list. Its numbers are not the step numbers of the [implementation brief](SDPI-Implementation-Brief.md#steps), which is the detailed plan.

1. Done: recognize whole-slide instances by the SOP Class UID.
2. Done: skip the tile loop: one SPHN frame per selected instance.
3. Done: select the instances to convert with a configuration option (see [Configuration](#configuration)): which image types (`VOLUME`, `THUMBNAIL`, `LABEL`, `OVERVIEW`), and for `VOLUME` only the base level or all pyramid levels. The instances that are left out are skipped.
4. Done: fill the ImageDimensions from the Total Pixel Matrix, and the PixelDimensions from the Pixel Measures as today.
5. Done: check the Imaged Volume against Total Pixel Matrix × Pixel Spacing, with a warning.
6. Read the optical paths and specimen attributes into the SDPI classes (draft SDPI dataset 2027.2). Done: the focus method, the extended depth of field, the optical paths, the slide, tissue and staining, the sample retrieval, the cytology slides and the antibodies. Not done: probes and marker panels.
7. Done: test with public whole-slide DICOM data of several scanner vendors, from the NCI Imaging Data Commons and the DICOM WSI working group (WG-26). The results are in [step 6 of the brief](SDPI-Implementation-Brief.md#6-check-with-real-data-done-2026-12-23).

### Configuration

An optional section in the configuration file (implemented). Without it, the defaults apply.

```toml
[whole_slide_imaging]
# Image Type value 3 of the whole-slide instances to convert to SPHN ImagingFrames:
# "VOLUME", "THUMBNAIL", "LABEL", "OVERVIEW", "LOCALIZER", "REGIONLOCALIZER", "MACRO"
include_image_types = ["VOLUME"]

# Which pyramid levels of the VOLUME images: "base" (full resolution only) or "all"
volume_pyramid_levels = "base"
```

`VOLUME`, `THUMBNAIL`, `LABEL` and `OVERVIEW` are the values of DICOM. `LOCALIZER`, `REGIONLOCALIZER` and `MACRO` are not standard, but some scanners write them; they can be selected too. The values are not case sensitive.

Two options, not one list such as `[VOLUME_BASE_LEVEL_ONLY, VOLUME_ALL_LEVELS, THUMBNAIL, ...]`: with one list, both or neither of the two volume values could be given, which is contradictory or ambiguous.

Defaults:

* `include_image_types = ["VOLUME"]`: `LABEL`, `OVERVIEW` and `MACRO` images can show patient identifiers (the slide label), so they are only converted when this is chosen on purpose.
* `volume_pyramid_levels = "base"`: one frame per slide (and optical path). The other levels are downsampled copies of the base level and add no information about the acquisition.

Rules:

* **Base level**: per pyramid, the `VOLUME` instance with the largest Total Pixel Matrix (Columns × Rows). A pyramid is the instances with the same Pyramid UID (0008,0019), or, without it (most files), the same Optical Path Identifiers and Total Pixel Matrix Focal Planes. Image Type value 4 (`NONE` / `RESAMPLED`) is not used: the largest Total Pixel Matrix also works for files without it, as the [implementation brief](SDPI-Implementation-Brief.md#2-whole-slide-imaging-series-and-frame-done-2026-12-22) decided. A **concatenation** (one image split into several instances with the same Concatenation UID (0020,9161)) counts as one instance: only the part with the lowest In-concatenation Number (0020,9162) is converted. Several instances (or concatenations) of the largest size are all kept. A `VOLUME` instance without a Total Pixel Matrix is skipped with a warning; when no instance of the pyramid has one, all are kept, with a warning.
* **Unknown or missing Image Type value 3**: the instance is skipped, with a warning.
* **Thumbnail as the lowest level**: some scanners store the thumbnail as the lowest `VOLUME` level instead of a `THUMBNAIL` image. With `"base"` this does not matter; with `"all"` it is converted as a level.
* **Validation**: an unknown value in `include_image_types` or `volume_pyramid_levels`, or an empty list, stops the program at start-up with an error.
* **Statistics**: the skipped whole-slide instances are counted per image type, like the skipped SOP classes, so the log shows what was left out.
