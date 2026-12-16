"""The SPHN CardiacSynchronization and RespiratorySynchronization of a frame (dicom_synchronization_reader): from the enhanced
attributes, the legacy Scan Options and Trigger Source or Type, and the guess from the Series Description or Protocol Name
(option). See docs/Synchronization.md."""
import logging

import pytest
from synthetic import dataset

from dicom2sphn.data_converter import DataConverter
from dicom2sphn.dicom_synchronization_reader import (
    create_sphn_synchronization_list_from_dicom,
    guess_synchronization_values_from_text,
)
from dicom2sphn.sphn_concepts.sphn_cardiac_synchronization import (
    SPHNCardiacSynchronization,
)
from dicom2sphn.sphn_concepts.sphn_magnetic_resonance_imaging_frame import (
    SPHNMagneticResonanceImagingFrame,
)
from dicom2sphn.sphn_concepts.sphn_respiratory_synchronization import (
    SPHNRespiratorySynchronization,
)


def synchronizations(context, ds) -> list | None:
    """None or a list of (C for cardiac or R for respiratory, method, signal source)"""
    lst = create_sphn_synchronization_list_from_dicom(ds, context)
    if lst is None:
        return None
    return [("C" if isinstance(s, SPHNCardiacSynchronization) else "R", s.has_method, s.has_signal_source) for s in lst]


# ---------------------------------------------------------------------------------------------------------------------
# From the DICOM attributes
# ---------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize(("term", "member"), list(DataConverter.dicom_cardiac_synchronization_technique_dict.items()))
def test_cardiac_technique(context, term, member):
    ds = dataset(CardiacSynchronizationTechnique=term, CardiacSignalSource="ECG")
    assert synchronizations(context, ds) == [("C", member, "Electrocardiogram")]


@pytest.mark.parametrize(("term", "member"), list(DataConverter.dicom_cardiac_signal_source_dict.items()))
def test_cardiac_signal_source(context, term, member):
    ds = dataset(CardiacSynchronizationTechnique="PROSPECTIVE", CardiacSignalSource=term)
    assert synchronizations(context, ds) == [("C", "Prospective", member)]


@pytest.mark.parametrize(("term", "member"), list(DataConverter.dicom_respiratory_synchronization_technique_dict.items()))
def test_respiratory_technique(context, term, member):
    ds = dataset(RespiratoryMotionCompensationTechnique=term, RespiratorySignalSource="NAVIGATOR")
    assert synchronizations(context, ds) == [("R", member, "Navigator")]


@pytest.mark.parametrize(("term", "member"), list(DataConverter.dicom_respiratory_signal_source_dict.items()))
def test_respiratory_signal_source(context, term, member):
    ds = dataset(RespiratoryMotionCompensationTechnique="GATING", RespiratorySignalSource=term)
    assert synchronizations(context, ds) == [("R", "Gating", member)]


