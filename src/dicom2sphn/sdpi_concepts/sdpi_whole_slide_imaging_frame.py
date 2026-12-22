"""
sdpi_whole_slide_imaging_frame.py:
    Part of the example dicom2sphn package.
    It contains the SDPIWholeSlideImagingFrame class, which represents the SDPI Whole Slide Imaging Frame concept in the
    SDPI schema.
"""

from typing import Self

from pydantic import Field, model_validator

from ..sphn_concepts.sphn_imaging_frame import SPHNImagingFrame
from ..sphn_schema_graph import SDPI, SPHNSchemaGraph
from ..tools import generate_id


#
# The SDPI Whole Slide Imaging Frame class representing the SDPI Whole Slide Imaging Frame concept in the SDPI schema.
#   "one resolution level of the image pyramid of a whole slide imaging series"
#
# One frame per converted DICOM instance (pyramid level), not per DICOM frame (tile); see docs/Whole-Slide-Imaging.md.
# It has no properties of its own: all are inherited from the SPHN ImagingFrame (has_start_datetime, has_end_datetime,
# has_image_dimensions, has_content_qualification, has_imaging_metric, has_anatomical_projection, has_type_list,
# has_body_site_list, has_algorithm_list). The ImageDimensions come from the Total Pixel Matrix, not from the tile size.
#
class SDPIWholeSlideImagingFrame(SPHNImagingFrame):

    sphn_schema: SPHNSchemaGraph
    id: str = Field(default_factory=lambda: generate_id())


    @model_validator(mode='after')
    def validate_sdpi_schema_is_loaded(self) -> Self:
        if not self.sphn_schema.has_sdpi_schema():
            raise ValueError("The SDPI WholeSlideImagingFrame needs the SDPI RDF schema ([SDPI] sdpi_rdf_schema_file_path)")
        return self

    # -----------------------------------------------------------------------------------------------------------------
    # Public functions
    # -----------------------------------------------------------------------------------------------------------------

    #
    # Edwin 2026-12-22
    #
    # This is a Normal Concept
    def get_json_dict(self, content: dict|None=None, source_concept_id: str|None=None, write_target_concept: bool=False) -> dict:
        """
        Gets the dict for json output: the properties of the SPHN ImagingFrame, with the SDPI target concept
        """
        json_dict_content_inline = super().get_json_dict(content, source_concept_id, write_target_concept=False)

        if write_target_concept is True:
            # Keep the order of the other concepts: "id", "target_concept", then the properties
            json_dict_content_inline = {
                "id": json_dict_content_inline.pop("id"),
                "target_concept": SDPI.WholeSlideImagingFrame,
                **json_dict_content_inline
            }

        # Return the JSON description
        return json_dict_content_inline
