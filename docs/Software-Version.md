# SPHN Software: name and version from the DICOM Software Versions

The SPHN ImagingDevice links to zero or more SPHN Software, each with a `has_name` and a `has_version` (both 1:1) and an optional `has_description`. DICOM has only one attribute for this, **Software Versions** `(0018,1020)` (VM `1-n`), which mixes product names, versions and build numbers in vendor-specific forms.

The values are read in [dicom_imaging_device_reader.py](../src/dicom2sphn/dicom_imaging_device_reader.py) (`get_software_versions_from_dicom`) and split in [dicom_software_version_reader.py](../src/dicom2sphn/dicom_software_version_reader.py) (`convert_software_versions_to_name_version_list`).

## How a value is split

1. The DICOM Manufacturer `(0008,0070)` is mapped to a canonical vendor key (`SIEMENS`, `GE`, `PHILIPS`, `CANON`, `FUJIFILM`, `HOLOGIC`), with the variants and prefixes of [dicom_vendors_scanners_tag_mappings.md](dicom_vendors_scanners_tag_mappings.md#manufacturer-string-variants-normalization) (e.g. `LORAD` → `HOLOGIC`, `TOSHIBA_MEC` → `CANON`).
2. **GE MR, three values.** GE MR scanners write `<major release>\<platform>\MR Software release:<release>`, e.g. `24\LX\MR Software release:HD16.0_V02_1131.a`. These three values describe one software and become **one** SPHN Software: name `MR Software`, version `HD16.0_V02_1131.a`, description `Major release 24, platform LX`.
3. Otherwise **every value** is matched against the lookup table below; the first matching pattern wins. A pattern with a vendor key is only used when the Manufacturer maps to that key.
4. A value that matches **no pattern** is used as both the name and the version (as before). A name that only says "version" (`Version`, `Release`, `V`, ...) is not accepted, so `Version 1.4.1` also keeps the whole value.
5. Identical (name, version, description) results are kept once.

## Lookup table

| Vendor | Pattern | Example value | Name | Version |
|---|---|---|---|---|
| any | `syngo MR`, `syngo CT`, `syngo MI.PET/CT`, `syngo MI.SPECT`, `syngo MI`, `syngo.via`, `syngo.PET&CT Oncology` followed by a version | `syngo MR B17`, `syngo MR 2004V 4VB11D`, `syngo CT VA48A` | `syngo MR`, `syngo MR`, `syngo CT` | `B17`, `2004V 4VB11D`, `VA48A` |
| `SIEMENS` | `PET/CT` + year and letter | `PET/CT 2007C` | `PET/CT` | `2007C` |
| `GE` | `MR Software release:<release>` (single value) | `MR Software release:DV24.0_R01_1344.a` | `MR Software` | `DV24.0_R01_1344.a` |
| `GE` | `LightSpeedApps<version>` | `LightSpeedApps308I.2_H3.1M5` | `LightSpeedApps` | `308I.2_H3.1M5` |
| `GE` | build name + `.` + build number | `gmp_vct.42`, `dm09_dvctsp1.23`, `revo_ct_21a.33` | `gmp_vct`, `dm09_dvctsp1`, `revo_ct_21a` | `42`, `23`, `33` |
| any | `<name> VERSION <version>` | `Ads Application Package VERSION ADS_28.4` | `Ads Application Package` | `ADS_28.4` |
| any | `<name>:<version>` | `AWS:MAMMODROC_3_4_1_8`, `PXCM:1.4.0.7` (Hologic/Lorad Selenia) | `AWS`, `PXCM` | `MAMMODROC_3_4_1_8`, `1.4.0.7` |
| any | `<name without digits> [V]<dotted version>` | `Workstation 3.2.1`, `Viewer V2.0.1` | `Workstation`, `Viewer` | `3.2.1`, `2.0.1` |

The table is `SOFTWARE_VERSION_PATTERNS` in [dicom_software_version_reader.py](../src/dicom2sphn/dicom_software_version_reader.py). To add a pattern, add a `SoftwareVersionPattern(vendor_key, regex, name, example)` before the more general entries; the regex needs a group `version` and, if no fixed name is given, a group `name`.

## Values that keep the whole string

Values that contain only a version, without a recognizable product name, are not split, because the name is not in the tag. In the test data these are, for example:

| Manufacturer | Values |
|---|---|
| GE MR (single value) | `09`, `11`, `220` |
| GE CT release | `07MW11.10`, `09MW08.11`, `08BW44.1`, `LightSpeedverrel` |
| GE PET | `41.04`, `36.14` |
| Siemens | `VA47C`, `VB10B`, `VC10C`, `Vds6.0`; CPS (PET) `PS4.1` |
| Philips | `3.2.1\3.2.1.0`, `2.3.0`, `Version 1.4.1` |
| Canon / Toshiba | `V9.50*R240`, `V3.30ER001` |
| Others | `4.1.0.204` (Confirma), `5.7.712.4035` (Carestream), `ee9711c` (dcmqi git hash), `100.80.210.064` (SonoSite) |

Possible later improvements (see also [dicom_vendors_scanners_tag_mappings.md](dicom_vendors_scanners_tag_mappings.md#software-versions-00181020-patterns-per-vendor)):

* use the Manufacturer's Model Name, or `"<manufacturer> software"`, as the name for these version-only values;
* combine Philips release and build (`3.2.1\3.2.1.0`) into one SPHN Software;
* give derived series (Secondary Capture, SEG, workstation software such as syngo.via) a separate treatment.

## Result in the test data (97 patients)

Of the 103 distinct (Manufacturer, Model Name, Software Versions) combinations in the output of the 97 test patients, 46 are (partly) split: the table splits the Siemens `syngo` values, the GE MR releases (combined into one SPHN Software instead of three), the GE CT `LightSpeedApps` and build names, the GE `VERSION` value, the Lorad `<name>:<version>` values and the syngo.via value. The other values keep the whole string as name and version.
