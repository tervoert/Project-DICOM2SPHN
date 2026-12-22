"""
Tests of the optical paths of the whole-slide images (step 3 of docs/SDPI-Implementation-Brief.md): the SDPI OpticalPath,
Illuminator, OpticalLens and OpticalFilter classes, and the reading of the Optical Path Sequence (0048,0105) into them.
"""

import logging

import pytest
from pydantic import ValidationError
from pydicom.sequence import Sequence
from synthetic import (
    brightfield_optical_path,
    code_item,
    dataset,
    fluorescence_optical_path,
    whole_slide_instance,
)

from dicom2sphn.context import Context
from dicom2sphn.dicom_whole_slide_imaging_reader import (
    WSI_UNIT_DIMENSIONLESS,
    WSI_UNIT_NANOMETER,
    get_whole_slide_imaging_metadata_from_dicom,
    get_whole_slide_optical_path_from_dicom,
    set_whole_slide_imaging_series_metadata,
)
from dicom2sphn.sdpi_concepts.sdpi_illuminator import SDPIIlluminator
from dicom2sphn.sdpi_concepts.sdpi_optical_filter import SDPIOpticalFilter
from dicom2sphn.sdpi_concepts.sdpi_optical_lens import SDPIOpticalLens
from dicom2sphn.sdpi_concepts.sdpi_optical_path import SDPIOpticalPath
from dicom2sphn.sdpi_concepts.sdpi_whole_slide_imaging_series import (
    SDPIWholeSlideImagingSeries,
)
from dicom2sphn.sphn_concepts.sphn_code import SPHNCode
from dicom2sphn.sphn_concepts.sphn_quantity import SPHNQuantity
from dicom2sphn.sphn_concepts.sphn_unit import SPHNUnit

# -----------------------------------------------------------------------------------------------------------------
# Helpers
# -----------------------------------------------------------------------------------------------------------------


def code(path_code: SPHNCode | None) -> tuple[str, str] | None:
    return None if path_code is None else (path_code.has_coding_system_and_version, path_code.has_identifier)


def value_and_unit(quantity: SPHNQuantity | None) -> tuple[float, str] | None:
    return None if quantity is None else (quantity.has_value, quantity.has_unit.has_code.has_identifier)


def quantity(context: Context, value: float, unit: str = "nm") -> SPHNQuantity:
    schema = context.data_store.sphn_schema
    return SPHNQuantity(sphn_schema=schema, has_value=value, has_unit=SPHNUnit(
        sphn_schema=schema, has_code=SPHNCode(sphn_schema=schema, has_coding_system_and_version="UCUM", has_identifier=unit)))


def make_sdpi_series(context: Context) -> SDPIWholeSlideImagingSeries:
    store = context.data_store
    series = SDPIWholeSlideImagingSeries(
        sphn_schema=store.sphn_schema, has_subject_pseudo_identifier=store.sphn_subject_pseudo_identifier,
        has_source_system_list=[store.sphn_source_system])
    store.sphn_imaging_series = series
    return series


def read_instances(context: Context, instances) -> None:
    """Runs the whole-slide reader on the instances and sets the series metadata, as the processors do"""
    for instance in instances:
        get_whole_slide_imaging_metadata_from_dicom(instance, context)
    set_whole_slide_imaging_series_metadata(context)


# -----------------------------------------------------------------------------------------------------------------
# Units
# -----------------------------------------------------------------------------------------------------------------


def test_units_are_in_sphn_ucum(ucum_terminology):
    for unit in (WSI_UNIT_NANOMETER, WSI_UNIT_DIMENSIONLESS):
        assert ucum_terminology.has_identifier(unit[1]), unit


# -----------------------------------------------------------------------------------------------------------------
# Reading one Optical Path Sequence item
# -----------------------------------------------------------------------------------------------------------------


def test_brightfield_optical_path(sdpi_snomed_context):
    path = get_whole_slide_optical_path_from_dicom(brightfield_optical_path(), sdpi_snomed_context)

    assert path.has_description == "Brightfield"
    assert [code(c) for c in path.has_illumination_type_code_list] == [("DCM", "111744")]
    # The LED (retired SRT code A-00126) becomes SNOMED CT 445683001, a descendant of 445605006 |Optical microscope illuminator|
    assert code(path.has_illuminator.has_type_code) == ("SNOMED", "445683001")
    assert [code(c) for c in path.has_illuminator.has_color_code_list] == [("SNOMED", "414298005")]
    assert path.has_illuminator.has_wavelength is None              # 0.0 is no value
    [lens] = path.has_optical_lens_list
    assert code(lens.has_type_code) == ("SNOMED", "445621001")
    assert value_and_unit(lens.has_optical_magnification) == (20.0, "cblnbcbr")
    assert value_and_unit(lens.has_numerical_aperture) == (0.75, "cblnbcbr")
    assert path.has_optical_filter_list is None                     # "No filter" in both groups


