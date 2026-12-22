"""
sdpi_histology_slide.py:
    Part of the example dicom2sphn package.
    It contains the SDPIHistologySlide class, which represents the SDPI Histology Slide concept in the SDPI schema.
"""

from typing import Self

from pydantic import Field, ValidationInfo, field_validator, model_validator
from rdflib import URIRef

from ..sphn_concepts.sphn_administrative_case import SPHNAdministrativeCase
from ..sphn_concepts.sphn_code import SPHNCode
from ..sphn_concepts.sphn_concept import UnorderedList, get_local_name
from ..sphn_concepts.sphn_sample import SPHNSample
from ..sphn_concepts.sphn_source_system import SPHNSourceSystem
from ..sphn_concepts.sphn_subject_pseudo_identifier import SPHNSubjectPseudoIdentifier
from ..sphn_schema_graph import SDPI, SPHN, SPHNSchemaGraph
from ..tools import generate_id, is_valid_string
from .sdpi_concept import SDPIConcept


#
# The SDPI Histology Slide class representing the SDPI Histology Slide concept in the SDPI schema.
#   "container used to hold samples for examination under a microscope" (equivalent to SNOMED CT 433466003 |Microscope slide|)
# DICOM: the Specimen Module of the whole-slide instances: Container Identifier (0040,0512), Barcode Value (2200,0005),
#   Container Type Code Sequence (0040,0518) and the specimens of the Specimen Description Sequence (0040,0560).
#
class SDPIHistologySlide(SDPIConcept):

    has_identifier_list: list[str]|None=None                                # (0:n) xsd:string
    has_type_code: SPHNCode|None=None                                       # (0:1) SNOMED CT 433466003 |Microscope slide| or a descendant
    has_barcode: str|None=None                                              # (0:1) xsd:string
    has_description: str|None=None                                          # (0:1) xsd:string
    has_sample_list: list[SPHNSample]|None=None                             # (0:n) SPHN Sample (e.g. SDPI TissueSection)

    has_subject_pseudo_identifier: SPHNSubjectPseudoIdentifier              # (1:1) SPHN Subject Pseudo Identifier
    has_administrative_case: SPHNAdministrativeCase|None=None               # (0:1) SPHN Administrative Case        # Not Implemented
    has_source_system_list: list[SPHNSourceSystem]                          # (1:n) SPHN SourceSystem (list)

    sphn_schema: SPHNSchemaGraph
    id: str = Field(default_factory=lambda: generate_id())


    @field_validator('has_identifier_list', mode='after')
    @classmethod
    def validate_identifier_list(cls, value: list[str]|None) -> list[str]|None:
        if value is not None:
            if len(value) == 0:
                raise ValueError("SDPI 'has_identifier' list must be a non-empty list or None")
            if not all(is_valid_string(item) for item in value):
                raise ValueError("One or more items in the SDPI 'has_identifier' list are not valid strings")
        return value

    @field_validator('has_barcode', 'has_description', mode='after')
    @classmethod
    def validate_string_or_none(cls, value: str|None, info: ValidationInfo) -> str|None:
        if value is not None and not is_valid_string(value):
            raise ValueError(f"SDPI '{info.field_name}' value is not a valid string")
        return value

    @field_validator('has_type_code', mode='after')
    @classmethod
    def validate_type_code(cls, value: SPHNCode|None) -> SPHNCode|None:
        # The SDPI schema allows SNOMED CT 433466003 |Microscope slide| and its descendants (checked by the reader)
        if value is not None and value.has_coding_system_and_version != 'SNOMED':
            raise ValueError("SDPI 'has_type_code' must be a SNOMED CT code (433466003 |Microscope slide| or a descendant)")
        return value

    @field_validator('has_sample_list', mode='after')
    @classmethod
    def validate_sample_list(cls, value: list[SPHNSample]|None) -> list[SPHNSample]|None:
        if value is not None:
            if len(value) == 0:
                raise ValueError("SDPI 'has_sample' list must be a non-empty list or None")
            if not all(isinstance(item, SPHNSample) for item in value):
                raise TypeError("One or more items in the SDPI 'has_sample' list are not SPHN Sample instances.")
        return value

    @field_validator('has_source_system_list', mode='after')
    @classmethod
    def validate_source_system_list(cls, value: list[SPHNSourceSystem]) -> list[SPHNSourceSystem]:
        if len(value) == 0:
            raise ValueError("SDPI 'has_source_system' list must be a non-empty list.")
        if not all(isinstance(item, SPHNSourceSystem) for item in value):
            raise TypeError("One or more items in the SDPI 'has_source_system' list are not SPHN SourceSystem instances.")
        return value

    @model_validator(mode='after')
    def validate_sdpi_schema_is_loaded(self) -> Self:
        if not self.sphn_schema.has_sdpi_schema():
            raise ValueError("The SDPI HistologySlide needs the SDPI RDF schema ([SDPI] sdpi_rdf_schema_file_path)")
        return self

    # -----------------------------------------------------------------------------------------------------------------

    #
    # Edwin 2026-12-22
    #
    def __eq__(self, other):
        if type(other) is not type(self):
            return NotImplemented
        return (
                    sorted(self.has_identifier_list or []),
                    self.has_type_code,
                    self.has_barcode,
                    self.has_description,
                    UnorderedList(self.has_sample_list),
                    self.has_subject_pseudo_identifier,
                    self.has_administrative_case,
                    UnorderedList(self.has_source_system_list)
                ) == (
                    sorted(other.has_identifier_list or []),
                    other.has_type_code,
                    other.has_barcode,
                    other.has_description,
                    UnorderedList(other.has_sample_list),
                    other.has_subject_pseudo_identifier,
                    other.has_administrative_case,
                    UnorderedList(other.has_source_system_list)
                )

    # -----------------------------------------------------------------------------------------------------------------
    # Public functions
    # -----------------------------------------------------------------------------------------------------------------

    #
    # Edwin 2026-12-22
    #
    def get_json_property_dict(self, content: dict) -> dict[URIRef, object]:
        """
        Returns the JSON values of the properties that are set, by property IRI (written in alphabetical order of the local name)
        """
        assert isinstance(content, dict)

        property_dict: dict[URIRef, object] = {}

        if self.has_administrative_case is not None:
            property_dict[SPHN.hasAdministrativeCase] = self.has_administrative_case.get_json_dict(content, self.id)

        if self.has_barcode is not None:
            property_dict[SDPI.hasBarcode] = self.has_barcode

        if self.has_description is not None:
            property_dict[SPHN.hasDescription] = self.has_description

        if self.has_identifier_list is not None and len(self.has_identifier_list) > 0:
            property_dict[SPHN.hasIdentifier] = list(self.has_identifier_list)

        if self.has_sample_list is not None and len(self.has_sample_list) > 0:
            # sphn:hasSample has a union range (sphn:Sample and its subclasses): the target concept is written
            property_dict[SPHN.hasSample] = [sample.get_json_dict(content, self.id, write_target_concept=True) for sample in self.has_sample_list]

        if self.has_source_system_list is not None and len(self.has_source_system_list) > 0:
            property_dict[SPHN.hasSourceSystem] = [source_system.get_json_dict(content, self.id) for source_system in self.has_source_system_list]

        if self.has_type_code is not None:
            property_dict[SPHN.hasTypeCode] = self.has_type_code.get_json_dict(content, self.id)

        return property_dict

    #
    # Edwin 2026-12-22
    #
    # This is a Core Concept
    def get_json_dict(self, content: dict, source_concept_id: str|None=None, write_target_concept: bool=False) -> dict:
        """
        Gets the dict for json output
        """
        # Checks
        assert isinstance(content, dict)
        assert source_concept_id is None or is_valid_string(source_concept_id)

        nm = self.sphn_schema.namespace_manager()

        # Part 1: Create the JSON description of the reference to the instance

        json_dict_ref = {
            "id": f"{self.id}"
        }

        if write_target_concept is True:
            json_dict_ref["target_concept"] = SDPI.HistologySlide

        # Part 2: Create the JSON description of the instance for the 'content'

        json_dict_content = {
            "id": f"{self.id}"
        }

        property_dict = self.get_json_property_dict(content)
        for property_iri in sorted(property_dict, key=get_local_name):
            json_dict_content[f"{property_iri.n3(nm)}"] = property_dict[property_iri]

        # subject = <prefix:classname>
        subject = f"{SDPI.HistologySlide.n3(nm)}"

        # Check if 'subject'-list already exists in the JSON 'content'
        if subject in content:
            # 'Subject'-list does exist in the JSON 'content'
            # Check if instance JSON description is already in the 'subject'-list in the JSON 'content'
            for item_dict in content[subject]:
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
