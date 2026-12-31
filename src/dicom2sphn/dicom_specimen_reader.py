"""
dicom_specimen_reader.py:
    Part of the example dicom2sphn package.
    It reads the DICOM Specimen Module of the whole-slide instances (see docs/Whole-Slide-Imaging.md) into the SDPI concepts
    (only with the SDPI schema):
        - SDPI HistologySlide: the container (the slide) of the series: Container Identifier, Barcode Value, Container Type
        - the specimen of an item of the Specimen Description Sequence (the specimen on the slide): an SDPI TissueSection,
          or an SPHN Sample for a cytology slide (get_slide_specimen_type)
        - its parent specimens (SPHN Sample, or SDPI TissueBlock when the container is a tissue cassette), from the
          sampling steps of the Specimen Preparation Sequence, with an SPHN SampleProcessing per sampling step
        - the sample retrieval: an SPHN SampleProcessing without input per collection step, with the collection method
        - SDPI Staining: one per staining step, with a SNOMED CT staining method from the stain substances
    The samples are created only when a collection step has a DateTime of processing: sphn:hasCollectionDateTime is
        required (1:1). Without it the slide and the stainings are created, without samples and sample retrieval
        (a warning per series).
    The specimen preparation steps are DICOM TID 8001 "Specimen Preparation" content items (PS3.16). Content items without
        a Value Type and a description item without a Specimen Identifier are handled with a warning (parse_specimen_step,
        create_specimen_description_concepts).
"""
import copy
from dataclasses import dataclass, field
from datetime import datetime, tzinfo

from pydicom import Dataset
from pydicom.sequence import Sequence

from .context import Context
from .data_converter import DataConverter
from .dicom_whole_slide_imaging_reader import (
    get_allowed_whole_slide_codes,
    log_whole_slide_warning_once,
)
from .sdpi_concepts.sdpi_antibody import ANTIBODY_PRODUCT_CODING_SYSTEM, SDPIAntibody
from .sdpi_concepts.sdpi_histology_slide import SDPIHistologySlide
from .sdpi_concepts.sdpi_staining import SDPIStaining
from .sdpi_concepts.sdpi_tissue_block import SDPITissueBlock
from .sdpi_concepts.sdpi_tissue_section import SDPITissueSection
from .sdpi_concepts.sdpi_whole_slide_imaging_series import SDPIWholeSlideImagingSeries
from .sphn_concepts.sphn_code import SPHNCode
from .sphn_concepts.sphn_protein import PROTEIN_CODING_SYSTEM, SPHNProtein
from .sphn_concepts.sphn_sample import SPHNSample
from .sphn_concepts.sphn_sample_processing import SPHNSampleProcessing
from .tools import (
    complete_dicom_datetime,
    get_dicom_timezone,
    get_lookup_coding_scheme_designator,
    is_valid_string,
)

# The DICOM attributes of the Specimen Module that are kept per series (the first instance with specimen data)
SPECIMEN_MODULE_KEYWORDS = ("ContainerIdentifier", "ContainerDescription", "ContainerTypeCodeSequence", "BarcodeValue",
                            "SpecimenDescriptionSequence", "TimezoneOffsetFromUTC")

# The concept names of the TID 8001 content items, as (coding system, code value) after the SNOMED-RT to SNOMED CT conversion
SPECIMEN_IDENTIFIER = ("DCM", "121041")                     # Specimen Identifier
PROCESSING_TYPE = ("DCM", "111701")                         # Processing type (some files use the scheme SRT for this DCM code)
DATETIME_OF_PROCESSING = ("DCM", "111702")                  # DateTime of processing
PROCESSING_STEP_DESCRIPTION = ("DCM", "111703")             # Processing step description
SAMPLING_METHOD = ("DCM", "111704")                         # Sampling method
PARENT_SPECIMEN_IDENTIFIER = ("DCM", "111705")              # Parent Specimen Identifier
PARENT_SPECIMEN_TYPE = ("DCM", "111707")                    # Parent specimen type
USING_SUBSTANCE = ("SNOMED", "424361007")                   # Using substance (SNOMED-RT G-C350)
FIXATIVE_NAMES = (("SNOMED", "430864009"), ("DCM", "111715"))       # Tissue fixative, Specimen fixative
EMBEDDING_MEDIUM_NAMES = (("SNOMED", "430863003"), ("DCM", "111716"))  # Tissue embedding medium, Specimen embedding media
SPECIMEN_CONTAINER = ("SNOMED", "434711009")                # Specimen container
# Specimen collection (SNOMED-RT P3-02000): the concept name of the collection method; one file codes it as DCM 17636008
SPECIMEN_COLLECTION_NAMES = (("SNOMED", "17636008"), ("DCM", "17636008"))
# The marker and antibody content items of a staining step (as in the HTAN files of IDC), as get_staining_code_key gives them
COMPONENT_INVESTIGATED = ("SNOMED", "246094008")            # Component investigated: the marker (a code and a text)
STAINING_TECHNIQUE = ("SNOMED", "703857004")                # Staining technique, e.g. 406858009 |Fluorescent stain method|
CLONE = ("NCIT", "C37925")                                  # Clone
MANUFACTURER_NAME = ("UMLS", "C0947322")                    # Manufacturer Name
BRAND_NAME = ("DCM", "111529")                              # Brand Name: the catalog number in the HTAN-HMS files
# Not stored (SDPI has no property for them), only logged (debug)
CHANNEL = ("NCIT", "C44170")                                # Channel
CYCLE = ("NCIT", "C25472")                                  # Cycle
DILUTION = ("UMLS", "C4281604")                             # Dilution
USING_FLUOROPHORE = ("UMLS", "C0598447")                    # Using Fluorophore

# The processing types (TID 8001 Processing type values)
PROCESSING_TYPE_COLLECTION = ("SNOMED", "17636008")         # Specimen collection (SNOMED-RT P3-02000)
PROCESSING_TYPE_SAMPLING = ("SNOMED", "433465004")          # Sampling of tissue specimen (SNOMED-RT P3-4000A)
PROCESSING_TYPE_STAINING = ("SNOMED", "127790008")          # Staining (SNOMED-RT P3-00003)

# The SNOMED CT codes of the SDPI schema
SLIDE_TYPE_CODE = "433466003"                               # Microscope slide: sdpi:HistologySlide sphn:hasTypeCode (and descendants)
TISSUE_CASSETTE_CODE = "434464009"                          # Tissue cassette: the container of a tissue block
SPECIMEN_CODE = "123038009"                                 # Specimen: sphn:Sample sphn:hasMaterialTypeCode (descendants)
REMOVAL_CODE = "118292001"                                  # Removal (procedure): the collection method of a sample retrieval (and descendants)
STAINING_METHOD_CODES = ("127790008", "426329006")          # Staining method, FISH: sphn:hasCode of the SDPI Staining (and descendants)