@pytest.mark.parametrize(("attributes", "expected"), [
    pytest.param({"CardiacSynchronizationTechnique": "NONE", "CardiacSignalSource": "ECG"}, None, id="cardiac technique NONE: none"),
    pytest.param({"CardiacSynchronizationTechnique": "RETROSPECTIVE"}, [("C", "Retrospective", None)], id="cardiac without signal source"),
    pytest.param({"CardiacSynchronizationTechnique": "TRIGGERED", "CardiacSignalSource": "ECG"}, [("C", None, "Electrocardiogram")],
                 id="cardiac unknown technique: no method"),
    pytest.param({"CardiacSynchronizationTechnique": "PROSPECTIVE", "CardiacSignalSource": "XYZ"}, [("C", "Prospective", None)],
                 id="cardiac unknown signal: no signal source"),
    pytest.param({"CardiacSynchronizationTechnique": "NONE", "ScanOptions": "CG"}, None, id="enhanced NONE wins over legacy ScanOptions CG"),
    pytest.param({"RespiratoryMotionCompensationTechnique": "BREATH_HOLD", "RespiratorySignalSource": "NONE"}, [("R", "BreathHold", None)],
                 id="respiratory BREATH_HOLD, signal NONE"),
    pytest.param({"RespiratoryMotionCompensationTechnique": "NONE", "RespiratorySignalSource": "BELT"}, None, id="respiratory technique NONE: none"),
    pytest.param({"CardiacSynchronizationTechnique": "PROSPECTIVE", "CardiacSignalSource": "ECG",
                  "RespiratoryMotionCompensationTechnique": "BREATH_HOLD", "RespiratorySignalSource": "NONE"},
                 [("C", "Prospective", "Electrocardiogram"), ("R", "BreathHold", None)], id="cardiac and respiratory"),
    # Legacy: Scan Options, Trigger Source or Type
    pytest.param({"ScanOptions": "CG"}, [("C", None, None)], id="ScanOptions CG"),
    pytest.param({"ScanOptions": "PPG"}, [("C", None, "PeripheralPulse")], id="ScanOptions PPG"),
    pytest.param({"ScanOptions": "RG"}, [("R", None, None)], id="ScanOptions RG"),
    pytest.param({"ScanOptions": ["FS", "CG", "RG", "SP"]}, [("C", None, None), ("R", None, None)], id="ScanOptions FS CG RG SP"),
    pytest.param({"ScanOptions": ["CG", "PPG"]}, [("C", None, "PeripheralPulse")], id="ScanOptions CG PPG: one cardiac"),
    pytest.param({"ScanOptions": [" rg "]}, [("R", None, None)], id="ScanOptions lower case and spaces"),
    pytest.param({"ScanOptions": ["FS", "PFP", "SAT_GEMS"]}, None, id="ScanOptions FS PFP SAT_GEMS: none"),
    pytest.param({"ScanOptions": "HELICAL MODE"}, None, id="ScanOptions HELICAL MODE (CT): none"),
    pytest.param({"TriggerSourceOrType": "EKG"}, [("C", None, "Electrocardiogram")], id="PET TriggerSourceOrType EKG"),
    pytest.param({"TriggerSourceOrType": "RESP"}, None, id="TriggerSourceOrType other: none"),
    pytest.param({"ScanOptions": "PPG", "TriggerSourceOrType": "EKG"}, [("C", None, "PeripheralPulse")], id="ScanOptions PPG and EKG: the first"),
    pytest.param({"RespiratoryMotionCompensationTechnique": "TRACKING", "ScanOptions": "RG"}, [("R", "Tracking", None)],
                 id="enhanced respiratory wins over ScanOptions RG"),
    pytest.param({}, None, id="nothing: none"),
])
def test_synchronizations(context, attributes, expected):
    assert synchronizations(context, dataset(**attributes)) == expected


# ---------------------------------------------------------------------------------------------------------------------
# The mapped values are in the SPHN value sets
# ---------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("member", list(DataConverter.dicom_cardiac_synchronization_technique_dict.values()))
def test_cardiac_method_in_value_set(sphn_schema, member):
    assert sphn_schema.is_sphn_cardiac_synchronization_method_value_set_member(member)


@pytest.mark.parametrize("member", sorted({*DataConverter.dicom_cardiac_signal_source_dict.values(),
                                           *DataConverter.dicom_trigger_source_or_type_dict.values(), "PeripheralPulse"}))
def test_cardiac_signal_source_in_value_set(sphn_schema, member):
    assert sphn_schema.is_sphn_cardiac_synchronization_signal_source_value_set_member(member)


@pytest.mark.parametrize("member", list(DataConverter.dicom_respiratory_synchronization_technique_dict.values()))
def test_respiratory_method_in_value_set(sphn_schema, member):
    assert sphn_schema.is_sphn_respiratory_synchronization_method_value_set_member(member)


