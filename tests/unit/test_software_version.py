"""The split of the Software Versions (0018,1020) into the name and the version of the SPHN Software
(dicom_software_version_reader)."""
import pytest
from synthetic import dataset

from dicom2sphn.dicom_imaging_device_reader import (
    get_imaging_device_metadata_from_dicom,
)
from dicom2sphn.dicom_software_version_reader import (
    SOFTWARE_VERSION_PATTERNS,
    convert_software_versions_to_name_version_list,
    get_canonical_vendor_key,
    split_software_version,
)


def same(value: str) -> tuple[str, str, None]:
    """The name and the version are both the value"""
    return value, value, None


# (manufacturer, values, expected [(name, version, description)])
CASES = [
    # All combinations found in the outputs of the test patients
    ("GE MEDICAL SYSTEMS", ["09"], [same("09")]),
    ("SIEMENS", ["syngo MR B17"], [("syngo MR", "B17", None)]),
    ("GE MEDICAL SYSTEMS", ["24", "LX", "MR Software release:HD16.0_V02_1131.a"], [("MR Software", "HD16.0_V02_1131.a", "Major release 24, platform LX")]),
    ("GE MEDICAL SYSTEMS", ["15", "LX", "MR Software release:15.0_M4A_0947.a"], [("MR Software", "15.0_M4A_0947.a", "Major release 15, platform LX")]),
    ("GE MEDICAL SYSTEMS", ["07MW11.10"], [same("07MW11.10")]),
    ("SIEMENS", ["syngo MR 2004V 4VB11D"], [("syngo MR", "2004V 4VB11D", None)]),
    ("GE MEDICAL SYSTEMS", ["dm09_dvctsp1.23"], [("dm09_dvctsp1", "23", None)]),
    ("SIEMENS", ["syngo CT 2007S"], [("syngo CT", "2007S", None)]),
    ("Confirma Inc.", ["4.1.0.204"], [same("4.1.0.204")]),
    (None, ["syngo CT VA48A"], [("syngo CT", "VA48A", None)]),
    ("Philips Medical Systems", ["3.2.1", "3.2.1.0"], [same("3.2.1"), same("3.2.1.0")]),
    ("GE MEDICAL SYSTEMS", ["LightSpeedApps308I.2_H3.1M5"], [("LightSpeedApps", "308I.2_H3.1M5", None)]),
    ("SIEMENS", ["VA47C"], [same("VA47C")]),
    ("TOSHIBA_MEC", ["V9.50*R240"], [same("V9.50*R240")]),
    ("GE MEDICAL SYSTEMS", ["220"], [same("220")]),
    ("GE MEDICAL SYSTEMS", ["LightSpeedverrel"], [same("LightSpeedverrel")]),
    ("CPS", ["PS4.1"], [same("PS4.1")]),
    (None, ["qin.3"], [same("qin.3")]),   # No manufacturer: the GE rule is not used
    ("GE MEDICAL SYSTEMS", ["qin.3"], [("qin", "3", None)]),
    ("GE MEDICAL SYSTEMS", ["pet_columbia_digital.30"], [("pet_columbia_digital", "30", None)]),
    ("GE MEDICAL SYSTEMS", ["PET_digital.30"], [("PET_digital", "30", None)]),
    ("GE MEDICAL SYSTEMS", ["41.04"], [same("41.04")]),
    ("GE MEDICAL SYSTEMS", ["gmp_vct.42"], [("gmp_vct", "42", None)]),
    ("GE MEDICAL SYSTEMS", ["coreload.118"], [("coreload", "118", None)]),
    ("GE MEDICAL SYSTEMS", ["rt_bjcl.4"], [("rt_bjcl", "4", None)]),
    ("GE MEDICAL SYSTEMS", ["revo_ct_21a.33"], [("revo_ct_21a", "33", None)]),
    ("GE MEDICAL SYSTEMS", ["revo_1.5_m3d.9"], [("revo_1.5_m3d", "9", None)]),
    ("TOSHIBA", ["V3.30ER001"], [same("V3.30ER001")]),
    ("LORAD", ["AWS:MAMMODROC_3_4_1_8", "PXCM:1.4.0.7", "ARR:1.7.3.10", "IP:4.9.0"],
     [("AWS", "MAMMODROC_3_4_1_8", None), ("PXCM", "1.4.0.7", None), ("ARR", "1.7.3.10", None), ("IP", "4.9.0", None)]),
    ("CARESTREAM HEALTH", ["5.7.712.4035"], [same("5.7.712.4035")]),
    ("SIEMENS", ["PET/CT 2007C"], [("PET/CT", "2007C", None)]),
    ("QIICR", ["ee9711c"], [same("ee9711c")]),
    ("Philips Medical Systems (Netherlands)", ["7.2.1", "5.3.1", "2.0"], [same("7.2.1"), same("5.3.1"), same("2.0")]),
    (None, ["syngo.PET&CT Oncology 3.8.1607.1102"], [("syngo.PET&CT Oncology", "3.8.1607.1102", None)]),
    ("GE MEDICAL SYSTEMS", ["Ads Application Package VERSION ADS_28.4"], [("Ads Application Package", "ADS_28.4", None)]),
    ("Philips Medical Systems", ["Version 1.4.1"], [same("Version 1.4.1")]),
    ("SonoSite, Inc.", ["100.80.210.064"], [same("100.80.210.064")]),
    ("SIEMENS", ["Vds6.0"], [same("Vds6.0")]),
    ("Siemens", ["VA40C"], [same("VA40C")]),
    # Synthetic
    ("GE HealthCare", ["24", "MX", "MR Software release:DV24.0_R01_1344.a"], [("MR Software", "DV24.0_R01_1344.a", "Major release 24, platform MX")]),
    ("SIEMENS", ["MR Software release:DV24.0_R01_1344.a"], [("MR Software release", "DV24.0_R01_1344.a", None)]),   # Not GE: name:version
    ("GE MEDICAL SYSTEMS", ["24", "LX"], [same("24"), same("LX")]),   # Not the full triple
    ("Siemens Healthineers", ["syngo MR XA30"], [("syngo MR", "XA30", None)]),
    ("ACME", ["Workstation 3.2.1"], [("Workstation", "3.2.1", None)]),
    ("ACME", ["Viewer V2.0.1"], [("Viewer", "2.0.1", None)]),
    ("ACME", ["Release: 2.1"], [same("Release: 2.1")]),
    ("ACME", ["1.0", "1.0"], [same("1.0")]),   # Duplicates removed
]


