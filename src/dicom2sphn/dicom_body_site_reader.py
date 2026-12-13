"""
dicom_body_site_reader.py:
    Part of the example dicom2sphn package.
    It contains the functions for reading the DICOM metadata for the SPHN BodySite and Laterality of a frame: the Body Part Examined,
    the Anatomic Region Sequence, the Primary Anatomic Structure Sequence, the Frame Anatomy Sequence and the laterality.
    See docs/BodySite.md.
"""

from pydicom import Dataset
from pydicom.sequence import Sequence

from .context import Context
from .data_converter import (
    DataConverter,
    normalize_dicom_term,
)
from .dicom_code_sequence_tags_reader import (
    get_code_meaning_from_dicom,
    get_code_value_from_dicom,
    get_coding_scheme_designator_from_dicom,
)
from .sphn_concepts.sphn_body_site import SPHNBodySite
from .sphn_concepts.sphn_code import SPHNCode
from .sphn_concepts.sphn_laterality import SPHNLaterality
from .tools import (
    get_lookup_coding_scheme_designator,
    is_valid_string,
)
from .value_selection import select_first_available_value

type CodeTuple = tuple[str, str, str]  # (coding scheme designator, code value, description) as used in the DataConverter dictionaries


# -----------------------------------------------------------------------------------------------------------------
# Create SPHN objects from DICOM data
# -----------------------------------------------------------------------------------------------------------------


