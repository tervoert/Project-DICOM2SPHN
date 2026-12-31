"""
Tests of the slide, tissue and staining concepts of the whole-slide images (step 4 of docs/SDPI-Implementation-Brief.md):
the SDPI HistologySlide, TissueSection, TissueBlock and Staining classes, the stain substance to staining method table,
and the reading of the Specimen Module (dicom_specimen_reader.py).
"""

import logging
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError
from pydicom import Dataset
from pydicom.sequence import Sequence
from pydicom.sr import _cid_dict
from pydicom.sr._concepts_dict import concepts
from synthetic import (
    COLLECTION,
    EMBEDDING_NAME,
    FIXATIVE_NAME,
    PARENT_SPECIMEN_IDENTIFIER_NAME,
    PARENT_SPECIMEN_TYPE_NAME,
    PROCESSING,
    SAMPLING,
    SAMPLING_METHOD_NAME,
    SPECIMEN_COLLECTION_NAME,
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
from dicom2sphn.import_config_settings import (
    ImportConfigSettingsError,
    get_fallback_sample_collection_datetime_from_dicom_options_settings,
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

    # The sample retrieval, the sampling steps and the staining
    samplings = [step for step in store.sphn_sample_processing_list if type(step) is SPHNSampleProcessing]
    [staining] = [step for step in store.sphn_sample_processing_list if isinstance(step, SDPIStaining)]
    by_output = {step.has_output_list[0].has_identifier_list[0]: step for step in samplings}
    assert set(by_output) == {"S1-A", "S1-A-1", "S1-A-1-1"}
    retrieval = by_output["S1-A"]
    assert retrieval.has_input_list is None and retrieval.has_predecessor_list is None
    assert retrieval.has_output_list[0] is part
    assert code_of(retrieval.has_code) == ("SNOMED", "65801008")
    assert retrieval.has_start_datetime == COLLECTION_DATETIME
    assert by_output["S1-A-1"].has_input_list == [part]
    assert by_output["S1-A-1"].has_predecessor_list == [retrieval]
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
    assert len(content["sphn:SampleProcessing"]) == 3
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
    assert len(store.sphn_sample_processing_list) == 4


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


# -----------------------------------------------------------------------------------------------------------------
# Step 5: Wright-Giemsa
# -----------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("substances", [
    (("SNOMED", "373682001"), ("SNOMED", "373646006")),     # Wright stain, Giemsa stain
    (("SNOMED", "373646006"), ("SNOMED", "373682001")),     # the other order
])
def test_wright_giemsa(sdpi_context, substances):
    assert get_staining_method_code(step_with_substances(*substances), sdpi_context) == "104215003"


def test_wright_or_giemsa_alone_and_with_another_substance(sdpi_context, caplog):
    assert get_staining_method_code(step_with_substances(("SNOMED", "373682001")), sdpi_context) == "104214004"
    assert get_staining_method_code(step_with_substances(("SNOMED", "373646006")), sdpi_context) == "104208006"
    with caplog.at_level(logging.WARNING):
        assert get_staining_method_code(step_with_substances(
            ("SNOMED", "373682001"), ("SNOMED", "373646006"), ("SNOMED", "12710003")), sdpi_context) is None
    assert "have no SNOMED CT staining method" in caplog.text


def test_wright_giemsa_method_is_a_staining_method(snomed_terminology):
    assert snomed_terminology.is_descendant_of(DataConverter.staining_wright_giemsa_method, "127790008", include_self=False)


# -----------------------------------------------------------------------------------------------------------------
# Step 5: the collection method and the sample retrieval
# -----------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", [
    ("SCT", "17636008", "Specimen Collection"),
    ("SRT", "P3-02000", "Specimen Collection"),
    ("DCM", "17636008", "Specimen Collection"),     # a wrong coding scheme, seen in one file
])
def test_parse_collection_method(name):
    step = parse_specimen_step(specimen_step("S1", None, code_content_item(name, ("SRT", "P1-03100", "Biopsy"))))
    assert step.processing_type is None
    assert step.collection_method[:2] == ("SNOMED", "86273004")
    assert step.is_collection_step()


def retrievals(store) -> list[SPHNSampleProcessing]:
    return [step for step in store.sphn_sample_processing_list if type(step) is SPHNSampleProcessing and step.has_input_list is None]


@pytest.mark.parametrize("place", ["collection", "dcm", "sampling"])
def test_retrieval_with_the_method_in_each_place(sdpi_snomed_context, place):
    store = sdpi_snomed_context.data_store
    read_series(sdpi_snomed_context, [whole_slide_instance("1", **slide_attributes(he_slide_specimen(collection_method_place=place)))])
    [retrieval] = retrievals(store)
    assert code_of(retrieval.has_code) == ("SNOMED", "65801008")
    assert retrieval.has_output_list[0].has_identifier_list == ["S1-A"]