@pytest.mark.parametrize(("manufacturer", "values", "expected"), CASES, ids=[f"{m} {v}" for m, v, _ in CASES])
def test_split(context, manufacturer, values, expected):
    assert [tuple(x) for x in convert_software_versions_to_name_version_list(values, manufacturer, context)] == expected


@pytest.mark.parametrize(("manufacturer", "key"), [
    ("GE MEDICAL SYSTEMS", "GE"), ("GE Healthcare Austria GmbH & Co OG", "GE"), (" siemens ", "SIEMENS"),
    ("Philips Medical Systems (Netherlands)", "PHILIPS"), ("LORAD", "HOLOGIC"), ("TOSHIBA_MEC", "CANON"),
    ("GEMINI", None), ("", None), (None, None)])
def test_vendor_key(manufacturer, key):
    assert get_canonical_vendor_key(manufacturer) == key


@pytest.mark.parametrize("pattern", SOFTWARE_VERSION_PATTERNS, ids=[p.example for p in SOFTWARE_VERSION_PATTERNS])
def test_pattern_matches_its_example(pattern):
    assert split_software_version(pattern.example, pattern.vendor_key) is not None


def test_through_the_imaging_device_reader(context):
    store = context.data_store
    store.manufacturer_name = None
    store.manufacturer_model_name = None
    store.device_serial_number = None
    store.software_list = None
    ds = dataset(Manufacturer="GE MEDICAL SYSTEMS", ManufacturerModelName="Signa HDxt",
                 SoftwareVersions=["24", "LX", "MR Software release:HD16.0_V02_1131.a"])
    get_imaging_device_metadata_from_dicom(ds, context)
    assert len(store.software_list) == 1
    software = store.software_list[0]
    assert (software.has_name, software.has_version, software.has_description) == ("MR Software", "HD16.0_V02_1131.a", "Major release 24, platform LX")
