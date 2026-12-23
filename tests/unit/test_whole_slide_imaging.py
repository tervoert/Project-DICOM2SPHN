"""
Tests of the whole-slide imaging (VL Whole Slide Microscopy Image Storage, see docs/Whole-Slide-Imaging.md):
the [whole_slide_imaging] settings, the selection of the instances, the image dimensions from the Total Pixel Matrix,
the Imaged Volume check, the Focus Method and Extended Depth of Field, the SDPI classes, and a whole series through
the series, instance and frame processors with a fake DICOMweb client.
"""

import logging

import pytest
from pydantic import ValidationError
from pydicom import Dataset
from synthetic import dataset, read_instance, whole_slide_instance, whole_slide_series

from dicom2sphn.context import Context
from dicom2sphn.dicom_whole_slide_imaging_reader import (
    WSI_SOP_CLASS_UID,
    check_imaged_volume,
    get_whole_slide_imaging_metadata_from_dicom,
    select_whole_slide_instances,
    set_whole_slide_imaging_series_metadata,
)
from dicom2sphn.dw_series_processor import DWSeriesProcessor
from dicom2sphn.import_config_settings import (
    ImportConfigSettingsError,
    read_whole_slide_imaging_settings,
)
from dicom2sphn.sdpi_concepts.sdpi_extended_depth_of_field import (
    SDPIExtendedDepthOfField,
)
from dicom2sphn.sdpi_concepts.sdpi_whole_slide_imaging_frame import (
    SDPIWholeSlideImagingFrame,
)
from dicom2sphn.sdpi_concepts.sdpi_whole_slide_imaging_series import (
    SDPIWholeSlideImagingSeries,
)
from dicom2sphn.sphn_concepts.sphn_code import SPHNCode
from dicom2sphn.sphn_concepts.sphn_imaging_frame import SPHNImagingFrame
from dicom2sphn.sphn_concepts.sphn_imaging_series import SPHNImagingSeries

# -----------------------------------------------------------------------------------------------------------------
# Helpers
# -----------------------------------------------------------------------------------------------------------------


def uids(datasets: list[Dataset]) -> list[str]:
    return [str(d.SOPInstanceUID) for d in datasets]


def quantity_value(quantity):
    return None if quantity is None else quantity.has_value


def read_wsi_instance(ds: Dataset, context: Context):
    """Runs the instance reader and the whole-slide reader, as the instance processor does"""
    read_instance(ds, context)
    store = context.data_store
    store.is_whole_slide_instance = True
    store.whole_slide_number_of_tiles = int(ds.NumberOfFrames)
    store.number_of_frames_in_instance = 1
    get_whole_slide_imaging_metadata_from_dicom(ds, context)
    return store


# -----------------------------------------------------------------------------------------------------------------
# [whole_slide_imaging] settings
# -----------------------------------------------------------------------------------------------------------------


def test_settings_default_without_section(context):
    assert read_whole_slide_imaging_settings({}, context) == (["VOLUME"], "base")
    assert read_whole_slide_imaging_settings({"whole_slide_imaging": {}}, context) == (["VOLUME"], "base")


def test_settings_all_seven_image_types_and_all_levels(context):
    settings = {"whole_slide_imaging": {
        "include_image_types": ["volume", "THUMBNAIL", "Label", "OVERVIEW", "LOCALIZER", "REGIONLOCALIZER", "MACRO", "VOLUME"],
        "volume_pyramid_levels": "All"}}
    types, levels = read_whole_slide_imaging_settings(settings, context)
    assert types == ["VOLUME", "THUMBNAIL", "LABEL", "OVERVIEW", "LOCALIZER", "REGIONLOCALIZER", "MACRO"]
    assert levels == "all"


@pytest.mark.parametrize("wsi_settings", [
    {"include_image_types": ["VOLUME", "SLIDE"]},
    {"include_image_types": []},
    {"include_image_types": "VOLUME"},
    {"include_image_types": ["VOLUME", ""]},
    {"volume_pyramid_levels": "largest"},
    {"volume_pyramid_levels": 1},
])
def test_settings_unknown_values_stop_at_start_up(context, wsi_settings):
    with pytest.raises(ImportConfigSettingsError):
        read_whole_slide_imaging_settings({"whole_slide_imaging": wsi_settings}, context)


def test_settings_section_with_wrong_format(context):
    with pytest.raises(ImportConfigSettingsError):
        read_whole_slide_imaging_settings({"whole_slide_imaging": ["VOLUME"]}, context)


# -----------------------------------------------------------------------------------------------------------------
# Selection of the instances
# -----------------------------------------------------------------------------------------------------------------


