"""
sphn_medical_device.py:
    Part of the example dicom2sphn package.
    It contains the SPHNMedicalDevice class, which represents the SPHN MedicalDevice concept in the SPHN schema.
"""

from pydantic import Field, field_validator

from ..sphn_schema_graph import SPHN, SPHNSchemaGraph
from ..tools import generate_id, is_valid_string
from .sphn_code import SPHNCode
from .sphn_concept import SPHNConcept, UnorderedList
from .sphn_software import SPHNSoftware


#
# The SPHN MedicalDevice class representing the SPHN MedicalDevice concept in the SPHN schema.
#   "product intended for medical use when the main effect is not achieved by a medicinal product; medical devices
#    include, but are not limited to, implants, instruments, devices, in vitro diagnostics"
#
# It is the parent of the SPHN ImagingDevice (and in the SPHN schema also of the AccessDevice, Implant and LabAnalyzer).
#
class SPHNMedicalDevice(SPHNConcept):

    has_type_code: SPHNCode|None=None                 # (0:1) SPHN Code or SPHN Terminology, SNOMED CT: a descendant of
                                                      #       707728009 |Medical device type| or 272181003 |Clinical equipment and/or device type|
    has_product_code: SPHNCode|None=None              # (0:1) SPHN Code or SPHN Terminology
    has_software_list: list[SPHNSoftware]|None=None   # (0:n) SPHN Software (list)

    sphn_schema: SPHNSchemaGraph
    id: str = Field(default_factory=lambda: generate_id())


    @field_validator('has_software_list', mode='after')
    @classmethod
    def validate_software_list(cls, value: list[SPHNSoftware]|None) -> list[SPHNSoftware]|None:
        if value is not None:
            if len(value) == 0:
                raise ValueError('SPHN has_software_list must be a non-empty list or None')
            if not all(isinstance(item, SPHNSoftware) for item in value):
                raise TypeError('One or more items in SPHN has_software_list are not SPHNSoftware instances')
        return value

    # -----------------------------------------------------------------------------------------------------------------

    #
    # Edwin 2026-12-16
    #
    def __eq__(self, other):
        # The same class only: a MedicalDevice and e.g. an ImagingDevice with the same values are not equal
        if not isinstance(other, SPHNMedicalDevice) or type(other) is not type(self):
            return NotImplemented
        return (
                    self.has_type_code,
                    self.has_product_code,
                    UnorderedList(self.has_software_list)
                ) == (
                    other.has_type_code,
                    other.has_product_code,
                    UnorderedList(other.has_software_list)
                )

    # -----------------------------------------------------------------------------------------------------------------
    # Public functions
    # -----------------------------------------------------------------------------------------------------------------

    #
    # Edwin 2026-12-16
    #
    def add_sphn_software(self, software: SPHNSoftware) -> None:
        """
        Adds the sphn:Software to the list
        """
        # Checks
        assert isinstance(software, SPHNSoftware)

        if self.has_software_list is None:
            self.has_software_list = [software]
        else:
            if software not in self.has_software_list:
                self.has_software_list.append(software)

    #
    # Edwin 2026-12-16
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
            json_dict_content_inline["target_concept"] = SPHN.MedicalDevice

        if self.has_product_code is not None:
            json_dict_content_inline[f"{SPHN.hasProductCode.n3(self.sphn_schema.namespace_manager())}"] = self.has_product_code.get_json_dict(content, self.id)

        if self.has_software_list is not None and len(self.has_software_list)>0:
            json_dict_content_inline[f"{SPHN.hasSoftware.n3(self.sphn_schema.namespace_manager())}"] = [software.get_json_dict(content, self.id) for software in self.has_software_list]

        if self.has_type_code is not None:
            json_dict_content_inline[f"{SPHN.hasTypeCode.n3(self.sphn_schema.namespace_manager())}"] = self.has_type_code.get_json_dict(content, self.id)

        # Return the JSON description
        return json_dict_content_inline
