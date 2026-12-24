"""
sphn_protein.py:
    Part of the example dicom2sphn package.
    It contains the SPHNProtein class, which represents the SPHN Protein concept in the SPHN schema.
"""

from pydantic import Field, field_validator

from ..sphn_schema_graph import SPHN, SPHNSchemaGraph
from ..tools import generate_id, is_valid_string
from .sphn_code import SPHNCode
from .sphn_concept import SPHNConcept

# The coding system of the protein code (sphn:Protein skos:note "sphn:hasCode allowed coding system: UniProtKB or other")
PROTEIN_CODING_SYSTEM = "UniProtKB"


#
# The SPHN Protein class representing the SPHN Protein concept in the SPHN schema.
#   "molecule composed by one or more chains of amino acids"
# Used as the target (sdpi:hasTarget) of an SDPI Antibody (see docs/Staining-and-Markers.md).
#
# Not implemented (no source in DICOM):
#   sphn:hasOrganism (0:1) SPHN Organism
#
class SPHNProtein(SPHNConcept):

    has_code: SPHNCode                                  # (1:1) SPHN Code, UniProtKB accession (e.g. P34810 for CD68)

    sphn_schema: SPHNSchemaGraph
    id: str = Field(default_factory=lambda: generate_id())


    @field_validator('has_code', mode='after')
    @classmethod
    def validate_code(cls, value: SPHNCode) -> SPHNCode:
        if value.has_coding_system_and_version != PROTEIN_CODING_SYSTEM:
            raise ValueError(f"SPHN Protein 'has_code' must be a {PROTEIN_CODING_SYSTEM} code, not '{value.has_coding_system_and_version}'")
        return value

    # -----------------------------------------------------------------------------------------------------------------

    #
    # Edwin 2026-12-23
    #
    def __eq__(self, other):
        if not isinstance(other, type(self)):
            return NotImplemented
        return self.has_code == other.has_code

    # -----------------------------------------------------------------------------------------------------------------
    # Public functions
    # -----------------------------------------------------------------------------------------------------------------

    #
    # Edwin 2026-12-23
    #
    # This is a Normal Concept
    def get_json_dict(self, content: dict|None=None, source_concept_id: str|None=None, write_target_concept: bool=False) -> dict:
        """
        Gets the dict for json output
        """
        # Checks
        assert content is None or isinstance(content, dict)
        assert source_concept_id is None or is_valid_string(source_concept_id)

        # Inline, not a core concept, no reference to separate content description
        json_dict_content_inline = {
            "id": f"{self.id}"
        }

        if write_target_concept is True:
            json_dict_content_inline["target_concept"] = SPHN.Protein

        json_dict_content_inline[f"{SPHN.hasCode.n3(self.sphn_schema.namespace_manager())}"] = self.has_code.get_json_dict(content, self.id)

        # Return the JSON description
        return json_dict_content_inline
