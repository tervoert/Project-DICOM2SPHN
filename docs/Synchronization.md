# SPHN Synchronization of the CT, MR, PET and X-ray ImagingFrame

The SPHN ComputedTomographyImagingFrame, MagneticResonanceImagingFrame, PositronEmissionTomographyImagingFrame and XRayImagingFrame have `has_synchronization` to an SPHN Synchronization, "the temporal alignment of the concept with another process". The SPHN schema gives no maximum cardinality, so a frame can have more than one: DICOM2SPHN uses a list (`has_synchronization_list`, 0:n), so that e.g. a cardiac-gated MR acquired in breath hold has both.

Two subclasses are used:

* **SPHN CardiacSynchronization**: cardiac synchronization was applied for the frame;
* **SPHN RespiratorySynchronization**: respiratory synchronization was applied for the frame.

Both have an optional `has_method` and `has_signal_source` (0:1), members of the value sets of the subclass. The class itself says which synchronization was applied, so a synchronization without method and signal source is still meaningful (e.g. from the legacy Scan Options `RG`). The generic SPHN Synchronization is not used.

The synchronization is read once per instance (the same for all its frames) in [dicom_synchronization_reader.py](../src/dicom2sphn/dicom_synchronization_reader.py), called from [dicom_instance_reader.py](../src/dicom2sphn/dicom_instance_reader.py), and set on the frames in [dw_frame_processor.py](../src/dicom2sphn/dw_frame_processor.py). The mappings are in [data_converter.py](../src/dicom2sphn/data_converter.py).

## SPHN value sets

| Class | `has_method` | `has_signal_source` |
|---|---|---|
| CardiacSynchronization | Paced, Prospective, Realtime, Retrospective | Electrocardiogram, MagneticResonance, PeripheralPulse, Vectorcardiogram |
| RespiratorySynchronization | BreathHold, Correction, Gating, PhaseOrdering, PhaseRescanning, Realtime, Retrospective, Tracking | Belt, CarbonDioxideSensor, Electrocardiogram, MagneticResonancePhase, NasalProbe, Navigator |

## Cardiac synchronization

