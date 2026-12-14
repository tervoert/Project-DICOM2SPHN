"""
dicom_software_version_reader.py:
    Part of the example dicom2sphn package.
    It contains the functions that split the values of the DICOM Software Versions (0018,1020) into the name
    and the version of the SPHN Software of the SPHN ImagingDevice, using a lookup table of known patterns.
    A value that matches no pattern is used as both name and version.
    See docs/Software-Version.md.
"""
import re
from typing import NamedTuple

from .context import Context
from .tools import is_valid_string


# -----------------------------------------------------------------------------------------------------------------
# Types
# -----------------------------------------------------------------------------------------------------------------

#
# Edwin 2026-12-13
#
class SoftwareNameVersion(NamedTuple):
    """ The name, version and optional description of one SPHN Software """
    name: str
    version: str
    description: str|None = None


# -----------------------------------------------------------------------------------------------------------------
# Manufacturer (0008,0070) normalization
# -----------------------------------------------------------------------------------------------------------------

# Canonical vendor key -> known Manufacturer (0008,0070) strings, compared after .strip().upper().
# See "Manufacturer string variants (normalization)" in docs/dicom_vendors_scanners_tag_mappings.md.
MANUFACTURER_VARIANTS: dict[str, tuple[str, ...]] = {
    "SIEMENS":  ("SIEMENS", "SIEMENS HEALTHINEERS", "SIEMENS HEALTHCARE GMBH", "SIEMENS MEDICAL SOLUTIONS",
                 "SIEMENS MEDICAL SOLUTIONS USA", "CTI", "CPS"),
    "GE":       ("GE MEDICAL SYSTEMS", "GE HEALTHCARE", "GE VINGMED ULTRASOUND", "GE OEC MEDICAL SYSTEMS", "GE LUNAR"),
    "PHILIPS":  ("PHILIPS", "PHILIPS MEDICAL SYSTEMS", "PHILIPS HEALTHCARE", "PMS", "PHILIPS ULTRASOUND", "ATL", "ADAC"),
    "CANON":    ("CANON MEDICAL SYSTEMS", "CANON_MEC", "TOSHIBA", "TOSHIBA_MEC", "TOSHIBA MEDICAL SYSTEMS"),
    "FUJIFILM": ("FUJIFILM HEALTHCARE", "FUJIFILM CORPORATION", "FUJIFILM SONOSITE", "HITACHI", "HITACHI MEDICAL CORPORATION"),
    "HOLOGIC":  ("HOLOGIC", "HOLOGIC, INC.", "LORAD", "SUPERSONIC IMAGINE"),
}

# Canonical vendor key -> prefixes of Manufacturer strings (e.g. "GE Healthcare Austria GmbH & Co OG",
# "Philips Medical Systems (Netherlands)")
MANUFACTURER_PREFIXES: dict[str, tuple[str, ...]] = {
    "SIEMENS":  ("SIEMENS ",),
    "GE":       ("GE ",),
    "PHILIPS":  ("PHILIPS ",),
    "CANON":    ("CANON MEDICAL", "TOSHIBA "),
    "FUJIFILM": ("FUJIFILM ", "HITACHI "),
    "HOLOGIC":  ("HOLOGIC ",),
}


# -----------------------------------------------------------------------------------------------------------------
# Lookup table of known Software Versions (0018,1020) patterns
# -----------------------------------------------------------------------------------------------------------------

#
# Edwin 2026-12-13
#
class SoftwareVersionPattern(NamedTuple):
    """ One entry of the lookup table """
    vendor_key: str|None        # Canonical vendor key that must match, or None for any manufacturer
    regex: re.Pattern           # Must have a group 'version' and, if name is None, a group 'name'
    name: str|None              # Fixed software name, or None to use the group 'name'
    example: str                # Example value, for the documentation and the tests