def test_retrieval_with_a_retired_biopsy_code(sdpi_snomed_context):
    read_series(sdpi_snomed_context, [whole_slide_instance("1", **slide_attributes(
        he_slide_specimen(collection_method=("SRT", "P1-03100", "Biopsy"))))])
    [retrieval] = retrievals(sdpi_snomed_context.data_store)
    assert code_of(retrieval.has_code) == ("SNOMED", "86273004")


def test_retrieval_uses_the_code_value_not_the_meaning(sdpi_snomed_context):
    # One file gives the code of Excision with the meaning "Tissue section"
    read_series(sdpi_snomed_context, [whole_slide_instance("1", **slide_attributes(
        he_slide_specimen(collection_method=("SCT", "65801008", "Tissue section"))))])
    [retrieval] = retrievals(sdpi_snomed_context.data_store)
    assert code_of(retrieval.has_code) == ("SNOMED", "65801008")


def test_retrieval_without_a_method(sdpi_snomed_context, caplog):
    with caplog.at_level(logging.WARNING):
        read_series(sdpi_snomed_context, [whole_slide_instance("1", **slide_attributes(he_slide_specimen(collection_method_place=None)))])
    [retrieval] = retrievals(sdpi_snomed_context.data_store)
    assert retrieval.has_code is None
    assert "collection step without a collection method" in caplog.text


def test_retrieval_with_a_method_that_is_not_a_removal(sdpi_snomed_context, caplog):
    with caplog.at_level(logging.WARNING):
        read_series(sdpi_snomed_context, [whole_slide_instance("1", **slide_attributes(
            he_slide_specimen(collection_method=("SCT", "433466003", "Microscope slide"))))])
    [retrieval] = retrievals(sdpi_snomed_context.data_store)
    assert retrieval.has_code is None
    assert "is not 118292001 |Removal| or a descendant" in caplog.text


def test_retrieval_without_a_processing_type(sdpi_snomed_context):
    # The collection method alone makes the step a collection step: it gives the date and the retrieval
    store = sdpi_snomed_context.data_store
    series = read_series(sdpi_snomed_context, [whole_slide_instance("1", **slide_attributes(he_slide_specimen(collection_processing_type=False)))])
    assert series.has_slide.has_sample_list[0].has_collection_datetime == COLLECTION_DATETIME
    [retrieval] = retrievals(store)
    assert code_of(retrieval.has_code) == ("SNOMED", "65801008")


def test_no_retrieval_without_a_collection_date(sdpi_snomed_context):
    read_series(sdpi_snomed_context, [whole_slide_instance("1", **slide_attributes(he_slide_specimen(collection_datetime=None)))])
    assert retrievals(sdpi_snomed_context.data_store) == []


def test_retrieval_of_the_specimen_on_the_slide(sdpi_snomed_context):
    # No sampling step: the collected specimen is the one on the slide, so the Staining follows the retrieval
    store = sdpi_snomed_context.data_store
    description = specimen_description(
        "X1",
        specimen_step("X1", COLLECTION, code_content_item(SPECIMEN_COLLECTION_NAME, ("SCT", "86273004", "Biopsy")),
                      processing_datetime="20260301101500"),
        specimen_step("X1", STAINING, code_content_item(USING_SUBSTANCE_NAME, ("SCT", "406951002", "silver stain"))))
    series = read_series(sdpi_snomed_context, [whole_slide_instance("1", **slide_attributes(description))])
    [section] = series.has_slide.has_sample_list
    [retrieval] = retrievals(store)
    [staining] = [step for step in store.sphn_sample_processing_list if isinstance(step, SDPIStaining)]
    assert retrieval.has_output_list == [section]
    assert staining.has_input_list[0] is section
    assert staining.has_predecessor_list == [retrieval]


def test_retrieval_json(sdpi_snomed_context):
    store = sdpi_snomed_context.data_store
    read_series(sdpi_snomed_context, [whole_slide_instance("1", **slide_attributes(he_slide_specimen()))])
    content = {}
    [retrieval] = retrievals(store)
    retrieval.get_json_dict(content)
    [written] = [item for item in content["sphn:SampleProcessing"] if item["id"] == retrieval.id]
    assert "sphn:hasInput" not in written
    assert list(written) == ["id", "sphn:hasCode", "sphn:hasOutput", "sphn:hasSourceSystem", "sphn:hasStartDateTime"]


