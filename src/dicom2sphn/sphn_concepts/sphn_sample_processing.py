"""
sphn_sample_processing.py:
    Part of the example dicom2sphn package.
    It contains the SPHNSampleProcessing class, which represents the SPHN Sample Processing concept in the SPHN schema.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import Field, ValidationInfo, field_validator
from rdflib import URIRef

from ..sphn_schema_graph import SPHN, SPHNSchemaGraph
from ..tools import generate_id, is_valid_string
from .sphn_administrative_case import SPHNAdministrativeCase
from .sphn_code import SPHNCode
from .sphn_concept import SPHNConcept, UnorderedList, get_local_name
from .sphn_quality_control_metric import SPHNQualityControlMetric
from .sphn_sample import SPHNSample
from .sphn_source_system import SPHNSourceSystem
from .sphn_standard_operating_procedure import SPHNStandardOperatingProcedure
from .sphn_subject_pseudo_identifier import SPHNSubjectPseudoIdentifier


#
# The SPHN Sample Processing class representing the SPHN Sample Processing concept in the SPHN schema.
#   "a process that prepares a sample for a subsequent process"
#
class SPHNSampleProcessing(SPHNConcept):

    has_code: SPHNCode|None=None                                                    # (0:1) SPHN Code
    has_start_datetime: datetime|None=None                                          # (0:1) xsd:dateTime
    has_input_list: list[SPHNSample]|None=None                                      # (0:n) SPHN Sample
    has_output_list: list[SPHNSample]|None=None                                     # (0:n) SPHN Sample, an SPHN TumorSpecimen is not allowed
    has_predecessor_list: list[SPHNSampleProcessing]|None=None                      # (0:n) SPHN SampleProcessing
    has_standard_operating_procedure: SPHNStandardOperatingProcedure|None=None      # (0:1) SPHN StandardOperatingProcedure
    has_quality_control_metric_list: list[SPHNQualityControlMetric]|None=None       # (0:n) SPHN QualityControlMetric

    has_subject_pseudo_identifier_list: list[SPHNSubjectPseudoIdentifier]|None=None # (0:n) SPHN Subject Pseudo Identifier
    has_administrative_case_list: list[SPHNAdministrativeCase]|None=None            # (0:n) SPHN Administrative Case
    has_source_system_list: list[SPHNSourceSystem]                                  # (1:n) SPHN SourceSystem (list)

    sphn_schema: SPHNSchemaGraph
    id: str = Field(default_factory=lambda: generate_id())


    @field_validator('has_input_list', 'has_output_list', mode='after')
    @classmethod
    def validate_sample_list(cls, value: list[SPHNSample]|None, info: ValidationInfo) -> list[SPHNSample]|None:
        if value is not None:
            if len(value) == 0:
                raise ValueError(f"SPHN '{info.field_name}' must be a non-empty list or None")
            if not all(isinstance(item, SPHNSample) for item in value):
                raise TypeError(f"One or more items in the SPHN '{info.field_name}' are not SPHN Sample instances.")
        return value


    @field_validator('has_predecessor_list', mode='after')
    @classmethod
    def validate_predecessor_list(cls, value: list[SPHNSampleProcessing]|None) -> list[SPHNSampleProcessing]|None:
        if value is not None:
            if len(value) == 0:
                raise ValueError("SPHN 'has_predecessor' list must be a non-empty list or None")
            if not all(isinstance(item, SPHNSampleProcessing) for item in value):
                raise TypeError("One or more items in the SPHN 'has_predecessor' list are not SPHN SampleProcessing instances.")
        return value


    @field_validator('has_quality_control_metric_list', mode='after')
    @classmethod
    def validate_quality_control_metric_list(cls, value: list[SPHNQualityControlMetric]|None) -> list[SPHNQualityControlMetric]|None:
        if value is not None:
            if len(value) == 0:
                raise ValueError("SPHN 'has_quality_control_metric' list must be a non-empty list or None")
            if not all(isinstance(item, SPHNQualityControlMetric) for item in value):
                raise TypeError("One or more items in the SPHN 'has_quality_control_metric' list are not SPHN QualityControlMetric instances.")
        return value


    @field_validator('has_subject_pseudo_identifier_list', mode='after')
    @classmethod
    def validate_subject_pseudo_identifier_list(cls, value: list[SPHNSubjectPseudoIdentifier]|None) -> list[SPHNSubjectPseudoIdentifier]|None:
        if value is not None:
            if len(value) == 0:
                raise ValueError("SPHN 'has_subject_pseudo_identifier' list must be a non-empty list or None")
            if not all(isinstance(item, SPHNSubjectPseudoIdentifier) for item in value):
                raise TypeError("One or more items in the SPHN 'has_subject_pseudo_identifier' list are not SPHN SubjectPseudoIdentifier instances.")
        return value


    @field_validator('has_administrative_case_list', mode='after')
    @classmethod
    def validate_administrative_case_list(cls, value: list[SPHNAdministrativeCase]|None) -> list[SPHNAdministrativeCase]|None:
        if value is not None:
            if len(value) == 0:
                raise ValueError("SPHN 'has_administrative_case' list must be a non-empty list or None")
            if not all(isinstance(item, SPHNAdministrativeCase) for item in value):
                raise TypeError("One or more items in the SPHN 'has_administrative_case' list are not SPHN AdministrativeCase instances.")
        return value


    @field_validator('has_source_system_list', mode='after')
    @classmethod
    def validate_source_system_list(cls, value: list[SPHNSourceSystem]) -> list[SPHNSourceSystem]:
        if len(value) == 0:
            raise ValueError("SPHN 'has_source_system' list must be a non-empty list.")
        if not all(isinstance(item, SPHNSourceSystem) for item in value):
            raise TypeError("One or more items in the SPHN 'has_source_system' list are not SPHN SourceSystem instances.")
        return value

    # -----------------------------------------------------------------------------------------------------------------

    #
    # Edwin 2026-12-16
    #
    # Note: The predecessors are compared by their content (recursively), the processing steps must not form a cycle.
    def __eq__(self, other):
        # The same class: an SPHN Sample never equals an SDPI TissueSection with the same Sample properties
        if type(other) is not type(self):
            return NotImplemented
        return (
                    self.has_code,
                    self.has_start_datetime,
                    UnorderedList(self.has_input_list),
                    UnorderedList(self.has_output_list),
                    UnorderedList(self.has_predecessor_list),
                    self.has_standard_operating_procedure,
                    UnorderedList(self.has_quality_control_metric_list),
                    UnorderedList(self.has_subject_pseudo_identifier_list),
                    UnorderedList(self.has_administrative_case_list),
                    UnorderedList(self.has_source_system_list)
                ) == (
                    other.has_code,
                    other.has_start_datetime,
                    UnorderedList(other.has_input_list),
                    UnorderedList(other.has_output_list),
                    UnorderedList(other.has_predecessor_list),
                    other.has_standard_operating_procedure,
                    UnorderedList(other.has_quality_control_metric_list),
                    UnorderedList(other.has_subject_pseudo_identifier_list),
                    UnorderedList(other.has_administrative_case_list),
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
    # Edwin 2026-12-22
    #
    def get_rdf_class(self) -> URIRef:
        """
        Returns the RDF class of the instance: sphn:SampleProcessing. A subclass (e.g. sdpi:Staining) returns its own class.
        """
        return SPHN.SampleProcessing

    #
    # Edwin 2026-12-22
    #
    def get_json_property_dict(self, content: dict) -> dict[URIRef, object]:
        """
        Returns the JSON values of the properties that are set, by property IRI. get_json_dict writes them in alphabetical
            order of the local name. A subclass adds its own properties to the dict of super().get_json_property_dict().
        """
        assert isinstance(content, dict)

        property_dict: dict[URIRef, object] = {}

        # The samples and predecessors can be of a subclass (e.g. sdpi:TissueSection, sdpi:Staining): the target concept is written

        if self.has_administrative_case_list is not None and len(self.has_administrative_case_list) > 0:
            property_dict[SPHN.hasAdministrativeCase] = [administrative_case.get_json_dict(content, self.id) for administrative_case in self.has_administrative_case_list]

        if self.has_code is not None:
            property_dict[SPHN.hasCode] = self.has_code.get_json_dict(content, self.id)

        if self.has_input_list is not None and len(self.has_input_list) > 0:
            property_dict[SPHN.hasInput] = [sample.get_json_dict(content, self.id, write_target_concept=True) for sample in self.has_input_list]

        if self.has_output_list is not None and len(self.has_output_list) > 0:
            property_dict[SPHN.hasOutput] = [sample.get_json_dict(content, self.id, write_target_concept=True) for sample in self.has_output_list]

        if self.has_predecessor_list is not None and len(self.has_predecessor_list) > 0:
            property_dict[SPHN.hasPredecessor] = [predecessor.get_json_dict(content, self.id, write_target_concept=True) for predecessor in self.has_predecessor_list]

        if self.has_quality_control_metric_list is not None and len(self.has_quality_control_metric_list) > 0:
            property_dict[SPHN.hasQualityControlMetric] = [quality_control_metric.get_json_dict(content, self.id) for quality_control_metric in self.has_quality_control_metric_list]

        if self.has_source_system_list is not None and len(self.has_source_system_list)>0:
            property_dict[SPHN.hasSourceSystem] = [source_system.get_json_dict(content, self.id) for source_system in self.has_source_system_list]

        if self.has_standard_operating_procedure is not None:
            property_dict[SPHN.hasStandardOperatingProcedure] = self.has_standard_operating_procedure.get_json_dict(content, self.id)

        if self.has_start_datetime is not None:
            property_dict[SPHN.hasStartDateTime] = self.has_start_datetime.isoformat(timespec='milliseconds')

        return property_dict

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
            json_dict_ref["target_concept"] = self.get_rdf_class()

        # Part 2: Create the JSON description of the instance for the 'content'

        json_dict_content = {
            "id": f"{self.id}"
        }

        # subject = <prefix:classname>
        subject = f"{self.get_rdf_class().n3(self.sphn_schema.namespace_manager())}"

        # Add the instance to the 'subject'-list in the JSON 'content' first, so that a (wrong) cycle of predecessors
        # ends here instead of recursing forever. The dict is filled below; it is the same object in the list.
        if subject in content:
            # 'Subject'-list does exist in the JSON 'content'
            # Check if instance JSON description is already in the 'subject'-list in the JSON 'content'
            for item_dict in content[subject]:
                if "id" in item_dict and item_dict["id"] == self.id:
                    # Already in the 'subject'-list in 'content', we don't add it again
                    return json_dict_ref
            content[subject].append(json_dict_content)
        else:
            # 'Subject'-list does not exist in the JSON 'content'
            content[subject] = [json_dict_content]

        # The properties in alphabetical order of their local name (also those of a subclass, see get_json_property_dict)
        property_dict = self.get_json_property_dict(content)
        for property_iri in sorted(property_dict, key=get_local_name):
            json_dict_content[f"{property_iri.n3(self.sphn_schema.namespace_manager())}"] = property_dict[property_iri]

        # Return the JSON description of the reference to the instance
        return json_dict_ref


# Safety net for the self reference in has_predecessor_list: pydantic (2.13) already resolves it when the class is
# created, so this does nothing then. It makes sure the model is complete at import time, also with other pydantic
# versions or if the module changes. See docs/Sample-Processing.md.
SPHNSampleProcessing.model_rebuild()
