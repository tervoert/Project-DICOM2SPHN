"""
Tests of the slide, tissue and staining concepts of the whole-slide images (step 4 of docs/SDPI-Implementation-Brief.md):
the SDPI HistologySlide, TissueSection, TissueBlock and Staining classes, the stain substance to staining method table,
and the reading of the Specimen Module (dicom_specimen_reader.py).
"""

import logging
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError
from pydicom.sr import _cid_dict
from pydicom.sr._concepts_dict import concepts
from synthetic import (
    COLLECTION,
    STAINING,
    USING_SUBSTANCE_NAME,
    code_content_item,
    he_slide_specimen,
    slide_attributes,
    specimen_description,
    specimen_step,
    text_content_item,
    whole_slide_instance,
)

from dicom2sphn.context import Context
from dicom2sphn.data_converter import DataConverter
from dicom2sphn.dicom_specimen_reader import (
    SpecimenStep,
    collect_whole_slide_specimen,
    get_staining_method_code,
    parse_specimen_step,
    set_whole_slide_specimen_metadata,
)
from dicom2sphn.sdpi_concepts.sdpi_histology_slide import SDPIHistologySlide
from dicom2sphn.sdpi_concepts.sdpi_staining import SDPIStaining
from dicom2sphn.sdpi_concepts.sdpi_tissue_block import SDPITissueBlock
from dicom2sphn.sdpi_concepts.sdpi_tissue_section import SDPITissueSection
from dicom2sphn.sdpi_concepts.sdpi_whole_slide_imaging_series import (
    SDPIWholeSlideImagingSeries,
)
from dicom2sphn.sphn_concepts.sphn_code import SPHNCode
from dicom2sphn.sphn_concepts.sphn_imaging_device import SPHNImagingDevice
from dicom2sphn.sphn_concepts.sphn_quantity import SPHNQuantity
from dicom2sphn.sphn_concepts.sphn_sample import SPHNSample
from dicom2sphn.sphn_concepts.sphn_sample_processing import SPHNSampleProcessing
from dicom2sphn.sphn_concepts.sphn_unit import SPHNUnit
from dicom2sphn.sphn_schema_graph import SDPI, SPHN

COLLECTION_DATETIME = datetime(2026, 3, 1, 10, 15, tzinfo=UTC)

# -----------------------------------------------------------------------------------------------------------------
# Helpers
# -----------------------------------------------------------------------------------------------------------------


def snomed(context: Context, identifier: str) -> SPHNCode:
    return SPHNCode(sphn_schema=context.data_store.sphn_schema, has_coding_system_and_version="SNOMED", has_identifier=identifier)


def quantity(context: Context, value: float, unit: str) -> SPHNQuantity:
    schema = context.data_store.sphn_schema
    return SPHNQuantity(sphn_schema=schema, has_value=value, has_unit=SPHNUnit(
        sphn_schema=schema, has_code=SPHNCode(sphn_schema=schema, has_coding_system_and_version="UCUM", has_identifier=unit)))


def common(context: Context) -> dict:
    store = context.data_store
    return {"sphn_schema": store.sphn_schema, "has_source_system_list": [store.sphn_source_system]}


def sample_common(context: Context) -> dict:
    return {**common(context), "has_collection_datetime": COLLECTION_DATETIME,
            "has_subject_pseudo_identifier": context.data_store.sphn_subject_pseudo_identifier}


def make_sdpi_series(context: Context) -> SDPIWholeSlideImagingSeries:
    store = context.data_store
    series = SDPIWholeSlideImagingSeries(**common(context), has_subject_pseudo_identifier=store.sphn_subject_pseudo_identifier)
    store.sphn_imaging_series = series
    return series


def read_series(context: Context, instances) -> SDPIWholeSlideImagingSeries:
    """Runs the specimen reader on the instances of a new series, as the processors do, and returns the series"""
    context.data_store.reset_imaging_series_level()
    series = make_sdpi_series(context)
    for instance in instances:
        collect_whole_slide_specimen(instance, context)
    set_whole_slide_specimen_metadata(context)
    return series


def code_of(code: SPHNCode | None) -> tuple[str, str] | None:
    return None if code is None else (code.has_coding_system_and_version, code.has_identifier)


