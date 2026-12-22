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
