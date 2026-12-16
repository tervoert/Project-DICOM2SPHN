"""The SPHN ContrastAgentContext of CT, MR and X-ray frames (SPHN schema 2027.1): the contrast agent administration event and
the contrast agent phase of a frame, linked via the Contrast/Bolus Agent Number (0018,9337). See docs/Contrast-Agent-Phase.md."""
import pydicom
import pytest
from pydantic import ValidationError
from pydicom import Dataset
from pydicom.sequence import Sequence
from synthetic import dataset, multiframe, read_frames

from dicom2sphn.dicom_contrast_agent_phase_reader import (
    remove_sphn_contrast_agent_phases_if_no_contrast_agent_given,
)
from dicom2sphn.dicom_contrast_bolus_module_reader import (
    create_sphn_contrast_agent,
    create_sphn_contrast_agent_active_ingredient,
)
from dicom2sphn.sphn_concepts.sphn_computed_tomography_imaging_frame import (
    SPHNComputedTomographyImagingFrame,
)
from dicom2sphn.sphn_concepts.sphn_contrast_agent_context import (
    SPHNContrastAgentContext,
)
from dicom2sphn.sphn_concepts.sphn_imaging_series import SPHNImagingSeries

# SNOMED CT codes of the phases
PRE, POST, DYNAMIC, DELAYED = "255235001", "255566006", "229027002", "788800008"
ARTERIAL, VENOUS, PORTAL_VENOUS = "51114001", "29092000", "32764006"
# CID 12 codes (DICOM) of the agents, and the SNOMED CT substances of their active ingredient
IOHEXOL, GADOBUTROL = ("SCT", "109218004"), ("SCT", "407976008")
IOH, GAD = ("395751002",), ("418351005",)


def agent_item(number: int, code: tuple[str, str]) -> Dataset:
    return dataset(ContrastBolusAgentNumber=number, CodingSchemeDesignator=code[0], CodeValue=code[1], CodeMeaning="agent")


def usage(*items: tuple[int, str | None]) -> Dataset:
    """A functional group with a Contrast/Bolus Usage Sequence; items: (agent number, phase or None)"""
    us = []
    for number, phase in items:
        u = dataset(ContrastBolusAgentNumber=number, ContrastBolusAgentAdministered="YES")
        if phase is not None:
            u.ContrastBolusAgentPhase = phase
        us.append(u)
    return dataset(ContrastBolusUsageSequence=Sequence(us))


def enhanced(n: int = 1, agents=(), shared: Dataset | None = None, perframe: list[Dataset] | None = None) -> Dataset:
    d = multiframe("CT", pydicom.uid.EnhancedCTImageStorage, n, shared, perframe)
    if agents:
        d.ContrastBolusAgentSequence = Sequence([agent_item(number, code) for number, code in agents])
    return d


def legacy(agent: str | None = None) -> Dataset:
    d = dataset(Modality="CT", SOPClassUID=pydicom.uid.CTImageStorage)
    if agent is not None:
        d.ContrastBolusAgent = agent
    return d


def describe(c: SPHNContrastAgentContext) -> tuple:
    """(SNOMED CT codes of the active ingredients of the event or None, timing code, localization code)"""
    event, phase = c.has_contrast_agent_administration_event, c.has_contrast_agent_phase
    return ((tuple(sorted(i.has_code.has_identifier for i in event.has_drug.has_active_ingredient_list)) if event else None),
            (phase.has_timing_code.has_identifier if phase and phase.has_timing_code else None),
            (phase.has_localization.has_code.has_identifier if phase and phase.has_localization else None))


def contexts_per_frame(context, ds: Dataset, description: str = "SERIES") -> list:
    """Per frame: None or the sorted list of described contexts"""
    context.data_store.sphn_imaging_series.has_description = description
    return read_frames(ds, context, lambda store: None if store.sphn_contrast_agent_context_list is None
                       else sorted((describe(c) for c in store.sphn_contrast_agent_context_list), key=str))