def step_with_substances(*substances) -> SpecimenStep:
    return SpecimenStep(substance_code_list=[(system, value, None) for system, value in substances])


# -----------------------------------------------------------------------------------------------------------------
# The stain substance to staining method table
# -----------------------------------------------------------------------------------------------------------------


def test_stain_table_keys_are_dicom_cid_8112_substances():
    cid_8112 = {code for keyword in _cid_dict.cid_concepts[8112]["SCT"]
                for code, (_, cids) in concepts["SCT"][keyword].items() if 8112 in cids}
    assert len(DataConverter.specimen_stain_substance_2_staining_method) == 191
    assert set(DataConverter.specimen_stain_substance_2_staining_method) <= cid_8112


def test_stain_table_methods_are_staining_methods(snomed_terminology):
    methods = set(DataConverter.specimen_stain_substance_2_staining_method.values()) | {DataConverter.staining_hematoxylin_and_eosin_method}
    for method in methods:
        assert snomed_terminology.is_descendant_of(method, "127790008", include_self=False), method
    for substance in DataConverter.specimen_stain_substance_2_staining_method:
        assert snomed_terminology.has_concept(substance), substance


def test_stain_table_examples():
    table = DataConverter.specimen_stain_substance_2_staining_method
    assert table["406951002"] == "117041003"    # silver stain -> Silver stain method
    assert table["12710003"] == "406866000"     # hematoxylin stain -> Hematoxylin stain method
    assert table["255808002"] == "104216002"    # periodic acid Schiff stain -> Periodic acid Schiff stain method


# -----------------------------------------------------------------------------------------------------------------
# The staining method of a step
# -----------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("substances, method", [
    ((("SNOMED", "12710003"), ("SNOMED", "36879007")), "104210008"),                         # hematoxylin, water soluble eosin
    ((("SNOMED", "12710003"), ("SNOMED", "83600004")), "104210008"),                         # hematoxylin, spirit soluble eosin
    ((("SNOMED", "12710003"), ("SNOMED", "36879007"), ("SNOMED", "83600004")), "104210008"), # hematoxylin, both eosins
    ((("SNOMED", "406951002"),), "117041003"),                                               # silver stain
    ((("SNOMED", "12710003"),), "406866000"),                                                # hematoxylin alone
])
def test_staining_method(sdpi_context, substances, method):
    assert get_staining_method_code(step_with_substances(*substances), sdpi_context) == method


@pytest.mark.parametrize("substances", [
    (("SNOMED", "12710003"), ("SNOMED", "36879007"), ("SNOMED", "406951002")),   # H&E with a silver stain
    (("SNOMED", "36879007"), ("SNOMED", "406951002")),                           # two substances, not H&E
    (("SNOMED", "406958008"),),                                                  # luxol fast blue stain: no method of the same name
    (("LN", "10479-6"),),                                                        # a LOINC immunostain
    (("SNOMED", "12710003"), ("LN", "10479-6")),                                 # hematoxylin with a LOINC immunostain
])
def test_staining_without_method(sdpi_context, caplog, substances):
    with caplog.at_level(logging.WARNING):
        assert get_staining_method_code(step_with_substances(*substances), sdpi_context) is None
    assert "have no SNOMED CT staining method" in caplog.text


def test_staining_with_text_substance_or_none(sdpi_context, caplog):
    with caplog.at_level(logging.WARNING):
        assert get_staining_method_code(SpecimenStep(substance_text_list=["Tissue stain"]), sdpi_context) is None
        assert get_staining_method_code(SpecimenStep(), sdpi_context) is None
    assert "'Tissue stain' (text)" in caplog.text
    assert "staining step without a substance" in caplog.text


def test_parse_step_with_retired_codes():
    step = parse_specimen_step(specimen_step(
        "S1", STAINING,
        code_content_item(("SRT", "G-C350", "Using substance"), ("SRT", "C-22836", "silver stain")),
        text_content_item(USING_SUBSTANCE_NAME, "special stain"),
        processing_datetime="20260303"))
    assert step.specimen_identifier == "S1"
    assert step.processing_type == ("SNOMED", "127790008")
    assert step.processing_datetime == "20260303"
    assert step.substance_code_list == [("SNOMED", "406951002", "silver stain")]
    assert step.substance_text_list == ["special stain"]


