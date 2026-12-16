"""The SPHN Intent of the imaging procedure (dicom_intent_reader): from the reason codes and texts, the descriptions and the
Code Meanings of the procedure. Uses the SNOMED CT terminology when it is configured, else the built-in table."""
import pytest
from pydicom import Dataset
from pydicom.sequence import Sequence
from synthetic import code_item, dataset

from dicom2sphn.dicom_intent_reader import (
    create_sphn_intent_for_procedure,
    get_intent_candidates_from_dicom,
)

DIAGNOSTIC, THERAPEUTIC, COMBINED, GUIDANCE = "261004008", "262202000", "1279505009", "429892002"
SCREENING, PREVENTIVE, STAGING = "360156006", "129428001", "373825000"


@pytest.fixture
def intent_context(make_context, snomed_terminology_or_none):
    return make_context(ucum=False, snomed=snomed_terminology_or_none)


def reason(performed=None, requested_codes=None, requested_text=None) -> Dataset:
    """An instance with the Reason for Performed Procedure Code Sequence and/or a Request Attributes item"""
    d = Dataset()
    if performed:
        d.ReasonForPerformedProcedureCodeSequence = Sequence([code_item(*c) for c in performed])
    if requested_codes is not None or requested_text is not None:
        r = Dataset()
        if requested_codes:
            r.ReasonForRequestedProcedureCodeSequence = Sequence([code_item(*c) for c in requested_codes])
        if requested_text is not None:
            r.ReasonForTheRequestedProcedure = requested_text
        d.RequestAttributesSequence = Sequence([r])
    return d


def described(**attributes) -> Dataset:
    """An instance with descriptions and code sequences of the procedure"""
    d = Dataset()
    for keyword, value in attributes.items():
        if keyword in ("ProcedureCodeSequence", "PerformedProtocolCodeSequence"):
            setattr(d, keyword, Sequence([code_item(*value)]))
        elif keyword == "RequestedProcedureDescriptionInRequest":
            d.RequestAttributesSequence = Sequence([dataset(RequestedProcedureDescription=value)])
        elif keyword in ("RequestedProcedureCodeSequence", "ScheduledProtocolCodeSequence"):
            d.RequestAttributesSequence = Sequence([dataset(**{keyword: Sequence([code_item(*value)])})])
        else:
            setattr(d, keyword, value)
    return d


def intent_code(context, instances: list[Dataset]) -> str | None:
    store = context.data_store
    store.intent_candidate_list = None
    store.intent_checked_text_list = None
    for d in instances:
        get_intent_candidates_from_dicom(d, context)
    intent = create_sphn_intent_for_procedure(context)
    if intent is None:
        return None
    intent.get_json_dict()
    return intent.has_code.has_identifier


