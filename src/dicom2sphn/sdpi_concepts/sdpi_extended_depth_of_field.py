"""
sdpi_extended_depth_of_field.py:
    Part of the example dicom2sphn package.
    It contains the SDPIExtendedDepthOfField class, which represents the SDPI Extended Depth Of Field concept in the
    SDPI schema.
"""

from typing import Self

from pydantic import Field, model_validator

from ..sphn_concepts.sphn_quantity import SPHNQuantity
from ..sphn_schema_graph import SDPI, SPHNSchemaGraph
from ..tools import generate_id, is_valid_string
from .sdpi_concept import SDPIConcept


#
# The SDPI Extended Depth Of Field class representing the SDPI Extended Depth Of Field concept in the SDPI schema.
#   "technique that combines several focal planes of a microscope into one image in which all planes appear in focus"
#
class SDPIExtendedDepthOfField(SDPIConcept):

    has_number_of_focal_planes: SPHNQuantity|None=None      # (0:1) SPHN Quantity, unit {#}     DICOM Number of Focal Planes (0048,0013)
    has_focal_plane_spacing: SPHNQuantity|None=None         # (0:1) SPHN Quantity, unit um      DICOM Distance Between Focal Planes (0048,0014)

    sphn_schema: SPHNSchemaGraph
    id: str = Field(default_factory=lambda: generate_id())


    @model_validator(mode='after')
    def validate_sdpi_schema_is_loaded(self) -> Self:
        if not self.sphn_schema.has_sdpi_schema():
            raise ValueError("The SDPI ExtendedDepthOfField needs the SDPI RDF schema ([SDPI] sdpi_rdf_schema_file_path)")
        return self

    # -----------------------------------------------------------------------------------------------------------------

    #
    # Edwin 2026-12-22
    #
    def __eq__(self, other):
        if not isinstance(other, type(self)):
            return NotImplemented
        return (
                    self.has_number_of_focal_planes,
                    self.has_focal_plane_spacing
                ) == (
                    other.has_number_of_focal_planes,
                    other.has_focal_plane_spacing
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

        # Inline, not a core concept, no reference to separate content description
        json_dict_content_inline = {
            "id": f"{self.id}"
        }

        if write_target_concept is True:
            json_dict_content_inline["target_concept"] = SDPI.ExtendedDepthOfField

        if self.has_focal_plane_spacing is not None:
            json_dict_content_inline[f"{SDPI.hasFocalPlaneSpacing.n3(self.sphn_schema.namespace_manager())}"] = self.has_focal_plane_spacing.get_json_dict(content, self.id)

        if self.has_number_of_focal_planes is not None:
            json_dict_content_inline[f"{SDPI.hasNumberOfFocalPlanes.n3(self.sphn_schema.namespace_manager())}"] = self.has_number_of_focal_planes.get_json_dict(content, self.id)

        # Return the JSON description
        return json_dict_content_inline
