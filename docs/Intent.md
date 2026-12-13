# Intent

The intent describes the purpose of the imaging procedure, e.g. *diagnostic*, *therapeutic*, *guidance* (of an intervention) or *screening*.

This document describes how DICOM2SPHN derives the SPHN Intent of the SPHN ImagingProcedure from the DICOM metadata, and the design decisions that were made.


## SPHN Intent

The SPHN schema (release 2026.1) links the SPHN Intent through *has intent* (cardinality 0:1) from the SPHN Imaging Procedure.

An SPHN Intent has **one code** (*has code*, cardinality 1:1): a descendant of SNOMED CT `363675004 | Intents (nature of procedure values) (qualifier value) |`. In the SPHN SNOMED CT release (2025-12-07) these are:

| SNOMED CT code | Meaning | Parent(s) |
|---|---|---|
| `261004008` | Diagnostic intent | Intents |
| `373825000` | Staging - procedure intent | Diagnostic |
| `262202000` | Therapeutic intent | Intents |
| `1279505009` | Combined diagnostic and therapeutic intent | Therapeutic, Diagnostic |
| `421974008` | Adjunct - intent | Therapeutic |
| `373846009` | Adjuvant - intent | Therapeutic |
| `373808002` | Curative - procedure intent | Therapeutic |
| `1290527003` | Life-sustaining intent | Therapeutic |
| `373847000` | Neoadjuvant intent | Therapeutic |
| `399707004` | Supportive - procedure intent | Therapeutic |
| `360271000` | Prophylaxis - procedure intent | Therapeutic, Preventive |
| `129428001` | Preventive - procedure intent | Intents |
| `360156006` | Screening - procedure intent | Intents |
| `429892002` | Guidance intent | Intents |
| `363676003` | Palliative - procedure intent | Intents |
| `447295008` | Forensic intent | Intents |

The pydantic model is `SPHNIntent` in [sphn_intent.py](../src/dicom2sphn/sphn_concepts/sphn_intent.py). In the JSON output the intent is written inline in the ImagingProcedure.


## DICOM sources

DICOM has no attribute for the intent itself, and no code table for the reasons of a procedure. The intent is derived from the reason of the procedure, in this order of preference:

| Rank | DICOM attribute | Level | Content |
|---|---|---|---|
| 1 | Reason For Performed Procedure Code Sequence (0040,1012) | Study (General Study module) | Codes |
| 2 | Request Attributes Sequence (0040,0275) > Reason for Requested Procedure Code Sequence (0040,100A) | Series | Codes |
| 3 | Request Attributes Sequence (0040,0275) > Reason for the Requested Procedure (0040,1002) | Series | Free text |
| 4 | The Code Meanings of the Procedure Code Sequence (0008,1032), Performed Protocol Code Sequence (0040,0260), and Request Attributes Sequence (0040,0275) > Requested Procedure Code Sequence (0032,1064) and Scheduled Protocol Code Sequence (0040,0008) | Study, series | Text (e.g. `MG SCREENING BILATERAL`) |
| 5 | Study Description (0008,1030), Performed Procedure Step Description (0040,0254), Requested Procedure Description (0032,1060) (also in the Request Attributes Sequence) | Study, series | Free text (e.g. `CT BIOPSY LUNG`) |

