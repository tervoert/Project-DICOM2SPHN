"""
sphn_clinical_trial_study.py:
    Part of the example dicom2sphn package.
    It contains the SPHNClinicalTrialStudy class, which represents the SPHN ClinicalTrialStudy concept in the SPHN schema
    (see docs/Clinical-Trial-Study.md).
"""

from pydantic import Field, ValidationInfo, field_validator

from ..sphn_schema_graph import SPHN, SPHNSchemaGraph
from ..tools import generate_id, is_valid_string
from .sphn_concept import SPHNConcept, UnorderedList
from .sphn_imaging_procedure import SPHNImagingProcedure


#
# The SPHN ClinicalTrialStudy class representing the SPHN ClinicalTrialStudy concept in the SPHN schema.
# No other concept refers to it, and it has no subject pseudo identifier or source system: it is linked to the patient
# only through its Imaging Procedures.
#
class SPHNClinicalTrialStudy(SPHNConcept):

    has_identifier: str|None=None                                       # (0:1) xsd:string: DICOM Clinical Trial Protocol ID (0012,0020)
    has_name: str|None=None                                             # (0:1) xsd:string: DICOM Clinical Trial Protocol Name (0012,0021)
    has_imaging_procedure_list: list[SPHNImagingProcedure]|None=None    # (0:n) SPHN ImagingProcedure (list)

    sphn_schema: SPHNSchemaGraph
    id: str = Field(default_factory=lambda: generate_id())

    @field_validator('has_identifier', 'has_name', mode='after')
    @classmethod
    def validate_string_or_none(cls, value: str|None, info: ValidationInfo) -> str|None:
        if value is not None and not is_valid_string(value):
            raise ValueError(f"SPHN '{info.field_name}' value '{value}' is not a valid string")
        return value

    @field_validator('has_imaging_procedure_list', mode='after')
    @classmethod
    def validate_imaging_procedure_list(cls, value: list[SPHNImagingProcedure]|None) -> list[SPHNImagingProcedure]|None:
        if value is not None:
            if len(value) == 0:
                raise ValueError("SPHN 'has_imaging_procedure_list' must be None or a non-empty list")
            if not all(isinstance(item, SPHNImagingProcedure) for item in value):
                raise ValueError("SPHN 'has_imaging_procedure_list' items must be SPHN ImagingProcedures")
        return value

    # -----------------------------------------------------------------------------------------------------------------

    #
    # Edwin 2026-12-23
    #
    def __eq__(self, other):
        if not isinstance(other, type(self)):
            return NotImplemented
        return (
                    self.has_identifier,
                    self.has_name,
                    UnorderedList(self.has_imaging_procedure_list)
                ) == (
                    other.has_identifier,
                    other.has_name,
                    UnorderedList(other.has_imaging_procedure_list)
                )

    # -----------------------------------------------------------------------------------------------------------------
    # Public functions
    # -----------------------------------------------------------------------------------------------------------------

    #
    # Edwin 2026-12-23
    #
    def get_json_dict(self, content: dict, source_concept_id: str|None=None, write_target_concept: bool=False) -> dict:
        """
        Gets the dict for json output. Write the Imaging Procedures first: here they are only referenced.
        """
        # Checks
        assert isinstance(content, dict)
        assert source_concept_id is None or is_valid_string(source_concept_id)

        # Part 1: Create the JSON description of the reference to the instance

        json_dict_ref = {
            "id": f"{self.id}"
        }

        if write_target_concept is True:
            json_dict_ref["target_concept"] = SPHN.ClinicalTrialStudy

        # Part 2: Create the JSON description of the instance for the 'content'

        json_dict_content = {
            "id": f"{self.id}"
        }

        if self.has_identifier is not None:
            json_dict_content[f"{SPHN.hasIdentifier.n3(self.sphn_schema.namespace_manager())}"] = self.has_identifier

        if self.has_imaging_procedure_list is not None and len(self.has_imaging_procedure_list)>0:
            json_dict_content[f"{SPHN.hasImagingProcedure.n3(self.sphn_schema.namespace_manager())}"] = [imaging_procedure.get_json_dict(content, self.id) for imaging_procedure in self.has_imaging_procedure_list]

        if self.has_name is not None:
            json_dict_content[f"{SPHN.hasName.n3(self.sphn_schema.namespace_manager())}"] = self.has_name

        # subject = <prefix:classname>
        subject = f"{SPHN.ClinicalTrialStudy.n3(self.sphn_schema.namespace_manager())}"

        # Add the instance once to the 'subject'-list in the JSON 'content'
        subject_list = content.setdefault(subject, [])
        if not any("id" in item_dict and item_dict["id"] == self.id for item_dict in subject_list):
            subject_list.append(json_dict_content)

        # Return the JSON description of the reference to the instance
        return json_dict_ref
