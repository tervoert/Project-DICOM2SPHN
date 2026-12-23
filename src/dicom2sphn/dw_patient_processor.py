"""
dw_patient_processor.py:
    Part of the example dicom2sphn package.
    It processes the DICOM(web) Patient level data.
"""
import time
from datetime import timedelta

from pydicom import Dataset

from .context import Context
from .dicom_clinical_trial_reader import add_clinical_trial_studies_of_the_study
from .dw_study_processor import DWStudyProcessor
from .tools import is_valid_string


class DWPatientProcessor:

    def __init__(self):
        """
        Initializes the instance
        """

    # -----------------------------------------------------------------------------------------------------------------
    # Public functions
    # -----------------------------------------------------------------------------------------------------------------

    def process(self, patient_id: str, context: Context, indent: int=0) -> None:
        """
        Processes the Patient level data by traversing the DICOM Patient - Study - Series - Instance hierarchical tree using
        the DICOMweb API and collecting the metadata related to the SPHN ImagingProcedure and its related SPHN concepts.
        """

        # Checks
        assert is_valid_string(patient_id)
        assert isinstance(context, Context)
        assert isinstance(indent,int) and indent>=0

        # Get the logger, data_store, and dw_client from the context
        logger = context.logger
        data_store = context.data_store
        dw_client = context.dw_client

        logger.debug(" "*(indent+0) + "PatientProcessor: Start processing...")
        start_time_t1 = time.perf_counter()

        # Update the DataStore
        data_store.patient_id = patient_id

        # -------------------------------------------------------------------------------------------------------------
        # Start collecting metadata
        # -------------------------------------------------------------------------------------------------------------


        # -------------------------------------------------------------------------------------------------------------
        # Done  collecting metadata
        # -------------------------------------------------------------------------------------------------------------

        # ---------------------------------------------------------------------------------------------------------
        # Find all DICOM Studies with patientID on the DICOM server using DICOMweb API
        # ---------------------------------------------------------------------------------------------------------

        logger.debug(" "*(indent+2) + "Start querying DICOMweb server for DICOM Studies" +
                    f" with DICOM PatientID: '{data_store.patient_id}'"
        )
        start_time_t99 = time.perf_counter()

        # Run Query
        # The study_search_response_json is the DICOMweb API "Study Resource Search Response Payload"
        #  - For more info see: https://dicom.nema.org/medical/dicom/current/output/html/part18.html#table_10.6.3-3
        # The parameters "offset" and "limit" seems to be not implemented, hence get_remaining is set to False
        study_search_response_json = dw_client.search_for_studies(
            search_filters={'PatientID': data_store.patient_id},
            get_remaining=False
        )

        stop_time_t99 = time.perf_counter()
        logger.debug(" "*(indent+2) + "Done  querying DICOMweb server for DICOM Studies" +
                    f" with DICOM PatientID: '{data_store.patient_id}'" +
                    f" in '{stop_time_t99 - start_time_t99:.6f}' seconds" +
                    f" ({timedelta(seconds=(stop_time_t99 - start_time_t99))!s})"
        )

        # Get number of studies in current patient dataset
        number_of_studies_in_current_patient_dataset = len(study_search_response_json)

        # Check if there is any DICOM Study defined
        if number_of_studies_in_current_patient_dataset == 0:
            logger.warning(" "*(indent+2) + "No DICOM Studies found" +
                        f" for patient with PatientID: '{data_store.patient_id}'"
            )
            # Nothing to do, return
            return

        # -------------------------------------------------------------------------------------------------------------
        # For every DICOM Study
        # -------------------------------------------------------------------------------------------------------------

        for current_study_number, study_search_response_item_json in enumerate(study_search_response_json, start=1):

            logger.info(" "*(indent+2) + f"Start processing DICOM Study number: '{current_study_number}'" +
                        f" of '{number_of_studies_in_current_patient_dataset}'" +
                        f" for patient with PatientID: '{data_store.patient_id}'"
            )
            start_time_t2 = time.perf_counter()

            # Reset any previous DICOM Study level information in the data_store
            data_store.reset_imaging_study_level()

            # Converting JSON to DICOM Dataset
            study_search_response_item_ds = Dataset.from_json(study_search_response_item_json)

            # Create a StudyProcessor instance to process the DICOM Study
            dw_study_processor = DWStudyProcessor()

            # Check the PatientID that the DICOMweb server returned for the study (Edwin 2026-12-22).
            # The study is found with a search on the requested PatientID, but the SPHN SubjectPseudoIdentifier is made
            # from that PatientID: a study without a PatientID or with another PatientID is skipped with a warning.
            skip_reason = self.get_study_patient_id_skip_reason(
                study_search_response_item_ds, dw_study_processor, current_study_number, context, indent=indent+4)
            if skip_reason is not None:
                data_store.increment_dicom_studies_skipped_counter()
                data_store.add_skipped_study_patient_id_reason_to_dict(skip_reason)
                data_store.reset_imaging_study_level()
                logger.info(" "*(indent+2) + f"Skipped DICOM Study number: '{current_study_number}'" +
                            f" of '{number_of_studies_in_current_patient_dataset}'" +
                            f" for patient with PatientID: '{data_store.patient_id}' ({skip_reason})"
                )
                logger.info("")
                continue

            # Start processing the next level
            dw_study_processor.process(study_search_response_item_ds, current_study_number, context, indent=indent+4)

            # ---------------------------------------------------------------------------------------------------------
            # ---------------------------------------------------------------------------------------------------------

            # ---------------------------------------------------------------------------------------------------------
            # Add the SPHN ImagingProcedure to the list
            # ---------------------------------------------------------------------------------------------------------

            # toDo: Edwin - 2025-07-27 - Check if the SPHN ImagingProcedure is having any data

            # Add the SPHN ImagingProcedure to the SPHN ImagingProcedure list in the data_store
            # stored_imaging_procedure: the one in the list for this study (its own, or the equal one stored before)
            stored_imaging_procedure = None
            if data_store.sphn_imaging_procedure is not None:

                assert isinstance(data_store.sphn_imaging_procedure_list, list)

                # Add if not similar to a previous SPHN ImagingProcedure in the list (to avoid duplicates)
                if not context.add_only_unique_sphn_imaging_procedures \
                    or data_store.sphn_imaging_procedure not in data_store.sphn_imaging_procedure_list:
                    data_store.sphn_imaging_procedure_list.append(data_store.sphn_imaging_procedure)
                    stored_imaging_procedure = data_store.sphn_imaging_procedure
                    logger.debug(" "*(indent+2) + "Added the SPHN ImagingProcedure to the list in the data_store")
                else:
                    stored_imaging_procedure = next(procedure for procedure in data_store.sphn_imaging_procedure_list
                                                    if procedure == data_store.sphn_imaging_procedure)
                    logger.debug(" "*(indent+2) + "SPHN ImagingProcedure not added to the list" +
                                " in the data_store as a similar SPHN ImagingProcedure already existed." +
                                f" in study number : '{data_store.current_study_number}'" +
                                f" for patient with PatientID: '{data_store.patient_id}'"
                    )
            else:
                logger.debug(" "*(indent+2) + "SPHN ImagingProcedure not added to the list" +
                            " in the data_store as it was not created." +
                            f" in study number : '{data_store.current_study_number}'" +
                            f" for patient with PatientID: '{data_store.patient_id}'"
                )

            # The SPHN ClinicalTrialStudies of the study's protocols (only with add_clinical_trial_study; Edwin 2026-12-23)
            add_clinical_trial_studies_of_the_study(stored_imaging_procedure, context, indent=indent+2)

            # ---------------------------------------------------------------------------------------------------------

            # Reset any previous DICOM Study level information in the data_store
            data_store.reset_imaging_study_level()

            # Set timing
            stop_time_t2 = time.perf_counter()
            logger.info(" "*(indent+2) + f"Done  processing DICOM Study number: '{current_study_number}'" +
                        f" of '{number_of_studies_in_current_patient_dataset}'" +
                        f" for patient with PatientID: '{data_store.patient_id}'" +
                        f" in '{stop_time_t2 - start_time_t2:.2f}' seconds" +
                        f" ({timedelta(seconds=(stop_time_t2 - start_time_t2))!s})"
            )
            logger.info("")

            n_procedures, n_series, n_frames = data_store.get_number_of_sphn_procedures_series_frames_stored()
            logger.info(" "*(indent+0) + f"Total number of SPHN ImagingProcedures stored so far: {n_procedures}")
            logger.info(" "*(indent+0) + f"Total number of SPHN ImagingSeries stored so far: {n_series}")
            logger.info(" "*(indent+0) + f"Total number of SPHN ImagingFrames stored so far: {n_frames}")
            logger.info("")

            # break  # ToDo: Edwin - 2026-08-06 - Remove this break after testing the first DICOM Study

        # -------------------------------------------------------------------------------------------------------------
        # Done processing all DICOM Studies for the current DICOM Patient

        stop_time_t1 = time.perf_counter()
        logger.debug(" "*(indent+0) + "PatientProcessor: Done processing..." +
                    f" in '{stop_time_t1 - start_time_t1:.2f}' seconds" +
                    f" ({timedelta(seconds=(stop_time_t1 - start_time_t1))!s})"
        )
        logger.debug("")

        # Statistics
        logger.debug(" "*(indent+0) + f"Processed {data_store.number_of_dicom_studies_processed} DICOM Studies")
        logger.debug(" "*(indent+0) + f"Skipped {data_store.number_of_dicom_studies_skipped} DICOM Studies")
        logger.debug("")

        n = len(data_store.sphn_imaging_procedure_list)
        logger.debug(" "*(indent+0) + f"Added {n} SPHN ImagingProcedure(s) to the DataStore.")
        logger.debug("")

        logger.debug(" "*(indent+0) + f"Total number of DICOM Studies processed so far: {data_store.total_number_of_dicom_studies_processed}")
        logger.debug(" "*(indent+0) + f"Total number of DICOM Series processed so far: {data_store.total_number_of_dicom_series_processed}")
        logger.debug(" "*(indent+0) + f"Total number of DICOM Instances processed so far: {data_store.total_number_of_dicom_instances_processed}")
        logger.debug(" "*(indent+0) + f"Total number of DICOM Frames processed so far: {data_store.total_number_of_dicom_frames_processed}")
        logger.debug("")
        logger.debug(" "*(indent+0) + f"Total number of DICOM Studies skipped so far: {data_store.total_number_of_dicom_studies_skipped}")
        logger.debug(" "*(indent+0) + f"Total number of DICOM Series skipped so far: {data_store.total_number_of_dicom_series_skipped}")
        logger.debug(" "*(indent+0) + f"Total number of DICOM Instances skipped so far: {data_store.total_number_of_dicom_instances_skipped}")
        logger.debug("")

        n_procedures, n_series, n_frames = data_store.get_number_of_sphn_procedures_series_frames_stored()
        logger.debug(" "*(indent+0) + f"Total number of SPHN ImagingProcedures stored so far: {n_procedures}")
        logger.debug(" "*(indent+0) + f"Total number of SPHN ImagingSeries stored so far: {n_series}")
        logger.debug(" "*(indent+0) + f"Total number of SPHN ImagingFrames stored so far: {n_frames}")
        logger.debug("")

    # -----------------------------------------------------------------------------------------------------------------
    # Private functions
    # -----------------------------------------------------------------------------------------------------------------

    #
    # Edwin 2026-12-22
    #
    def get_study_patient_id_skip_reason(self, study_ds: Dataset, dw_study_processor: DWStudyProcessor,
                                         current_study_number: int, context: Context, indent: int=0) -> str|None:
        """
        Returns why the study must be skipped because of its PatientID, or None if the study can be processed.
        Parameters:
            - study_ds: one item of the DICOMweb API "Study Resource Search Response Payload" as a DICOM dataset
            - dw_study_processor: the DWStudyProcessor that reads the PatientID from the dataset
            - current_study_number: the number of the study, for the log
            - context: The Context object that holds the data_store, logger and other relevant information
            - indent: The indentation level for logging (default is 0)

        A study is skipped when the server returned no PatientID, an empty PatientID, or another PatientID than the
        requested one. Without the PatientID no SPHN SubjectPseudoIdentifier can be made for the study.
        """

        # Checks
        assert isinstance(study_ds, Dataset)
        assert isinstance(dw_study_processor, DWStudyProcessor)
        assert isinstance(current_study_number, int) and current_study_number>0
        assert isinstance(context, Context)
        assert isinstance(indent,int) and indent>=0

        logger = context.logger
        data_store = context.data_store

        study_instance_uid = study_ds.get("StudyInstanceUID", "")

        # Logs a warning if the PatientID is missing, empty or has an unknown format
        study_patient_id = dw_study_processor.get_patient_id_from_dicomweb_response(study_ds, context, indent=indent)

        if study_patient_id is None:
            logger.warning(" "*(indent+0) + f"DICOM Study number: '{current_study_number}'" +
                           f" with StudyInstanceUID: '{study_instance_uid}' has no PatientID and is skipped" +
                           f" (requested PatientID: '{data_store.patient_id}')"
            )
            return "PatientID missing or empty"

        if study_patient_id != data_store.patient_id:
            logger.warning(" "*(indent+0) + f"DICOM Study number: '{current_study_number}'" +
                           f" with StudyInstanceUID: '{study_instance_uid}' has the PatientID: '{study_patient_id}'" +
                           f" instead of the requested PatientID: '{data_store.patient_id}' and is skipped"
            )
            return "PatientID differs from the requested PatientID"

        return None
