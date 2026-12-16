"""
sphn_sample.py:
    Part of the example dicom2sphn package.
    It contains the SPHNSample class, which represents the SPHN Sample concept in the SPHN schema.
"""

from datetime import datetime
from typing import Self
from urllib.parse import urlparse

from pydantic import Field, field_validator, model_validator

from ..sphn_schema_graph import SPHN, SPHN_IND, SPHNSchemaGraph
from ..tools import generate_id, is_clean_string, is_valid_string
from .sphn_administrative_case import SPHNAdministrativeCase
from .sphn_body_site import SPHNBodySite
from .sphn_code import SPHNCode
from .sphn_concept import SPHNConcept, UnorderedList
from .sphn_imaging_device import SPHNImagingDevice
from .sphn_medical_device import SPHNMedicalDevice
from .sphn_source_system import SPHNSourceSystem
from .sphn_subject_pseudo_identifier import SPHNSubjectPseudoIdentifier


#
# The SPHN Sample class representing the SPHN Sample concept in the SPHN schema.
#   "any material sample for testing, diagnostic, propagation, treatment or research purposes"
#
class SPHNSample(SPHNConcept):

    has_collection_datetime: datetime                                       # (1:1) xsd:dateTime
    has_identifier_list: list[str]|None=None                                # (0:n) xsd:string
    has_shared_identifier_list: list[str]|None=None                         # (0:n) xsd:anyURI
    has_material_type_code_list: list[SPHNCode]|None=None                   # (0:n) SPHN Code, a SNOMED CT descendant of 123038009 |Specimen|
    has_body_site: SPHNBodySite|None=None                                   # (0:1) SPHN BodySite
    has_fixation_type: str|None=None                                        # (0:1) SPHN Sample_fixationType ValueSet member
    has_primary_container: str|None=None                                    # (0:1) SPHN Sample_primaryContainer ValueSet member
    has_medical_device: SPHNMedicalDevice|None=None                         # (0:1) SPHN MedicalDevice, an SPHN ImagingDevice is not allowed

    has_subject_pseudo_identifier: SPHNSubjectPseudoIdentifier              # (1:1) SPHN Subject Pseudo Identifier
    has_administrative_case: SPHNAdministrativeCase|None=None               # (0:1) SPHN Administrative Case
    has_source_system_list: list[SPHNSourceSystem]                          # (1:n) SPHN SourceSystem (list)

    sphn_schema: SPHNSchemaGraph
    id: str = Field(default_factory=lambda: generate_id())


    @field_validator('has_identifier_list', mode='after')
    @classmethod
    def validate_identifier_list(cls, value: list[str]|None) -> list[str]|None:
        if value is not None:
            if len(value) == 0:
                raise ValueError("SPHN 'has_identifier' list must be a non-empty list or None")
            if not all(is_valid_string(item) for item in value):
                raise ValueError("One or more items in the SPHN 'has_identifier' list are not valid strings")
        return value


    @field_validator('has_shared_identifier_list', mode='after')
    @classmethod
    def validate_shared_identifier_list(cls, value: list[str]|None) -> list[str]|None:
        if value is not None:
            if len(value) == 0:
                raise ValueError("SPHN 'has_shared_identifier' list must be a non-empty list or None")
            for item in value:
                # xsd:anyURI: an absolute URI with a scheme, e.g. 'https://...' or 'urn:...'
                if not is_valid_string(item) or ' ' in item or urlparse(item).scheme == '':
                    raise ValueError(f"SPHN 'has_shared_identifier' value: '{item}' is not a valid absolute URI")
        return value


    @field_validator('has_material_type_code_list', mode='after')
    @classmethod
    def validate_material_type_code_list(cls, value: list[SPHNCode]|None) -> list[SPHNCode]|None:
        if value is not None:
            if len(value) == 0:
                raise ValueError("SPHN 'has_material_type_code' list must be a non-empty list or None")
            if not all(isinstance(item, SPHNCode) for item in value):
                raise TypeError("One or more items in the SPHN 'has_material_type_code' list are not SPHN Code instances.")
            # The SPHN schema allows only SNOMED CT descendants of 123038009 |Specimen (specimen)|
            if not all(item.has_coding_system_and_version == 'SNOMED' for item in value):
                raise ValueError("One or more items in the SPHN 'has_material_type_code' list are not SNOMED CT codes")
        return value


    @field_validator('has_medical_device', mode='after')
    @classmethod
    def validate_medical_device(cls, value: SPHNMedicalDevice|None) -> SPHNMedicalDevice|None:
        # SPHN scope note: for sphn:hasMedicalDevice, instances of sphn:ImagingDevice are not allowed
        if isinstance(value, SPHNImagingDevice):
            raise ValueError("SPHN 'has_medical_device' must not be an SPHN ImagingDevice")
        return value


    @field_validator('has_source_system_list', mode='after')
    @classmethod
    def validate_source_system_list(cls, value: list[SPHNSourceSystem]) -> list[SPHNSourceSystem]:
        if len(value) == 0:
            raise ValueError("SPHN 'has_source_system' list must be a non-empty list.")
        if not all(isinstance(item, SPHNSourceSystem) for item in value):
            raise TypeError("One or more items in the SPHN 'has_source_system' list are not SPHN SourceSystem instances.")
        return value


    @model_validator(mode='after')
    def validate_sphn_sample_fixation_type_value_set_member(self) -> Self:
        if self.has_fixation_type is not None:
            if not is_clean_string(self.has_fixation_type):
                raise ValueError("SPHN 'has_fixation_type' value is not a valid clean string")
            if not self.sphn_schema.is_sphn_sample_fixation_type_value_set_member(self.has_fixation_type):
                raise ValueError(f"SPHN 'has_fixation_type' value: '{self.has_fixation_type}' is not a SPHN 'Sample_fixationType' value set member")
        return self


    @model_validator(mode='after')
    def validate_sphn_sample_primary_container_value_set_member(self) -> Self:
        if self.has_primary_container is not None:
            if not is_clean_string(self.has_primary_container):
                raise ValueError("SPHN 'has_primary_container' value is not a valid clean string")
            if not self.sphn_schema.is_sphn_sample_primary_container_value_set_member(self.has_primary_container):
                raise ValueError(f"SPHN 'has_primary_container' value: '{self.has_primary_container}' is not a SPHN 'Sample_primaryContainer' value set member")
        return self

    # -----------------------------------------------------------------------------------------------------------------

    #
    # Edwin 2026-12-16
    #
    def __eq__(self, other):
        if not isinstance(other, type(self)):
            return NotImplemented
        return (
                    self.has_collection_datetime,
                    sorted(self.has_identifier_list or []),
                    sorted(self.has_shared_identifier_list or []),
                    UnorderedList(self.has_material_type_code_list),
                    self.has_body_site,
                    self.has_fixation_type,
                    self.has_primary_container,
                    self.has_medical_device,
                    self.has_subject_pseudo_identifier,
                    self.has_administrative_case,
                    UnorderedList(self.has_source_system_list)
                ) == (
                    other.has_collection_datetime,
                    sorted(other.has_identifier_list or []),
                    sorted(other.has_shared_identifier_list or []),
                    UnorderedList(other.has_material_type_code_list),
                    other.has_body_site,
                    other.has_fixation_type,
                    other.has_primary_container,
                    other.has_medical_device,
                    other.has_subject_pseudo_identifier,
                    other.has_administrative_case,
                    UnorderedList(other.has_source_system_list)
                )

    # -----------------------------------------------------------------------------------------------------------------
    # Public functions
    # -----------------------------------------------------------------------------------------------------------------

    #
    # Edwin 2026-12-16
    #
    def add_sphn_source_system(self, source_system: SPHNSourceSystem) -> None:
        """
        Adds the source_system to the list
        """
        # Checks
        assert isinstance(source_system, SPHNSourceSystem)

        if source_system not in self.has_source_system_list:
            self.has_source_system_list.append(source_system)

    #
    # Edwin 2026-12-16
    #
    # This is a Core Concept
    def get_json_dict(self, content: dict, source_concept_id: str|None=None, write_target_concept: bool=False) -> dict:
        """
        Gets the dict for json output
        """
        # Checks
        assert isinstance(content, dict)
        assert source_concept_id is None or is_valid_string(source_concept_id)

        # Part 1: Create the JSON description of the reference to the instance

        json_dict_ref = {
            "id": f"{self.id}"
        }

        if write_target_concept is True:
            json_dict_ref["target_concept"] = SPHN.Sample

        # Part 2: Create the JSON description of the instance for the 'content'

        json_dict_content = {
            "id": f"{self.id}"
        }

        if self.has_administrative_case is not None:
            json_dict_content[f"{SPHN.hasAdministrativeCase.n3(self.sphn_schema.namespace_manager())}"] = self.has_administrative_case.get_json_dict(content, self.id)

        if self.has_body_site is not None:
            json_dict_content[f"{SPHN.hasBodySite.n3(self.sphn_schema.namespace_manager())}"] = self.has_body_site.get_json_dict(content, self.id)

        if self.has_collection_datetime is not None:
            json_dict_content[f"{SPHN.hasCollectionDateTime.n3(self.sphn_schema.namespace_manager())}"] = self.has_collection_datetime.isoformat(timespec='milliseconds')

        if self.has_fixation_type is not None:
            json_dict_content[f"{SPHN.hasFixationType.n3(self.sphn_schema.namespace_manager())}"] = {
                "iri": SPHN_IND + self.has_fixation_type
            }

        if self.has_identifier_list is not None and len(self.has_identifier_list) > 0:
            json_dict_content[f"{SPHN.hasIdentifier.n3(self.sphn_schema.namespace_manager())}"] = list(self.has_identifier_list)

        if self.has_material_type_code_list is not None and len(self.has_material_type_code_list) > 0:
            json_dict_content[f"{SPHN.hasMaterialTypeCode.n3(self.sphn_schema.namespace_manager())}"] = [material_type_code.get_json_dict(content, self.id) for material_type_code in self.has_material_type_code_list]

        if self.has_medical_device is not None:
            json_dict_content[f"{SPHN.hasMedicalDevice.n3(self.sphn_schema.namespace_manager())}"] = self.has_medical_device.get_json_dict(content, self.id)

        if self.has_primary_container is not None:
            json_dict_content[f"{SPHN.hasPrimaryContainer.n3(self.sphn_schema.namespace_manager())}"] = {
                "iri": SPHN_IND + self.has_primary_container
            }

        if self.has_shared_identifier_list is not None and len(self.has_shared_identifier_list) > 0:
            json_dict_content[f"{SPHN.hasSharedIdentifier.n3(self.sphn_schema.namespace_manager())}"] = list(self.has_shared_identifier_list)

        if self.has_source_system_list is not None and len(self.has_source_system_list)>0:
            json_dict_content[f"{SPHN.hasSourceSystem.n3(self.sphn_schema.namespace_manager())}"] = [source_system.get_json_dict(content, self.id) for source_system in self.has_source_system_list]

        # subject = <prefix:classname>
        subject = f"{SPHN.Sample.n3(self.sphn_schema.namespace_manager())}"

        # Check if 'subject'-list already exists in the JSON 'content'
        if subject in content:
            # 'Subject'-list does exist in the JSON 'content'
            # Check if instance JSON description is already in the 'subject'-list in the JSON 'content'
            subject_list = content[subject]
            for item_dict in subject_list:
                if "id" in item_dict and item_dict["id"] == self.id:
                    # Already in the 'subject'-list in 'content', we don't add it
                    break
            else:
                # Not in the 'subject'-list in 'content', so we can add it
                content[subject].append(json_dict_content)

        else:
            # 'Subject'-list does not exist in the JSON 'content'
            content[subject] = [json_dict_content]

        # Return the JSON description of the reference to the instance
        return json_dict_ref
