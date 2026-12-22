"""
sdpi_optical_path.py:
    Part of the example dicom2sphn package.
    It contains the SDPIOpticalPath class, which represents the SDPI Optical Path concept in the SDPI schema.
"""

from typing import Self

from pydantic import Field, ValidationInfo, field_validator, model_validator

from ..sphn_concepts.sphn_code import SPHNCode
from ..sphn_concepts.sphn_concept import UnorderedList
from ..sphn_schema_graph import SDPI, SPHN, SPHNSchemaGraph
from ..tools import generate_id, is_valid_string
from .sdpi_concept import SDPIConcept
from .sdpi_illuminator import SDPIIlluminator
from .sdpi_optical_filter import SDPIOpticalFilter
from .sdpi_optical_lens import SDPIOpticalLens


#
# The SDPI Optical Path class representing the SDPI Optical Path concept in the SDPI schema.
#   "describes the optical components in the trajectory that a light beam follows as it propagates through an optical
#    system such as a microscope"
# DICOM: one item of the Optical Path Sequence (0048,0105). The Optical Path Identifier (0048,0106) is not stored.
#
class SDPIOpticalPath(SDPIConcept):

    has_description: str|None=None                                      # (0:1) xsd:string
    has_illumination_type_code_list: list[SPHNCode]|None=None           # (0:n) DCM 111741 to 111749 (no subclasses allowed)
    has_illuminator: SDPIIlluminator|None=None                          # (0:1) SDPI Illuminator
    has_optical_lens_list: list[SDPIOpticalLens]|None=None              # (0:n) SDPI OpticalLens (list)
    has_optical_filter_list: list[SDPIOpticalFilter]|None=None          # (0:n) SDPI OpticalFilter (list)

    sphn_schema: SPHNSchemaGraph
    id: str = Field(default_factory=lambda: generate_id())


    @field_validator('has_description', mode='after')
    @classmethod
    def validate_string_or_none(cls, value: str|None) -> str|None:
        if value is not None and not is_valid_string(value):
            raise ValueError("SDPI 'has_description' value is not a valid string")
        return value

    @field_validator('has_illumination_type_code_list', 'has_optical_lens_list', 'has_optical_filter_list', mode='after')
    @classmethod
    def validate_list(cls, value: list|None, info: ValidationInfo) -> list|None:
        item_type = {
            'has_illumination_type_code_list': SPHNCode,
            'has_optical_lens_list': SDPIOpticalLens,
            'has_optical_filter_list': SDPIOpticalFilter,
        }[info.field_name]
        if value is not None:
            if not isinstance(value, list) or len(value) == 0:
                raise ValueError(f"SDPI '{info.field_name}' must be a non-empty list or None")
            if not all(isinstance(item, item_type) for item in value):
                raise TypeError(f"One or more items in the SDPI '{info.field_name}' are not {item_type.__name__} instances.")
        return value

    @model_validator(mode='after')
    def validate_sdpi_schema_is_loaded(self) -> Self:
        if not self.sphn_schema.has_sdpi_schema():
            raise ValueError("The SDPI OpticalPath needs the SDPI RDF schema ([SDPI] sdpi_rdf_schema_file_path)")
        return self

    @model_validator(mode='after')
    def validate_illumination_type_codes(self) -> Self:
        # Only the DCM codes of the owl:someValuesFrom restriction of sdpi:hasIlluminationTypeCode ("no subclasses allowed")
        if self.has_illumination_type_code_list is not None and self.sphn_schema.has_sdpi_schema():
            allowed = self.sphn_schema.get_allowed_terminology_codes(SDPI.OpticalPath, SDPI.hasIlluminationTypeCode)
            for item in self.has_illumination_type_code_list:
                code = (item.has_coding_system_and_version, item.has_identifier)
                if code not in allowed:
                    raise ValueError(f"SDPI 'has_illumination_type_code' {code} is not one of the allowed codes {sorted(allowed)}")
        return self

    # -----------------------------------------------------------------------------------------------------------------

    #
    # Edwin 2026-12-22
    #
    def __eq__(self, other):
        if not isinstance(other, type(self)):
            return NotImplemented
        return (
                    self.has_description,
                    UnorderedList(self.has_illumination_type_code_list),
                    self.has_illuminator,
                    UnorderedList(self.has_optical_lens_list),
                    UnorderedList(self.has_optical_filter_list)
                ) == (
                    other.has_description,
                    UnorderedList(other.has_illumination_type_code_list),
                    other.has_illuminator,
                    UnorderedList(other.has_optical_lens_list),
                    UnorderedList(other.has_optical_filter_list)
                )

    # -----------------------------------------------------------------------------------------------------------------
    # Public functions
    # -----------------------------------------------------------------------------------------------------------------

    #
    # Edwin 2026-12-22
    #
    # This is a Normal Concept
    def get_json_dict(self, content: dict|None=None, source_concept_id: str|None=None, write_target_concept: bool=False) -> dict:
        """
        Gets the dict for json output
        """
        # Checks
        assert content is None or isinstance(content, dict)
        assert source_concept_id is None or is_valid_string(source_concept_id)

        nm = self.sphn_schema.namespace_manager()

        # Inline, not a core concept, no reference to separate content description
        json_dict_content_inline = {
            "id": f"{self.id}"
        }

        if write_target_concept is True:
            json_dict_content_inline["target_concept"] = SDPI.OpticalPath

        # The properties in alphabetical order of their local name
        if self.has_description is not None:
            json_dict_content_inline[f"{SPHN.hasDescription.n3(nm)}"] = self.has_description

        if self.has_illumination_type_code_list is not None and len(self.has_illumination_type_code_list) > 0:
            json_dict_content_inline[f"{SDPI.hasIlluminationTypeCode.n3(nm)}"] = \
                [code.get_json_dict(content, self.id) for code in self.has_illumination_type_code_list]

        if self.has_illuminator is not None:
            json_dict_content_inline[f"{SDPI.hasIlluminator.n3(nm)}"] = self.has_illuminator.get_json_dict(content, self.id)

        if self.has_optical_filter_list is not None and len(self.has_optical_filter_list) > 0:
            json_dict_content_inline[f"{SDPI.hasOpticalFilter.n3(nm)}"] = \
                [optical_filter.get_json_dict(content, self.id) for optical_filter in self.has_optical_filter_list]

        if self.has_optical_lens_list is not None and len(self.has_optical_lens_list) > 0:
            json_dict_content_inline[f"{SDPI.hasOpticalLens.n3(nm)}"] = \
                [optical_lens.get_json_dict(content, self.id) for optical_lens in self.has_optical_lens_list]

        # Return the JSON description
        return json_dict_content_inline