# -----------------------------------------------------------------------------------------------------------------
# Step 5: cytology slides
# -----------------------------------------------------------------------------------------------------------------


def collected(*steps, specimen_identifier: str = "C1", specimen_type=None):
    """A Specimen Description: a collection step with a date, then the given steps"""
    return specimen_description(specimen_identifier,
                                specimen_step(specimen_identifier, COLLECTION, processing_datetime="20260301101500"),
                                *steps, specimen_type=specimen_type)


def slide_sample(context: Context, description) -> SPHNSample:
    series = read_series(context, [whole_slide_instance("1", **slide_attributes(description, container_identifier="C1"))])
    [sample] = series.has_slide.has_sample_list
    return sample


def material_types(sample: SPHNSample) -> list | None:
    return None if sample.has_material_type_code_list is None else [code_of(code) for code in sample.has_material_type_code_list]


def test_thinprep_as_concept_name_overrides_the_specimen_type(sdpi_snomed_context, caplog):
    # As in the Hologic files: the technique is the concept name, no Processing type, the specimen type "Tissue specimen"
    thinprep = specimen_step("C1", None, text_content_item(("SCT", "726445004", "ThinPrep"), "ThinPrep"))
    with caplog.at_level(logging.WARNING):
        sample = slide_sample(sdpi_snomed_context, collected(thinprep, specimen_type=("SCT", "119376003", "Tissue specimen")))
    assert type(sample) is SPHNSample
    assert material_types(sample) == [("SNOMED", "430346005")]
    assert "liquid-based preparation technique has the Specimen Type" in caplog.text


def test_thinprep_as_code_value(sdpi_snomed_context):
    thinprep = specimen_step("C1", PROCESSING, code_content_item(("SCT", "9265001", "Specimen processing"), ("SCT", "726445004", "ThinPrep")))
    sample = slide_sample(sdpi_snomed_context, collected(thinprep))
    assert material_types(sample) == [("SNOMED", "430346005")]


@pytest.mark.parametrize("specimen_type", [
    ("SCT", "48469005", "Cytologic material"),
    ("SCT", "258433009", "Smear specimen"),
    ("SCT", "258442002", "Fluid specimen"),
    ("SCT", "119297000", "Blood specimen"),
    ("SCT", "122555007", "Venous blood specimen"),      # a descendant of Blood specimen
])
def test_cytology_specimen_type(sdpi_snomed_context, specimen_type):
    sample = slide_sample(sdpi_snomed_context, collected(specimen_type=specimen_type))
    assert type(sample) is SPHNSample
    assert material_types(sample) == [("SNOMED", specimen_type[1])]


@pytest.mark.parametrize("specimen_type", [None, ("SCT", "119376003", "Tissue specimen"), ("SCT", "65801008", "Excision")])
def test_other_specimen_types_give_a_tissue_section(sdpi_snomed_context, specimen_type):
    assert isinstance(slide_sample(sdpi_snomed_context, collected(specimen_type=specimen_type)), SDPITissueSection)


def test_edta_without_embedding_medium(sdpi_snomed_context):
    edta = specimen_step("C1", PROCESSING, code_content_item(FIXATIVE_NAME, ("SCT", "69519002", "EDTA")))
    sample = slide_sample(sdpi_snomed_context, collected(edta))
    assert type(sample) is SPHNSample
    assert sample.has_material_type_code_list is None


def test_edta_with_embedding_medium_is_a_tissue_section(sdpi_snomed_context):
    edta = specimen_step("C1", PROCESSING, code_content_item(FIXATIVE_NAME, ("SCT", "69519002", "EDTA")),
                         code_content_item(EMBEDDING_NAME, ("SCT", "311731000", "Paraffin wax")))
    assert isinstance(slide_sample(sdpi_snomed_context, collected(edta)), SDPITissueSection)


def test_edta_wright_giemsa_slide(sdpi_snomed_context, caplog):
    # As the "EDTA  WG" slides of IDC cmb_mml and cmb_aml (without a collection date: no sample, the rule is logged)
    store = sdpi_snomed_context.data_store
    description = specimen_description(
        "MSB-1",
        specimen_step("MSB-1", PROCESSING, code_content_item(FIXATIVE_NAME, ("SCT", "69519002", "EDTA"))),
        specimen_step("MSB-1", STAINING, code_content_item(USING_SUBSTANCE_NAME, ("SCT", "373682001", "Wright stain")),
                      code_content_item(USING_SUBSTANCE_NAME, ("SCT", "373646006", "Giemsa stain"))))
    with caplog.at_level(logging.DEBUG):
        read_series(sdpi_snomed_context, [whole_slide_instance("1", **slide_attributes(description))])
    assert "cytology rule 4" in caplog.text
    [staining] = store.sphn_sample_processing_list
    assert code_of(staining.has_code) == ("SNOMED", "104215003")