def test_without_snomed_ct_the_descendants_cannot_be_checked(sdpi_context, caplog):
    with caplog.at_level(logging.WARNING):
        path = get_whole_slide_optical_path_from_dicom(brightfield_optical_path(), sdpi_context)
    # The LED and the full spectrum color are descendants, which cannot be checked; the lens code is in the schema itself
    assert path.has_illuminator is None
    assert code(path.has_optical_lens_list[0].has_type_code) == ("SNOMED", "445621001")
    assert caplog.text.count("cannot be checked without the SNOMED CT terminology") == 2


def test_wrong_codes_are_left_out_with_one_warning_per_series(sdpi_snomed_context, caplog):
    item = brightfield_optical_path(
        IlluminationTypeCodeSequence=Sequence([code_item("SRT", "R-102C0", "FULL Spectrum"),
                                               code_item("DCM", "T0001", "ConceptCodeMeaning"),
                                               code_item("DCM", "111741", "Transmission illumination")]),
        IlluminationColorCodeSequence=Sequence([code_item("DCM", "11744", "Brightfield illumination")]))
    make_sdpi_series(sdpi_snomed_context)
    with caplog.at_level(logging.WARNING):
        for uid in ("1.1", "1.2"):
            get_whole_slide_imaging_metadata_from_dicom(whole_slide_instance(uid, OpticalPathSequence=Sequence([item])), sdpi_snomed_context)

    [path] = sdpi_snomed_context.data_store.whole_slide_optical_path_list
    assert [code(c) for c in path.has_illumination_type_code_list] == [("DCM", "111741")]
    assert path.has_illuminator.has_color_code_list is None
    warnings = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 3                                       # R-102C0, T0001 and 11744, each once for both instances
    assert all("not allowed by the SDPI schema" in w for w in warnings)


def test_implausible_numerical_aperture_is_not_stored(sdpi_snomed_context, caplog):
    with caplog.at_level(logging.WARNING):
        path = get_whole_slide_optical_path_from_dicom(brightfield_optical_path(ObjectiveLensNumericalAperture="075"), sdpi_snomed_context)
    assert path.has_optical_lens_list[0].has_numerical_aperture is None
    assert value_and_unit(path.has_optical_lens_list[0].has_optical_magnification) == (20.0, "cblnbcbr")
    assert "Numerical Aperture '75.0' is above 1.7" in caplog.text


@pytest.mark.parametrize("numerical_aperture", ["1.40", "1.49", "1.52", "1.65"])
def test_immersion_objective_numerical_aperture_is_stored(sdpi_snomed_context, numerical_aperture):
    # Oil immersion objectives reach about 1.52 (the refractive index of the oil), special objectives up to about 1.7
    path = get_whole_slide_optical_path_from_dicom(brightfield_optical_path(ObjectiveLensNumericalAperture=numerical_aperture), sdpi_snomed_context)
    assert value_and_unit(path.has_optical_lens_list[0].has_numerical_aperture) == (float(numerical_aperture), "cblnbcbr")


def test_several_lens_codes_give_one_lens_each_and_one_for_the_objective(sdpi_snomed_context):
    item = brightfield_optical_path(LensesCodeSequence=Sequence([
        code_item("SCT", "445621001", "High power non-immersion lens"), code_item("SCT", "445601002", "Low power scanning lens")]))
    lenses = get_whole_slide_optical_path_from_dicom(item, sdpi_snomed_context).has_optical_lens_list
    assert [code(lens.has_type_code) for lens in lenses] == [("SNOMED", "445621001"), ("SNOMED", "445601002"), None]
    assert value_and_unit(lenses[2].has_optical_magnification) == (20.0, "cblnbcbr")


def test_filters_of_both_groups(sdpi_context, caplog):
    # As in an HTAN channel: the 692 nm filter is in the light path group, but longer than the illumination wavelength
    item = fluorescence_optical_path("1", "CD8a", 651.0,
                                     LightPathFilterPassThroughWavelength=692,
                                     ImagePathFilterPassBand=[500, 550])
    with caplog.at_level(logging.WARNING):
        path = get_whole_slide_optical_path_from_dicom(item, sdpi_context)

    light, image = path.has_optical_filter_list
    assert light.has_optical_path_location == "LightPath"
    assert value_and_unit(light.has_central_wavelength) == (692.0, "nm")
    assert light.has_cut_on_wavelength is None and light.has_cut_off_wavelength is None
    assert image.has_optical_path_location == "ImagePath"
    assert value_and_unit(image.has_cut_on_wavelength) == (500.0, "nm")
    assert value_and_unit(image.has_cut_off_wavelength) == (550.0, "nm")
    assert value_and_unit(path.has_illuminator.has_wavelength) == (651.0, "nm")
    assert "probably an emission filter" in caplog.text