def test_parse_step_with_processing_type_coded_as_srt():
    # Some files code the DCM concept name "Processing type" (111701) with the scheme SRT
    item = specimen_step("S1", STAINING)
    item.SpecimenPreparationStepContentItemSequence[1].ConceptNameCodeSequence[0].CodingSchemeDesignator = "SRT"
    assert parse_specimen_step(item).processing_type == ("SNOMED", "127790008")


# -----------------------------------------------------------------------------------------------------------------
# The classes
# -----------------------------------------------------------------------------------------------------------------


def test_classes_need_the_sdpi_schema(context):
    with pytest.raises(ValidationError, match="needs the SDPI RDF schema"):
        SDPIStaining(**common(context))
    with pytest.raises(ValidationError, match="needs the SDPI RDF schema"):
        SDPITissueSection(**sample_common(context))
    with pytest.raises(ValidationError, match="needs the SDPI RDF schema"):
        SDPITissueBlock(**sample_common(context))
    with pytest.raises(ValidationError, match="needs the SDPI RDF schema"):
        SDPIHistologySlide(**common(context), has_subject_pseudo_identifier=context.data_store.sphn_subject_pseudo_identifier)


def test_tissue_section_json(sdpi_context):
    section = SDPITissueSection(**sample_common(sdpi_context), has_identifier_list=["S1"], has_level="2",
                                has_slice_thickness=quantity(sdpi_context, 4, "um"), has_fixation_type="NeutralBufferedFormalin")
    content = {}
    ref = section.get_json_dict(content, write_target_concept=True)
    assert ref == {"id": section.id, "target_concept": SDPI.TissueSection}
    assert "sphn:Sample" not in content
    item = content["sdpi:TissueSection"][0]
    # The SPHN Sample and the SDPI properties together, in alphabetical order of the local name
    assert list(item) == ["id", "sphn:hasCollectionDateTime", "sphn:hasFixationType", "sphn:hasIdentifier", "sdpi:hasLevel",
                          "sphn:hasSliceThickness", "sphn:hasSourceSystem"]


def test_tissue_section_slice_thickness_unit(sdpi_context):
    with pytest.raises(ValidationError, match="unit 'ml'"):
        SDPITissueSection(**sample_common(sdpi_context), has_slice_thickness=quantity(sdpi_context, 4, "ml"))


def test_tissue_block_json_and_unit(sdpi_context):
    block = SDPITissueBlock(**sample_common(sdpi_context), has_number_of_tissue_sections=quantity(sdpi_context, 3, "cblnbcbr"))
    content = {}
    block.get_json_dict(content)
    assert "sdpi:hasNumberOfTissueSections" in content["sdpi:TissueBlock"][0]
    with pytest.raises(ValidationError, match="unit 'um'"):
        SDPITissueBlock(**sample_common(sdpi_context), has_number_of_tissue_sections=quantity(sdpi_context, 3, "um"))


def test_sample_and_tissue_section_are_not_equal(sdpi_context):
    sample = SPHNSample(**sample_common(sdpi_context))
    section = SDPITissueSection(**sample_common(sdpi_context))
    assert sample != section and section != sample
    assert section == SDPITissueSection(**sample_common(sdpi_context))
    assert section != SDPITissueSection(**sample_common(sdpi_context), has_level="2")


def test_staining_json(sdpi_context):
    section = SDPITissueSection(**sample_common(sdpi_context))
    staining = SDPIStaining(**common(sdpi_context), has_code=snomed(sdpi_context, "104210008"), has_input_list=[section])
    content = {}
    staining.get_json_dict(content)
    assert "sphn:SampleProcessing" not in content
    item = content["sdpi:Staining"][0]
    assert item["sphn:hasInput"] == [{"id": section.id, "target_concept": SDPI.TissueSection}]
    assert list(item) == ["id", "sphn:hasCode", "sphn:hasInput", "sphn:hasSourceSystem"]
    assert content["sdpi:TissueSection"][0]["id"] == section.id


