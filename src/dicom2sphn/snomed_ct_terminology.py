"""
snomed_ct_terminology.py:
    Part of the example dicom2sphn package.
    It contains the SNOMEDCTTerminology class, which holds the concept hierarchy of the SPHN SNOMED CT release
    (e.g. snomed-ct-CH-20251207.ttl) and provides methods to check codes against it.
"""
import re
from pathlib import Path

# SNOMED CT 123037004 | Body structure (body structure) |
SNOMED_CT_BODY_STRUCTURE_CODE = "123037004"

_SNOMED_ID_PATTERN = re.compile(r"snomed:(\d+)")
_LABEL_PATTERN = re.compile(r'"(.*)"@en')
_VERSION_PATTERN = re.compile(r"owl:versionIRI\s+snomed-version:(\d+)")


#
# The SNOMED CT terminology class: the concept hierarchy (named parents) and labels of the SPHN SNOMED CT release.
#
# The SPHN release is a Turtle file of about 600 MB. Parsing it into an rdflib Graph takes many minutes and several GB of
# memory, so the file is read line by line instead, keeping only what is needed for the checks: for each concept its
# rdfs:label and its named parents (rdfs:subClassOf snomed:X , snomed:Y). The anonymous class expressions
# (rdfs:subClassOf [ ... ], owl:equivalentClass [ ... ]) are skipped.
# The SPHN release contains only the active concepts: a code that is not in it is inactive or unknown.
#
class SNOMEDCTTerminology:

    _file_path: Path
    _version: str|None
    _parents: dict[str, tuple[str, ...]]
    _labels: dict[str, str]
    _descendant_cache: dict[tuple[str, str], bool]

    def __init__(self, snomed_ct_file_path: Path):
        """
        Initializes the instance by reading the SNOMED CT Turtle file
        """
        # Checks
        assert isinstance(snomed_ct_file_path, Path)
        assert snomed_ct_file_path.is_file()

        parents: dict[str, list[str]] = {}
        labels: dict[str, str] = {}
        version: str|None = None

        subject: str|None = None
        in_subclass_list = False

        with snomed_ct_file_path.open(encoding="utf-8") as file:
            for line in file:

                # A new concept: "snomed:12345  rdf:type  owl:Class ;"
                if line.startswith("snomed:"):
                    match = _SNOMED_ID_PATTERN.match(line)
                    assert match is not None
                    subject = match.group(1)
                    parents.setdefault(subject, [])
                    in_subclass_list = False
                    line = line[match.end():]

                # Another subject (e.g. the owl:Ontology with its owl:versionIRI)
                elif line.startswith("<"):
                    subject = None
                    in_subclass_list = False

                stripped = line.strip()

                if version is None and "owl:versionIRI" in stripped:
                    match = _VERSION_PATTERN.search(stripped)
                    if match is not None:
                        version = match.group(1)

                if subject is None:
                    continue

                if stripped.startswith("rdfs:label"):
                    match = _LABEL_PATTERN.search(stripped)
                    if match is not None:
                        labels[subject] = match.group(1)
                    in_subclass_list = False
                    continue

                if stripped.startswith("rdfs:subClassOf"):
                    rest = stripped[len("rdfs:subClassOf"):].strip()
                    # Skip the anonymous class expressions
                    if rest.startswith("["):
                        in_subclass_list = False
                        continue
                    parents[subject] += _SNOMED_ID_PATTERN.findall(rest.split(";")[0])
                    in_subclass_list = not rest.endswith((";", "."))
                    continue

                # The continuation of a list of named parents on the next line(s)
                if in_subclass_list:
                    parents[subject] += _SNOMED_ID_PATTERN.findall(stripped.split(";")[0])
                    in_subclass_list = not stripped.endswith((";", "."))

        if len(parents) == 0:
            raise ValueError(f"No SNOMED CT concepts found in the file '{snomed_ct_file_path}'. Please check the file path and content.")

        self._file_path = snomed_ct_file_path
        self._version = version
        self._parents = {code: tuple(code_parents) for code, code_parents in parents.items()}
        self._labels = labels
        self._descendant_cache = {}

    # -----------------------------------------------------------------------------------------------------------------
    # Public functions
    # -----------------------------------------------------------------------------------------------------------------

    def get_version(self) -> str|None:
        """
        Returns the version of the SNOMED CT release (e.g. "20251207"), or None if not found
        """
        return self._version

    def get_number_of_concepts(self) -> int:
        """
        Returns the number of (active) concepts
        """
        return len(self._parents)

    def has_concept(self, code: str) -> bool:
        """
        Checks if the code is an (active) concept of the SNOMED CT release
        """
        return code in self._parents

    def get_label(self, code: str) -> str|None:
        """
        Returns the label of the code, e.g. "Structure of abdomen (body structure)", or None if unknown
        """
        return self._labels.get(code, None)

    def is_descendant_of(self, code: str, ancestor_code: str, include_self: bool=True) -> bool:
        """
        Checks if the code is a descendant (subclass) of the ancestor code, following the named parents
        Parameters:
            - code: The SNOMED CT code to check
            - ancestor_code: The SNOMED CT code of the ancestor
            - include_self: Whether the ancestor code itself counts as a descendant (default is True)
        """
        if code == ancestor_code:
            return include_self and self.has_concept(code)

        key = (code, ancestor_code)
        if key in self._descendant_cache:
            return self._descendant_cache[key]

        # Search upwards through the named parents
        result = False
        visited: set[str] = {code}
        to_visit: list[str] = [code]
        while len(to_visit) > 0 and not result:
            current = to_visit.pop()
            for parent in self._parents.get(current, ()):
                if parent == ancestor_code:
                    result = True
                    break
                if parent not in visited:
                    visited.add(parent)
                    to_visit.append(parent)

        self._descendant_cache[key] = result
        return result

    def is_body_structure(self, code: str) -> bool:
        """
        Checks if the code is a descendant of SNOMED CT 123037004 | Body structure (body structure) |,
            as required by SPHN for the BodySite code
        """
        return self.is_descendant_of(code, SNOMED_CT_BODY_STRUCTURE_CODE, include_self=False)
