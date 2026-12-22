"""
sdpi_whole_slide_imaging_series.py:
    Part of the example dicom2sphn package.
    It contains the SDPIWholeSlideImagingSeries class, which represents the SDPI Whole Slide Imaging Series concept in the
    SDPI schema.
"""

from datetime import datetime
from typing import Self

from pydantic import Field, ValidationInfo, field_validator, model_validator

from ..sphn_concepts.sphn_administrative_case import SPHNAdministrativeCase
from ..sphn_concepts.sphn_code import SPHNCode
from ..sphn_concepts.sphn_concept import UnorderedList
from ..sphn_concepts.sphn_data_file import SPHNDataFile
from ..sphn_concepts.sphn_imaging_device import SPHNImagingDevice
from ..sphn_concepts.sphn_imaging_series import SPHNImagingSeries
from ..sphn_concepts.sphn_quantity import SPHNQuantity
from ..sphn_concepts.sphn_source_system import SPHNSourceSystem
from ..sphn_concepts.sphn_subject_pseudo_identifier import SPHNSubjectPseudoIdentifier
from ..sphn_schema_graph import SDPI, SPHN, SPHNSchemaGraph
from ..tools import generate_id, is_valid_string
from .sdpi_extended_depth_of_field import SDPIExtendedDepthOfField
from .sdpi_histology_slide import SDPIHistologySlide
from .sdpi_optical_path import SDPIOpticalPath
from .sdpi_whole_slide_imaging_frame import SDPIWholeSlideImagingFrame