# The cytology slides (get_slide_specimen_type)
LIQUID_BASED_TECHNIQUE_CODE = "726444000"                   # Liquid-based preparation technique (and descendants, e.g. ThinPrep)
LIQUID_BASED_MATERIAL_CODE = "430346005"                    # Liquid based cytologic material (specimen)
SMEAR_SAMPLING_CODE = "448895004"                           # Sampling for smear (procedure) (and descendants)
SMEAR_SPECIMEN_CODE = "258433009"                           # Smear specimen (specimen)
CYTOLOGY_SPECIMEN_TYPE_CODES = (
    "48469005",                                             # Cytologic material (specimen)
    "258433009",                                            # Smear specimen (specimen)
    "258442002",                                            # Fluid specimen (specimen)
    "119297000",                                            # Blood specimen (specimen)
)
EDTA_CODE = "69519002"                                      # Edetic acid (substance): an anticoagulant, also used to decalcify bone

# The fixatives that map to a member of the SPHN value set sphn:Sample_fixationType: (coding system, code value) as
#   get_staining_code_key gives them (SNOMED CT as "SNOMED", other coding schemes in upper case)
SPECIMEN_FIXATIVE_2_FIXATION_TYPE = {
    ("SNOMED", "434162003"): "NeutralBufferedFormalin",     # Neutral buffered formalin (SNOMED-RT C-2141C)
    ("SNOMED", "431510009"): "AldehydeBased",               # Formalin: true for both kinds of formalin; the value set has no general formalin (step 11)
    ("NCIT", "C185113"): "PAXgeneTissue",                   # PAXgene Tissue System (GTEx, step 11)
}
NONE_USED_SUBSTANCE = ("SNOMED", "262001002")               # None used: "Using substance" of an unstained slide (step 11)


# -----------------------------------------------------------------------------------------------------------------
# The parsed specimen preparation steps
# -----------------------------------------------------------------------------------------------------------------

@dataclass
class SpecimenStep:
    """
    One item of the Specimen Preparation Sequence (0040,0610): the TID 8001 content items of one preparation step
    """
    specimen_identifier: str|None = None
    processing_type: tuple[str, str]|None = None
    processing_datetime: str|None = None
    description: str|None = None
    sampling_method: tuple[str, str, str|None]|None = None
    parent_specimen_identifier: str|None = None
    parent_specimen_type: tuple[str, str, str|None]|None = None
    substance_code_list: list[tuple[str, str, str|None]] = field(default_factory=list)
    substance_text_list: list[str] = field(default_factory=list)
    fixative_code_list: list[tuple[str, str, str|None]] = field(default_factory=list)
    embedding_medium_code_list: list[tuple[str, str, str|None]] = field(default_factory=list)
    container_code_list: list[tuple[str, str, str|None]] = field(default_factory=list)
    collection_method: tuple[str, str, str|None]|None = None
    # The marker and antibody items of a staining step (get_staining_antibody)
    component_code_list: list[tuple[str, str, str|None]] = field(default_factory=list)
    component_text_list: list[str] = field(default_factory=list)
    staining_technique: tuple[str, str, str|None]|None = None
    clone: str|None = None
    manufacturer_name: str|None = None
    brand_name: str|None = None
    # Not stored, only logged: (name, value) of Channel, Cycle, Dilution and Using Fluorophore
    not_stored_list: list[tuple[str, str]] = field(default_factory=list)
    # Every concept name and code value of the step (for the liquid-based technique, which Hologic writes as a name)
    code_list: list[tuple[str, str, str|None]] = field(default_factory=list)
    # The content items whose value was read without a Value Type (0040,A040), and the number of values read (code,
    # text or DateTime): a step without any value is reported (create_specimen_description_concepts)
    number_of_items_without_value_type: int = 0
    number_of_values: int = 0

    def is_collection_step(self) -> bool:
        """A step with the Processing type Specimen collection, or with a collection method (also without a Processing type)"""
        return self.processing_type == PROCESSING_TYPE_COLLECTION or self.collection_method is not None

    def is_sampling_from_itself(self) -> bool:
        """A sampling step whose Parent Specimen Identifier is its own Specimen Identifier (e.g. a smear from a vial)"""
        return self.parent_specimen_identifier is not None and self.parent_specimen_identifier == self.specimen_identifier


#
# Edwin 2026-12-22
#
def normalize_specimen_code(code_item: Dataset) -> tuple[str, str, str|None]|None:
    """
    Returns (coding system, code value, code meaning) of a DICOM code item, without logging:
        - SNOMED CT ("SCT") as "SNOMED"; SNOMED-RT ("SRT", "SNM3") converted to "SNOMED" when the code is known, else "SRT"
        - DCM as "DCM"; other coding schemes (e.g. LN for LOINC) as they are
    Returns None if the coding scheme designator or the code value is missing.
    """
    assert isinstance(code_item, Dataset)

    scheme = str(code_item.get("CodingSchemeDesignator", "") or "").strip()
    value = str(code_item.get("CodeValue", "") or code_item.get("LongCodeValue", "") or "").strip()
    meaning = str(code_item.get("CodeMeaning", "") or "").strip() or None
    if scheme == "" or value == "":
        return None

    lookup_scheme = get_lookup_coding_scheme_designator(scheme)
    if lookup_scheme == "SCT":
        return ("SNOMED", value, meaning)
    if lookup_scheme == "SRT":
        snomed_ct_value = DataConverter.snomed_rt_to_snomed_ct_dict.get(value, None)
        return ("SNOMED", snomed_ct_value, meaning) if snomed_ct_value is not None else ("SRT", value, meaning)
    if lookup_scheme == "DCM":
        return ("DCM", value, meaning)
    return (scheme, value, meaning)


#
# Edwin 2026-12-22
#
def _get_first_code(sequence) -> tuple[str, str, str|None]|None:
    for code_item in sequence or []:
        code = normalize_specimen_code(code_item)
        if code is not None:
            return code
    return None


#
# Edwin 2026-12-22
#
def _get_text(value) -> str|None:
    return str(value).strip() if is_valid_string(value) else None


#
# Edwin 2026-12-23
#
def get_staining_code_key(code: tuple[str, str, str|None]|None) -> tuple[str, str]|None:
    """
    Returns (coding system, code value) of a code of normalize_specimen_code, with the coding system in upper case
        (NCIt and NCIT, LN, UMLS, RRID): the keys of the marker tables of DataConverter and of
        SPECIMEN_FIXATIVE_2_FIXATION_TYPE. SNOMED CT stays "SNOMED".
    """
    return None if code is None else (code[0].upper(), code[1])


