"""Builders for synthetic DICOM datasets, and helpers that run the instance and frame readers on them."""
from collections.abc import Callable
from typing import Any

from pydicom import Dataset
from pydicom.sequence import Sequence

from dicom2sphn.context import Context
from dicom2sphn.data_store import DataStore
from dicom2sphn.dicom_frame_reader import get_frame_metadata_from_dicom
from dicom2sphn.dicom_instance_reader import get_instance_metadata_from_dicom


def dataset(**attributes: Any) -> Dataset:
    """A dataset with the given DICOM keywords and values"""
    d = Dataset()
    for keyword, value in attributes.items():
        setattr(d, keyword, value)
    return d


def code_item(scheme: str | None, value: str, meaning: str) -> Dataset:
    """A code sequence item"""
    return dataset(CodingSchemeDesignator=scheme, CodeValue=value, CodeMeaning=meaning)


def multiframe(modality: str, sop_class_uid: str, number_of_frames: int = 1, shared: Dataset | None = None,
               perframe: list[Dataset] | None = None, **attributes: Any) -> Dataset:
    """An enhanced multi-frame dataset with the Shared and Per-Frame Functional Groups Sequences"""
    d = dataset(Modality=modality, SOPClassUID=sop_class_uid, NumberOfFrames=number_of_frames, **attributes)
    d.SharedFunctionalGroupsSequence = Sequence([shared if shared is not None else Dataset()])
    d.PerFrameFunctionalGroupsSequence = Sequence([perframe[i] if perframe else Dataset() for i in range(number_of_frames)])
    return d


def read_instance(ds: Dataset, context: Context) -> None:
    """Runs the instance reader on the dataset, as for a new instance"""
    store = context.data_store
    store.reset_imaging_instance_level()
    store.number_of_frames_in_instance = int(getattr(ds, "NumberOfFrames", 1))
    store.sop_class_uid = ds.get("SOPClassUID")
    get_instance_metadata_from_dicom(ds, context)


def read_frames(ds: Dataset, context: Context, value: Callable[[DataStore], Any]) -> list[Any]:
    """Runs the instance reader, then the frame reader for each frame; returns value(data store) for each frame"""
    read_instance(ds, context)
    store = context.data_store
    out = []
    for frame_number in range(1, store.number_of_frames_in_instance + 1):
        store.reset_imaging_frame_level()
        get_frame_metadata_from_dicom(ds, frame_number, context)
        out.append(value(store))
    return out


def read_first_frame(ds: Dataset, context: Context) -> DataStore:
    """Runs the instance reader and the frame reader for frame 1; returns the data store"""
    read_instance(ds, context)
    store = context.data_store
    store.reset_imaging_frame_level()
    get_frame_metadata_from_dicom(ds, 1, context)
    return store
