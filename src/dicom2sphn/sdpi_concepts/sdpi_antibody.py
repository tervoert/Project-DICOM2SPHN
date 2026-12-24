"""
sdpi_antibody.py:
    Part of the example dicom2sphn package.
    It contains the SDPIAntibody class, which represents the SDPI Antibody concept in the SDPI schema.
"""

from typing import Self

from pydantic import Field, field_validator, model_validator

from ..sphn_concepts.sphn_code import SPHNCode
from ..sphn_concepts.sphn_protein import SPHNProtein
from ..sphn_schema_graph import SDPI, SPHN, SPHNSchemaGraph
from ..tools import generate_id, is_valid_string
from .sdpi_concept import SDPIConcept

# The coding system of the product code: the Research Resource Identifier of the antibody (e.g. RRID AB_2574149)
ANTIBODY_PRODUCT_CODING_SYSTEM = "RRID"


#
# The SDPI Antibody class representing the SDPI Antibody concept in the SDPI schema.
#   "an organic molecule that binds against other specific molecules"
# DICOM: a staining step of the Specimen Preparation Sequence that names an antibody product or an immunostain
#   (see dicom_specimen_reader.get_staining_antibody and docs/Staining-and-Markers.md).
#
# The target is a Protein only: no file has a mutation-specific antibody (Variant Descriptor) or a Gene as target.
# Not implemented (the files do not give them as a code):
#   sphn:hasTypeCode (0:1) SNOMED CT or NCIT
#   sphn:hasOrganism (0:1) SPHN Organism
#   sdpi:hasReactiveOrganism (0:n) SPHN Organism
#   sdpi:hasClonalityCode (0:1) SNOMED CT 49616005 |Monoclonal| or 35310003 |Polyclonal|
#
class SDPIAntibody(SDPIConcept):

    has_target: SPHNProtein                             # (1:1) SPHN Gene, VariantDescriptor or Protein; here a Protein
    has_product_code: SPHNCode|None=None                # (0:1) SPHN Code, the RRID of the product
    has_vendor_name: str|None=None                      # (0:1) xsd:string, DICOM Manufacturer Name (UMLS C0947322)
    has_identifier: str|None=None                       # (0:1) xsd:string, the catalog number, DICOM Brand Name (DCM 111529)
    has_clone: str|None=None                            # (0:1) xsd:string, DICOM Clone (NCIt C37925)

    sphn_schema: SPHNSchemaGraph
    id: str = Field(default_factory=lambda: generate_id())


    @field_validator('has_product_code', mode='after')
    @classmethod
    def validate_product_code(cls, value: SPHNCode|None) -> SPHNCode|None:
        if value is not None and value.has_coding_system_and_version != ANTIBODY_PRODUCT_CODING_SYSTEM:
            raise ValueError(f"SDPI Antibody 'has_product_code' must be an {ANTIBODY_PRODUCT_CODING_SYSTEM} code, not '{value.has_coding_system_and_version}'")
        return value

    @field_validator('has_vendor_name', 'has_identifier', 'has_clone', mode='after')
    @classmethod
    def validate_string_or_none(cls, value: str|None) -> str|None:
        if value is not None and not is_valid_string(value):
            raise ValueError(f'{value} is not a valid string')
        return value

    @model_validator(mode='after')
    def validate_sdpi_schema_is_loaded(self) -> Self:
        if not self.sphn_schema.has_sdpi_schema():
            raise ValueError("The SDPI Antibody needs the SDPI RDF schema ([SDPI] sdpi_rdf_schema_file_path)")
        return self

    # -----------------------------------------------------------------------------------------------------------------

    #
    # Edwin 2026-12-23
    #
    def __eq__(self, other):
        if not isinstance(other, type(self)):
            return NotImplemented
        return (
                    self.has_target,
                    self.has_product_code,
                    self.has_vendor_name,
                    self.has_identifier,
                    self.has_clone
                ) == (
                    other.has_target,
                    other.has_product_code,
                    other.has_vendor_name,
                    other.has_identifier,
                    other.has_clone
                )

    # -----------------------------------------------------------------------------------------------------------------
    # Public functions
    # -----------------------------------------------------------------------------------------------------------------

    #
    # Edwin 2026-12-23
    #
    # This is a Normal Concept
    def get_json_dict(self, content: dict|None=None, source_concept_id: str|None=None, write_target_concept: bool=False) -> dict:
        """
        Gets the dict for json output
        """
        # Checks
        assert content is None or isinstance(content, dict)
        assert source_concept_id is None or is_valid_string(source_concept_id)

        nm = self.sphn_schema.namespace_manager()

        # Inline, not a core concept, no reference to separate content description
        json_dict_content_inline = {
            "id": f"{self.id}"
        }

        if write_target_concept is True:
            json_dict_content_inline["target_concept"] = SDPI.Antibody

        # The properties in alphabetical order of their local name
        if self.has_clone is not None:
            json_dict_content_inline[f"{SDPI.hasClone.n3(nm)}"] = self.has_clone

        if self.has_identifier is not None:
            json_dict_content_inline[f"{SPHN.hasIdentifier.n3(nm)}"] = self.has_identifier

        if self.has_product_code is not None:
            json_dict_content_inline[f"{SPHN.hasProductCode.n3(nm)}"] = self.has_product_code.get_json_dict(content, self.id)

        # The range of sdpi:hasTarget is a union (Gene, VariantDescriptor, Protein): the target concept is written
        json_dict_content_inline[f"{SDPI.hasTarget.n3(nm)}"] = self.has_target.get_json_dict(content, self.id, write_target_concept=True)

        if self.has_vendor_name is not None:
            json_dict_content_inline[f"{SDPI.hasVendorName.n3(nm)}"] = self.has_vendor_name

        # Return the JSON description
        return json_dict_content_inline
