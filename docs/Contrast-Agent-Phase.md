# SPHN ContrastAgentContext and ContrastAgentPhase of the CT, MR and X-ray ImagingFrame

Since the SPHN schema 2027.1 (pre-release), the SPHN ComputedTomographyImagingFrame, MagneticResonanceImagingFrame and XRayImagingFrame have an optional `has_contrast_agent_context` (0:n) to an SPHN **ContrastAgentContext**. A context links the two properties that the frame had itself before (each 0:1 in the 2026.1 schema), so that it is clear to which administration event a phase refers:

* `has_contrast_agent_administration_event` (0:1): an SPHN ContrastAgentAdministrationEvent (see [Contrast-Agents.md](Contrast-Agents.md));
* `has_contrast_agent_phase` (0:1): an SPHN ContrastAgentPhase, "the time dependent whereabouts of the contrast agent in the body during which images were acquired", with two optional properties:
  * `has_timing_code` (0:1): an SPHN Code;
  * `has_localization` (0:1): an SPHN BodySite, whose code is a blood vessel structure.

A context has at least one of the two. The contexts are created in [dicom_contrast_agent_phase_reader.py](../src/dicom2sphn/dicom_contrast_agent_phase_reader.py) (`create_sphn_contrast_agent_context_list_for_frame`), called from [dicom_frame_reader.py](../src/dicom2sphn/dicom_frame_reader.py), and set on the frame in [dw_frame_processor.py](../src/dicom2sphn/dw_frame_processor.py). The phase mapping is `DataConverter.dicom_contrast_agent_phase_dict` in [data_converter.py](../src/dicom2sphn/data_converter.py). The class is [sphn_contrast_agent_context.py](../src/dicom2sphn/sphn_concepts/sphn_contrast_agent_context.py).

## DICOM source