def test_staining_code_and_device(sdpi_context):
    with pytest.raises(ValidationError, match="must be a SNOMED CT code"):
        SDPIStaining(**common(sdpi_context), has_code=SPHNCode(sphn_schema=sdpi_context.data_store.sphn_schema,
                                                               has_coding_system_and_version="DCM", has_identifier="111744"))
    with pytest.raises(ValidationError, match="must not be an SPHN ImagingDevice"):
        SDPIStaining(**common(sdpi_context), has_medical_device=SPHNImagingDevice.model_construct(sphn_schema=sdpi_context.data_store.sphn_schema))


def test_staining_is_not_a_sample_processing_with_the_same_content(sdpi_context):
    assert SDPIStaining(**common(sdpi_context)) != SPHNSampleProcessing(**common(sdpi_context))


def test_histology_slide_json(sdpi_context):
    section = SDPITissueSection(**sample_common(sdpi_context))
    slide = SDPIHistologySlide(**common(sdpi_context), has_subject_pseudo_identifier=sdpi_context.data_store.sphn_subject_pseudo_identifier,
                               has_identifier_list=["S1"], has_barcode="BC1", has_type_code=snomed(sdpi_context, "433466003"),
                               has_sample_list=[section])
    content = {}
    slide.get_json_dict(content)
    item = content["sdpi:HistologySlide"][0]
    assert list(item) == ["id", "sdpi:hasBarcode", "sphn:hasIdentifier", "sphn:hasSample", "sphn:hasSourceSystem", "sphn:hasTypeCode"]
    assert item["sphn:hasSample"] == [{"id": section.id, "target_concept": SDPI.TissueSection}]
    with pytest.raises(ValidationError, match="must be a SNOMED CT code"):
        SDPIHistologySlide(**common(sdpi_context), has_subject_pseudo_identifier=sdpi_context.data_store.sphn_subject_pseudo_identifier,
                           has_type_code=SPHNCode(sphn_schema=sdpi_context.data_store.sphn_schema, has_coding_system_and_version="DCM", has_identifier="1"))


# -----------------------------------------------------------------------------------------------------------------
# Reading the Specimen Module
# -----------------------------------------------------------------------------------------------------------------


def test_he_slide(sdpi_snomed_context):
    store = sdpi_snomed_context.data_store
    series = read_series(sdpi_snomed_context, [whole_slide_instance("1", **slide_attributes(he_slide_specimen()))])

    slide = series.has_slide
    assert isinstance(slide, SDPIHistologySlide)
    assert slide.has_identifier_list == ["S1-A-1-1"]
    assert slide.has_barcode == "BC0001"
    assert code_of(slide.has_type_code) == ("SNOMED", "433466003")
    assert store.sdpi_histology_slide_list == [slide]

    # The section on the slide and its parents: the block (a sample, its container is not stated) and the part
    [section] = slide.has_sample_list
    assert isinstance(section, SDPITissueSection)
    assert section.has_identifier_list == ["S1-A-1-1"]
    assert section.has_collection_datetime == COLLECTION_DATETIME
    assert section.has_fixation_type == "NeutralBufferedFormalin"
    samples = {sample.has_identifier_list[0]: sample for sample in store.sphn_sample_list}
    assert set(samples) == {"S1-A", "S1-A-1", "S1-A-1-1"}
    block, part = samples["S1-A-1"], samples["S1-A"]
    assert type(block) is SPHNSample and type(part) is SPHNSample
    assert [code_of(code) for code in block.has_material_type_code_list] == [("SNOMED", "1201985008")]
    assert [code_of(code) for code in part.has_material_type_code_list] == [("SNOMED", "119376003")]
    assert block.has_fixation_type == "NeutralBufferedFormalin"
    assert part.has_fixation_type is None
    assert all(sample.has_collection_datetime == COLLECTION_DATETIME for sample in samples.values())

    # The sampling steps and the staining
    samplings = [step for step in store.sphn_sample_processing_list if type(step) is SPHNSampleProcessing]
    [staining] = [step for step in store.sphn_sample_processing_list if isinstance(step, SDPIStaining)]
    by_output = {step.has_output_list[0].has_identifier_list[0]: step for step in samplings}
    assert set(by_output) == {"S1-A-1", "S1-A-1-1"}
    assert by_output["S1-A-1"].has_input_list == [part]
    assert by_output["S1-A-1"].has_predecessor_list is None
    assert code_of(by_output["S1-A-1"].has_code) == ("SNOMED", "122459003")
    assert by_output["S1-A-1-1"].has_input_list[0] is block
    assert by_output["S1-A-1-1"].has_predecessor_list[0] is by_output["S1-A-1"]
    assert code_of(staining.has_code) == ("SNOMED", "104210008")
    assert staining.has_input_list[0] is section
    assert staining.has_predecessor_list[0] is by_output["S1-A-1-1"]
    assert staining.has_start_datetime == datetime(2026, 3, 3, 8, 0, tzinfo=UTC)
    assert staining.has_subject_pseudo_identifier_list == [store.sphn_subject_pseudo_identifier]


