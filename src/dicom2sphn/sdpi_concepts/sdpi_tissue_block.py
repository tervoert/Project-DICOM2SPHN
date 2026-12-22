"""
sdpi_tissue_block.py:
    Part of the example dicom2sphn package.
    It contains the SDPITissueBlock class, which represents the SDPI Tissue Block concept in the SDPI schema.
"""

from typing import Self

from pydantic import Field, model_validator
from rdflib import URIRef

from ..sphn_concepts.sphn_quantity import SPHNQuantity
from ..sphn_concepts.sphn_sample import SPHNSample
from ..sphn_schema_graph import SDPI, SPHNSchemaGraph
from ..tools import generate_id
from .sdpi_concept import SDPI_DIMENSIONLESS_UNIT_CODE, check_quantity_unit


#
# The SDPI Tissue Block class representing the SDPI Tissue Block concept in the SDPI schema.
#   A subclass of sphn:Sample, equivalent to SNOMED CT 1201985008 |Tissue block|.
#   It has the properties of the SPHN Sample (has_collection_datetime is 1:1) and one of its own.
# DICOM: a parent specimen of the slide's specimen, created only when the steps say that its container is a tissue
#   cassette (SNOMED CT 434464009 or a descendant).
#
class SDPITissueBlock(SPHNSample):

    has_number_of_tissue_sections: SPHNQuantity|None=None                   # (0:1) SPHN Quantity, unit {#}     # Not in DICOM

    sphn_schema: SPHNSchemaGraph
    id: str = Field(default_factory=lambda: generate_id())


    @model_validator(mode='after')
    def validate_number_of_tissue_sections_unit(self) -> Self:
        check_quantity_unit(self.has_number_of_tissue_sections, (SDPI_DIMENSIONLESS_UNIT_CODE,), "has_number_of_tissue_sections")
        return self

    @model_validator(mode='after')
    def validate_sdpi_schema_is_loaded(self) -> Self:
        if not self.sphn_schema.has_sdpi_schema():
            raise ValueError("The SDPI TissueBlock needs the SDPI RDF schema ([SDPI] sdpi_rdf_schema_file_path)")
        return self

    # -----------------------------------------------------------------------------------------------------------------

    #
    # Edwin 2026-12-22
    #
    def __eq__(self, other):
        if type(other) is not type(self):
            return NotImplemented
        return super().__eq__(other) is True and self.has_number_of_tissue_sections == other.has_number_of_tissue_sections

    # -----------------------------------------------------------------------------------------------------------------
    # Public functions
    # -----------------------------------------------------------------------------------------------------------------

    #
    # Edwin 2026-12-22
    #
    def get_rdf_class(self) -> URIRef:
        return SDPI.TissueBlock

    #
    # Edwin 2026-12-22
    #
    def get_json_property_dict(self, content: dict) -> dict[URIRef, object]:
        property_dict = super().get_json_property_dict(content)

        if self.has_number_of_tissue_sections is not None:
            property_dict[SDPI.hasNumberOfTissueSections] = self.has_number_of_tissue_sections.get_json_dict(content, self.id)

        return property_dict