# The first matching pattern wins, so put the specific ones first.
SOFTWARE_VERSION_PATTERNS: list[SoftwareVersionPattern] = [

    # Siemens syngo platform: "syngo MR B17", "syngo MR 2004V 4VB11D", "syngo CT 2007S", "syngo CT VA48A",
    # "syngo.PET&CT Oncology 3.8.1607.1102". The Manufacturer is sometimes empty, so any manufacturer is accepted.
    SoftwareVersionPattern(
        None,
        re.compile(r"^(?P<name>syngo(?: MR| CT| MI\.PET/CT| MI\.SPECT| MI|\.via|\.PET&CT Oncology))\s+(?P<version>\S.*)$"),
        None,
        "syngo MR B17"),

    # Siemens PET/CT (older Biograph, model "1080"): "PET/CT 2007C"
    SoftwareVersionPattern(
        "SIEMENS",
        re.compile(r"^(?P<name>PET/CT)\s+(?P<version>\d{4}[A-Z])$"),
        None,
        "PET/CT 2007C"),

    # GE MR: "MR Software release:HD16.0_V02_1131.a" (the major release and platform values of the same
    # tag are handled by combine_ge_mr_software_versions)
    SoftwareVersionPattern(
        "GE",
        re.compile(r"^MR Software release\s*:\s*(?P<version>\S+)$"),
        "MR Software",
        "MR Software release:DV24.0_R01_1344.a"),

    # GE CT (LightSpeed): "LightSpeedApps308I.2_H3.1M5"
    SoftwareVersionPattern(
        "GE",
        re.compile(r"^(?P<name>LightSpeedApps)(?P<version>\d\S*)$"),
        None,
        "LightSpeedApps308I.2_H3.1M5"),

    # GE CT and PET build names: "gmp_vct.42", "dm09_dvctsp1.23", "pet_columbia_digital.30", "revo_ct_21a.33",
    # "coreload.118": the build name and the build number
    SoftwareVersionPattern(
        "GE",
        re.compile(r"^(?P<name>[A-Za-z][\w.]*[A-Za-z_][\w]*)\.(?P<version>\d+)$"),
        None,
        "gmp_vct.42"),

    # Any vendor: "<name> VERSION <version>", e.g. "Ads Application Package VERSION ADS_28.4"
    SoftwareVersionPattern(
        None,
        re.compile(r"^(?P<name>\S.*?)\s+VERSION\s*:?\s*(?P<version>\S.*)$", re.IGNORECASE),
        None,
        "Ads Application Package VERSION ADS_28.4"),

    # Any vendor: "<name>:<version>", e.g. "AWS:MAMMODROC_3_4_1_8", "PXCM:1.4.0.7", "ARR:1.7.3.10", "IP:4.9.0"
    # (Hologic/Lorad Selenia)
    SoftwareVersionPattern(
        None,
        re.compile(r"^(?P<name>[A-Za-z][A-Za-z0-9 ._/&-]*?)\s*:\s*(?P<version>\S.*)$"),
        None,
        "PXCM:1.4.0.7"),

    # Any vendor: "<name without digits> <dotted version>", e.g. "Workstation 3.2.1" or "Viewer V2.0.1"
    SoftwareVersionPattern(
        None,
        re.compile(r"^(?P<name>[A-Za-z][^\d]*?)\s+[Vv]?(?P<version>\d+(?:\.\d+)+\S*)$"),
        None,
        "Workstation 3.2.1"),
]

# Names that only say "version" are not software names ("Version 1.4.1")
NOT_A_SOFTWARE_NAME = {"VERSION", "VER", "VER.", "V", "V.", "RELEASE", "REL", "REL.", "REV", "REV.", "REVISION", "SOFTWARE", "SW"}

# GE MR writes Software Versions with VM 3: major release, platform and the full release,
# e.g. "24\LX\MR Software release:HD16.0_V02_1131.a"
GE_MR_MAJOR_RELEASE_REGEX = re.compile(r"^\d{1,3}$")
GE_MR_PLATFORM_REGEX = re.compile(r"^[A-Z]{2}$")
GE_MR_RELEASE_REGEX = re.compile(r"^MR Software release\s*:\s*(?P<version>\S+)$")


# -----------------------------------------------------------------------------------------------------------------
# Public functions
# -----------------------------------------------------------------------------------------------------------------

#
# Edwin 2026-12-13
#
def get_canonical_vendor_key(manufacturer_name: str|None) -> str|None:
    """
    Returns the canonical vendor key (e.g. "GE", "SIEMENS") of a DICOM Manufacturer (0008,0070), or None if unknown
        - manufacturer_name: The value of the DICOM Manufacturer tag, or None
    """
    if manufacturer_name is None:
        return None

    assert isinstance(manufacturer_name, str)

    manufacturer_upper = manufacturer_name.strip().upper()

    if not manufacturer_upper:
        return None

    for vendor_key, variants in MANUFACTURER_VARIANTS.items():
        if manufacturer_upper in variants:
            return vendor_key

    for vendor_key, prefixes in MANUFACTURER_PREFIXES.items():
        if manufacturer_upper.startswith(prefixes):
            return vendor_key

    return None


