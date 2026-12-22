"""
sdpi_illuminator.py:
    Part of the example dicom2sphn package.
    It contains the SDPIIlluminator class, which represents the SDPI Illuminator concept in the SDPI schema.
"""

from typing import Self

from pydantic import Field, field_validator, model_validator

from ..sphn_concepts.sphn_code import SPHNCode
from ..sphn_concepts.sphn_concept import UnorderedList
from ..sphn_concepts.sphn_quantity import SPHNQuantity
from ..sphn_schema_graph import SDPI, SPHN, SPHNSchemaGraph
from ..tools import generate_id, is_valid_string
from .sdpi_concept import SDPI_LENGTH_UNIT_CODES, SDPIConcept, check_quantity_unit


#
# The SDPI Illuminator class representing the SDPI Illuminator concept in the SDPI schema.
#   "illumination source or light source as used in an optical microscope"
#
# The codes must be SNOMED CT descendants of the codes in the schema (subclasses are allowed). The class only checks the
# coding system: the descendant check needs the SNOMED CT terminology and is done by the reader
# (dicom_whole_slide_imaging_reader.py).
#
class SDPIIlluminator(SDPIConcept):

    has_type_code: SPHNCode|None=None               # (0:1) SNOMED CT 122456005 |Laser device|, 445605006 |Optical microscope illuminator| or descendants
    has_color_code_list: list[SPHNCode]|None=None   # (0:n) SNOMED CT 263714004 |Colors|, 371234007 |Color modifier| or descendants
    has_wavelength: SPHNQuantity|None=None          # (0:1) SPHN Quantity, unit um, mm, nm, pm or fm

    sphn_schema: SPHNSchemaGraph
    id: str = Field(default_factory=lambda: generate_id())


    @field_validator('has_color_code_list', mode='after')
    @classmethod
    def validate_color_code_list(cls, value: list[SPHNCode]|None) -> list[SPHNCode]|None:
        if value is not None:
            if not isinstance(value, list) or len(value) == 0:
                raise ValueError("SDPI 'has_color_code' list must be a non-empty list or None")
            if not all(isinstance(item, SPHNCode) for item in value):
                raise TypeError("One or more items in the SDPI 'has_color_code' list are not SPHN Code instances.")
        return value

    @model_validator(mode='after')
    def validate_sdpi_schema_is_loaded(self) -> Self:
        if not self.sphn_schema.has_sdpi_schema():
            raise ValueError("The SDPI Illuminator needs the SDPI RDF schema ([SDPI] sdpi_rdf_schema_file_path)")
        return self

    @model_validator(mode='after')
    def validate_codes_and_units(self) -> Self:
        for name, codes in (("has_type_code", [self.has_type_code] if self.has_type_code is not None else []),
                            ("has_color_code", self.has_color_code_list or [])):
            for code in codes:
                if code.has_coding_system_and_version != "SNOMED":
                    raise ValueError(f"SDPI '{name}' must be a SNOMED CT code, not '{code.has_coding_system_and_version}'")
        check_quantity_unit(self.has_wavelength, SDPI_LENGTH_UNIT_CODES, "has_wavelength")
        return self

    # -----------------------------------------------------------------------------------------------------------------

    #
    # Edwin 2026-12-22
    #
    def __eq__(self, other):
        if not isinstance(other, type(self)):
            return NotImplemented
        return (
                    self.has_type_code,
                    UnorderedList(self.has_color_code_list),
                    self.has_wavelength
                ) == (
                    other.has_type_code,
                    UnorderedList(other.has_color_code_list),
                    other.has_wavelength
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
            json_dict_content_inline["target_concept"] = SDPI.Illuminator

        # The properties in alphabetical order of their local name
        if self.has_color_code_list is not None and len(self.has_color_code_list) > 0:
            json_dict_content_inline[f"{SDPI.hasColorCode.n3(nm)}"] = [code.get_json_dict(content, self.id) for code in self.has_color_code_list]

        if self.has_type_code is not None:
            json_dict_content_inline[f"{SPHN.hasTypeCode.n3(nm)}"] = self.has_type_code.get_json_dict(content, self.id)

        if self.has_wavelength is not None:
            json_dict_content_inline[f"{SDPI.hasWavelength.n3(nm)}"] = self.has_wavelength.get_json_dict(content, self.id)

        # Return the JSON description
        return json_dict_content_inline
