"""
dicom_imaging_metric_reader.py:
    Part of the example dicom2sphn package.
    It contains the functions for reading the DICOM metadata for the SPHN ImagingMetric: what physical quantity the pixel values
    of a frame represent (the type code), its unit and an optional description. See docs/Imaging-Metric.md.
"""
import pydicom
from pydicom import Dataset
from pydicom.sequence import Sequence

from .context import Context
from .data_converter import DataConverter
from .dicom_code_sequence_tags_reader import (
    get_code_meaning_from_dicom,
    get_code_value_from_dicom,
    get_coding_scheme_designator_from_dicom,
)
from .tools import get_lookup_coding_scheme_designator, is_valid_string
from .ucum_terminology import encode_ucum_code_to_sphn_identifier

type CodeTuple = tuple[str, str, str]  # (coding system, code value, description)

# The SPHN ImagingMetric values: (type code or None, unit code or None, description or None)
type ImagingMetricTuple = tuple[CodeTuple|None, CodeTuple|None, str|None]


# -----------------------------------------------------------------------------------------------------------------
# Conversion of codes and units
# -----------------------------------------------------------------------------------------------------------------

#
# Edwin 2026-12-11
#
def convert_ucum_code_to_sphn_unit_code(ucum_code: str, source_name: str, context: Context, indent: int=0) -> CodeTuple|None:
    """
    Returns the SPHN UCUM unit code ("UCUM", SPHN UCUM identifier, UCUM code) of a UCUM code (e.g. "mm2/s" -> ("UCUM", "mm2pers", "mm2/s")),
        or None if the unit is not in the SPHN UCUM terminology.
    With the SPHN UCUM terminology (context.ucum), equivalent spellings are tried (e.g. "Bq/ml" -> "Bq/mL", "g/ml{SUVbw}" -> "g/mL").
    Without it, the UCUM code is converted to the SPHN UCUM identifier without a check.
    Parameters:
        - ucum_code: The UCUM code, e.g. "mm2/s"
        - source_name: The source of the code (for logging), e.g. "DICOM MeasurementUnitsCodeSequence"
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert is_valid_string(ucum_code)
    assert is_valid_string(source_name)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    ucum = context.ucum

    if ucum is None:
        return ("UCUM", encode_ucum_code_to_sphn_identifier(ucum_code), ucum_code)

    found = ucum.find_unit(ucum_code)

    if found is None:
        context.logger.warning(" "*(indent+0) + f"{source_name} UCUM unit '{ucum_code}' is not in the SPHN UCUM terminology, no unit is used")
        return None

    identifier, sphn_ucum_code = found

    if sphn_ucum_code != ucum_code:
        context.logger.debug(" "*(indent+0) + f"{source_name} UCUM unit '{ucum_code}' is used as the SPHN UCUM unit '{sphn_ucum_code}'")

    return ("UCUM", identifier, sphn_ucum_code)


#
# Edwin 2026-12-11
#
def convert_quantity_code_item_to_imaging_metric_type_code(
        code_item: Dataset,
        source_name: str,
        context: Context,
        indent: int=0
    ) -> tuple[CodeTuple|None, str|None]:
    """
    Returns a tuple with the SPHN ImagingMetric type code of a DICOM quantity code item (or None) and a description (or None):
        - SNOMED CT ("SCT") and DCM codes: used when SPHN allows them (SPHNSchemaGraph.get_imaging_metric_type_codes())
        - SNOMED-RT ("SRT", "SNM3") codes: converted to SNOMED CT first (DataConverter.snomed_rt_to_snomed_ct_dict)
        - other codes, or codes SPHN does not allow: no type code; the Code Meaning is returned as the description
    Parameters:
        - code_item: The DICOM code item, e.g. the ConceptCodeSequence item of a Quantity Definition Sequence item
        - source_name: The source of the code (for logging)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert isinstance(code_item, Dataset)
    assert is_valid_string(source_name)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    coding_scheme_designator = get_coding_scheme_designator_from_dicom(code_item, context, indent=indent+2)
    code_value = get_code_value_from_dicom(code_item, context, indent=indent+2)
    code_meaning = get_code_meaning_from_dicom(code_item, context, indent=indent+2)

    if coding_scheme_designator is None or code_value is None:
        logger.warning(" "*(indent+0) + f"{source_name} item has no coding scheme designator or code value")
        return (None, code_meaning)

    lookup_coding_scheme_designator = get_lookup_coding_scheme_designator(coding_scheme_designator)

    if lookup_coding_scheme_designator == "SCT":
        coding_system, identifier = "SNOMED", code_value
    elif lookup_coding_scheme_designator == "SRT":
        snomed_ct_code_value = DataConverter.snomed_rt_to_snomed_ct_dict.get(code_value, None)
        if snomed_ct_code_value is None:
            logger.warning(" "*(indent+0) + f"{source_name} SNOMED-RT code '{(coding_scheme_designator, code_value, code_meaning)}'" +
                           " has no known SNOMED CT code, used as description")
            return (None, code_meaning)
        coding_system, identifier = "SNOMED", snomed_ct_code_value
    elif lookup_coding_scheme_designator == "DCM":
        coding_system, identifier = "DCM", code_value
    else:
        logger.info(" "*(indent+0) + f"{source_name} code '{(coding_scheme_designator, code_value, code_meaning)}'" +
                    " is not a SNOMED CT or DCM code, used as description")
        return (None, code_meaning)

    if (coding_system, identifier) not in context.sphn_schema.get_imaging_metric_type_codes():
        logger.info(" "*(indent+0) + f"{source_name} code '{(coding_scheme_designator, code_value, code_meaning)}'" +
                    " is not an SPHN ImagingMetric type code, used as description")
        return (None, code_meaning)

    name = f"| {code_meaning} |" if code_meaning is not None else f"| {identifier} |"

    return ((coding_system, identifier, name), None)


