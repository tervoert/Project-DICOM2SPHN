# Medical Imaging Vendors, Scanners & DICOM Tag Mappings (2016–2026)

This reference maps major and niche medical imaging vendors active over the past decade (2016–2026) across core and specialized modalities. For each it gives the expected DICOM header strings for **Manufacturer** `(0008,0070)`, **Manufacturer's Model Name** `(0008,1090)`, and representative **Software Versions** `(0018,1020)`.

It is background for the SPHN ImagingDevice and SPHN Software in DICOM2SPHN, which are read in [dicom_imaging_device_reader.py](../src/dicom2sphn/dicom_imaging_device_reader.py) and modelled in [sphn_imaging_device.py](../src/dicom2sphn/sphn_concepts/sphn_imaging_device.py) and [sphn_software.py](../src/dicom2sphn/sphn_concepts/sphn_software.py).

> **Status of the values (2026-12-13).** The strings were first compiled from general knowledge. On 2026-12-13 part of them was checked online against the vendors' DICOM Conformance Statements (see the [Verification log](#verification-log-2026-12-13)): those values are marked ✔. Values marked ⚠ are known to be uncertain; unmarked values are neither confirmed nor known to be wrong. Software versions of the niche vendors are mostly illustrative. The table is good enough to recognize and group vendors, but it is **not an authoritative lookup table**: a conformance statement says what a device *should* write, not what the target archive contains. The local test archive holds only a few cases, and the target research/clinical DICOM server cannot be used yet, so nothing has been checked against real data (see [Next steps](#next-steps-when-the-target-dicom-server-is-available)).


## Core & Niche Modalities Reference Table