#
# Edwin 2026-12-10
#
def create_sphn_body_site_list_for_frame(context: Context, indent: int=0) -> list[SPHNBodySite]|None:
    """
    Returns the SPHN BodySites of the current frame, or None if no body site could be determined, created from the values in the data_store:
        - Anatomic regions: the AnatomicRegionSequence (PerFrame, with Shared frame and instance level as fallbacks),
          or else the BodyPartExamined (instance level)
        - Primary anatomic structures: the PrimaryAnatomicStructureSequence (PerFrame, with Shared frame and instance level as fallbacks),
          added to the anatomic regions
        - Laterality: the laterality modifier of the code itself, or else the FrameLaterality (PerFrame, then Shared frame)
          or the ImageLaterality or Laterality (instance level)
    A body site with the same code and laterality is used only once.
    The SPHN BodySites are shared with the SPHN ImagingProcedure: a body site that already exists for the imaging study is reused
        (DataStore.get_procedure_level_sphn_body_site()).
    Parameters:
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger
    data_store = context.data_store
    sphn_schema = data_store.sphn_schema

    #
    # Select the codes
    #

    anatomic_region_list = select_first_available_value((
        ("PerFrame", data_store.perframe_frame_anatomic_region_list),
        ("Shared frame", data_store.shared_frame_anatomic_region_list),
        ("Instance level", data_store.instance_level_anatomic_region_list)
    ), "AnatomicRegionSequence", context, indent=indent)

    # The BodyPartExamined only when no anatomic region is coded
    if anatomic_region_list is None and data_store.instance_level_body_part_examined_code is not None:
        anatomic_region_list = [(data_store.instance_level_body_part_examined_code, None)]
        logger.debug(" "*(indent+0) + f"Using the BodyPartExamined code: '{data_store.instance_level_body_part_examined_code}'")

    primary_anatomic_structure_list = select_first_available_value((
        ("PerFrame", data_store.perframe_frame_primary_anatomic_structure_list),
        ("Shared frame", data_store.shared_frame_primary_anatomic_structure_list),
        ("Instance level", data_store.instance_level_primary_anatomic_structure_list)
    ), "PrimaryAnatomicStructureSequence", context, indent=indent)

    # The laterality of the image ("L", "R", "B" or "U"): "U" (unpaired) also stops the fallback, and has no SPHN Laterality
    image_laterality = select_first_available_value((
        ("PerFrame", data_store.perframe_frame_laterality),
        ("Shared frame", data_store.shared_frame_laterality),
        ("Instance level", data_store.instance_level_laterality)
    ), "laterality", context, indent=indent)

    image_laterality_code = DataConverter.dicom_laterality_dict.get(image_laterality, None) if image_laterality is not None else None

    #
    # Create the SPHN BodySites
    #

    def create_sphn_code(code_tuple: CodeTuple) -> SPHNCode:
        assert isinstance(code_tuple, tuple) and len(code_tuple) == 3 and all(is_valid_string(item) for item in code_tuple)
        return SPHNCode(
            sphn_schema=sphn_schema,
            has_coding_system_and_version=code_tuple[0],
            has_identifier=code_tuple[1],
            has_name=code_tuple[2]
        )

    sphn_body_site_list: list[SPHNBodySite] = []
    used_keys: list[tuple[str, str|None]] = []

    for code, own_laterality_code in (anatomic_region_list or []) + (primary_anatomic_structure_list or []):

        laterality_code = own_laterality_code if own_laterality_code is not None else image_laterality_code

        # A body site with the same code and laterality only once (e.g. the same code in the region and structure sequences)
        key = (code[1], laterality_code[1] if laterality_code is not None else None)
        if key in used_keys:
            continue
        used_keys.append(key)

        sphn_body_site = SPHNBodySite(
            sphn_schema=sphn_schema,
            has_code=create_sphn_code(code),
            has_laterality=SPHNLaterality(sphn_schema=sphn_schema, has_code=create_sphn_code(laterality_code)) \
                if laterality_code is not None else None
        )

        # Use the SPHN BodySite of the imaging study (procedure level) if it already exists
        sphn_body_site_list.append(data_store.get_procedure_level_sphn_body_site(sphn_body_site, logger, indent=indent+2))

    return sphn_body_site_list if len(sphn_body_site_list) > 0 else None


# -----------------------------------------------------------------------------------------------------------------
# DICOM tag reading functions at instance level
# -----------------------------------------------------------------------------------------------------------------


#
#  Edwin 2026-10-22, changed 2026-12-10
#
def convert_body_part_examined_term_to_code(body_part_examined_term: str, context: Context, indent: int=0) -> CodeTuple|None:
    """
    Returns the SNOMED CT code (coding scheme designator, code value, description) for the given BodyPartExamined term
        (DICOM PS3.16 Annex L), or None if the term is not known
    Parameters:
        - body_part_examined_term: The term obtained from the DICOM BodyPartExamined tag
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    assert is_valid_string(body_part_examined_term)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    normalized_term = normalize_dicom_term(body_part_examined_term)

    # The terms without a body structure (e.g. "PHANTOM") give no body site
    if normalized_term in DataConverter.dicom_body_part_examined_terms_without_body_site_normalized_key:
        logger.info(" "*(indent+0) + f"DICOM BodyPartExamined Term: '{body_part_examined_term}' is not a body structure, no body site is used")
        return None

    # Check if it is in the dictionary and convert to a corresponding SNOMED-CT code
    # (using the normalized key, e.g. "ABDOMEN PELVIS" -> "abdomenpelvis")
    result = DataConverter.dicom_body_part_examined_terms_dict_normalized_key.get(normalized_term, None)

    if result is None:
        logger.warning(" "*(indent+0) + f"DICOM BodyPartExamined Term: '{body_part_examined_term}' could not be converted to a corresponding code")
        return None

    # Check if conversion is ok
    assert isinstance(result, tuple) and len(result) == 3
    assert all(is_valid_string(item) for item in result)

    # SPHN BodySite: the code must be a body structure
    if not is_valid_sphn_body_site_code(result, f"DICOM BodyPartExamined Term '{body_part_examined_term}'", context, indent=indent):
        return None

    return result