# -----------------------------------------------------------------------------------------------------------------
# Real World Value Mapping
# -----------------------------------------------------------------------------------------------------------------

#
# Edwin 2026-12-11
#
def get_quantity_code_item_from_real_world_value_mapping_item(rwvm_item: Dataset, context: Context, indent: int=0) -> Dataset|None:
    """
    Returns the code item (Dataset) of the quantity in the Quantity Definition Sequence of a Real World Value Mapping item, or None:
        - the CODE content item with the concept name (246205007, SCT, "Quantity") (TID 15400 row 1);
        - else, when there is only one CODE content item, that one (TID 15400 allows a similar concept name).
    Parameters:
        - rwvm_item: An item of the RealWorldValueMappingSequence
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0040,9220)
    # Keyword:              QuantityDefinitionSequence
    # Value Representation: Sequence (SQ)
    # Type:	                Optional (3)
    # Value Multiplicity:   1 (one or more items): content items of TID 15400 "Real-World Quantity Definition"

    # Check
    assert isinstance(rwvm_item, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = rwvm_item.get("QuantityDefinitionSequence", None)
    if value is None or not isinstance(value, Sequence) or len(value) == 0:
        logger.debug(" "*(indent+0) + "DICOM QuantityDefinitionSequence tag was not found or empty")
        return None

    code_items: list[Dataset] = []

    for content_item in value:

        if not isinstance(content_item, Dataset) or content_item.get("ValueType", None) != "CODE":
            continue

        concept_code_sequence = content_item.get("ConceptCodeSequence", None)
        if not isinstance(concept_code_sequence, Sequence) or len(concept_code_sequence) == 0:
            continue

        code_items.append(concept_code_sequence[0])

        concept_name_code_sequence = content_item.get("ConceptNameCodeSequence", None)
        if isinstance(concept_name_code_sequence, Sequence) and len(concept_name_code_sequence) > 0:
            name_item = concept_name_code_sequence[0]
            name_key = (get_lookup_coding_scheme_designator(str(name_item.get("CodingSchemeDesignator", "")).strip() or "-"),
                        str(name_item.get("CodeValue", "")).strip())
            if name_key in DataConverter.dicom_quantity_concept_name_codes:
                return concept_code_sequence[0]

    if len(code_items) == 1:
        logger.debug(" "*(indent+0) + "DICOM QuantityDefinitionSequence has no 'Quantity' concept name, its only CODE item is used")
        return code_items[0]

    logger.debug(" "*(indent+0) + "DICOM QuantityDefinitionSequence has no 'Quantity' CODE item")
    return None


#
# Edwin 2026-12-11
#
def get_imaging_metric_from_real_world_value_mapping_item(rwvm_item: Dataset, context: Context, indent: int=0) -> ImagingMetricTuple|None:
    """
    Returns the ImagingMetric values (type code, unit code, description) of a Real World Value Mapping item, or None if it has none:
        - type code: the quantity of the Quantity Definition Sequence (0040,9220)
        - unit: the Measurement Units Code Sequence (0040,08EA), when it is a UCUM code
        - description: the Code Meaning of a quantity that is not an SPHN ImagingMetric type code;
          the LUT Explanation (0028,3003) when there is no quantity
    Parameters:
        - rwvm_item: An item of the RealWorldValueMappingSequence
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert isinstance(rwvm_item, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    # Type code (and description)
    type_code: CodeTuple|None = None
    description: str|None = None

    quantity_code_item = get_quantity_code_item_from_real_world_value_mapping_item(rwvm_item, context, indent=indent+2)

    if quantity_code_item is not None:
        type_code, description = convert_quantity_code_item_to_imaging_metric_type_code(
            quantity_code_item, "DICOM QuantityDefinitionSequence", context, indent=indent+2)
    else:
        lut_explanation = rwvm_item.get("LUTExplanation", None)
        if isinstance(lut_explanation, str) and is_valid_string(lut_explanation.strip()):
            description = lut_explanation.strip()

    # Unit
    unit_code: CodeTuple|None = None

    # Tag:                  (0040,08EA)
    # Keyword:              MeasurementUnitsCodeSequence
    # Type:                 Required (1), a single item, baseline CID 7181 (UCUM)
    units_sequence = rwvm_item.get("MeasurementUnitsCodeSequence", None)

    if isinstance(units_sequence, Sequence) and len(units_sequence) > 0:
        units_item = units_sequence[0]
        coding_scheme_designator = get_coding_scheme_designator_from_dicom(units_item, context, indent=indent+2)
        code_value = get_code_value_from_dicom(units_item, context, indent=indent+2)

        if coding_scheme_designator is not None and coding_scheme_designator.upper() == "UCUM" and code_value is not None:
            unit_code = convert_ucum_code_to_sphn_unit_code(code_value, "DICOM MeasurementUnitsCodeSequence", context, indent=indent+2)
        else:
            logger.warning(" "*(indent+0) + f"DICOM MeasurementUnitsCodeSequence code '{(coding_scheme_designator, code_value)}'" +
                           " is not a UCUM code, no unit is used")

    if type_code is None and unit_code is None and description is None:
        return None

    return (type_code, unit_code, description)


#
# Edwin 2026-12-11
#
def get_imaging_metric_from_real_world_value_mapping_sequence(dataset: Dataset, level: str, context: Context, indent: int=0) -> ImagingMetricTuple|None:
    """
    Returns the ImagingMetric values (type code, unit code, description) of the Real World Value Mapping Sequence (0040,9096)
        in the dataset, or None if there is none. The sequence can have more than one item (e.g. for different ranges of
        stored values): the first item with an SPHN ImagingMetric type code is used, else the first item with any value.
    Parameters:
        - dataset: The DICOM dataset (the instance level, or a Shared or PerFrame functional group item)
        - level: A description of where the dataset comes from (used for logging), e.g. "Instance level"
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0040,9096)
    # Keyword:              RealWorldValueMappingSequence
    # Value Representation: Sequence (SQ)
    # Type:	                Optional (3) in the General Image and NM Image modules; Required (1) in the Real World Value Mapping functional group macro
    # Value Multiplicity:   1 (one or more items)

    # Check
    assert isinstance(dataset, Dataset)
    assert is_valid_string(level)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = dataset.get("RealWorldValueMappingSequence", None)
    if value is None or not isinstance(value, Sequence) or len(value) == 0:
        logger.debug(" "*(indent+0) + f"{level} DICOM RealWorldValueMappingSequence tag was not found or empty")
        return None

    metric_list = [get_imaging_metric_from_real_world_value_mapping_item(item, context, indent=indent+2) for item in value]
    metric_list = [metric for metric in metric_list if metric is not None]

    if len(metric_list) == 0:
        logger.debug(" "*(indent+0) + f"{level} DICOM RealWorldValueMappingSequence has no ImagingMetric values")
        return None

    metric = next((metric for metric in metric_list if metric[0] is not None), metric_list[0])

    logger.debug(" "*(indent+0) + f"{level} ImagingMetric from the RealWorldValueMappingSequence: '{metric}'")

    return metric


# -----------------------------------------------------------------------------------------------------------------
# PET Units and SUV Type
# -----------------------------------------------------------------------------------------------------------------

#
# Edwin 2026-12-11
#
def get_pet_imaging_metric_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> ImagingMetricTuple|None:
    """
    Returns the ImagingMetric values (type code, unit code, None) of a PET image from the Units (0054,1001) and the SUV Type (0054,1006),
        or None if there is no Units tag:
        - type code: the SUV type (e.g. DCM 126401 SUVbw), only when the Units are an SUV unit (GML or CM2ML).
          An absent SUV Type with the Units GML is body weight (BW), as defined by DICOM.
          For the activity Units (BQML, CNTS, CPS, PROPCNTS, PROPCPS): DCM 110821 Nuclear Medicine Tomographic Activity (including PET).
        - unit: the Units converted to UCUM (DataConverter.dicom_pet_units_to_ucum_code_dict)
    Parameters:
        - dataset: The DICOM dataset
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0054,1001)
    # Keyword:              Units
    # Type:                 Required (1) in the PET Series module
    # Tag:                  (0054,1006)
    # Keyword:              SUVType
    # Type:                 Optional (3) in the PET Series module

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    units = dataset.get("Units", None)
    if not isinstance(units, str) or len(units.strip()) == 0:
        logger.debug(" "*(indent+0) + "DICOM Units tag was not found or empty")
        return None
    units = units.strip().upper()

    suv_type = dataset.get("SUVType", None)
    suv_type = suv_type.strip().upper() if isinstance(suv_type, str) and len(suv_type.strip()) > 0 else None

    # Type code: the SUV type, only for SUV images
    type_code: CodeTuple|None = None

    if units in DataConverter.dicom_pet_suv_units:
        if suv_type is None and units == "GML":
            suv_type = "BW"
            logger.debug(" "*(indent+0) + "DICOM SUVType not found, Units 'GML': body weight (BW) is assumed")
        if suv_type is not None:
            type_code = DataConverter.dicom_suv_type_to_imaging_metric_type_code_dict.get(suv_type, None)
            if type_code is None:
                logger.warning(" "*(indent+0) + f"DICOM SUVType '{suv_type}' is unknown, no type code is used")
    else:
        if suv_type is not None:
            logger.debug(" "*(indent+0) + f"DICOM SUVType '{suv_type}' is not used: the Units '{units}' are not SUV units")
        type_code = DataConverter.dicom_pet_units_to_imaging_metric_type_code_dict.get(units, None)

    # Unit
    unit_code: CodeTuple|None = None

    if units not in DataConverter.dicom_pet_units_to_ucum_code_dict:
        logger.warning(" "*(indent+0) + f"DICOM Units '{units}' is unknown, no unit is used")
    else:
        ucum_code = DataConverter.dicom_pet_units_to_ucum_code_dict[units]
        if ucum_code is not None:
            unit_code = convert_ucum_code_to_sphn_unit_code(ucum_code, f"DICOM Units '{units}'", context, indent=indent+2)

    if type_code is None and unit_code is None:
        return None

    logger.debug(" "*(indent+0) + f"PET ImagingMetric from the Units '{units}' and SUVType '{suv_type}': '{(type_code, unit_code)}'")

    return (type_code, unit_code, None)