@pytest.mark.parametrize("member", list(DataConverter.dicom_respiratory_signal_source_dict.values()))
def test_respiratory_signal_source_in_value_set(sphn_schema, member):
    assert sphn_schema.is_sphn_respiratory_synchronization_signal_source_value_set_member(member)


def test_cardiac_with_a_respiratory_method_is_refused(sphn_schema):
    with pytest.raises(ValueError):
        SPHNCardiacSynchronization(sphn_schema=sphn_schema, has_method="BreathHold")


def test_empty_cardiac_is_not_equal_to_empty_respiratory(sphn_schema):
    cardiac, respiratory = SPHNCardiacSynchronization(sphn_schema=sphn_schema), SPHNRespiratorySynchronization(sphn_schema=sphn_schema)
    assert cardiac != respiratory
    assert respiratory != cardiac


def test_mr_frame_json_and_equality(context, sphn_schema):
    lst = create_sphn_synchronization_list_from_dicom(
        dataset(CardiacSynchronizationTechnique="PROSPECTIVE", CardiacSignalSource="ECG", ScanOptions="RG"), context)
    frame = SPHNMagneticResonanceImagingFrame(sphn_schema=sphn_schema, has_synchronization_list=lst)
    j = frame.get_json_dict({}, "src")["sphn:hasSynchronization"]
    assert isinstance(j, list)
    assert len(j) == 2
    text = str(j)
    for part in ("CardiacSynchronization", "RespiratorySynchronization", "individual#Prospective", "individual#Electrocardiogram"):
        assert part in text
    # The order of the list does not matter
    assert frame == SPHNMagneticResonanceImagingFrame(sphn_schema=sphn_schema, has_synchronization_list=list(reversed(lst)))


# ---------------------------------------------------------------------------------------------------------------------
# The guess from the Series Description and Protocol Name
# ---------------------------------------------------------------------------------------------------------------------
C, R = "cardiac", "respiratory"


@pytest.mark.parametrize(("text", "mentioned"), [("3-PLANE NON BH", True), ("AX T1 BH", True), ("CHEST-.5", False), ("SCOUT", False), ("", False)])
def test_guess_mentioned(text, mentioned):
    assert guess_synchronization_values_from_text(text)[1] == mentioned


@pytest.mark.parametrize(("text", "expected"), [
    ("AX FGRE IN-PHASE BH", [(R, "BreathHold", None)]),
    ("t1_vibe_fs_cor_p3_bh_288", [(R, "BreathHold", None)]),
    ("t2_haste_cor_p2_mbh_320", [(R, "BreathHold", None)]),
    ("Breath-hold T1", [(R, "BreathHold", None)]),
    ("BREATHHOLD", [(R, "BreathHold", None)]),
    ("T1 Atemanhalt", [(R, "BreathHold", None)]),
    ("T1 en apnée", [(R, "BreathHold", None)]),
    ("COR HASTE NAV", [(R, None, "Navigator")]),
    ("AXIAL STIR MBH NAV", [(R, "BreathHold", "Navigator")]),
    ("3dfrfse resp trig", [(R, None, None)]),
    ("T2 respiratory gated", [(R, None, None)]),
    ("T2 atemgetriggert", [(R, None, None)]),
    ("ECG gated CTA", [(C, None, "Electrocardiogram")]),
    ("EKG-getriggert", [(C, None, "Electrocardiogram")]),
    ("Gated ECG coronary", [(C, None, "Electrocardiogram")]),
    ("ECG-triggered BH", [(C, None, "Electrocardiogram"), (R, "BreathHold", None)]),
    ("BestDiast 70 %", [(C, None, "Electrocardiogram")]),
    ("BestSyst_40%", [(C, None, "Electrocardiogram")]),
    ("Best Diastole", [(C, None, "Electrocardiogram")]),
    ("BESTDIASTOLIC", [(C, None, "Electrocardiogram")]),
    # Negations, and no guess
    ("3-PLANE NON BH", []), ("Asset cal NON BH", []), ("NO BREATH HOLD T2", []), ("T2 FB", []),
    ("T2 free breathing NAV", [(R, None, "Navigator")]),
    ("RT SAG FSE T1", []), ("COR SS FSE RT", []), ("CINE SAX", []), ("GATED", []), ("ECG", []), ("BHC", []),
    ("SUBTRACT_BHX", []), ("NAVEL", []), ("", []),
])
def test_guess_from_text(text, expected):
    assert list(guess_synchronization_values_from_text(text)[0]) == expected