def test_bone_marrow_smear_with_the_same_identifier_as_its_parent(sdpi_snomed_context):
    # As in IDC bonemarrowwsi_pediatricleukemia: the aspirate (vial) and the smear have the same Specimen Identifier
    store = sdpi_snomed_context.data_store
    description = specimen_description(
        "P1",
        specimen_step("P1", COLLECTION, code_content_item(SPECIMEN_COLLECTION_NAME, ("SCT", "14766002", "Aspiration")),
                      processing_datetime="20260301101500"),
        specimen_step("P1", SAMPLING,
                      code_content_item(SAMPLING_METHOD_NAME, ("SCT", "448895004", "Sampling for smear")),
                      text_content_item(PARENT_SPECIMEN_IDENTIFIER_NAME, "P1"),
                      code_content_item(PARENT_SPECIMEN_TYPE_NAME, ("SCT", "119295008", "Aspirate"))),
        specimen_step("P1", STAINING, code_content_item(USING_SUBSTANCE_NAME, ("SCT", "255803006", "May-Grunwald Giemsa stain"))),
        specimen_type=("SCT", "1179252003", "Slide"))
    series = read_series(sdpi_snomed_context, [whole_slide_instance("1", **slide_attributes(description, container_identifier="P1"))])

    [smear] = series.has_slide.has_sample_list
    [aspirate] = [sample for sample in store.sphn_sample_list if sample is not smear]
    assert len(store.sphn_sample_list) == 2
    assert smear.has_identifier_list == aspirate.has_identifier_list == ["P1"]
    assert material_types(smear) == [("SNOMED", "258433009")]
    assert material_types(aspirate) == [("SNOMED", "119295008")]

    [retrieval] = retrievals(store)
    [sampling] = [step for step in store.sphn_sample_processing_list if type(step) is SPHNSampleProcessing and step.has_input_list is not None]
    [staining] = [step for step in store.sphn_sample_processing_list if isinstance(step, SDPIStaining)]
    assert code_of(retrieval.has_code) == ("SNOMED", "14766002")
    assert retrieval.has_output_list[0] is aspirate
    assert sampling.has_input_list[0] is aspirate and sampling.has_output_list[0] is smear
    assert sampling.has_predecessor_list == [retrieval]
    assert staining.has_input_list[0] is smear and staining.has_predecessor_list == [sampling]


def test_parent_with_the_same_identifier_and_content_is_not_merged(sdpi_snomed_context):
    # Without types the parent and the child have the same content, but they are two samples
    store = sdpi_snomed_context.data_store
    description = collected(
        specimen_step("C1", PROCESSING, code_content_item(FIXATIVE_NAME, ("SCT", "69519002", "EDTA"))),
        specimen_step("C1", None, text_content_item(PARENT_SPECIMEN_IDENTIFIER_NAME, "C1")))
    sample = slide_sample(sdpi_snomed_context, description)
    assert type(sample) is SPHNSample
    assert len(store.sphn_sample_list) == 2
    assert store.sphn_sample_list[0] == store.sphn_sample_list[1]
    assert store.sphn_sample_list[0] is not store.sphn_sample_list[1]


# -----------------------------------------------------------------------------------------------------------------
# Step 7: optional fallback collection date
# -----------------------------------------------------------------------------------------------------------------


FALLBACK_DATETIME = datetime(1800, 1, 1, 12, 0, tzinfo=UTC)
FALLBACK_SETTINGS = {"fallback_sample_collection_date": "1800-01-01", "fallback_sample_collection_time": "12:00:00"}


def test_fallback_setting_without_keys_is_off(context):
    assert get_fallback_sample_collection_datetime_from_dicom_options_settings({"dicom_options": {}}, context) is None


def test_fallback_setting_with_both_keys_is_in_utc(context):
    result = get_fallback_sample_collection_datetime_from_dicom_options_settings({"dicom_options": FALLBACK_SETTINGS}, context)
    assert result == FALLBACK_DATETIME
    assert result.isoformat() == "1800-01-01T12:00:00+00:00"


@pytest.mark.parametrize("dicom_options", [
    {"fallback_sample_collection_date": "1800-01-01"},
    {"fallback_sample_collection_time": "12:00:00"},
    {**FALLBACK_SETTINGS, "fallback_sample_collection_date": "01.01.1800"},
    {**FALLBACK_SETTINGS, "fallback_sample_collection_time": "12:00"},
    {**FALLBACK_SETTINGS, "fallback_sample_collection_date": 1800},
])
def test_fallback_setting_with_one_key_or_a_wrong_format_stops(context, dicom_options):
    with pytest.raises(ImportConfigSettingsError):
        get_fallback_sample_collection_datetime_from_dicom_options_settings({"dicom_options": dicom_options}, context)


