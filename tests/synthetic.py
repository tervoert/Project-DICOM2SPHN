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


def whole_slide_instance(sop_instance_uid: str, image_type: str = "VOLUME", resampled: bool = False,
                         total_pixel_matrix: tuple[int, int] | None = (40000, 30000), pixel_spacing: float = 0.00025,
                         tile_size: int = 512, focal_planes: int | None = 1, optical_path_identifier: str = "1",
                         imaged_volume: tuple[float, float] | None = (10.0, 7.5), **attributes: Any) -> Dataset:
    """A VL Whole Slide Microscopy Image instance (metadata only, no pixel data) of one pyramid level, or a thumbnail,
    label or overview image. The Total Pixel Matrix is (columns, rows); the Imaged Volume (width, height) is in mm."""
    d = dataset(SOPClassUID="1.2.840.10008.5.1.4.1.1.77.1.6", SOPInstanceUID=sop_instance_uid, Modality="SM",
                ImageType=["ORIGINAL" if not resampled else "DERIVED", "PRIMARY", image_type, "RESAMPLED" if resampled else "NONE"],
                Rows=tile_size, Columns=tile_size, SamplesPerPixel=3, DimensionOrganizationType="TILED_FULL",
                Manufacturer="Synthetic Scanner", **attributes)
    if total_pixel_matrix is not None:
        columns, rows = total_pixel_matrix
        d.TotalPixelMatrixColumns = columns
        d.TotalPixelMatrixRows = rows
        d.NumberOfFrames = -(-columns // tile_size) * -(-rows // tile_size)
    else:
        d.NumberOfFrames = 1
    if focal_planes is not None:
        d.TotalPixelMatrixFocalPlanes = focal_planes
    if imaged_volume is not None:
        d.ImagedVolumeWidth, d.ImagedVolumeHeight = imaged_volume
    d.SharedFunctionalGroupsSequence = Sequence([dataset(PixelMeasuresSequence=Sequence([
        dataset(PixelSpacing=[pixel_spacing, pixel_spacing], SliceThickness=0.001)]))])
    if "OpticalPathSequence" not in attributes:
        d.OpticalPathSequence = Sequence([dataset(OpticalPathIdentifier=optical_path_identifier)])
    return d


def whole_slide_series(pyramid_uid: str | None = None) -> list[Dataset]:
    """A whole-slide series: the base level, one lower pyramid level, a thumbnail and a label"""
    extra = {"PyramidUID": pyramid_uid} if pyramid_uid else {}
    return [
        whole_slide_instance("1.2.3.4.2", resampled=True, total_pixel_matrix=(10000, 7500), pixel_spacing=0.001, **extra),
        whole_slide_instance("1.2.3.4.1", **extra),
        whole_slide_instance("1.2.3.4.3", image_type="THUMBNAIL", resampled=True, total_pixel_matrix=(1000, 750), pixel_spacing=0.01),
        whole_slide_instance("1.2.3.4.4", image_type="LABEL", total_pixel_matrix=None, imaged_volume=None),
    ]


def brightfield_optical_path(identifier: str = "1", **attributes: Any) -> Dataset:
    """An Optical Path Sequence item of a brightfield scanner, as in the WG-26 files: transmission, full spectrum,
    an LED illuminator (retired SRT code), a 20x objective, 'No filter' in both groups and the wavelength 0.0"""
    item = dataset(
        OpticalPathIdentifier=identifier,
        OpticalPathDescription="Brightfield",
        IlluminationTypeCodeSequence=Sequence([code_item("DCM", "111744", "Brightfield illumination")]),
        IlluminationColorCodeSequence=Sequence([code_item("SCT", "414298005", "Full Spectrum")]),
        IlluminatorTypeCodeSequence=Sequence([code_item("SRT", "A-00126", "Light emitting diode")]),
        LensesCodeSequence=Sequence([code_item("SCT", "445621001", "High power non-immersion lens")]),
        ObjectiveLensPower="20.000000",
        ObjectiveLensNumericalAperture="0.75",
        IlluminationWaveLength=0.0,
        LightPathFilterTypeStackCodeSequence=Sequence([code_item("DCM", "111609", "No filter")]),
        ImagePathFilterTypeStackCodeSequence=Sequence([code_item("DCM", "111609", "No filter")]),
    )
    for keyword, value in attributes.items():
        setattr(item, keyword, value)
    return item


def fluorescence_optical_path(identifier: str, description: str, wavelength: float, **attributes: Any) -> Dataset:
    """An Optical Path Sequence item of one fluorescence channel: epifluorescence and an illumination wavelength"""
    item = dataset(
        OpticalPathIdentifier=identifier,
        OpticalPathDescription=description,
        IlluminationTypeCodeSequence=Sequence([code_item("DCM", "111743", "Epifluorescence illumination")]),
        IlluminationWaveLength=wavelength,
    )
    for keyword, value in attributes.items():
        setattr(item, keyword, value)
    return item