def test_selection_default_keeps_only_the_base_level(context):
    selected = select_whole_slide_instances(whole_slide_series(), context)
    assert uids(selected) == ["1.2.3.4.1"]
    assert context.data_store.skipped_whole_slide_image_type_dict == {
        "VOLUME (not the base level)": 1, "THUMBNAIL": 1, "LABEL": 1}
    assert context.data_store.number_of_dicom_instances_skipped == 3


def test_selection_with_pyramid_uid(context):
    assert uids(select_whole_slide_instances(whole_slide_series(pyramid_uid="1.2.3.9"), context)) == ["1.2.3.4.1"]


def test_selection_all_levels_and_other_image_types(context):
    context.wsi_include_image_types = ["VOLUME", "THUMBNAIL", "LABEL"]
    context.wsi_volume_pyramid_levels = "all"
    assert uids(select_whole_slide_instances(whole_slide_series(), context)) == ["1.2.3.4.2", "1.2.3.4.1", "1.2.3.4.3", "1.2.3.4.4"]


def test_selection_one_base_level_per_optical_path(context):
    series = [
        whole_slide_instance("1.1", optical_path_identifier="DAPI"),
        whole_slide_instance("1.2", optical_path_identifier="DAPI", resampled=True, total_pixel_matrix=(10000, 7500)),
        whole_slide_instance("2.1", optical_path_identifier="FITC"),
        whole_slide_instance("2.2", optical_path_identifier="FITC", resampled=True, total_pixel_matrix=(10000, 7500)),
    ]
    assert uids(select_whole_slide_instances(series, context)) == ["1.1", "2.1"]


def test_selection_duplicate_sop_instance_uid_is_kept_once(context, caplog):
    series = [whole_slide_instance("1.1"), whole_slide_instance("1.1")]
    with caplog.at_level(logging.WARNING):
        assert uids(select_whole_slide_instances(series, context)) == ["1.1"]
    assert "more than once" in caplog.text


def test_selection_skips_missing_and_unknown_image_types_with_a_warning(context, caplog):
    missing = whole_slide_instance("1.2")
    missing.ImageType = ["ORIGINAL", "PRIMARY"]
    series = [whole_slide_instance("1.1"), missing, whole_slide_instance("1.3", image_type="SLIDE")]
    with caplog.at_level(logging.WARNING):
        assert uids(select_whole_slide_instances(series, context)) == ["1.1"]
    assert context.data_store.skipped_whole_slide_image_type_dict == {
        "(Image Type value 3 missing)": 1, "SLIDE (unknown)": 1}
    assert caplog.text.count("skipped") == 2


def test_selection_keeps_one_part_of_a_concatenation(context):
    # The base level is split into three parts (one concatenation), the lower level into two
    series = [
        whole_slide_instance("1.2", ConcatenationUID="9.1", InConcatenationNumber=2),
        whole_slide_instance("1.1", ConcatenationUID="9.1", InConcatenationNumber=1),
        whole_slide_instance("1.3", ConcatenationUID="9.1", InConcatenationNumber=3),
        whole_slide_instance("2.1", ConcatenationUID="9.2", InConcatenationNumber=1, resampled=True, total_pixel_matrix=(10000, 7500)),
        whole_slide_instance("2.2", ConcatenationUID="9.2", InConcatenationNumber=2, resampled=True, total_pixel_matrix=(10000, 7500)),
    ]
    assert uids(select_whole_slide_instances(series, context)) == ["1.1"]
    assert context.data_store.skipped_whole_slide_image_type_dict == {
        "(other part of a concatenation)": 3, "VOLUME (not the base level)": 1}

    context.wsi_volume_pyramid_levels = "all"
    assert uids(select_whole_slide_instances(series, context)) == ["1.1", "2.1"]


def test_selection_without_total_pixel_matrix(context, caplog):
    # No level has a Total Pixel Matrix: the base level is unknown, all levels are kept
    series = [whole_slide_instance("1.1", total_pixel_matrix=None), whole_slide_instance("1.2", total_pixel_matrix=None)]
    with caplog.at_level(logging.WARNING):
        assert uids(select_whole_slide_instances(series, context)) == ["1.1", "1.2"]
    assert "base level is unknown" in caplog.text

    # One level has it: the others are skipped
    series = [whole_slide_instance("2.1"), whole_slide_instance("2.2", total_pixel_matrix=None)]
    assert uids(select_whole_slide_instances(series, context)) == ["2.1"]