#
# Edwin 2026-12-23
#
def parse_specimen_step(step_item: Dataset) -> SpecimenStep:
    """
    Returns the SpecimenStep of an item of the Specimen Preparation Sequence (0040,0610), from its Specimen Preparation
        Step Content Item Sequence (0040,0612). Unknown content items are ignored.
    A content item without a Value Type (0040,A040), as in some Huron files, gives the value that is present: the Concept
        Code Sequence as a code, else the Text Value as a text (counted in number_of_items_without_value_type).
        A Value Type that is present keeps its meaning.
    """
    assert isinstance(step_item, Dataset)

    step = SpecimenStep()

    for content_item in step_item.get("SpecimenPreparationStepContentItemSequence", None) or []:
        name = _get_first_code(content_item.get("ConceptNameCodeSequence", None))
        if name is None:
            continue
        name_key = (name[0], name[1])
        value_type = str(content_item.get("ValueType", "") or "").strip().upper()
        if value_type == "":
            if _get_first_code(content_item.get("ConceptCodeSequence", None)) is not None:
                value_type = "CODE"
            elif _get_text(content_item.get("TextValue", None)) is not None:
                value_type = "TEXT"
            if value_type != "":
                step.number_of_items_without_value_type += 1
        code = _get_first_code(content_item.get("ConceptCodeSequence", None)) if value_type == "CODE" else None
        text = _get_text(content_item.get("TextValue", None)) if value_type == "TEXT" else None
        if code is not None or text is not None or _get_text(content_item.get("DateTime", None)) is not None:
            step.number_of_values += 1
        step.code_list.append(name)
        if code is not None:
            step.code_list.append(code)

        if name_key == SPECIMEN_IDENTIFIER:
            step.specimen_identifier = text
        elif name_key == PROCESSING_TYPE or name[1] == PROCESSING_TYPE[1]:
            # Some files code the DCM concept "Processing type" with the scheme SRT
            step.processing_type = (code[0], code[1]) if code is not None else None
        elif name_key == DATETIME_OF_PROCESSING:
            step.processing_datetime = _get_text(content_item.get("DateTime", None))
        elif name_key == PROCESSING_STEP_DESCRIPTION:
            step.description = text
        elif name_key == SAMPLING_METHOD:
            step.sampling_method = code
        elif name_key == PARENT_SPECIMEN_IDENTIFIER:
            step.parent_specimen_identifier = text
        elif name_key == PARENT_SPECIMEN_TYPE:
            step.parent_specimen_type = code
        elif name_key == USING_SUBSTANCE:
            if code is not None:
                step.substance_code_list.append(code)
            elif text is not None:
                step.substance_text_list.append(text)
        elif name_key in FIXATIVE_NAMES and code is not None:
            step.fixative_code_list.append(code)
        elif name_key in EMBEDDING_MEDIUM_NAMES and code is not None:
            # Only used for the cytology rules: SPHN has no property for the embedding medium
            step.embedding_medium_code_list.append(code)
        elif name_key == SPECIMEN_CONTAINER and code is not None:
            step.container_code_list.append(code)
        elif name_key in SPECIMEN_COLLECTION_NAMES and code is not None:
            step.collection_method = code
        else:
            upper_name_key = get_staining_code_key(name)
            if upper_name_key == COMPONENT_INVESTIGATED:
                if code is not None:
                    step.component_code_list.append(code)
                elif text is not None:
                    step.component_text_list.append(text)
            elif upper_name_key == STAINING_TECHNIQUE:
                step.staining_technique = code
            elif upper_name_key == CLONE:
                step.clone = text
            elif upper_name_key == MANUFACTURER_NAME:
                step.manufacturer_name = text
            elif upper_name_key == BRAND_NAME:
                step.brand_name = text
            elif upper_name_key in (CHANNEL, CYCLE, DILUTION, USING_FLUOROPHORE) and (code is not None or text is not None):
                step.not_stored_list.append((name[2] or name[1], text if text is not None else f"{code[2] or code[1]} ({code[0]} {code[1]})"))

    return step


# -----------------------------------------------------------------------------------------------------------------
# Instance level: keep the Specimen Module of the series
# -----------------------------------------------------------------------------------------------------------------

#
# Edwin 2026-12-22
#
def get_specimen_module_key(instance_ds: Dataset) -> tuple:
    """
    Returns a short key of the Specimen Module of an instance, to check that the instances of a series show the same slide:
        (Container Identifier, Barcode Value, the Specimen Identifiers of the Specimen Description Sequence)
    """
    assert isinstance(instance_ds, Dataset)
    specimen_identifiers = tuple(sorted(str(item.get("SpecimenIdentifier", "") or "").strip()
                                        for item in instance_ds.get("SpecimenDescriptionSequence", None) or []))
    return (_get_text(instance_ds.get("ContainerIdentifier", None)), _get_text(instance_ds.get("BarcodeValue", None)), specimen_identifiers)


#
# Edwin 2026-12-23
#
def _get_matching_description_item(kept_sequence: Sequence, item: Dataset, position: int, number_of_items: int) -> Dataset|None:
    """
    Returns the item of the kept Specimen Description Sequence that describes the same specimen as an item of a later
        instance: the one with the same Specimen Identifier. Without an identifier (or with one that is not unique):
        the item at the same position, only when both sequences have the same number of items. Else None.
    """
    identifier = _get_text(item.get("SpecimenIdentifier", None))
    if identifier is not None:
        matches = [kept for kept in kept_sequence if _get_text(kept.get("SpecimenIdentifier", None)) == identifier]
        if len(matches) == 1:
            return matches[0]
        if len(matches) == 0:
            return None
    return kept_sequence[position] if len(kept_sequence) == number_of_items else None


#
# Edwin 2026-12-23
#
def _get_step_content(step_item: Dataset) -> list:
    """Returns the content items of a preparation step, to compare steps (the JSON form, without the order of the keys)"""
    return [content_item.to_json_dict() for content_item in step_item.get("SpecimenPreparationStepContentItemSequence", None) or []]


#
# Edwin 2026-12-23
#
def add_specimen_steps_of_instance(specimen_ds: Dataset, instance_ds: Dataset, context: Context, indent: int=0) -> int:
    """
    Adds the preparation steps of a later instance of the series to the kept Specimen Module (specimen_ds), for each
        specimen (matched by Specimen Identifier, else by position when both have the same number of specimens):
        a step is added when no step that was kept before this instance has the same content items. Steps that occur
        twice in one instance are kept as they are. This gives e.g. one staining step per channel when each instance
        of a multiplexed slide has only the staining of its own channel (HTAN-HMS).
    Returns the number of steps added.
    """
    assert isinstance(specimen_ds, Dataset)
    assert isinstance(instance_ds, Dataset)
    assert isinstance(context, Context)

    kept_sequence = specimen_ds.get("SpecimenDescriptionSequence", None) or Sequence()
    instance_sequence = instance_ds.get("SpecimenDescriptionSequence", None) or Sequence()
    number_of_added_steps = 0

    for position, item in enumerate(instance_sequence):
        kept_item = _get_matching_description_item(kept_sequence, item, position, len(instance_sequence))
        if kept_item is None:
            continue
        kept_steps = kept_item.get("SpecimenPreparationSequence", None)
        kept_contents = [_get_step_content(step_item) for step_item in kept_steps or []]
        new_steps = [step_item for step_item in item.get("SpecimenPreparationSequence", None) or []
                     if _get_step_content(step_item) not in kept_contents]
        if len(new_steps) == 0:
            continue
        if kept_steps is None:
            kept_item.SpecimenPreparationSequence = Sequence()
            kept_steps = kept_item.SpecimenPreparationSequence
        for step_item in new_steps:
            kept_steps.append(copy.deepcopy(step_item))
        number_of_added_steps += len(new_steps)

    if number_of_added_steps > 0:
        context.logger.debug(" "*(indent+0) + f"Whole-slide specimen: {number_of_added_steps} preparation step(s) of this instance added")
    return number_of_added_steps


