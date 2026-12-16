"""The SPHN ContrastAgentPhase from the Contrast/Bolus Agent Phase (0018,9344), from the Series Description (option), and its
removal when no contrast agent was given in the study. See docs/Contrast-Agent-Phase.md."""
import pydicom
import pytest
from pydicom import Dataset
from pydicom.sequence import Sequence
from synthetic import dataset, multiframe, read_first_frame, read_frames

from dicom2sphn.data_converter import DataConverter
from dicom2sphn.dicom_contrast_agent_phase_reader import (
    guess_contrast_agent_phase_terms_from_text as guess,
)
from dicom2sphn.dicom_contrast_agent_phase_reader import (
    remove_sphn_contrast_agent_phases_if_no_contrast_agent_given,
)
from dicom2sphn.sphn_concepts.sphn_computed_tomography_imaging_frame import (
    SPHNComputedTomographyImagingFrame,
)
from dicom2sphn.sphn_concepts.sphn_imaging_series import SPHNImagingSeries

PRE, POST, ARTERIAL, VENOUS, PORTAL_VENOUS = "255235001", "255566006", "51114001", "29092000", "32764006"


def usage(*phases: str | None, number: int = 1) -> Dataset:
    """A functional group with a Contrast/Bolus Usage Sequence item per phase (agent numbers from number on)"""
    items = []
    for i, phase in enumerate(phases):
        u = dataset(ContrastBolusAgentNumber=number + i, ContrastBolusAgentAdministered="YES", ContrastBolusAgentDetected="YES")
        if phase is not None:
            u.ContrastBolusAgentPhase = phase
        items.append(u)
    return dataset(ContrastBolusUsageSequence=Sequence(items))


def enhanced(n: int = 1, shared: Dataset | None = None, perframe: list[Dataset] | None = None,
             sop: str = pydicom.uid.EnhancedCTImageStorage, modality: str = "CT") -> Dataset:
    return multiframe(modality, sop, n, shared, perframe)


def legacy_ct() -> Dataset:
    return dataset(Modality="CT", SOPClassUID=pydicom.uid.CTImageStorage)


def phase_codes(phase) -> tuple[str | None, str | None] | None:
    """(timing code, localization code) of a ContrastAgentPhase, or None"""
    if phase is None:
        return None
    return (phase.has_timing_code.has_identifier if phase.has_timing_code else None,
            phase.has_localization.has_code.has_identifier if phase.has_localization else None)


def frame_phases(store):
    """None, the phase of the only context with a phase, or a tuple of the phases"""
    phases = [phase_codes(c.has_contrast_agent_phase) for c in store.sphn_contrast_agent_context_list or []
              if c.has_contrast_agent_phase is not None]
    return None if not phases else phases[0] if len(phases) == 1 else tuple(phases)


# ---------------------------------------------------------------------------------------------------------------------
# The DICOM Contrast/Bolus Agent Phase
# ---------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize(("term", "code"), [("PRE_CONTRAST", PRE), ("POST_CONTRAST", POST), ("IMMEDIATE", "88694003"),
                                            ("DYNAMIC", "229027002"), ("STEADY_STATE", "409051000"), ("DELAYED", "788800008")])
def test_timing(context, term, code):
    assert read_frames(enhanced(shared=usage(term)), context, frame_phases) == [(code, None)]


@pytest.mark.parametrize(("term", "code"), [("ARTERIAL", ARTERIAL), ("CAPILLARY", "20982000"), ("VENOUS", VENOUS), ("PORTAL_VENOUS", PORTAL_VENOUS)])
def test_localization(context, term, code):
    assert read_frames(enhanced(shared=usage(term)), context, frame_phases) == [(None, code)]


