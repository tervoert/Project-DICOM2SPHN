"""
sphn_standard_operating_procedure.py:
    Part of the example dicom2sphn package.
    It contains the SPHNStandardOperatingProcedure class, which represents the SPHN Standard Operating Procedure concept
    in the SPHN schema.
"""

from pydantic import Field, ValidationInfo, field_validator

from ..sphn_schema_graph import SPHN, SPHNSchemaGraph
from ..tools import generate_id, is_valid_string
from .sphn_concept import SPHNConcept
from .sphn_data_file import SPHNDataFile


#
# The SPHN Standard Operating Procedure class representing the SPHN Standard Operating Procedure concept in the SPHN schema.
#   "step-by-step instructions for carrying out routine operations imposed by the organization"
#
class SPHNStandardOperatingProcedure(SPHNConcept):

    has_name: str                                   # (1:1) xsd:string
    has_version: str                                # (1:1) xsd:string
    has_description: str                            # (1:1) xsd:string
    has_data_file: SPHNDataFile|None=None           # (0:1) SPHN DataFile, an SPHN TimeSeriesDataFile is not allowed

    sphn_schema: SPHNSchemaGraph
    id: str = Field(default_factory=lambda: generate_id())


    @field_validator('has_name', 'has_version', 'has_description', mode='after')
    @classmethod
    def validate_string(cls, value: str, info: ValidationInfo) -> str:
        if not is_valid_string(value):
            raise ValueError(f"SPHN '{info.field_name}' value '{value}' is not a valid string")
        return value

    # -----------------------------------------------------------------------------------------------------------------

    #
    # Edwin 2026-12-16
    #
    def __eq__(self, other):
        if not isinstance(other, type(self)):
            return NotImplemented
        return (
                    self.has_name,
                    self.has_version,
                    self.has_description,
                    self.has_data_file
                ) == (
                    other.has_name,
                    other.has_version,
                    other.has_description,
                    other.has_data_file
                )

    # -----------------------------------------------------------------------------------------------------------------
    # Public functions
    # -----------------------------------------------------------------------------------------------------------------

    #
    # Edwin 2026-12-16
    #
    # This is a Normal Concept
    # - The SPHN DataFile is a Core Concept: it is added to the 'content' and referenced by its id
    #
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
            json_dict_content_inline["target_concept"] = SPHN.StandardOperatingProcedure

        if self.has_data_file is not None:
            assert isinstance(content, dict), "The 'content' is needed to write the SPHN DataFile of the SPHN StandardOperatingProcedure"
            json_dict_content_inline[f"{SPHN.hasDataFile.n3(self.sphn_schema.namespace_manager())}"] = self.has_data_file.get_json_dict(content, self.id)

        if self.has_description is not None:
            json_dict_content_inline[f"{SPHN.hasDescription.n3(self.sphn_schema.namespace_manager())}"] = self.has_description

        if self.has_name is not None:
            json_dict_content_inline[f"{SPHN.hasName.n3(self.sphn_schema.namespace_manager())}"] = self.has_name

        if self.has_version is not None:
            json_dict_content_inline[f"{SPHN.hasVersion.n3(self.sphn_schema.namespace_manager())}"] = self.has_version

        # Return the JSON description
        return json_dict_content_inline