# -----------------------------------------------------------------------------------------------------------------
# Rescale Type and Modality LUT Type
# -----------------------------------------------------------------------------------------------------------------

#
# Edwin 2026-12-11
#
def normalize_rescale_type(rescale_type: str, context: Context, indent: int=0) -> str:
    """
    Returns the Rescale Type or Modality LUT Type in upper case with single spaces, and a free text value written by some scanners
        as its DICOM defined term (DataConverter.dicom_rescale_type_free_text_to_defined_term_dict, e.g. "Houndsfield Unit" -> "HU")
    Parameters:
        - rescale_type: The Rescale Type or Modality LUT Type
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert is_valid_string(rescale_type)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    normalized = " ".join(rescale_type.split()).upper()

    defined_term = DataConverter.dicom_rescale_type_free_text_to_defined_term_dict.get(normalized, None)
    if defined_term is not None:
        context.logger.debug(" "*(indent+0) + f"DICOM Rescale Type '{rescale_type}' is free text, the DICOM defined term '{defined_term}' is used")
        return defined_term

    return normalized


#
# Edwin 2026-12-11
#
def get_rescale_type_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> str|None:
    """
    Returns the Rescale Type (0028,1054) of the dataset, else the Modality LUT Type (0028,3004) of the Modality LUT Sequence (0028,3000),
        else, for an original CT Image (not a localizer, not multi-energy) with a Rescale Intercept, "HU" (the CT Image Module
        only requires the Rescale Type when it is not HU), or None
    Parameters:
        - dataset: The DICOM dataset (the instance level, or a PixelValueTransformationSequence item)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0028,1054)
    # Keyword:              RescaleType
    # Type:                 1C in the CT Image module: "Required if the Rescale Type is not HU (Hounsfield Units),
    #                       or Multi-energy CT Acquisition (0018,9361) is YES. May be present otherwise."
    #                       1 in the Pixel Value Transformation functional group macro (Enhanced CT, MR, PET)
    # Tag:                  (0028,3004)
    # Keyword:              ModalityLUTType
    # Type:                 Required (1) in a ModalityLUTSequence (0028,3000) item

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    rescale_type = dataset.get("RescaleType", None)
    if isinstance(rescale_type, str) and len(rescale_type.strip()) > 0:
        return normalize_rescale_type(rescale_type, context, indent=indent)

    modality_lut_sequence = dataset.get("ModalityLUTSequence", None)
    if isinstance(modality_lut_sequence, Sequence) and len(modality_lut_sequence) > 0:
        modality_lut_type = modality_lut_sequence[0].get("ModalityLUTType", None)
        if isinstance(modality_lut_type, str) and len(modality_lut_type.strip()) > 0:
            return normalize_rescale_type(modality_lut_type, context, indent=indent)

    # CT Image: an absent Rescale Type is HU for an original image that is not a localizer, and not multi-energy
    if dataset.get("SOPClassUID", None) == pydicom.uid.CTImageStorage and dataset.get("RescaleIntercept", None) is not None:

        image_type = dataset.get("ImageType", None)
        image_type_list = [str(value).strip().upper() for value in image_type] if image_type is not None and not isinstance(image_type, str) \
            else ([str(image_type).strip().upper()] if image_type is not None else [])
        multi_energy = str(dataset.get("MultienergyCTAcquisition", "") or "").strip().upper()

        if len(image_type_list) > 0 and image_type_list[0] == "ORIGINAL" \
           and not (len(image_type_list) > 2 and image_type_list[2] == "LOCALIZER") \
           and multi_energy != "YES":
            logger.debug(" "*(indent+0) + "DICOM RescaleType not found: HU for an original CT Image")
            return "HU"

    return None