See the [General Study module](https://dicom.nema.org/medical/dicom/current/output/chtml/part03/sect_C.7.2.html#table_C.7-3), the [General Series module](https://dicom.nema.org/medical/dicom/current/output/chtml/part03/sect_C.7.3.html#table_C.7-5a) and the [Request Attributes Macro](https://dicom.nema.org/medical/dicom/current/output/chtml/part03/sect_10.6.html#table_10-9).

The reason is usually a clinical indication ("lung nodule", "r/o pneumonia"), not an intent. The procedure descriptions and Code Meanings (ranks 4 and 5) sometimes name the intent (e.g. "screening mammo", "CT biopsy"); they are only matched with keywords (the procedure codes are not intent codes). Most of the time no intent can be derived, and then the ImagingProcedure has no intent.

The Series Description is not used: it describes one series (e.g. a reconstruction), not the procedure.


## How the intent is determined

### Collecting the candidates

For every instance, `get_study_metadata_from_dicom()` calls `get_intent_candidates_from_dicom()`, which converts the five sources to SNOMED CT intent codes and adds them to the intent candidates of the study (`DataStore.intent_candidate_list`, reset per study). Each (source, code) is added only once, and each text is checked only once per study (`DataStore.intent_checked_text_list`), as the descriptions are usually the same in all instances. The Request Attributes Sequence is at the series level, so the series of a study can have different candidates.

After the last series of the study, the study processor (`DWStudyProcessor`) calls `create_sphn_intent_for_procedure()`, which selects one intent and sets *has intent* of the ImagingProcedure.

### Converting a code

A code sequence item (sources 1 and 2):

* **SNOMED CT** (`SCT`), or **SNOMED-RT** (`SRT`, `SNM3`) converted to SNOMED CT: used as is when it is a descendant of `363675004`;
* **otherwise** (another coding scheme, or a SNOMED CT code that is not an intent, e.g. a disorder): the keywords in the Code Meaning, as for the free text.

The code is checked with the SNOMED CT terminology when it is configured (`snomed-ct-CH_file_path`), or else with the built-in table of the intent codes above (`SNOMED_CT_INTENT_CODES`).

### Keywords in the free text

The text is converted to upper case, and the keywords are matched as whole words (no letter or digit before or after):

| Keywords | SNOMED CT code |
|---|---|
| DIAGNOSTIC, DIAGNOSIS, DIAGNOSTIK, DIAGNOSTISCH(E), DIAGNOSTIQUE, DIAGNOSTICO/A | `261004008` Diagnostic intent |
| R/O, RULE OUT, RULED OUT, RULING OUT | `261004008` Diagnostic intent |
| EXCLUDE(D), EXCLUSION, AUSSCHLUSS, EXCLURE, ESCLUDERE, ESCLUSIONE | `261004008` Diagnostic intent |
| SUSPECTED, SUSPICION, SUSP., V.A. (Verdacht auf), VERDACHT, SOSPETTO/A | `261004008` Diagnostic intent |
| DD (differential diagnosis) | `261004008` Diagnostic intent |
| `?` before a word (`?PE`, `? appendicitis`, `(?PE)`) or at the end of the text (`Pneumonia?`) | `261004008` Diagnostic intent |
| STAGING | `373825000` Staging - procedure intent |
| THERAPEUTIC, THERAPEUTISCH(E), THÉRAPEUTIQUE, TERAPEUTICO/A | `262202000` Therapeutic intent |
| GUIDANCE, GUIDED, GESTEUERT(E), GUIDAGE, GUIDATO/A | `429892002` Guidance intent |
| BIOPSY, BIOPSIES, BIOPSIE(N), BIOPSIA, but not after POST-, POST, NACH or APRÈS ("post-biopsy follow-up") | `429892002` Guidance intent |
| SCREENING, DÉPISTAGE | `360156006` Screening - procedure intent |
| PREVENTIVE, PREVENTION, PRÄVENTIV(E), PRÉVENTIF/VE, PREVENTIVO/A, PROPHYLACTIC, PROPHYLAKTISCH(E), PROPHYLACTIQUE, PROFILATTICO/A | `129428001` Preventive - procedure intent |

German adjectives also match with the endings -E, -EN, -ER and -ES (e.g. "CT-gesteuerte Punktion"). The accented letters also match without the accent (DEPISTAGE, PRAVENTIV).

A `?` between two letters (e.g. `Th?rax`) means that characters of the text could not be decoded. Then no `?` of that text is used as a diagnostic question.

A text without a keyword is logged (INFO), so the keyword list can be extended with real data.

### Selecting one intent

The ImagingProcedure has at most one intent. `select_intent_code()` selects it from the candidates of the study:

1. A **diagnostic** intent (or a descendant, e.g. Staging) and a **therapeutic** intent (or a descendant, e.g. Prophylaxis): `1279505009 | Combined diagnostic and therapeutic intent |`.
2. An intent and a **more specific** intent (a descendant, e.g. Diagnostic and Staging): the more specific intent.
3. A **guidance** intent and a **diagnostic** intent (Diagnostic or Staging, not the combined intent): the guidance intent, whatever the source. For example "R/O malignancy, CT-guided biopsy" is Guidance.
4. Other **different** intents (e.g. Screening and Guidance): the intent of the preferred source (rank above), and else the first one found. The combined intent has the best rank of the diagnostic and therapeutic intents it replaces. The intents that are not used are logged as a warning.

### Functions

The functions are in [dicom_intent_reader.py](../src/dicom2sphn/dicom_intent_reader.py).

| Function | Purpose |
|---|---|
| `get_intent_candidates_from_dicom()` | Reads the five sources of an instance and adds the intent candidates to the study |
| `convert_code_sequence_item_to_intent_code_list()` | Converts a code sequence item: the intent code itself, or the keywords in the Code Meaning |
| `convert_text_to_intent_code_list()` | Finds the intent keywords and diagnostic questions in a free text |
| `is_valid_sphn_intent_code()` | Checks that a SNOMED CT code is a descendant of `363675004` |
| `is_intent_descendant_of()` | Checks the hierarchy of two intent codes |
| `get_intent_code_tuple()` | The SNOMED CT code with its label |
| `select_intent_code()` | Selects one intent from the candidates of the study |
| `create_sphn_intent_for_procedure()` | Creates the SPHN Intent of the ImagingProcedure |


## Examples

| DICOM | SPHN Intent |
|---|---|
| (0040,1012) `(SCT, 261004008, "Diagnostic intent")` | `261004008` Diagnostic intent |
| (0040,1012) `(SCT, 363675004, "Intents")` | none: not a descendant |
| (0040,100A) `(SCT, 59282003, "Pulmonary embolism")` | none: no keyword |
| (0040,100A) `(SCT, 59282003, "Suspected pulmonary embolism")` | `261004008` Diagnostic intent |
| (0040,100A) `(99LOCAL, X1, "Screening mammography")` | `360156006` Screening |
| (0040,1002) `R/O PE`, `?appendicitis`, `V.a. Pneumonie`, `Ausschluss Fraktur` | `261004008` Diagnostic intent |
| (0040,1002) `Staging Lungenkarzinom` | `373825000` Staging |
| (0040,1002) `CT-guided biopsy`, `CT-gesteuerte Punktion` | `429892002` Guidance intent |
| (0040,1002) `R/O malignancy, CT-guided biopsy`, `Staging, ultrasound-guided FNA` | `429892002` Guidance intent (before diagnostic) |
| (0040,1012) Diagnostic and (0040,1002) `CT-guided biopsy` | `429892002` Guidance intent (before diagnostic, whatever the source) |
| (0040,1002) `R/O abscess, therapeutic drainage` | `1279505009` Combined diagnostic and therapeutic intent |
| (0040,1002) `Lung nodule follow-up`, `post-therapy follow-up`, `treatment response` | none |
| (0040,1002) `Th?rax ?PE` | none: not decoded characters |
| (0040,1012) Screening and (0040,100A) Guidance | `360156006` Screening (preferred source), warning |
| (0008,1030) `MG SCREENING BILATERAL` | `360156006` Screening |
| (0008,1032) Code Meaning `CT BIOPSY LUNG OR MEDIASTINUM RIGHT` | `429892002` Guidance intent |
| (0008,1030) `post-biopsy follow-up`, `CT CHEST` | none |
| (0040,1002) `Screening` and (0008,1030) `CT guided biopsy` | `360156006` Screening (the reason before the description) |
| Instance 1: `R/O mass`, instance 2: `Staging` | `373825000` Staging (more specific) |

In the test data (97 patients, 96,523 instances) none of the three reason attributes has a value: only one patient has a Request Attributes Sequence, with an empty item. The descriptions and Code Meanings give an intent for 5 patients: Guidance for `CT_Biopsy_Bone`, `US_Biopsy`, `MRI Breast Biopsy` and `CT BIOPSY LUNG OR MEDIASTINUM RIGHT`, and Screening for `DIGITAL BILAT SCREENING MAMMO` / `MG SCREENING BILATERAL`.


## Design decisions

### No default intent

Almost all imaging is diagnostic, but an intent is only added when the DICOM data indicates it. An intent without evidence would be made-up data.

### Keywords, not THERAPY or TREATMENT

The words "therapy" and "treatment" are often used in diagnostic imaging ("post-therapy follow-up", "treatment response"), so they do not indicate a therapeutic intent. Only the adjective THERAPEUTIC (and its translations) is used.

### Diagnostic questions

A reason that asks a question ("rule out", "suspected", "?PE") is a diagnostic intent. A `?` only counts before a word or at the end of the text: in Swiss data, accented letters that could not be decoded often appear as `?`. A not decoded first letter (e.g. `?berweisung` for *Überweisung*) still looks like a question; this is a known limitation.

### One intent per imaging procedure

SPHN allows one intent (0:1). Diagnostic and therapeutic together have their own SNOMED CT code (combined); otherwise the most specific code and the most reliable source (performed before requested, code before text) are preferred.

### Guidance before diagnostic

An image-guided intervention (e.g. a biopsy) is often requested with a diagnostic question ("R/O malignancy, CT-guided biopsy"). The imaging itself guides the intervention, so the guidance intent is used. The combined diagnostic and therapeutic intent is not replaced by guidance: then the source decides.

### The intent is selected after the last series

The Request Attributes Sequence is at the series level, so all series of the study are read before the intent is selected.

### A built-in table when SNOMED CT is not configured

The intent codes are a small, stable part of SNOMED CT. Without the SNOMED CT terminology, the built-in table of the 16 intent codes is used to check the codes and the hierarchy.


## Not implemented

* Abbreviations like `BX` (biopsy) are not matched: they are too short to be recognized reliably.
* The procedure codes themselves (e.g. a SNOMED CT imaging procedure code) are not converted to an intent, only their Code Meaning is matched. The codes are used for the ImagingProcedure code, see [Imaging-Procedure-Code.md](Imaging-Procedure-Code.md).
* Codes of other coding schemes are not mapped; only their Code Meaning is used.
