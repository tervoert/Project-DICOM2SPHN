"""
Tests of the SDPI Antibody and the SPHN Protein (step 10 part B and step 11 of docs/SDPI-Implementation-Brief.md): the
marker and antibody content items of the staining steps, the marker table, the staining code of immunostains and
fluorescent stainings, unstained slides, and the concept classes. The steps are modelled on the IDC files HTAN-HMS
(HTA7_940), HTAN-WUSTL (HTA12_1), HTAN-OHSU (HTA9_1), CGCI-HTMCP (HTMCP-01-16-00266, HTMCP-02-06-01032,
HTMCP-03-06-02026) and CMB (MSB-04347, MSB-00440).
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
    # Every immunostain has a target, a reason for none, or is one of the immunostains without a target (step 11)
    without_target = {("LN", "10442-2"), ("LN", "29603-8"), ("LN", "50309-4"), ("UMLS", "C4317108")}
    assert DataConverter.staining_immunostain_codes <= set(DataConverter.staining_marker_2_protein) \
        | set(DataConverter.staining_marker_without_target) | without_target
    assert DataConverter.staining_immunostain_codes_without_marker <= DataConverter.staining_immunostain_codes
    assert set(DataConverter.staining_immunostain_clone) <= DataConverter.staining_immunostain_codes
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
# Step 11: immunostains, unstained slides and antibodies in the new IDC slides
# -----------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("substance, accession", [
    (("LN", "10519-7", "Vimentin Ag Immune stain"), "P08670"),
    (("LN", "40556-3", "Estrogen receptor Ag Immune stain"), "P03372"),
    (("LN", "40557-1", "Progesterone receptor Ag Immune stain"), "P06401"),
    (("99PMP", "315002", "p63 Ag Immune stain"), "Q9H3D4"),
    (("LN", "40564-7", "Thyroid transcription factor 1 Ag Immune stain"), "P43699"),
    (("LN", "10514-8", "Synaptophysin Ag Immune stain"), "P08247"),
    (("LN", "10472-9", "Chromogranin Ag Immune stain"), "P10645"),
    (("LN", "49556-4", "p16INK4a Ag Immune stain"), "P42771"),
    (("LN", "10469-5", "Carcinoembryonic Ag Immune stain"), "P06731"),
])
def test_new_immunostains(sdpi_context, caplog, substance, accession):
    with caplog.at_level(logging.WARNING):
        [staining] = read_slide(sdpi_context, immunostain_step(substance))
    assert code_of(staining.has_code) == ("SNOMED", "13269000")
    [antibody] = staining.has_antibody_list
    assert antibody.has_target.has_code.has_identifier == accession
    assert antibody_warnings(caplog) == []


def test_immunostain_without_a_target_gets_a_code(sdpi_context, caplog):
    # CD56 of other CGCI patients: an immunostain, but not in the marker table
    with caplog.at_level(logging.WARNING):
        [staining] = read_slide(sdpi_context, immunostain_step(("LN", "10442-2", "CD56 Ag Immune stain")))
    assert code_of(staining.has_code) == ("SNOMED", "13269000")
    assert staining.has_antibody_list is None
    assert "the marker CD56 Ag Immune stain (LN 10442-2) is not in the marker table" in caplog.text


def test_immunostain_that_names_no_marker(sdpi_context, caplog):
    # MSB-04347
    with caplog.at_level(logging.WARNING):
        [staining] = read_slide(sdpi_context, immunostain_step(("UMLS", "C4317108", "Immunohistochemical stain")))
    assert code_of(staining.has_code) == ("SNOMED", "13269000")
    assert staining.has_antibody_list is None
    assert "Immunohistochemical stain (UMLS C4317108)" in caplog.text and "the marker is missing" in caplog.text
    assert "not in the marker table" not in caplog.text


def test_p40_gets_a_code_and_no_antibody(sdpi_context, caplog):
    with caplog.at_level(logging.WARNING):
        [staining] = read_slide(sdpi_context, immunostain_step(("LN", "99086-1", "p40 Ag Immune stain")))
    assert code_of(staining.has_code) == ("SNOMED", "13269000")
    assert staining.has_antibody_list is None
    assert "the ΔNp63 form of p63" in caplog.text and "no SDPI Antibody" in caplog.text


def test_none_used_gives_no_staining(sdpi_context, caplog):
    # MSB-00440: an unstained slide
    store = sdpi_context.data_store
    with caplog.at_level(logging.INFO):
        stainings = read_slide(sdpi_context, immunostain_step(("SCT", "262001002", "None used")))
    assert stainings == []
    assert store.sphn_imaging_series.has_slide is not None
    assert "the slide is not stained: no SDPI Staining" in caplog.text
    assert antibody_warnings(caplog) == []


def test_none_used_with_another_substance_gives_a_staining(sdpi_context):
    step = specimen_step("X1", STAINING, code_content_item(USING_SUBSTANCE_NAME, ("SCT", "262001002", "None used")),
                         code_content_item(USING_SUBSTANCE_NAME, ("LN", "10519-7", "Vimentin Ag Immune stain")))
    [staining] = read_slide(sdpi_context, step)
    assert code_of(staining.has_code) == ("SNOMED", "13269000")


@pytest.mark.parametrize("marker, substance, accession", [
    (("SCT", "54237000", "CD8"), ("NCIt", "C112888", "Anti-CD8 Monoclonal Antibody"), "P01732"),
    (("LN", "LP37239-8", "BCL2 Antigen"), ("NCIt", "C118801", "Anti-BCL2 Antibody"), "P10415"),
    (("NCIt", "C17069", "Estrogen Receptor"), ("NCIt", "C118805", "Anti-Estrogen Receptor Antibody"), "P03372"),
    (("NCIt", "C17319", "ERBB2"), ("NCIt", "C129670", "ERBB2 Antibody"), "P04626"),
    (("SCT", "86960007", "Epidermal growth factor-urogastrone receptor"), ("NCIt", "C122777", "EGFR Antibody"), "P00533"),
])
def test_new_antibody_substances(sdpi_snomed_context, caplog, marker, substance, accession):
    # The CyCIF series of HTA9_1
    with caplog.at_level(logging.WARNING):
        [staining] = read_slide(sdpi_snomed_context, channel_step(marker, marker[2], substance=substance))
    [antibody] = staining.has_antibody_list
    assert antibody.has_target.has_code.has_identifier == accession
    assert antibody.has_product_code is None
    assert antibody_warnings(caplog) == []


def test_anti_ds_dna_antibody_gives_a_warning(sdpi_context, caplog):
    with caplog.at_level(logging.WARNING):
        [staining] = read_slide(sdpi_context, channel_step(("SCT", "13925004", "Double stranded DNA"), "ds DNA",
                                                           substance=("NCIt", "C114565", "Anti-ds DNA Antibody")))
    assert staining.has_antibody_list is None
    assert "double-stranded DNA, not a protein" in caplog.text


def text_antibody_step(marker: tuple[str, str, str], text: str, clone: str | None, channel: str = "1"):
    """A channel of the multiplex IHC series of HTA9_1: the antibody as a text in Using substance, with a Clone"""
    items = [text_content_item(CHANNEL_NAME, channel), code_content_item(COMPONENT_NAME, marker),
             text_content_item(USING_SUBSTANCE_NAME, text), code_content_item(TECHNIQUE_NAME, FLUORESCENT_STAINING),
             text_content_item(MANUFACTURER_NAME, "Cell Signaling Technology"), text_content_item(BRAND_NAME, "13684")]
    if clone is not None:
        items.append(text_content_item(CLONE_NAME, clone))
    return specimen_step("X1", STAINING, *items)


def test_antibody_named_in_text_with_a_clone(sdpi_snomed_context, caplog):
    with caplog.at_level(logging.WARNING):
        [staining] = read_slide(sdpi_snomed_context, text_antibody_step(("NCIt", "C96024", "PD-L1"), "anti PD-L1", "E1L3N"))
    [antibody] = staining.has_antibody_list
    assert antibody.has_target.has_code.has_identifier == "Q9NZQ7"
    assert (antibody.has_clone, antibody.has_vendor_name, antibody.has_identifier) == ("E1L3N", "Cell Signaling Technology", "13684")
    assert antibody.has_product_code is None
    assert antibody_warnings(caplog) == []


@pytest.mark.parametrize("clone", ["NA", "na", None])
def test_text_without_a_clone_is_no_antibody(sdpi_snomed_context, caplog, clone):
    # The hematoxylin step of HTA9_1 has the Clone "NA"
    with caplog.at_level(logging.WARNING):
        [staining] = read_slide(sdpi_snomed_context, text_antibody_step(("NCIt", "C96024", "PD-L1"), "anti PD-L1", clone))
    assert staining.has_antibody_list is None
    assert code_of(staining.has_code) == ("SNOMED", "406858009")
    assert antibody_warnings(caplog) == []


def test_polyclonal_is_not_stored_as_clone(sdpi_context):
    [staining] = read_slide(sdpi_context, text_antibody_step(("SCT", "44706009", "CD3"), "anti CD3", "polyclonal"))
    [antibody] = staining.has_antibody_list
    assert antibody.has_target.has_code.has_identifier == "P07766"
    assert antibody.has_clone is None


def test_text_antibody_with_a_marker_not_in_the_table(sdpi_context, caplog):
    # EOMES of HTA9_1 (Clone "polyclonal"); the code here is only an example of a marker that is not in the table
    with caplog.at_level(logging.WARNING):
        [staining] = read_slide(sdpi_context, text_antibody_step(("NCIt", "C104397", "EOMES"), "anti EOMES", "polyclonal"))
    assert staining.has_antibody_list is None
    assert "the marker EOMES (NCIt C104397) is not in the marker table" in caplog.text


def test_the_two_epcam_clones_are_two_antibodies(sdpi_context):
    # HTMCP-03-06-02026: MOC-31 and Ber-EP4 on two slides; the clone comes from the code
    store = sdpi_context.data_store
    [first] = read_slide(sdpi_context, immunostain_step(("99PMP", "315001", "MOC-31 anti-EpCAM Ag Immune stain"), specimen_identifier="X1"),
                         container_identifier="S1", specimen_identifier="X1")
    [second] = read_slide(sdpi_context, immunostain_step(("LN", "47010-4", "Ber-EP4 Ag Immune stain"), specimen_identifier="X2"),
                          container_identifier="S2", specimen_identifier="X2")
    assert first.has_antibody_list[0] is not second.has_antibody_list[0]
    assert len(store.sdpi_antibody_list) == 2
    assert {antibody.has_clone for antibody in store.sdpi_antibody_list} == {"MOC-31", "Ber-EP4"}
    assert {antibody.has_target.has_code.has_identifier for antibody in store.sdpi_antibody_list} == {"P16422"}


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