@pytest.mark.parametrize(("ds", "expected"), [
    pytest.param(enhanced(2, agents=[(1, IOHEXOL), (2, GADOBUTROL)], perframe=[usage((1, "ARTERIAL")), usage((2, "PORTAL_VENOUS"))]),
                 [[(IOH, None, ARTERIAL)], [(GAD, None, PORTAL_VENOUS)]], id="PerFrame: each frame its agent and phase"),
    pytest.param(enhanced(1, agents=[(1, IOHEXOL), (2, GADOBUTROL)], shared=usage((1, "POST_CONTRAST"), (2, "DYNAMIC"))),
                 [[(IOH, POST, None), (GAD, DYNAMIC, None)]], id="Shared, two agents: a context with its phase per agent"),
    pytest.param(enhanced(1, agents=[(1, IOHEXOL)], shared=usage((1, None))),
                 [[(IOH, None, None)]], id="usage item without phase: event only"),
    pytest.param(enhanced(1, agents=[(1, IOHEXOL)], shared=usage((3, "ARTERIAL"))),
                 [[(None, None, ARTERIAL)]], id="agent number without event: phase only"),
    pytest.param(enhanced(1, agents=[(1, IOHEXOL), (2, GADOBUTROL)], shared=usage((2, "VENOUS"))),
                 [[(GAD, None, VENOUS)]], id="agent not used in the frame: not linked"),
    pytest.param(enhanced(1, shared=usage((1, "PRE_CONTRAST"))), [[(None, PRE, None)]], id="phase without any event"),
    pytest.param(enhanced(1, agents=[(1, IOHEXOL)]), [[(IOH, None, None)]], id="no usage sequence: event only"),
    pytest.param(enhanced(1), [None], id="no agent, no usage: no context"),
    pytest.param(enhanced(1, agents=[(1, IOHEXOL)], shared=usage((1, "ARTERIAL"), (1, "ARTERIAL"))),
                 [[(IOH, None, ARTERIAL)]], id="equal contexts only once"),
    pytest.param(legacy("Omnipaque"), [[(IOH, None, None)]], id="legacy, one agent: event only"),
])
def test_contexts_without_guess(context, ds, expected):
    context.guess_contrast_agent_phase_from_series_description = False
    assert contexts_per_frame(context, ds) == expected


@pytest.mark.parametrize(("ds", "description", "expected"), [
    pytest.param(legacy("Omnipaque"), "ABDOMEN ARTERIAL", [[(IOH, None, ARTERIAL)]], id="legacy: event with the guessed phase"),
    pytest.param(legacy(), "PORTAL VENOUS", [[(None, None, PORTAL_VENOUS)]], id="legacy, no event: phase only"),
    pytest.param(enhanced(1, agents=[(1, IOHEXOL)], shared=usage((1, None))), "ARTERIAL",
                 [[(IOH, None, ARTERIAL)]], id="enhanced, no DICOM phase: event with the guessed phase"),
    pytest.param(enhanced(1, agents=[(1, IOHEXOL)], shared=usage((1, "DELAYED"))), "ARTERIAL",
                 [[(IOH, DELAYED, None)]], id="the DICOM phase wins over the guess"),
])
def test_contexts_with_guess_from_series_description(context, ds, description, expected):
    context.guess_contrast_agent_phase_from_series_description = True
    assert contexts_per_frame(context, ds, description) == expected


def test_equal_events_of_two_instances_are_the_same_object(context):
    ids = []
    for _ in range(2):
        contexts_per_frame(context, enhanced(1, agents=[(1, IOHEXOL)], shared=usage((1, "ARTERIAL"))))
        ids.append(context.data_store.sphn_contrast_agent_context_list[0].has_contrast_agent_administration_event.id)
    assert ids[0] == ids[1]
    assert len(context.data_store.sphn_contrast_agent_administration_event_list) == 1


