"""
sdpi_tissue_section.py:
    Part of the example dicom2sphn package.
    It contains the SDPITissueSection class, which represents the SDPI Tissue Section concept in the SDPI schema.
"""

from typing import Self

from pydantic import Field, field_validator, model_validator
from rdflib import URIRef

from ..sphn_concepts.sphn_quantity import SPHNQuantity
from ..sphn_concepts.sphn_sample import SPHNSample
from ..sphn_schema_graph import SDPI, SPHN, SPHNSchemaGraph
from ..tools import generate_id, is_valid_string
from .sdpi_concept import SDPI_LENGTH_UNIT_CODES, check_quantity_unit


#
# The SDPI Tissue Section class representing the SDPI Tissue Section concept in the SDPI schema.
#   A subclass of sphn:Sample, equivalent to SNOMED CT 430856003 |Tissue section (specimen)|.
#   It has the properties of the SPHN Sample (has_collection_datetime is 1:1) and two of its own.
# DICOM: the specimen of an item of the Specimen Description Sequence (0040,0560) on the slide.
#
class SDPITissueSection(SPHNSample):

    has_level: str|None=None                                                # (0:1) xsd:string                  # Not in DICOM
    has_slice_thickness: SPHNQuantity|None=None                             # (0:1) SPHN Quantity, unit um, mm, nm, pm or fm   # Not in DICOM

    sphn_schema: SPHNSchemaGraph
    id: str = Field(default_factory=lambda: generate_id())


    @field_validator('has_level', mode='after')
    @classmethod
    def validate_level(cls, value: str|None) -> str|None:
        if value is not None and not is_valid_string(value):
            raise ValueError("SDPI 'has_level' value is not a valid string")
        return value

    @model_validator(mode='after')
    def validate_slice_thickness_unit(self) -> Self:
        check_quantity_unit(self.has_slice_thickness, SDPI_LENGTH_UNIT_CODES, "has_slice_thickness")
        return self

    @model_validator(mode='after')
    def validate_sdpi_schema_is_loaded(self) -> Self:
        if not self.sphn_schema.has_sdpi_schema():
            raise ValueError("The SDPI TissueSection needs the SDPI RDF schema ([SDPI] sdpi_rdf_schema_file_path)")
        return self

    # -----------------------------------------------------------------------------------------------------------------

    #
    # Edwin 2026-12-22
    #
    def __eq__(self, other):
        if type(other) is not type(self):
            return NotImplemented
        return super().__eq__(other) is True and \
            (self.has_level, self.has_slice_thickness) == (other.has_level, other.has_slice_thickness)

    # -----------------------------------------------------------------------------------------------------------------
    # Public functions
    # -----------------------------------------------------------------------------------------------------------------

    #
    # Edwin 2026-12-22
    #
    def get_rdf_class(self) -> URIRef:
        return SDPI.TissueSection

    #
    # Edwin 2026-12-22
    #
    def get_json_property_dict(self, content: dict) -> dict[URIRef, object]:
        property_dict = super().get_json_property_dict(content)

        if self.has_level is not None:
            property_dict[SDPI.hasLevel] = self.has_level

        if self.has_slice_thickness is not None:
            property_dict[SPHN.hasSliceThickness] = self.has_slice_thickness.get_json_dict(content, self.id)

        return property_dict