1. **Enhanced images** (Enhanced MR, CT, PET, XA, ...): the [Cardiac Synchronization module](https://dicom.nema.org/medical/dicom/current/output/chtml/part03/sect_C.7.6.18.html#sect_C.7.6.18.1). Any Cardiac Synchronization Technique `(0018,9037)` other than `NONE` means cardiac synchronization.

   | Cardiac Synchronization Technique `(0018,9037)` | `has_method` |
   |---|---|
   | `NONE` | no CardiacSynchronization |
   | `REALTIME` (acquisition shorter than the cardiac cycle, no gating) | Realtime |
   | `PROSPECTIVE` (gating window, data accepted during the acquisition) | Prospective |
   | `RETROSPECTIVE` (gating window, data accepted after the acquisition) | Retrospective |
   | `PACED` (constant RR interval, e.g. pacemaker) | Paced |

   | Cardiac Signal Source `(0018,9085)` | `has_signal_source` |
   |---|---|
   | `ECG` | Electrocardiogram |
   | `VCG` | Vectorcardiogram |
   | `PP` | PeripheralPulse |
   | `MR` (M-mode or cardiac navigator) | MagneticResonance |

2. **Legacy images**, only when the Cardiac Synchronization Technique is not present:
   * Scan Options `(0018,0022)` (MR and CT Image modules, VM 1-n) contains `CG` (cardiac gating): a CardiacSynchronization without method and signal source; `PPG` (peripheral pulse gating): signal source PeripheralPulse.
   * Trigger Source or Type `(0018,1061)` (PET Multi-gated Acquisition module) `EKG`: signal source Electrocardiogram.
   * If these give different signal sources, the first one (Scan Options) is used, with a warning.

## Respiratory synchronization

1. **Enhanced images**: the [Respiratory Synchronization module](https://dicom.nema.org/medical/dicom/current/output/chtml/part03/sect_C.7.6.18.2.html). Any Respiratory Motion Compensation Technique `(0018,9170)` other than `NONE` means respiratory synchronization.

   | Respiratory Motion Compensation Technique `(0018,9170)` | `has_method` |
   |---|---|
   | `NONE` | no RespiratorySynchronization |
   | `BREATH_HOLD` | BreathHold |
   | `REALTIME` (acquisition shorter than the respiratory cycle) | Realtime |
   | `GATING` (prospective gating) | Gating |
   | `TRACKING` (prospective through-plane or in-plane motion tracking) | Tracking |
   | `PHASE_ORDERING` (prospective phase ordering) | PhaseOrdering |
   | `PHASE_RESCANNING` (prospective real-time averaging, diminishing variance, motion adaptive gating) | PhaseRescanning |
   | `RETROSPECTIVE` (retrospective gating) | Retrospective |
   | `CORRECTION` (retrospective image correction) | Correction |

   | Respiratory Signal Source `(0018,9171)` | `has_signal_source` |
   |---|---|
   | `NONE` | — |
   | `BELT` (devices that detect or track the expansion of the chest) | Belt |
   | `NASAL_PROBE` | NasalProbe |
   | `CO2_SENSOR` | CarbonDioxideSensor |
   | `NAVIGATOR` (MR navigator and organ edge detection) | Navigator |
   | `MR_PHASE` (phase of the center k-space line) | MagneticResonancePhase |
   | `ECG` (baseline demodulation of the ECG) | Electrocardiogram |

2. **Legacy images**, only when the Respiratory Motion Compensation Technique is not present: Scan Options `(0018,0022)` contains `RG` (respiratory gating), or the GE vendor-specific `RTR_GEMS` (respiratory triggering): a RespiratorySynchronization without method and signal source. `RG` is not mapped to the method Gating, because in DICOM `GATING` means *prospective* gating, while `RG` does not say whether the gating was prospective or retrospective.

## Guess from the Series Description or Protocol Name

Most images are legacy images, whose DICOM tags rarely say anything about synchronization: the Scan Options have no value for a breath hold at all. As an optional fallback, the synchronization can be guessed from the Series Description `(0008,103E)`, e.g. `t1_vibe_fs_cor_p3_bh`, `AX FGRE IN-PHASE BH` or `COR HASTE NAV`, or else from the Protocol Name `(0018,1030)`. Set in the `[data_processing]` section of the configuration (default: false):

```toml
guess_synchronization_from_text = true
```

A kind (cardiac, respiratory) is only guessed when DICOM does not give it: not when DICOM has a synchronization of that kind (e.g. Scan Options `RG` or `RTR_GEMS`), and not when the (enhanced) Synchronization Technique of that kind is present, also when it is `NONE` (DICOM says no synchronization). The guess is made in `guess_synchronization_values_from_text` in [dicom_synchronization_reader.py](../src/dicom2sphn/dicom_synchronization_reader.py), case-insensitive, on whole words (an underscore is a word boundary, so `_bh_` matches).

The Protocol Name is only used when the Series Description does not mention any synchronization: no keyword and no negation. E.g. the CT series `CHEST-.5`, `AXIAL MODE` and `SCOUT` of the protocol `5.12 LUNG BIOPSY -SUPINE WITH BREATH HOLD` get BreathHold, but `3-PLANE NON BH` gets nothing, whatever its Protocol Name says.

| Keyword | Guess |
|---|---|
| `BH`, `MBH` (multiple breath-hold), `BREATH HOLD`, `BREATHHOLD`, `ATEMANHALT`, `APNEA`, `APNOE`, `APNÉE` | RespiratorySynchronization, method BreathHold |
| `NAV`, `NAVIGATOR`, `NAVIGATED` | RespiratorySynchronization, signal source Navigator |
| `RESP TRIG`, `RESP GATED`, `RESPIRATORY TRIGGERED`, `ATEMGETRIGGERT`, ... | RespiratorySynchronization (no method: triggering or gating does not say prospective or retrospective) |
| `ECG` / `EKG` with `GATED`, `GATING`, `TRIG`, `TRIGGERED`, `GETRIGGERT` (before or after) | CardiacSynchronization, signal source Electrocardiogram |
| `BESTDIAST`, `BESTSYST` (Siemens CT cardiac reconstruction phase, e.g. `BestDiast 70 %`; also `BEST DIASTOLE`) | CardiacSynchronization, signal source Electrocardiogram (only ECG-gated scans have it) |

Rules:

* The respiratory keywords are combined: `AXIAL STIR MBH NAV` gives method BreathHold with signal source Navigator.
* A negated breath hold (`NON BH`, `NO BH`, `W/O BREATH HOLD`, `OHNE ATEMANHALT`) or free breathing (`FB`, `FREE BREATHING`, `FREIATMUNG`) gives no breath hold. It does not block a navigator or trigger: `T2 free breathing NAV` gives signal source Navigator.
* Not used on purpose:
  * `RT`: in the test data it means *right* (breast MRI, e.g. `RT SAG FSE T1`) as well as respiratory triggering (GE, `COR SS FSE RT`, which already has the Scan Options `RTR_GEMS`); it can also mean radiotherapy or real-time.
  * `CINE`: usually cardiac gated, but real-time cine exists, and the signal source is unknown.
  * `GATED`, `TRIGGERED` or `ECG` alone: cardiac or respiratory, or an ECG lead.
  * `4D`, `PACE` and other vendor sequence names.
* The guess is logged at DEBUG level, with the keywords found.

In the 584 Series Descriptions of the test data, 30 give a guess: 27 BreathHold, 1 BreathHold with Navigator, 1 Navigator and 1 respiratory trigger (`3dfrfse resp trig`); 2 are blocked by `NON BH`. The Protocol Name adds 7 series in the 934 series of the scan (6 CT series of the lung biopsy protocol above and an MR `Summary Series`). No cardiac keyword is found in the test data, so the cardiac guess is only tested with synthetic Series Descriptions.

## Rules

* Only the Defined Terms above are used. An unknown technique still gives the synchronization (the technique is not `NONE`), without a method, and a warning; an unknown signal source gives no signal source, with a warning.
* Known vendor-specific signal sources without an SPHN value set member give no signal source, without a warning: `RESP_MONITOR` (Canon CT respiratory monitoring, Respiratory Signal Source).
* Of the Scan Options, only `CG`, `PPG`, `RG` and `RTR_GEMS` are used; the other values (e.g. `FS`, `SP`, `PFP`, vendor values such as `SAT_GEMS`, or CT values such as `HELICAL MODE`) are ignored.
* Values are compared in upper case, without spaces around them.
* Private (vendor-specific) tags are not used.

## Vendor-specific codes (not used yet)

Candidates for later, when the target DICOM server shows which vendors and software versions are really present. Collected on 2026-12-13. ✔ = found in the vendor's DICOM Conformance Statement (DCS, see the sources in [dicom_vendors_scanners_tag_mappings.md](dicom_vendors_scanners_tag_mappings.md)); ⚠ = from general knowledge, not verified. Check every value against real headers before mapping it.

### Scan Options `(0018,0022)`

| Vendor | Values | Meaning | Status |
|---|---|---|---|
| GE MR | `RTR_GEMS` | Respiratory triggering (already used, see above) | ✔ in test data |
| GE MR | other `*_GEMS` values (`FAST_GEMS`, `EDR_GEMS`, `SEQ_GEMS`, `TRF_GEMS`, `SAT_GEMS`, ...) | Not synchronization; ignore. No other GE gating value is known. | ⚠ |
| Canon MR (Vantage Galan) | `RCG`, `RPG` (besides `RG`, `CG`, `PPG`) | Probably respiratory + cardiac gating and respiratory + peripheral pulse gating. Trigger Time `(0018,1060)` is filled when any of the gating options is present. | ✔ values, ⚠ meaning |
| Philips CT 5300 | `AXIAL`, `SURVIEW`, `HELICAL` | No gating information | ✔ |
| Philips MR R12.1, Fujifilm MR | VNAP (may be empty) | Not reliable | ✔ |

If `RCG` and `RPG` are confirmed, they could map to both a CardiacSynchronization (`RPG`: signal source PeripheralPulse) and a RespiratorySynchronization, like `CG` + `RG`.

### Private tags

| Vendor | Tag | Name / meaning | Status |
|---|---|---|---|
| Philips MR (R5.7, R12.1) | `(2001,1010)` CS | Cardiac Sync. The values are not listed in the DCS. | ✔ tag, ⚠ values |
| Philips MR | `(2001,100C)`, `(2001,100E)`, `(2001,100F)` | Arrhythmia Rejection, Cardiac Cycled, Cardiac Gate Width | ✔ |
| Canon CT | `(7005,xx03)` | Cardiac R-R Mean Time | ✔ |
| Canon CT | `(7005,xx04)`, `(7005,xx05)` | Cardiac Reconstruction Gating Phase in percent and in ms | ✔ |
| Canon CT | `(7005,xx06)` | Cardiac Reconstruction Mode | ✔ |
| Canon CT | `(7005,xx48)`, `(7005,xx49)` | Respiratory Gating Inf., Respiration Phase | ✔ |
| Canon CT | `(7005,xx61)` | Synchronized Signal Information | ✔ |
| Canon CT | private creator `TOSHIBA_MEC_CT3` | Private creator of group 7005 | ⚠ |
| Fujifilm MR (ECHELON, ex-Hitachi) | `(0009,1016)`, `(0009,1039)` | Gating | ✔ name, ⚠ tag (the DCS table is garbled) |
| Fujifilm MR | `(0029,100A)` | GatingSignalSource | ✔ name, ⚠ tag |
| Fujifilm MR | group `0029` | Private copies of the standard Cardiac and Respiratory Synchronization attributes (Respiratory Motion Compensation Technique, Respiratory Signal Source, Cardiac Trigger Sequence, Trigger Delay Time) | ✔ |
| Siemens MR (VB/VD/VE, before XA) | CSA Series Header `(0029,1020)`, `MrPhoenixProtocol` | `sPhysioImaging.lSignal1`: 1 none, 2 ECG, 4 pulse, 8 external, 16 respiration. `sPhysioImaging.lMethod1`: 1 none, 2 triggering, 4 gating, 8 retrospective gating. Navigators in `sNavigatorPara.*`. Needs a CSA parser (e.g. nibabel or dcm2niix logic). | ⚠ |
| GE MR / CT | private groups `0019`, `0043`, `0045` | May hold gating details; no reliable tag known | ⚠ |

### Standard tags that vendors fill better than Scan Options

* **Enhanced objects** (Siemens XA, Philips R12, Canon, Fujifilm) fill the Cardiac and Respiratory Synchronization modules used above. Canon CT writes e.g. `RETROSPECTIVE`, `GATING` and `RESP_MONITOR` ✔. `RESP_MONITOR` is not a Defined Term of the Respiratory Signal Source: it gives no signal source, without a warning (see Rules).
* **Legacy objects**, combined as evidence of cardiac synchronization (⚠, not used yet): Trigger Time `(0018,1060)` > 0, Trigger Source or Type `(0018,1061)`, Nominal Interval `(0018,1062)`, Heart Rate `(0018,1088)`, Beat Rejection Flag `(0018,1080)`, Cardiac Number of Images `(0018,1090)`, Trigger Window `(0018,1094)`. Philips and Canon fill Trigger Time only for gated or dynamic series ✔; it is also used for dynamic (non-gated) series, so it is not proof on its own.
* **PET**: Series Type `(0054,1000)` value 1 `GATED`, and the Gated Information Sequence `(0054,0062)` ⚠.

### Vendor keywords in Series Description, Protocol Name and Sequence Name (⚠)

| Vendor | Keywords |
|---|---|
| Siemens MR | `PACE` (respiratory navigator), `retro`, `trig`, `BH`, `nav` |
| Siemens CT | `BestDiast`, `BestSyst` (e.g. `BestDiast 70 %`: cardiac reconstruction phase) |
| GE | `RTr`, `Resp trig`, `PG` |
| Philips | `NAV`, `RT`, `BH`, `ECG` |

`PACE` and `RT` are deliberately not used by the guess above; `BestDiast` / `BestSyst` are used (CardiacSynchronization, signal source Electrocardiogram).

## Test data

A scan of the 97 test patients found no Cardiac Synchronization Technique or Respiratory Motion Compensation Technique, no Trigger Source or Type, and none of the Scan Options `CG`, `PPG` or `RG`. The only synchronization found is the GE Scan Options value `RTR_GEMS`, in 3 MR series (e.g. "COR SS FSE RT"). The enhanced mapping is therefore only tested with synthetic datasets.

## Fixes made with this change

* The SPHN schema checks of the value sets (`is_sphn_*synchronization*_value_set_member` in [sphn_schema_graph.py](../src/dicom2sphn/sphn_schema_graph.py)) used the class names `Synchronisation_method` etc. (with an *s*), which do not exist in the SPHN schema (`Synchronization_method`): every SPHN Synchronization would have failed validation.
* A CardiacSynchronization and a RespiratorySynchronization with the same (empty) values are no longer equal.
