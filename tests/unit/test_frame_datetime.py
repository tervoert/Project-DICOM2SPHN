"""The start and end datetime of an imaging frame (dicom_frame_datetime_reader). Local timezone: Europe/Zurich
(winter +01:00, summer +02:00)."""
from zoneinfo import ZoneInfo

import pydicom
import pytest
from pydicom import Dataset
from pydicom.sequence import Sequence
from synthetic import dataset, multiframe, read_first_frame, read_frames, read_instance

from dicom2sphn.sphn_concepts.sphn_imaging_frame import SPHNImagingFrame


@pytest.fixture
def zurich_context(make_context):
    context = make_context(local_timezone=ZoneInfo("Europe/Zurich"))
    context.add_only_unique_sphn_imaging_frames = False   # The datetimes are only set when not only unique frames are added
    return context


def content(dt: str | None = None, duration_ms: float | None = None) -> Dataset:
    """A functional group with a Frame Content Sequence"""
    c = Dataset()
    if dt is not None:
        c.FrameAcquisitionDateTime = dt
    if duration_ms is not None:
        c.FrameAcquisitionDuration = duration_ms
    return dataset(FrameContentSequence=Sequence([c]))


def enhanced(n: int, shared: Dataset | None = None, perframe: list[Dataset] | None = None, top_dt: str | None = None,
             top_duration: float | None = None, tz: str | None = None) -> Dataset:
    d = multiframe("MR", pydicom.uid.EnhancedMRImageStorage, n, shared, perframe)
    if top_dt:
        d.AcquisitionDateTime = top_dt
    if top_duration is not None:
        d.AcquisitionDuration = top_duration
    if tz:
        d.TimezoneOffsetFromUTC = tz
    return d


def legacy(date=None, time=None, dt=None, duration=None, n=None, tz=None, sop=pydicom.uid.CTImageStorage, modality="CT") -> Dataset:
    d = dataset(Modality=modality, SOPClassUID=sop)
    for keyword, value in (("AcquisitionDate", date), ("AcquisitionTime", time), ("AcquisitionDateTime", dt),
                           ("NumberOfFrames", n), ("TimezoneOffsetFromUTC", tz)):
        if value:
            setattr(d, keyword, value)
    if duration is not None:
        d.AcquisitionDuration = duration
    return d


def iso(value) -> str | None:
    return value.isoformat(timespec="milliseconds") if value is not None else None


def start_end(store) -> tuple[str | None, str | None]:
    return iso(store.frame_start_datetime), iso(store.frame_end_datetime)


