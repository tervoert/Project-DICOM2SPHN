"""
Tests of the SDPI Antibody and the SPHN Protein (step 10 part B of docs/SDPI-Implementation-Brief.md): the marker and
antibody content items of the staining steps, the marker table, the staining code of immunostains and fluorescent
stainings, and the concept classes. The steps are modelled on the IDC files HTAN-HMS (HTA7_940), HTAN-WUSTL (HTA12_1)
and CGCI-HTMCP-DLBCL (HTMCP-01-16-00266).
"""

import logging

import pytest
from pydantic import ValidationError
from synthetic import (
    STAINING,
    USING_SUBSTANCE_NAME,
    code_content_item,
    slide_attributes,
    specimen_description,
    specimen_step,
    text_content_item,
    whole_slide_instance,
)

from dicom2sphn.context import Context
from dicom2sphn.data_converter import DataConverter
from dicom2sphn.dicom_specimen_reader import (
    collect_whole_slide_specimen,
    parse_specimen_step,
    set_whole_slide_specimen_metadata,
)
from dicom2sphn.sdpi_concepts.sdpi_antibody import SDPIAntibody
from dicom2sphn.sdpi_concepts.sdpi_staining import SDPIStaining
from dicom2sphn.sdpi_concepts.sdpi_whole_slide_imaging_series import (
    SDPIWholeSlideImagingSeries,
)
from dicom2sphn.sphn_concepts.sphn_code import SPHNCode
from dicom2sphn.sphn_concepts.sphn_protein import SPHNProtein
from dicom2sphn.sphn_schema_graph import SDPI, SPHN

# The concept names of the content items (as in the HTAN files)
COMPONENT_NAME = ("SCT", "246094008", "Component investigated")
TECHNIQUE_NAME = ("SCT", "703857004", "Staining Technique")
CLONE_NAME = ("NCIt", "C37925", "Clone")
MANUFACTURER_NAME = ("UMLS", "C0947322", "Manufacturer Name")
BRAND_NAME = ("DCM", "111529", "Brand Name")
CHANNEL_NAME = ("NCIt", "C44170", "Channel")
FLUOROPHORE_NAME = ("UMLS", "C0598447", "Using Fluorophore")
FLUORESCENT_STAINING = ("SCT", "406858009", "Fluorescent staining")

# -----------------------------------------------------------------------------------------------------------------
# Helpers
# -----------------------------------------------------------------------------------------------------------------


def channel_step(marker: tuple[str, str, str] | None, marker_text: str | None = None, substance: tuple[str, str, str] | None = None,
                 clone: str | None = None, manufacturer: str | None = None, brand: str | None = None,
                 technique: tuple[str, str, str] | None = FLUORESCENT_STAINING, channel: str = "1", specimen_identifier: str = "X1"):
    """A staining step of one channel of a multiplexed slide, as in HTA7_940 and HTA12_1"""
    items = [text_content_item(CHANNEL_NAME, channel)]
    if marker is not None:
        items.append(code_content_item(COMPONENT_NAME, marker))
    if marker_text is not None:
        items.append(text_content_item(COMPONENT_NAME, marker_text))
    items.append(text_content_item(FLUOROPHORE_NAME, "Alexa Fluor 488"))
    if substance is not None:
        items.append(code_content_item(USING_SUBSTANCE_NAME, substance))
    if technique is not None:
        items.append(code_content_item(TECHNIQUE_NAME, technique))
    for name, text in ((CLONE_NAME, clone), (MANUFACTURER_NAME, manufacturer), (BRAND_NAME, brand)):
        if text is not None:
            items.append(text_content_item(name, text))
    return specimen_step(specimen_identifier, STAINING, *items)


def immunostain_step(substance: tuple[str, str, str], specimen_identifier: str = "X1"):
    """A staining step with only a LOINC immunostain, as in HTMCP-01-16-00266"""
    return specimen_step(specimen_identifier, STAINING, code_content_item(USING_SUBSTANCE_NAME, substance))


CD8A_STEP = {"marker": ("NCIt", "C104109", "CD8a"), "marker_text": "CD8a",
             "substance": ("RRID", "AB_2574149", "CD8a Monoclonal Antibody (AMC908), eFluor 660, eBioscience"),
             "clone": "AMC908", "manufacturer": "eBioscience/Thermo Fisher", "brand": "50-0008-82"}


