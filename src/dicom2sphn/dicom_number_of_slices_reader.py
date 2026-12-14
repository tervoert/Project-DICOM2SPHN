"""
dicom_number_of_slices_reader.py:
    Part of the example dicom2sphn package.
    It contains the functions that read the number of slices of the volume (stack) that a DICOM frame belongs to,
    for the has_number_of_slices of the SPHN ImageDimensions of the SPHN ImagingFrame.
    See docs/Pixel-and-Image-Dimensions.md.
"""
from pydicom import Dataset

from .context import Context


#
# Edwin 2026-12-14
#
def get_number_of_slices_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> int|None:
    """
    Returns the value of the DICOM NumberOfSlices tag (PET and NM), or None if not available or not valid.
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0054,0081)
    # Keyword:              NumberOfSlices
    # Value Representation: Unsigned Short (US)
    # Type:                 Required (1) in the PET Series module, (1C) in the NM Multi-frame module
    # Value Multiplicity:   1

    # Note:
    #   PET: the number of slices in each separate volume of the series (Image Index = slice + time slice / gate)
    #   NM:  the number of slices in each separate volume (NM tomographic reconstruction)

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = dataset.get("NumberOfSlices", None)
    if value is None or value == "":
        logger.debug(" "*(indent+0) + "DICOM NumberOfSlices tag was not found or empty")
        return None

    number_of_slices = get_positive_int(value)
    if number_of_slices is None:
        logger.warning(" "*(indent+0) + f"DICOM NumberOfSlices tag value '{value}' is not a valid number of slices")
        return None

    return number_of_slices


#
# Edwin 2026-12-14
#
def get_stack_number_of_slices_per_frame_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> list[int|None]|None:
    """
    Returns, for each frame of an enhanced multi-frame instance (index = frame number - 1), the number of slices of
    the stack the frame belongs to: the highest In-Stack Position Number of the frames with the same Stack ID.
    A frame without Stack ID or In-Stack Position Number gets None. Returns None if no frame has a stack.
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) of the instance
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Location:
    #   PerFrameFunctionalGroupsSequence (5200,9230) > FrameContentSequence (0020,9111) > StackID (0020,9056)
    #                                                                                   > InStackPositionNumber (0020,9057)

    # Note:
    #   A stack is a set of frames with the same Stack ID, spatially related (e.g. the slices of a volume), numbered
    #   from 1 (In-Stack Position Number). The In-Stack Position Number is unique within a stack for the same
    #   temporal position, so the highest number is the number of slices of the stack, also when the stack has more
    #   than one temporal position (e.g. dynamic or multi-phase).

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    per_frame_sequence = dataset.get("PerFrameFunctionalGroupsSequence", None)
    if not per_frame_sequence:
        return None

    frame_stacks: list[tuple[str, int]|None] = []
    max_position_per_stack: dict[str, int] = {}

    for functional_group_item in per_frame_sequence:

        frame_stack = None

        frame_content_sequence = functional_group_item.get("FrameContentSequence", None) if isinstance(functional_group_item, Dataset) else None
        if frame_content_sequence:
            frame_content = frame_content_sequence[0]
            stack_id = frame_content.get("StackID", None)
            position = get_positive_int(frame_content.get("InStackPositionNumber", None))
            if stack_id is not None and str(stack_id).strip() and position is not None:
                stack_id = str(stack_id).strip()
                frame_stack = (stack_id, position)
                max_position_per_stack[stack_id] = max(position, max_position_per_stack.get(stack_id, 0))

        frame_stacks.append(frame_stack)

    if not max_position_per_stack:
        logger.debug(" "*(indent+0) + "No DICOM StackID and InStackPositionNumber in the PerFrame FrameContentSequence")
        return None

    logger.debug(" "*(indent+0) + f"Number of slices per DICOM StackID: {max_position_per_stack}")

    return [max_position_per_stack[frame_stack[0]] if frame_stack is not None else None for frame_stack in frame_stacks]


#
# Edwin 2026-12-14
#
def select_number_of_slices_for_frame(frame_number: int, context: Context, indent: int=0) -> int|None:
    """
    Returns the number of slices of the volume (stack) of a frame, from the values read per instance in the data_store:
        1. the number of slices of the frame's stack (enhanced multi-frame instances: Stack ID, In-Stack Position Number)
        2. the DICOM NumberOfSlices (PET and NM)
    Parameters:
        - frame_number: The frame number (1-based index)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """
    # Check
    assert isinstance(frame_number, int) and frame_number>0
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    data_store = context.data_store

    per_frame = data_store.instance_level_stack_number_of_slices_per_frame
    if per_frame is not None and frame_number <= len(per_frame) and per_frame[frame_number-1] is not None:
        context.logger.debug(" "*(indent+0) + f"Number of slices of the stack of frame {frame_number}: {per_frame[frame_number-1]}")
        return per_frame[frame_number-1]

    return data_store.instance_level_number_of_slices


#
# Edwin 2026-12-14
#
def get_positive_int(value) -> int|None:
    """
    Returns the value as a positive int (> 0), or None if it is not one.
    Parameters:
        - value: A DICOM value (int, or a string with an integer)
    """
    if isinstance(value, bool):
        return None
    try:
        number = int(str(value).strip()) if not isinstance(value, int) else value
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None
