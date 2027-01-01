# Clinical Trial Study

DICOM2SPHN can write an SPHN **ClinicalTrialStudy** for each clinical trial or research protocol that the DICOM studies of a patient name. This works for all image types (CT, MR, PET, X-ray and whole-slide images) and does not need the SDPI schema. It is **off by default** (see [Configuration](#configuration)).

## The SPHN concept

`sphn:ClinicalTrialStudy` "describes a study, research or clinical trial". In the SPHN 2027.1 schema it has three properties, and all three come from DICOM:

| SPHN property | Cardinality | DICOM source |
|---|---|---|
| *has identifier* | 0:1 | Clinical Trial Protocol ID (0012,0020) |
| *has name* | 0:1 | Clinical Trial Protocol Name (0012,0021), type 2, so it can be empty |
| *has imaging procedure* | 0:n, SPHN ImagingProcedure | the Imaging Procedures of the DICOM studies that name this protocol |

No other concept points to it, and it has no *has subject pseudo identifier* or *has source system*. It is linked to the patient only through its Imaging Procedures. So the SPHN Connector expects it in `supporting_concepts`, not in `content` (since 2027-01-01, [step 12 of the brief](SDPI-Implementation-Brief.md#12-json-format-for-the-sphn-connector-done-2027-01-01)). `supporting_concepts` is an object after `content` with the same form, a list per concept, and it is only written when the patient has a trial. The trial refers to its Imaging Procedures in `content` by `id`.

The attributes are in the DICOM Clinical Trial Subject Module (PS3.3 C.7.1.3). It is on patient level in the DICOM information model, but it is written in every instance. DICOM2SPHN reads it from every instance that it converts.

## Rules

- **When**: a protocol needs a Protocol ID or a Protocol Name. White space only counts as empty. With neither there is no concept and no warning.
- **Research collections count too**: the SPHN definition includes "study, research", so e.g. the protocol `HTAN-HMS` of the IDC images is accepted. DICOM2SPHN does not try to tell a trial from a research collection.
- **One identifier**: the main Protocol ID. DICOM can list more in the Other Clinical Trial Protocol IDs Sequence (0012,0023), e.g. an NCT number with the issuer (0012,0022) `ClinicalTrials.gov`, but SPHN allows only one. The others are logged (debug level), not stored.
- **One concept per protocol and patient**: DICOM studies with the same Protocol ID share one ClinicalTrialStudy that lists all their Imaging Procedures. Without a Protocol ID the name is the key. When the same Protocol ID comes with different names, the first name that is not empty is kept, with a warning.
- **Different protocols in one DICOM study** (between its series or instances): one concept per protocol, each linked to the Imaging Procedure, with a warning.
- **Only stored Imaging Procedures**: with `add_only_unique_sphn_imaging_procedures = true` a duplicate Imaging Procedure is not stored; the trial links the stored one that is equal to it. A study without an Imaging Procedure gives no link, and a trial without any link is not written.
- **Not stored**, because the concept has no property for it: the sponsor (0012,0010), the site (0012,0030 and 0031), the subject ID in the trial (0012,0040), the time point (0012,0050) and the consent for trial use (0012,0083). The Protocol ID, the Protocol Name and the sponsor are logged once per study (info level). **The trial subject ID is never read or logged**: it identifies the person in the trial.

## Configuration

```toml
[data_processing]
add_clinical_trial_study = false
```

Optional, `false` when it is missing. It is off by default for two reasons:

- the output of existing patients does not change;
- the DICOM de-identification profile (PS3.15 Table E.1-1) replaces the Protocol ID, possibly with a dummy value, so the value can be sensitive or without meaning. Check the values of your data before you switch it on.

A value other than `true` or `false` (or the strings `"true"` and `"false"`) stops the program at start-up.

## Code

- [sphn_clinical_trial_study.py](../src/dicom2sphn/sphn_concepts/sphn_clinical_trial_study.py): the class `SPHNClinicalTrialStudy`.
- [dicom_clinical_trial_reader.py](../src/dicom2sphn/dicom_clinical_trial_reader.py): `get_clinical_trial_metadata_from_dicom` collects the protocols per DICOM study, from each converted instance; `add_clinical_trial_studies_of_the_study` links the stored Imaging Procedure of the study at the end of the study.
- [data_store.py](../src/dicom2sphn/data_store.py): `generate_json_string_for_sphn_connector` writes the trials in `supporting_concepts`.
- Tests: [test_clinical_trial_study.py](../tests/unit/test_clinical_trial_study.py), and the place in the output in [test_connector_json.py](../tests/unit/test_connector_json.py).

## Not checked

- Whether the SPHN Connector accepts the concept. The JSON files with a trial are valid against the JSON schema of the Connector (97 radiology patients, with and without SDPI, see [SPHN-Connector-Test.md](SPHN-Connector-Test.md#checked-without-the-connector)), but they were not uploaded to the Connector yet.
- Which values the protocols on other PACS have. The check on Orthanc is in step 9 of [SDPI-Implementation-Brief.md](SDPI-Implementation-Brief.md#9-clinical-trial-study-done-2026-12-23).
