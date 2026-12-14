# SPHN ImagingFrame: start and end datetime

The SPHN ImagingFrame and its child concepts (CT, MR, PET and X-ray ImagingFrame) have an optional `has_start_datetime` and `has_end_datetime` (both 0:1, `xsd:dateTime`). They are read in [dicom_frame_datetime_reader.py](../src/dicom2sphn/dicom_frame_datetime_reader.py), called from [dicom_instance_reader.py](../src/dicom2sphn/dicom_instance_reader.py) and [dicom_frame_reader.py](../src/dicom2sphn/dicom_frame_reader.py), and set on the frame in [dw_frame_processor.py](../src/dicom2sphn/dw_frame_processor.py).

## Only when not adding only unique frames

The datetimes differ for almost every frame. With `add_only_unique_sphn_imaging_frames = true` (section `[data_processing]` of the configuration) they would make every frame unique and defeat the de-duplication. They are therefore **only read and added when `add_only_unique_sphn_imaging_frames = false`**. With `true` (the default), the frames have no start and end datetime, as before.

## DICOM sources

| Level | Start | Duration | Unit of the duration |
|---|---|---|---|
| PerFrame | Per-frame Functional Groups Sequence `(5200,9230)` > Frame Content Sequence `(0020,9111)` > Frame Acquisition DateTime `(0018,9074)` | > Frame Acquisition Duration `(0018,9220)` | milliseconds |
| Shared | Shared Functional Groups Sequence `(5200,9229)` > Frame Content Sequence `(0020,9111)` > Frame Acquisition DateTime `(0018,9074)` | > Frame Acquisition Duration `(0018,9220)` | milliseconds |
| Instance | Acquisition DateTime `(0008,002A)`, otherwise Acquisition Date `(0008,0022)` combined with Acquisition Time `(0008,0032)` | Acquisition Duration `(0018,9073)` | seconds |

References: [Frame Content macro (C.7.6.16.2.2)](https://dicom.nema.org/medical/dicom/current/output/chtml/part03/sect_C.7.6.16.2.html#sect_C.7.6.16.2.2.1), [CT Image module (C.8.2.1)](https://dicom.nema.org/medical/dicom/current/output/chtml/part03/sect_C.8.2.html), [Enhanced CT (C.8.15.2)](https://dicom.nema.org/medical/dicom/current/output/chtml/part03/sect_C.8.15.2.html#table_C.8-114), [Enhanced MR (C.8.13)](https://dicom.nema.org/medical/dicom/current/output/chtml/part03/sect_C.8.13.html#table_C.8-79), [Enhanced PET (C.8.22.3)](https://dicom.nema.org/medical/dicom/current/output/chtml/part03/sect_C.8.22.3.html#table_C.8.22-3).

## Rules

1. **Start datetime**, first available:
   1. PerFrame Frame Acquisition DateTime;
   2. Shared Frame Acquisition DateTime (the same for all frames of the instance);
   3. the instance-level acquisition start (Acquisition DateTime, otherwise Acquisition Date + Acquisition Time). This is the start of the acquisition of the whole instance, so it is only used for single-frame instances and for the **first frame** of a multi-frame instance. The other frames of a multi-frame instance without a Frame Content Sequence get no start datetime.
2. **Duration**, from the same kind of level as the start:
   * frame-level start: PerFrame Frame Acquisition Duration, otherwise Shared Frame Acquisition Duration (milliseconds → seconds);
   * instance-level start: Acquisition Duration (seconds), **only for single-frame instances**. In an enhanced multi-frame instance it is the duration of the whole acquisition, not of a frame.
3. **End datetime** = start datetime + duration. DICOM has no end datetime; without a duration the frame has no end datetime. A negative or non-numeric duration is ignored with a warning; a duration of 0 gives end = start.
4. **Time zone.** DICOM dates and times are local. A DateTime with its own offset (e.g. `20240115101530-0500`) keeps it; otherwise the Timezone Offset From UTC `(0008,0201)` is used, else the configured local time zone (`[dicom_options]`, e.g. Europe/Zurich, with daylight saving time). Missing parts of a date or time are completed with the earliest value (e.g. a date only gives 00:00:00), as for the other datetimes.
5. In the JSON the datetimes are written in ISO 8601 with milliseconds and offset, e.g. `"sphn:hasStartDateTime": "2024-01-15T10:15:30.123+01:00"`.

The instance-level acquisition start is always read (also with `add_only_unique_sphn_imaging_frames = true`), because it is also the fallback for the contrast agent and radiopharmaceutical administration times; the Acquisition Duration and the Frame Content Sequence are only read when the frame datetimes are added.

## Examples

| Instance | Frame | Start | End |
|---|---|---|---|
| CT, Acquisition Date `20240115`, Time `101530`, Acquisition Duration `12.5` | 1 | `2024-01-15T10:15:30.000+01:00` | `2024-01-15T10:15:42.500+01:00` |
| Enhanced MR, PerFrame Frame Acquisition DateTime `20240115101530.5`, Duration `500` (ms) | n | `2024-01-15T10:15:30.500+01:00` | `2024-01-15T10:15:31.000+01:00` |
| Enhanced MR, only Acquisition DateTime `20240115101530` and Acquisition Duration `300` | 1 | `2024-01-15T10:15:30.000+01:00` | — |
| | 2 … n | — | — |
| XA multi-frame, Acquisition Date and Time, no functional groups | 1 | the acquisition start | — |
| | 2 … n | — | — |

## Not (yet) used

* **Actual Frame Duration** `(0018,1242)` (milliseconds) of the legacy PET and NM images: the duration of a PET frame. It could give the end datetime of legacy PET frames.
* **Frame Time** `(0018,1063)` and **Frame Time Vector** `(0018,1065)` of legacy multi-frame instances (XA, XRF, US, NM): they could give the start of the frames after the first one.
* **Frame Reference DateTime** `(0018,9151)` (Frame Content macro): the time the frame refers to (e.g. the middle of a cardiac phase), not the acquisition start.
