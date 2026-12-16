"""The radiopharmaceutical administration events of a PET frame (SPHN schema 2027.1: 0:n), selected with the
Radiopharmaceutical Usage Sequence (0018,9737) > Radiopharmaceutical Agent Number (0018,9729) of enhanced PET.
See docs/Radiopharmaceuticals.md."""
import pydicom
import pytest
from pydantic import ValidationError
from pydicom import Dataset
from pydicom.sequence import Sequence
from synthetic import code_item, dataset, multiframe, read_frames

from dicom2sphn.sphn_concepts.sphn_positron_emission_tomography_imaging_frame import (
    SPHNPositronEmissionTomographyImagingFrame,
)

FDG, FLUOROCHOLINE = ("SCT", "35321007"), ("SCT", "456992002")


def radiopharmaceutical_item(number: int, code: tuple[str, str]) -> Dataset:
    return dataset(RadiopharmaceuticalAgentNumber=number, RadiopharmaceuticalCodeSequence=Sequence([code_item(code[0], code[1], "rp")]))


def rp_usage(*numbers: int) -> Dataset:
    """A functional group with a Radiopharmaceutical Usage Sequence"""
    return dataset(RadiopharmaceuticalUsageSequence=Sequence([dataset(RadiopharmaceuticalAgentNumber=n) for n in numbers]))


def pet(n: int = 1, agents=(), shared: Dataset | None = None, perframe: list[Dataset] | None = None, enhanced: bool = True) -> Dataset:
    if enhanced:
        d = multiframe("PT", pydicom.uid.EnhancedPETImageStorage, n, shared, perframe)
    else:
        d = dataset(Modality="PT", SOPClassUID=pydicom.uid.PositronEmissionTomographyImageStorage)
    if agents:
        d.RadiopharmaceuticalInformationSequence = Sequence([radiopharmaceutical_item(number, code) for number, code in agents])
    return d


def codes_per_frame(context, ds: Dataset) -> list:
    """Per frame: None or the sorted codes of the radiopharmaceuticals of the frame's events"""
    def codes(store):
        events = store.sphn_radiopharmaceutical_administration_event_list_frame
        if events is None:
            return None
        return sorted(i.has_code.has_identifier for e in events for i in (e.has_drug.has_active_ingredient_list or []) if i.has_code is not None)
    return read_frames(ds, context, codes)


@pytest.mark.parametrize(("ds", "expected"), [
    pytest.param(pet(2, agents=[(1, FDG), (2, FLUOROCHOLINE)], perframe=[rp_usage(1), rp_usage(2)]),
                 [["35321007"], ["456992002"]], id="PerFrame usage: each frame its own radiopharmaceutical"),
    pytest.param(pet(1, agents=[(1, FDG), (2, FLUOROCHOLINE)], shared=rp_usage(1, 2)),
                 [["35321007", "456992002"]], id="Shared usage with both agents: both events"),
    pytest.param(pet(2, agents=[(1, FDG), (2, FLUOROCHOLINE)], shared=rp_usage(2), perframe=[rp_usage(1), Dataset()]),
                 [["35321007"], ["456992002"]], id="PerFrame before Shared"),
    pytest.param(pet(1, agents=[(1, FDG), (2, FLUOROCHOLINE)]),
                 [["35321007", "456992002"]], id="no usage sequence: all events of the instance"),
    pytest.param(pet(1, agents=[(1, FDG)], shared=rp_usage(3)), [None], id="agent number without event: no event"),
    pytest.param(pet(1, agents=[(1, FDG)], shared=rp_usage(1, 1)), [["35321007"]], id="same agent number twice: the event once"),
    pytest.param(pet(agents=[(1, FDG)], enhanced=False), [["35321007"]], id="legacy PET: all events of the instance"),
    pytest.param(pet(1), [None], id="no radiopharmaceutical: no event"),
])
def test_events_per_frame(context, ds, expected):
    assert codes_per_frame(context, ds) == expected


def test_frame_json_has_a_list_of_event_references(context, sphn_schema):
    codes_per_frame(context, pet(1, agents=[(1, FDG), (2, FLUOROCHOLINE)]))
    frame = SPHNPositronEmissionTomographyImagingFrame(
        sphn_schema=sphn_schema,
        has_radiopharmaceutical_administration_event_list=context.data_store.sphn_radiopharmaceutical_administration_event_list_frame)
    events = frame.get_json_dict({}, "src").get("sphn:hasRadiopharmaceuticalAdministrationEvent")
    assert isinstance(events, list)
    assert len(events) == 2
    assert all(set(e) == {"id"} for e in events)


def test_frame_has_an_event_list(sphn_schema):
    fields = SPHNPositronEmissionTomographyImagingFrame.model_fields
    assert "has_radiopharmaceutical_administration_event_list" in fields
    assert "has_radiopharmaceutical_administration_event" not in fields
    with pytest.raises(ValidationError):
        SPHNPositronEmissionTomographyImagingFrame(sphn_schema=sphn_schema, has_radiopharmaceutical_administration_event_list=[])