@pytest.mark.parametrize(("ds", "expected"), [
    pytest.param(enhanced(shared=usage("POST_CONTRAST", "PORTAL_VENOUS")), [((POST, None), (None, PORTAL_VENOUS))],
                 id="two agents: a phase per agent"),
    pytest.param(enhanced(shared=usage("DYNAMIC", "DELAYED")), [(("229027002", None), ("788800008", None))],
                 id="two agents, different timing: a phase per agent"),
    pytest.param(enhanced(shared=usage("ARTERIAL", "ARTERIAL")), [(None, ARTERIAL)], id="two agents, same phase: once"),
    pytest.param(enhanced(shared=usage(" arterial ")), [(None, ARTERIAL)], id="lower case and spaces accepted"),
    pytest.param(enhanced(shared=usage("LATE_ARTERIAL")), [None], id="unknown term: none"),
    pytest.param(enhanced(shared=usage(None)), [None], id="no phase in the item: none"),
    pytest.param(enhanced(), [None], id="no usage sequence: none"),
    pytest.param(enhanced(3, perframe=[usage("PRE_CONTRAST"), usage("ARTERIAL"), usage("PORTAL_VENOUS")]),
                 [(PRE, None), (None, ARTERIAL), (None, PORTAL_VENOUS)], id="PerFrame per frame (multi-phase CT)"),
    pytest.param(enhanced(2, shared=usage("DELAYED"), perframe=[usage("ARTERIAL"), Dataset()]),
                 [(None, ARTERIAL), ("788800008", None)], id="PerFrame before Shared"),
    pytest.param(enhanced(shared=usage("DYNAMIC"), sop=pydicom.uid.EnhancedMRImageStorage, modality="MR"),
                 [("229027002", None)], id="enhanced MR"),
    pytest.param(enhanced(shared=usage("ARTERIAL"), sop=pydicom.uid.EnhancedXAImageStorage, modality="XA"),
                 [(None, ARTERIAL)], id="enhanced XA"),
    pytest.param(legacy_ct(), [None], id="legacy CT (no functional groups): none"),
])
def test_phases_per_frame(context, ds, expected):
    assert read_frames(ds, context, frame_phases) == expected


def test_frame_json(context, sphn_schema):
    store = read_first_frame(enhanced(shared=usage("POST_CONTRAST", "PORTAL_VENOUS")), context)
    frame = SPHNComputedTomographyImagingFrame(sphn_schema=sphn_schema, has_contrast_agent_context_list=store.sphn_contrast_agent_context_list)
    text = str(frame.get_json_dict({}, "src"))
    for part in (POST, PORTAL_VENOUS, "hasTimingCode", "hasLocalization"):
        assert part in text


@pytest.mark.parametrize("term", list(DataConverter.dicom_contrast_agent_phase_dict))
def test_phase_code_is_in_the_schema_and_snomed(term, sphn_schema_path, snomed_terminology):
    """The codes are in the value sets of the SPHN schema, and active SNOMED CT concepts with the same label"""
    kind, (system, code, label) = DataConverter.dicom_contrast_agent_phase_dict[term]
    ttl = sphn_schema_path.read_text(encoding="utf-8")
    start = ttl.index("sphn:ContrastAgentPhase a owl:Class")
    block = ttl[start:ttl.index("sphn:DataDetermination a owl:Class", start)]
    assert system == "SNOMED"
    assert f"snomed:{code} " in block or f"snomed:{code})" in block
    assert snomed_terminology.has_concept(code)
    snomed_label = snomed_terminology.get_label(code)
    assert snomed_label is not None
    assert snomed_label.strip() in label
    if kind == "localization":
        assert snomed_terminology.is_body_structure(code)