#
# Edwin 2026-12-13
#
def split_software_version(software_version: str, vendor_key: str|None) -> SoftwareNameVersion|None:
    """
    Splits one Software Versions value into a name and a version with the lookup table.
    Returns None if no pattern matches.
        - software_version: One value of the DICOM Software Versions tag
        - vendor_key: The canonical vendor key of the Manufacturer, or None
    """
    assert is_valid_string(software_version)
    assert vendor_key is None or is_valid_string(vendor_key)

    for pattern in SOFTWARE_VERSION_PATTERNS:

        if pattern.vendor_key is not None and pattern.vendor_key != vendor_key:
            continue

        match = pattern.regex.match(software_version)
        if match is None:
            continue

        name = pattern.name if pattern.name is not None else match.group("name")
        version = match.group("version")

        name = name.strip().rstrip(":;,-_/ ") if name is not None else ""
        version = version.strip() if version is not None else ""

        if not is_valid_string(name) or not is_valid_string(version):
            continue

        if name.upper() in NOT_A_SOFTWARE_NAME:
            continue

        return SoftwareNameVersion(name=name, version=version)

    return None


#
# Edwin 2026-12-13
#
def combine_ge_mr_software_versions(software_versions_list: list[str], vendor_key: str|None) -> SoftwareNameVersion|None:
    """
    Combines the GE MR Software Versions "<major release>\\<platform>\\MR Software release:<release>"
    (e.g. "24\\LX\\MR Software release:HD16.0_V02_1131.a") into one SPHN Software.
    Returns None if the values do not have this form.
        - software_versions_list: The values of the DICOM Software Versions tag
        - vendor_key: The canonical vendor key of the Manufacturer, or None
    """
    if vendor_key != "GE" or len(software_versions_list) != 3:
        return None

    major_release, platform, release = software_versions_list

    if GE_MR_MAJOR_RELEASE_REGEX.match(major_release) is None or GE_MR_PLATFORM_REGEX.match(platform) is None:
        return None

    match = GE_MR_RELEASE_REGEX.match(release)
    if match is None:
        return None

    return SoftwareNameVersion(
        name="MR Software",
        version=match.group("version"),
        description=f"Major release {major_release}, platform {platform}"
    )


#
# Edwin 2026-12-13
#
def convert_software_versions_to_name_version_list(software_versions_list: list[str], manufacturer_name: str|None,
                                                   context: Context, indent: int=0) -> list[SoftwareNameVersion]:
    """
    Converts the values of the DICOM Software Versions (0018,1020) into a list of software names and versions.
    A value that matches a known pattern is split into a name and a version; any other value is used
    as both the name and the version.
        - software_versions_list: The values of the DICOM Software Versions tag
        - manufacturer_name: The value of the DICOM Manufacturer tag, or None
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """
    # Check
    assert isinstance(software_versions_list, list) and all(is_valid_string(value) for value in software_versions_list)
    assert manufacturer_name is None or isinstance(manufacturer_name, str)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    vendor_key = get_canonical_vendor_key(manufacturer_name)

    # GE MR: the three values describe one software
    combined = combine_ge_mr_software_versions(software_versions_list, vendor_key)
    if combined is not None:
        logger.debug(" "*(indent+0) + f"SoftwareVersions {software_versions_list} combined into name '{combined.name}', "
                                      f"version '{combined.version}', description '{combined.description}'")
        return [combined]

    name_version_list = []

    for software_version in software_versions_list:

        name_version = split_software_version(software_version, vendor_key)

        if name_version is not None:
            logger.debug(" "*(indent+0) + f"SoftwareVersion '{software_version}' split into name '{name_version.name}' "
                                          f"and version '{name_version.version}'")
        else:
            logger.debug(" "*(indent+0) + f"SoftwareVersion '{software_version}' matches no known pattern, "
                                          "it is used as both name and version")
            name_version = SoftwareNameVersion(name=software_version, version=software_version)

        if name_version not in name_version_list:
            name_version_list.append(name_version)

    return name_version_list
