"""
sdpi_optical_filter.py:
    Part of the example dicom2sphn package.
    It contains the SDPIOpticalFilter class, which represents the SDPI Optical Filter concept in the SDPI schema.
"""

from typing import Self

from pydantic import Field, model_validator

from ..sphn_concepts.sphn_quantity import SPHNQuantity
from ..sphn_schema_graph import SDPI, SDPI_IND, SPHNSchemaGraph
from ..tools import generate_id, is_clean_string, is_valid_string
from .sdpi_concept import SDPI_LENGTH_UNIT_CODES, SDPIConcept, check_quantity_unit


#
# The SDPI Optical Filter class representing the SDPI Optical Filter concept in the SDPI schema.
#   "an optical device or material that selectively transmits and rejects specific wavelengths of light"
#
# Not implemented (decision of 2026-12-22, see docs/SDPI-Implementation-Brief.md):
#   sphn:hasType (0:n) sphn:OpticalFilter_type value set member. Because of a Dataset2RDF issue (reported to SPHN on
#   2026-12-19) the value set is not in the official SPHN schema, so its members cannot be checked. The type is left out
#   until the schema is fixed.
#
class SDPIOpticalFilter(SDPIConcept):

    has_optical_path_location: str|None=None            # (0:1) sdpi:OpticalFilter_opticalPathLocation value set member: 'LightPath' or 'ImagePath'
    has_central_wavelength: SPHNQuantity|None=None      # (0:1) SPHN Quantity, unit um, mm, nm, pm or fm
    has_cut_on_wavelength: SPHNQuantity|None=None       # (0:1) SPHN Quantity, unit um, mm, nm, pm or fm
    has_cut_off_wavelength: SPHNQuantity|None=None      # (0:1) SPHN Quantity, unit um, mm, nm, pm or fm

    sphn_schema: SPHNSchemaGraph
    id: str = Field(default_factory=lambda: generate_id())


    @model_validator(mode='after')
    def validate_sdpi_schema_is_loaded(self) -> Self:
        if not self.sphn_schema.has_sdpi_schema():
            raise ValueError("The SDPI OpticalFilter needs the SDPI RDF schema ([SDPI] sdpi_rdf_schema_file_path)")
        return self

    @model_validator(mode='after')
    def validate_optical_path_location_and_units(self) -> Self:
        if self.has_optical_path_location is not None:
            if not is_clean_string(self.has_optical_path_location):
                raise ValueError("SDPI 'has_optical_path_location' value is not a valid clean string")
            if not self.sphn_schema.is_sdpi_optical_filter_optical_path_location_value_set_member(self.has_optical_path_location):
                raise ValueError(f"SDPI 'has_optical_path_location' value: '{self.has_optical_path_location}'"
                                 " is not a SDPI 'OpticalFilter_opticalPathLocation' value set member")
        check_quantity_unit(self.has_central_wavelength, SDPI_LENGTH_UNIT_CODES, "has_central_wavelength")
        check_quantity_unit(self.has_cut_on_wavelength, SDPI_LENGTH_UNIT_CODES, "has_cut_on_wavelength")
        check_quantity_unit(self.has_cut_off_wavelength, SDPI_LENGTH_UNIT_CODES, "has_cut_off_wavelength")
        return self

    # -----------------------------------------------------------------------------------------------------------------

    #
    # Edwin 2026-12-22
    #
    def __eq__(self, other):
        if not isinstance(other, type(self)):
            return NotImplemented
        return (
                    self.has_optical_path_location,
                    self.has_central_wavelength,
                    self.has_cut_on_wavelength,
                    self.has_cut_off_wavelength
                ) == (
                    other.has_optical_path_location,
                    other.has_central_wavelength,
                    other.has_cut_on_wavelength,
                    other.has_cut_off_wavelength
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
            json_dict_content_inline["target_concept"] = SDPI.OpticalFilter

        # The properties in alphabetical order of their local name
        if self.has_central_wavelength is not None:
            json_dict_content_inline[f"{SDPI.hasCentralWavelength.n3(nm)}"] = self.has_central_wavelength.get_json_dict(content, self.id)

        if self.has_cut_off_wavelength is not None:
            json_dict_content_inline[f"{SDPI.hasCutOffWavelength.n3(nm)}"] = self.has_cut_off_wavelength.get_json_dict(content, self.id)

        if self.has_cut_on_wavelength is not None:
            json_dict_content_inline[f"{SDPI.hasCutOnWavelength.n3(nm)}"] = self.has_cut_on_wavelength.get_json_dict(content, self.id)

        if self.has_optical_path_location is not None:
            json_dict_content_inline[f"{SDPI.hasOpticalPathLocation.n3(nm)}"] = {
                "iri": SDPI_IND + self.has_optical_path_location
            }

        # Return the JSON description
        return json_dict_content_inline