def read_slide(context: Context, *steps, container_identifier: str = "S1", specimen_identifier: str = "X1") -> list[SDPIStaining]:
    """Reads a slide with the steps (one instance per step, as in HTAN), and returns its Stainings"""
    store = context.data_store
    store.reset_imaging_series_level()
    store.sphn_imaging_series = SDPIWholeSlideImagingSeries(sphn_schema=store.sphn_schema, has_source_system_list=[store.sphn_source_system],
                                                            has_subject_pseudo_identifier=store.sphn_subject_pseudo_identifier)
    before = len(store.sphn_sample_processing_list)
    for number, step in enumerate(steps, start=1):
        collect_whole_slide_specimen(whole_slide_instance(str(number), **slide_attributes(
            specimen_description(specimen_identifier, step), container_identifier=container_identifier)), context)
    set_whole_slide_specimen_metadata(context)
    return [step for step in store.sphn_sample_processing_list[before:] if isinstance(step, SDPIStaining)]


def antibody_warnings(caplog) -> list[str]:
    """The warnings other than the one for the missing collection date (the test slides have no collection step)"""
    return [record.message for record in caplog.records if record.levelno >= logging.WARNING and "collection step" not in record.message]


def code_of(code: SPHNCode | None) -> tuple[str, str] | None:
    return None if code is None else (code.has_coding_system_and_version, code.has_identifier)


def protein(context: Context, accession: str, name: str | None = None) -> SPHNProtein:
    schema = context.data_store.sphn_schema
    return SPHNProtein(sphn_schema=schema, has_code=SPHNCode(sphn_schema=schema, has_coding_system_and_version="UniProtKB",
                                                             has_identifier=accession, has_name=name))


# -----------------------------------------------------------------------------------------------------------------
# The marker table
# -----------------------------------------------------------------------------------------------------------------


def test_marker_table():
    accessions = {protein for _, protein in DataConverter.staining_marker_2_protein.values()}
    assert all(len(accession) == 6 and accession[0] in "OPQ" for accession in accessions)
    assert DataConverter.staining_immunostain_codes <= set(DataConverter.staining_marker_2_protein)
    assert all(system == system.upper() for system, _ in DataConverter.staining_marker_2_protein)
    assert not set(DataConverter.staining_marker_without_target) & set(DataConverter.staining_marker_2_protein)


def test_parse_marker_items():
    step = parse_specimen_step(channel_step(**CD8A_STEP))
    assert step.component_code_list == [("NCIt", "C104109", "CD8a")]
    assert step.component_text_list == ["CD8a"]
    assert step.staining_technique == ("SNOMED", "406858009", "Fluorescent staining")
    assert (step.clone, step.manufacturer_name, step.brand_name) == ("AMC908", "eBioscience/Thermo Fisher", "50-0008-82")
    assert ("Channel", "1") in step.not_stored_list and ("Using Fluorophore", "Alexa Fluor 488") in step.not_stored_list


# -----------------------------------------------------------------------------------------------------------------
# Antibodies from the staining steps
# -----------------------------------------------------------------------------------------------------------------


def test_rrid_with_clone_and_vendor(sdpi_snomed_context, caplog):
    with caplog.at_level(logging.WARNING):
        [staining] = read_slide(sdpi_snomed_context, channel_step(**CD8A_STEP))
    [antibody] = staining.has_antibody_list
    assert antibody.has_target == protein(sdpi_snomed_context, "P01732", "CD8a")
    assert code_of(antibody.has_product_code) == ("RRID", "AB_2574149")
    assert antibody.has_product_code.has_name == "CD8a Monoclonal Antibody (AMC908), eFluor 660, eBioscience"
    assert (antibody.has_clone, antibody.has_vendor_name, antibody.has_identifier) == ("AMC908", "eBioscience/Thermo Fisher", "50-0008-82")
    # The Staining Technique gives the code
    assert code_of(staining.has_code) == ("SNOMED", "406858009")
    assert antibody_warnings(caplog) == []


def test_loinc_immunostain(sdpi_context, caplog):
    with caplog.at_level(logging.WARNING):
        [staining] = read_slide(sdpi_context, immunostain_step(("LN", "33054-8", "BCL2 Ag Immune stain")))
    assert code_of(staining.has_code) == ("SNOMED", "13269000")
    [antibody] = staining.has_antibody_list
    assert antibody.has_target == protein(sdpi_context, "P10415", "BCL2")
    assert (antibody.has_product_code, antibody.has_clone, antibody.has_vendor_name, antibody.has_identifier) == (None, None, None, None)
    assert "no SNOMED CT staining method" not in caplog.text


def test_private_immunostain_code(sdpi_context):
    [staining] = read_slide(sdpi_context, immunostain_step(("99PMP", "315003", "IRF4/MUM1 Ag Immune stain")))
    assert staining.has_antibody_list[0].has_target.has_code.has_identifier == "Q15306"


def test_antibody_substance_without_product(sdpi_snomed_context):
    # HTA12_1: an NCIt antibody concept in Using substance and the marker in Component investigated
    [staining] = read_slide(sdpi_snomed_context, channel_step(("SCT", "44706009", "CD3"), "CD3",
                                                              substance=("NCIt", "C112883", "Anti-CD3 Monoclonal Antibody")))
    [antibody] = staining.has_antibody_list
    assert antibody.has_target.has_code.has_identifier == "P07766"
    assert antibody.has_product_code is None


