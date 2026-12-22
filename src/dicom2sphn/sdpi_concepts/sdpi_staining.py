"""
sdpi_staining.py:
    Part of the example dicom2sphn package.
    It contains the SDPIStaining class, which represents the SDPI Staining concept in the SDPI schema.
"""

from typing import Self

from pydantic import Field, field_validator, model_validator
from rdflib import URIRef

from ..sphn_concepts.sphn_code import SPHNCode
from ..sphn_concepts.sphn_imaging_device import SPHNImagingDevice
from ..sphn_concepts.sphn_medical_device import SPHNMedicalDevice
from ..sphn_concepts.sphn_sample_processing import SPHNSampleProcessing
from ..sphn_schema_graph import SDPI, SPHN, SPHNSchemaGraph
from ..tools import generate_id


#
# The SDPI Staining class representing the SDPI Staining concept in the SDPI schema.
#   A subclass of sphn:SampleProcessing, equivalent to SNOMED CT 127790008 |Staining method|.
#   It has the properties of the SPHN SampleProcessing and the ones below.
# DICOM: a staining step (Processing type 127790008 |Staining|) of the Specimen Preparation Sequence (0040,0610).
#
# Not implemented yet (see docs/Staining-and-Markers.md):
#   sdpi:hasAntibody (0:n) SDPI Antibody
#   sdpi:hasProbe (0:n) SDPI Probe
#   sdpi:hasMarkerPanel (0:1) SDPI MarkerPanel
#
class SDPIStaining(SPHNSampleProcessing):

    has_code: SPHNCode|None=None                                            # (0:1) SNOMED CT 127790008 |Staining method| or 426329006 |FISH|, or a descendant
    has_medical_device: SPHNMedicalDevice|None=None                         # (0:1) SPHN MedicalDevice, not an AccessDevice, Implant, ImagingDevice or LabAnalyzer   # Not in DICOM

    sphn_schema: SPHNSchemaGraph
    id: str = Field(default_factory=lambda: generate_id())


    @field_validator('has_code', mode='after')
    @classmethod
    def validate_code(cls, value: SPHNCode|None) -> SPHNCode|None:
        # The SDPI schema allows the SNOMED CT descendants of 127790008 and 426329006 (checked by the reader)
        if value is not None and value.has_coding_system_and_version != 'SNOMED':
            raise ValueError("SDPI Staining 'has_code' must be a SNOMED CT code (127790008 |Staining method|, 426329006 or a descendant)")
        return value

    @field_validator('has_medical_device', mode='after')
    @classmethod
    def validate_medical_device(cls, value: SPHNMedicalDevice|None) -> SPHNMedicalDevice|None:
        # SDPI scope note: an AccessDevice, Implant, ImagingDevice or LabAnalyzer is not allowed (only ImagingDevice exists in Python)
        if isinstance(value, SPHNImagingDevice):
            raise ValueError("SDPI Staining 'has_medical_device' must not be an SPHN ImagingDevice")
        return value

    @model_validator(mode='after')
    def validate_sdpi_schema_is_loaded(self) -> Self:
        if not self.sphn_schema.has_sdpi_schema():
            raise ValueError("The SDPI Staining needs the SDPI RDF schema ([SDPI] sdpi_rdf_schema_file_path)")
        return self

    # -----------------------------------------------------------------------------------------------------------------

    #
    # Edwin 2026-12-22
    #
    def __eq__(self, other):
        if type(other) is not type(self):
            return NotImplemented
        return super().__eq__(other) is True and self.has_medical_device == other.has_medical_device

    # -----------------------------------------------------------------------------------------------------------------
    # Public functions
    # -----------------------------------------------------------------------------------------------------------------

    #
    # Edwin 2026-12-22
    #
    def get_rdf_class(self) -> URIRef:
        return SDPI.Staining

    #
    # Edwin 2026-12-22
    #
    def get_json_property_dict(self, content: dict) -> dict[URIRef, object]:
        property_dict = super().get_json_property_dict(content)

        if self.has_medical_device is not None:
            property_dict[SPHN.hasMedicalDevice] = self.has_medical_device.get_json_dict(content, self.id)

        return property_dict


# The self reference has_predecessor_list of the parent class (see docs/Sample-Processing.md)
SDPIStaining.model_rebuild()