@pytest.mark.parametrize(("ds", "expected"), [
    # Legacy single frame
    pytest.param(legacy("20240115", "101530.25"), [("2024-01-15T10:15:30.250+01:00", None)], id="legacy Date and Time, no duration"),
    pytest.param(legacy("20240115", "101530", duration=12.5),
                 [("2024-01-15T10:15:30.000+01:00", "2024-01-15T10:15:42.500+01:00")], id="legacy with AcquisitionDuration"),
    pytest.param(legacy("20240715", "080000", duration=60),
                 [("2024-07-15T08:00:00.000+02:00", "2024-07-15T08:01:00.000+02:00")], id="legacy summer time"),
    pytest.param(legacy("20240115", "101530", dt="20240115111111"), [("2024-01-15T11:11:11.000+01:00", None)],
                 id="legacy AcquisitionDateTime before Date and Time"),
    pytest.param(legacy(dt="20240115101530-0500"), [("2024-01-15T10:15:30.000-05:00", None)], id="legacy AcquisitionDateTime with offset"),
    pytest.param(legacy("20240115", "101530", tz="+0000", duration=1),
                 [("2024-01-15T10:15:30.000+00:00", "2024-01-15T10:15:31.000+00:00")], id="legacy TimezoneOffsetFromUTC"),
    pytest.param(legacy("20240115"), [("2024-01-15T00:00:00.000+01:00", None)], id="legacy only the date"),
    pytest.param(legacy(time="101530"), [(None, None)], id="legacy no date: none"),
    pytest.param(legacy("20240115", "101530", duration=-3), [("2024-01-15T10:15:30.000+01:00", None)], id="negative duration: no end"),
    pytest.param(legacy("20240115", "101530", duration=0),
                 [("2024-01-15T10:15:30.000+01:00", "2024-01-15T10:15:30.000+01:00")], id="zero duration: end is start"),
    # Legacy multi-frame without functional groups: the instance start only for frame 1, no end
    pytest.param(legacy("20240115", "101530", duration=9, n=3, sop=pydicom.uid.XRayAngiographicImageStorage, modality="XA"),
                 [("2024-01-15T10:15:30.000+01:00", None), (None, None), (None, None)], id="legacy multi-frame XA"),
    # Enhanced multi-frame
    pytest.param(enhanced(3, perframe=[content("20240115101530.000", 500), content("20240115101530.500", 500),
                                       content("20240115101531.000", 250)]),
                 [("2024-01-15T10:15:30.000+01:00", "2024-01-15T10:15:30.500+01:00"),
                  ("2024-01-15T10:15:30.500+01:00", "2024-01-15T10:15:31.000+01:00"),
                  ("2024-01-15T10:15:31.000+01:00", "2024-01-15T10:15:31.250+01:00")], id="PerFrame datetime and duration (ms)"),
    pytest.param(enhanced(2, shared=content(duration_ms=1000), perframe=[content("20240115101530"), content("20240115101531")]),
                 [("2024-01-15T10:15:30.000+01:00", "2024-01-15T10:15:31.000+01:00"),
                  ("2024-01-15T10:15:31.000+01:00", "2024-01-15T10:15:32.000+01:00")], id="PerFrame datetime and Shared duration"),
    pytest.param(enhanced(2, shared=content("20240115101530", 2000)),
                 [("2024-01-15T10:15:30.000+01:00", "2024-01-15T10:15:32.000+01:00")] * 2, id="Shared datetime only"),
    pytest.param(enhanced(2, shared=content("20240115090000"), perframe=[content("20240115101530"), content()]),
                 [("2024-01-15T10:15:30.000+01:00", None), ("2024-01-15T09:00:00.000+01:00", None)], id="PerFrame before Shared"),
    pytest.param(enhanced(2, top_dt="20240115101530", top_duration=300.0),
                 [("2024-01-15T10:15:30.000+01:00", None), (None, None)],
                 id="no Frame Content: the instance AcquisitionDateTime for frame 1, no end"),
    pytest.param(enhanced(1, perframe=[content("20240115101545", 100)], top_dt="20240115101530", top_duration=300.0),
                 [("2024-01-15T10:15:45.000+01:00", "2024-01-15T10:15:45.100+01:00")], id="Frame Content before the instance level"),
    pytest.param(enhanced(1, perframe=[content("20240115101530", 100)], tz="+0530"),
                 [("2024-01-15T10:15:30.000+05:30", "2024-01-15T10:15:30.100+05:30")], id="enhanced TimezoneOffsetFromUTC"),
    pytest.param(enhanced(1, perframe=[content("XXXX", 100)], top_dt="20240115101530"),
                 [("2024-01-15T10:15:30.000+01:00", None)], id="invalid FrameAcquisitionDateTime: the instance level"),
])
def test_frame_datetimes(zurich_context, ds, expected):
    assert read_frames(ds, zurich_context, start_end) == expected


@pytest.mark.parametrize("ds", [
    pytest.param(legacy("20240115", "101530", duration=12.5), id="legacy"),
    pytest.param(enhanced(2, perframe=[content("20240115101530", 500), content("20240115101531", 500)]), id="enhanced"),
])
def test_only_unique_frames_no_datetimes(zurich_context, ds):
    zurich_context.add_only_unique_sphn_imaging_frames = True
    assert set(read_frames(ds, zurich_context, start_end)) == {(None, None)}


def test_only_unique_frames_still_reads_the_instance_start(zurich_context):
    """The start of the instance is used for the contrast agent and radiopharmaceutical events"""
    zurich_context.add_only_unique_sphn_imaging_frames = True
    read_instance(legacy("20240115", "101530"), zurich_context)
    assert zurich_context.data_store.acquisition_start_datetime is not None
    assert zurich_context.data_store.instance_level_acquisition_duration is None


def test_frame_json(zurich_context, sphn_schema):
    store = read_first_frame(legacy("20240115", "101530.123", duration=1.5), zurich_context)
    frame = SPHNImagingFrame(sphn_schema=sphn_schema, has_start_datetime=store.frame_start_datetime, has_end_datetime=store.frame_end_datetime)
    j = frame.get_json_dict({}, "src")
    assert j.get("sphn:hasStartDateTime") == "2024-01-15T10:15:30.123+01:00"
    assert j.get("sphn:hasEndDateTime") == "2024-01-15T10:15:31.623+01:00"
