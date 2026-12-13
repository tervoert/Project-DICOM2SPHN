# Imaging Metric

The imaging metric describes what physical quantity the pixel values of a frame represent, e.g. *Hounsfield units* in CT, an *apparent diffusion coefficient* in mm²/s in MR, or a *standardized uptake value (body weight)* in g/mL in PET.

This document describes how DICOM2SPHN extracts the SPHN ImagingMetric from the DICOM metadata, and the design decisions that were made.


## SPHN ImagingMetric

Every SPHN ImagingFrame (CT, MR, PET, X-Ray and the general ImagingFrame) has *has imaging metric* (cardinality 0:1). An SPHN ImagingMetric has:

| Property | Cardinality | Value |
|---|---|---|
| *has type code* | 0:1 | an SPHN Code: one of 12 SNOMED CT and 145 DCM codes (no subclasses), or a code of another coding system |
| *has unit* | 0:1 | an SPHN Unit, with a code of the SPHN UCUM release |
| *has description* | 0:1 | a string |

The allowed SNOMED CT and DCM type codes are not copied into DICOM2SPHN: they are read from the SPHN schema at runtime by `SPHNSchemaGraph.get_imaging_metric_type_codes()` ([sphn_schema_graph.py](../src/dicom2sphn/sphn_schema_graph.py)). It returns the members of the `owl:unionOf` in the `sphn:hasTypeCode` restriction of `sphn:ImagingMetric`. With the SPHN schema 2026.1 these are exactly the 157 codes of the SPHN ImagingMetric value set, including the substances (e.g. `256674009` Fat), the MR relaxation and diffusion parameters (e.g. `DCM 113041` Apparent Diffusion Coefficient), the perfusion and tracer-kinetic parameters, and the SUV types (e.g. `DCM 126401` SUVbw).


## DICOM sources

| Source | Tags | Where | Gives |
|---|---|---|---|
| Real World Value Mapping | Real World Value Mapping Sequence (0040,9096) | instance level (General Image module, NM Image module), Shared and PerFrame functional groups (Enhanced CT, MR, PET, ...) | type code, unit, description |
| &nbsp;&nbsp;&nbsp;&nbsp;> Quantity | Quantity Definition Sequence (0040,9220): the CODE content item *Quantity* (246205007, SCT) of TID 15400 | in a Real World Value Mapping item | type code |
| &nbsp;&nbsp;&nbsp;&nbsp;> Unit | Measurement Units Code Sequence (0040,08EA), UCUM | in a Real World Value Mapping item | unit |
| &nbsp;&nbsp;&nbsp;&nbsp;> Explanation | LUT Explanation (0028,3003) | in a Real World Value Mapping item | description |
| PET | Units (0054,1001), SUV Type (0054,1006) | instance level (PET Series module) | type code (SUV or activity), unit |
| Rescale | Rescale Type (0028,1054) | instance level (CT, CR, DX, ...), and in the Pixel Value Transformation Sequence (0028,9145) of the Shared and PerFrame functional groups | unit |
| Modality LUT | Modality LUT Sequence (0028,3000) > Modality LUT Type (0028,3004) | instance level (CR, XA, RT, ...) | unit |


## How the imaging metric is determined

### Reading

* At the **instance level**, `get_instance_metadata_from_dicom()` ([dicom_instance_reader.py](../src/dicom2sphn/dicom_instance_reader.py)) reads the Real World Value Mapping, the PET Units and SUV Type, and the Rescale Type.
* In the **functional groups**, `get_frame_metadata_from_dicom()` ([dicom_frame_reader.py](../src/dicom2sphn/dicom_frame_reader.py)) reads the Real World Value Mapping and the Rescale Type of the Pixel Value Transformation: from the Shared functional groups once per instance, and from the PerFrame functional groups for every frame.

The values are stored in the `DataStore` ([data_store.py](../src/dicom2sphn/data_store.py)) as (type code, unit code, description) tuples, and the Rescale Type as its DICOM term.

### Per frame

`create_sphn_imaging_metric_for_frame()` ([dicom_frame_reader.py](../src/dicom2sphn/dicom_frame_reader.py)) creates the SPHN ImagingMetric of every frame. It uses the first available source:

1. **Real World Value Mapping:** PerFrame, else Shared, else instance level. The type code, unit and description all come from the same Real World Value Mapping item.
2. **PET:** the SUV type or activity type code and the unit, from the Units and SUV Type.
3. **Rescale Type:** PerFrame, else Shared (Pixel Value Transformation), else instance level (Rescale Type, else Modality LUT Type, else HU for a CT Image, see below). This gives a unit, and for HU also a type code.