def test_selection_keeps_other_sop_classes(context):
    other = dataset(SOPClassUID="1.2.840.10008.5.1.4.1.1.2", SOPInstanceUID="9.9")
    assert uids(select_whole_slide_instances([other, *whole_slide_series()], context)) == ["9.9", "1.2.3.4.1"]


# -----------------------------------------------------------------------------------------------------------------
# Image dimensions, Imaged Volume
# -----------------------------------------------------------------------------------------------------------------


def test_image_dimensions_from_the_total_pixel_matrix(context):
    ds = whole_slide_instance("1.1", focal_planes=3)
    read_wsi_instance(ds, context)
    store = context.data_store
    store.reset_imaging_frame_level()
    from dicom2sphn.dicom_frame_reader import get_frame_metadata_from_dicom
    get_frame_metadata_from_dicom(ds, 1, context)

    dimensions = store.sphn_image_dimensions
    assert quantity_value(dimensions.has_number_of_columns) == 40000      # not the tile size 512
    assert quantity_value(dimensions.has_number_of_rows) == 30000
    assert quantity_value(dimensions.has_number_of_slices) == 3
    assert dimensions.has_pixel_dimensions.has_row_spacing.has_value == pytest.approx(0.00025)


def test_image_dimensions_without_total_pixel_matrix(context, caplog):
    # Several tiles: the tile size is not the image size, rows and columns are not known
    ds = whole_slide_instance("1.1", total_pixel_matrix=None)
    ds.NumberOfFrames = 20
    with caplog.at_level(logging.WARNING):
        store = read_wsi_instance(ds, context)
    assert store.instance_level_rows is None and store.instance_level_columns is None
    assert "without a Total Pixel Matrix" in caplog.text

    # One frame: the Rows and Columns are the whole image
    ds = whole_slide_instance("1.2", total_pixel_matrix=None, tile_size=800)
    store = read_wsi_instance(ds, context)
    assert (store.instance_level_rows, store.instance_level_columns) == (800, 800)


def test_imaged_volume_check(context, caplog):
    assert check_imaged_volume(whole_slide_instance("1.1"), 40000, 30000, context) is True
    assert check_imaged_volume(whole_slide_instance("1.1", imaged_volume=(10.3, 7.6)), 40000, 30000, context) is True   # 3 %

    wrong = whole_slide_instance("1.2", imaged_volume=(100.0, 75.0))
    with caplog.at_level(logging.WARNING):
        assert check_imaged_volume(wrong, 40000, 30000, context) is False
        assert check_imaged_volume(wrong, 40000, 30000, context) is False
    assert caplog.text.count("differs from") == 1      # one warning per series

    # Not checked: no Imaged Volume, or a Pixel Spacing of 0 (Aperio)
    assert check_imaged_volume(whole_slide_instance("1.3", imaged_volume=None), 40000, 30000, context) is None
    assert check_imaged_volume(whole_slide_instance("1.4", pixel_spacing=0.0), 40000, 30000, context) is None


# -----------------------------------------------------------------------------------------------------------------
# Focus Method and Extended Depth of Field
# -----------------------------------------------------------------------------------------------------------------


def make_sdpi_series(context: Context) -> SDPIWholeSlideImagingSeries:
    store = context.data_store
    series = SDPIWholeSlideImagingSeries(
        sphn_schema=store.sphn_schema, has_subject_pseudo_identifier=store.sphn_subject_pseudo_identifier,
        has_source_system_list=[store.sphn_source_system])
    store.sphn_imaging_series = series
    return series


def test_focus_method_and_extended_depth_of_field_on_the_series(sdpi_context):
    series = make_sdpi_series(sdpi_context)
    for uid in ("1.1", "1.2"):
        read_wsi_instance(whole_slide_instance(uid, FocusMethod="AUTO", ExtendedDepthOfField="YES",
                                               NumberOfFocalPlanes=5, DistanceBetweenFocalPlanes=0.5), sdpi_context)
    set_whole_slide_imaging_series_metadata(sdpi_context)

    assert (series.has_focus_method_code.has_coding_system_and_version, series.has_focus_method_code.has_identifier) == \
        ("SNOMED", "570101010000100")
    edof = series.has_extended_depth_of_field
    assert edof.has_number_of_focal_planes.has_value == 5
    assert edof.has_focal_plane_spacing.has_value == pytest.approx(0.5)
    assert edof.has_focal_plane_spacing.has_unit.has_code.has_identifier == "um"


def test_focus_method_manual_and_no_extended_depth_of_field(sdpi_context):
    series = make_sdpi_series(sdpi_context)
    read_wsi_instance(whole_slide_instance("1.1", FocusMethod="MANUAL", ExtendedDepthOfField="NO"), sdpi_context)
    set_whole_slide_imaging_series_metadata(sdpi_context)
    assert series.has_focus_method_code.has_identifier == "362943005"
    assert series.has_extended_depth_of_field is None