def test_fallback_is_not_used_with_a_real_date(sdpi_snomed_context, caplog):
    store = sdpi_snomed_context.data_store
    store.fallback_sample_collection_datetime = FALLBACK_DATETIME
    with caplog.at_level(logging.WARNING):
        read_series(sdpi_snomed_context, [whole_slide_instance("1", **slide_attributes(he_slide_specimen()))])
    assert len(store.sphn_sample_list) == 3
    assert all(sample.has_collection_datetime == COLLECTION_DATETIME for sample in store.sphn_sample_list)
    assert "fallback sample collection DateTime" not in caplog.text


def test_fallback_gives_the_chain_without_a_date(sdpi_snomed_context, caplog):
    # The full chain as in the TCGA and Huron files: a part, a block in a cassette and the section, without a collection date
    store = sdpi_snomed_context.data_store
    store.fallback_sample_collection_datetime = FALLBACK_DATETIME
    with caplog.at_level(logging.WARNING):
        series = read_series(sdpi_snomed_context, [whole_slide_instance(uid, **slide_attributes(
            he_slide_specimen(collection_datetime=None, block_in_cassette=True))) for uid in ("1", "2")])
    assert caplog.text.count("the samples get the fallback sample collection DateTime '1800-01-01T12:00:00+00:00'") == 1
    assert "are not created" not in caplog.text

    [section] = series.has_slide.has_sample_list
    assert isinstance(section, SDPITissueSection)
    samples = {sample.has_identifier_list[0]: sample for sample in store.sphn_sample_list}
    assert set(samples) == {"S1-A", "S1-A-1", "S1-A-1-1"}
    assert isinstance(samples["S1-A-1"], SDPITissueBlock)
    assert all(sample.has_collection_datetime == FALLBACK_DATETIME for sample in samples.values())

    # The steps never get the fallback as start: the retrieval and the samplings have no start, the staining its own
    [retrieval] = retrievals(store)
    assert retrieval.has_start_datetime is None
    assert retrieval.has_output_list[0] is samples["S1-A"]
    samplings = [step for step in store.sphn_sample_processing_list if type(step) is SPHNSampleProcessing and step.has_input_list is not None]
    assert len(samplings) == 2 and all(step.has_start_datetime is None for step in samplings)
    [staining] = [step for step in store.sphn_sample_processing_list if isinstance(step, SDPIStaining)]
    assert staining.has_input_list[0] is section
    assert staining.has_start_datetime == datetime(2026, 3, 3, 8, 0, tzinfo=UTC)

    # The retrieval without a start is written without sphn:hasStartDateTime
    content = {}
    retrieval.get_json_dict(content)
    [written] = [item for item in content["sphn:SampleProcessing"] if item["id"] == retrieval.id]
    assert "sphn:hasStartDateTime" not in written


def test_fallback_without_a_collection_step_gives_no_retrieval(sdpi_context):
    store = sdpi_context.data_store
    store.fallback_sample_collection_datetime = FALLBACK_DATETIME
    description = specimen_description("X1", specimen_step("X1", STAINING, code_content_item(
        USING_SUBSTANCE_NAME, ("SCT", "406951002", "silver stain"))))
    series = read_series(sdpi_context, [whole_slide_instance("1", **slide_attributes(description))])
    [section] = series.has_slide.has_sample_list
    assert section.has_collection_datetime == FALLBACK_DATETIME
    assert retrievals(store) == []
    [staining] = store.sphn_sample_processing_list
    assert staining.has_input_list == [section] and staining.has_predecessor_list is None


def test_fallback_gives_the_cytology_sample(sdpi_snomed_context):
    # As the IDC "EDTA  WG" slides: rule 4 can now be seen in the output
    store = sdpi_snomed_context.data_store
    store.fallback_sample_collection_datetime = FALLBACK_DATETIME
    description = specimen_description(
        "C1",
        specimen_step("C1", PROCESSING, code_content_item(FIXATIVE_NAME, ("SCT", "69519002", "EDTA"))),
        specimen_step("C1", STAINING, code_content_item(USING_SUBSTANCE_NAME, ("SCT", "373682001", "Wright stain")),
                      code_content_item(USING_SUBSTANCE_NAME, ("SCT", "373646006", "Giemsa stain"))))
    sample = slide_sample(sdpi_snomed_context, description)
    assert type(sample) is SPHNSample
    assert sample.has_material_type_code_list is None
    assert sample.has_collection_datetime == FALLBACK_DATETIME
    [staining] = [step for step in store.sphn_sample_processing_list if isinstance(step, SDPIStaining)]
    assert code_of(staining.has_code) == ("SNOMED", "104215003")