#
# Edwin 2026-12-10
#
def convert_anatomy_code_item_to_code(dataset: Dataset, sequence_name: str, context: Context, indent: int=0) -> CodeTuple|None:
    """
    Returns the SNOMED CT code (coding scheme designator, code value, description) of a DICOM anatomy code sequence item
        (e.g. an AnatomicRegionSequence item), or None if it is not a SNOMED code:
        - SNOMED CT ("SCT"): used as is
        - SNOMED-RT ("SRT", or the retired "SNM3"): converted to SNOMED CT with DataConverter.snomed_rt_to_snomed_ct_dict
        - other coding schemes: not used
    The description is the DICOM Code Meaning.
    Parameters:
        - dataset: The DICOM code sequence item (Dataset)
        - sequence_name: The name of the DICOM code sequence (for logging)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert isinstance(dataset, Dataset)
    assert is_valid_string(sequence_name)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    coding_scheme_designator = get_coding_scheme_designator_from_dicom(dataset, context, indent=indent+2)
    code_value = get_code_value_from_dicom(dataset, context, indent=indent+2)
    code_meaning = get_code_meaning_from_dicom(dataset, context, indent=indent+2)

    if coding_scheme_designator is None or code_value is None or code_meaning is None:
        logger.warning(" "*(indent+0) + f"DICOM {sequence_name} item has no coding scheme designator, code value or code meaning")
        return None

    lookup_coding_scheme_designator = get_lookup_coding_scheme_designator(coding_scheme_designator)

    if lookup_coding_scheme_designator == "SCT":
        snomed_ct_code_value = code_value
    elif lookup_coding_scheme_designator == "SRT":
        snomed_ct_code_value = DataConverter.snomed_rt_to_snomed_ct_dict.get(code_value, None)
        if snomed_ct_code_value is None:
            logger.warning(" "*(indent+0) + f"DICOM {sequence_name} item SNOMED-RT code '{(coding_scheme_designator, code_value, code_meaning)}'" +
                           " has no known SNOMED CT code")
            return None
    else:
        logger.warning(" "*(indent+0) + f"DICOM {sequence_name} item code '{(coding_scheme_designator, code_value, code_meaning)}'" +
                       " is not a SNOMED code and is not used")
        return None

    code = ("SNOMED", snomed_ct_code_value, f"| {code_meaning} |")
    logger.debug(" "*(indent+0) + f"DICOM {sequence_name} item code '{(coding_scheme_designator, code_value, code_meaning)}' converted to: '{code}'")

    # SPHN BodySite: the code must be a body structure
    if not is_valid_sphn_body_site_code(code, f"DICOM {sequence_name} item", context, indent=indent):
        return None

    return code


#
# Edwin 2026-12-10
#
def is_valid_sphn_body_site_code(code: CodeTuple, source_name: str, context: Context, indent: int=0) -> bool:
    """
    Checks if the SNOMED CT code is valid for an SPHN BodySite: an active descendant of
        SNOMED CT 123037004 | Body structure (body structure) |, checked with the SNOMED CT terminology (context.snomed_ct).
    Returns True when no SNOMED CT terminology is configured (no check possible).
    Parameters:
        - code: The code (coding system, identifier, name), e.g. ("SNOMED", "818981001", "| Abdomen |")
        - source_name: The source of the code (for logging), e.g. "DICOM AnatomicRegionSequence item"
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert isinstance(code, tuple) and len(code) == 3
    assert is_valid_string(source_name)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    snomed_ct = context.snomed_ct

    if snomed_ct is None:
        return True

    code_value = code[1]

    if not snomed_ct.has_concept(code_value):
        context.logger.warning(" "*(indent+0) + f"{source_name} code '{code}' is not an active SNOMED CT concept" +
                               f" (SNOMED CT version {snomed_ct.get_version()}), no body site is used")
        return False

    if not snomed_ct.is_body_structure(code_value):
        context.logger.warning(" "*(indent+0) + f"{source_name} code '{code}' ('{snomed_ct.get_label(code_value)}')" +
                               " is not a body structure (SNOMED CT 123037004), no body site is used")
        return False

    return True


