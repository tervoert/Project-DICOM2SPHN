"""
dicom_clinical_trial_reader.py:
    Part of the example dicom2sphn package.
    It reads the DICOM Clinical Trial Subject Module (PS3.3 C.7.1.3) into the SPHN ClinicalTrialStudy, for all image types
    (see docs/Clinical-Trial-Study.md). Only with add_clinical_trial_study in the [data_processing] section of the configuration.
        - get_clinical_trial_metadata_from_dicom: per instance, collects the protocols of the DICOM study
          (Clinical Trial Protocol ID (0012,0020) and Clinical Trial Protocol Name (0012,0021))
        - add_clinical_trial_studies_of_the_study: per study, links the stored SPHN ImagingProcedure of the study to one
          SPHN ClinicalTrialStudy per protocol of the patient
    Not read or not stored: the sponsor, the site, the time point, the consent, and the Clinical Trial Subject ID (0012,0040),
        which identifies the person in the trial and is never written to the log.
"""
from pydicom import Dataset

from .context import Context
from .sphn_concepts.sphn_clinical_trial_study import SPHNClinicalTrialStudy
from .sphn_concepts.sphn_imaging_procedure import SPHNImagingProcedure
from .tools import is_valid_string


#
# Edwin 2026-12-23
#
def _get_text(value) -> str|None:
    """The value as a stripped string, or None when it is missing or white space only"""
    if value is None:
        return None
    text = str(value).strip()
    return text if is_valid_string(text) else None


#
# Edwin 2026-12-23
#
def _log_once(message: str, level: str, context: Context, indent: int) -> None:
    """Logs the message once per DICOM study (at the given level), and as a debug message after that"""
    data_store = context.data_store
    if data_store.clinical_trial_logged_message_set is None:
        data_store.clinical_trial_logged_message_set = set()
    if message in data_store.clinical_trial_logged_message_set:
        context.logger.debug(" "*(indent+0) + message)
        return
    data_store.clinical_trial_logged_message_set.add(message)
    getattr(context.logger, level)(" "*(indent+0) + message)


#
# Edwin 2026-12-23
#
def get_clinical_trial_protocol_key(protocol_id: str|None, protocol_name: str|None) -> tuple[str, str]|None:
    """The key of a protocol: ('id', Protocol ID), else ('name', Protocol Name), else None (no protocol)"""
    if protocol_id is not None:
        return ("id", protocol_id)
    if protocol_name is not None:
        return ("name", protocol_name)
    return None