# ---------------------------------------------------------------------------------------------------------------------
# The guess from the Series Description: (text, timing, localization); "?" = ambiguous, no value
# ---------------------------------------------------------------------------------------------------------------------
GUESS_CASES = [
    # timing
    ("PRE", "PRE_CONTRAST", None), ("PRE-CONTRAST", "PRE_CONTRAST", None), ("SAG T1 (PRE)", "PRE_CONTRAST", None),
    ("PREAXIAL T1 F/S", "PRE_CONTRAST", None), ("3D T1 AXIAL C-", "PRE_CONTRAST", None), ("NON-CONTRAST", "PRE_CONTRAST", None),
    ("Unenhanced 5.0 B30f", "PRE_CONTRAST", None), ("WITHOUT", "PRE_CONTRAST", None), ("Pre Liver WO 2.0", "PRE_CONTRAST", None),
    ("Abdomen nativ", "PRE_CONTRAST", None), ("Thorax ohne KM", "PRE_CONTRAST", None), ("Przed kontrastem", "PRE_CONTRAST", None),
    ("Crane sans injection", "PRE_CONTRAST", None), ("Torace senza mdc", "PRE_CONTRAST", None),
    ("POST", "POST_CONTRAST", None), ("SAG 3D (POST-CONTRAST)", "POST_CONTRAST", None), ("POSTAXIAL T1", "POST_CONTRAST", None),
    ("+C", "POST_CONTRAST", None), ("Sag T2 FS Left+C", "POST_CONTRAST", None), ("C+3D AX FS", "POST_CONTRAST", None),
    ("A/P I+ 5.0 B30f", "POST_CONTRAST", None), ("AX T1 FS GAD", "POST_CONTRAST", None), ("T1 + Gd", "POST_CONTRAST", None),
    ("Axial Body CE", "POST_CONTRAST", None), ("WITH", "POST_CONTRAST", None), ("with contrast", "POST_CONTRAST", None),
    ("Thorax mit KM", "POST_CONTRAST", None), ("Abdomen KM", "POST_CONTRAST", None), ("contrast enhanced", "POST_CONTRAST", None),
    ("Crane avec injection", "POST_CONTRAST", None), ("Torace con mdc", "POST_CONTRAST", None),
    ("IMMEDIATE", "IMMEDIATE", None),
    ("DYNAMIC SCAN", "DYNAMIC", None), ("dyn_eTHRIVE", "DYNAMIC", None), ("Ax Vibrant MULTIPHASE", "DYNAMIC", None),
    ("multiPhase384/256_80-100sec._Dyn.", "DYNAMIC", None), ("original DCE", "DYNAMIC", None), ("ax test bolus new", "DYNAMIC", None),
    ("3D T1 CORONAL C+ DYNAMIC", "DYNAMIC", None),
    ("STEADY STATE", "STEADY_STATE", None), ("Equilibrium phase", "STEADY_STATE", None),
    ("DELAYED", "DELAYED", None), ("DELAYS", "DELAYED", None), ("12 MIN EXCRETION", "DELAYED", None), ("EXCRETORA R A B", "DELAYED", None),
    ("MiednicaPOZNE 5.0", "DELAYED", None), ("Spätphase", "DELAYED", None), ("DELAYED 3D T1 AXIAL C+", "DELAYED", None),
    ("Body 5.0 DELAYS CE", "DELAYED", None), ("Leber HBP", "DELAYED", None),
    # localization
    ("ARTERIAL PHASE 2.0 B31f", None, "ARTERIAL"), ("Late Arterial 3.0", None, "ARTERIAL"), ("Late art. phase 3.0", None, "ARTERIAL"),
    ("arterielle Phase", None, "ARTERIAL"), ("CTA head", None, "ARTERIAL"),
    ("PARENCHYMAL PHASE", None, "CAPILLARY"), ("capillary phase", None, "CAPILLARY"),
    ("VENOUS", None, "VENOUS"), ("Venous phase 5.0", None, "VENOUS"), ("VENOGRAM A/P", None, "VENOUS"), ("venöse Phase", None, "VENOUS"),
    ("Portal 3.0 B40f", None, "PORTAL_VENOUS"), ("P.Venous 3.0", None, "PORTAL_VENOUS"), ("Portal Venous 5.0", None, "PORTAL_VENOUS"),
    ("portalvenös", None, "PORTAL_VENOUS"), ("PVP", None, "PORTAL_VENOUS"),
    # both
    ("Body 5.0 VENOUS CE", "POST_CONTRAST", "VENOUS"), ("DELAYED ARTERIAL", "DELAYED", "ARTERIAL"),
    # nothing, and pitfalls
    ("C-A-P", None, None), ("CHEST/ABD/PELV", None, None), ("Pre Procedure", None, None), ("PreMonitoring 12 B41s", None, None),
    ("Post-op knee", None, None), ("Post Therapy", None, None), ("AX FGRE IN-PHASE BH", None, None), ("AX FGRE OUT -PHASE BH", None, None),
    ("SSFP fiesta", None, None), ("steady state free precession", None, None), ("Contrast/Bolus Agent: NONE", None, None),
    ("Abd/Pelvis W 5.0", None, None), ("ARTIFACT", None, None), ("PREP", None, None), ("Smart Prep Series", None, None),
    ("CT DELAY FUSION", None, None), ("STD CTAC", None, None), ("TOF PORTAL VEIN", None, None), ("PET-CT SERIES", None, None),
    ("SUB POST-PRE", None, None), ("PRE ARTERIAL", None, None), ("ARTERIAL VENOUS", None, "?"), ("DYNAMIC DELAYED", "?", None),
    ("", None, None), ("T2 AXIAL", None, None),
]