#
# Edwin 2026-12-10
#
def get_laterality_code_from_modifier_sequence(dataset: Dataset, modifier_sequence_keyword: str, context: Context, indent: int=0) -> CodeTuple|None:
    """
    Returns the SPHN Laterality code of the first laterality modifier (DICOM CID 244 Laterality) in the given modifier sequence
        of an anatomy code sequence item (e.g. the AnatomicRegionModifierSequence of an AnatomicRegionSequence item),
        or None if there is none. Other modifiers (e.g. "Upper", "Medial") are not a laterality and are not used.
    Parameters:
        - dataset: The DICOM anatomy code sequence item (Dataset)
        - modifier_sequence_keyword: The keyword of the modifier sequence, e.g. "AnatomicRegionModifierSequence"
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tags:                 (0008,2220) AnatomicRegionModifierSequence
    #                       (0008,2230) PrimaryAnatomicStructureModifierSequence
    # Value Representation: Sequence (SQ)
    # Type:	                Optional (3)
    # Value Multiplicity:   1 (one or more items)

    # Check
    assert isinstance(dataset, Dataset)
    assert modifier_sequence_keyword in ("AnatomicRegionModifierSequence", "PrimaryAnatomicStructureModifierSequence")
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = dataset.get(modifier_sequence_keyword, None)
    if value is None or (isinstance(value, Sequence) and len(value) == 0):
        return None

    if not isinstance(value, Sequence):
        logger.warning(" "*(indent+0) + f"DICOM {modifier_sequence_keyword} tag has an unknown format")
        return None

    for item in value:
        coding_scheme_designator = get_coding_scheme_designator_from_dicom(item, context, indent=indent+2)
        code_value = get_code_value_from_dicom(item, context, indent=indent+2)
        if coding_scheme_designator is None or code_value is None:
            continue
        laterality_code = DataConverter.dicom_laterality_modifier_code_dict.get(
            (get_lookup_coding_scheme_designator(coding_scheme_designator), code_value), None)
        if laterality_code is not None:
            return laterality_code
        logger.debug(" "*(indent+0) + f"DICOM {modifier_sequence_keyword} item '{(coding_scheme_designator, code_value)}' is not a laterality")

    return None


#
# Edwin 2026-12-10
#
def get_anatomy_code_list_from_dicom(
        dataset: Dataset,
        sequence_keyword: str,
        modifier_sequence_keyword: str,
        context: Context,
        indent: int=0
    ) -> list[tuple[CodeTuple, CodeTuple|None]]|None:
    """
    Returns a list of (SNOMED CT body structure code, SPHN Laterality code or None) pairs for the items of a DICOM
        AnatomicRegionSequence or PrimaryAnatomicStructureSequence, or None if not available or no item could be converted.
    The laterality is taken from the laterality modifier of the item itself (e.g. AnatomicRegionModifierSequence "Left").
    The dataset can be the instance level dataset or a FrameAnatomySequence item (enhanced multi-frame).
    Parameters:
        - dataset: The DICOM Dataset that contains the code sequence
        - sequence_keyword: "AnatomicRegionSequence" or "PrimaryAnatomicStructureSequence"
        - modifier_sequence_keyword: "AnatomicRegionModifierSequence" or "PrimaryAnatomicStructureModifierSequence"
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tags:                 (0008,2218) AnatomicRegionSequence
    #                       (0008,2228) PrimaryAnatomicStructureSequence
    # Value Representation: Sequence (SQ)
    # Type:	                Optional (3) in the General Image module, Required (1) in the General Anatomy Mandatory macro
    # Value Multiplicity:   1 (one or more items)

    # Note:
    #   The codes are SNOMED CT codes (DICOM CID 4 Anatomic Region and others), legacy SNOMED-RT codes in older DICOM data

    # Check
    assert (sequence_keyword, modifier_sequence_keyword) in (
        ("AnatomicRegionSequence", "AnatomicRegionModifierSequence"),
        ("PrimaryAnatomicStructureSequence", "PrimaryAnatomicStructureModifierSequence"))
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = dataset.get(sequence_keyword, None)
    if value is None or (isinstance(value, Sequence) and len(value) == 0):
        logger.debug(" "*(indent+0) + f"DICOM {sequence_keyword} tag was not found or empty")
        return None

    if not isinstance(value, Sequence):
        logger.warning(" "*(indent+0) + f"DICOM {sequence_keyword} tag has an unknown format")
        return None

    code_list: list[tuple[CodeTuple, CodeTuple|None]] = []

    for item in value:
        code = convert_anatomy_code_item_to_code(item, sequence_keyword, context, indent=indent+2)
        if code is None:
            continue
        laterality_code = get_laterality_code_from_modifier_sequence(item, modifier_sequence_keyword, context, indent=indent+2)
        if (code, laterality_code) not in code_list:
            code_list.append((code, laterality_code))

    return code_list if len(code_list) > 0 else None