def test_he_slide_json(sdpi_snomed_context):
    store = sdpi_snomed_context.data_store
    series = read_series(sdpi_snomed_context, [whole_slide_instance("1", **slide_attributes(he_slide_specimen()))])
    content = {}
    series.get_json_dict(content)
    for step in store.sphn_sample_processing_list:
        step.get_json_dict(content)
    assert content["sdpi:WholeSlideImagingSeries"][0]["sdpi:hasSlide"] == {"id": series.has_slide.id}
    assert len(content["sdpi:HistologySlide"]) == 1
    assert len(content["sdpi:TissueSection"]) == 1
    assert len(content["sphn:Sample"]) == 2
    assert len(content["sphn:SampleProcessing"]) == 2
    assert len(content["sdpi:Staining"]) == 1


def test_block_in_tissue_cassette(sdpi_snomed_context):
    read_series(sdpi_snomed_context, [whole_slide_instance("1", **slide_attributes(he_slide_specimen(block_in_cassette=True)))])
    samples = {sample.has_identifier_list[0]: sample for sample in sdpi_snomed_context.data_store.sphn_sample_list}
    assert isinstance(samples["S1-A-1"], SDPITissueBlock)
    assert samples["S1-A-1"].has_material_type_code_list is None


def test_without_collection_datetime_no_samples(sdpi_snomed_context, caplog):
    store = sdpi_snomed_context.data_store
    with caplog.at_level(logging.WARNING):
        series = read_series(sdpi_snomed_context, [whole_slide_instance("1", **slide_attributes(he_slide_specimen(collection_datetime=None)))])
    assert "has no DateTime of processing of its collection step" in caplog.text
    assert series.has_slide is not None and series.has_slide.has_sample_list is None
    assert store.sphn_sample_list == []
    [staining] = store.sphn_sample_processing_list
    assert isinstance(staining, SDPIStaining)
    assert staining.has_input_list is None and staining.has_predecessor_list is None
    assert code_of(staining.has_code) == ("SNOMED", "104210008")


def test_slide_without_specimen_module(sdpi_context):
    series = read_series(sdpi_context, [whole_slide_instance("1")])
    slide = series.has_slide
    assert slide is not None
    assert (slide.has_identifier_list, slide.has_barcode, slide.has_type_code, slide.has_sample_list) == (None, None, None, None)


def test_wrong_container_type_is_left_out(sdpi_snomed_context, caplog):
    # Some files give the specimen type (SRT G-8439 |Tissue section|) as the container type
    with caplog.at_level(logging.WARNING):
        series = read_series(sdpi_snomed_context, [whole_slide_instance(
            "1", **slide_attributes(container_type=("SRT", "G-8439", "Tissue section")))])
    assert series.has_slide.has_type_code is None
    assert "Container Type code" in caplog.text and "is not allowed" in caplog.text


def test_same_slide_in_two_series_is_written_once(sdpi_snomed_context):
    store = sdpi_snomed_context.data_store
    first = read_series(sdpi_snomed_context, [whole_slide_instance("1", **slide_attributes(he_slide_specimen()))])
    second = read_series(sdpi_snomed_context, [whole_slide_instance("2", **slide_attributes(he_slide_specimen()))])
    assert first.has_slide is second.has_slide
    assert len(store.sdpi_histology_slide_list) == 1
    assert len(store.sphn_sample_list) == 3
    assert len(store.sphn_sample_processing_list) == 3