# -----------------------------------------------------------------------------------------------------------------
# Step 8: preparation steps without a Value Type
# -----------------------------------------------------------------------------------------------------------------


def without_value_types(description, only_first: bool = False):
    """Removes the Value Type of every content item of the preparation steps (or of the first one only), as in a Huron file"""
    for step_item in description.SpecimenPreparationSequence:
        for content_item in step_item.SpecimenPreparationStepContentItemSequence:
            del content_item.ValueType
            if only_first:
                return description
    return description


def concept_summary(store) -> tuple:
    """The samples and steps of the store, without the generated ids"""
    samples = sorted((type(sample).__name__, tuple(sample.has_identifier_list or []), sample.has_fixation_type,
                      str(material_types(sample))) for sample in store.sphn_sample_list)
    steps = sorted((type(step).__name__, str(code_of(step.has_code)), str(step.has_start_datetime),
                    tuple(sample.has_identifier_list[0] for sample in step.has_input_list or []),
                    tuple(sample.has_identifier_list[0] for sample in step.has_output_list or []))
                   for step in store.sphn_sample_processing_list)
    return samples, steps


def test_parse_step_without_value_type():
    step = parse_specimen_step(without_value_types(specimen_description(
        "S1", specimen_step("S1", STAINING, code_content_item(USING_SUBSTANCE_NAME, ("SCT", "406951002", "silver stain")),
                            processing_datetime="20260301101500"))).SpecimenPreparationSequence[0])
    assert step.specimen_identifier == "S1"
    assert step.processing_type == ("SNOMED", "127790008")
    assert step.substance_code_list[0][:2] == ("SNOMED", "406951002")
    assert step.processing_datetime == "20260301101500"
    # Specimen Identifier, Processing type and Using substance: the DateTime item keeps its Value Type in the count
    assert step.number_of_items_without_value_type == 3
    assert step.number_of_values == 4


def test_present_value_type_keeps_its_meaning():
    # A TEXT item with a code: the code is not read
    item = text_content_item(SAMPLING_METHOD_NAME, "Dissection")
    item.ConceptCodeSequence = code_content_item(SAMPLING_METHOD_NAME, ("SCT", "122459003", "Dissection")).ConceptCodeSequence
    step = parse_specimen_step(specimen_step("S1", None, item))
    assert step.sampling_method is None
    assert step.number_of_items_without_value_type == 0


def sdpi_snomed_context_of(make_context, sphn_sdpi_schema, snomed_terminology) -> Context:
    """One more Context as sdpi_snomed_context (a test that compares two runs needs two)"""
    context = make_context(snomed=snomed_terminology)
    context.sphn_schema = sphn_sdpi_schema
    context.data_store.sphn_schema = sphn_sdpi_schema
    return context


def dataset_step(*items) -> Dataset:
    """A preparation step with only the given content items (no Specimen Identifier)"""
    step = Dataset()
    step.SpecimenPreparationStepContentItemSequence = Sequence(list(items))
    return step


@pytest.mark.parametrize("only_first", [False, True])
def test_slide_without_value_types_gives_the_same_concepts(make_context, sphn_sdpi_schema, snomed_terminology, caplog, only_first):
    with_types = sdpi_snomed_context_of(make_context, sphn_sdpi_schema, snomed_terminology)
    read_series(with_types, [whole_slide_instance("1", **slide_attributes(he_slide_specimen(block_in_cassette=True)))])
    without_types = sdpi_snomed_context_of(make_context, sphn_sdpi_schema, snomed_terminology)
    with caplog.at_level(logging.WARNING):
        read_series(without_types, [whole_slide_instance(uid, **slide_attributes(
            without_value_types(he_slide_specimen(block_in_cassette=True), only_first=only_first))) for uid in ("1", "2")])
    assert concept_summary(without_types.data_store) == concept_summary(with_types.data_store)
    assert caplog.text.count("content items without a Value Type (0040,A040)") == 1
    assert "no value could be read" not in caplog.text


