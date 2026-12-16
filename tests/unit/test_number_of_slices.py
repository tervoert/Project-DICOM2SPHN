"""The number of slices of an imaging frame: Number of Slices (0054,0081), or the slices of the frame's stack
(Stack ID and In-Stack Position Number in the Frame Content Sequence)."""
import pytest
from pydicom import Dataset
from pydicom.sequence import Sequence
from synthetic import dataset

from dicom2sphn.dicom_frame_reader import create_sphn_image_dimensions_for_frame
from dicom2sphn.dicom_number_of_slices_reader import (
    get_number_of_slices_from_dicom,
    get_stack_number_of_slices_per_frame_from_dicom,
    select_number_of_slices_for_frame,
)


@pytest.mark.parametrize(("vr", "value", "expected"), [
    ("US", 47, 47), ("IS", "47", 47), ("US", 0, None), ("SS", -3, None), ("LO", "abc", None), ("US", None, None)])
def test_number_of_slices(context, vr, value, expected):
    d = Dataset()
    d.add_new(0x00540081, vr, value)
    assert get_number_of_slices_from_dicom(d, context) == expected


def test_number_of_slices_absent(context):
    assert get_number_of_slices_from_dicom(Dataset(), context) is None


def frame(stack: str | None, position: int | None) -> Dataset:
    fc = Dataset()
    if stack is not None:
        fc.StackID = stack
    if position is not None:
        fc.InStackPositionNumber = position
    return dataset(FrameContentSequence=Sequence([fc]))


# Stack 1 with 3 slices at 2 temporal positions, stack 2 with 2 slices, and a frame without stack
STACK_NUMBER_OF_SLICES = [3, 3, 3, 3, 3, 3, 2, 2, None]
STACKS = dataset(PerFrameFunctionalGroupsSequence=Sequence(
    [frame("1", 1), frame("1", 2), frame("1", 3), frame("1", 1), frame("1", 2), frame("1", 3), frame("2", 1), frame("2", 2), frame(None, None)]))


@pytest.mark.parametrize(("ds", "expected"), [
    pytest.param(STACKS, STACK_NUMBER_OF_SLICES, id="stacks per frame"),
    pytest.param(Dataset(), None, id="no PerFrame: none"),
    pytest.param(dataset(PerFrameFunctionalGroupsSequence=Sequence([frame(None, None)])), None, id="no stacks: none"),
    pytest.param(dataset(PerFrameFunctionalGroupsSequence=Sequence([Dataset(), frame("1", 4)])), [None, 4],
                 id="frame without Frame Content Sequence"),
])
def test_stack_number_of_slices_per_frame(context, ds, expected):
    assert get_stack_number_of_slices_per_frame_from_dicom(ds, context) == expected


@pytest.mark.parametrize(("stacks", "number_of_slices", "frame_number", "expected"), [
    pytest.param(STACK_NUMBER_OF_SLICES, 47, 7, 2, id="the stack value"),
    pytest.param(STACK_NUMBER_OF_SLICES, 47, 9, 47, id="frame without stack: Number of Slices"),
    pytest.param(STACK_NUMBER_OF_SLICES, 47, 20, 47, id="frame beyond the list: Number of Slices"),
    pytest.param(None, None, 1, None, id="nothing: none"),
])
def test_select_number_of_slices_for_frame(context, stacks, number_of_slices, frame_number, expected):
    context.data_store.instance_level_stack_number_of_slices_per_frame = stacks
    context.data_store.instance_level_number_of_slices = number_of_slices
    assert select_number_of_slices_for_frame(frame_number, context) == expected


def test_image_dimensions(context):
    store = context.data_store
    store.instance_level_number_of_slices = 47
    _, dimensions = create_sphn_image_dimensions_for_frame(1, context)
    assert dimensions is not None, "created with only the number of slices"
    assert dimensions.has_number_of_slices.has_value == 47

    store.instance_level_rows = 128
    store.instance_level_columns = 128
    _, dimensions_2 = create_sphn_image_dimensions_for_frame(2, context)
    _, dimensions_3 = create_sphn_image_dimensions_for_frame(3, context)
    assert dimensions_2 == dimensions_3, "frames with the same number of slices are equal"
    store.instance_level_number_of_slices = 30
    _, dimensions_4 = create_sphn_image_dimensions_for_frame(4, context)
    assert dimensions_2 != dimensions_4

    text = str(dimensions_2.get_json_dict({}, "parent"))
    assert "sphn:hasNumberOfSlices" in text
    assert "cblnbcbr" in text   # The UCUM unit {#}

    store.instance_level_number_of_slices = None
    store.instance_level_rows = None
    store.instance_level_columns = None
    assert create_sphn_image_dimensions_for_frame(1, context)[1] is None
