# Body Site

The body site describes which part of the body is imaged, e.g. the *chest*, the *abdomen and pelvis*, the *left knee* or the *right lung*.

This document describes how DICOM2SPHN extracts the SPHN BodySite, with its laterality, from the DICOM metadata, and the design decisions that were made.


## SPHN BodySite

The SPHN schema (release 2026.1) has the SPHN BodySite concept. In imaging it is linked through *has body site* (cardinality 0:n) from:

| SPHN concept | Has body site |
|---|---|
| SPHN Computed Tomography Imaging Frame | yes |
| SPHN Magnetic Resonance Imaging Frame | yes |
| SPHN Positron Emission Tomography Imaging Frame | yes |
| SPHN X-Ray Imaging Frame | yes |
| SPHN Imaging Frame (general) | yes |
| SPHN Imaging Procedure | yes: all body sites of the frames of the imaging study |

An SPHN BodySite has:

* **one code** (*has code*, cardinality 1:1): a descendant of SNOMED CT `123037004 | Body structure |`;
* **an optional laterality** (*has laterality*, cardinality 0:1): an SPHN Laterality, with one of the SNOMED CT codes that SPHN allows:

| SPHN Laterality code | Meaning |
|---|---|
| `7771000` | Left |
| `24028007` | Right |
| `51440002` | Right and left |
| `66459002` | Unilateral |

The pydantic models are `SPHNBodySite` in [sphn_body_site.py](../src/dicom2sphn/sphn_concepts/sphn_body_site.py) and `SPHNLaterality` in [sphn_laterality.py](../src/dicom2sphn/sphn_concepts/sphn_laterality.py). In the JSON output a body site is written inline in every concept that refers to it, with the same id.


## DICOM sources

### Body structure

| Attribute | Tag | Instance level | Shared / PerFrame functional groups |
|---|---|---|---|
| Body Part Examined | (0018,0015) | yes (General Series module) | – |
| Anatomic Region Sequence | (0008,2218) | yes | Frame Anatomy Sequence (0020,9071) |
| &nbsp;&nbsp;&nbsp;&nbsp;> Anatomic Region Modifier Sequence | (0008,2220) | nested in an Anatomic Region Sequence item | nested |
| Primary Anatomic Structure Sequence | (0008,2228) | yes | Frame Anatomy Sequence (0020,9071) |
| &nbsp;&nbsp;&nbsp;&nbsp;> Primary Anatomic Structure Modifier Sequence | (0008,2230) | nested in a Primary Anatomic Structure Sequence item | nested |