When none of them gives a value, the frame has no imaging metric.

The frames of an instance with the same values share one SPHN ImagingMetric object (`DataStore.sphn_imaging_metric_dict`, reset for every instance).

### Real World Value Mapping

`get_imaging_metric_from_real_world_value_mapping_sequence()` ([dicom_imaging_metric_reader.py](../src/dicom2sphn/dicom_imaging_metric_reader.py)) reads each item of the Real World Value Mapping Sequence:

* **Type code:** the quantity is the CODE content item of the Quantity Definition Sequence with the concept name *Quantity* (`246205007`, SCT, or `G-C1C6`, SRT). TID 15400 allows a similar concept name, so a single CODE content item is also used. The quantity code is converted by `convert_quantity_code_item_to_imaging_metric_type_code()`:

| Coding scheme designator | Conversion |
|---|---|
| `SCT` | SNOMED CT, as is |
| `SRT` (or `SNM3`) | converted to SNOMED CT with `DataConverter.snomed_rt_to_snomed_ct_dict` |
| `DCM` | DCM, as is |
| anything else | no type code |

  The code is used only when it is one of the SPHN ImagingMetric type codes. Otherwise its Code Meaning becomes the description.
* **Unit:** the Measurement Units Code Sequence, when its coding scheme is UCUM (see [UCUM units](#ucum-units)).
* **Description:** the Code Meaning of a quantity that is not an SPHN type code, or the LUT Explanation when there is no quantity at all.

A Real World Value Mapping Sequence can have more than one item, e.g. for different ranges of stored values. The first item with an SPHN type code is used, else the first item with any value.

### PET Units and SUV Type

`get_pet_imaging_metric_from_dicom()` converts the PET Units with `DataConverter.dicom_pet_units_to_ucum_code_dict`, using the UCUM codes of DICOM CID 84 *PET Unit*. The SUV Type gives the type code (`DataConverter.dicom_suv_type_to_imaging_metric_type_code_dict`):

| SUV Type | Type code |
|---|---|
| `BW` | `DCM 126401` SUVbw |
| `LBM` | `DCM 126402` SUVlbm |
| `LBMJAMES128` | `DCM 126406` SUVlbm(James128) |
| `LBMJANMA` | `DCM 126405` SUVlbm(Janma) |
| `BSA` | `DCM 126403` SUVbsa |
| `IBW` | `DCM 126404` SUVibw |

* The SUV Type is used only when the Units are SUV units (`GML` or `CM2ML`). Some scanners fill the SUV Type also for images in `BQML`: those pixel values are an activity concentration, not an SUV.
* When the SUV Type is absent and the Units are `GML`, body weight (`BW`) is used, as defined by DICOM (PS3.3 C.8.9.1).
* The activity Units `BQML`, `CNTS`, `CPS`, `PROPCNTS` and `PROPCPS` get the type code *Nuclear Medicine Tomographic Activity* (`DCM 110821`, `DataConverter.dicom_pet_units_to_imaging_metric_type_code_dict`). DCM defines it as "Accumulated decay event counts in a Nuclear Medicine Tomographic image (including PET)", so it applies to PET as well as to NM.

### Rescale Type and Modality LUT Type

`get_imaging_metric_from_rescale_type()` converts the Rescale Type, or Modality LUT Type, with `DataConverter.dicom_rescale_type_to_imaging_metric_type_code_dict` and `DataConverter.dicom_rescale_type_to_ucum_code_dict`:

| DICOM term | Type code | Unit |
|---|---|---|
| `HU` Hounsfield Units | `DCM 110850` X-Ray Attenuation | `[hnsf'U]` |
| `MGML` mg/ml | none | `mg/mL` |
| `PCT` Percentage | none | `%` |
| `US` Unspecified, `OD` optical density, `Z_EFF` effective atomic number, `ED` and `EDW` electron density, `HU_MOD` modified Hounsfield Unit | none | none |

**Free text Rescale Types.** Some scanners write free text instead of a DICOM defined term. `normalize_rescale_type()` converts the value to upper case with single spaces, and maps the known free text values (`DataConverter.dicom_rescale_type_free_text_to_defined_term_dict`):

| Free text | Used as |
|---|---|
| `HOUNSFIELD UNIT(S)`, `HOUNDSFIELD UNIT(S)` (misspelled) | `HU` |
| `10^-3MM^2/S` (MR apparent diffusion coefficient maps) | type `DCM 113041` Apparent Diffusion Coefficient, unit `um2/ms`: 10⁻³ mm²/s is the same unit as µm²/ms, so the pixel values need no conversion |

Other values, such as `NORMALIZED`, give no imaging metric.

**CT Image without a Rescale Type.** The CT Image module requires the Rescale Type only when it is not HU. `get_rescale_type_from_dicom()` therefore uses `HU` for a CT Image Storage instance that has a Rescale Intercept but no Rescale Type, when:

* its Image Type is `ORIGINAL`;
* it is not a `LOCALIZER`;
* it is not multi-energy (Multi-energy CT Acquisition is not `YES`).

These are the conditions under which DICOM fixes the output of the rescale to HU.

### UCUM units

The SPHN Unit code is a code of the SPHN UCUM release. Its identifier is the UCUM code with the special characters written out, e.g. `mm2/s` → `mm2pers`, `[hnsf'U]` → `sblhnsfapoUsbr`, `%` → `percent` (`encode_ucum_code_to_sphn_identifier()`).

The SPHN UCUM release is set in the configuration and loaded once at startup into `context.ucum` (`UCUMTerminology` in [ucum_terminology.py](../src/dicom2sphn/ucum_terminology.py)):

```toml
[SPHN.external_terminologies]
ucum_file_path = "C:\\...\\sphn-terminologies\\sphn_ucum_2026-1.ttl"
```

With the release, `convert_ucum_code_to_sphn_unit_code()` looks the unit up and tries equivalent spellings in this order:

1. the UCUM code itself, e.g. `um2/s`. `ppm`, as written in DICOM, is read as `[ppm]`;
2. with the liter as `L` or as `l`, which are the same unit in UCUM, e.g. `Bq/ml` → `Bq/mL`;
3. without annotations, which have no meaning for the unit in UCUM, e.g. `g/ml{SUVbw}` → `g/mL` and `{counts}/s` → `/s`.

A unit that is not in the release is not used and is logged as a warning. Examples with the 2026-1 release: `{counts}`, `{propcounts}`, the unitless `1` and `umol/min/ml`.

The setting is optional. Without it, a warning is logged at startup and the UCUM code is converted to its SPHN identifier without a check.

### Reset levels

| Fields | Reset by |
|---|---|
| `instance_level_*`, `shared_frame_*` and `sphn_imaging_metric_dict` | `reset_imaging_instance_level()`, for every instance |
| `perframe_frame_*` and `sphn_imaging_metric` | `reset_imaging_frame_level()`, before and after every frame |

### Functions

In [dicom_imaging_metric_reader.py](../src/dicom2sphn/dicom_imaging_metric_reader.py):

| Function | Purpose |
|---|---|
| `get_imaging_metric_from_real_world_value_mapping_sequence()` | The imaging metric of a Real World Value Mapping Sequence |
| `get_imaging_metric_from_real_world_value_mapping_item()` | The type code, unit and description of one item |
| `get_quantity_code_item_from_real_world_value_mapping_item()` | The quantity code of the Quantity Definition Sequence |
| `convert_quantity_code_item_to_imaging_metric_type_code()` | Converts and checks the quantity code |
| `get_pet_imaging_metric_from_dicom()` | The SUV or activity type code and the unit from the PET Units and SUV Type |
| `get_rescale_type_from_dicom()` | The Rescale Type, Modality LUT Type, or HU for a CT Image |
| `normalize_rescale_type()` | Upper case, single spaces, and free text to the DICOM defined term |
| `get_imaging_metric_from_rescale_type()` | The type code and unit of a Rescale Type |
| `convert_rescale_type_to_unit_code()` | The unit of a Rescale Type |
| `get_pixel_value_transformation_dataset_from_functional_group_item()` | The Pixel Value Transformation Sequence (0028,9145) item of a functional group item |
| `convert_ucum_code_to_sphn_unit_code()` | Converts and checks a UCUM unit |

In [dicom_frame_reader.py](../src/dicom2sphn/dicom_frame_reader.py): `create_sphn_imaging_metric_for_frame()`. In [sphn_schema_graph.py](../src/dicom2sphn/sphn_schema_graph.py): `get_imaging_metric_type_codes()`. In [ucum_terminology.py](../src/dicom2sphn/ucum_terminology.py): `UCUMTerminology`, `encode_ucum_code_to_sphn_identifier()` and `get_ucum_code_variants()`.


## Examples

| Instance | DICOM | SPHN ImagingMetric |
|---|---|---|
| CT Image, ORIGINAL/PRIMARY/AXIAL | Rescale Intercept -1024, no Rescale Type | type `DCM 110850` X-Ray Attenuation, unit `[hnsf'U]` |
| CT Image, LOCALIZER | Rescale Intercept, no Rescale Type | none |
| CT Image | Rescale Type `MGML` | unit `mg/mL` |
| CT Image | Rescale Type `HOUNDSFIELD UNIT` | type `DCM 110850` X-Ray Attenuation, unit `[hnsf'U]` |
| MR | Rescale Type `10^-3mm^2/s` | type `DCM 113041` Apparent Diffusion Coefficient, unit `um2/ms` |
| MR | Real World Value Mapping: quantity `DCM 113041` Apparent Diffusion Coefficient, unit `um2/s` | type `DCM 113041`, unit `um2/s` |
| MR | Real World Value Mapping: no quantity, LUT Explanation "ADC map", unit `mm2/s` | unit `mm2/s`, description "ADC map" |
| MR | Real World Value Mapping: quantity `DCM 113040` Lossy Compression (not an SPHN type code), unit `ms` | unit `ms`, description "Lossy Compression" |
| PET | Units `GML`, no SUV Type | type `DCM 126401` SUVbw, unit `g/mL` |
| PET | Units `BQML`, SUV Type `BW` | type `DCM 110821` Nuclear Medicine Tomographic Activity, unit `Bq/mL` (not an SUV image) |
| PET | Units `CNTS` | type `DCM 110821`, no unit (`{counts}` is not in the SPHN UCUM release) |
| PET | Units `CPS` | type `DCM 110821`, unit `/s` |
| Enhanced MR, 4 frames | Shared: ADC in `um2/s`, Rescale Type `US`; PerFrame frame 2: T1 in `ms` | frames 1, 3 and 4: one shared ImagingMetric ADC, `um2/s`; frame 2: T1, `ms` |
| Enhanced CT, 2 frames | Shared Rescale Type `HU`; PerFrame frame 2: Rescale Type `US` | frame 1: type `DCM 110850`, unit `[hnsf'U]`; frame 2: none |


## Design decisions

### The value set from the SPHN schema

The allowed type codes are read from the SPHN schema, which is loaded anyway, instead of being copied into a table. A new SPHN schema release with a changed value set is then used without a code change.

### One source for the whole metric

The type code, unit and description of a Real World Value Mapping item belong together. They are never combined with a unit from another source, such as the Rescale Type, which can describe a different value: e.g. `US` for the stored values, while the Real World Value Mapping gives an ADC in mm²/s.

### The Real World Value Mapping first

The Real World Value Mapping is the coded, most specific description of the pixel values, so it comes first. The PET Units and the Rescale Type are the older, uncoded descriptions.

### Type codes from the unit

Besides a coded quantity and the SUV Type, two units identify the quantity without doubt, and give a type code:

* Hounsfield Units (Rescale Type `HU`, also the implied HU of a CT Image) are a scale of the X-Ray attenuation: *X-Ray Attenuation* (`DCM 110850`).
* The PET activity Units (`BQML`, `CNTS`, `CPS`, `PROPCNTS`, `PROPCPS`): *Nuclear Medicine Tomographic Activity* (`DCM 110821`), which by its DCM definition includes PET.

Other units, such as `mg/mL` or `%`, can belong to several quantities and give no type code.

### The description only without a type code

The description is used only when there is no SPHN type code: the Code Meaning of a quantity that SPHN does not allow, or the LUT Explanation. When there is a type code, it already describes the metric.

### Equivalent UCUM spellings

DICOM writes the liter in lower case (`Bq/ml`, CID 84) and adds annotations (`g/ml{SUVbw}`, CID 85). The SPHN UCUM release has `Bq/mL` and `g/mL`. These are the same units in UCUM, so they are matched. Units that are only annotations, such as `{counts}`, are not mapped to another unit.


## Not implemented

* **The DCM terminology.** The DCM type codes are checked against the SPHN schema value set. A DCM code in that value set is a DCM concept, so the SPHN DCM release (`sphn_dcm_2025e_20251115-1.ttl`) is not needed.
* **Type codes from other coding systems.** SPHN also allows type codes of other coding systems (an SPHN Code). DICOM2SPHN uses only SNOMED CT and DCM codes; the meaning of other codes becomes the description.
* **More than one metric per frame.** SPHN allows one ImagingMetric per frame. Of several Real World Value Mapping items, only one is used.