def test_filter_type_is_not_stored(sdpi_context, caplog):
    item = fluorescence_optical_path("1", "DAPI", 405.0, ImagePathFilterTypeStackCodeSequence=Sequence([
        code_item("DCM", "999999", "Synthetic bandpass filter")]))
    with caplog.at_level(logging.WARNING):
        path = get_whole_slide_optical_path_from_dicom(item, sdpi_context)
    [image_filter] = path.has_optical_filter_list                    # the filter exists, its type is not stored
    assert image_filter.has_optical_path_location == "ImagePath"
    assert image_filter.has_central_wavelength is None
    assert "value set of the Optical Filter type is missing" in caplog.text


def test_item_with_only_an_identifier_gives_no_optical_path(sdpi_context):
    assert get_whole_slide_optical_path_from_dicom(dataset(OpticalPathIdentifier="1"), sdpi_context) is None


# -----------------------------------------------------------------------------------------------------------------
# Optical paths on the series
# -----------------------------------------------------------------------------------------------------------------


def test_one_brightfield_path_for_all_pyramid_levels(sdpi_snomed_context):
    series = make_sdpi_series(sdpi_snomed_context)
    read_instances(sdpi_snomed_context, [
        whole_slide_instance("1.1", OpticalPathSequence=Sequence([brightfield_optical_path()])),
        whole_slide_instance("1.2", resampled=True, total_pixel_matrix=(10000, 7500), pixel_spacing=0.001,
                             OpticalPathSequence=Sequence([brightfield_optical_path()]))])
    assert len(series.has_optical_path_list) == 1


def test_three_channels_in_one_instance_and_one_channel_per_instance(sdpi_context):
    channels = [("1", "DAPI", 405.0), ("2", "FITC", 488.0), ("3", "TRITC", 561.0)]

    # 3DHISTECH: one instance with three optical paths
    series = make_sdpi_series(sdpi_context)
    read_instances(sdpi_context, [whole_slide_instance("1.1", OpticalPathSequence=Sequence(
        [fluorescence_optical_path(*channel) for channel in channels]))])
    assert sorted(path.has_description for path in series.has_optical_path_list) == ["DAPI", "FITC", "TRITC"]

    # HTAN: one instance per channel
    sdpi_context.data_store.reset_imaging_series_level()
    series = make_sdpi_series(sdpi_context)
    read_instances(sdpi_context, [whole_slide_instance(f"1.{i}", optical_path_identifier=channel[0],
                                                       OpticalPathSequence=Sequence([fluorescence_optical_path(*channel)]))
                                  for i, channel in enumerate(channels)])
    assert sorted(path.has_description for path in series.has_optical_path_list) == ["DAPI", "FITC", "TRITC"]
    assert all(path.has_illumination_type_code_list[0].has_identifier == "111743" for path in series.has_optical_path_list)


def test_series_without_optical_path_content(sdpi_context):
    series = make_sdpi_series(sdpi_context)
    read_instances(sdpi_context, [whole_slide_instance("1.1")])     # only an Optical Path Identifier
    assert series.has_optical_path_list is None


def test_general_series_gets_no_optical_paths(context):
    read_instances(context, [whole_slide_instance("1.1", OpticalPathSequence=Sequence([brightfield_optical_path()]))])
    assert context.data_store.whole_slide_optical_path_list == []


# -----------------------------------------------------------------------------------------------------------------
# The classes
# -----------------------------------------------------------------------------------------------------------------


def test_classes_need_the_sdpi_schema(context):
    schema = context.data_store.sphn_schema
    for cls in (SDPIOpticalPath, SDPIIlluminator, SDPIOpticalLens, SDPIOpticalFilter):
        with pytest.raises(ValidationError, match="needs the SDPI RDF schema"):
            cls(sphn_schema=schema)


