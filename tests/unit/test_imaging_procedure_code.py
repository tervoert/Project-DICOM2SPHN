"""The codes of the SPHN ImagingProcedure (dicom_imaging_procedure_code_reader): the DICOM procedure and protocol codes, and the
codes from the modalities. With the SNOMED CT terminology, codes are checked, and more general codes are removed (pruning)."""
import pytest
from pydicom import Dataset
from pydicom.sequence import Sequence
from synthetic import code_item, dataset

from dicom2sphn.dicom_imaging_procedure_code_reader import (
    create_sphn_imaging_procedure_code_list,
    get_imaging_procedure_code_candidates_from_dicom,
    get_modality_based_imaging_procedure_codes_from_dicomweb_response,
    update_sphn_imaging_procedure_code_list,
)
from dicom2sphn.sphn_concepts.sphn_imaging_procedure import SPHNImagingProcedure

MR, CT, PT, BREAST, PET_CT, CT_CHEST = "113091000", "77477000", "82918005", "241615005", "443271005", "169069000"


@pytest.fixture
def procedure_context(make_context, snomed_terminology_or_none):
    return make_context(ucum=False, snomed=snomed_terminology_or_none)


def instance(pcs=None, requested=None, performed=None, scheduled=None) -> Dataset:
    d = Dataset()
    if pcs:
        d.ProcedureCodeSequence = Sequence([code_item(*c) for c in pcs])
    if performed:
        d.PerformedProtocolCodeSequence = Sequence([code_item(*c) for c in performed])
    if requested or scheduled:
        r = Dataset()
        if requested:
            r.RequestedProcedureCodeSequence = Sequence([code_item(*c) for c in requested])
        if scheduled:
            r.ScheduledProtocolCodeSequence = Sequence([code_item(*c) for c in scheduled])
        d.RequestAttributesSequence = Sequence([r])
    return d


def modality_codes(context, modalities: list[str]):
    if not modalities:
        return None
    ds = dataset(ModalitiesInStudy=modalities if len(modalities) > 1 else modalities[0])
    return get_modality_based_imaging_procedure_codes_from_dicomweb_response(ds, context)


def procedure_codes(context, modalities: list[str], instances: list[Dataset]):
    store = context.data_store
    store.imaging_procedure_code_candidate_list = None
    store.modality_based_imaging_procedure_code_list = modality_codes(context, modalities)
    for d in instances:
        get_imaging_procedure_code_candidates_from_dicom(d, context)
    lst = create_sphn_imaging_procedure_code_list(context)
    return None if lst is None else [c.has_identifier for c in lst]


