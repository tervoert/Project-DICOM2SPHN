# Physiologic State

The physiologic state describes the state of the patient during a (cardiac) PET acquisition: *at rest* or *under cardiac stress*. The cardiac procedural state describes the step of a cardiac protocol: *reinjection*, *redistribution* or *delayed redistribution*.

This document describes how DICOM2SPHN extracts the SPHN subject physiologic state and cardiac procedural state code of the SPHN PositronEmissionTomographyImagingFrame from the DICOM metadata, and the design decisions that were made.


## SPHN properties

The SPHN schema (release 2026.1) has two properties of the SPHN Positron Emission Tomography Imaging Frame (both cardinality 0:1, no subclasses allowed):

| SPHN property | Value | Allowed codes |
|---|---|---|
| *has subject physiologic state* | an SPHN PhysiologicState with one code | SNOMED CT `128975004 \| Resting state \|`, `432655005 \| Cardiac stress state \|` |
| *has cardiac procedural state code* | an SPHN Code | DCM `109092 \| Reinjection State \|`, `109093 \| Redistribution State \|`, `109094 \| Delayed Redistribution State \|` |

The pydantic models are `SPHNPositronEmissionTomographyImagingFrame` in [sphn_positron_emission_tomography_imaging_frame.py](../src/dicom2sphn/sphn_concepts/sphn_positron_emission_tomography_imaging_frame.py) and `SPHNPhysiologicState` in [sphn_physiologic_state.py](../src/dicom2sphn/sphn_concepts/sphn_physiologic_state.py). Other imaging frames have no such properties.


## DICOM sources

The **Patient Physiological State Macro** ([C.7.6.16.2.20](https://dicom.nema.org/medical/dicom/current/output/chtml/part03/sect_C.7.6.16.2.html), a functional group macro of the enhanced multi-frame images) has:

* Patient Physiological State Sequence (0018,9771): one item, describing the physiological state of the patient for the frame;
* \> Patient Physiological State Code Sequence (0018,9772): one item, from [CID 3101 Cardiac Procedural State Value](https://dicom.nema.org/medical/dicom/current/output/chtml/part16/sect_CID_3101.html).

It is read from the **Per-Frame Functional Groups Sequence (5200,9230)**, else the **Shared Functional Groups Sequence (5200,9229)**, else the instance level (not in the DICOM standard, but used when present).

CID 3101 contains both kinds of states, so one code gives one of the two SPHN properties:

| DICOM code | SPHN property | SPHN code |
|---|---|---|
| `(SCT, 128975004, "Resting State")` | has subject physiologic state | SNOMED CT `128975004` |
| `(SCT, 432655005, "Cardiac Stress State")` | has subject physiologic state | SNOMED CT `432655005` |
| `(DCM, 109092, "Reinjection State")` | has cardiac procedural state code | DCM `109092` |
| `(DCM, 109093, "Redistribution State")` | has cardiac procedural state code | DCM `109093` |
| `(DCM, 109094, "Delayed Redistribution State")` | has cardiac procedural state code | DCM `109094` |
| `(SRT, F-01604, "Resting State")` (older [CID 3102 Rest-Stress](https://dicom.nema.org/medical/dicom/2018e/output/chtml/part16/sect_CID_3102.html)) | has subject physiologic state | SNOMED CT `128975004` |
| `(DCM, 109091, "Cardiac Stress State")` (older CID 3102) | has subject physiologic state | SNOMED CT `432655005` |
| any other code | none (warning) | |

The mapping is `DataConverter.dicom_physiological_state_code_dict` in [data_converter.py](../src/dicom2sphn/data_converter.py).


## How the values are determined

* The **instance level** value is read by `get_instance_metadata_from_dicom()` ([dicom_instance_reader.py](../src/dicom2sphn/dicom_instance_reader.py)), once per instance.
* The **Shared** value is read once per instance, and the **PerFrame** value for every frame, by `get_frame_metadata_from_dicom()` ([dicom_frame_reader.py](../src/dicom2sphn/dicom_frame_reader.py)).
* For every frame, `create_sphn_physiologic_state_for_frame()` selects the first available value (PerFrame, Shared, instance level) and creates the SPHN PhysiologicState or the SPHN Code. They are used by the SPHN PET ImagingFrame ([dw_frame_processor.py](../src/dicom2sphn/dw_frame_processor.py)).
* More than one item in a sequence: the first item is used (warning).

### Functions

The functions are in [dicom_physiologic_state_reader.py](../src/dicom2sphn/dicom_physiologic_state_reader.py).

| Function | Purpose |
|---|---|
| `get_physiological_state_from_dicom()` | Reads the Patient Physiological State Sequence of a functional group item or the instance |
| `convert_physiological_state_code_item()` | Converts the code item to the SPHN property and code |
| `create_sphn_physiologic_state_for_frame()` | Selects the value of the frame and creates the SPHN PhysiologicState or cardiac procedural state code |


## Examples

| DICOM | SPHN PET ImagingFrame |
|---|---|
| Shared: `(SCT, 128975004, "Resting State")` | every frame: physiologic state `128975004` |
| PerFrame frame 1: `(SCT, 432655005)`, frame 2: `(DCM, 109092)` | frame 1: physiologic state `432655005`; frame 2: cardiac procedural state `109092` |
| Shared: resting, PerFrame frame 1: cardiac stress | frame 1: `432655005` (PerFrame first); other frames: `128975004` |
| `(SRT, F-01604)` or `(DCM, 109091)` (CID 3102) | `128975004` or `432655005` |
| `(SCT, 128976003, "Exercise state")` | none (warning: not allowed by SPHN) |
| Legacy PET Image without the sequence | none |

In the test data (97 patients) there is no Enhanced PET image and no Patient Physiological State Sequence: the PET images are legacy PET Image Storage, so the PET frames have no physiologic state.


## Design decisions

### One code, two properties

The macro has one code per frame from CID 3101, which mixes the physiologic states (SNOMED CT) and the cardiac procedural states (DCM). The code decides which SPHN property is filled; a frame never has both.

### The older CID 3102 codes are mapped

Older DICOM editions coded the rest/stress state with CID 3102 (`SRT F-01604`, `DCM 109091`). They mean the same as the current SNOMED CT codes, so they are mapped to them.

### No other codes

CID 3101 is extensible, but SPHN allows only the listed codes and no subclasses. Other codes (e.g. an exercise state) are not used, with a warning.

### Patient State (0038,0500) is not used

The Patient State of the Patient Medical module is a free text describing the condition of the patient ("comatose, disoriented, vision impaired, etc."), not the rest/stress state of the acquisition. In the test data it is empty or `A9`.