def test_instances_with_different_slides_warn(sdpi_context, caplog):
    with caplog.at_level(logging.WARNING):
        series = read_series(sdpi_context, [whole_slide_instance("1", **slide_attributes(container_identifier="A")),
                                            whole_slide_instance("2", **slide_attributes(container_identifier="B"))])
    assert "have a different slide or specimen" in caplog.text
    assert series.has_slide.has_identifier_list == ["A"]


def test_without_snomed_ct_material_types_are_not_stored(sdpi_context, caplog):
    with caplog.at_level(logging.WARNING):
        read_series(sdpi_context, [whole_slide_instance("1", **slide_attributes(he_slide_specimen(block_in_cassette=True)))])
    samples = {sample.has_identifier_list[0]: sample for sample in sdpi_context.data_store.sphn_sample_list}
    # The tissue cassette code itself is recognized without the terminology; the specimen types need it
    assert isinstance(samples["S1-A-1"], SDPITissueBlock)
    assert samples["S1-A"].has_material_type_code_list is None
    assert "is not a SNOMED CT specimen" in caplog.text


def test_staining_only_description(sdpi_context):
    # A slide whose description has only a silver staining step (no collection step)
    description = specimen_description("X1", specimen_step("X1", STAINING, code_content_item(
        USING_SUBSTANCE_NAME, ("SCT", "406951002", "silver stain"))))
    read_series(sdpi_context, [whole_slide_instance("1", **slide_attributes(description))])
    [staining] = sdpi_context.data_store.sphn_sample_processing_list
    assert code_of(staining.has_code) == ("SNOMED", "117041003")


def test_collection_datetime_is_the_earliest(sdpi_context):
    description = specimen_description("X1", specimen_step("X1", COLLECTION, processing_datetime="20260302"),
                                       specimen_step("X1", COLLECTION, processing_datetime="20260301120000"))
    series = read_series(sdpi_context, [whole_slide_instance("1", **slide_attributes(description))])
    assert series.has_slide.has_sample_list[0].has_collection_datetime == datetime(2026, 3, 1, 12, 0, tzinfo=UTC)


def test_without_sdpi_schema_nothing_is_read(context):
    store = context.data_store
    collect_whole_slide_specimen(whole_slide_instance("1", **slide_attributes(he_slide_specimen())), context)
    set_whole_slide_specimen_metadata(context)
    assert store.whole_slide_specimen_ds is None
    assert store.sdpi_histology_slide_list == [] and store.sphn_sample_processing_list == []


def test_json_property_order_of_the_sample_is_unchanged(sdpi_context):
    sample = SPHNSample(**sample_common(sdpi_context), has_identifier_list=["S"], has_fixation_type="NeutralBufferedFormalin")
    content = {}
    sample.get_json_dict(content)
    assert list(content["sphn:Sample"][0]) == ["id", "sphn:hasCollectionDateTime", "sphn:hasFixationType", "sphn:hasIdentifier", "sphn:hasSourceSystem"]
    assert SPHN.Sample == sample.get_rdf_class()


def test_stainings_of_different_slides_are_not_merged(sdpi_context):
    # Two H&E slides without samples (no collection date): the two Stainings have the same content, but are two steps
    store = sdpi_context.data_store
    first = read_series(sdpi_context, [whole_slide_instance("1", **slide_attributes(
        he_slide_specimen(collection_datetime=None), container_identifier="A", barcode=None))])
    second = read_series(sdpi_context, [whole_slide_instance("2", **slide_attributes(
        he_slide_specimen(collection_datetime=None), container_identifier="B", barcode=None))])
    assert first.has_slide is not second.has_slide
    assert len(store.sdpi_histology_slide_list) == 2
    assert len(store.sphn_sample_processing_list) == 2


def test_slides_without_identifiers_are_not_merged(sdpi_context):
    store = sdpi_context.data_store
    first = read_series(sdpi_context, [whole_slide_instance("1")])
    second = read_series(sdpi_context, [whole_slide_instance("2")])
    assert first.has_slide is not second.has_slide
    assert len(store.sdpi_histology_slide_list) == 2