#
# Edwin 2026-12-11
#
def convert_rescale_type_to_unit_code(rescale_type: str, context: Context, indent: int=0) -> CodeTuple|None:
    """
    Returns the SPHN UCUM unit code of a Rescale Type or Modality LUT Type (e.g. "HU" -> ("UCUM", "sblhnsfapoUsbr", "[hnsf'U]")),
        or None if it has no UCUM unit (e.g. "US" unspecified) or is unknown
    Parameters:
        - rescale_type: The Rescale Type or Modality LUT Type
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert is_valid_string(rescale_type)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    if rescale_type not in DataConverter.dicom_rescale_type_to_ucum_code_dict:
        context.logger.info(" "*(indent+0) + f"DICOM Rescale Type '{rescale_type}' is not a DICOM defined term, no unit is used")
        return None

    ucum_code = DataConverter.dicom_rescale_type_to_ucum_code_dict[rescale_type]

    if ucum_code is None:
        context.logger.debug(" "*(indent+0) + f"DICOM Rescale Type '{rescale_type}' has no UCUM unit")
        return None

    return convert_ucum_code_to_sphn_unit_code(ucum_code, f"DICOM Rescale Type '{rescale_type}'", context, indent=indent+2)


#
# Edwin 2026-12-11
#
def get_imaging_metric_from_rescale_type(rescale_type: str, context: Context, indent: int=0) -> ImagingMetricTuple|None:
    """
    Returns the ImagingMetric values (type code, unit code, None) of a Rescale Type or Modality LUT Type
        (e.g. "HU" -> (("DCM", "110850", "| X-Ray Attenuation |"), ("UCUM", "sblhnsfapoUsbr", "[hnsf'U]"), None)),
        or None if it has neither a type code nor a UCUM unit
    Parameters:
        - rescale_type: The Rescale Type or Modality LUT Type
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert is_valid_string(rescale_type)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    type_code: CodeTuple|None = DataConverter.dicom_rescale_type_to_imaging_metric_type_code_dict.get(rescale_type, None)
    unit_code = convert_rescale_type_to_unit_code(rescale_type, context, indent=indent)

    if type_code is None and unit_code is None:
        return None

    return (type_code, unit_code, None)