def test_marker_not_in_the_table(sdpi_snomed_context, caplog):
    with caplog.at_level(logging.WARNING):
        [staining] = read_slide(sdpi_snomed_context, channel_step(("SCT", "5404007", "CD45RA"), "CD45RA",
                                                                  substance=("NCIt", "C158687", "Anti-CD45RA Monoclonal Antibody")))
    assert staining.has_antibody_list is None
    assert "the marker CD45RA (SNOMED 5404007) 'CD45RA' is not in the marker table" in caplog.text
    assert code_of(staining.has_code) == ("SNOMED", "406858009")


@pytest.mark.parametrize("marker, text, substance", [
    (("SCT", "146671000146103", "Rat protein"), "Rat-IgG", ("RRID", "AB_2535794", "Donkey anti-Rat IgG (H+L) Secondary AB, Alexa Fluor 488")),
    (("SCT", "24851008", "DNA"), "DNA", ("RRID", "AB_10626776", "Hoechst 33342")),
])
def test_secondary_antibody_and_hoechst_are_only_logged(sdpi_context, caplog, marker, text, substance):
    with caplog.at_level(logging.INFO):
        [staining] = read_slide(sdpi_context, channel_step(marker, text, substance=substance, manufacturer="Thermo Fisher"))
    assert staining.has_antibody_list is None
    assert "no SDPI Antibody" in caplog.text
    assert not any(record.levelno >= logging.WARNING and "Antibody" in record.message for record in caplog.records)


def test_marker_without_one_protein_gives_a_warning(sdpi_context, caplog):
    with caplog.at_level(logging.WARNING):
        [staining] = read_slide(sdpi_context, channel_step(("SCT", "259987000", "Cytokeratin"), "Pan-Cytokeratin",
                                                           substance=("RRID", "AB_11217482", "Pan Cytokeratin Monoclonal AB (AE1/AE3)")))
    assert staining.has_antibody_list is None
    assert "a cytokeratin cocktail, not one protein, no SDPI Antibody" in caplog.text


def test_marker_without_antibody_is_not_guessed(sdpi_snomed_context, caplog):
    # 7 channels of HTA12_1: a marker in the table and "Fluorescent staining", but no antibody
    with caplog.at_level(logging.WARNING):
        [staining] = read_slide(sdpi_snomed_context, channel_step(("NCIt", "C104064", "CD163"), "CD163"))
    assert staining.has_antibody_list is None
    assert code_of(staining.has_code) == ("SNOMED", "406858009")
    assert antibody_warnings(caplog) == []


@pytest.mark.parametrize("text, accession", [("Lamin B1", "P20700"), ("LAMIN B1", "P20700"), ("Lamin A", None)])
def test_lamin_needs_the_text(sdpi_context, text, accession):
    [staining] = read_slide(sdpi_context, channel_step(("NCIt", "C17307", "Lamin"), text, substance=("RRID", "AB_2728786", "Anti-Lamin B1")))
    if accession is None:
        assert staining.has_antibody_list is None
    else:
        assert staining.has_antibody_list[0].has_target.has_code.has_identifier == accession


def test_eber_probe(sdpi_context, caplog):
    with caplog.at_level(logging.WARNING):
        [staining] = read_slide(sdpi_context, immunostain_step(("LN", "68466-2", "Epstein-Barr virus-encoded RNA (EBER) probe")))
    assert staining.has_code is None and staining.has_antibody_list is None
    assert "with the probe ['EBER']" in caplog.text and "no SDPI Probe" in caplog.text
    assert "no SNOMED CT staining method (only" not in caplog.text


def test_staining_technique_that_is_not_a_staining_method(sdpi_snomed_context, caplog):
    with caplog.at_level(logging.WARNING):
        [staining] = read_slide(sdpi_snomed_context, channel_step(("NCIt", "C104064", "CD163"), "CD163",
                                                                  technique=("SCT", "703857004", "Staining technique")))
    assert staining.has_code is None
    assert "is not a staining method of the SDPI Staining" in caplog.text


def test_the_same_antibody_on_two_slides_is_one_antibody(sdpi_context):
    store = sdpi_context.data_store
    [first] = read_slide(sdpi_context, channel_step(**CD8A_STEP), container_identifier="S1", specimen_identifier="X1")
    [second] = read_slide(sdpi_context, channel_step(**CD8A_STEP), container_identifier="S2", specimen_identifier="X2")
    assert first is not second
    assert first.has_antibody_list[0] is second.has_antibody_list[0]
    assert len(store.sdpi_antibody_list) == 1