@pytest.mark.parametrize(("text", "timing", "localization"), GUESS_CASES, ids=[repr(c[0]) for c in GUESS_CASES])
def test_guess_from_text(text, timing, localization):
    guessed_timing, guessed_localization, _ = guess(text)
    assert (guessed_timing, guessed_localization) == (None if timing == "?" else timing, None if localization == "?" else localization)


ENHANCED_ARTERIAL = enhanced(shared=dataset(ContrastBolusUsageSequence=Sequence(
    [dataset(ContrastBolusAgentNumber=1, ContrastBolusAgentPhase="ARTERIAL")])))


@pytest.mark.parametrize(("option", "ds", "description", "expected"), [
    pytest.param(False, legacy_ct(), "Portal Venous 5.0", None, id="option off: none"),
    pytest.param(True, legacy_ct(), "Portal Venous 5.0", (None, PORTAL_VENOUS), id="option on: portal venous"),
    pytest.param(True, legacy_ct(), "Body 5.0 VENOUS CE", (POST, VENOUS), id="option on: post-contrast and venous"),
    pytest.param(True, legacy_ct(), "T2 AXIAL", None, id="option on: nothing in the description"),
    pytest.param(True, legacy_ct(), None, None, id="option on: no description"),
    pytest.param(True, ENHANCED_ARTERIAL, "DELAYED", (None, ARTERIAL), id="the DICOM phase wins over the description"),
])
def test_guess_through_the_frame_reader(context, option, ds, description, expected):
    context.guess_contrast_agent_phase_from_series_description = option
    context.data_store.sphn_imaging_series.has_description = description
    assert read_frames(ds, context, frame_phases) == [expected]


# ---------------------------------------------------------------------------------------------------------------------
# No contrast agent given in the study: no contrast agent phase
# ---------------------------------------------------------------------------------------------------------------------
def enhanced_ct(phase: str) -> Dataset:
    return enhanced(shared=dataset(ContrastBolusUsageSequence=Sequence([dataset(ContrastBolusAgentNumber=1, ContrastBolusAgentPhase=phase)])))


def run_study(context, sphn_schema, series_list: list[tuple[str, list[Dataset]]], contrast_event_in_series: int | None = None,
              unique_frames: bool = True, unique_series: bool = False):
    """series_list: (description, datasets) per series; returns the procedure after the study-level step"""
    context.guess_contrast_agent_phase_from_series_description = True
    context.add_only_unique_sphn_imaging_frames = unique_frames
    context.add_only_unique_sphn_imaging_series = unique_series
    store = context.data_store
    procedure = store.sphn_imaging_procedure
    required = {name: None for name, field in SPHNImagingSeries.model_fields.items() if field.is_required()}
    for i, (description, datasets) in enumerate(series_list):
        store.reset_imaging_series_level()
        store.sphn_imaging_series = SPHNImagingSeries.model_construct(
            **{**required, "sphn_schema": sphn_schema, "id": f"s{i}", "has_description": description, "has_imaging_frame_list": None})
        if contrast_event_in_series == i:
            store.sphn_contrast_agent_administration_event_list = ["event"]   # Only its truth value is used
        frames = []
        for ds in datasets:
            read_first_frame(ds, context)
            frame = SPHNComputedTomographyImagingFrame(sphn_schema=sphn_schema,
                                                       has_contrast_agent_context_list=store.sphn_contrast_agent_context_list)
            if not unique_frames or frame not in frames:
                frames.append(frame)
        store.sphn_imaging_series.has_imaging_frame_list = frames
        procedure.has_imaging_series_list = (procedure.has_imaging_series_list or []) + [store.sphn_imaging_series]
    remove_sphn_contrast_agent_phases_if_no_contrast_agent_given(context)
    return procedure