**Contrast/Bolus Usage Sequence** `(0018,9341)` > **Contrast/Bolus Agent Phase** `(0018,9344)`, in the Contrast/Bolus Usage functional group macro ([C.7.6.16.2.12](https://dicom.nema.org/medical/dicom/current/output/chtml/part03/sect_C.7.6.16.2.html#sect_C.7.6.16.2.12)) of enhanced multi-frame instances (Enhanced CT, Enhanced MR, Enhanced XA/XRF, ...):

* Per-frame Functional Groups Sequence `(5200,9230)` > Contrast/Bolus Usage Sequence > Contrast/Bolus Agent Phase
* Shared Functional Groups Sequence `(5200,9229)` > Contrast/Bolus Usage Sequence > Contrast/Bolus Agent Phase

The Contrast/Bolus Usage Sequence has one item per contrast agent used for the frame, with its Contrast/Bolus Agent Number `(0018,9337)`: the number of the item in the Contrast/Bolus Agent Sequence `(0018,0012)` of the Enhanced Contrast/Bolus module, from which the SPHN ContrastAgentAdministrationEvent is made. The phase is a Code String with one value (VM 1), "the nominal phase of intravenous contrast administration", required (2C) for intravenous agents. The same DICOM attribute holds both the timing terms and the localization terms.

Legacy (single-frame) CT, MR and X-ray images have no such attribute: their frames get no contrast agent phase from DICOM (see the fallback below).

## The contexts of a frame

1. **Enhanced multi-frame, with a Contrast/Bolus Usage Sequence** (PerFrame, otherwise Shared): one context per item of the sequence, with
   * the SPHN ContrastAgentAdministrationEvent made from the item of the Contrast/Bolus Agent Sequence with the same Contrast/Bolus Agent Number, and
   * the phase of the item.

   An agent number without an event (e.g. no start datetime) gives a context with only the phase; an item without a phase a context with only the event. An agent of the instance that is not in the usage sequence of a frame is not linked to that frame.
2. **Otherwise** (legacy images, or no usage sequence): one context per SPHN ContrastAgentAdministrationEvent of the instance, without a phase. A legacy Contrast/Bolus module with several agents gives one event per agent (see [Contrast-Agents.md](Contrast-Agents.md)), and thus one context per agent.
3. **Guess:** when no phase is found in DICOM and the guess from the Series Description is on (see below), the guessed phase is added to every context, or to one context without an event when the instance has no event. For a legacy bolus with several agents, the phase is the same for all of them.
4. Equal contexts are added once. The events are the ones stored for the series: equal events of different instances are the same SPHN object, written once in the JSON and referenced by id from every context.

Example (Enhanced MR with two agents in the Shared usage sequence: agent 1 `DYNAMIC`, agent 2 without a phase): two contexts, (event of agent 1, Dynamic) and (event of agent 2, no phase).

## Mapping

SPHN allows only these codes (no subclasses):

| DICOM Defined Term | SPHN property | SNOMED CT code | Use case |
|---|---|---|---|
| `PRE_CONTRAST` | `has_timing_code` | 255235001 \| Pre-dose (qualifier value) \| | before the contrast agent administration |
| `POST_CONTRAST` | `has_timing_code` | 255566006 \| Post-dose (qualifier value) \| | "long" after the contrast administration |
| `IMMEDIATE` | `has_timing_code` | 88694003 \| Immediate (qualifier value) \| | right after the contrast administration, e.g. right after the injection |
| `DYNAMIC` | `has_timing_code` | 229027002 \| Dynamic (qualifier value) \| | during a dynamic scan (in time), with varying contrast levels |
| `STEADY_STATE` | `has_timing_code` | 409051000 \| Stabilized (qualifier value) \| | the contrast levels reached a steady state, e.g. after several small injections |
| `DELAYED` | `has_timing_code` | 788800008 \| Delayed onset (qualifier value) \| | washout phase |
| `ARTERIAL` | `has_localization` > BodySite `has_code` | 51114001 \| Arterial structure (body structure) \| | contrast arrived in the arteries |
| `CAPILLARY` | `has_localization` > BodySite `has_code` | 20982000 \| Structure of capillary blood vessel (body structure) \| | contrast arrived in the capillaries |
| `VENOUS` | `has_localization` > BodySite `has_code` | 29092000 \| Venous structure (body structure) \| | contrast arrived in the veins |
| `PORTAL_VENOUS` | `has_localization` > BodySite `has_code` | 32764006 \| Portal vein structure (body structure) \| | contrast arrived in the portal vein |

All ten codes were checked against the SPHN schema value sets and the SPHN SNOMED CT release (active concepts, same labels; the four localization codes are body structures).

## Rules

1. **Level:** the PerFrame Contrast/Bolus Usage Sequence, otherwise the Shared one (the same for all frames of the instance). A multi-phase acquisition in one instance (e.g. pre-contrast, arterial and portal venous frames) gives each frame its own phase.
2. **Items:** each item (agent) of the sequence has its own phase, in its own context. A timing term gives the timing code and a localization term the localization. The phase has one value (VM 1); if an item has more values with two different timing terms (or two different localization terms), the first one is used and a warning is logged.
3. The terms are compared after removing spaces and converting to upper case. An unknown term (the list is a set of Defined Terms, so it can be extended) is not used, with a warning.
4. An item without a phase is skipped; Contrast/Bolus Agent Administered `(0018,9342)` and Detected `(0018,9343)` are not checked, as the phase itself (e.g. `PRE_CONTRAST`) already says whether the contrast was given.
5. The localization BodySite has no laterality, and is **not** added to the body sites of the SPHN ImagingProcedure: it describes where the contrast agent is, not the examined body part.
6. The context is not a datetime and is often the same for many frames, so it is also set when `add_only_unique_sphn_imaging_frames` is true. Frames are compared with their contexts in any order.

## Fallback: guess from the Series Description (optional)

Legacy images have no Contrast/Bolus Agent Phase, but their Series Description `(0008,103E)` often names the phase (`ARTERIAL PHASE 2.0 B31f`, `P.Venous 3.0`, `AX LAVA PRE`, `C+ FAST SPGR`). With the setting

```toml
[data_processing]
guess_contrast_agent_phase_from_series_description = true
```

the phase is guessed from the Series Description when the frame has no phase from DICOM (a DICOM phase always wins), and added to the contexts of the frame as described above. Without the setting (or with `false`) no guess is made. The guess is `guess_contrast_agent_phase_terms_from_text` in [dicom_contrast_agent_phase_reader.py](../src/dicom2sphn/dicom_contrast_agent_phase_reader.py): it finds the DICOM Defined Terms with keyword patterns (`CONTRAST_AGENT_PHASE_KEYWORD_PATTERNS`), which are then mapped to SNOMED CT as above. The patterns match whole words (a space, `_`, `.`, `/`, `-` or `(` is a boundary), ignore case, and cover English, German, French, Italian and Polish terms and common abbreviations.

| Term | Keywords (examples) |
|---|---|
| `PRE_CONTRAST` | `PRE`, `PRE-CONTRAST`, `PRE-CONT`, `PREAXIAL`, `C-`, `NON-CONTRAST`, `UNENHANCED`, `WITHOUT`, `W/O`, `WO`, `NATIVE`/`nativ`, `ohne KM`, `sans injection`, `senza mdc`, `Przed kontrastem` |
| `POST_CONTRAST` | `POST`, `POST-CONTRAST`, `POSTAXIAL`, `+C`, `C+`, `I+`, `GAD`, `Gd`, `CE`, `ENHANCED`, `WITH CONTRAST`, `W/C`, `WITH` (alone), `KM`/`mit KM`, `avec injection`, `con mdc`, `po kontraście` |
| `IMMEDIATE` | `IMMEDIATE`, `sofort` |
| `DYNAMIC` | `DYNAMIC`, `DYN`, `DCE`, `DSC`, `PERFUSION`, `MULTIPHASE`, `TEST BOLUS` |
| `STEADY_STATE` | `STEADY STATE` (not *steady state free precession*), `EQUILIBRIUM`, `Gleichgewicht` |
| `DELAYED` | `DELAY`, `DELAYED`, `DELAYS`, `LATE` (not *late arterial*), `Spät(phase)`, `późne` (`MiednicaPOZNE`), `tardif`, `EXCRETION`/`EXCRETORY`/`EXCRETORA`, `UROGRAPHIC`, `WASHOUT`, `HEPATOBILIARY`, `HBP` |
| `ARTERIAL` | `ARTERIAL`, `ART`, `art.`, `arteriell(e)`, `artériel`, `arterioso`, `CTA` |
| `CAPILLARY` | `CAPILLARY`, `kapillär`, `capillaire`, `PARENCHYMAL`, `NEPHROGRAPHIC` |
| `VENOUS` | `VENOUS`, `VEN`, `venös`, `veineux`, `venoso`, `VENOGRAM`, `CTV`, `MRV` |
| `PORTAL_VENOUS` | `PORTAL`, `PORTAL VENOUS`, `PORTOVENOUS`, `P.Venous`, `portalvenös`, `PV`, `PVP` |

Rules of the guess:

1. **No guess** when the description contains `TOF` / `time of flight` (non-contrast angiography, e.g. `TOF PORTAL VEIN`), or `CTAC`, `FUSION`, `PET`, `attenuation`, `AC for PET` (the CT of a PET/CT, where e.g. `CT DELAY FUSION` is the delayed PET time point, not a contrast phase).
2. Words after `PRE` / `POST` that are not about contrast stop the match: `Pre Procedure`, `Post-op`, `Post therapy`, `PreMonitoring`, ... `C-` followed by a letter (`C-A-P`, chest-abdomen-pelvis) is not `C-`.
3. `PRE_CONTRAST` together with any other phase (e.g. a subtraction `SUB POST-PRE`, or `PRE ARTERIAL`) is ambiguous: no guess.
4. `POST_CONTRAST` gives way to a more specific timing: `DELAYED 3D T1 AXIAL C+` → `DELAYED`, `3D T1 CORONAL C+ DYNAMIC` → `DYNAMIC`.
5. `VENOUS` gives way to `PORTAL_VENOUS` (`Portal Venous 5.0`, `P.Venous`).
6. Two remaining timing terms (e.g. `DYNAMIC DELAYED`) or two localization terms (`ARTERIAL VENOUS`) are ambiguous: that part is not guessed.
7. A timing and a localization can both be guessed: `Body 5.0 VENOUS CE` → `POST_CONTRAST` + `VENOUS`.
8. Non-contrast descriptions (`NON-CONTRAST`, `WITHOUT`, `Unenhanced`) give `PRE_CONTRAST` (Pre-dose), as in DICOM. When no contrast agent was given in the whole study, this phase is removed again (see below).

Contrast agent names in the description (`OMNIPAQUE 300`, `100ml Ultravist`) are not used.

On the 546 distinct Series Descriptions of the CT and MR series in the 97 test patients, 144 give a phase (45 `POST_CONTRAST`, 32 `PRE_CONTRAST`, 20 `DYNAMIC`, 13 `DELAYED`, 13 `ARTERIAL`, 9 `VENOUS`, 8 `PORTAL_VENOUS`, 3 `POST_CONTRAST` + `VENOUS`, 1 `CAPILLARY`) and 9 are excluded (`CTAC`, `FUSION`, `PET`, `TOF`); none of the pitfalls above gives a phase.

## No contrast agent given in the study: no phase

A contrast agent phase only makes sense when a contrast agent was given. Whether one was given is only known after all series of the study were read (a pre-contrast series often comes before the series with the contrast agent), so this is checked after the last series of the study, like the SPHN Intent:

* For every frame, the study is marked as **contrast agent given** when
  1. the series has an SPHN ContrastAgentAdministrationEvent (from the DICOM Contrast/Bolus module, see [Contrast-Agents.md](Contrast-Agents.md)), or
  2. a context of the frame has a contrast agent phase other than only the timing `PRE_CONTRAST`, from DICOM or guessed from the Series Description (a localization, or a timing such as `POST_CONTRAST`, `DYNAMIC` or `DELAYED`, says that the contrast agent was there).
* After the last series, if the study is not marked, the phase is removed from the contexts of **all frames** of the SPHN ImagingProcedure (`remove_sphn_contrast_agent_phases_if_no_contrast_agent_given`, called in [dw_study_processor.py](../src/dicom2sphn/dw_study_processor.py)). A context that is then empty is removed. In practice these are studies whose only phase is `PRE_CONTRAST`, e.g. a CT with the Series Description `NON-CONTRAST` or `PRE`, and no administration event, so the frames have no context left.
* When only unique frames (`add_only_unique_sphn_imaging_frames`) or series (`add_only_unique_sphn_imaging_series`) are added, the frames (series) that became equal by removing the phase are merged.

The second rule is needed because many legacy images have empty Contrast/Bolus tags although a contrast agent was given: in the output of the 97 test patients, 24 CT/MR studies have no SPHN ContrastAgentAdministrationEvent but Series Descriptions such as `ARTERIAL PHASE`, `P.Venous` or `Dynamic-3dfgre` (contrast-enhanced breast MR). With the first rule alone, their phases would be removed. One study (`CT ABD PANCRERAS`) has only a `PRE_CONTRAST` guess and no contrast event: its phases are removed.

## Test data

Of the 96,523 instances of the 97 test patients, only 3 Enhanced CT instances (one patient) can have a Contrast/Bolus Usage Sequence; all others are legacy images (including the one XA instance, an X-Ray Angiographic Image, not an Enhanced XA Image). The DICOM phase was therefore tested with synthetic instances; the Series Description guess was checked on the real descriptions and with synthetic tests.

## Not implemented

* **Contrast/Bolus Start Time:** the phase is not derived from the time between the contrast injection and the acquisition.
* **Contrast agent names** in the Series Description are not used as a sign of `POST_CONTRAST`.
* **Contrast/Bolus Agent Administered** `(0018,9342)` **and Detected** `(0018,9343)` of the usage items are not used: an agent that was not (yet) administered is still linked to the frame, its phase (e.g. `PRE_CONTRAST`) says when the frame was acquired.