#
# Edwin 2026-12-10
#
def get_laterality_from_dicom(dataset: Dataset, keyword: str, context: Context, indent: int=0) -> str|None:
    """
    Returns the value of the DICOM Laterality, ImageLaterality or FrameLaterality tag: "L" (left), "R" (right), "B" (both)
        or "U" (unpaired), or None if not available or unknown.
    The value is converted to an SPHN Laterality code with DataConverter.dicom_laterality_dict ("U" has no SPHN Laterality).
    "U" is returned (not None), so that an unpaired body part is not given the laterality of a less specific level.
    Parameters:
        - dataset: The DICOM Dataset that contains the tag (the instance level dataset or a FrameAnatomySequence item)
        - keyword: "Laterality", "ImageLaterality" or "FrameLaterality"
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tags:                 (0020,0060) Laterality          (General Series module: the laterality of a paired body part, R or L)
    #                       (0020,0062) ImageLaterality     (e.g. DX, MG, IO: R, L, U unpaired or B both)
    #                       (0020,9072) FrameLaterality     (FrameAnatomySequence of enhanced multi-frame: R, L, U or B)
    # Value Representation: Code String (CS)
    # Value Multiplicity:   1

    # Check
    assert isinstance(dataset, Dataset)
    assert keyword in ("Laterality", "ImageLaterality", "FrameLaterality")
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = dataset.get(keyword, None)
    if value is None or value == "":
        logger.debug(" "*(indent+0) + f"DICOM {keyword} tag was not found or empty")
        return None

    if not isinstance(value, str):
        logger.warning(" "*(indent+0) + f"DICOM {keyword} tag has an unknown format")
        return None

    laterality_value = value.strip().upper()

    if laterality_value not in ("L", "R", "B", "U"):
        logger.warning(" "*(indent+0) + f"DICOM {keyword}: '{value}' is not a known laterality")
        return None

    return laterality_value


#
#  Edwin 2026-10-22
#
def get_body_part_examined_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> str|None:
    """
    Returns the DICOM Term corresponding to the value of the DICOM BodyPartExamined tag
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0018,0015)
    # Keyword:              BodyPartExamined
    # Value Representation: Code String (CS)
    # Type:	                Optional (3)
    # Value Multiplicity:   1

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = dataset.get("BodyPartExamined", None)
    if value is None:
        logger.debug(" "*(indent+0) + "DICOM BodyPartExamined tag was not found or empty")  
        return None
    
    # It should be a string
    if not isinstance(value, str):
        logger.warning(" "*(indent+0) + "DICOM BodyPartExamined tag has an unknown format")
        return None

    # Remove whitespace and convert to uppercase
    body_part_examined_term = value.strip().upper()

    # Check if value is not empty
    if len(body_part_examined_term) == 0:
        logger.debug(" "*(indent+0) + "DICOM BodyPartExamined tag value contains only whitespace")
        return None

    assert is_valid_string(body_part_examined_term)

    return body_part_examined_term