#
# Edwin 2026-12-23
#
def collect_whole_slide_specimen(instance_ds: Dataset, context: Context, indent: int=0) -> None:
    """
    Keeps the Specimen Module of the first whole-slide instance of the series (data_store.whole_slide_specimen_ds), and
        adds the preparation steps of the later instances with the same slide (add_specimen_steps_of_instance).
    A later instance with a different slide (get_specimen_module_key) gives a warning once per series; the first is used
        and the steps of that instance are not added.
    Only with the SDPI schema.
    """
    assert isinstance(instance_ds, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    data_store = context.data_store

    if not isinstance(data_store.sphn_imaging_series, SDPIWholeSlideImagingSeries):
        return

    key = get_specimen_module_key(instance_ds)

    if data_store.whole_slide_specimen_ds is None:
        specimen_ds = Dataset()
        for keyword in SPECIMEN_MODULE_KEYWORDS:
            if keyword in instance_ds:
                # A copy: the steps of later instances are added to it
                setattr(specimen_ds, keyword, copy.deepcopy(instance_ds.get(keyword)))
        data_store.whole_slide_specimen_ds = specimen_ds
        data_store.whole_slide_specimen_key = key
        context.logger.debug(" "*(indent+0) + f"Whole-slide specimen: Container Identifier '{key[0]}', Barcode '{key[1]}', Specimen Identifiers {list(key[2])}")
    elif key != data_store.whole_slide_specimen_key:
        log_whole_slide_warning_once(f"The whole-slide instances of series '{data_store.series_instance_uid}' have a different"
                                     f" slide or specimen ({data_store.whole_slide_specimen_key} and {key}); the first is used", context, indent)
    else:
        add_specimen_steps_of_instance(data_store.whole_slide_specimen_ds, instance_ds, context, indent)


# -----------------------------------------------------------------------------------------------------------------
# Series level: the slide, the samples and the processing steps
# -----------------------------------------------------------------------------------------------------------------

#
# Edwin 2026-12-31
#
def get_staining_method_code(step: SpecimenStep, context: Context, indent: int=0) -> str|None:
    """
    Returns the SNOMED CT staining method of a staining step, or None:
        1. from its substances ("Using substance"):
            - hematoxylin with water or spirit soluble eosin: 104210008 |Hematoxylin and eosin stain method|
            - Wright stain with Giemsa stain: 104215003 |Wright-Giemsa stain method|
            - one substance of DICOM CID 8112: its staining method (DataConverter.specimen_stain_substance_2_staining_method)
        2. else its Staining Technique (SCT 703857004), when it is a staining method that the SDPI Staining allows
           (127790008 |Staining method| or 426329006 |FISH|, or a descendant), e.g. 406858009 |Fluorescent stain method|
        3. else an immunostain in the substances (DataConverter.staining_immunostain_codes, e.g. a LOINC "... Ag Immune
           stain", with or without a target in the marker table): 13269000 |Immunocytochemical stain|
        4. else None, with a warning once per series (a probe, e.g. EBER, gets its own warning: no SDPI Probe yet)
    """
    assert isinstance(step, SpecimenStep)
    assert isinstance(context, Context)

    snomed_substances = {code[1] for code in step.substance_code_list if code[0] == "SNOMED"}
    other_substances = [code for code in step.substance_code_list if code[0] != "SNOMED"] + step.substance_text_list
    described = [f"{code[2] or code[1]} ({code[0]} {code[1]})" for code in step.substance_code_list] + \
                [f"'{text}' (text)" for text in step.substance_text_list]

    # 1. The substances
    if len(described) > 0 and len(other_substances) == 0:
        hematoxylin = DataConverter.staining_hematoxylin_substance
        eosins = snomed_substances - {hematoxylin}
        if hematoxylin in snomed_substances and len(eosins) > 0 and eosins <= DataConverter.staining_eosin_substances:
            return DataConverter.staining_hematoxylin_and_eosin_method
        if snomed_substances == DataConverter.staining_wright_giemsa_substances:
            return DataConverter.staining_wright_giemsa_method
        if len(snomed_substances) == 1:
            method = DataConverter.specimen_stain_substance_2_staining_method.get(next(iter(snomed_substances)), None)
            if method is not None:
                return method

    # 2. The Staining Technique
    technique = step.staining_technique
    if technique is not None:
        if any(_is_snomed_code_or_descendant(technique, allowed, context) for allowed in STAINING_METHOD_CODES):
            return technique[1]
        log_whole_slide_warning_once(f"Whole-slide Staining Technique '{technique}' is not a staining method of the SDPI Staining"
                                     " (127790008 or 426329006, or a descendant; checked with the SNOMED CT terminology); not used", context, indent)

    # 3. An immunostain
    substance_keys = [get_staining_code_key(code) for code in step.substance_code_list]
    if any(key in DataConverter.staining_immunostain_codes for key in substance_keys):
        return DataConverter.staining_immunostain_method

    # 4. No code
    probes = [DataConverter.staining_probe_codes[key] for key in substance_keys if key in DataConverter.staining_probe_codes]
    if len(probes) > 0:
        log_whole_slide_warning_once(f"Whole-slide staining step with the probe {probes} ({described}): no SDPI Probe, as its target"
                                     " has no code yet, and no SNOMED CT staining method; the SDPI Staining has no code", context, indent)
    elif len(described) == 0:
        log_whole_slide_warning_once("Whole-slide staining step without a substance: the SDPI Staining has no code", context, indent)
    else:
        log_whole_slide_warning_once(f"Whole-slide staining substances {described} have no SNOMED CT staining method"
                                     " (only hematoxylin and eosin, Wright and Giemsa, or one substance of DICOM CID 8112); the SDPI Staining has no code", context, indent)
    return None


#
# Edwin 2026-12-31
#
def get_staining_marker(step: SpecimenStep) -> tuple[tuple[str, str]|None, str, tuple[str, str]|None]:
    """
    Returns the marker of a staining step: (its code key, a name for the log, (marker name, UniProtKB accession) or None).
        The marker is the first coded "Component investigated" (with its text for a code of
        DataConverter.staining_marker_text_2_protein), else an immunostain in "Using substance" that names a marker
        (not one of DataConverter.staining_immunostain_codes_without_marker). (None, ..., None) when the step names no
        marker.
    """
    assert isinstance(step, SpecimenStep)

    texts = [text.strip().lower() for text in step.component_text_list]
    for code in step.component_code_list:
        key = get_staining_code_key(code)
        name = f"{code[2] or code[1]} ({code[0]} {code[1]})" + (f" '{step.component_text_list[0]}'" if len(step.component_text_list) > 0 else "")
        if key in DataConverter.staining_marker_2_protein:
            return (key, name, DataConverter.staining_marker_2_protein[key])
        by_text = DataConverter.staining_marker_text_2_protein.get(key, {})
        for text in texts:
            if text in by_text:
                return (key, name, by_text[text])
        return (key, name, None)

    for code in step.substance_code_list:
        key = get_staining_code_key(code)
        if key in DataConverter.staining_immunostain_codes and key not in DataConverter.staining_immunostain_codes_without_marker:
            return (key, f"{code[2] or code[1]} ({code[0]} {code[1]})", DataConverter.staining_marker_2_protein.get(key))

    if len(step.component_text_list) > 0:
        return (None, f"'{step.component_text_list[0]}' (text)", None)
    return (None, "", None)


#
# Edwin 2026-12-31
#
def get_staining_antibody(step: SpecimenStep, context: Context, indent: int=0) -> SDPIAntibody|None:
    """
    Returns the SDPI Antibody of a staining step, or None. An Antibody is created when the step names an antibody
        and its marker (get_staining_marker) has a UniProtKB accession in the marker table. The step names an antibody
        with:
        - an antibody product in "Using substance": an RRID, or an antibody substance of
          DataConverter.staining_antibody_substance_codes
        - an immunostain in "Using substance" (DataConverter.staining_immunostain_codes)
        - a text in "Using substance" (e.g. "anti PD-L1") and a Clone (NCIt C37925) other than "NA" (step 11). The
          target still comes from the coded marker, never from the text.
        The Antibody:
        - has target: an SPHN Protein with the UniProtKB accession
        - has product code: the RRID (coding system "RRID"); has vendor name: Manufacturer Name; has identifier: Brand
          Name (the catalog number)
        - has clone: Clone, except values that are not a clone ("NA", "polyclonal"); else the clone that the code of
          the immunostain names (MOC-31, Ber-EP4)
    No Antibody, with a warning once per series that names the marker: an antibody or immunostain whose marker is not in
        the table, an immunostain that names no marker, or one without a target (a cytokeratin cocktail, collagen type
        IV, double-stranded DNA, p40). A secondary antibody (its marker is the protein of an animal) and DNA (Hoechst has
        an RRID) are only logged. A step without an antibody or immunostain gives no Antibody: it is not guessed from the
        marker.
    Channel, Cycle, Dilution and Using Fluorophore are not stored (no SDPI property), only logged.
    """
    assert isinstance(step, SpecimenStep)
    assert isinstance(context, Context)

    logger = context.logger
    sphn_schema = context.data_store.sphn_schema

    if len(step.not_stored_list) > 0:
        logger.debug(" "*(indent+0) + f"Whole-slide staining step: not stored (no SDPI property) {step.not_stored_list}")

    substance_keys = [get_staining_code_key(code) for code in step.substance_code_list]
    product_codes = [code for code in step.substance_code_list if get_staining_code_key(code)[0] == ANTIBODY_PRODUCT_CODING_SYSTEM]
    is_antibody = len(product_codes) > 0 or any(key in DataConverter.staining_antibody_substance_codes for key in substance_keys)
    is_immunostain = any(key in DataConverter.staining_immunostain_codes for key in substance_keys)
    # An antibody named only as a text, with a Clone (step 11, the multiplex IHC series of HTA9_1)
    is_antibody_text = len(step.substance_text_list) > 0 and step.clone is not None \
                       and step.clone.lower() not in DataConverter.staining_clone_not_applicable
    is_antibody = is_antibody or is_antibody_text

    marker_key, marker_name, protein = get_staining_marker(step)

    if not is_antibody and not is_immunostain:
        if marker_key is not None or marker_name != "":
            logger.debug(" "*(indent+0) + f"Whole-slide staining step with the marker {marker_name} names no antibody: no SDPI Antibody")
        return None

    if marker_key in DataConverter.staining_marker_without_target:
        reason, warn = DataConverter.staining_marker_without_target[marker_key]
        message = f"Whole-slide staining step with the marker {marker_name}: {reason}, no SDPI Antibody"
        if warn:
            log_whole_slide_warning_once(message, context, indent)
        else:
            logger.info(" "*(indent+0) + message)
        return None

    if marker_key is None and marker_name == "":
        without_marker = [f"{code[2] or code[1]} ({code[0]} {code[1]})" for code in step.substance_code_list
                          if get_staining_code_key(code) in DataConverter.staining_immunostain_codes_without_marker]
        what = f"the immunostain {without_marker}" if len(without_marker) > 0 else "an antibody or immunostain"
        log_whole_slide_warning_once(f"Whole-slide staining step with {what}: the marker is missing, no SDPI Antibody", context, indent)
        return None

    if protein is None:
        log_whole_slide_warning_once(f"Whole-slide staining step with an antibody or immunostain: the marker {marker_name}"
                                     " is not in the marker table (no UniProtKB accession), no SDPI Antibody", context, indent)
        return None

    # The clone: the Clone of the step, unless it is not a clone ("NA", "polyclonal"); else the clone of the immunostain code
    clone = step.clone if step.clone is not None and step.clone.lower() not in DataConverter.staining_clone_not_a_clone else None
    if step.clone is not None and clone is None:
        logger.debug(" "*(indent+0) + f"Whole-slide staining step with the marker {marker_name}: the Clone '{step.clone}' is not a clone; not stored")
    if clone is None:
        clone = next((DataConverter.staining_immunostain_clone[key] for key in substance_keys if key in DataConverter.staining_immunostain_clone), None)

    product_code = None
    if len(product_codes) > 0:
        if len(product_codes) > 1:
            log_whole_slide_warning_once(f"Whole-slide staining step with the marker {marker_name} has {len(product_codes)} RRIDs; the first is used", context, indent)
        product_code = SPHNCode(sphn_schema=sphn_schema, has_coding_system_and_version=ANTIBODY_PRODUCT_CODING_SYSTEM,
                                has_identifier=product_codes[0][1], has_name=product_codes[0][2])

    antibody = SDPIAntibody(
        sphn_schema = sphn_schema,
        has_target = SPHNProtein(sphn_schema=sphn_schema, has_code=SPHNCode(
            sphn_schema=sphn_schema, has_coding_system_and_version=PROTEIN_CODING_SYSTEM, has_identifier=protein[1], has_name=protein[0])),
        has_product_code = product_code,
        has_vendor_name = step.manufacturer_name,
        has_identifier = step.brand_name,
        has_clone = clone
    )
    logger.debug(" "*(indent+0) + f"Whole-slide staining step: SDPI Antibody against {protein[0]} (UniProtKB {protein[1]})"
                 f" from the marker {marker_name}")
    return antibody


#
# Edwin 2026-12-22
#
def _is_snomed_code_or_descendant(code: tuple[str, str, str|None]|None, ancestor: str, context: Context) -> bool:
    if code is None or code[0] != "SNOMED":
        return False
    if code[1] == ancestor:
        return True
    return context.snomed_ct is not None and context.snomed_ct.is_descendant_of(code[1], ancestor, include_self=True)


#
# Edwin 2026-12-22
#
def _parse_datetime(value: str|None, dicom_timezone: tzinfo, context: Context, indent: int) -> datetime|None:
    if value is None:
        return None
    result = complete_dicom_datetime(value, dicom_timezone, context.logger, indent=indent)
    if result is None:
        log_whole_slide_warning_once(f"Whole-slide specimen DateTime of processing '{value}' is not a valid DICOM datetime", context, indent)
    return result


#
# Edwin 2026-12-22
#
def get_or_add_concept(concept_list: list, concept, excluded: list|None=None):
    """
    Returns the concept of the list with the same content (__eq__), or adds the concept to the list and returns it.
    So a sample with an identifier, or a processing step, that is on several slides of the patient (e.g. the block of two
    sections) is written once, with one id. Not used for the Stainings: two stainings of the same kind on different
    slides without samples have the same content, but are different steps.
    The concepts in excluded (compared by identity) are never returned: a specimen and its parent with the same
    identifier and content are two samples.
    """
    for existing in concept_list:
        if existing == concept and not any(existing is other for other in excluded or []):
            return existing
    concept_list.append(concept)
    return concept


# A specimen of the preparation steps: (Specimen Identifier, n). n counts the later sampling steps that take a specimen
#   from a parent with the same identifier: the specimen on the slide has n = 0, such a parent n = 1 (and so on).
SpecimenNode = tuple[str|None, int]


#
# Edwin 2026-12-22
#
def get_specimen_nodes(steps: list[SpecimenStep]) -> list[SpecimenNode]:
    """
    Returns the specimen (SpecimenNode) of each step. Usually it is (Specimen Identifier, 0). When a sampling step gives
        its own Specimen Identifier as the Parent Specimen Identifier (e.g. a smear and its vial with the same name),
        the steps before it belong to the parent (n + 1), the sampling step and the steps after it to the child.
    """
    nodes: list[SpecimenNode] = []
    for index, step in enumerate(steps):
        later = sum(1 for other in steps[index+1:] if other.is_sampling_from_itself() and other.specimen_identifier == step.specimen_identifier)
        nodes.append((step.specimen_identifier, later))
    return nodes


#
# Edwin 2026-12-22
#
def _get_node_name(node: SpecimenNode) -> str:
    name = f"'{node[0]}'" if node[0] is not None else "without a Specimen Identifier"
    return name + (f" (parent {node[1]})" if node[1] > 0 else "")


#
# Edwin 2026-12-22
#
def get_slide_specimen_type(description_item: Dataset, steps: list[SpecimenStep], section_steps: list[SpecimenStep],
                            context: Context, indent: int=0) -> tuple[int, str|None]:
    """
    Returns the rule (1 to 5) for the specimen on the slide and its material type code (SNOMED CT) or None:
        1. a step names a liquid-based technique (726444000 or a descendant, also as a concept name): 430346005 |Liquid
           based cytologic material|, whatever the Specimen Type says (a warning when it says something else)
        2. the sampling method of the specimen is 448895004 |Sampling for smear| or a descendant: 258433009 |Smear specimen|
        3. the Specimen Type Code Sequence (0040,059A) is cytologic material, a smear, a fluid or blood (or a descendant):
           this code
        4. EDTA as fixative, without an embedding medium, a Specimen Type or a sampling method: no code
        5. everything else: no code; the specimen is an SDPI TissueSection
    Rules 1 to 4 give an SPHN Sample. Texts (e.g. "Papanicolaou smear") are not used.
    steps are all the steps of the Specimen Description item, section_steps the steps of the specimen on the slide.
    """
    specimen_type = _get_first_code(description_item.get("SpecimenTypeCodeSequence", None))

    if any(_is_snomed_code_or_descendant(code, LIQUID_BASED_TECHNIQUE_CODE, context) for step in steps for code in step.code_list):
        if specimen_type is not None and specimen_type[:2] != ("SNOMED", LIQUID_BASED_MATERIAL_CODE):
            log_whole_slide_warning_once(f"Whole-slide specimen with a liquid-based preparation technique has the Specimen Type"
                                         f" '{specimen_type}': the material type is {LIQUID_BASED_MATERIAL_CODE} |Liquid based"
                                         " cytologic material|", context, indent)
        return (1, LIQUID_BASED_MATERIAL_CODE)

    if any(_is_snomed_code_or_descendant(step.sampling_method, SMEAR_SAMPLING_CODE, context) for step in section_steps):
        return (2, SMEAR_SPECIMEN_CODE)

    if specimen_type is not None and any(_is_snomed_code_or_descendant(specimen_type, code, context) for code in CYTOLOGY_SPECIMEN_TYPE_CODES):
        return (3, specimen_type[1])

    has_edta = any(code[:2] == ("SNOMED", EDTA_CODE) for step in steps for code in step.fixative_code_list)
    has_embedding = any(len(step.embedding_medium_code_list) > 0 for step in steps)
    has_sampling_method = any(step.sampling_method is not None for step in steps)
    if has_edta and not has_embedding and specimen_type is None and not has_sampling_method:
        return (4, None)

    return (5, None)


#
# Edwin 2026-12-22
#
def get_collection_method_code(step: SpecimenStep, context: Context, indent: int=0) -> str|None:
    """
    Returns the SNOMED CT collection method of a collection step, for the sample retrieval, or None (with a warning):
        the content item Specimen collection (17636008), else the Sampling method of the step. Only 118292001 |Removal|
        or a descendant (e.g. Excision, Biopsy, Aspiration) is used; the code value counts, not the meaning.
    """
    method = step.collection_method if step.collection_method is not None else step.sampling_method
    if method is None:
        log_whole_slide_warning_once("Whole-slide specimen collection step without a collection method: the sample retrieval has no code", context, indent)
        return None
    if _is_snomed_code_or_descendant(method, REMOVAL_CODE, context):
        return method[1]
    log_whole_slide_warning_once(f"Whole-slide specimen collection method '{method}' is not 118292001 |Removal| or a descendant"
                                 " (checked with the SNOMED CT terminology): the sample retrieval has no code", context, indent)
    return None


#
# Edwin 2026-12-31
#
def create_specimen_description_concepts(description_item: Dataset, dicom_timezone: tzinfo, context: Context, indent: int=0) -> SPHNSample|None:
    """
    Creates the concepts of one item of the Specimen Description Sequence (0040,0560) and adds them to the patient level
        lists of the data_store (the samples with an identifier and the retrieval and sampling steps without duplicates):
        - the sample on the slide (SDPI TissueSection, or SPHN Sample for a cytology slide, see get_slide_specimen_type)
          and its parent samples, with an SPHN SampleProcessing per sampling step (only when a collection step has a
          DateTime of processing, or with data_store.fallback_sample_collection_datetime when it is set; the fallback
          is only the has_collection_datetime of the samples, never the start of a step)
        - the sample retrieval: an SPHN SampleProcessing without input per collection step, with the collected sample as
          output (only with the samples)
        - an SDPI Staining per staining step, except a step whose only substance is SCT 262001002 |None used| (an
          unstained slide: an info message)
        Each step has the steps that made its input as predecessors.
    Returns the sample on the slide, or None when the samples are not created.
    """
    assert isinstance(description_item, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger
    data_store = context.data_store
    sphn_schema = data_store.sphn_schema
    subject = data_store.sphn_subject_pseudo_identifier
    source_system = data_store.sphn_source_system

    section_identifier = _get_text(description_item.get("SpecimenIdentifier", None))

    # The steps, by specimen (a step without a Specimen Identifier is a step of the specimen on the slide)
    steps = [parse_specimen_step(step_item) for step_item in description_item.get("SpecimenPreparationSequence", None) or []]

    # Without a Specimen Identifier in the description item: the one identifier that all steps name (else no guess)
    if section_identifier is None:
        step_identifiers = sorted({step.specimen_identifier for step in steps if step.specimen_identifier is not None})
        if len(step_identifiers) == 1:
            section_identifier = step_identifiers[0]
            log_whole_slide_warning_once(f"Whole-slide specimen without a Specimen Identifier (0040,0551): all its preparation steps"
                                         f" name '{section_identifier}', which is used for the specimen on the slide", context, indent)
        elif len(step_identifiers) > 1:
            log_whole_slide_warning_once("Whole-slide specimen without a Specimen Identifier (0040,0551): its preparation steps name"
                                         f" different specimens {step_identifiers}; the specimen on the slide is not identified",
                                         context, indent)

    section_node: SpecimenNode = (section_identifier, 0)
    section_name = _get_node_name(section_node)

    # Content items without a Value Type, and steps from which no value could be read
    if any(step.number_of_items_without_value_type > 0 for step in steps):
        log_whole_slide_warning_once(f"Whole-slide specimen {section_name} has preparation step content items without a Value Type"
                                     " (0040,A040): the value that is present is used (Concept Code Sequence, else Text Value)",
                                     context, indent)
    for number, step in enumerate(steps, start=1):
        if step.number_of_values == 0:
            log_whole_slide_warning_once(f"Whole-slide specimen {section_name}: no value could be read from preparation step {number};"
                                         " the step is ignored", context, indent)

    for step in steps:
        if step.specimen_identifier is None:
            step.specimen_identifier = section_identifier
    nodes = get_specimen_nodes(steps)

    # The parents: the sampling steps link a specimen to its parent specimen
    parent_of: dict[SpecimenNode, tuple[SpecimenNode, SpecimenStep]] = {}
    for step, node in zip(steps, nodes, strict=True):
        if step.parent_specimen_identifier is not None and node not in parent_of:
            parent_node = (step.parent_specimen_identifier, node[1] + 1) if step.is_sampling_from_itself() else (step.parent_specimen_identifier, 0)
            parent_of[node] = (parent_node, step)

    # The chain from the specimen on the slide up to the first specimen (no cycles)
    chain: list[SpecimenNode] = [section_node]
    while chain[-1] in parent_of and parent_of[chain[-1]][0] not in chain:
        chain.append(parent_of[chain[-1]][0])

    # The kind of specimen on the slide (also logged when the samples are not created)
    rule, material_type = get_slide_specimen_type(description_item, steps,
                                                  [step for step, node in zip(steps, nodes, strict=True) if node == section_node], context, indent)
    logger.debug(" "*(indent+0) + f"Whole-slide specimen {section_name}: cytology rule {rule}, "
                 + ("an SDPI TissueSection" if rule == 5 else f"an SPHN Sample with the material type '{material_type}'"
                    if material_type is not None else "an SPHN Sample without a material type"))

    # The collection DateTime: the earliest DateTime of processing of a collection step
    collection_steps = [(step, node) for step, node in zip(steps, nodes, strict=True) if step.is_collection_step()]
    collection_datetimes = [dt for dt in (_parse_datetime(step.processing_datetime, dicom_timezone, context, indent)
                                          for step, node in collection_steps) if dt is not None]
    collection_datetime = min(collection_datetimes) if len(collection_datetimes) > 0 else None

    # Without a date in the file: the optional fallback of the configuration (only for has_collection_datetime of the samples)
    if collection_datetime is None and data_store.fallback_sample_collection_datetime is not None:
        collection_datetime = data_store.fallback_sample_collection_datetime
        log_whole_slide_warning_once(f"Whole-slide specimen {section_name} has no DateTime of processing of its collection step:"
                                     f" the samples get the fallback sample collection DateTime '{collection_datetime.isoformat()}'"
                                     " of the configuration", context, indent)

    samples: dict[SpecimenNode, SPHNSample] = {}
    # The steps that made a sample: its sample retrievals and its sampling step (the predecessors of the next step)
    producers: dict[SpecimenNode, list[SPHNSampleProcessing]] = {}
    number_of_retrievals = 0
    number_of_samplings = 0

    if collection_datetime is None:
        log_whole_slide_warning_once(f"Whole-slide specimen {section_name} has no DateTime of processing of its collection step:"
                                     " the sample on the slide, its parent samples and the sample retrieval are not created"
                                     " (sphn:hasCollectionDateTime is required; see fallback_sample_collection_date in the configuration)",
                                     context, indent)
    else:
        # The fixation type: from the fixative of the specimen or of its nearest parent
        fixation_types: dict[SpecimenNode, str|None] = {}
        for chain_node in reversed(chain):
            fixation_type = None
            for step, node in zip(steps, nodes, strict=True):
                if node != chain_node:
                    continue
                for fixative in step.fixative_code_list:
                    fixation_type = SPECIMEN_FIXATIVE_2_FIXATION_TYPE.get(get_staining_code_key(fixative))
                    if fixation_type is None:
                        log_whole_slide_warning_once(f"Whole-slide specimen fixative '{fixative}' has no SPHN fixation type; not stored", context, indent)
            parent_node = parent_of[chain_node][0] if chain_node in parent_of else None
            fixation_types[chain_node] = fixation_type if fixation_type is not None else fixation_types.get(parent_node)

        # The samples, from the first specimen down to the one on the slide
        for chain_node in reversed(chain):
            specimen_identifier = chain_node[0]
            common = {
                "sphn_schema": sphn_schema,
                "has_collection_datetime": collection_datetime,
                "has_identifier_list": [specimen_identifier] if specimen_identifier is not None else None,
                "has_fixation_type": fixation_types.get(chain_node),
                "has_subject_pseudo_identifier": subject,
                "has_source_system_list": [source_system],
            }
            if chain_node == section_node:
                if rule == 5:
                    sample = SDPITissueSection(**common)
                else:
                    sample = SPHNSample(**common, has_material_type_code_list=[SPHNCode(sphn_schema=sphn_schema,
                        has_coding_system_and_version="SNOMED", has_identifier=material_type)] if material_type is not None else None)
            else:
                container_codes = [code for step, node in zip(steps, nodes, strict=True) if node == chain_node for code in step.container_code_list]
                if any(_is_snomed_code_or_descendant(code, TISSUE_CASSETTE_CODE, context) for code in container_codes):
                    sample = SDPITissueBlock(**common)
                else:
                    # The type of the parent is stated in the sampling step of its child
                    child_steps = [step for child, (parent, step) in parent_of.items() if parent == chain_node]
                    parent_type = child_steps[0].parent_specimen_type if len(child_steps) > 0 else None
                    material_type_code_list = None
                    if parent_type is not None and _is_snomed_code_or_descendant(parent_type, SPECIMEN_CODE, context):
                        material_type_code_list = [SPHNCode(sphn_schema=sphn_schema, has_coding_system_and_version="SNOMED", has_identifier=parent_type[1])]
                    elif parent_type is not None:
                        log_whole_slide_warning_once(f"Whole-slide parent specimen type '{parent_type}' is not a SNOMED CT specimen"
                                                     " (checked with the SNOMED CT terminology); not stored", context, indent)
                    sample = SPHNSample(**common, has_material_type_code_list=material_type_code_list)
            if specimen_identifier is not None:
                samples[chain_node] = get_or_add_concept(data_store.sphn_sample_list, sample, excluded=list(samples.values()))
            else:
                data_store.sphn_sample_list.append(sample)
                samples[chain_node] = sample

        # The sample retrieval: a SampleProcessing without input per collection step, the collected sample as output
        for step, node in collection_steps:
            if node not in samples:
                log_whole_slide_warning_once(f"Whole-slide specimen collection step of the specimen {_get_node_name(node)} is not in"
                                             f" the chain of the specimen {section_name}: no sample retrieval", context, indent)
                continue
            method = get_collection_method_code(step, context, indent)
            retrieval = SPHNSampleProcessing(
                sphn_schema = sphn_schema,
                has_code = SPHNCode(sphn_schema=sphn_schema, has_coding_system_and_version="SNOMED", has_identifier=method) if method is not None else None,
                has_start_datetime = _parse_datetime(step.processing_datetime, dicom_timezone, context, indent),
                has_output_list = [samples[node]],
                has_subject_pseudo_identifier_list = [subject],
                has_source_system_list = [source_system]
            )
            retrieval = get_or_add_concept(data_store.sphn_sample_processing_list, retrieval)
            if not any(retrieval is other for other in producers.get(node, [])):
                producers.setdefault(node, []).append(retrieval)
            number_of_retrievals += 1

        # A SampleProcessing per sampling step: input the parent, output the child, after the steps that made the parent
        for chain_node in reversed(chain[:-1]):
            parent_node, step = parent_of[chain_node]
            sampling_method = step.sampling_method
            sampling = SPHNSampleProcessing(
                sphn_schema = sphn_schema,
                has_code = SPHNCode(sphn_schema=sphn_schema, has_coding_system_and_version="SNOMED", has_identifier=sampling_method[1])
                    if sampling_method is not None and sampling_method[0] == "SNOMED" else None,
                has_start_datetime = _parse_datetime(step.processing_datetime, dicom_timezone, context, indent),
                has_input_list = [samples[parent_node]],
                has_output_list = [samples[chain_node]],
                has_predecessor_list = producers.get(parent_node),
                has_subject_pseudo_identifier_list = [subject],
                has_source_system_list = [source_system]
            )
            producers.setdefault(chain_node, []).append(get_or_add_concept(data_store.sphn_sample_processing_list, sampling))
            number_of_samplings += 1

        logger.debug(" "*(indent+0) + f"Whole-slide specimen {section_name}: {len(samples)} sample(s), {number_of_retrievals}"
                     f" sample retrieval(s), {number_of_samplings} sampling step(s)")

    # A Staining per staining step
    for step, node in zip(steps, nodes, strict=True):
        if step.processing_type != PROCESSING_TYPE_STAINING:
            continue
        # An unstained slide: the only substance is "None used" (step 11)
        if len(step.substance_text_list) == 0 and len(step.substance_code_list) > 0 \
           and all(get_staining_code_key(code) == NONE_USED_SUBSTANCE for code in step.substance_code_list):
            logger.info(" "*(indent+0) + f"Whole-slide specimen {section_name}: the staining step uses no substance"
                        " (SCT 262001002 |None used|), the slide is not stained: no SDPI Staining")
            continue
        method = get_staining_method_code(step, context, indent)
        stained_sample = samples.get(node)
        # One SDPI Antibody per product and patient: an equal one of an earlier step or slide is reused
        antibody = get_staining_antibody(step, context, indent)
        if antibody is not None:
            antibody = get_or_add_concept(data_store.sdpi_antibody_list, antibody)
        staining = SDPIStaining(
            sphn_schema = sphn_schema,
            has_code = SPHNCode(sphn_schema=sphn_schema, has_coding_system_and_version="SNOMED", has_identifier=method) if method is not None else None,
            has_start_datetime = _parse_datetime(step.processing_datetime, dicom_timezone, context, indent),
            has_input_list = [stained_sample] if stained_sample is not None else None,
            has_predecessor_list = producers.get(node),
            has_antibody_list = [antibody] if antibody is not None else None,
            has_subject_pseudo_identifier_list = [subject],
            has_source_system_list = [source_system]
        )
        data_store.sphn_sample_processing_list.append(staining)
        logger.debug(" "*(indent+0) + f"Whole-slide specimen {section_name}: SDPI Staining with code '{method}'"
                     + (" and an SDPI Antibody" if antibody is not None else ""))

    return samples.get(section_node)


#
# Edwin 2026-12-22
#
def set_whole_slide_specimen_metadata(context: Context, indent: int=0) -> None:
    """
    Creates the SDPI HistologySlide of the series from the kept Specimen Module (collect_whole_slide_specimen), with the
        samples on the slide (tissue sections or cytology samples), parent samples, sample retrievals, sampling steps
        and stainings of its specimens, and sets it as sdpi:hasSlide of
        the SDPI WholeSlideImagingSeries. The slide is always created for a whole-slide series with the SDPI schema.
    A slide that an earlier series of the patient already showed (the same get_specimen_module_key, with at least one
        identifier or barcode) is reused with its samples and steps: it is written once. A slide without any identifier
        cannot be recognized, so each such series gets its own slide.
    Call it after the last instance of the series.
    """
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    data_store = context.data_store
    series = data_store.sphn_imaging_series

    if not isinstance(series, SDPIWholeSlideImagingSeries):
        return

    sphn_schema = data_store.sphn_schema
    specimen_ds = data_store.whole_slide_specimen_ds if data_store.whole_slide_specimen_ds is not None else Dataset()

    # The same slide in an earlier series of the patient (e.g. another scan of the slide)
    key = data_store.whole_slide_specimen_key
    is_known_key = key is not None and (key[0] is not None or key[1] is not None or any(key[2]))
    if is_known_key and key in data_store.sdpi_histology_slide_dict:
        series.has_slide = data_store.sdpi_histology_slide_dict[key]
        context.logger.debug(" "*(indent+0) + f"The SDPI HistologySlide '{key[0]}' of an earlier series is used")
        return
    dicom_timezone = get_dicom_timezone(specimen_ds, context.local_timezone, context.logger, indent=indent) \
        if context.local_timezone is not None else None

    # The samples on the slide (and their parents and steps)
    section_list: list[SPHNSample] = []
    description_sequence = specimen_ds.get("SpecimenDescriptionSequence", None) or Sequence()
    for description_item in description_sequence:
        if dicom_timezone is None:
            log_whole_slide_warning_once("Whole-slide specimens not read: no local timezone is configured", context, indent)
            break
        section = create_specimen_description_concepts(description_item, dicom_timezone, context, indent=indent)
        if section is not None and section not in section_list:
            section_list.append(section)

    # The slide
    container_identifier = _get_text(specimen_ds.get("ContainerIdentifier", None))
    type_codes = get_allowed_whole_slide_codes(specimen_ds.get("ContainerTypeCodeSequence", None), "Container Type",
                                               frozenset({("SNOMED", SLIDE_TYPE_CODE)}), True, context, indent)

    slide = SDPIHistologySlide(
        sphn_schema = sphn_schema,
        has_identifier_list = [container_identifier] if container_identifier is not None else None,
        has_type_code = type_codes[0] if len(type_codes) > 0 else None,
        has_barcode = _get_text(specimen_ds.get("BarcodeValue", None)),
        has_description = _get_text(specimen_ds.get("ContainerDescription", None)),
        has_sample_list = section_list if len(section_list) > 0 else None,
        has_subject_pseudo_identifier = data_store.sphn_subject_pseudo_identifier,
        has_source_system_list = [data_store.sphn_source_system]
    )
    data_store.sdpi_histology_slide_list.append(slide)
    if is_known_key:
        data_store.sdpi_histology_slide_dict[key] = slide
    series.has_slide = slide

    context.logger.debug(" "*(indent+0) + f"Added the SDPI HistologySlide '{container_identifier}' with {len(section_list)}"
                         " sample(s) on the slide to the SDPI WholeSlideImagingSeries")