def study_phases(procedure) -> list[list]:
    """Per series, per frame: the phase of the first context"""
    def phase(frame):
        contexts = frame.has_contrast_agent_context_list
        return phase_codes(contexts[0].has_contrast_agent_phase) if contexts else None
    return [[phase(f) for f in s.has_imaging_frame_list] for s in procedure.has_imaging_series_list]


@pytest.mark.parametrize(("series_list", "event_in_series", "expected"), [
    pytest.param([("NON-CONTRAST", [legacy_ct()]), ("T2 AXIAL", [legacy_ct()])], None, [[None], [None]],
                 id="only NON-CONTRAST, no event: removed"),
    pytest.param([("PRE", [legacy_ct()])], None, [[None]], id="only PRE (guess), no event: removed"),
    pytest.param([("SERIES 1", [enhanced_ct("PRE_CONTRAST")])], None, [[None]], id="only DICOM PRE_CONTRAST, no event: removed"),
    pytest.param([("PRE", [legacy_ct()]), ("ARTERIAL PHASE", [legacy_ct()]), ("Portal Venous", [legacy_ct()])], None,
                 [[(PRE, None)], [(None, ARTERIAL)], [(None, PORTAL_VENOUS)]], id="PRE, ARTERIAL and PORTAL VENOUS (guesses): kept"),
    pytest.param([("PRE", [legacy_ct()]), ("T2 AXIAL", [legacy_ct()])], 1, [[(PRE, None)], [None]],
                 id="PRE and a contrast event in a later series: kept"),
    pytest.param([("PRE", [legacy_ct()])], 0, [[(PRE, None)]], id="PRE and a contrast event in the same series: kept"),
    pytest.param([("SERIES 1", [enhanced_ct("PRE_CONTRAST")]), ("SERIES 2", [enhanced_ct("ARTERIAL")])], None,
                 [[(PRE, None)], [(None, ARTERIAL)]], id="DICOM PRE_CONTRAST and ARTERIAL: kept"),
    pytest.param([("with contrast", [legacy_ct()])], None, [[(POST, None)]], id="POST guess alone: kept"),
    pytest.param([("T2 AXIAL", [legacy_ct()])], None, [[None]], id="no phases, no contrast: nothing to remove"),
])
def test_no_contrast_in_the_study(context, sphn_schema, series_list, event_in_series, expected):
    procedure = run_study(context, sphn_schema, series_list, contrast_event_in_series=event_in_series)
    assert study_phases(procedure) == expected


def test_no_contrast_in_the_study_sets_the_flag(context, sphn_schema):
    run_study(context, sphn_schema, [("NON-CONTRAST", [legacy_ct()])])
    assert context.data_store.study_contrast_agent_given is False


@pytest.mark.parametrize(("unique_frames", "unique_series", "series_list", "expected_frames_per_series"), [
    pytest.param(True, False, [("NON-CONTRAST", [legacy_ct()]), ("X", [legacy_ct(), enhanced_ct("PRE_CONTRAST")])], [1, 1],
                 id="unique frames: frames that became equal are merged"),
    pytest.param(False, False, [("X", [legacy_ct(), enhanced_ct("PRE_CONTRAST")])], [2], id="not unique frames: all frames kept"),
    pytest.param(True, True, [("NON-CONTRAST", [legacy_ct()]), ("NON-CONTRAST", [enhanced_ct("PRE_CONTRAST")])], [1],
                 id="unique series: series that became equal are merged"),
])
def test_no_contrast_in_the_study_merges(context, sphn_schema, unique_frames, unique_series, series_list, expected_frames_per_series):
    procedure = run_study(context, sphn_schema, series_list, unique_frames=unique_frames, unique_series=unique_series)
    assert [len(s.has_imaging_frame_list) for s in procedure.has_imaging_series_list] == expected_frames_per_series
