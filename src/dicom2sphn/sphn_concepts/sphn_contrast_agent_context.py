"""
sphn_contrast_agent_context.py:
    Part of the example dicom2sphn package.
    It contains the SPHNContrastAgentContext class, which represents the SPHN Contrast Agent Context concept in the SPHN schema.
"""

from typing import Self

from pydantic import Field, model_validator

from ..sphn_schema_graph import SPHN, SPHNSchemaGraph
from ..tools import (
    generate_id,
    is_valid_string,
)
from .sphn_concept import SPHNConcept
from .sphn_contrast_agent_administration_event import (
    SPHNContrastAgentAdministrationEvent,
)
from .sphn_contrast_agent_phase import SPHNContrastAgentPhase


#
# The SPHNContrastAgentContext class representing the SPHN Contrast Agent Context concept in the SPHN schema.
#
class SPHNContrastAgentContext(SPHNConcept):

    has_contrast_agent_administration_event: SPHNContrastAgentAdministrationEvent|None=None  # (0:1) SPHN ContrastAgentAdministrationEvent
    has_contrast_agent_phase: SPHNContrastAgentPhase|None=None                               # (0:1) SPHN ContrastAgentPhase

    sphn_schema: SPHNSchemaGraph
    id: str = Field(default_factory=lambda: generate_id())

    @model_validator(mode='after')
    def validate_not_empty(self) -> Self:
        if self.has_contrast_agent_administration_event is None and self.has_contrast_agent_phase is None:
            raise ValueError("SPHN ContrastAgentContext must have a contrast agent administration event, a contrast agent phase, or both")
        return self


    # -----------------------------------------------------------------------------------------------------------------

    #
    # Edwin 2026-12-14
    #
    def __eq__(self, other):
        if not isinstance(other, type(self)):
            return NotImplemented
        return (
                    self.has_contrast_agent_administration_event,
                    self.has_contrast_agent_phase
                ) == (
                    other.has_contrast_agent_administration_event,
                    other.has_contrast_agent_phase
                )

    # -----------------------------------------------------------------------------------------------------------------
    # Public functions
    # -----------------------------------------------------------------------------------------------------------------


    #
    # Edwin 2026-12-14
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
            json_dict_content_inline["target_concept"] = SPHN.ContrastAgentContext

        if self.has_contrast_agent_administration_event is not None:  # Added
            json_dict_content_inline[f"{SPHN.hasContrastAgentAdministrationEvent.n3(self.sphn_schema.namespace_manager())}"] = self.has_contrast_agent_administration_event.get_json_dict(content, self.id)

        if self.has_contrast_agent_phase is not None:  # Added
            json_dict_content_inline[f"{SPHN.hasContrastAgentPhase.n3(self.sphn_schema.namespace_manager())}"] = self.has_contrast_agent_phase.get_json_dict(content, self.id)

        # Return the JSON description
        return json_dict_content_inline