LUNG_BIOPSY = "5.12 LUNG BIOPSY -SUPINE WITH BREATH HOLD"


@pytest.mark.parametrize(("attributes", "expected", "option"), [
    pytest.param({"SeriesDescription": "AX T1 BH"}, None, False, id="option off: no guess"),
    pytest.param({"SeriesDescription": "AX T1 BH"}, [("R", "BreathHold", None)], True, id="option on: guess"),
    pytest.param({}, None, True, id="no Series Description"),
    pytest.param({"ScanOptions": "RG", "SeriesDescription": "AX T1 BH"}, [("R", None, None)], True,
                 id="DICOM RG wins over the respiratory guess"),
    pytest.param({"ScanOptions": ["FAST_GEMS", "RTR_GEMS"], "SeriesDescription": "COR NAV"}, [("R", None, None)], True,
                 id="DICOM RTR_GEMS wins over the respiratory guess"),
    pytest.param({"RespiratoryMotionCompensationTechnique": "NONE", "SeriesDescription": "AX T1 BH"}, None, True,
                 id="enhanced respiratory NONE blocks the guess"),
    pytest.param({"CardiacSynchronizationTechnique": "NONE", "SeriesDescription": "ECG gated BH"}, [("R", "BreathHold", None)], True,
                 id="enhanced cardiac NONE blocks only the cardiac guess"),
    pytest.param({"ScanOptions": "CG", "SeriesDescription": "AX T1 BH"}, [("C", None, None), ("R", "BreathHold", None)], True,
                 id="DICOM cardiac CG and respiratory guess"),
    pytest.param({"ScanOptions": "RG", "SeriesDescription": "ECG gated"}, [("R", None, None), ("C", None, "Electrocardiogram")], True,
                 id="DICOM respiratory RG and cardiac guess"),
    pytest.param({"SeriesDescription": "CHEST-.5", "ProtocolName": LUNG_BIOPSY}, [("R", "BreathHold", None)], True,
                 id="Protocol Name when the description says nothing"),
    pytest.param({"ProtocolName": LUNG_BIOPSY}, [("R", "BreathHold", None)], True, id="Protocol Name without Series Description"),
    pytest.param({"SeriesDescription": "COR HASTE NAV", "ProtocolName": LUNG_BIOPSY}, [("R", None, "Navigator")], True,
                 id="Series Description wins over Protocol Name"),
    pytest.param({"SeriesDescription": "3-PLANE NON BH", "ProtocolName": LUNG_BIOPSY}, None, True,
                 id="a negation in the description blocks the Protocol Name"),
    pytest.param({"SeriesDescription": "CHEST-.5", "ProtocolName": LUNG_BIOPSY}, None, False, id="Protocol Name, option off"),
    pytest.param({"RespiratoryMotionCompensationTechnique": "GATING", "RespiratorySignalSource": "RESP_MONITOR"}, [("R", "Gating", None)], True,
                 id="RESP_MONITOR: no signal source"),
    pytest.param({"SeriesDescription": "EKG triggered MBH NAV"}, [("C", None, "Electrocardiogram"), ("R", "BreathHold", "Navigator")], True,
                 id="guessed values are valid in the schema"),
])
def test_guess_through_the_reader(context, caplog, attributes, expected, option):
    context.guess_synchronization_from_text = option
    with caplog.at_level(logging.WARNING):
        assert synchronizations(context, dataset(**attributes)) == expected
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING], "no warnings"
