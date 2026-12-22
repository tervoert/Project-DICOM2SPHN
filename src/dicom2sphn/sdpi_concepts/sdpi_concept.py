"""
sdpi_concept.py:
    Part of the example dicom2sphn package.
    It contains the SDPIConcept Abstract Class, which represents the top level concept of the SDPI extension
    (Swiss Digital Pathology Initiative) of the SPHN schema.
"""

from ..sphn_concepts.sphn_concept import SPHNConcept


#
# The SDPI Concept Abstract Class: sdpi:SDPIConcept, a subclass of sphn:SPHNConcept in the SDPI schema.
# The SDPI classes that have no SPHN parent class derive from it (e.g. sdpi:ExtendedDepthOfField); the SDPI classes
# with an SPHN parent derive from the Python class of that parent (e.g. SDPIWholeSlideImagingSeries(SPHNImagingSeries)).
#
class SDPIConcept(SPHNConcept):
    pass


# The UCUM units that the SDPI schema allows for a length (e.g. sdpi:hasWavelength, sdpi:hasCentralWavelength)
SDPI_LENGTH_UNIT_CODES = ("um", "mm", "nm", "pm", "fm")

# The UCUM unit {#} (SPHN UCUM identifier 'cblnbcbr') of a dimensionless quantity (e.g. sdpi:hasNumericalAperture)
SDPI_DIMENSIONLESS_UNIT_CODE = "cblnbcbr"


#
# Edwin 2026-12-22
#
def check_quantity_unit(quantity, allowed_unit_codes: tuple[str, ...], field_name: str) -> None:
    """
    Raises a ValueError if the SPHN Quantity (or None) does not have one of the allowed UCUM unit identifiers
    """
    if quantity is None:
        return
    code = quantity.has_unit.has_code
    if code.has_coding_system_and_version != "UCUM" or code.has_identifier not in allowed_unit_codes:
        raise ValueError(f"SDPI '{field_name}' unit '{code.has_identifier}' is not one of the allowed UCUM units {list(allowed_unit_codes)}")