# -----------------------------------------------------------------------------------------------------------------
# DICOM tag reading functions for the functional groups of enhanced (multi-frame) instances
# -----------------------------------------------------------------------------------------------------------------


#
# Edwin 2026-12-10
#
def get_frame_anatomy_dataset_from_functional_group_item(
        functional_group_item: Dataset,
        functional_group_keyword: str,
        context: Context,
        indent: int=0
    ) -> Dataset|None:
    """
    Returns the DICOM FrameAnatomySequence item (Dataset) of a Shared or Per-Frame functional group item, or None if not available.
    The returned item can contain the AnatomicRegionSequence, PrimaryAnatomicStructureSequence and FrameLaterality tags.
    Parameters:
        - functional_group_item: An item of the SharedFunctionalGroupsSequence or PerFrameFunctionalGroupsSequence
        - functional_group_keyword: The keyword of the functional groups sequence (used for logging)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0020,9071)
    # Keyword:              FrameAnatomySequence
    # Value Representation: Sequence (SQ)
    # Type:	                Required (1) in the Frame Anatomy macro
    # Value Multiplicity:   1 (exactly one item)

    # Location:
    #   [Shared|PerFrame]FunctionalGroupsSequence > FrameAnatomySequence > AnatomicRegionSequence (0008,2218)
    #                                                                    > PrimaryAnatomicStructureSequence (0008,2228)
    #                                                                    > FrameLaterality (0020,9072)

    # Note:
    #   Used in enhanced multi-frame instances, e.g. Enhanced CT, Enhanced MR, Enhanced XA, Enhanced XRF, Enhanced PET

    # Check
    assert isinstance(functional_group_item, Dataset)
    assert is_valid_string(functional_group_keyword)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = functional_group_item.get("FrameAnatomySequence", None)
    if value is None:
        logger.debug(" "*(indent+0) + f"DICOM {functional_group_keyword} > FrameAnatomySequence tag was not found or empty")
        return None

    # It should be a sequence with exactly one item
    if not isinstance(value, Sequence) or len(value) != 1:
        logger.warning(" "*(indent+0) + f"DICOM {functional_group_keyword} > FrameAnatomySequence tag has an unknown format")
        return None

    return value[0]


#
# Edwin 2026-12-10
#
def get_frame_anatomy_from_dicom(
        frame_anatomy_dataset: Dataset,
        level: str,
        context: Context,
        indent: int=0
    ) -> tuple[list[tuple[CodeTuple, CodeTuple|None]]|None, list[tuple[CodeTuple, CodeTuple|None]]|None, str|None]:
    """
    Returns a tuple with the anatomic region list, the primary anatomic structure list (each a list of
        (SNOMED CT body structure code, SPHN Laterality code or None) pairs, or None) and the FrameLaterality value
        ("L", "R", "B" or "U", or None) of a FrameAnatomySequence item
    Parameters:
        - frame_anatomy_dataset: The FrameAnatomySequence item
        - level: A description of where the item comes from (used for logging), e.g. "Shared frame"
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert isinstance(frame_anatomy_dataset, Dataset)
    assert is_valid_string(level)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    anatomic_region_list = get_anatomy_code_list_from_dicom(
        frame_anatomy_dataset, "AnatomicRegionSequence", "AnatomicRegionModifierSequence", context, indent=indent)
    primary_anatomic_structure_list = get_anatomy_code_list_from_dicom(
        frame_anatomy_dataset, "PrimaryAnatomicStructureSequence", "PrimaryAnatomicStructureModifierSequence", context, indent=indent)
    laterality = get_laterality_from_dicom(frame_anatomy_dataset, "FrameLaterality", context, indent=indent)

    logger.debug(" "*(indent+0) + f"{level} anatomic regions: '{anatomic_region_list}'" +
                 f", primary anatomic structures: '{primary_anatomic_structure_list}'" +
                 f", FrameLaterality: '{laterality}'")

    return (anatomic_region_list, primary_anatomic_structure_list, laterality)