def test_classes_reject_codes_values_and_units_not_in_the_schema(sdpi_context):
    schema = sdpi_context.data_store.sphn_schema
    with pytest.raises(ValidationError, match="has_illumination_type_code"):
        SDPIOpticalPath(sphn_schema=schema, has_illumination_type_code_list=[
            SPHNCode(sphn_schema=schema, has_coding_system_and_version="DCM", has_identifier="11744")])
    with pytest.raises(ValidationError, match="has_type_code"):
        SDPIOpticalLens(sphn_schema=schema, has_type_code=SPHNCode(sphn_schema=schema, has_coding_system_and_version="SNOMED", has_identifier="463215000"))
    with pytest.raises(ValidationError, match="SNOMED CT code"):
        SDPIIlluminator(sphn_schema=schema, has_type_code=SPHNCode(sphn_schema=schema, has_coding_system_and_version="DCM", has_identifier="111744"))
    with pytest.raises(ValidationError, match="value set member"):
        SDPIOpticalFilter(sphn_schema=schema, has_optical_path_location="EmissionPath")
    with pytest.raises(ValidationError, match="unit"):
        SDPIOpticalFilter(sphn_schema=schema, has_central_wavelength=quantity(sdpi_context, 500.0, "cblnbcbr"))
    with pytest.raises(ValidationError, match="unit"):
        SDPIOpticalLens(sphn_schema=schema, has_numerical_aperture=quantity(sdpi_context, 0.75, "nm"))
    with pytest.raises(ValidationError, match="non-empty list"):
        SDPIOpticalPath(sphn_schema=schema, has_optical_lens_list=[])


def test_equality_ignores_the_id_and_the_order(sdpi_context):
    first = get_whole_slide_optical_path_from_dicom(fluorescence_optical_path("1", "DAPI", 405.0, ImagePathFilterPassBand=[420, 480],
                                                                              LightPathFilterPassThroughWavelength=400), sdpi_context)
    second = get_whole_slide_optical_path_from_dicom(fluorescence_optical_path("2", "DAPI", 405.0, ImagePathFilterPassBand=[420, 480],
                                                                               LightPathFilterPassThroughWavelength=400), sdpi_context)
    assert first.id != second.id
    assert first == second                       # the Optical Path Identifier is not stored
    second.has_optical_filter_list.reverse()
    assert first == second
    third = get_whole_slide_optical_path_from_dicom(fluorescence_optical_path("1", "DAPI", 410.0), sdpi_context)
    assert first != third


def test_json(sdpi_snomed_context):
    item = brightfield_optical_path(ImagePathFilterPassBand=[500, 550], ImagePathFilterPassThroughWavelength=525)
    path = get_whole_slide_optical_path_from_dicom(item, sdpi_snomed_context)
    content: dict = {}
    json_dict = path.get_json_dict(content, "series")

    assert list(json_dict) == ["id", "sphn:hasDescription", "sdpi:hasIlluminationTypeCode", "sdpi:hasIlluminator",
                               "sdpi:hasOpticalFilter", "sdpi:hasOpticalLens"]
    assert [c["termid"] for c in json_dict["sdpi:hasIlluminationTypeCode"]] == ["DCM-111744"]
    illuminator = json_dict["sdpi:hasIlluminator"]
    assert list(illuminator) == ["id", "sdpi:hasColorCode", "sphn:hasTypeCode"]
    assert illuminator["sphn:hasTypeCode"]["termid"] == "SNOMED-CT-445683001"
    [image_filter] = json_dict["sdpi:hasOpticalFilter"]
    assert list(image_filter) == ["id", "sdpi:hasCentralWavelength", "sdpi:hasCutOffWavelength", "sdpi:hasCutOnWavelength",
                                  "sdpi:hasOpticalPathLocation"]
    assert image_filter["sdpi:hasOpticalPathLocation"] == {"iri": "https://biomedit.ch/rdf/sphn-schema/sdpi/individual#ImagePath"}
    [lens] = json_dict["sdpi:hasOpticalLens"]
    assert list(lens) == ["id", "sdpi:hasNumericalAperture", "sdpi:hasOpticalMagnification", "sphn:hasTypeCode"]
    assert path.get_json_dict(content, "series", write_target_concept=True)["target_concept"].endswith("sdpi#OpticalPath")


def test_series_json_has_the_optical_paths(sdpi_snomed_context):
    series = make_sdpi_series(sdpi_snomed_context)
    read_instances(sdpi_snomed_context, [whole_slide_instance("1.1", OpticalPathSequence=Sequence([brightfield_optical_path()]))])
    content: dict = {}
    series.get_json_dict(content)
    [series_json] = content["sdpi:WholeSlideImagingSeries"]
    [path_json] = series_json["sdpi:hasOpticalPath"]
    assert path_json["sphn:hasDescription"] == "Brightfield"
    keys = [k for k in series_json if k != "id"]
    assert keys == sorted(keys, key=lambda k: k.split(":")[1])     # alphabetical order of the local names