def test_instances_that_disagree_are_not_stored(sdpi_context, caplog):
    series = make_sdpi_series(sdpi_context)
    read_wsi_instance(whole_slide_instance("1.1", FocusMethod="AUTO", ExtendedDepthOfField="YES", NumberOfFocalPlanes=5), sdpi_context)
    read_wsi_instance(whole_slide_instance("1.2", FocusMethod="MANUAL", ExtendedDepthOfField="NO"), sdpi_context)
    with caplog.at_level(logging.WARNING):
        set_whole_slide_imaging_series_metadata(sdpi_context)
    assert series.has_focus_method_code is None
    assert series.has_extended_depth_of_field is None
    assert "different Focus Methods" in caplog.text
    assert "do not agree on the Extended Depth of Field" in caplog.text


def test_general_series_gets_nothing(context):
    read_wsi_instance(whole_slide_instance("1.1", FocusMethod="AUTO"), context)
    set_whole_slide_imaging_series_metadata(context)     # the general SPHN ImagingSeries of the fixture: no error


# -----------------------------------------------------------------------------------------------------------------
# SDPI classes
# -----------------------------------------------------------------------------------------------------------------


def test_sdpi_classes_need_the_sdpi_schema(context):
    store = context.data_store
    with pytest.raises(ValidationError):
        SDPIWholeSlideImagingSeries(sphn_schema=store.sphn_schema, has_subject_pseudo_identifier=store.sphn_subject_pseudo_identifier,
                                    has_source_system_list=[store.sphn_source_system])
    with pytest.raises(ValidationError):
        SDPIWholeSlideImagingFrame(sphn_schema=store.sphn_schema)
    with pytest.raises(ValidationError):
        SDPIExtendedDepthOfField(sphn_schema=store.sphn_schema)


def test_sdpi_series_rejects_a_focus_method_code_not_in_the_schema(sdpi_context):
    store = sdpi_context.data_store
    with pytest.raises(ValidationError):
        SDPIWholeSlideImagingSeries(
            sphn_schema=store.sphn_schema, has_subject_pseudo_identifier=store.sphn_subject_pseudo_identifier,
            has_source_system_list=[store.sphn_source_system],
            has_focus_method_code=SPHNCode(sphn_schema=store.sphn_schema, has_coding_system_and_version="SNOMED", has_identifier="87982008"))


def test_sdpi_json(sdpi_context):
    store = sdpi_context.data_store
    schema = store.sphn_schema
    read_wsi_instance(whole_slide_instance("1.1", FocusMethod="AUTO", ExtendedDepthOfField="YES",
                                           NumberOfFocalPlanes=5, DistanceBetweenFocalPlanes=0.5), sdpi_context)
    series = make_sdpi_series(sdpi_context)
    set_whole_slide_imaging_series_metadata(sdpi_context)
    series.has_imaging_frame_list = [SDPIWholeSlideImagingFrame(sphn_schema=schema)]

    content: dict = {}
    reference = series.get_json_dict(content)
    assert set(reference) == {"id"}

    items = [item for items in content.values() for item in items]
    series_items = [item for item in items if item["id"] == series.id]
    assert len(series_items) == 1
    item = series_items[0]
    assert "sdpi:hasFocusMethodCode" in item
    assert item["sdpi:hasExtendedDepthOfField"]["sdpi:hasNumberOfFocalPlanes"]["sphn:hasValue"] == 5
    assert item["sdpi:hasExtendedDepthOfField"]["sdpi:hasFocalPlaneSpacing"]["sphn:hasValue"] == pytest.approx(0.5)
    assert item["sphn:hasImagingFrame"][0]["id"] == series.has_imaging_frame_list[0].id    # inline, as the CT and MR frames

    # The SDPI target concepts, when asked for
    assert str(series.has_imaging_frame_list[0].get_json_dict({}, write_target_concept=True)["target_concept"]).endswith("sdpi#WholeSlideImagingFrame")
    assert str(series.has_extended_depth_of_field.get_json_dict({}, write_target_concept=True)["target_concept"]).endswith("sdpi#ExtendedDepthOfField")


def test_sdpi_equality(sdpi_context):
    schema = sdpi_context.data_store.sphn_schema
    assert SDPIWholeSlideImagingFrame(sphn_schema=schema) == SDPIWholeSlideImagingFrame(sphn_schema=schema)
    assert SDPIExtendedDepthOfField(sphn_schema=schema) == SDPIExtendedDepthOfField(sphn_schema=schema)