def test_empty_context_is_rejected(sphn_schema):
    with pytest.raises(ValidationError):
        SPHNContrastAgentContext(sphn_schema=sphn_schema)


def test_empty_context_list_is_rejected(sphn_schema):
    with pytest.raises(ValidationError):
        SPHNComputedTomographyImagingFrame(sphn_schema=sphn_schema, has_contrast_agent_context_list=[])


def test_frame_json_and_equality(context, sphn_schema):
    contexts_per_frame(context, enhanced(1, agents=[(1, IOHEXOL), (2, GADOBUTROL)], shared=usage((1, "ARTERIAL"), (2, "PORTAL_VENOUS"))))
    contexts = context.data_store.sphn_contrast_agent_context_list
    frame = SPHNComputedTomographyImagingFrame(sphn_schema=sphn_schema, has_contrast_agent_context_list=contexts)
    j = frame.get_json_dict({}, "src")
    assert [k for k in j if "ContrastAgent" in k] == ["sphn:hasContrastAgentContext"]
    lst = j["sphn:hasContrastAgentContext"]
    assert isinstance(lst, list)
    assert len(lst) == 2
    for c in lst:
        assert "sphn:hasContrastAgentPhase" in c
        assert set(c["sphn:hasContrastAgentAdministrationEvent"]) == {"id"}   # A reference to the event in the content
    # The order of the contexts does not matter
    assert frame == SPHNComputedTomographyImagingFrame(sphn_schema=sphn_schema, has_contrast_agent_context_list=list(reversed(contexts)))


def test_contrast_agent_json_has_all_active_ingredients(context):
    agent = create_sphn_contrast_agent(
        active_ingredient_list=[create_sphn_contrast_agent_active_ingredient(("SNOMED", "395751002", "| Iohexol (substance) |"), context),
                                create_sphn_contrast_agent_active_ingredient(("SNOMED", "418351005", "| Gadobutrol (substance) |"), context)],
        article=None, context=context)
    ingredients = agent.get_json_dict({}, "src").get("sphn:hasActiveIngredient")
    assert isinstance(ingredients, list)
    assert len(ingredients) == 2


def run_study(context, sphn_schema, datasets_descriptions: list[tuple[Dataset, str]]) -> list:
    """One series with a CT frame per dataset; returns the context lists of the frames after the study-level step"""
    store = context.data_store
    series = SPHNImagingSeries.model_construct(sphn_schema=sphn_schema, has_description="X", has_imaging_frame_list=None)
    store.sphn_imaging_series = series
    frames = []
    for ds, description in datasets_descriptions:
        contexts_per_frame(context, ds, description)
        frames.append(SPHNComputedTomographyImagingFrame(sphn_schema=sphn_schema,
                                                         has_contrast_agent_context_list=store.sphn_contrast_agent_context_list))
    series.has_imaging_frame_list = frames
    store.sphn_imaging_procedure.has_imaging_series_list = [series]
    remove_sphn_contrast_agent_phases_if_no_contrast_agent_given(context)
    return [f.has_contrast_agent_context_list for f in series.has_imaging_frame_list]


@pytest.mark.parametrize(("ds", "description"), [
    pytest.param(legacy(), "NON-CONTRAST", id="guessed phase"),
    pytest.param(enhanced(1, shared=usage((1, "PRE_CONTRAST"))), "X", id="DICOM PRE_CONTRAST"),
])
def test_no_contrast_in_the_study_removes_phase_only_contexts(context, sphn_schema, ds, description):
    context.guess_contrast_agent_phase_from_series_description = True
    assert run_study(context, sphn_schema, [(ds, description)]) == [None]


def test_contrast_event_in_the_study_keeps_the_phase(context, sphn_schema):
    context.guess_contrast_agent_phase_from_series_description = True
    r = run_study(context, sphn_schema, [(legacy("Omnipaque"), "PRE")])
    assert r[0] is not None
    assert r[0][0].has_contrast_agent_phase is not None