* The **Body Part Examined** is a Code String with a DICOM defined term, e.g. `CHEST`, `ABDOMENPELVIS` or `CSPINE`. DICOM lists the defined terms and their SNOMED CT codes in [PS3.16 Annex L](https://dicom.nema.org/medical/dicom/current/output/chtml/part16/chapter_L.html).
* The **Anatomic Region Sequence** is the coded region, e.g. SNOMED CT `43799004` Chest (DICOM [CID 4 Anatomic Region](https://dicom.nema.org/medical/dicom/current/output/chtml/part16/sect_CID_4.html) and others).
* The **Primary Anatomic Structure Sequence** codes the structures of interest within the region, e.g. `39607008` Lung.
* In **enhanced multi-frame** instances (e.g. Enhanced CT, Enhanced MR, Enhanced XA), the anatomy is in the Frame Anatomy macro: the Frame Anatomy Sequence in the item of the SharedFunctionalGroupsSequence (5200,9229), when it is the same for all frames, or in the frame's item of the PerFrameFunctionalGroupsSequence (5200,9230).

### Laterality

| Attribute | Tag | Where | Values |
|---|---|---|---|
| Laterality modifier | in (0008,2220) or (0008,2230) | the modifier sequence of one region or structure | codes of DICOM [CID 244 Laterality](https://dicom.nema.org/medical/dicom/current/output/chtml/part16/sect_CID_244.html) |
| Frame Laterality | (0020,9072) | Frame Anatomy Sequence (Shared / PerFrame) | `L`, `R`, `U` (unpaired), `B` (both) |
| Image Laterality | (0020,0062) | Instance level (e.g. DX, MG, IO) | `L`, `R`, `U`, `B` |
| Laterality | (0020,0060) | Instance level (General Series module) | `L`, `R` |


## How the body sites are determined

### At the instance level

In `get_instance_metadata_from_dicom()` ([dicom_instance_reader.py](../src/dicom2sphn/dicom_instance_reader.py)), once per instance, the values are stored as codes in the `DataStore` ([data_store.py](../src/dicom2sphn/data_store.py)):

| Field | From |
|---|---|
| `instance_level_body_part_examined_code` | Body Part Examined, mapped with `DataConverter.dicom_body_part_examined_terms_dict` |
| `instance_level_anatomic_region_list` | Anatomic Region Sequence: a list of (body structure code, laterality code or `None`) pairs |
| `instance_level_primary_anatomic_structure_list` | Primary Anatomic Structure Sequence: idem |
| `instance_level_laterality` | Image Laterality, or else Laterality: `L`, `R`, `B` or `U` |

### In the functional groups

In `get_frame_metadata_from_dicom()` ([dicom_frame_reader.py](../src/dicom2sphn/dicom_frame_reader.py)), the Frame Anatomy Sequence is read from the Shared functional groups once per instance, and from the PerFrame functional groups for every frame (`get_frame_anatomy_from_dicom()`), into the `shared_frame_` and `perframe_frame_` `anatomic_region_list`, `primary_anatomic_structure_list` and `laterality` fields.

### Per frame

`create_sphn_body_site_list_for_frame()` ([dicom_body_site_reader.py](../src/dicom2sphn/dicom_body_site_reader.py)) creates the SPHN BodySites of every frame:

1. **Anatomic regions:** the Anatomic Region Sequence codes from the **PerFrame** Frame Anatomy, else the **Shared** Frame Anatomy, else the **instance level**. When no anatomic region is coded at all, the **Body Part Examined** code is used.
2. **Primary anatomic structures:** the Primary Anatomic Structure Sequence codes from the PerFrame, Shared or instance level, in the same order. They are added to the anatomic regions.
3. **Laterality**, for every region and structure:
   * the laterality modifier of the region or structure itself, when it has one;
   * else the laterality of the image: the **PerFrame** Frame Laterality, else the **Shared** Frame Laterality, else the **instance level** Image Laterality or Laterality, mapped with `DataConverter.dicom_laterality_dict`: `L` Left, `R` Right, `B` Right and left. `U` (unpaired) gives no laterality.
4. **Once per code and laterality:** a body site with the same code and laterality is used only once per frame (e.g. the same code in the region and the structure sequence).
5. **Shared with the imaging study:** `DataStore.get_procedure_level_sphn_body_site()` returns the SPHN BodySite of the imaging study with the same code and laterality if there is one, so that all frames and the SPHN ImagingProcedure refer to the same object. A new body site is added to the study level list `sphn_body_site_list_procedure` and to *has body site* of the SPHN ImagingProcedure.
6. **Link:** the list is stored in `DataStore.sphn_body_site_list_frame` and set as *has body site* of the SPHN ImagingFrame ([dw_frame_processor.py](../src/dicom2sphn/dw_frame_processor.py)).

### Converting the codes

`convert_anatomy_code_item_to_code()` converts an Anatomic Region or Primary Anatomic Structure Sequence item:

| Coding scheme designator | Conversion |
|---|---|
| `SCT` (SNOMED CT) | used as is |
| `SRT` (SNOMED-RT, older DICOM data), or the retired `SNM3` | converted to SNOMED CT with `DataConverter.snomed_rt_to_snomed_ct_dict`, e.g. `T-D3000` → `51185008` |
| anything else | not used, logged as a warning |

The description of the code is the DICOM Code Meaning, e.g. `| Chest |`.

`DataConverter.snomed_rt_to_snomed_ct_dict` is the official DICOM mapping of about 8000 SNOMED-RT identifiers to SNOMED CT, included in pydicom (`pydicom.sr._snomed_dict`). It is a private pydicom module: when it is not available, the mapping is empty and SNOMED-RT codes are not converted.

`get_laterality_code_from_modifier_sequence()` takes the first laterality code of the modifier sequence of an item (`DataConverter.dicom_laterality_modifier_code_dict`, SNOMED CT and SNOMED-RT). Other modifiers, e.g. *Upper* or *Medial*, are not a laterality and are not used.

### Checking the codes against SNOMED CT

SPHN requires a descendant of SNOMED CT `123037004 | Body structure |` as the code of a BodySite. Most DICOM anatomy codes are body structures, but not all: DICOM CID 4 *Anatomic Region*, for example, also has findings (congenital heart defects), a physical object (*Phantom*) and a qualifier (*Intra-articular*).

Every body site code is therefore checked against the SNOMED CT release of SPHN by `is_valid_sphn_body_site_code()` ([dicom_body_site_reader.py](../src/dicom2sphn/dicom_body_site_reader.py)). This happens when the code is read: in `convert_body_part_examined_term_to_code()` and in `convert_anatomy_code_item_to_code()`. A code is used only when it:

* is a concept of the SNOMED CT release. The SPHN release contains only active concepts, so this also rejects inactive and unknown codes;
* is a descendant of `123037004 | Body structure |`, following the named parents (`rdfs:subClassOf`). `123037004` itself is not accepted.

A code that fails is skipped and logged as a warning, with its SNOMED CT label (e.g. `Phantom (physical object)`). A rejected Anatomic Region code therefore lets the Body Part Examined be used, just like a non-SNOMED code.

The SNOMED CT file is set in the configuration, and loaded once at startup into `context.snomed_ct`:

```toml
[SPHN.external_terminologies]
snomed-ct-CH_file_path = "C:\\...\\sphn-terminologies\\snomed-ct-CH-20251207.ttl"
```

The setting is optional. Without it, a warning is logged at startup and the codes are not checked.

The SPHN SNOMED CT release is a Turtle file of about 600 MB. Parsing it into an rdflib graph, like the SPHN schema, would take many minutes and several GB of memory at every start. `SNOMEDCTTerminology` ([snomed_ct_terminology.py](../src/dicom2sphn/snomed_ct_terminology.py)) therefore reads the file line by line. It keeps only the label and the named parents of each concept, and skips the anonymous class expressions. This takes a few seconds and about 200 MB of memory. It offers `has_concept()`, `get_label()`, `is_descendant_of()` (with a cache) and `is_body_structure()`.

With the 20251207 release, 310 of the 313 DICOM Body Part Examined terms map to a body structure. The other three are skipped (see below).

### Body Part Examined terms without a body site

Three DICOM defined terms of Body Part Examined have a SNOMED CT code that is not a body structure, and there is no body structure that fits:

| Term | DICOM code | SNOMED CT hierarchy |
|---|---|---|
| `AMNIOTICFLUID` | `77012006` Amniotic fluid | substance |
| `GESTSAC` | `300571009` Gestational sac | finding |
| `PHANTOM` | `706342009` Phantom | physical object |

These terms give no body site, with or without the SNOMED CT check. They are listed in `DataConverter.dicom_body_part_examined_terms_without_body_site_normalized_key`, are not in `dicom_body_part_examined_terms_dict`, and are logged at the info level rather than as unknown terms.

### Body Part Examined lookup

The Body Part Examined defined terms are written as one word (`ABDOMENPELVIS`), but values in practice often contain spaces or underscores (`ABDOMEN PELVIS`, `CHEST_ABDOMEN`), or hyphens and lower case in non-conforming data (`C-SPINE`, `whole body`). `normalize_dicom_term()` makes the term lower case and removes spaces, underscores and hyphens, for the table keys and for the DICOM value, and the lookup uses `DataConverter.dicom_body_part_examined_terms_dict_normalized_key`. The table keys contain no separators, so this cannot create a wrong match. The same normalization is used for the Image Type and Frame Type (see [Image-and-Frame-Type.md](Image-and-Frame-Type.md)).

### Reset levels

| Fields | Reset by |
|---|---|
| `sphn_body_site_list_procedure` | `reset_imaging_study_level()`, for every study |
| `instance_level_*` and `shared_frame_*` | `reset_imaging_instance_level()`, for every instance |
| `perframe_frame_*` and `sphn_body_site_list_frame` | `reset_imaging_frame_level()`, before and after every frame |

### Functions

The functions are in [dicom_body_site_reader.py](../src/dicom2sphn/dicom_body_site_reader.py). They are called by `get_instance_metadata_from_dicom()` ([dicom_instance_reader.py](../src/dicom2sphn/dicom_instance_reader.py)) and `get_frame_metadata_from_dicom()` ([dicom_frame_reader.py](../src/dicom2sphn/dicom_frame_reader.py)).

Instance level:

| Function | Purpose |
|---|---|
| `get_body_part_examined_from_dicom()` | Reads the Body Part Examined (0018,0015) |
| `convert_body_part_examined_term_to_code()` | Maps the Body Part Examined term to its SNOMED CT code |
| `get_anatomy_code_list_from_dicom()` | Reads an Anatomic Region or Primary Anatomic Structure Sequence into (code, laterality code) pairs |
| `convert_anatomy_code_item_to_code()` | Converts one item to a SNOMED CT code (SNOMED-RT converted) |
| `is_valid_sphn_body_site_code()` | Checks that a code is an active SNOMED CT body structure (when SNOMED CT is configured) |
| `get_laterality_code_from_modifier_sequence()` | The laterality modifier of one item |
| `get_laterality_from_dicom()` | Reads the Laterality, Image Laterality or Frame Laterality |

Per frame:

| Function | Purpose |
|---|---|
| `get_frame_anatomy_dataset_from_functional_group_item()` | The Frame Anatomy Sequence (0020,9071) item of a functional group item |
| `get_frame_anatomy_from_dicom()` | Reads the regions, structures and Frame Laterality of a Frame Anatomy Sequence item |
| `select_first_available_value()` | The PerFrame → Shared → instance level fallback ([value_selection.py](../src/dicom2sphn/value_selection.py)) |
| `create_sphn_body_site_list_for_frame()` | Selects the codes and laterality and creates the SPHN BodySites of a frame |

In [snomed_ct_terminology.py](../src/dicom2sphn/snomed_ct_terminology.py): the `SNOMEDCTTerminology` class, loaded at startup by `import_config_settings()` ([import_config_settings.py](../src/dicom2sphn/import_config_settings.py)).

In [data_store.py](../src/dicom2sphn/data_store.py): `get_procedure_level_sphn_body_site()`, which shares the body sites with the imaging study and the SPHN ImagingProcedure.

The mapping tables are in [data_converter.py](../src/dicom2sphn/data_converter.py): `dicom_body_part_examined_terms_dict` (and its normalized version), `snomed_rt_to_snomed_ct_dict`, `dicom_laterality_dict`, `dicom_laterality_modifier_code_dict` and the `laterality_*_code` constants.


## Examples

| Instance | DICOM | SPHN BodySite(s) of its frames |
|---|---|---|
| CT | Body Part Examined `CHEST` | `43799004` Chest |
| DX | Body Part Examined `HAND`, Image Laterality `L` | `85562004` Hand, Left |
| MG | Body Part Examined `BREAST`, Anatomic Region `76752008` Breast, Image Laterality `R` | `76752008` Breast, Right (the coded region is used, not the Body Part Examined) |
| CR | Anatomic Region `SRT T-D3000` Chest with modifier `SRT G-A101` Left, Laterality `R` | `51185008` Chest, Left (SNOMED-RT converted; the modifier of the region comes first) |
| CT | Anatomic Region `43799004` Chest; Primary Anatomic Structures `39607008` Lung with modifier Right, and `43799004` | `43799004` Chest; `39607008` Lung, Right (the second `43799004` is used only once) |
| DX | Body Part Examined `CHEST`, Image Laterality `U`, Laterality `R` | `43799004` Chest, without laterality (unpaired) |
| CT | Body Part Examined `ABDOMEN`, Anatomic Region with a local (non-SNOMED) code | `818981001` Abdomen (the Body Part Examined is used) |
| CT | Body Part Examined `ABDOMEN`, Anatomic Region `706342009` Phantom | `818981001` Abdomen (Phantom is not a body structure; the Body Part Examined is used) |
| US | Body Part Examined `GESTSAC` | none |

An Enhanced MR instance with three frames, an instance level Anatomic Region `818981001` Abdomen and Image Laterality `R`:

| Frame | Frame Anatomy Sequence | SPHN BodySite(s) |
|---|---|---|
| 1 | Shared: `43799004` Chest, Frame Laterality `U` | `43799004` Chest |
| 2 | PerFrame: `72696002` Knee, Frame Laterality `L` | `72696002` Knee, Left |
| 3 | PerFrame: structure `39607008` Lung, Frame Laterality `B` (region from Shared) | `43799004` Chest, Right and left; `39607008` Lung, Right and left |

The SPHN ImagingProcedure of the study gets every distinct body site of these frames once.


## Design decisions

### Codes per level, SPHN objects per frame

As for the other frame properties, the DICOM values are stored as codes per level (instance level, Shared, PerFrame), and the SPHN BodySites are created per frame. An enhanced instance can have a different anatomy per frame.

### The coded anatomic region before the Body Part Examined

The Anatomic Region Sequence is the coded, more precise description of the region, and the Body Part Examined is only used when no region is coded (or none of its codes can be converted). Both describe the same region, so using both would mostly give duplicates, or two codes for one region.

### Primary anatomic structures are added

The Primary Anatomic Structures are the structures of interest within the region (e.g. the lung within the chest). They are a different level of detail, and are added to the region.

### The laterality of the code first

A laterality modifier belongs to one region or structure, and is the most specific. The Frame, Image and series Laterality describe the whole image and are used for the regions and structures without their own laterality.

### Unpaired stops the fallback

An Image or Frame Laterality `U` says that the body part is unpaired. It is kept as `U` (not as "no value"), so that the body site does not get the laterality of a less specific level (e.g. the series Laterality), and it gives no SPHN Laterality. `Unilateral` (`66459002`) is only used when DICOM codes it explicitly.

### One body site object per code, laterality and study

Within a study, body sites with the same code and laterality are the same SPHN BodySite object, with the same id, used by all frames and by the SPHN ImagingProcedure. They are compared by the code identifiers, not by the code names: the same code can have different Code Meanings in different DICOM sources.

### The ImagingProcedure is filled while the frames are processed

The SPHN ImagingProcedure is created at the first instance of the study, before the body sites of the frames are known. Each new body site of the study is therefore added to the ImagingProcedure when it is first used by a frame. The ImagingProcedure gets exactly the body sites of its frames.

### SNOMED codes only

SPHN requires SNOMED CT codes. SNOMED-RT codes are converted with the official DICOM mapping; codes of other coding schemes (e.g. local codes) are skipped and logged, never passed on.

### No body site rather than a wrong one

A code that is not a body structure (e.g. a finding or a substance) is not replaced by a related body structure: such a choice would be a guess. The body site is left out, so the output stays valid against the SPHN schema.

### A light SNOMED CT index, not an RDF graph

Only the hierarchy and the labels are needed, so the SNOMED CT release is read into dictionaries instead of an rdflib graph. Startup stays fast, and the check is a simple walk up the parents.


## Not implemented

* **Laterality from the code itself.** Some SNOMED CT codes include the side (e.g. *Structure of left breast*). The laterality is then not added as an SPHN Laterality, only when DICOM gives it separately.
* **The contrast agent localization** (*has localization* of the SPHN ContrastAgentPhase) is not filled from these attributes, but from the DICOM Contrast/Bolus Agent Phase (see [Contrast-Agent-Phase.md](Contrast-Agent-Phase.md)); it is not added to the body sites of the SPHN ImagingProcedure.
