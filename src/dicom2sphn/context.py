"""
context.py:
    Part of the example dicom2sphn package.
    It contains the Context class, which holds the application context and configuration.
"""
from datetime import tzinfo

from dicomweb_client.api import DICOMwebClient
from pydantic import BaseModel, ConfigDict, Field

from .api_users import DatabaseAPIUser, DicomwebAPIUser, OrthancRestAPIUser
from .data_store import DataStore
from .protocols import LoggerProtocol
from .snomed_ct_terminology import SNOMEDCTTerminology
from .sphn_schema_graph import SPHNSchemaGraph
from .ucum_terminology import UCUMTerminology


class Context(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    logger: LoggerProtocol = Field(..., description="Logger for the application")

    sphn_schema: SPHNSchemaGraph | None = Field(None, description="SPHN RDF schema graph")

    snomed_ct: SNOMEDCTTerminology | None = Field(None, description="SNOMED CT terminology (concept hierarchy), None if not configured")

    ucum: UCUMTerminology | None = Field(None, description="SPHN UCUM terminology (units), None if not configured")

    data_store: DataStore | None = Field(None, description="Data store for storing collected data")

    dw_client: DICOMwebClient | None = Field(None, description="DICOMweb API client")

    orthanc_rest_api_user: OrthancRestAPIUser | None = Field(None, description="Orthanc REST API user credentials")
    dicomweb_api_user: DicomwebAPIUser | None = Field(None, description="DICOMweb API user credentials")
    database_api_user: DatabaseAPIUser | None = Field(None, description="Database user credentials")

    local_timezone: tzinfo | None = Field(None, description="Timezone of the DICOM dates and times, used when a dataset has no TimezoneOffsetFromUTC")

    add_only_unique_sphn_imaging_procedures: bool = False
    add_only_unique_sphn_imaging_series: bool = False
    add_only_unique_sphn_imaging_frames: bool = True

    guess_contrast_agent_phase_from_series_description: bool = False   # See docs/Contrast-Agent-Phase.md
    guess_synchronization_from_text: bool = False                      # Series Description (0008,103E), Protocol Name (0018,1030); see docs/Synchronization.md
    add_clinical_trial_study: bool = False                             # SPHN ClinicalTrialStudy from the Clinical Trial Subject Module; see docs/Clinical-Trial-Study.md

    wsi_include_image_types: list[str] = Field(default_factory=lambda: ["VOLUME"])  # [whole_slide_imaging]; see docs/Whole-Slide-Imaging.md
    wsi_volume_pyramid_levels: str = "base"                                          # "base" or "all"