| Vendor Name | Modality (DICOM Code) | Scanner Product / Model Name | Software / Platform Name | DICOM `(0008,0070)` Manufacturer | DICOM `(0008,1090)` Model Name | Representative `(0018,1020)` Software Version(s) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Siemens Healthineers** | MR (`MR`) | MAGNETOM Vida / Sola / Lumina | syngo MR XA | `Siemens Healthineers` ✔ (XA51A; older XA releases possibly `SIEMENS`) | `MAGNETOM Vida`, `MAGNETOM Sola`, `MAGNETOM Lumina` | `syngo MR XA20`, `syngo MR XA30`, `syngo MR XA50`; releases XA50A, XA51A, XA60A, XA61A, XA80A ✔ |
| **Siemens Healthineers** | MR (`MR`) | MAGNETOM Skyra / Prisma / Aera / Avanto / Verio / Trio | syngo MR E-, D- and B-line | `SIEMENS` | `Skyra`, `Skyra_fit`, `Prisma`, `Prisma_fit`, `Aera`, `Avanto`, `Avanto_fit`, `Verio`, `TrioTim` | `syngo MR E11`, `syngo MR D13`, `syngo MR B17` |
| **Siemens Healthineers** | CT (`CT`) | SOMATOM Force / Drive / Definition Edge | syngo CT VA / VB | `SIEMENS` / `Siemens Healthineers` | `SOMATOM Force`, `SOMATOM Drive`, `SOMATOM Definition Edge` | `syngo CT VA50A`, `syngo CT VB20A` |
| **Siemens Healthineers** | CT (`CT`) | NAEOTOM Alpha / Alpha.Peak / Alpha.Pro / Alpha.Prime (Photon-Counting) | syngo CT VA / VB (Somaris/10) | `Siemens Healthineers` | `NAEOTOM Alpha` | `syngo CT VA40A`; releases VA50A, VB10A, VB20A ✔ |
| **Siemens Healthineers** | X-ray (`DX` / `CR`) | Ysio X.pree / Multitom Rax | syngo FLC / syngo X | `SIEMENS` / `Siemens Healthineers` | `Ysio X.pree`, `Multitom Rax` | `VF10`, `VF20`, `VE10` |
| **Siemens Healthineers** | Interventional / C-Arm (`XA`) | ARTIS icono / Cios Spin (3D C-Arm) | syngo Application Software | `SIEMENS` / `Siemens Healthineers` | `ARTIS icono`, `Cios Spin` | `VE20`, `VF10`, `VA30` |
| **Siemens Healthineers** | PET (`PT`) | Biograph Vision / Biograph mCT | PETsyngo ✔ | `SIEMENS` / `Siemens Medical Solutions` | `Biograph Vision 600`, `Biograph128` | `VG70A`; releases VG80A, VG85A, VG86A ✔ |
| **Siemens Healthineers** | SPECT (`NM`) | Symbia Intevo Bold / Pro.specta | syngo MI Applications | `SIEMENS` / `Siemens Medical Solutions` | `Symbia Intevo Bold`, `Symbia Pro.specta` | `VB20B`, `VB30A` |
| **Siemens Healthineers** | Ultrasound (`US`) | ACUSON Sequoia / Redwood | ACUSON System Software | `SIEMENS` / `Siemens Medical Solutions` | `ACUSON Sequoia`, `ACUSON Redwood` | `VA20`, `VA30`, `VB10` |
| **Siemens Healthineers (Varian)** | Radio Therapy (`RTPLAN` / `RTIMAGE`) | TrueBeam / Halcyon / Ethos | Varian Treatment Console / ARIA | `Varian Medical Systems` | `TrueBeam`, `Halcyon`, `Ethos` | `2.7`, `3.0`, `4.0` (Console); `15.6`, `16.1` (Eclipse/ARIA) |
| **GE HealthCare** | MR (`MR`) | SIGNA Premier / Architect / Artist | SIGNA Works (DV / RX) | `GE MEDICAL SYSTEMS` / `GE HealthCare` | `SIGNA Premier`, `SIGNA Architect`, `SIGNA Artist` | `24\MX\MR Software release:DV24.0_R01_1344.a` ✔, `27\LX\MR Software release:DV26.0_R01_1725.a` (form ✔). Releases ✔: DV26–DV29, RX27–RX29, PX25–PX29, VX28/VX29, `SIGNA_LX1.MR30.1_R04`, `SIGNA_LX1.MR30.3_R01`, `SIGNA_LX1.MR31.0_R01`; how MR30/MR31 appear in `(0018,1020)` is not confirmed ⚠ |
| **GE HealthCare** | CT (`CT`) | Revolution Apex / Ascend / Frontier | Revolution CT Software | `GE MEDICAL SYSTEMS` / `GE HealthCare` | `Revolution Apex`, `Revolution Ascend`, `Revolution CT` | GE CT software releases ✔ have the form `20MW01.16`, `21BW03.25`, `23MW24.44`, `24MW10.51`, `25BW29.7` (so the first version of this file, `17BW50.1`, `21BW30.4`, `23BW14.2`, had the right form). Whether `(0018,1020)` holds this release name or an internal build name such as `gmp_vct.42` / `revo_ct_22bc.50` is not confirmed ⚠ |
| **GE HealthCare** | X-ray (`DX`) | Definium Tempo / Discovery XR656 | Definium / Discovery OS | `GE MEDICAL SYSTEMS` / `GE HealthCare` | `Definium Tempo`, `Discovery XR656` | `1.5.1`, `2.0.3`, `dm32.0` |
| **GE HealthCare** | Interventional / C-Arm (`XA`) | Allia IGS 7 / OEC 3D (Mobile C-Arm) | Advantage / OEC OS | `GE MEDICAL SYSTEMS` / `GE HealthCare` / `GE OEC Medical Systems` | `Allia IGS 7`, `OEC 3D` | `1.2.0`, `2.0.1` |
| **GE HealthCare** | PET (`PT`) | Omni Legend / Discovery MI | Discovery / Omni PET Software | `GE MEDICAL SYSTEMS` / `GE HealthCare` | `Omni Legend`, `Discovery MI` | `26.0`, `28.1`, `30.0` ⚠ |
| **GE HealthCare** | SPECT (`NM`) | StarGuide / NM/CT 870 CZT | Xeleris / NM System Software | `GE MEDICAL SYSTEMS` / `GE HealthCare` | `StarGuide`, `NM/CT 870 CZT` | `4.0`, `4.1`, `2.05` |
| **GE HealthCare** | Ultrasound (`US`) | LOGIQ E10 / Voluson Expert 22 / Vivid E95 | LOGIQ / Voluson / Vivid OS | `GE Healthcare` / `GE Vingmed Ultrasound` (Vivid) / `GE Healthcare Austria GmbH & Co OG` (Voluson) / `GE Ultrasound Korea` | `LOGIQ E10`, `Voluson Expert 22`, `Vivid E95` | `R2.5.4`, `R3.1.2`, `204.60.0` |
| **Philips Healthcare** | MR (`MR`) | Ingenia Ambition / Elition / MR 7700 | MR Workspace / R5, R10–R13 | `Philips Medical Systems` ✔ (R5.7), `Philips` ✔ (R12.1); `Philips Healthcare` ⚠ | `Ingenia Ambition X`, `Ingenia Elition X`, `MR 7700` | `5.6.1\5.6.1.0`, `5.7.1\5.7.1.2`; releases R5.6, R5.7, R5.8.x, R10, R11.1, R12.x, R13 ✔ (the statements say only "the release text") |
| **Philips Healthcare** | CT (`CT`) | Spectral CT 7500 / Incisive CT / CT 5300 | iPatient / CT System Software | `Philips` ✔ (CT 5300 v5.1) / `Philips Medical Systems` | `CT 5300I` ✔, `Spectral CT 7500`, `Incisive CT` | `INCISIVE5_1` ✔ (CT 5300 v5.1); the former `4.1.6`, `5.0.1`, `5.1.0` are probably the wrong form ⚠ |
| **Philips Healthcare** | X-ray (`DX`) | DigitalDiagnost C90 | Eleva | `Philips Medical Systems` | `DigitalDiagnost C90` | `R2.1.2`, `R2.2.1`, `4.3.2` |
| **Philips Healthcare** | Interventional / C-Arm (`XA`) | Azurion 7 / Zenition 70 | Azurion R2 / Zenition OS | `Philips` / `Philips Medical Systems` | `Azurion 7 M20`, `Zenition 70` | `2.1.2`, `2.2.1`, `5.1.0` |
| **Philips Healthcare** | PET (`PT`) | Vereos Digital PET/CT | Vereos PET/CT Software | `Philips Medical Systems` | `Vereos PET/CT` | `4.2.1`, `4.3.0` |
| **Philips Healthcare** | SPECT (`NM`) | BrightView XCT / Precedence | JetStream / Precedence OS | `Philips Medical Systems` / `ADAC` (older) | `BrightView XCT`, `Precedence` | `3.1.1`, `4.0.2` |
| **Philips Healthcare** | Ultrasound (`US`) | EPIQ Elite / Affiniti 70 | EPIQ / Affiniti OS | `Philips Medical Systems` / `Philips Ultrasound` / `ATL` (older) | `EPIQ Elite`, `Affiniti 70` | `7.0.5`, `9.0.2`, `10.0.1` |
| **Canon Medical Systems** | MR (`MR`) | Vantage Orian / Galan 3T / Centurian | M-Power | `CANON_MEC` or `TOSHIBA` ✔ (configurable, V9.0); older systems `TOSHIBA_MEC`; `Canon Medical Systems` not confirmed for MR ⚠ | `Vantage Orian`, `Vantage Galan 3T` (model numbers MRT-1550, MRT-3020 ✔) | `V4.5`, `V5.0`, `V6.0*R001`; release `V9.0 SP0000` ✔ |
| **Canon Medical Systems** | CT (`CT`) | Aquilion ONE PRISM / Prime SP | Aquilion System Software | `Canon Medical Systems` ✔ / `TOSHIBA` | `Aquilion ONE` ✔, `Aquilion Serve` ✔, `Aquilion Serve SP` ✔, `Aquilion Prime SP` | `V8.4*R004`, `V10.0*R002`, `V11.0*R001`, also `V10.6SP0001E` style |
| **Canon Medical Systems** | X-ray / Angio (`DX` / `XA`) | Alphenix Core+ / Radrex-i | Alphenix / Radrex Software | `Canon Medical Systems` | `Alphenix Core+`, `Radrex-i` | `V8.1`, `V9.0`, `V9.2` |
| **Canon Medical Systems** | PET (`PT`) | Cartesion Prime | Cartesion PET/CT Software | `Canon Medical Systems` | `Cartesion Prime` | `V1.0`, `V1.2`, `V2.0` |
| **Canon Medical Systems** | Ultrasound (`US`) | Aplio i800 / i900 Prism Edition | Aplio i-series Software | `Canon Medical Systems` | `Aplio i800`, `Aplio i900` | `V3.0`, `V4.1`, `V5.0` |
| **United Imaging** | MR (`MR`) | uMR Omega / uMR 790 / uMR 880 | uMR OS | `UIH` / `United Imaging Healthcare` ⚠ | `uMR Omega`, `uMR 790`, `uMR 880` | `R001`, `R002`, `V1.2.0` |
| **United Imaging** | CT (`CT`) | uCT 960+ / uCT 760 | uCT OS | `UIH` | `uCT 960+`, `uCT 760` | `R001`, `R002.1` |
| **United Imaging** | X-ray / Mammo (`DX` / `MG`) | uDR 780i / uMammo 890i | uDR / uMammo OS | `UIH` | `uDR 780i`, `uMammo 890i` | `V1.0.2`, `V1.1.0` |
| **United Imaging** | PET (`PT`) | uEXPLORER / uMI Vista / uMI 780 | uMI OS | `UIH` | `uEXPLORER`, `uMI Vista`, `uMI 780` | `R001`, `R002` |
| **United Imaging** | Radio Therapy (`RTPLAN` / `RTIMAGE`) | uRT-linac 506c | uRT OS | `UIH` | `uRT-linac 506c` | `V1.1.0`, `V1.2.0` |
| **Fujifilm Healthcare** | MR (`MR`) | ECHELON Synergy / OASIS Velocity | ECHELON / OASIS OS | `FUJIFILM Healthcare Corporation` (vendor name ✔; the MR statement gives no value) / `Hitachi Medical Corporation` / `HITACHI` | `ECHELON Synergy`, `OASIS Velocity` | `V9.1`, `V9.3`, `V10.0`; release V9.0 ✔ |
| **Fujifilm Healthcare** | CT (`CT`) | SCENARIA View / Supria | SCENARIA / Supria OS | `FUJIFILM Healthcare Corporation` ✔ / `Hitachi Medical Corporation` / `HITACHI` | `SCENARIA View` ✔, `Supria` | `0005` ✔ (SCENARIA View); the former `V1.10`, `V2.01`, `V2.21` are probably the wrong form ⚠ |
| **Fujifilm Healthcare** | X-ray (`DX` / `CR`) | FDR D-EVO III / FDR Cross | Console Advance (CA) | `FUJIFILM Corporation` / `FUJI PHOTO FILM Co., ltd.` (older CR) | `FDR D-EVO III`, `FDR Cross` | `V11.0`, `V12.1`, `V13.0` |
| **Fujifilm Healthcare** | Ultrasound (`US`) | ARIETTA 850 / Sonosite PX | ARIETTA / Sonosite OS | `FUJIFILM Healthcare` / `FUJIFILM Sonosite` / `Hitachi Aloka Medical` (older) | `ARIETTA 850`, `Sonosite PX` | `V4.0`, `V4.2` (Arietta); `1.1`, `1.2` (Sonosite) |
| **Elekta** | Radio Therapy (`RTPLAN` / `RTIMAGE`) | Versa HD / Harmony / Unity (MR-Linac) | Monaco / MOSAIQ / XVI | `ELEKTA` | `Versa HD`, `Unity`, `XVI` | `5.51.10`, `6.1.2` (Monaco); `5.0.6.0`, `5.1` (XVI) |
| **Elekta** | Radio Therapy (`RTPLAN`) | Leksell Gamma Knife Icon / Esprit | Leksell GammaPlan | `ELEKTA` | `Leksell Gamma Knife Icon`, `Esprit` | `11.1.1`, `11.3.2`, `11.5` |
| **Accuray** | Radio Therapy (`RTPLAN` / `RTIMAGE`) | CyberKnife S7 / Radixact | Precision / iDMS | `Accuray Incorporated` (TomoTherapy-era systems: `TomoTherapy Incorporated`) | `CyberKnife`, `Radixact` | `3.1.1.1`, `3.3.1.2` |
| **Hologic** | Mammography (`MG`) | Selenia Dimensions / 3Dimensions | AWS (Acquisition Workstation) | `HOLOGIC, Inc.` ✔ / `Lorad` (older) | `Selenia Dimensions` ✔ (the statement for Dimensions 1.12 and 3Dimensions 2.3 gives only this value, so 3Dimensions systems may also write `Selenia Dimensions`); `3Dimensions` ⚠ | releases 1.10/2.1, 1.11/2.2, 1.12/2.3 ✔ (Dimensions/3Dimensions); exact string form ⚠ |
| **Hologic** | Bone Densitometry (`BMD`, in practice often `OT`) | Horizon DXA System | APEX Software | `HOLOGIC, Inc.` | `Horizon A`, `Horizon W` | `5.6.0.4`, `5.6.1.3` |
| **Samsung Medison / Healthcare** | Ultrasound (`US`) | HERA W10 / V8 / RS85 Prestige | Crystal Architecture OS | `SAMSUNG MEDISON CO., LTD.` | `HERA W10`, `V8`, `RS85` | `1.02.00`, `2.01.02`, `3.00.01` |
| **Samsung Healthcare** | X-ray (`DX`) | GC85A / GM85 | S-Vue | `SAMSUNG ELECTRONICS` / `Samsung Electronics` ⚠ | `GC85A`, `GM85` | `3.02.01`, `3.04.00` |
| **Mindray** | Ultrasound (`US`) | Resona I9 / Resona 7 / TEX20 | ZST+ Platform Software | `Mindray` | `Resona I9`, `Resona 7`, `TEX20` | `01.02.00`, `02.01.00`, `03.00.00` |
| **Mindray** | X-ray (`DX`) | DigiEye 760 / MobiEye 700 | DigiEye OS | `Mindray` | `DigiEye 760`, `MobiEye 700` | `1.1.0`, `1.2.5` |
| **Hyperfine** *(Niche)* | Portable Ultra-Low-Field MR (`MR`) | Swoop Portable MR Imaging System | Hyperfine Cloud / Console OS | `Hyperfine` / `Hyperfine Research` | `Swoop` | `8.5.0`, `8.7.1`, `9.0.0` ⚠ |
| **Esaote** *(Niche)* | Dedicated / Extremity MR (`MR`) | Magnifico Open / O-scan / G-scan Brio | eXP Technology OS | `Esaote` | `Magnifico Open`, `O-scan`, `G-scan Brio` | `V1.0`, `V2.1`, `V3.0` ⚠ |
| **Aspect Imaging** *(Niche)* | Neonatal / Point-of-Care MR (`MR`) | Embrace Neonatal MRI System | Embrace OS | `Aspect Imaging` | `Embrace` | `2.1.0`, `2.3.1` ⚠ |
| **Synaptive Medical** *(Niche)* | Mid-Field Head-Only MR (`MR`) | Evry | Synaptive MR Console | `Synaptive Medical` | `Evry` | `1.1.0`, `1.2.0` ⚠ |
| **Ziehm Imaging** *(Niche)* | Mobile 3D C-Arm (`XA` / `CT`) | Ziehm Vision RFD 3D | Ziehm Usability Concept | `Ziehm Imaging` | `Ziehm Vision RFD 3D` | `7.10`, `7.12`, `7.14` ⚠ |
| **Medtronic** *(Niche)* | Intraoperative Cone-Beam CT (`CT` / `XA`) | O-arm O2 Imaging System | O-arm System Software | `Medtronic` / `Breakaway Imaging` | `O-arm O2` | `4.1.0`, `4.2.1` ⚠ |
| **Brainlab** *(Niche)* | Intraoperative Mobile CT (`CT`) | Airo TruCT | Airo System Software | `Brainlab` / `Mobius Imaging` | `Airo` | `2.1.0`, `2.2.1` ⚠ |
| **NeuroLogica (Samsung)** *(Niche)* | Mobile Head/Body CT (`CT`) | BodyTom Elite / OmniTom Elite | NeuroLogica Workstation OS | `NeuroLogica` | `BodyTom Elite`, `OmniTom Elite` | `2.0.1`, `2.1.4` ⚠ |
| **Planmeca** *(Niche)* | Dental / Maxillofacial CBCT (`CT`) | Planmeca Viso G7 / ProMax 3D | Planmeca Romexis | `Planmeca` | `Planmeca Viso G7`, `ProMax 3D Mid` | `5.3.4`, `6.2.1`, `6.4.2` ⚠ |
| **Dentsply Sirona** *(Niche)* | Dental / Maxillofacial CBCT (`CT`) | Axeos / Orthophos SL 3D | Sidexis 4 | `Sirona Dental Systems` / `Dentsply Sirona` | `Axeos`, `Orthophos SL 3D` | `4.3.1`, `4.4` ⚠ |
| **Carestream Dental** *(Niche)* | Dental / ENT CBCT (`CT`) | CS 9600 / CS 8200 3D | CS Imaging | `Carestream Dental` | `CS 9600`, `CS 8200 3D` | `8.0.12`, `8.0.18` ⚠ |
| **CurveBeam AI** *(Niche)* | Weight-Bearing Extremity CBCT (`CT`) | HiRise / LineUP | CubeVue | `CurveBeam` / `CurveBeam AI` | `HiRise`, `LineUP` | `3.5.0`, `4.0.1` ⚠ |
| **Planmed** *(Niche)* | Extremity CBCT (`CT`) | Planmed Verity | Planmed Verity Manager | `Planmed` | `Planmed Verity` | `2.1.0`, `3.0.1` ⚠ |
| **Spectrum Dynamics** *(Niche)* | Dedicated Cardiac CZT SPECT (`NM`) | D-SPECT Cardio / VERITON-CT | Spectrum Dynamics Workstation | `Spectrum Dynamics` | `D-SPECT`, `VERITON` | `3.1.2`, `4.0.5` ⚠ |
| **Digirad** *(Niche)* | Solid-State Cardiac SPECT (`NM`) | Cardius XPO / X-ACT | Digirad SeeMore | `Digirad` | `Cardius XPO`, `Cardius X-ACT` | `3.02`, `3.05` ⚠ |
| **RaySearch Laboratories** *(Niche)* | RT Treatment Planning (`RTPLAN` / `RTDOSE`) | RayStation | RayStation | `RaySearch Laboratories` | `RayStation` | `10A`, `11B`, `12A`, `2023B` |
| **IBA (Ion Beam Applications)** *(Niche)* | Proton Therapy (`RTPLAN`, SOP Class RT Ion Plan Storage) | Proteus PLUS / Proteus ONE | AdaPTdeliver / AdaPTinsight | `IBA` | `Proteus PLUS`, `Proteus ONE` | `10.1`, `11.0`, `11.2` ⚠ |
| **Mevion Medical Systems** *(Niche)* | Compact Proton Therapy (`RTPLAN`, SOP Class RT Ion Plan Storage) | MEVION S250i with HYPERSCAN | Mevion Treatment Console | `Mevion Medical Systems` | `MEVION S250i` | `2.1`, `2.2` ⚠ |
| **ZEISS Medical Technology** *(Niche)* | Ophthalmic OCT (`OPT`) | CIRRUS HD-OCT 5000 / 6000 | CIRRUS Review / Acquisition OS | `Carl Zeiss Meditec` | `CIRRUS HD-OCT 5000`, `CIRRUS HD-OCT 6000` | `11.0.0.29946`, `11.5.2.54532` |
| **Heidelberg Engineering** *(Niche)* | Ophthalmic OCT (`OPT`) | SPECTRALIS HRA+OCT | HEYEX (Heidelberg Eye Explorer) | `Heidelberg Engineering` | `SPECTRALIS` | `6.16.2`, `7.0.1` |