# -----------------------------------------------------------------------------------------------------------------
# A whole series through the processors, with a fake DICOMweb client
# -----------------------------------------------------------------------------------------------------------------


class FakeDICOMwebClient:
    """Answers the QIDO-RS instance search and the WADO-RS metadata of a list of datasets"""

    def __init__(self, datasets: list[Dataset], missing_metadata: set[str] | None = None, bad_optical_path: bool = False):
        self.datasets = datasets
        self.missing_metadata = missing_metadata or set()
        self.bad_optical_path = bad_optical_path    # HTTP 400 for a search with the Optical Path Sequence, as Orthanc for one slide
        self.search_fields: list = []

    def search_for_instances(self, study_instance_uid, series_instance_uid, fields=None, get_remaining=False):
        self.search_fields.append(fields)
        if self.bad_optical_path and fields is not None and "00480105" in fields:
            import requests
            raise requests.exceptions.HTTPError("400 Client Error: Bad Request")
        if fields is None:      # The default response: no Image Type, no Total Pixel Matrix
            return [dataset(SOPClassUID=d.SOPClassUID, SOPInstanceUID=d.SOPInstanceUID, NumberOfFrames=d.NumberOfFrames).to_json_dict()
                    for d in self.datasets]
        return [d.to_json_dict() for d in self.datasets]

    def retrieve_instance_metadata(self, study_instance_uid, series_instance_uid, sop_instance_uid):
        if sop_instance_uid in self.missing_metadata:
            import requests
            raise requests.exceptions.HTTPError("404 Client Error: Not Found")
        return next(d for d in self.datasets if d.SOPInstanceUID == sop_instance_uid).to_json_dict()


def run_series(context: Context, client: FakeDICOMwebClient):
    store = context.data_store
    store.study_instance_uid = "1.2.3"
    store.current_study_number = 1
    store.patient_id = "P1"
    store.valid_sop_classes = {WSI_SOP_CLASS_UID: "VL Whole Slide Microscopy Image Storage"}
    store.sphn_imaging_series = None
    context.dw_client = client
    series_ds = dataset(SeriesInstanceUID="1.2.3.4", Modality="SM", NumberOfSeriesRelatedInstances=len(client.datasets))
    DWSeriesProcessor().process(series_ds, 1, context)
    return store.sphn_imaging_series


def test_series_processor_without_sdpi(context):
    client = FakeDICOMwebClient(whole_slide_series())
    series = run_series(context, client)

    assert client.search_fields[1] is not None      # the second QIDO-RS asks for the whole-slide attributes
    assert type(series) is SPHNImagingSeries
    assert len(series.has_imaging_frame_list) == 1
    frame = series.has_imaging_frame_list[0]
    assert type(frame) is SPHNImagingFrame
    assert quantity_value(frame.has_image_dimensions.has_number_of_columns) == 40000
    assert context.data_store.number_of_frames_in_series == 1     # SPHN frames, not tiles


def test_series_processor_with_sdpi(sdpi_context):
    sdpi_context.wsi_include_image_types = ["VOLUME", "THUMBNAIL"]
    sdpi_context.wsi_volume_pyramid_levels = "all"
    datasets = whole_slide_series()
    for d in datasets:
        d.FocusMethod = "AUTO"
    client = FakeDICOMwebClient(datasets, missing_metadata={"1.2.3.4.3"})
    series = run_series(sdpi_context, client)

    assert type(series) is SDPIWholeSlideImagingSeries
    assert all(type(frame) is SDPIWholeSlideImagingFrame for frame in series.has_imaging_frame_list)
    columns = sorted(quantity_value(f.has_image_dimensions.has_number_of_columns) for f in series.has_imaging_frame_list)
    assert columns == [10000, 40000]                # the thumbnail has no metadata (HTTP 404) and is skipped
    assert series.has_focus_method_code.has_identifier == "570101010000100"
    assert sdpi_context.data_store.skipped_whole_slide_image_type_dict == {"LABEL": 1}


def test_series_processor_searches_again_without_the_optical_path_sequence(sdpi_context, caplog):
    client = FakeDICOMwebClient(whole_slide_series(), bad_optical_path=True)
    with caplog.at_level(logging.WARNING):
        series = run_series(sdpi_context, client)
    assert "searched again without it" in caplog.text
    assert "00480105" in client.search_fields[1] and "00480105" not in client.search_fields[2]
    assert type(series) is SDPIWholeSlideImagingSeries
    assert len(series.has_imaging_frame_list) == 1