#
# Edwin 2026-12-11
#
def get_pixel_value_transformation_dataset_from_functional_group_item(
        functional_group_item: Dataset,
        functional_group_keyword: str,
        context: Context,
        indent: int=0
    ) -> Dataset|None:
    """
    Returns the DICOM PixelValueTransformationSequence item (Dataset) of a Shared or Per-Frame functional group item, or None if not available.
    The returned item contains the RescaleIntercept, RescaleSlope and RescaleType tags.
    Parameters:
        - functional_group_item: An item of the SharedFunctionalGroupsSequence or PerFrameFunctionalGroupsSequence
        - functional_group_keyword: The keyword of the functional groups sequence (used for logging)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0028,9145)
    # Keyword:              PixelValueTransformationSequence
    # Value Representation: Sequence (SQ)
    # Type:	                Required (1) in the Pixel Value Transformation macro (Enhanced CT, MR, PET)
    # Value Multiplicity:   1 (exactly one item)

    # Check
    assert isinstance(functional_group_item, Dataset)
    assert is_valid_string(functional_group_keyword)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = functional_group_item.get("PixelValueTransformationSequence", None)
    if value is None:
        logger.debug(" "*(indent+0) + f"DICOM {functional_group_keyword} > PixelValueTransformationSequence tag was not found or empty")
        return None

    if not isinstance(value, Sequence) or len(value) != 1:
        logger.warning(" "*(indent+0) + f"DICOM {functional_group_keyword} > PixelValueTransformationSequence tag has an unknown format")
        return None

    return value[0]