### Corrections made on 2026-12-13

* Siemens E-line MR: model names often have a suffix (`Prisma_fit`, `Skyra_fit`, `Avanto_fit`, `TrioTim`); older D- and B-line systems were added to the same row.
* GE CT: the software versions `17BW50.1`, `21BW30.4`, `23BW14.2` were first replaced by `gmp_vct.42`, `sles_hde.74` or `revo_ct_22bc.50`. The online check showed that GE names its CT software releases exactly in the first form (e.g. `21BW03.25`, `23MW24.44`), so that "correction" was probably wrong. Which string is written in `(0018,1020)` is still to be checked ⚠.
* Philips CT, Fujifilm CT, Canon MR, Siemens PET and Hologic: corrected after the online check (see the [Verification log](#verification-log-2026-12-13)).
* IBA and Mevion: `RTIONPLAN` is **not** a DICOM Modality. Ion plans have Modality `RTPLAN`; they are told apart from photon plans by the SOP Class UID (RT Ion Plan Storage `1.2.840.10008.5.1.4.1.1.481.8`, RT Plan Storage `1.2.840.10008.5.1.4.1.1.481.5`).
* Hologic DXA: `BMD` is a defined Modality term, but DXA systems (Hologic APEX, GE Lunar enCORE) often export reports and images as Secondary Capture with Modality `OT`.
* The Philips example in the technical notes was `5.7.1.7.1.2`, which is missing the backslash: `5.7.1\5.7.1.2`.
* More Manufacturer variants were added to several rows (see [Manufacturer string variants](#manufacturer-string-variants-normalization)).


## Additional vendors and scanners (added 2026-12-13)

Unknown software versions are shown as `—` rather than guessed.

| Vendor Name | Modality (DICOM Code) | Scanner Product / Model Name | Software / Platform Name | DICOM `(0008,0070)` Manufacturer | DICOM `(0008,1090)` Model Name | Representative `(0018,1020)` Software Version(s) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Siemens Healthineers** | MR (`MR`) | MAGNETOM Free.Max / Free.Star (0.55 T), Cima.X, Terra.X (7 T) | syngo MR XA / XB | `Siemens Healthineers` ✔ (XA51A) | `MAGNETOM Free.Max`, `MAGNETOM Free.Star`, `MAGNETOM Cima.X`, `MAGNETOM Terra.X` ⚠ | releases ✔: Free.Max XA40A, XA50A, XA60A, XA80A, XB10A; Free.Star XA50A–XB10A; exact string (`syngo MR XA60A`?) ⚠ |
| **Siemens Healthineers** | PET/MR (`MR` / `PT`) | Biograph mMR | syngo MR E11 / syngo MR B20P | `SIEMENS` | `Biograph_mMR` ⚠ | `syngo MR E11` |
| **Siemens Healthineers** | PET (`PT`) | Biograph Vision Quadra (long axial FOV) | PETsyngo ✔ | `SIEMENS` / `Siemens Healthineers` | `Biograph Vision Quadra` ⚠ | releases `VR10A`, `VR20A` ✔ (not VG80, which is for Biograph Vision and mCT) |
| **Siemens Healthineers** | CT (`CT`) | SOMATOM go.Up / go.Top / X.cite / X.ceed, NAEOTOM Alpha.Pro / Alpha.Prime | syngo CT VA | `SIEMENS` / `Siemens Healthineers` | `SOMATOM go.Up`, `SOMATOM go.Top`, `SOMATOM X.cite`, `SOMATOM X.ceed`, `NAEOTOM Alpha.Pro` ⚠ | `syngo CT VA30A`, `syngo CT VA40A` ⚠ |
| **Siemens Healthineers** | Mammography (`MG`) | MAMMOMAT Revelation / Inspiration | syngo MammoReport | `SIEMENS` / `Siemens Healthineers` | `MAMMOMAT Revelation`, `Mammomat Inspiration` ⚠ | `VB10`, `VB20` ⚠ |
| **GE HealthCare** | MR (`MR`) | SIGNA Hero / Pioneer / Voyager, DISCOVERY MR750(w), Signa HDxt, Optima MR450w | SIGNA Works | `GE MEDICAL SYSTEMS` | `SIGNA Hero`, `SIGNA Pioneer`, `SIGNA Voyager`, `DISCOVERY MR750`, `DISCOVERY MR750w`, `Signa HDxt`, `Optima MR450w` | `24\MX\MR Software release:DV24.0_R01_1344.a` ✔ (DISCOVERY MR750), `DV26.0_R03_1831.b` ✔ (release part). Releases ✔: SIGNA Hero `SIGNA_CX1.CX41.1`; SIGNA Pioneer/Prime/Victor `SIGNA_CX1`, `ST28.x`; Optima MR450w and Discovery MR750(w) DV24–DV29 |
| **GE HealthCare** | PET/MR (`MR` / `PT`) | SIGNA PET/MR | SIGNA Works | `GE MEDICAL SYSTEMS` | `SIGNA PET/MR` | — |
| **GE HealthCare** | CT (`CT`) | Revolution EVO / Maxima, Discovery CT750 HD, Optima CT660, LightSpeed VCT | GE CT software | `GE MEDICAL SYSTEMS` | `Revolution EVO`, `Revolution Maxima`, `Discovery CT750 HD`, `Optima CT660`, `LightSpeed VCT` | ⚠ `gmp_vct.*`, `sles_hde.*`, `revo_*` (pattern) |
| **GE HealthCare** | PET (`PT`) / SPECT (`NM`) | Discovery MI DR, Discovery 710 / 690, Discovery NM/CT 670 / 870 DR | — | `GE MEDICAL SYSTEMS` | `Discovery MI DR`, `Discovery 710`, `Discovery 690`, `Discovery NM/CT 670`, `Discovery NM/CT 870 DR` ⚠ | — |
| **GE HealthCare** | Mammography (`MG`) | Senographe Pristina / Essential | — | `GE MEDICAL SYSTEMS` / `GE Healthcare` | `Senographe Pristina`, `Senographe Essential` | — |
| **GE HealthCare** | Bone Densitometry (`BMD` / `OT`) | Lunar iDXA / Prodigy | enCORE | `GE Healthcare` / `GE Lunar` ⚠ | `Lunar iDXA`, `Lunar Prodigy` ⚠ | `16`, `18` ⚠ |
| **Philips Healthcare** | MR (`MR`) | Ingenia 1.5T / 3.0T / CX / LS, Ingenia Evolution, Achieva (dStream), BlueSeal, MR 5300 (all covered by the R5.7 or R12.1 statements ✔) | Philips MR software R3–R13 | `Philips Medical Systems` ✔ (R5.7) / `Philips` ✔ (R12.1) / `Philips Healthcare` ⚠ | `Ingenia`, `Ingenia CX`, `Achieva`, `Achieva dStream`, `MR 5300` ⚠ (exact strings not in the statements) | `3.2.3\3.2.3.1`, `5.3.1\5.3.1.0` (pattern) |
| **Philips Healthcare** | CT (`CT`) | IQon Spectral CT, iCT 256, Ingenuity CT, Brilliance 64, CT 5300 | — | `Philips` / `Philips Medical Systems` | `IQon - Spectral CT`, `iCT 256`, `Ingenuity CT`, `Brilliance 64` ⚠, `CT 5300I` ✔ | `INCISIVE5_1` ✔ (CT 5300 v5.1) |
| **Philips Healthcare** | PET (`PT`) | GEMINI TF / Ingenuity TF | — | `Philips Medical Systems` | `GEMINI TF TOF 16`, `Ingenuity TF PET/CT` ⚠ | — |
| **Canon Medical Systems** | MR (`MR`) | Vantage Fortian / Elan / Titan | M-Power | `Canon Medical Systems` / `TOSHIBA_MEC` | `Vantage Fortian`, `Vantage Elan`, `Vantage Titan` ⚠ | — |
| **Canon Medical Systems** | CT (`CT`) | Aquilion Exceed LB (RT simulator) / Aquilion Serve / Aquilion Lightning | — | `Canon Medical Systems` ✔ / `TOSHIBA` | `Aquilion Serve` ✔, `Aquilion Serve SP` ✔ (V1.3 and later), `Aquilion Exceed LB`, `Aquilion Lightning` ⚠ | — |
| **Neusoft Medical Systems** | CT (`CT`) / MR (`MR`) | NeuViz 128 / NeuViz Prime | — | `Neusoft Medical Systems` ⚠ | `NeuViz 128`, `NeuViz Prime` ⚠ | — |
| **Mediso** *(Niche)* | PET (`PT`) / SPECT (`NM`) | AnyScan PC / SC / TRIO | Nucline | `Mediso` ⚠ | `AnyScan` ⚠ | — |
| **Positrigo** *(Niche, Zurich)* | Brain-dedicated PET (`PT`) | NeuroLF | — | `Positrigo` ⚠ | `NeuroLF` ⚠ | — |
| **ViewRay** *(Niche)* | MR-Linac (`MR`, `RTPLAN`) | MRIdian | — | `ViewRay` ⚠ | `MRIdian` ⚠ | — |
| **Accuray** | Radio Therapy (`RTPLAN` / `RTIMAGE`) | TomoTherapy Hi-Art / TomoHDA | — | `TomoTherapy Incorporated` ⚠ | `Hi-Art`, `TomoHDA` ⚠ | — |
| **RefleXion** *(Niche)* | Biology-guided RT (`RTPLAN`, `PT`) | RefleXion X1 | — | `RefleXion Medical` ⚠ | `X1` ⚠ | — |
| **Varian** | RT Treatment Planning (`RTPLAN` / `RTDOSE` / `RTSTRUCT`) | Eclipse / ARIA | Eclipse TPS | `Varian Medical Systems` | `ARIA RadOnc` ⚠ | `15.6`, `16.1`, `18.0` ⚠ |
| **Brainlab** *(Niche)* | RT / Neurosurgical Planning (`RTPLAN` / `RTSTRUCT`) | Elements | — | `Brainlab` ⚠ | — | — |
| **Philips Healthcare** | RT Treatment Planning (`RTPLAN` / `RTSTRUCT`) | Pinnacle³ | — | `Philips` / `ADAC` (older) ⚠ | `Pinnacle3` ⚠ | — |
| **MIM Software** *(Niche)* | Contouring / Registration (`RTSTRUCT`, `SEG`, `REG`) | MIM Maestro | — | `MIM Software Inc.` ⚠ | `MIM` ⚠ | — |
| **Agfa** | X-ray (`DX` / `CR`) | DR 600 / DR 400 / DX-D 100 | MUSICA / NX | `Agfa` / `AGFA` | `DR 600`, `DX-D 100` ⚠ | — |
| **Carestream Health** | X-ray (`DX` / `CR`) | DRX-Evolution / DRX-Revolution | ImageView | `Carestream Health` / `KODAK` (older CR) | `DRX-Evolution`, `DRX-Revolution` ⚠ | — |
| **Konica Minolta** | X-ray (`DX`) | AeroDR | CS-7 | `KONICA MINOLTA` | `AeroDR` ⚠ | — |
| **Shimadzu** | X-ray / Fluoroscopy / Angio (`DX` / `RF` / `XA`) | RADspeed Pro / MobileDaRt Evolution / Trinias | — | `SHIMADZU` / `Shimadzu Corporation` ⚠ | `RADspeed Pro`, `MobileDaRt Evolution`, `Trinias` ⚠ | — |
| **Swissray** *(Niche, Swiss)* | X-ray (`DX`) | ddR systems | — | `Swissray` ⚠ | `ddR` ⚠ | — |
| **Canon Inc.** | X-ray detectors (`DX`) | CXDI series | CXDI Control Software NE | `Canon Inc.` ⚠ | `CXDI-...` ⚠ | — |
| **Fujifilm Healthcare** | Mammography (`MG`) | AMULET Innovality | — | `FUJIFILM Corporation` | `AMULET Innovality` ⚠ | — |
| **IMS Giotto** *(Niche)* | Mammography (`MG`) | Giotto Class / Giotto Image | — | `IMS Giotto` ⚠ | `Giotto Class` ⚠ | — |
| **Planmed** *(Niche)* | Mammography (`MG`) | Planmed Clarity | — | `Planmed` | `Planmed Clarity` ⚠ | — |
| **Esaote** | Ultrasound (`US`) | MyLab X8 / MyLab 9 | — | `Esaote` | `MyLab X8`, `MyLab 9` ⚠ | — |
| **Butterfly Network** *(Niche)* | Handheld Ultrasound (`US`) | Butterfly iQ+ / iQ3 | — | `Butterfly Network` ⚠ | `Butterfly iQ+` ⚠ | — |
| **Clarius** *(Niche)* | Handheld Ultrasound (`US`) | Clarius HD3 | — | `Clarius Mobile Health` ⚠ | — | — |
| **Philips Healthcare** | Handheld Ultrasound (`US`) | Lumify | — | `Philips` ⚠ | `Lumify` ⚠ | — |
| **SonoScape** | Ultrasound (`US`) | P60 / S60 | — | `SonoScape` ⚠ | — | — |
| **SuperSonic Imagine (Hologic)** | Ultrasound / Elastography (`US`) | Aixplorer / Aixplorer MACH 30 | — | `SuperSonic Imagine` ⚠ | `Aixplorer` ⚠ | — |
| **Siemens Healthineers** | Ultrasound (`US`) | ACUSON Juniper | — | `SIEMENS` / `Siemens Healthineers` | `ACUSON Juniper` ⚠ | — |
| **Topcon** *(Niche)* | Ophthalmic OCT / Fundus (`OPT` / `OP`) | Maestro2 / Triton | IMAGEnet 6 | `TOPCON` ⚠ | `3D OCT-1 Maestro2`, `DRI OCT Triton` ⚠ | — |
| **Optos** *(Niche)* | Ultra-widefield Fundus (`OP`) | California / Silverstone | — | `Optos` ⚠ | `California`, `Silverstone` ⚠ | — |
| **Vatech** *(Niche)* | Dental CBCT (`CT`) / Panoramic (`PX`) | PaX-i3D | Ez3D-i | `VATECH` ⚠ | `PaX-i3D` ⚠ | — |
| **KaVo / Instrumentarium** *(Niche)* | Dental CBCT (`CT`) | OP 3D | — | `KaVo` / `Instrumentarium Dental` ⚠ | `OP 3D` ⚠ | — |
| **Leica Biosystems** *(Pathology)* | Whole-Slide Imaging (`SM`) | Aperio GT 450 | — | `Leica Biosystems` / `Aperio` ⚠ | `Aperio GT 450` ⚠ | — |
| **Hamamatsu** *(Pathology)* | Whole-Slide Imaging (`SM`) | NanoZoomer S360 | — | `Hamamatsu` ⚠ | `NanoZoomer S360` ⚠ | — |
| **3DHISTECH** *(Pathology)* | Whole-Slide Imaging (`SM`) | Pannoramic 1000 | — | `3DHISTECH` ⚠ | `Pannoramic 1000` ⚠ | — |
| **Roche** *(Pathology)* | Whole-Slide Imaging (`SM`) | VENTANA DP 200 / DP 600 | — | `Roche` / `Ventana` ⚠ | `DP 200` ⚠ | — |
| **Philips** *(Pathology)* | Whole-Slide Imaging (`SM`) | IntelliSite Ultra Fast Scanner | — | `Philips` ⚠ | `UFS` ⚠ | — |
| **Olympus** | Endoscopy (`ES`) | EVIS X1 | — | `OLYMPUS` ⚠ | — | — |
| **Bruker** *(Preclinical)* | Preclinical MR (`MR`) | BioSpec | ParaVision | `Bruker BioSpin MRI GmbH` ⚠ | `BioSpec` ⚠ | `ParaVision 360 V3.x` ⚠ |


## Manufacturer string variants (normalization)

The same vendor appears with many Manufacturer `(0008,0070)` strings, because of rebranding (Toshiba → Canon, Hitachi → Fujifilm, GE Healthcare → GE HealthCare), subsidiaries and older software. To group devices, map these to one canonical vendor key. Compare after `.strip().upper()`, and match by prefix where the list says so.

| Canonical vendor key | Known `(0008,0070)` variants |
|---|---|
| `SIEMENS` | `SIEMENS`, `Siemens Healthineers`, `Siemens Healthcare GmbH`, `Siemens Medical Solutions`, `Siemens Medical Solutions USA`, `CTI` / `CPS` (older PET) |
| `VARIAN` | `Varian Medical Systems`, `Varian Imaging Laboratories` ⚠ |
| `GE` | `GE MEDICAL SYSTEMS`, `GE Healthcare`, `GE HealthCare`, `GE Vingmed Ultrasound`, `GE Healthcare Austria GmbH & Co OG`, `GE Ultrasound Korea`, `GE OEC Medical Systems`, `GE Lunar` (prefix `GE `) |
| `PHILIPS` | `Philips`, `Philips Medical Systems`, `Philips Healthcare`, `PMS`, `Philips Ultrasound`, `ATL` (older ultrasound), `ADAC` (older NM and Pinnacle) |
| `CANON` | `Canon Medical Systems` (CT ✔), `CANON_MEC` (MR ✔), `TOSHIBA` (MR ✔, configurable on current Canon MR), `TOSHIBA_MEC`, `Toshiba Medical Systems` (note: `Canon Inc.` is the X-ray detector company, not Canon Medical) |
| `FUJIFILM` | `FUJIFILM Healthcare`, `FUJIFILM Corporation`, `FUJIFILM Sonosite`, `FUJI PHOTO FILM Co., ltd.`, `Hitachi Medical Corporation`, `HITACHI`, `Hitachi, Ltd.`, `Hitachi Aloka Medical` |
| `UNITED_IMAGING` | `UIH`, `United Imaging Healthcare`, `Shanghai United Imaging Healthcare` ⚠ |
| `HOLOGIC` | `HOLOGIC, Inc.`, `Hologic`, `Lorad`, `SuperSonic Imagine` |
| `SAMSUNG` | `SAMSUNG MEDISON CO., LTD.`, `Samsung Medison`, `SAMSUNG ELECTRONICS`, `NeuroLogica` |
| `CARESTREAM` | `Carestream Health`, `Carestream Dental`, `KODAK`, `Eastman Kodak` |
| `ELEKTA` | `ELEKTA`, `Elekta` |
| `ACCURAY` | `Accuray Incorporated`, `TomoTherapy Incorporated` |

Ideas for the implementation:

* Keep the **original** string in SPHN `has_manufacturer_name`, so that no information is lost. Use the canonical key only internally (for vendor-specific parsing of the software versions, and for statistics). Whether a normalized name should be written to SPHN is still an open decision.
* An empty or missing Manufacturer can sometimes be recovered from the **private creator** tags (see below) or from the Secondary Capture Device Manufacturer `(0018,1016)`.


## Software Versions `(0018,1020)`: patterns per vendor

SPHN Software needs `has_name` and `has_version` (both 1:1). The values are split with a lookup table of known patterns in [dicom_software_version_reader.py](../src/dicom2sphn/dicom_software_version_reader.py), built from these patterns and the values in the test data; a value that matches no pattern is used as both name and version (see [Software-Version.md](Software-Version.md)). The patterns below that are not yet in that table must be checked against real headers before use (⚠).

| Vendor | Typical value(s), VM | Possible split |
|---|---|---|
| Siemens MR / CT | `syngo MR XA30`, `syngo MR E11`, `syngo CT VA50A`, VM 1 | name `syngo MR` / `syngo CT`, version `XA30` / `E11` / `VA50A` |
| Siemens PET / NM / XA / US | `VG80A`, `VB20B`, `VE20`, VM 1 | name from the platform (e.g. `syngo MI.PET/CT`, not in the tag), version the whole value |
| GE MR | `27`, `LX`, `MR Software release:DV26.0_R01_1725.a`, VM 3 | name `MR Software release`, version `DV26.0_R01_1725.a`; the first value is the major release, the second the platform (`LX`, `MX` ✔); confirmed example `24\MX\MR Software release:DV24.0_R01_1344.a` ✔ |
| GE CT | release names like `21BW03.25`, `23MW24.44` ✔; or internal names like `gmp_vct.42`, `revo_ct_22bc.50` ⚠, VM 1 | no clear split; version the whole value |
| Philips MR | `5.6.1`, `5.6.1.0`, VM 2 | release `5.6.1` and build `5.6.1.0`; both are versions of the same software |
| Philips CT | `INCISIVE5_1` ✔ (CT 5300 v5.1), VM 1 | name `INCISIVE` (platform), version `5_1` (= 5.1) |
| Philips US / XA | `4.1.6`, VM 1 or more ⚠ | version the whole value |
| Fujifilm CT | `0005` ✔ (SCENARIA View) | name from the Model Name, version the whole value |
| Canon | `V10.0*R002`, `V10.6SP0001E`, VM 1 | version the whole value; `*R` / `SP` is the revision / service pack |
| RT planning systems | `16.1`, `12A`, `2023B` | the product name is often in Manufacturer's Model Name (`RayStation`, `Eclipse`) |

General rules:

* `(0018,1020)` has VM `1-n`; pydicom returns a `MultiValue`. The values can be versions of **different** software (acquisition, reconstruction, gantry), or several parts of one version (Philips release and build, GE release and platform).
* If a value cannot be split, use the whole value as `has_version` and the Manufacturer's Model Name (or `"<manufacturer> software"`) as `has_name`, rather than the same string twice.


## Other DICOM attributes for the imaging device

| Attribute | Use for DICOM2SPHN |
|---|---|
| Device Serial Number `(0018,1000)` | SPHN `has_serial_number` (already read). It is often removed or replaced during de-identification. |
| Station Name `(0008,1010)` | Site-specific name of the scanner. Useful to identify a device when the serial number is missing, but it may be identifying information. |
| Institution Name `(0008,0080)`, Institutional Department Name `(0008,1040)` | The site of the device. Often removed during de-identification. |
| UDI Sequence `(0018,100A)` > Unique Device Identifier `(0018,1009)` ⚠ | Unique Device Identifier (UDI-DI and UDI-PI). Rarely filled yet, but the best source for SPHN `has_product_code` (which is now marked *Not in DICOM*). |
| Device UID `(0018,1002)`, Manufacturer's Device Class UID `(0018,100B)` ⚠ | Device identification in newer objects. |
| Modality `(0008,0060)` | Can give SPHN `has_type_code` (the kind of device, e.g. MR scanner, CT scanner), with a mapping from Modality to a SNOMED CT device code still to be made and checked against the SPHN SNOMED CT release. |
| SOP Class UID `(0008,0016)` | More reliable than Modality (e.g. RT Ion Plan vs RT Plan, Enhanced vs classic objects). |
| Magnetic Field Strength `(0018,0087)` | Separates models with the same name (e.g. `Ingenia` 1.5 T and 3.0 T). |
| Secondary Capture Device Manufacturer `(0018,1016)`, SC Device Manufacturer's Model Name `(0018,1018)`, SC Device Software Versions `(0018,1019)` | For Secondary Capture objects: the device that made the capture. |
| Date of Last Calibration `(0018,1200)`, Time of Last Calibration `(0018,1201)` | Device quality information (no SPHN attribute yet). |

### Enhanced multi-frame objects

In the Enhanced General Equipment module (Enhanced MR, Enhanced CT, Enhanced PET, Enhanced XA, …), Manufacturer, Manufacturer's Model Name, Device Serial Number and Software Versions are **Type 1** (always present). For classic objects they are Type 2 or 3 (may be empty or missing).

### Private creator tags as vendor fingerprints

If `(0008,0070)` is empty, wrong or rewritten, the private creators still show the vendor:

| Vendor | Private creator examples |
|---|---|
| Siemens | `SIEMENS CSA HEADER`, `SIEMENS MR HEADER`, `SIEMENS CT VA0  COAD`, `SIEMENS MED`; on syngo MR XA: `SIEMENS MR SDR 01`, `SIEMENS MR SDS 01` ✔ |
| GE | `GEMS_ACQU_01`, `GEMS_IDEN_01`, `GEMS_PARM_01`, `GEMS_SERS_01` |
| Philips | `Philips Imaging DD 001` ✔, `Philips MR Imaging DD 001` ✔, `Philips MR Imaging DD 006` ✔, `Philips MR Imaging DD 008` ✔ (MR R12.1), `PHILIPS MR/PART` |
| Canon / Toshiba | `CANON_MEC_MR3` ✔ / `TOSHIBA_MEC_MR3` ✔ (configurable, MR V9.0; also `CANON_MEC_MR3^10`), `TOSHIBA_MEC_1.0`, `TOSHIBA_MEC_CT3` ⚠ |
| Hitachi / Fujifilm | `HMC - CT - ID`, `Hitachi Medical Corporation` ⚠ |


## Pitfalls

1. **Case and whitespace in `(0008,0070)`.** Legacy acquisitions and rebranded releases mix capitalization and corporate suffixes (e.g. `SIEMENS` vs. `Siemens Healthineers`, `GE MEDICAL SYSTEMS` vs. `GE HealthCare`, `TOSHIBA_MEC` vs. `Canon Medical Systems`). Normalize with `.strip().upper()` before matching.
2. **Multi-valued `(0018,1020)`.** Software Versions has VM `1-n`. Scanners often encode several strings separated by a backslash (`\`), e.g. `5.7.1\5.7.1.2` on Philips MR or `27\LX\MR Software release:DV26.0_R01` on GE MR. pydicom returns these as a `MultiValue` list.
3. **Derived objects describe the workstation, not the scanner.** Series made by post-processing (Secondary Capture, reformats, perfusion maps, DICOM SEG, SR, AI results) carry the equipment of the **workstation or AI software**, for example syngo.via (`SIEMENS`), GE AW Server, Philips IntelliSpace Portal, TeraRecon, Vital Images Vitrea, Horos/OsiriX, 3D Slicer, Aidoc, or AI-Rad Companion. For such series, the SPHN ImagingDevice is not the acquisition device. Detect them with Image Type `(0008,0008)` containing `DERIVED` / `SECONDARY`, or with the SOP Class (Secondary Capture, SEG, SR).
4. **RT and ophthalmology.** For Radiation Therapy (`RTPLAN`, `RTDOSE`, `RTSTRUCT`) and Ophthalmic OCT (`OPT`), `(0008,0070)` and `(0018,1020)` often describe the **treatment planning system** or **review workstation** (Eclipse, Monaco, RayStation, MIM, HEYEX) rather than the physical machine. The treatment machine of an RT Plan is in Beam Sequence `(300A,00B0)` > Treatment Machine Name `(300A,00B2)` and its Manufacturer / Model attributes.
5. **Whole-slide imaging.** WSI DICOM is often made by a converter (e.g. wsidicomizer, a PACS or a cloud import), so the Manufacturer can be the converter instead of the scanner.
6. **De-identification.** Device Serial Number, Station Name and Institution Name are often removed or replaced by the de-identification profile; the device may then be identified only by Manufacturer + Model + Software Versions. Some de-identification tools also remove private tags, and with them the vendor fingerprints.
7. **One series, several devices.** PET/CT, SPECT/CT and PET/MR give separate series (`PT` + `CT`, `NM` + `CT`, `PT` + `MR`) with the same or different Model Names. Do not assume one device per study.


## Next steps when the target DICOM server is available

The local test archive has only a few cases, so these steps are postponed until the research/clinical DICOM server can be used:

1. **Harvest the real values.** Query the server (DICOMweb QIDO-RS with `includefield`, or reading the headers with pydicom with `stop_before_pixels=True`) and collect the distinct combinations of `Manufacturer`, `ManufacturerModelName`, `SoftwareVersions`, `Modality`, `SOPClassUID` and `MagneticFieldStrength`, with counts. Save them as a CSV next to this document.
2. **Check this document** against the harvested values: remove the ⚠ where values are confirmed, and correct the rest.
3. **Make the normalization map** (canonical vendor key) a Python dict, in the same way as the other mappings in `DataConverter` (e.g. `dicom_modality_code_dict`).
4. **Extend the software-version split** (the lookup table in [dicom_software_version_reader.py](../src/dicom2sphn/dicom_software_version_reader.py), see [Software-Version.md](Software-Version.md)) with the harvested strings, with unit tests.
5. **Decide** on `has_type_code` (Modality → SNOMED CT device code) and `has_product_code` (UDI, if any device fills it).
6. **Detect derived series** (Pitfall 3) so that the workstation is not reported as the imaging device, or is reported as a separate SPHN Software.

Until then, the test archive can be used to try the harvesting script and the parsing on the few available cases.


## Verification log (2026-12-13)

Checked online against the vendors' DICOM Conformance Statements (DCS). The PDF text was extracted with `pdftotext` and searched for `(0008,0070)`, `(0008,1090)`, `(0018,1020)` and the private creators.

| Vendor / product | Finding | Source |
|---|---|---|
| Siemens MR, syngo MR XA51A (Altea, Sola, Sola Fit, Viato.Mobile) | Manufacturer `Siemens Healthineers` in the General and Enhanced General Equipment modules; Model Name and Software Versions "set by creator"; private creators `SIEMENS MR SDR 01`, `SIEMENS MR SDS 01` | [DCS syngo MR XA51A](https://marketing.webassets.siemens-healthineers.com/58254401f96c4f32/1879ec7117fa/MR_MAGNETOM_XA51A_DICOM_Conformance_Statement.pdf) |
| Siemens MR < 1 T | Free.Max: XA40A, XA50A, XA60A, XA80A, XB10A; Free.Star: XA50A–XB10A | [Siemens DCS < 1T systems](https://www.siemens-healthineers.com/en-uk/services/it-standards/dicom-conformance-statements-magnetic-resonance/-1t-systems) |
| Siemens CT NAEOTOM Alpha | releases syngo CT VA50A, VB10A, VB20A; VB20A covers Alpha.Peak, Alpha.Pro, Alpha.Prime. Manufacturer string not checked (PDF refused, HTTP 403) | [Siemens DCS NAEOTOM Alpha](https://www.siemens-healthineers.com/en-uk/services/it-standards/dicom-conformance-statements-computed-tomography/naeotom-alpha) |
| Siemens PET | platform name "PETsyngo"; Biograph Vision Quadra VR10A, VR20A; Biograph Vision and mCT VG80A (VG85A, VG86A on some regional pages) | [Siemens DCS Molecular Imaging](https://www.siemens-healthineers.com/en-uk/services/it-standards/dicom-conformance-statements-molecular-imaging) |
| GE MR | release names (DV26–DV29, RX27–RX29, PX25–PX29, VX28–VX29, `SIGNA_LX1.MR30.x_Rxx`, `SIGNA_LX1.MR31.0_R01`, Hero `SIGNA_CX1.CX41.1`); example Software Versions `24\MX\MR Software release:DV24.0_R01_1344.a` and release `DV26.0_R03_1831.b` | [GE MR DCS index](https://www.gehealthcare.com/products/interoperability/dicom/magnetic-resonance-imaging-dicom-conformance-statements), [dcm2niix GE notes](https://github.com/rordenlab/dcm2niix/blob/master/GE/README.md) |
| GE CT | release names, e.g. Revolution Apex/Ascend `23MW24.44`, `24MW10.51`, `25BW29.7`; Revolution Ascend `21BW03.25`; Revolution Maxima `19BW15.42`; Revolution EVO / Optima CT660 `16HW45.1`, `20HW16.10`; Discovery CT750 HD `15MW42.X`. The GE PDFs could not be read (HTTP 502), so the Manufacturer and the `(0018,1020)` string are not checked | [GE CT DCS index](https://www.gehealthcare.com/en-in/products/interoperability/dicom/computed-tomography-dicom-conformance-statements) |
| Philips MR R5.7 (Achieva, Ingenia, Ingenia CX, Ambition S/X, Elition S/X) | Manufacturer "Applied value: Philips Medical Systems"; Software Versions "the release text of the original image" | [DCS MR R5.7](https://www.documents.philips.com/assets/DICOM%20Conformance%20Statement/20250331/23541efdd0ea4051a254b2b1009828ec.pdf) |
| Philips MR R12.1 (Ingenia family, Achieva dStream, MR 5300, MR 7700) | Manufacturer `Philips`; private creators `Philips Imaging DD 001`, `Philips MR Imaging DD 001`, `… DD 006`, `… DD 008` | [DCS MR R12.1](https://www.documents.philips.com/assets/DICOM%20Conformance%20Statement/20250331/735106944aa8462189b8b2b100733752.pdf), [Philips MR DCS index](https://www.usa.philips.com/healthcare/resources/support-documentation/dicom-magnetic-resonance-imaging) |
| Philips CT 5300 v5.1 | Manufacturer `Philips`, Model Name `CT 5300I`, Software Versions `INCISIVE5_1` | [DCS CT 5300I v5.1](https://www.documents.philips.com/assets/DICOM%20Conformance%20Statement/20251219/e86948fc2bf8442781c9b3b800bb23df.pdf) |
| Canon MR Vantage Orian (MRT-1550) / Galan (MRT-3020), V9.0 SP0000 and later | Manufacturer configurable: `CANON_MEC` or `TOSHIBA`; private creator `CANON_MEC_MR3` or `TOSHIBA_MEC_MR3`; Implementation Version Name `CM_MR_DCM_V3.0` / `TM_MR_DCM_V3.0`. (One table prints `"CANON_MEC_MR3"` as Manufacturer, probably a typo in the DCS) | [Canon DCS 2G985-091EN](https://www.medical.canon/Interoperability/dicom/2G985-091EN.pdf) |
| Canon CT Aquilion Serve / Serve SP / ONE, V1.3 and later | Manufacturer `Canon Medical Systems`; Model Name `Aquilion Serve` (TSX-307A), `Aquilion Serve SP` (TSX-307B), `Aquilion ONE` (TSX-308A) | [Canon DCS 2G985-097EN](https://www.medical.canon/Interoperability/dicom/2G985-097EN.pdf) |
| Fujifilm CT SCENARIA View | Manufacturer `FUJIFILM Healthcare Corporation`, Model Name `SCENARIA View`, Software Versions `0005` | [DCS SCENARIA View](https://healthcaresolutions-us.fujifilm.com/wp-content/uploads/2024/04/SCENARIA-View_DICOM-Conformance-Statement_rev01_20221025.pdf) |
| Fujifilm MR ECHELON Synergy V9.0 | the DCS lists the equipment attributes without values; vendor in the IHE statement is FUJIFILM Healthcare Corporation | [DCS ECHELON Synergy](https://healthcaresolutions-us.fujifilm.com/wp-content/uploads/2024/04/ECHELON-Synergy-DICOM-Conformance-Statement.pdf) |
| Hologic Selenia Dimensions 1.12 / 3Dimensions 2.3 | Manufacturer `HOLOGIC, Inc.`, Model Name `Selenia Dimensions` (the only value given); earlier DCS for 1.10/2.1 and 1.11/2.2 | [Hologic DCS v1.12/v2.3](https://hologic.com/sites/default/files/2023-09/Dimensions%20v1.12%20and%203Dimensions%20v2.3%20DICOM%20Conformance%20Statement%20%28RD-04751%29%20English%20Rev_001%2008-2023.pdf) |

**Not found online** (still ⚠ or unmarked): United Imaging (`UIH`; only FDA 510(k) summaries were found, no DCS), Hyperfine, the other niche vendors (Esaote, Aspect, Synaptive, Ziehm, Medtronic, Brainlab, NeuroLogica, dental CBCT, Spectrum Dynamics, Digirad, IBA, Mevion, ViewRay, Positrigo, Mediso, …), the RT vendors (Varian, Elekta, Accuray, RaySearch), ultrasound, X-ray and ophthalmology. Most of these vendors publish their DCS only on request or behind a customer login.


## Sources to verify against

* The vendors' **DICOM Conformance Statements** (each vendor publishes them per product and software version), which list the exact Manufacturer, Model Name and Software Versions values.
* [DICOM PS3.3 General Equipment module (C.7.5.1)](https://dicom.nema.org/medical/dicom/current/output/chtml/part03/sect_C.7.5.html) and [Enhanced General Equipment module (C.7.5.2)](https://dicom.nema.org/medical/dicom/current/output/chtml/part03/sect_C.7.5.2.html).
* [DICOM PS3.3 C.7.3.1.1.1 Modality](https://dicom.nema.org/medical/dicom/current/output/chtml/part03/sect_C.7.3.html#sect_C.7.3.1.1.1) for the defined terms.
* Real DICOM headers from the target server (see the next steps above).
