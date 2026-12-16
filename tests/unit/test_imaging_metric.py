"""The SPHN ImagingMetric of a frame: the quantity (type code) and unit of the pixel values, from the Rescale Type, the Modality
LUT, the Real World Value Mapping and the PET Units."""
import pydicom
import pytest
from pydicom import Dataset
from pydicom.sequence import Sequence
from synthetic import code_item, dataset, read_frames

HU = ("110850", "sblhnsfapoUsbr", None)


def rwvm(quantity=None, unit=None, explanation="LUT", name_code=("SCT", "246205007", "Quantity")) -> Dataset:
    """A Real World Value Mapping item"""
    r = dataset(LUTExplanation=explanation, LUTLabel="L")
    if unit:
        r.MeasurementUnitsCodeSequence = Sequence([code_item(*unit)])
    if quantity:
        r.QuantityDefinitionSequence = Sequence([dataset(ValueType="CODE", ConceptNameCodeSequence=Sequence([code_item(*name_code)]),
                                                         ConceptCodeSequence=Sequence([code_item(*quantity)]))])
    return r


def fg(rw=None, rescale=None) -> Dataset:
    """A functional group with a Real World Value Mapping and/or a Pixel Value Transformation"""
    g = Dataset()
    if rw:
        g.RealWorldValueMappingSequence = Sequence(rw)
    if rescale:
        g.PixelValueTransformationSequence = Sequence([dataset(RescaleType=rescale, RescaleSlope=1, RescaleIntercept=0)])
    return g


def ct(**attributes) -> Dataset:
    return dataset(**{"SOPClassUID": pydicom.uid.CTImageStorage, "Modality": "CT", "ImageType": ["ORIGINAL", "PRIMARY", "AXIAL"],
                      "RescaleIntercept": -1024, "RescaleSlope": 1, **attributes})


def mr(**attributes) -> Dataset:
    return dataset(Modality="MR", **attributes)


def modality_lut(modality: str, lut_type: str) -> Dataset:
    return dataset(Modality=modality, ModalityLUTSequence=Sequence([dataset(ModalityLUTType=lut_type)]))


def pet(units: str, suv: str | None = None) -> Dataset:
    d = dataset(Modality="PT", Units=units)
    if suv:
        d.SUVType = suv
    return d


def metric(store):
    m = store.sphn_imaging_metric
    if m is None:
        return None
    m.get_json_dict()
    return (m.has_type_code.has_identifier if m.has_type_code else None, m.has_unit.has_code.has_identifier if m.has_unit else None,
            m.has_description)


ENHANCED_MR = dataset(Modality="MR", NumberOfFrames=4, SOPClassUID=pydicom.uid.EnhancedMRImageStorage,
                      SharedFunctionalGroupsSequence=Sequence([fg(rw=[rwvm(("DCM", "113041", "ADC"), ("UCUM", "um2/s", "um2/s"))], rescale="US")]),
                      PerFrameFunctionalGroupsSequence=Sequence([Dataset(), fg(rw=[rwvm(("DCM", "113063", "T1"), ("UCUM", "ms", "ms"))]),
                                                                 Dataset(), Dataset()]))


