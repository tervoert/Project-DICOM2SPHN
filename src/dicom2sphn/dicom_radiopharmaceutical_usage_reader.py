"""
dicom_radiopharmaceutical_usage_reader.py:
    Part of the example dicom2sphn package.
    It contains the functions that read the DICOM Radiopharmaceutical Usage functional group (0018,9737) of enhanced
    PET images, and select the SPHN RadiopharmaceuticalAdministrationEvents of the SPHN PET ImagingFrame: the events
    of the Radiopharmaceutical Agent Numbers (0018,9729) used for the frame, or all events of the instance.
    See docs/Radiopharmaceuticals.md.
"""

from pydicom import Dataset
from pydicom.sequence import Sequence

from .context import Context
from .dicom_pet_isotope_module_reader import (
    get_radiopharmaceutical_agent_number_from_dicom,
)
from .sphn_concepts.sphn_radiopharmaceutical_administration_event import (
    SPHNRadiopharmaceuticalAdministrationEvent,
)
from .tools import is_valid_string
from .value_selection import select_first_available_value


#
# Edwin 2026-12-14
#
def select_sphn_radiopharmaceutical_administration_events_for_frame(context: Context, indent: int=0) -> list[SPHNRadiopharmaceuticalAdministrationEvent]|None:
    """
    Returns the SPHN RadiopharmaceuticalAdministrationEvents of the current frame, or None if there are none:
        - Enhanced PET with a Radiopharmaceutical Usage Sequence (PerFrame, otherwise Shared): the events of the instance
          with the Radiopharmaceutical Agent Numbers of the sequence.
        - Otherwise (legacy PET, or no usage sequence): all events of the instance.
    Parameters:
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """
    # Check
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger
    data_store = context.data_store

    events = data_store.instance_level_radiopharmaceutical_administration_event_list or []

    agent_number_list: list[int]|None = select_first_available_value((
        ("PerFrame", data_store.perframe_frame_radiopharmaceutical_agent_number_list),
        ("Shared frame", data_store.shared_frame_radiopharmaceutical_agent_number_list),
    ), "RadiopharmaceuticalUsageSequence", context, indent=indent)

    if agent_number_list is None:
        selected = [event for _, event in events]
    else:
        selected = []
        for agent_number in agent_number_list:
            agent_events = [event for number, event in events if number == agent_number]
            if not agent_events:
                logger.debug(" "*(indent+0) + f"No SPHN RadiopharmaceuticalAdministrationEvent for the Radiopharmaceutical Agent Number '{agent_number}'")
            selected.extend(agent_events)

    # Each event once (the same event object can be stored for more agent numbers)
    unique: list[SPHNRadiopharmaceuticalAdministrationEvent] = []
    for event in selected:
        if all(event is not item for item in unique):
            unique.append(event)

    logger.debug(" "*(indent+0) + f"SPHN RadiopharmaceuticalAdministrationEvents of the frame: '{len(unique)}' "
                                  f"(events of the instance: '{len(events)}', agent numbers used: '{agent_number_list}')")

    return unique or None


#
# Edwin 2026-12-14
#
def get_radiopharmaceutical_usage_agent_number_list_from_dicom(
        functional_group_item: Dataset,
        level: str,
        context: Context,
        indent: int=0
    ) -> list[int]|None:
    """
    Returns the Radiopharmaceutical Agent Numbers of the DICOM Radiopharmaceutical Usage Sequence of a Shared or PerFrame
    functional group item: the radiopharmaceuticals used for the frame(s), or None if the sequence is not present or
    has no valid agent number.
    Parameters:
        - functional_group_item: An item of the SharedFunctionalGroupsSequence or PerFrameFunctionalGroupsSequence
        - level: The level of the values (used for logging), e.g. "PerFrame" or "Shared frame"
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0018,9737)
    # Keyword:              RadiopharmaceuticalUsageSequence
    # Value Representation: Sequence (SQ)
    # Type:	                Required (1) in the Radiopharmaceutical Usage macro of the Enhanced PET Image, one or more items

    # Tag:                  (0018,9729)
    # Keyword:              RadiopharmaceuticalAgentNumber
    # Value Representation: Unsigned Short (US)
    # Value Multiplicity:   1
    # Type:	                Required (1): refers to the item of the Radiopharmaceutical Information Sequence (0054,0016) with the same number

    # Location:
    #   [Shared|PerFrame]FunctionalGroupsSequence > RadiopharmaceuticalUsageSequence > RadiopharmaceuticalAgentNumber
    # See the Radiopharmaceutical Usage functional group macro of the Enhanced PET Image (DICOM PS3.3, C.8.22)

    # Check
    assert isinstance(functional_group_item, Dataset)
    assert is_valid_string(level)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    usage_sequence = functional_group_item.get("RadiopharmaceuticalUsageSequence", None)
    if usage_sequence is None:
        logger.debug(" "*(indent+0) + f"DICOM {level} RadiopharmaceuticalUsageSequence tag was not found or empty")
        return None

    if not isinstance(usage_sequence, Sequence):
        logger.warning(" "*(indent+0) + f"DICOM {level} RadiopharmaceuticalUsageSequence tag has an unknown format")
        return None

    agent_number_list: list[int] = []

    for usage_item in usage_sequence:

        if not isinstance(usage_item, Dataset):
            logger.warning(" "*(indent+0) + f"DICOM {level} RadiopharmaceuticalUsageSequence item has an unknown format")
            continue

        agent_number = get_radiopharmaceutical_agent_number_from_dicom(usage_item, context, indent=indent)
        if agent_number is not None and agent_number not in agent_number_list:
            agent_number_list.append(agent_number)

    logger.debug(" "*(indent+0) + f"{level} RadiopharmaceuticalUsageSequence agent numbers: '{agent_number_list}'")

    return agent_number_list or None
