"""
sdpi_optical_lens.py:
    Part of the example dicom2sphn package.
    It contains the SDPIOpticalLens class, which represents the SDPI Optical Lens concept in the SDPI schema.
"""

from typing import Self

from pydantic import Field, model_validator

from ..sphn_concepts.sphn_code import SPHNCode
from ..sphn_concepts.sphn_quantity import SPHNQuantity
from ..sphn_schema_graph import SDPI, SPHN, SPHNSchemaGraph
from ..tools import generate_id, is_valid_string
from .sdpi_concept import SDPI_DIMENSIONLESS_UNIT_CODE, SDPIConcept, check_quantity_unit


#
# The SDPI Optical Lens class representing the SDPI Optical Lens concept in the SDPI schema.
#   "a transmissive optical device used to converge or diverge a light beam by means of refraction"
#
class SDPIOpticalLens(SDPIConcept):

    has_type_code: SPHNCode|None=None                   # (0:1) SNOMED CT 445622008, 463195005, 445621001 or 445601002 (no subclasses allowed)
    has_optical_magnification: SPHNQuantity|None=None   # (0:1) SPHN Quantity, unit {#}
    has_numerical_aperture: SPHNQuantity|None=None      # (0:1) SPHN Quantity, unit {#}

    sphn_schema: SPHNSchemaGraph
    id: str = Field(default_factory=lambda: generate_id())


    @model_validator(mode='after')
    def validate_sdpi_schema_is_loaded(self) -> Self:
        if not self.sphn_schema.has_sdpi_schema():
            raise ValueError("The SDPI OpticalLens needs the SDPI RDF schema ([SDPI] sdpi_rdf_schema_file_path)")
        return self

    @model_validator(mode='after')
    def validate_type_code_and_units(self) -> Self:
        # Only the SNOMED CT codes of the owl:someValuesFrom restriction of sphn:hasTypeCode ("no subclasses allowed")
        if self.has_type_code is not None and self.sphn_schema.has_sdpi_schema():
            allowed = self.sphn_schema.get_allowed_terminology_codes(SDPI.OpticalLens, SPHN.hasTypeCode)
            code = (self.has_type_code.has_coding_system_and_version, self.has_type_code.has_identifier)
            if code not in allowed:
                raise ValueError(f"SDPI 'has_type_code' {code} is not one of the allowed codes {sorted(allowed)}")
        check_quantity_unit(self.has_optical_magnification, (SDPI_DIMENSIONLESS_UNIT_CODE,), "has_optical_magnification")
        check_quantity_unit(self.has_numerical_aperture, (SDPI_DIMENSIONLESS_UNIT_CODE,), "has_numerical_aperture")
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
                    self.has_optical_magnification,
                    self.has_numerical_aperture
                ) == (
                    other.has_type_code,
                    other.has_optical_magnification,
                    other.has_numerical_aperture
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
            json_dict_content_inline["target_concept"] = SDPI.OpticalLens

        # The properties in alphabetical order of their local name
        if self.has_numerical_aperture is not None:
            json_dict_content_inline[f"{SDPI.hasNumericalAperture.n3(nm)}"] = self.has_numerical_aperture.get_json_dict(content, self.id)

        if self.has_optical_magnification is not None:
            json_dict_content_inline[f"{SDPI.hasOpticalMagnification.n3(nm)}"] = self.has_optical_magnification.get_json_dict(content, self.id)

        if self.has_type_code is not None:
            json_dict_content_inline[f"{SPHN.hasTypeCode.n3(nm)}"] = self.has_type_code.get_json_dict(content, self.id)

        # Return the JSON description
        return json_dict_content_inline