#
# The SDPI Whole Slide Imaging Series class representing the SDPI Whole Slide Imaging Series concept in the SDPI schema.
#   "a set of medical image slices or frames obtained by a single whole slide imaging modality using a single protocol
#    step with predetermined acquisition parameters"
#
class SDPIWholeSlideImagingSeries(SPHNImagingSeries):

    has_start_datetime: datetime|None=None                                      # (0:1) xsd:dateTime
    has_end_datetime: datetime|None=None                                        # (0:1) xsd:dateTime                    # Not in DICOM
    has_description: str|None=None                                              # (0:1) xsd:string
    has_protocol_name: str|None=None                                            # (0:1) xsd:string
    has_imaging_modality_code: SPHNCode|None=None                               # (0:1) SPHN Code or SPHN Terminology (DCM SM)
    has_imaging_frame_list: list[SDPIWholeSlideImagingFrame]|None=None          # (0:n) SDPI WholeSlideImagingFrame (list)
    has_number_of_frames: SPHNQuantity|None=None                                # (0:1) SPHN Quantity
    has_medical_device: SPHNImagingDevice|None=None                             # (0:1) SPHN ImagingDevice
    has_data_file_list: list[SPHNDataFile]|None=None                            # (0:n) SPHN DataFile (list)            # Not Implemented
    has_administrative_case: SPHNAdministrativeCase|None=None                   # (0:1) SPHN AdministrativeCase         # Not Implemented

    has_focus_method_code: SPHNCode|None=None                                   # (0:1) SNOMED CT 570101010000100 |Automated technique| or 362943005 |Manual method|
    has_extended_depth_of_field: SDPIExtendedDepthOfField|None=None             # (0:1) SDPI ExtendedDepthOfField
    has_optical_path_list: list[SDPIOpticalPath]|None=None                      # (0:n) SDPI OpticalPath (list)
    has_slide: SDPIHistologySlide|None=None                                     # (0:1) SDPI HistologySlide

    has_subject_pseudo_identifier: SPHNSubjectPseudoIdentifier                  # (1:1) SPHN Subject Pseudo Identifier
    has_source_system_list: list[SPHNSourceSystem]                              # (1:n) SPHN SourceSystem (list)

    sphn_schema: SPHNSchemaGraph
    id: str = Field(default_factory=lambda: generate_id())


    @field_validator('has_description','has_protocol_name', mode='after')
    @classmethod
    def validate_string_or_none(cls, value: str|None, info: ValidationInfo) -> str|None:
        if value is not None and not is_valid_string(value):
            raise ValueError(f"SDPI '{info.field_name}' value is not a valid string")
        return value

    @field_validator('has_imaging_frame_list', mode='after')
    @classmethod
    def validate_imaging_frame_list(cls, value: list[SDPIWholeSlideImagingFrame]|None) -> list[SDPIWholeSlideImagingFrame]|None:
        if value is not None:
            if not isinstance(value, list) or len(value) == 0:
                raise ValueError("SDPI 'has_imaging_frame' list must be a non-empty list or None")
            if not all(isinstance(item, SDPIWholeSlideImagingFrame) for item in value):
                raise TypeError("One or more items in the SDPI 'has_imaging_frame' list are not SDPI WholeSlideImagingFrame instances.")
        return value

    @field_validator('has_optical_path_list', mode='after')
    @classmethod
    def validate_optical_path_list(cls, value: list[SDPIOpticalPath]|None) -> list[SDPIOpticalPath]|None:
        if value is not None:
            if not isinstance(value, list) or len(value) == 0:
                raise ValueError("SDPI 'has_optical_path' list must be a non-empty list or None")
            if not all(isinstance(item, SDPIOpticalPath) for item in value):
                raise TypeError("One or more items in the SDPI 'has_optical_path' list are not SDPI OpticalPath instances.")
        return value

    @field_validator('has_data_file_list', mode='after')
    @classmethod
    def validate_data_file_list(cls, value: list[SPHNDataFile]|None) -> list[SPHNDataFile]|None:
        if value is not None:
            if len(value) == 0:
                raise ValueError("SDPI 'has_data_file' list must be a non-empty list or None")
            if not all(isinstance(item, SPHNDataFile) for item in value):
                raise TypeError("One or more items in the SDPI 'has_data_file' list are not SPHN DataFile instances.")
        return value

    @field_validator('has_source_system_list', mode='after')
    @classmethod
    def validate_source_system_list(cls, value: list[SPHNSourceSystem]) -> list[SPHNSourceSystem]:
        if len(value) == 0:
            raise ValueError("SDPI 'has_source_system' list must be a non-empty list.")
        if not all(isinstance(item, SPHNSourceSystem) for item in value):
            raise TypeError("One or more items in the SDPI 'has_source_system' list are not SPHN SourceSystem instances.")
        return value

    @model_validator(mode='after')
    def validate_sdpi_schema_is_loaded(self) -> Self:
        if not self.sphn_schema.has_sdpi_schema():
            raise ValueError("The SDPI WholeSlideImagingSeries needs the SDPI RDF schema ([SDPI] sdpi_rdf_schema_file_path)")
        return self

    @model_validator(mode='after')
    def validate_focus_method_code(self) -> Self:
        # Only the SNOMED CT codes of the owl:someValuesFrom restriction of sdpi:hasFocusMethodCode ("no subclasses allowed")
        if self.has_focus_method_code is not None and self.sphn_schema.has_sdpi_schema():
            allowed = self.sphn_schema.get_allowed_terminology_codes(SDPI.WholeSlideImagingSeries, SDPI.hasFocusMethodCode)
            code = (self.has_focus_method_code.has_coding_system_and_version, self.has_focus_method_code.has_identifier)
            if code not in allowed:
                raise ValueError(f"SDPI 'has_focus_method_code' {code} is not one of the allowed codes {sorted(allowed)}")
        return self

    # -----------------------------------------------------------------------------------------------------------------

    #
    # Edwin 2026-12-22
    #
    def __eq__(self, other):
        if not isinstance(other, type(self)):
            return NotImplemented
        return (
                    self.has_start_datetime,
                    self.has_end_datetime,
                    self.has_description,
                    self.has_protocol_name,
                    self.has_subject_pseudo_identifier,
                    self.has_imaging_modality_code,
                    self.has_number_of_frames,
                    self.has_medical_device,
                    self.has_administrative_case,
                    self.has_focus_method_code,
                    self.has_extended_depth_of_field,
                    UnorderedList(self.has_optical_path_list),
                    self.has_slide,
                    UnorderedList(self.has_imaging_frame_list),
                    UnorderedList(self.has_data_file_list),
                    UnorderedList(self.has_source_system_list)
                ) == (
                    other.has_start_datetime,
                    other.has_end_datetime,
                    other.has_description,
                    other.has_protocol_name,
                    other.has_subject_pseudo_identifier,
                    other.has_imaging_modality_code,
                    other.has_number_of_frames,
                    other.has_medical_device,
                    other.has_administrative_case,
                    other.has_focus_method_code,
                    other.has_extended_depth_of_field,
                    UnorderedList(other.has_optical_path_list),
                    other.has_slide,
                    UnorderedList(other.has_imaging_frame_list),
                    UnorderedList(other.has_data_file_list),
                    UnorderedList(other.has_source_system_list)
                )

    # -----------------------------------------------------------------------------------------------------------------
    # Public functions
    # -----------------------------------------------------------------------------------------------------------------

    #
    # Edwin 2026-12-22
    #
    # This is a Core Concept
    def get_json_dict(self, content: dict, source_concept_id: str|None=None, write_target_concept: bool=False) -> dict:
        """
        Gets the dict for json output
        """
        # Checks
        assert isinstance(content, dict)
        assert source_concept_id is None or is_valid_string(source_concept_id)

        nm = self.sphn_schema.namespace_manager()

        # Part 1: Create the JSON description of the reference to the instance

        json_dict_ref = {
            "id": f"{self.id}"
        }

        if write_target_concept is True:
            json_dict_ref["target_concept"] = SDPI.WholeSlideImagingSeries

        # Part 2: Create the JSON description of the instance for the 'content'
        # (the properties in alphabetical order of their local name)

        json_dict_content = {
            "id": f"{self.id}"
        }

        if self.has_administrative_case is not None:
            json_dict_content[f"{SPHN.hasAdministrativeCase.n3(nm)}"] = self.has_administrative_case.get_json_dict(content, self.id)

        if self.has_data_file_list is not None and len(self.has_data_file_list)>0:
            json_dict_content[f"{SPHN.hasDataFile.n3(nm)}"] = [data_file.get_json_dict(content, self.id, write_target_concept=True) for data_file in self.has_data_file_list]

        if self.has_description is not None:
            json_dict_content[f"{SPHN.hasDescription.n3(nm)}"] = self.has_description

        if self.has_end_datetime is not None:
            json_dict_content[f"{SPHN.hasEndDateTime.n3(nm)}"] = self.has_end_datetime.isoformat(timespec='milliseconds')

        if self.has_extended_depth_of_field is not None:
            json_dict_content[f"{SDPI.hasExtendedDepthOfField.n3(nm)}"] = self.has_extended_depth_of_field.get_json_dict(content, self.id)

        if self.has_focus_method_code is not None:
            json_dict_content[f"{SDPI.hasFocusMethodCode.n3(nm)}"] = self.has_focus_method_code.get_json_dict(content, self.id)

        if self.has_imaging_frame_list is not None and len(self.has_imaging_frame_list)>0:
            json_dict_content[f"{SPHN.hasImagingFrame.n3(nm)}"] = [imaging_frame.get_json_dict(content, self.id) for imaging_frame in self.has_imaging_frame_list]

        if self.has_imaging_modality_code is not None:
            json_dict_content[f"{SPHN.hasImagingModalityCode.n3(nm)}"] = self.has_imaging_modality_code.get_json_dict(content, self.id)

        if self.has_medical_device is not None:
            json_dict_content[f"{SPHN.hasMedicalDevice.n3(nm)}"] = self.has_medical_device.get_json_dict(content, self.id)

        if self.has_number_of_frames is not None:
            json_dict_content[f"{SPHN.hasNumberOfFrames.n3(nm)}"] = self.has_number_of_frames.get_json_dict(content, self.id)

        if self.has_optical_path_list is not None and len(self.has_optical_path_list)>0:
            json_dict_content[f"{SDPI.hasOpticalPath.n3(nm)}"] = [optical_path.get_json_dict(content, self.id) for optical_path in self.has_optical_path_list]

        if self.has_protocol_name is not None:
            json_dict_content[f"{SPHN.hasProtocolName.n3(nm)}"] = self.has_protocol_name

        if self.has_slide is not None:
            json_dict_content[f"{SDPI.hasSlide.n3(nm)}"] = self.has_slide.get_json_dict(content, self.id)

        if self.has_source_system_list is not None and len(self.has_source_system_list)>0:
            json_dict_content[f"{SPHN.hasSourceSystem.n3(nm)}"] = [source_system.get_json_dict(content, self.id) for source_system in self.has_source_system_list]

        if self.has_start_datetime is not None:
            json_dict_content[f"{SPHN.hasStartDateTime.n3(nm)}"] = self.has_start_datetime.isoformat(timespec='milliseconds')

        # subject = <prefix:classname>
        subject = f"{SDPI.WholeSlideImagingSeries.n3(nm)}"

        # Check if 'subject'-list already exists in the JSON 'content'
        if subject in content:
            # 'Subject'-list does exist in the JSON 'content'
            # Check if instance JSON description is already in the 'subject'-list in the JSON 'content'
            for item_dict in content[subject]:
                if "id" in item_dict and item_dict["id"] == self.id:
                    # Already in the 'subject'-list in 'content', we don't add it
                    break
            else:
                # Not in the 'subject'-list in 'content', so we can add it
                content[subject].append(json_dict_content)

        else:
            # 'Subject'-list does not exist in the JSON 'content'
            content[subject] = [json_dict_content]

        # Return the JSON description of the reference to the instance
        return json_dict_ref
