"""
value_selection.py:
    Part of the example dicom2sphn package.
    It contains the selection of the first available value of a frame, in order of preference: the PerFrame functional
    group, the Shared functional group, and the instance level.
"""

from .context import Context
from .tools import is_valid_string


#
# Edwin 2026-12-09
#
def select_first_available_value[T](
        values: tuple[tuple[str, T|None], ...],
        name: str,
        context: Context,
        indent: int=0
    ) -> T|None:
    """
    Returns the first value that is not None from the given (level, value) pairs, or None if no value is available
    Parameters:
        - values: The (level, value) pairs in order of preference, e.g. (("PerFrame", ...), ("Shared frame", ...), ("Instance level", ...))
        - name: The name of the value (used for logging), e.g. "PixelSpacing"
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert isinstance(values, tuple)
    assert is_valid_string(name)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    for level, value in values:
        if value is not None:
            logger.debug(" "*(indent+0) + f"Using {level} {name}: '{value}'")
            return value

    logger.debug(" "*(indent+0) + f"No {name} available")
    return None