def test_specimen_identifier_from_the_steps(sdpi_snomed_context, caplog):
    store = sdpi_snomed_context.data_store
    description = collected(specimen_step("C1", STAINING, code_content_item(USING_SUBSTANCE_NAME, ("SCT", "406951002", "silver stain"))))
    del description.SpecimenIdentifier
    with caplog.at_level(logging.WARNING):
        sample = slide_sample(sdpi_snomed_context, description)
    assert "all its preparation steps name 'C1', which is used for the specimen on the slide" in caplog.text
    assert sample.has_identifier_list == ["C1"]
    [retrieval] = retrievals(store)
    [staining] = [step for step in store.sphn_sample_processing_list if isinstance(step, SDPIStaining)]
    assert retrieval.has_output_list == [sample]
    assert staining.has_input_list == [sample] and staining.has_predecessor_list == [retrieval]


def test_specimen_identifier_is_not_guessed_from_different_identifiers(sdpi_snomed_context, caplog):
    description = he_slide_specimen()
    del description.SpecimenIdentifier
    with caplog.at_level(logging.WARNING):
        read_series(sdpi_snomed_context, [whole_slide_instance("1", **slide_attributes(description))])
    assert "its preparation steps name different specimens ['S1-A', 'S1-A-1', 'S1-A-1-1']" in caplog.text
    assert all(sample.has_identifier_list != ["S1-A-1-1"] for sample in sdpi_snomed_context.data_store.sphn_sample_list)


def test_step_without_a_readable_value_gives_a_warning(sdpi_snomed_context, caplog):
    # A content item with only a concept name, and an empty step
    empty_item = text_content_item(PARENT_SPECIMEN_IDENTIFIER_NAME, "S1")
    del empty_item.TextValue
    description = collected(dataset_step(empty_item), dataset_step())
    with caplog.at_level(logging.WARNING):
        slide_sample(sdpi_snomed_context, description)
    assert "no value could be read from preparation step 2; the step is ignored" in caplog.text
    assert "no value could be read from preparation step 3; the step is ignored" in caplog.text
    assert "preparation step 1" not in caplog.text


# -----------------------------------------------------------------------------------------------------------------
# Step 10 part A: the preparation steps of all instances of the series (e.g. one staining step per channel)
# -----------------------------------------------------------------------------------------------------------------

SILVER = ("SCT", "406951002", "silver stain")
GIEMSA = ("SCT", "373646006", "Giemsa stain")


def stain_step(specimen_identifier: str, substance: tuple[str, str, str]):
    return specimen_step(specimen_identifier, STAINING, code_content_item(USING_SUBSTANCE_NAME, substance))


def he_chain_without_staining():
    """The H&E slide of he_slide_specimen without its staining step"""
    description = he_slide_specimen()
    description.SpecimenPreparationSequence = Sequence(list(description.SpecimenPreparationSequence)[:-1])
    return description


def with_steps(description, *steps):
    description.SpecimenPreparationSequence = Sequence(list(description.SpecimenPreparationSequence) + list(steps))
    return description


def stainings(store) -> list[SDPIStaining]:
    return [step for step in store.sphn_sample_processing_list if isinstance(step, SDPIStaining)]


def test_one_staining_step_per_instance(sdpi_snomed_context):
    # As in HTAN-HMS: each instance (channel) has the shared steps and the staining of its own channel
    store = sdpi_snomed_context.data_store
    instances = [whole_slide_instance(uid, **slide_attributes(with_steps(he_chain_without_staining(), stain_step("S1-A-1-1", substance))))
                 for uid, substance in (("1", SILVER), ("2", GIEMSA), ("3", SILVER))]
    series = read_series(sdpi_snomed_context, instances)
    [section] = series.has_slide.has_sample_list
    [sectioning] = [step for step in store.sphn_sample_processing_list
                    if type(step) is SPHNSampleProcessing and step.has_output_list == [section]]
    # The third instance repeats the staining of the first: two Stainings
    assert sorted(code_of(staining.has_code) for staining in stainings(store)) == [("SNOMED", "104208006"), ("SNOMED", "117041003")]
    assert all(staining.has_input_list == [section] and staining.has_predecessor_list == [sectioning] for staining in stainings(store))
    # The shared steps are not repeated
    assert len(store.sphn_sample_list) == 3
    assert len([step for step in store.sphn_sample_processing_list if type(step) is SPHNSampleProcessing]) == 3


def test_the_same_steps_in_every_instance_give_no_duplicates(sdpi_snomed_context):
    store = sdpi_snomed_context.data_store
    read_series(sdpi_snomed_context, [whole_slide_instance(uid, **slide_attributes(he_slide_specimen())) for uid in ("1", "2", "3")])
    assert len(stainings(store)) == 1
    assert len(store.sphn_sample_processing_list) == 4
    assert len(store.whole_slide_specimen_ds.SpecimenDescriptionSequence[0].SpecimenPreparationSequence) == 5