#
# Edwin 2026-12-23
#
def get_clinical_trial_metadata_from_dicom(instance_ds: Dataset, context: Context, indent: int=0) -> None:
    """
    Collects the clinical trial protocol of the instance in data_store.clinical_trial_protocol_dict (study level).
    A protocol needs a Protocol ID or a Protocol Name that is not empty. The same Protocol ID with another name keeps
        the first name that is not empty, with a warning. The Other Clinical Trial Protocol IDs (0012,0023) are logged
        (debug level), not stored: SPHN allows only one identifier.
    Only with context.add_clinical_trial_study.
    """
    assert isinstance(instance_ds, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    if not context.add_clinical_trial_study:
        return

    data_store = context.data_store
    if data_store.clinical_trial_protocol_dict is None:
        data_store.clinical_trial_protocol_dict = {}

    protocol_id = _get_text(instance_ds.get("ClinicalTrialProtocolID", None))
    protocol_name = _get_text(instance_ds.get("ClinicalTrialProtocolName", None))
    key = get_clinical_trial_protocol_key(protocol_id, protocol_name)
    if key is None:
        return

    known = data_store.clinical_trial_protocol_dict.get(key)
    if known is None:
        data_store.clinical_trial_protocol_dict[key] = (protocol_id, protocol_name)
        _log_once(f"Clinical trial protocol in the DICOM study: Protocol ID '{protocol_id}', Protocol Name '{protocol_name}',"
                  f" Sponsor '{_get_text(instance_ds.get('ClinicalTrialSponsorName', None))}'", "info", context, indent)
    elif known[1] is None and protocol_name is not None:
        data_store.clinical_trial_protocol_dict[key] = (protocol_id, protocol_name)
    elif protocol_name is not None and protocol_name != known[1]:
        _log_once(f"Clinical trial Protocol ID '{protocol_id}' has different Protocol Names ('{known[1]}' and"
                  f" '{protocol_name}'); the first is used", "warning", context, indent)

    # The other protocol IDs (e.g. an NCT number with the issuer ClinicalTrials.gov): logged, not stored
    for item in instance_ds.get("OtherClinicalTrialProtocolIDsSequence", None) or []:
        other_id = _get_text(item.get("ClinicalTrialProtocolID", None))
        issuer = _get_text(item.get("IssuerOfClinicalTrialProtocolID", None))
        if other_id is not None:
            _log_once(f"Clinical trial protocol '{key[1]}' has the other Protocol ID '{other_id}' (issuer '{issuer}');"
                      " not stored (SPHN allows one identifier)", "debug", context, indent)


#
# Edwin 2026-12-23
#
def add_clinical_trial_studies_of_the_study(stored_imaging_procedure: SPHNImagingProcedure|None, context: Context, indent: int=0) -> None:
    """
    Links the SPHN ImagingProcedure that is stored for the DICOM study (the study's own one, or the equal one that was
        stored before with add_only_unique_sphn_imaging_procedures) to one SPHN ClinicalTrialStudy per protocol of the
        study, in data_store.sphn_clinical_trial_study_dict (patient level). Without a stored Imaging Procedure no
        link and no new ClinicalTrialStudy are made. Several protocols in one study give a warning.
    Call it at the end of the study, before data_store.reset_imaging_study_level().
    """
    assert stored_imaging_procedure is None or isinstance(stored_imaging_procedure, SPHNImagingProcedure)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    if not context.add_clinical_trial_study:
        return

    data_store = context.data_store
    protocols = data_store.clinical_trial_protocol_dict or {}
    if len(protocols) == 0:
        return

    if stored_imaging_procedure is None:
        context.logger.debug(" "*(indent+0) + "Clinical trial protocol(s) of the DICOM study not linked: the study has no SPHN ImagingProcedure")
        return

    if len(protocols) > 1:
        _log_once(f"The DICOM study has {len(protocols)} clinical trial protocols"
                  f" ({[protocol_id or protocol_name for protocol_id, protocol_name in protocols.values()]}):"
                  " one SPHN ClinicalTrialStudy per protocol, each linked to the SPHN ImagingProcedure", "warning", context, indent)

    for key, (protocol_id, protocol_name) in protocols.items():
        trial = data_store.sphn_clinical_trial_study_dict.get(key)
        if trial is None:
            trial = SPHNClinicalTrialStudy(
                sphn_schema = data_store.sphn_schema,
                has_identifier = protocol_id,
                has_name = protocol_name,
                has_imaging_procedure_list = [stored_imaging_procedure]
            )
            data_store.sphn_clinical_trial_study_dict[key] = trial
            context.logger.debug(" "*(indent+0) + f"Added the SPHN ClinicalTrialStudy '{key[1]}'")
            continue

        # The same protocol in an earlier study of the patient: keep the first name that is not empty
        if trial.has_name is None and protocol_name is not None:
            trial.has_name = protocol_name
        elif protocol_name is not None and protocol_name != trial.has_name:
            context.logger.warning(" "*(indent+0) + f"Clinical trial Protocol ID '{protocol_id}' has different Protocol Names"
                                   f" ('{trial.has_name}' and '{protocol_name}'); the first is used")
        if not any(procedure is stored_imaging_procedure for procedure in trial.has_imaging_procedure_list):
            trial.has_imaging_procedure_list.append(stored_imaging_procedure)
            context.logger.debug(" "*(indent+0) + f"Linked the SPHN ImagingProcedure to the SPHN ClinicalTrialStudy '{key[1]}'")
