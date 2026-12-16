"""The SPHN PhysiologicState and the cardiac procedural state code of a PET frame (dicom_physiologic_state_reader), from the
Patient Physiological State Sequence. See docs/Physiologic-State.md."""
import pydicom
import pytest
from pydicom import Dataset
from pydicom.sequence import Sequence
from synthetic import code_item, dataset, multiframe, read_first_frame, read_frames

REST, STRESS = ("SNOMED", "128975004"), ("SNOMED", "432655005")


def state(*code, items: int = 1) -> Sequence:
    """A Patient Physiological State Sequence"""
    s = Dataset()
    if code:
        s.PatientPhysiologicalStateCodeSequence = Sequence([code_item(*code)])
    return Sequence([s] * items)


def fg(st: Sequence | None = None) -> Dataset:
    return Dataset() if st is None else dataset(PatientPhysiologicalStateSequence=st)


def pet(shared=None, perframe=None, n=1, top=None, enhanced=True) -> Dataset:
    if enhanced:
        d = multiframe("PT", pydicom.uid.EnhancedPETImageStorage, n, shared, perframe, Units="BQML")
    else:
        d = dataset(Modality="PT", SOPClassUID=pydicom.uid.PositronEmissionTomographyImageStorage, Units="BQML")
    if top is not None:
        d.PatientPhysiologicalStateSequence = top
    return d


def states(store):
    ps, cp = store.sphn_subject_physiologic_state, store.sphn_cardiac_procedural_state_code
    return ((ps.has_code.has_coding_system_and_version, ps.has_code.has_identifier) if ps else None,
            (cp.has_coding_system_and_version, cp.has_identifier) if cp else None)


@pytest.mark.parametrize(("ds", "expected"), [
    pytest.param(pet(shared=fg(state("SCT", "128975004", "Resting State"))), [(REST, None)], id="Shared resting (SCT)"),
    pytest.param(pet(shared=fg(state("SCT", "432655005", "Cardiac Stress State"))), [(STRESS, None)], id="Shared cardiac stress (SCT)"),
    pytest.param(pet(shared=fg(state("DCM", "109092", "Reinjection State"))), [(None, ("DCM", "109092"))], id="Shared reinjection (DCM 109092)"),
    pytest.param(pet(shared=fg(state("DCM", "109093", "Redistribution State"))), [(None, ("DCM", "109093"))],
                 id="Shared redistribution (DCM 109093)"),
    pytest.param(pet(shared=fg(state("DCM", "109094", "Delayed Redistribution State"))), [(None, ("DCM", "109094"))],
                 id="Shared delayed redistribution (DCM 109094)"),
    pytest.param(pet(shared=fg(state("SRT", "F-01604", "Resting State"))), [(REST, None)], id="legacy SRT F-01604 resting"),
    pytest.param(pet(shared=fg(state("SNM3", "F-01604", "Resting State"))), [(REST, None)], id="legacy SNM3 F-01604 resting"),
    pytest.param(pet(shared=fg(state("DCM", "109091", "Cardiac Stress State"))), [(STRESS, None)], id="legacy DCM 109091 cardiac stress"),
    pytest.param(pet(shared=fg(state("SCT", "128976003", "Exercise state"))), [(None, None)], id="unknown code: none"),
    pytest.param(pet(shared=fg(state("99LOCAL", "REST", "Rest"))), [(None, None)], id="local code: none"),
    pytest.param(pet(shared=fg(state())), [(None, None)], id="sequence without code sequence: none"),
    pytest.param(pet(n=3, perframe=[fg(state("SCT", "128975004", "R")), fg(state("SCT", "432655005", "S")), fg(state("DCM", "109092", "Re"))]),
                 [(REST, None), (STRESS, None), (None, ("DCM", "109092"))], id="PerFrame per frame: rest, stress, reinjection"),
    pytest.param(pet(n=2, shared=fg(state("SCT", "128975004", "R")), perframe=[fg(state("SCT", "432655005", "S")), fg()]),
                 [(STRESS, None), (REST, None)], id="PerFrame before Shared"),
    pytest.param(pet(top=state("SCT", "432655005", "S")), [(STRESS, None)], id="instance level (not standard) as fallback"),
    pytest.param(pet(shared=fg(state("SCT", "128975004", "R")), top=state("SCT", "432655005", "S")), [(REST, None)],
                 id="Shared before the instance level"),
    pytest.param(pet(shared=fg(state("SCT", "128975004", "R", items=2))), [(REST, None)], id="two items: the first"),
    pytest.param(pet(enhanced=False), [(None, None)], id="legacy PET without the sequence: none"),
    pytest.param(pet(enhanced=False, top=state("DCM", "109093", "Redistribution State")), [(None, ("DCM", "109093"))],
                 id="legacy PET with the sequence at the instance level"),
])
def test_physiologic_state(context, ds, expected):
    assert read_frames(ds, context, states) == expected


def test_physiologic_state_json(context):
    store = read_first_frame(pet(shared=fg(state("SCT", "432655005", "Cardiac Stress State"))), context)
    assert "432655005" in str(store.sphn_subject_physiologic_state.get_json_dict({}, "src"))


def test_cardiac_procedural_state_code_json(context):
    store = read_first_frame(pet(shared=fg(state("DCM", "109094", "Delayed Redistribution State"))), context)
    assert "109094" in str(store.sphn_cardiac_procedural_state_code.get_json_dict({}, "src"))