def test_a_step_twice_in_one_instance_stays(sdpi_context):
    store = sdpi_context.data_store
    description = specimen_description("X1", stain_step("X1", SILVER), stain_step("X1", SILVER))
    later = specimen_description("X1", stain_step("X1", SILVER), stain_step("X1", SILVER), stain_step("X1", GIEMSA))
    read_series(sdpi_context, [whole_slide_instance("1", **slide_attributes(description)),
                               whole_slide_instance("2", **slide_attributes(later))])
    assert sorted(code_of(staining.has_code)[1] for staining in stainings(store)) == ["104208006", "117041003", "117041003"]


def test_two_specimens_are_matched_by_identifier(sdpi_context):
    # The second instance lists the two specimens in the other order
    store = sdpi_context.data_store
    first = slide_attributes(specimen_description("X1", stain_step("X1", SILVER)),
                             specimen_description("X2", stain_step("X2", SILVER), uid="1.2.3.9.2"))
    second = slide_attributes(specimen_description("X2", stain_step("X2", GIEMSA), uid="1.2.3.9.2"),
                              specimen_description("X1", stain_step("X1", SILVER)))
    read_series(sdpi_context, [whole_slide_instance("1", **first), whole_slide_instance("2", **second)])
    kept = {item.SpecimenIdentifier: len(item.SpecimenPreparationSequence) for item in store.whole_slide_specimen_ds.SpecimenDescriptionSequence}
    assert kept == {"X1": 1, "X2": 2}
    assert len(stainings(store)) == 3


def test_specimens_without_identifier_are_matched_by_position(sdpi_context):
    store = sdpi_context.data_store
    instances = []
    for uid, substance in (("1", SILVER), ("2", GIEMSA)):
        description = specimen_description("X1", stain_step("X1", substance))
        del description.SpecimenIdentifier
        instances.append(whole_slide_instance(uid, **slide_attributes(description)))
    read_series(sdpi_context, instances)
    assert len(stainings(store)) == 2


def test_steps_of_another_slide_are_not_added(sdpi_context, caplog):
    store = sdpi_context.data_store
    with caplog.at_level(logging.WARNING):
        read_series(sdpi_context, [
            whole_slide_instance("1", **slide_attributes(specimen_description("X1", stain_step("X1", SILVER)), container_identifier="A")),
            whole_slide_instance("2", **slide_attributes(specimen_description("X1", stain_step("X1", GIEMSA)), container_identifier="B"))])
    assert "have a different slide or specimen" in caplog.text
    assert [code_of(staining.has_code)[1] for staining in stainings(store)] == ["117041003"]


def test_the_instance_datasets_are_not_changed(sdpi_context):
    first = whole_slide_instance("1", **slide_attributes(specimen_description("X1", stain_step("X1", SILVER))))
    second = whole_slide_instance("2", **slide_attributes(specimen_description("X1", stain_step("X1", GIEMSA))))
    read_series(sdpi_context, [first, second])
    assert len(first.SpecimenDescriptionSequence[0].SpecimenPreparationSequence) == 1
    assert len(second.SpecimenDescriptionSequence[0].SpecimenPreparationSequence) == 1


# -----------------------------------------------------------------------------------------------------------------
# Step 11: the fixatives PAXgene and formalin
# -----------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("fixative, fixation_type", [
    (("SCT", "434162003", "Neutral Buffered Formalin"), "NeutralBufferedFormalin"),
    (("SCT", "431510009", "Formalin"), "AldehydeBased"),
    (("NCIt", "C185113", "PAXgene Tissue System"), "PAXgeneTissue"),
    (("NCIT", "C185113", "PAXgene Tissue System"), "PAXgeneTissue"),
])
def test_fixation_type(sdpi_snomed_context, caplog, fixative, fixation_type):
    fixed = specimen_step("C1", PROCESSING, code_content_item(FIXATIVE_NAME, fixative),
                          code_content_item(EMBEDDING_NAME, ("SCT", "311731000", "Paraffin wax")))
    with caplog.at_level(logging.WARNING):
        sample = slide_sample(sdpi_snomed_context, collected(fixed))
    assert sample.has_fixation_type == fixation_type
    assert "has no SPHN fixation type" not in caplog.text


def test_fixative_without_fixation_type(sdpi_snomed_context, caplog):
    fixed = specimen_step("C1", PROCESSING, code_content_item(FIXATIVE_NAME, ("SCT", "256184008", "Ethanol")),
                          code_content_item(EMBEDDING_NAME, ("SCT", "311731000", "Paraffin wax")))
    with caplog.at_level(logging.WARNING):
        sample = slide_sample(sdpi_snomed_context, collected(fixed))
    assert sample.has_fixation_type is None
    assert "has no SPHN fixation type; not stored" in caplog.text