@pytest.mark.parametrize(("ds", "expected"), [
    pytest.param(ct(), [HU], id="CT original, no RescaleType: HU"),
    pytest.param(ct(ImageType=["ORIGINAL", "PRIMARY", "LOCALIZER"]), [None], id="CT localizer: none"),
    pytest.param(ct(ImageType=["DERIVED", "SECONDARY", "AXIAL"]), [None], id="CT derived, no RescaleType: none"),
    pytest.param(ct(MultienergyCTAcquisition="YES"), [None], id="CT multi-energy: none"),
    pytest.param(ct(RescaleType="US"), [None], id="CT RescaleType US: none"),
    pytest.param(ct(RescaleType="MGML"), [(None, "mgpermL", None)], id="CT RescaleType MGML: mg/mL"),
    pytest.param(ct(RescaleType="HU_MOD"), [None], id="CT RescaleType HU_MOD: none"),
    pytest.param(ct(RescaleType="Houndsfield  Unit"), [HU], id="CT RescaleType 'Houndsfield Unit': HU"),
    pytest.param(ct(RescaleType="HOUNSFIELD UNITS"), [HU], id="CT RescaleType 'HOUNSFIELD UNITS': HU"),
    pytest.param(mr(RescaleType="10^-3mm^2/s", RescaleSlope=1, RescaleIntercept=0), [("113041", "um2perms", None)],
                 id="MR RescaleType 10^-3mm^2/s: ADC um2/ms"),
    pytest.param(mr(RescaleType="NORMALIZED"), [None], id="MR RescaleType NORMALIZED: none"),
    pytest.param(modality_lut("CR", "OD"), [None], id="CR Modality LUT Type OD: none"),
    pytest.param(modality_lut("XA", "PCT"), [(None, "percent", None)], id="Modality LUT Type PCT: percent"),
    pytest.param(mr(RealWorldValueMappingSequence=Sequence([rwvm(("DCM", "113041", "Apparent Diffusion Coefficient"), ("UCUM", "um2/s", "um2/s"))])),
                 [("113041", "um2pers", None)], id="MR RWVM ADC um2/s"),
    pytest.param(mr(RealWorldValueMappingSequence=Sequence([rwvm(("DCM", "113040", "Lossy Compression"), ("UCUM", "ms", "ms"))])),
                 [(None, "ms", "Lossy Compression")], id="RWVM quantity not allowed: description"),
    pytest.param(mr(RealWorldValueMappingSequence=Sequence([rwvm(None, ("UCUM", "mm2/s", "mm2/s"), explanation="Philips ADC map")])),
                 [(None, "mm2pers", "Philips ADC map")], id="RWVM no quantity: LUT Explanation and unit"),
    pytest.param(mr(RealWorldValueMappingSequence=Sequence([rwvm(("SRT", "T-D0050", "Fat"), ("UCUM", "%", "%"), name_code=("SRT", "G-C1C6", "Quantity"))])),
                 [(None, "percent", "Fat")], id="RWVM SRT quantity (tissue, not allowed): description"),
    pytest.param(mr(RealWorldValueMappingSequence=Sequence([rwvm(("SCT", "256674009", "Fat"), ("UCUM", "%", "%"))])),
                 [("256674009", "percent", None)], id="RWVM SCT fat percent"),
    pytest.param(mr(RealWorldValueMappingSequence=Sequence([rwvm(None, ("UCUM", "{counts}", "counts"), explanation="x"),
                                                            rwvm(("DCM", "113063", "T1"), ("UCUM", "ms", "ms"))])),
                 [("113063", "ms", None)], id="RWVM two items: the one with a type code"),
    pytest.param(mr(RealWorldValueMappingSequence=Sequence([rwvm(("DCM", "113063", "T1"), ("99X", "foo", "foo"))])),
                 [("113063", None, None)], id="RWVM non-UCUM unit: type only"),
    pytest.param(pet("GML"), [("126401", "gpermL", None)], id="PET GML, no SUVType: SUVbw g/mL"),
    pytest.param(pet("GML", "LBMJANMA"), [("126405", "gpermL", None)], id="PET GML LBMJANMA"),
    pytest.param(pet("CM2ML", "BSA"), [("126403", "cm2permL", None)], id="PET CM2ML BSA"),
    pytest.param(pet("BQML", "BW"), [("110821", "BqpermL", None)], id="PET BQML with SUVType BW: activity Bq/mL"),
    pytest.param(pet("CNTS"), [("110821", None, None)], id="PET CNTS: activity, no unit"),
    pytest.param(pet("CPS"), [("110821", "pers", None)], id="PET CPS: per second"),
    pytest.param(pet("STDDEV"), [None], id="PET STDDEV: none"),
    pytest.param(ENHANCED_MR, [("113041", "um2pers", None), ("113063", "ms", None), ("113041", "um2pers", None), ("113041", "um2pers", None)],
                 id="enhanced MR: Shared ADC, frame 2 PerFrame T1"),
    pytest.param(dataset(Modality="CT", NumberOfFrames=2, SOPClassUID=pydicom.uid.EnhancedCTImageStorage,
                         SharedFunctionalGroupsSequence=Sequence([fg(rescale="HU")]),
                         PerFrameFunctionalGroupsSequence=Sequence([Dataset(), fg(rescale="US")])),
                 [HU, None], id="enhanced CT: Shared HU, frame 2 PerFrame US"),
])
def test_imaging_metric(context, ds, expected):
    assert read_frames(ds, context, metric) == expected


def test_frames_with_the_shared_metric_use_the_same_object(context):
    metrics = read_frames(ENHANCED_MR, context, lambda store: store.sphn_imaging_metric)
    assert metrics[0] is metrics[2] is metrics[3]
    assert metrics[1] is not metrics[0]


def test_without_ucum_terminology_the_unit_is_encoded_unchecked(make_context):
    context = make_context(ucum=False)
    assert read_frames(pet("BQML"), context, metric) == [("110821", "Bqperml", None)]