# (modalities, instances, expected with SNOMED CT, expected without SNOMED CT or None if the same)
@pytest.mark.parametrize(("modalities", "instances", "expected", "expected_without_snomed"), [
    pytest.param(["MR"], [Dataset()], [MR], None, id="modality MR only"),
    pytest.param(["PT", "CT"], [Dataset()], [PT, CT], None, id="modalities PT and CT"),
    pytest.param(["OT"], [Dataset()], None, None, id="modality OT (no code), no DICOM codes: no procedure code"),
    pytest.param([], [Dataset()], None, None, id="no modality, no DICOM codes: no procedure code"),
    pytest.param(["MR"], [instance(pcs=[("SCT", BREAST, "MRI breast")])], [BREAST], [BREAST, MR], id="breast MRI replaces modality MR"),
    pytest.param(["PT", "CT"], [instance(pcs=[("SCT", PET_CT, "PET-CT FDG")])], [PET_CT], [PET_CT, PT, CT], id="PET/CT replaces PT and CT"),
    pytest.param(["PT", "CT"], [instance(pcs=[("SCT", CT_CHEST, "CT chest")])], [CT_CHEST, PT], [CT_CHEST, PT, CT],
                 id="CT chest with PT and CT: CT chest and PET"),
    pytest.param(["MR"], [instance(pcs=[("SCT", "363679005", "Imaging")])], [MR], ["363679005", MR],
                 id="general Imaging and modality MR: MR (more specific)"),
    pytest.param(["MR"], [instance(pcs=[("LN", "24590-2", "MR Brain")])], [MR], None, id="LOINC code not used"),
    pytest.param(["CT"], [instance(pcs=[("99LOCAL", "CTTHX", "CT Thorax")])], [CT], None, id="local code not used"),
    pytest.param(["CT"], [instance(pcs=[("SCT", "59282003", "Pulmonary embolism")])], [CT], ["59282003", CT], id="SCT disorder not used"),
    pytest.param(["CT"], [instance(pcs=[("SCT", "71388002", "Procedure")])], [CT], ["71388002", CT], id="SCT non-imaging procedure not used"),
    pytest.param([], [instance(pcs=[("SRT", "P5-B0000", "Ultrasound")])], ["16310003"], None, id="SRT code converted"),
    pytest.param(["OT"], [instance(pcs=[("SCT", BREAST, "MRI breast")])], [BREAST], None, id="no modality code, DICOM code: procedure code"),
    pytest.param(["MR"], [instance(requested=[("SCT", BREAST, "MRI breast")])], [BREAST], [BREAST, MR], id="requested procedure code"),
    pytest.param(["CT"], [instance(performed=[("SCT", CT_CHEST, "CT chest protocol")])], [CT_CHEST], [CT_CHEST, CT],
                 id="performed protocol SCT imaging code"),
    pytest.param(["CT"], [instance(performed=[("99PROT", "P12", "Chest routine")])], [CT], None, id="performed protocol local code not used"),
    pytest.param(["CT"], [instance(scheduled=[("SCT", CT_CHEST, "CT chest")])], [CT_CHEST], [CT_CHEST, CT], id="scheduled protocol SCT imaging code"),
    pytest.param(["MR"], [instance(pcs=[("SCT", BREAST, "a")], requested=[("SCT", BREAST, "b")])], [BREAST], [BREAST, MR],
                 id="same code in PCS and requested: once"),
    pytest.param(["PT", "CT"], [instance(performed=[("SCT", CT_CHEST, "x")]), instance(pcs=[("SCT", PET_CT, "y")])],
                 [PET_CT, CT_CHEST], [PET_CT, CT_CHEST, PT, CT], id="codes from several instances"),
    pytest.param(["MR"], [instance(scheduled=[("SCT", CT_CHEST, "x")]), instance(pcs=[("SCT", BREAST, "y")])],
                 [BREAST, CT_CHEST], [BREAST, CT_CHEST, MR], id="order: PCS before protocol before modality"),
])
def test_procedure_codes(procedure_context, modalities, instances, expected, expected_without_snomed):
    if procedure_context.snomed_ct is None and expected_without_snomed is not None:
        expected = expected_without_snomed
    assert procedure_codes(procedure_context, modalities, instances) == expected


def test_description(procedure_context):
    """The SNOMED CT label with the terminology, else the Code Meaning"""
    procedure_codes(procedure_context, [], [instance(pcs=[("SCT", BREAST, "MRI breast")])])
    name = create_sphn_imaging_procedure_code_list(procedure_context)[0].has_name
    expected = "| Magnetic resonance imaging of breast (procedure) |" if procedure_context.snomed_ct else "| MRI breast |"
    assert name == expected


def test_update_at_the_end_of_the_study(procedure_context, sphn_schema):
    """The procedure is created with the modality code at the first instance; a later instance has a more specific code"""
    store = procedure_context.data_store
    store.imaging_procedure_code_candidate_list = None
    store.modality_based_imaging_procedure_code_list = modality_codes(procedure_context, ["MR"])
    procedure = SPHNImagingProcedure.model_construct(sphn_schema=sphn_schema, has_code_list=create_sphn_imaging_procedure_code_list(procedure_context))
    store.sphn_imaging_procedure = procedure
    first_ids = [c.id for c in procedure.has_code_list]

    update_sphn_imaging_procedure_code_list(procedure_context)
    assert [c.id for c in procedure.has_code_list] == first_ids, "without new codes, the same SPHN Codes are kept"

    get_imaging_procedure_code_candidates_from_dicom(instance(pcs=[("SCT", BREAST, "MRI breast")]), procedure_context)
    update_sphn_imaging_procedure_code_list(procedure_context)
    expected = [BREAST] if procedure_context.snomed_ct else [BREAST, MR]
    assert [c.has_identifier for c in procedure.has_code_list] == expected
    for c in procedure.has_code_list:
        c.get_json_dict()