def test_different_products_are_two_antibodies(sdpi_context):
    # HTA7_940 has Ki-67 twice, with two clones
    store = sdpi_context.data_store
    ki67 = ("UMLS", "C0208804", "KI67")
    stainings = read_slide(sdpi_context,
                           channel_step(ki67, "Antigen Ki67", substance=("RRID", "AB_2687824", "Ki-67 (D3B5)"), clone="D3B5", channel="9"),
                           channel_step(ki67, "Antigen Ki67", substance=("RRID", "AB_11220088", "Ki-67 (20Raj1)"), clone="20Raj1", channel="34"))
    assert len(stainings) == 2
    assert len(store.sdpi_antibody_list) == 2
    assert {antibody.has_target.has_code.has_identifier for antibody in store.sdpi_antibody_list} == {"P46013"}


def test_staining_json_with_antibody(sdpi_snomed_context):
    [staining] = read_slide(sdpi_snomed_context, channel_step(**CD8A_STEP))
    content = {}
    staining.get_json_dict(content)
    [written] = content["sdpi:Staining"]
    [antibody] = written["sdpi:hasAntibody"]
    assert list(antibody) == ["id", "sdpi:hasClone", "sphn:hasIdentifier", "sphn:hasProductCode", "sdpi:hasTarget", "sdpi:hasVendorName"]
    assert antibody["sphn:hasProductCode"]["sphn:hasCodingSystemAndVersion"] == "RRID"
    assert antibody["sphn:hasProductCode"]["sphn:hasIdentifier"] == "AB_2574149"
    target = antibody["sdpi:hasTarget"]
    assert target["target_concept"] == SPHN.Protein
    assert target["sphn:hasCode"]["sphn:hasCodingSystemAndVersion"] == "UniProtKB"
    assert target["sphn:hasCode"]["sphn:hasIdentifier"] == "P01732"
    assert "sdpi:Antibody" not in content and "sphn:Protein" not in content
    assert list(written).index("sdpi:hasAntibody") < list(written).index("sphn:hasCode")


# -----------------------------------------------------------------------------------------------------------------
# The concept classes
# -----------------------------------------------------------------------------------------------------------------


def test_protein_needs_a_uniprot_code(sdpi_context):
    schema = sdpi_context.data_store.sphn_schema
    with pytest.raises(ValidationError):
        SPHNProtein(sphn_schema=schema, has_code=SPHNCode(sphn_schema=schema, has_coding_system_and_version="SNOMED", has_identifier="31001006"))
    with pytest.raises(ValidationError):
        SPHNProtein(sphn_schema=schema)


def test_antibody_checks(sdpi_context, context):
    schema = sdpi_context.data_store.sphn_schema
    target = protein(sdpi_context, "P34810")
    with pytest.raises(ValidationError):
        SDPIAntibody(sphn_schema=schema)
    with pytest.raises(ValidationError):
        SDPIAntibody(sphn_schema=schema, has_target=target,
                     has_product_code=SPHNCode(sphn_schema=schema, has_coding_system_and_version="UniProtKB", has_identifier="P34810"))
    with pytest.raises(ValidationError):
        SDPIAntibody(sphn_schema=schema, has_target=target, has_clone=" ")
    with pytest.raises(ValidationError):
        SDPIAntibody(sphn_schema=context.data_store.sphn_schema, has_target=protein(context, "P34810"))


def test_antibody_equality(sdpi_context):
    schema = sdpi_context.data_store.sphn_schema
    first = SDPIAntibody(sphn_schema=schema, has_target=protein(sdpi_context, "P34810"), has_clone="KP1")
    assert first == SDPIAntibody(sphn_schema=schema, has_target=protein(sdpi_context, "P34810"), has_clone="KP1")
    assert first != SDPIAntibody(sphn_schema=schema, has_target=protein(sdpi_context, "P34810"), has_clone="PG-M1")
    assert first != SDPIAntibody(sphn_schema=schema, has_target=protein(sdpi_context, "P01732"), has_clone="KP1")
    assert SDPI.Antibody is not None


def test_staining_antibody_list_checks(sdpi_context):
    store = sdpi_context.data_store
    common = {"sphn_schema": store.sphn_schema, "has_source_system_list": [store.sphn_source_system]}
    with pytest.raises(ValidationError):
        SDPIStaining(**common, has_antibody_list=[])
    antibody = SDPIAntibody(sphn_schema=store.sphn_schema, has_target=protein(sdpi_context, "P34810"))
    other = SDPIAntibody(sphn_schema=store.sphn_schema, has_target=protein(sdpi_context, "P01732"))
    assert SDPIStaining(**common, has_antibody_list=[antibody]) == SDPIStaining(**common, has_antibody_list=[antibody])
    assert SDPIStaining(**common, has_antibody_list=[antibody]) != SDPIStaining(**common, has_antibody_list=[other])
    assert SDPIStaining(**common, has_antibody_list=[antibody]) != SDPIStaining(**common)
