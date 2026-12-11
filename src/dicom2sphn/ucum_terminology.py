"""
ucum_terminology.py:
    Part of the example dicom2sphn package.
    It contains the UCUMTerminology class, which holds the UCUM units of the SPHN UCUM release (e.g. sphn_ucum_2026-1.ttl),
    and the functions to convert a UCUM code (e.g. "mm2/s") to the identifier of the SPHN UCUM unit (e.g. "mm2pers").
"""
import re
from pathlib import Path

# The SPHN UCUM identifier is the UCUM code with its special characters written out, e.g.:
#   "mm2/s" -> "mm2pers", "[hnsf'U]" -> "sblhnsfapoUsbr", "10*3/uL" -> "10exp3peruL", "%" -> "percent"
# (checked against all 1011 units of the SPHN UCUM release 2026-1)
_SPHN_UCUM_CHARACTER_ENCODING: dict[str, str] = {
    ".": "dot",
    "/": "per",
    "*": "exp",
    "[": "sbl",
    "]": "sbr",
    "{": "cbl",
    "}": "cbr",
    "(": "rbl",
    ")": "rbr",
    "'": "apo",
    "%": "percent",
    "#": "nb",
    " ": "",
}

_UCUM_UNIT_PATTERN = re.compile(r'^ucum:(\S+)\s+a\s+rdfs:Class\s*;\s*\n\s*rdfs:label\s+"((?:[^"\\]|\\.)*)"', re.MULTILINE)
_UCUM_COMMENT_PATTERN = re.compile(r'^ucum:(\S+)\s+a\s+rdfs:Class\s*;\s*\n\s*rdfs:label\s+"(?:[^"\\]|\\.)*"\s*;\s*\n\s*rdfs:comment\s+"((?:[^"\\]|\\.)*)"', re.MULTILINE)

# The UCUM liter: "l" and "L" are the same unit in UCUM (e.g. "ml" and "mL"), as a symbol of its own or with a prefix
_UCUM_LITER_LOWER_CASE_PATTERN = re.compile(r"(?<![A-Za-z])([dcmunp]?)l(?![A-Za-z])")
_UCUM_LITER_UPPER_CASE_PATTERN = re.compile(r"(?<![A-Za-z])([dcmunp]?)L(?![A-Za-z])")

# UCUM annotations, e.g. "{counts}" or "{SUVbw}": they have no meaning for the unit itself (a lone annotation is the unit 1)
_UCUM_ANNOTATION_PATTERN = re.compile(r"\{[^}]*\}")


#
# Edwin 2026-12-11
#
def encode_ucum_code_to_sphn_identifier(ucum_code: str) -> str:
    """
    Returns the SPHN UCUM identifier of a UCUM code, e.g. "mm2/s" -> "mm2pers", "[hnsf'U]" -> "sblhnsfapoUsbr"
    """
    assert isinstance(ucum_code, str)
    return "".join(_SPHN_UCUM_CHARACTER_ENCODING.get(character, character) for character in ucum_code)


#
# Edwin 2026-12-11
#
def get_ucum_code_variants(ucum_code: str) -> list[str]:
    """
    Returns the UCUM code and its equivalent spellings, in the order in which they are tried:
        1. the UCUM code itself, e.g. "Bq/ml" ("ppm", as written in DICOM, is read as "[ppm]")
        2. with the liter written as "L" or as "l", e.g. "Bq/mL" (the same unit in UCUM)
        3. without annotations, e.g. "g/ml{SUVbw}" -> "g/ml", and again with "L" or "l", e.g. "g/mL"
    """
    assert isinstance(ucum_code, str)

    variants: list[str] = []

    def add(code: str) -> None:
        if len(code) > 0 and code not in variants:
            variants.append(code)

    # "ppm" (as written in DICOM CID 7181) is "[ppm]" in UCUM
    if ucum_code == "ppm":
        ucum_code = "[ppm]"

    without_annotations = _UCUM_ANNOTATION_PATTERN.sub("", ucum_code)

    for code in (ucum_code, without_annotations):
        add(code)
        add(_UCUM_LITER_LOWER_CASE_PATTERN.sub(r"\1L", code))
        add(_UCUM_LITER_UPPER_CASE_PATTERN.sub(r"\1l", code))

    return variants


#
# The UCUM terminology class: the units of the SPHN UCUM release.
#
# The SPHN UCUM release is a small Turtle file (about 1000 units): every unit is an rdfs:Class with the SPHN UCUM
# identifier as local name, the UCUM code as rdfs:label and a description as rdfs:comment, e.g.:
#   ucum:mm2pers a rdfs:Class ; rdfs:label "mm2/s" ; rdfs:comment "square millimeter per second" ; rdfs:subClassOf ucum:UCUM .
#
class UCUMTerminology:

    _file_path: Path
    _identifier_by_ucum_code: dict[str, str]
    _ucum_code_by_identifier: dict[str, str]
    _comment_by_identifier: dict[str, str]

    def __init__(self, ucum_file_path: Path):
        """
        Initializes the instance by reading the SPHN UCUM Turtle file
        """
        # Checks
        assert isinstance(ucum_file_path, Path)
        assert ucum_file_path.is_file()

        text = ucum_file_path.read_text(encoding="utf-8")

        self._identifier_by_ucum_code = {}
        self._ucum_code_by_identifier = {}
        for identifier, ucum_code in _UCUM_UNIT_PATTERN.findall(text):
            self._identifier_by_ucum_code[ucum_code] = identifier
            self._ucum_code_by_identifier[identifier] = ucum_code

        self._comment_by_identifier = dict(_UCUM_COMMENT_PATTERN.findall(text))

        if len(self._identifier_by_ucum_code) == 0:
            raise ValueError(f"No UCUM units found in the file '{ucum_file_path}'. Please check the file path and content.")

        self._file_path = ucum_file_path

    # -----------------------------------------------------------------------------------------------------------------
    # Public functions
    # -----------------------------------------------------------------------------------------------------------------

    def get_number_of_units(self) -> int:
        """
        Returns the number of units
        """
        return len(self._identifier_by_ucum_code)

    def has_identifier(self, identifier: str) -> bool:
        """
        Checks if the SPHN UCUM identifier (e.g. "mm2pers") is a unit of the SPHN UCUM release
        """
        return identifier in self._ucum_code_by_identifier

    def get_comment(self, identifier: str) -> str|None:
        """
        Returns the description of the unit, e.g. "square millimeter per second", or None if unknown
        """
        return self._comment_by_identifier.get(identifier, None)

    def find_unit(self, ucum_code: str) -> tuple[str, str]|None:
        """
        Returns the (SPHN UCUM identifier, UCUM code) of the unit of the SPHN UCUM release that matches the UCUM code,
            trying its equivalent spellings (see get_ucum_code_variants()), or None if there is none.
        Example: "Bq/ml" -> ("BqpermL", "Bq/mL")
        """
        for variant in get_ucum_code_variants(ucum_code):
            identifier = self._identifier_by_ucum_code.get(variant, None)
            if identifier is not None:
                return (identifier, variant)
        return None