@pytest.mark.parametrize(("instances", "expected"), [
    # Codes
    pytest.param([reason(performed=[("SCT", DIAGNOSTIC, "Diagnostic intent")])], DIAGNOSTIC, id="performed SCT diagnostic"),
    pytest.param([reason(performed=[("SCT", "363676003", "Palliative")])], "363676003", id="performed SCT palliative (other intent)"),
    pytest.param([reason(performed=[("SCT", "363675004", "Intents")])], None, id="performed SCT intents root: not allowed"),
    pytest.param([reason(requested_codes=[("SCT", "59282003", "Pulmonary embolism")])], None,
                 id="requested SCT disorder code, meaning without keyword"),
    pytest.param([reason(requested_codes=[("SCT", "59282003", "Suspected pulmonary embolism")])], DIAGNOSTIC,
                 id="requested SCT disorder code, meaning 'Suspected pulmonary embolism'"),
    pytest.param([reason(requested_codes=[("99LOCAL", "X1", "Screening mammography")])], SCREENING,
                 id="requested local code, meaning 'Screening mammography'"),
    pytest.param([reason(requested_codes=[("SCT", GUIDANCE, "Guidance intent")])], GUIDANCE, id="requested SCT guidance"),
    # Selection over several instances and sources
    pytest.param([reason(performed=[("SCT", DIAGNOSTIC, "Diagnostic intent")]), reason(requested_text="therapeutic")], COMBINED,
                 id="performed diagnostic and requested therapeutic: combined"),
    pytest.param([reason(requested_text="R/O mass"), reason(requested_text="Staging")], STAGING, id="diagnostic and staging: staging (more specific)"),
    pytest.param([reason(requested_codes=[("SCT", GUIDANCE, "Guidance intent")]), reason(performed=[("SCT", SCREENING, "Screening")])], SCREENING,
                 id="performed screening beats requested guidance (source rank)"),
    pytest.param([reason(requested_text="Screening"), reason(requested_codes=[("SCT", GUIDANCE, "Guidance intent")])], GUIDANCE,
                 id="requested code guidance beats requested text screening"),
    pytest.param([reason(performed=[("SCT", "360271000", "Prophylaxis")]), reason(requested_text="?PE")], COMBINED,
                 id="prophylaxis and diagnostic: combined (prophylaxis is therapeutic)"),
    pytest.param([reason(performed=[("SCT", DIAGNOSTIC, "Diagnostic intent")]), reason(requested_text="CT-guided biopsy")], GUIDANCE,
                 id="performed diagnostic and requested text guidance: guidance (over source rank)"),
    pytest.param([reason(requested_text="R/O abscess, therapeutic drainage"), reason(performed=[("SCT", GUIDANCE, "Guidance intent")])], GUIDANCE,
                 id="combined (requested text) and guidance (performed code): guidance by source rank"),
    pytest.param([reason(requested_text="CT-guided therapeutic drainage")], THERAPEUTIC, id="guidance text and therapeutic text: the first found"),
    pytest.param([reason(requested_text="R/O PE")] * 5, DIAGNOSTIC, id="same intent in many instances"),
    # Descriptions and Code Meanings of the procedure (ranks 3 and 4)
    pytest.param([described(StudyDescription="MG SCREENING BILATERAL")], SCREENING, id="StudyDescription"),
    pytest.param([described(PerformedProcedureStepDescription="DIGITAL BILAT SCREENING MAMMO")], SCREENING, id="PerformedProcedureStepDescription"),
    pytest.param([described(RequestedProcedureDescription="CT guided drainage")], GUIDANCE, id="RequestedProcedureDescription (top level)"),
    pytest.param([described(RequestedProcedureDescriptionInRequest="Screening mammo")], SCREENING,
                 id="RequestedProcedureDescription in Request Attributes"),
    pytest.param([described(ProcedureCodeSequence=("LOCAL", "CTBX", "CT BIOPSY LUNG OR MEDIASTINUM RIGHT"))], GUIDANCE,
                 id="ProcedureCodeSequence meaning"),
    pytest.param([described(PerformedProtocolCodeSequence=("LOCAL", "P1", "Lung screening low dose"))], SCREENING,
                 id="PerformedProtocolCodeSequence meaning"),
    pytest.param([described(RequestedProcedureCodeSequence=("LOCAL", "R1", "Staging PET"))], STAGING, id="RequestedProcedureCodeSequence meaning"),
    pytest.param([described(ScheduledProtocolCodeSequence=("LOCAL", "S1", "Therapeutic embolization"))], THERAPEUTIC,
                 id="ScheduledProtocolCodeSequence meaning"),
    pytest.param([described(ProcedureCodeSequence=("SCT", "24623002", "Screening mammography"))], SCREENING, id="SNOMED CT procedure meaning"),
    pytest.param([described(StudyDescription="CT CHEST", PerformedProcedureStepDescription="CT CHEST")], None, id="plain description: none"),
    pytest.param([described(StudyDescription="post-biopsy follow-up")], None, id="post-biopsy follow-up: none"),
    pytest.param([described(StudyDescription="MRI nach Biopsie")], None, id="MRI nach Biopsie: none"),
    pytest.param([described(StudyDescription="Biopsie Leber CT")], GUIDANCE, id="Biopsie Leber CT: guidance"),
    pytest.param([reason(requested_text="Screening"), described(StudyDescription="CT guided biopsy")], SCREENING,
                 id="reason (rank 2) screening beats description (rank 4) guidance"),
    pytest.param([reason(requested_text="therapeutic"), described(StudyDescription="Staging")], COMBINED,
                 id="reason therapeutic and description staging: combined"),
    pytest.param([described(StudyDescription="Screening", ProcedureCodeSequence=("LOCAL", "X", "US guided"))], GUIDANCE,
                 id="description screening and code meaning guidance: guidance by rank 3"),
    pytest.param([described(StudyDescription="MG SCREENING BILATERAL")] * 200, SCREENING, id="same description in 200 instances"),
    pytest.param([reason(requested_codes=[], requested_text=None)], None, id="empty request item"),
    pytest.param([Dataset()], None, id="no attributes"),
])
def test_intent(intent_context, instances, expected):
    assert intent_code(intent_context, instances) == expected


@pytest.mark.parametrize(("text", "expected"), [
    ("R/O PE", DIAGNOSTIC), ("r/o pneumonia", DIAGNOSTIC), ("rule out fracture", DIAGNOSTIC), ("exclude appendicitis", DIAGNOSTIC),
    ("?PE", DIAGNOSTIC), ("? appendicitis", DIAGNOSTIC), ("(?PE)", DIAGNOSTIC), ("Pneumonia?", DIAGNOSTIC), ("pneumonia ?", DIAGNOSTIC),
    ("V.a. Pneumonie", DIAGNOSTIC), ("Verdacht auf Lungenembolie", DIAGNOSTIC), ("Ausschluss Fraktur", DIAGNOSTIC), ("DD Abszess", DIAGNOSTIC),
    ("sospetto embolia", DIAGNOSTIC), ("suspicion de fracture", DIAGNOSTIC), ("susp. Metastasen", DIAGNOSTIC),
    ("Diagnostic CT", DIAGNOSTIC), ("Staging Lungenkarzinom", STAGING), ("diagnostic staging", STAGING),
    ("CT-guided biopsy", GUIDANCE), ("CT-gesteuerte Punktion", GUIDANCE), ("CT gesteuert Punktion", GUIDANCE),
    ("Screening", SCREENING), ("dépistage cancer du sein", SCREENING), ("preventive check", PREVENTIVE), ("prophylactic", PREVENTIVE),
    ("therapeutic drainage", THERAPEUTIC), ("R/O abscess, therapeutic drainage", COMBINED),
    ("Lung nodule follow-up", None), ("post-therapy follow-up", None), ("treatment response", None),
    ("Th?rax", None), ("Th?rax ?PE", None),
    ("?berweisung Thorax", DIAGNOSTIC),   # Known limitation: a first letter that was not decoded looks like a question
    ("Router check", None), ("ADD-on", None), ("Middle lobe", None), ("ODD finding", None),
    ("Guidance for diagnostic biopsy", GUIDANCE), ("R/O malignancy, CT-guided biopsy", GUIDANCE), ("Staging, ultrasound-guided FNA", GUIDANCE),
])
def test_intent_from_requested_text(intent_context, text, expected):
    assert intent_code(intent_context, [reason(requested_text=text)]) == expected
