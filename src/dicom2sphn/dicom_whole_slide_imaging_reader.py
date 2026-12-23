"""
dicom_whole_slide_imaging_reader.py:
    Part of the example dicom2sphn package.
    It reads the DICOM VL Whole Slide Microscopy Image instances (see docs/Whole-Slide-Imaging.md):
        - selects the instances of a series to convert, from the image type and the pyramid level
          (configuration section [whole_slide_imaging])
        - reads the Total Pixel Matrix into the image dimensions of the SPHN ImagingFrame (one per instance)
        - checks the Imaged Volume against the Total Pixel Matrix x Pixel Spacing (a warning, not stored)
        - collects the Focus Method, the Extended Depth of Field and the optical paths of the instances, and sets them
          on the SDPI WholeSlideImagingSeries after the last instance
"""
import pydicom
import requests
from pydicom import Dataset

from .context import Context
from .data_converter import DataConverter
from .dicom_code_sequence_tags_reader import (
    get_code_meaning_from_dicom,
    get_code_value_from_dicom,
    get_coding_scheme_designator_from_dicom,
)
from .sdpi_concepts.sdpi_extended_depth_of_field import SDPIExtendedDepthOfField
from .sdpi_concepts.sdpi_illuminator import SDPIIlluminator
from .sdpi_concepts.sdpi_optical_filter import SDPIOpticalFilter
from .sdpi_concepts.sdpi_optical_lens import SDPIOpticalLens
from .sdpi_concepts.sdpi_optical_path import SDPIOpticalPath
from .sdpi_concepts.sdpi_whole_slide_imaging_series import SDPIWholeSlideImagingSeries
from .sphn_concepts.sphn_code import SPHNCode
from .sphn_concepts.sphn_quantity import SPHNQuantity
from .sphn_concepts.sphn_unit import SPHNUnit
from .sphn_schema_graph import SDPI, SPHN
from .tools import get_lookup_coding_scheme_designator, is_valid_string

# The SOP Class of the whole-slide images
WSI_SOP_CLASS_UID = pydicom.uid.VLWholeSlideMicroscopyImageStorage

# The values of Image Type value 3 that can be selected with include_image_types.
# VOLUME, THUMBNAIL, LABEL and OVERVIEW are defined by DICOM (C.8.12.4.1.1);
# LOCALIZER, REGIONLOCALIZER and MACRO are not standard, but are written by some scanners.
WSI_ALLOWED_IMAGE_TYPES = ("VOLUME", "THUMBNAIL", "LABEL", "OVERVIEW", "LOCALIZER", "REGIONLOCALIZER", "MACRO")
WSI_DEFAULT_INCLUDE_IMAGE_TYPES = ("VOLUME",)

# The pyramid levels of the VOLUME images: only the base level (full resolution), or all levels
WSI_ALLOWED_VOLUME_PYRAMID_LEVELS = ("base", "all")
WSI_DEFAULT_VOLUME_PYRAMID_LEVELS = "base"

# The relative difference between the Imaged Volume and Total Pixel Matrix x Pixel Spacing that is accepted
WSI_IMAGED_VOLUME_TOLERANCE = 0.05

# The DICOM attributes requested with the QIDO-RS instance search of a whole-slide series (includefield)
WSI_QIDO_INCLUDE_FIELDS = (
    "00080016",     # SOP Class UID
    "00080018",     # SOP Instance UID
    "00080008",     # Image Type
    "00080019",     # Pyramid UID
    "00280008",     # Number of Frames
    "00480006",     # Total Pixel Matrix Columns
    "00480007",     # Total Pixel Matrix Rows
    "00480303",     # Total Pixel Matrix Focal Planes
    "00480105",     # Optical Path Sequence
    "00209161",     # Concatenation UID
    "00209162",     # In-concatenation Number
)

# DICOM Focus Method (0048,0011) to the SNOMED CT codes allowed by the SDPI schema
WSI_FOCUS_METHOD_CODES = {
    "AUTO": "570101010000100",      # SNOMED CT | Automated technique |
    "MANUAL": "362943005",          # SNOMED CT | Manual method |
}

# The filter type DCM 111609 |No filter|: a filter group with only this type gives no SDPI OpticalFilter
WSI_NO_FILTER_CODE = ("DCM", "111609")

# The largest plausible Objective Lens Numerical Aperture. The aperture cannot exceed the refractive index of the immersion
# medium: about 1.52 for immersion oil, up to about 1.7 for special objectives with high-index media (Edwin 2026-12-22)
WSI_NUMERICAL_APERTURE_MAXIMUM = 1.7

# The SPHN UCUM units (coding system, SPHN identifier, UCUM code) of the optical path quantities
WSI_UNIT_NANOMETER = ("UCUM", "nm", "nm")
WSI_UNIT_DIMENSIONLESS = ("UCUM", "cblnbcbr", "{#}")


# -----------------------------------------------------------------------------------------------------------------
# Selection of the instances of a series
# -----------------------------------------------------------------------------------------------------------------

#
# Edwin 2026-12-22
#
def search_whole_slide_instances(dw_client, study_instance_uid: str, series_instance_uid: str, context: Context, indent: int=0) -> list[Dataset]:
    """
    Returns the instances of a whole-slide series from a QIDO-RS instance search with WSI_QIDO_INCLUDE_FIELDS.
    Orthanc answers HTTP 400 ("Bad file format") when it cannot read the Optical Path Sequence of an instance (seen for
        a SamanTree slide). Then the search is repeated without the Optical Path Sequence, with a warning: the pyramids
        are then found without the Optical Path Identifiers (the channels of a fluorescence slide can be merged). The
        optical paths of the series still come from the metadata (WADO-RS) of the converted instances.
    """
    assert isinstance(context, Context)

    try:
        response_json = dw_client.search_for_instances(study_instance_uid=study_instance_uid, series_instance_uid=series_instance_uid,
                                                       fields=list(WSI_QIDO_INCLUDE_FIELDS), get_remaining=False)
    except requests.exceptions.HTTPError as error:
        context.logger.warning(" "*(indent+0) + f"The DICOMweb server could not search the whole-slide instances of series '{series_instance_uid}'"
                               f" with the Optical Path Sequence ('{error}'); searched again without it: the pyramid levels are found"
                               " without the Optical Path Identifiers")
        fields = [field for field in WSI_QIDO_INCLUDE_FIELDS if field != "00480105"]
        response_json = dw_client.search_for_instances(study_instance_uid=study_instance_uid, series_instance_uid=series_instance_uid,
                                                       fields=fields, get_remaining=False)
    return [Dataset.from_json(item_json) for item_json in response_json]


#
# Edwin 2026-12-22
#
def is_whole_slide_instance(dataset: Dataset) -> bool:
    """
    Returns True if the SOP Class UID of the dataset (e.g. an item of a QIDO-RS response) is VL Whole Slide Microscopy Image Storage.
    """
    assert isinstance(dataset, Dataset)
    return str(dataset.get("SOPClassUID", "")).strip() == WSI_SOP_CLASS_UID


#
# Edwin 2026-12-22
#
def get_whole_slide_image_type_value_3(dataset: Dataset) -> str|None:
    """
    Returns Image Type (0008,0008) value 3 in upper case (e.g. 'VOLUME', 'LABEL'), or None if it is missing or empty.
    """
    assert isinstance(dataset, Dataset)

    image_type = dataset.get("ImageType", None)
    if image_type is None:
        return None
    values = list(image_type) if isinstance(image_type, (list, tuple, pydicom.multival.MultiValue)) else [image_type]
    if len(values) < 3 or not is_valid_string(values[2]):
        return None
    return str(values[2]).strip().upper()


#
# Edwin 2026-12-22
#
def get_total_pixel_matrix(dataset: Dataset) -> tuple[int|None, int|None, int|None]:
    """
    Returns the Total Pixel Matrix Columns (0048,0006), Rows (0048,0007) and Focal Planes (0048,0303),
        each None if missing or not a positive integer.
    """
    assert isinstance(dataset, Dataset)
    return (
        _get_positive_int(dataset.get("TotalPixelMatrixColumns", None)),
        _get_positive_int(dataset.get("TotalPixelMatrixRows", None)),
        _get_positive_int(dataset.get("TotalPixelMatrixFocalPlanes", None)),
    )


#
# Edwin 2026-12-22
#
def get_pyramid_key(dataset: Dataset) -> tuple:
    """
    Returns the key of the pyramid of a VOLUME instance: the Pyramid UID (0008,0019) if present,
        else the sorted Optical Path Identifiers (0048,0106) and the Total Pixel Matrix Focal Planes.
    The Pyramid UID is rarely present (docs/SDPI-Implementation-Brief.md).
    """
    assert isinstance(dataset, Dataset)

    pyramid_uid = dataset.get("PyramidUID", None)
    if is_valid_string(pyramid_uid):
        return ("PyramidUID", str(pyramid_uid).strip())

    optical_path_identifiers = []
    for item in dataset.get("OpticalPathSequence", None) or []:
        identifier = item.get("OpticalPathIdentifier", None)
        if is_valid_string(identifier):
            optical_path_identifiers.append(str(identifier).strip())

    focal_planes = get_total_pixel_matrix(dataset)[2]

    return ("OpticalPaths", tuple(sorted(optical_path_identifiers)), focal_planes)


#
# Edwin 2026-12-22
#
def get_first_concatenation_parts(instance_ds_list: list[Dataset]) -> dict[str, str]:
    """
    Returns for each Concatenation UID (0020,9161) of the whole-slide instances the SOP Instance UID of the part with the
        lowest In-concatenation Number (0020,9162). A concatenation is one image split into several instances; it gives
        one SPHN ImagingFrame.
    """
    assert isinstance(instance_ds_list, list)

    first_parts: dict[str, tuple[int, str]] = {}
    for dataset in instance_ds_list:
        if not is_whole_slide_instance(dataset):
            continue
        concatenation_uid = dataset.get("ConcatenationUID", None)
        if not is_valid_string(concatenation_uid):
            continue
        number = _get_positive_int(dataset.get("InConcatenationNumber", None)) or 0
        key = str(concatenation_uid).strip()
        sop_instance_uid = str(dataset.get("SOPInstanceUID", "")).strip()
        if key not in first_parts or (number, sop_instance_uid) < first_parts[key]:
            first_parts[key] = (number, sop_instance_uid)
    return {key: value[1] for key, value in first_parts.items()}


#
# Edwin 2026-12-22
#
def select_whole_slide_instances(instance_ds_list: list[Dataset], context: Context, indent: int=0) -> list[Dataset]:
    """
    Returns the instances of a series to convert, in their original order. The instances that are not whole-slide
        instances are returned unchanged. For the whole-slide instances (see docs/Whole-Slide-Imaging.md):
        - an instance that appears more than once (same SOP Instance UID) is kept once
        - a concatenation (one image split into several instances with the same Concatenation UID (0020,9161)) is kept
          once: the part with the lowest In-concatenation Number (0020,9162)
        - Image Type value 3 missing or not one of WSI_ALLOWED_IMAGE_TYPES: skipped, with a warning
        - Image Type value 3 not in context.wsi_include_image_types: skipped
        - VOLUME with volume_pyramid_levels "base": per pyramid (get_pyramid_key) only the level with the largest
          Total Pixel Matrix (Columns x Rows) is kept. Instances without a Total Pixel Matrix are skipped with a
          warning, unless no instance of the pyramid has one: then all are kept, with a warning.
    The skipped instances are counted in data_store.skipped_whole_slide_image_type_dict and as skipped instances.
    Parameters:
        - instance_ds_list: The items of the QIDO-RS instance search of the series, with WSI_QIDO_INCLUDE_FIELDS
        - context: The Context object that holds the data_store, logger and the [whole_slide_imaging] settings
        - indent: The indentation level for logging (default is 0)
    """
    assert isinstance(instance_ds_list, list)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger
    data_store = context.data_store

    include_image_types = [value.upper() for value in context.wsi_include_image_types]
    base_level_only = context.wsi_volume_pyramid_levels == "base"

    def skip(dataset: Dataset, reason: str, message: str|None=None, warning: bool=False) -> None:
        data_store.add_skipped_whole_slide_image_type_to_dict(reason)
        data_store.increment_dicom_instances_skipped_counter()
        if message is not None:
            text = " "*(indent+0) + f"Whole-slide instance '{dataset.get('SOPInstanceUID', '')}' skipped: {message}"
            if warning:
                logger.warning(text)
            else:
                logger.debug(text)

    # Step 1: keep the instances that are not whole-slide instances; filter the whole-slide instances by image type
    selected: list[tuple[int, Dataset]] = []
    volume_candidates: list[tuple[int, Dataset]] = []
    seen_sop_instance_uids: set[str] = set()
    first_concatenation_parts = get_first_concatenation_parts(instance_ds_list)

    for position, dataset in enumerate(instance_ds_list):

        if not is_whole_slide_instance(dataset):
            selected.append((position, dataset))
            continue

        sop_instance_uid = str(dataset.get("SOPInstanceUID", "")).strip()
        if sop_instance_uid in seen_sop_instance_uids:
            logger.warning(" "*(indent+0) + f"Whole-slide instance '{sop_instance_uid}' is listed more than once by the DICOMweb server; it is converted once")
            continue
        seen_sop_instance_uids.add(sop_instance_uid)

        concatenation_uid = dataset.get("ConcatenationUID", None)
        if is_valid_string(concatenation_uid) and first_concatenation_parts.get(str(concatenation_uid).strip()) != sop_instance_uid:
            skip(dataset, "(other part of a concatenation)")
            continue

        image_type = get_whole_slide_image_type_value_3(dataset)

        if image_type is None:
            skip(dataset, "(Image Type value 3 missing)", "Image Type value 3 is missing", warning=True)
            continue

        if image_type not in WSI_ALLOWED_IMAGE_TYPES:
            skip(dataset, f"{image_type} (unknown)", f"Image Type value 3 '{image_type}' is unknown", warning=True)
            continue

        if image_type not in include_image_types:
            skip(dataset, image_type, f"Image Type '{image_type}' is not in include_image_types")
            continue

        if image_type == "VOLUME" and base_level_only:
            volume_candidates.append((position, dataset))
        else:
            selected.append((position, dataset))

    # Step 2: the base level of each pyramid
    pyramids: dict[tuple, list[tuple[int, Dataset]]] = {}
    for position, dataset in volume_candidates:
        pyramids.setdefault(get_pyramid_key(dataset), []).append((position, dataset))

    for pyramid_key, members in pyramids.items():

        sizes = []
        for _, dataset in members:
            columns, rows, _ = get_total_pixel_matrix(dataset)
            sizes.append(columns * rows if columns is not None and rows is not None else None)

        known_sizes = [size for size in sizes if size is not None]

        if len(known_sizes) == 0:
            logger.warning(" "*(indent+0) + f"No Total Pixel Matrix in the VOLUME instances of pyramid {pyramid_key}:" +
                           f" the base level is unknown, all {len(members)} level(s) are converted")
            selected.extend(members)
            continue

        largest = max(known_sizes)

        for (position, dataset), size in zip(members, sizes, strict=True):
            if size is None:
                skip(dataset, "VOLUME (no Total Pixel Matrix)", "VOLUME instance without a Total Pixel Matrix", warning=True)
            elif size == largest:
                selected.append((position, dataset))
            else:
                skip(dataset, "VOLUME (not the base level)")

    selected.sort(key=lambda item: item[0])

    logger.debug(" "*(indent+0) + f"Whole-slide instance selection: {len(selected)} of {len(instance_ds_list)} instance(s) selected" +
                 f" (include_image_types: {include_image_types}, volume_pyramid_levels: '{context.wsi_volume_pyramid_levels}')")

    return [dataset for _, dataset in selected]


# -----------------------------------------------------------------------------------------------------------------
# Metadata of a whole-slide instance
# -----------------------------------------------------------------------------------------------------------------

#
# Edwin 2026-12-22
#
def get_whole_slide_imaging_metadata_from_dicom(instance_ds: Dataset, context: Context, indent: int=0) -> None:
    """
    Reads the whole-slide metadata of an instance into the data_store. Call it after get_instance_metadata_from_dicom():
        - the image dimensions come from the Total Pixel Matrix, not from the tile Rows and Columns: the instance level
          rows, columns and number of slices are replaced (one SPHN ImagingFrame per instance)
        - the Imaged Volume is checked against Total Pixel Matrix x Pixel Spacing (a warning once per series)
        - the Focus Method, the Extended Depth of Field and the optical paths are collected for the series
    Parameters:
        - instance_ds: The entire DICOM header of the instance
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """
    assert isinstance(instance_ds, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger
    data_store = context.data_store

    #
    # Image dimensions: the Total Pixel Matrix
    #

    columns, rows, focal_planes = get_total_pixel_matrix(instance_ds)

    if columns is not None and rows is not None:
        data_store.instance_level_columns = columns
        data_store.instance_level_rows = rows
        logger.debug(" "*(indent+0) + f"Whole-slide Total Pixel Matrix Columns: '{columns}', Rows: '{rows}'")
    elif data_store.whole_slide_number_of_tiles is None or data_store.whole_slide_number_of_tiles <= 1:
        # One frame: the Rows and Columns are the whole image
        logger.debug(" "*(indent+0) + "Whole-slide instance without a Total Pixel Matrix and with one frame: the Rows and Columns are used")
    else:
        # The Rows and Columns are the size of one tile, not of the image
        data_store.instance_level_columns = None
        data_store.instance_level_rows = None
        logger.warning(" "*(indent+0) + "Whole-slide instance without a Total Pixel Matrix: the number of rows and columns is not known")

    data_store.instance_level_number_of_slices = focal_planes
    data_store.instance_level_stack_number_of_slices_per_frame = None

    #
    # Imaged Volume check
    #

    check_imaged_volume(instance_ds, columns, rows, context, indent=indent)

    #
    # Focus Method (0048,0011)
    #

    focus_method = instance_ds.get("FocusMethod", None)
    if is_valid_string(focus_method):
        data_store.whole_slide_focus_method_list.append(str(focus_method).strip().upper())

    #
    # Extended Depth of Field (0048,0012), Number of Focal Planes (0048,0013), Distance Between Focal Planes (0048,0014)
    #

    extended_depth_of_field = instance_ds.get("ExtendedDepthOfField", None)
    if is_valid_string(extended_depth_of_field) and str(extended_depth_of_field).strip().upper() == "YES":
        number_of_focal_planes = _get_positive_int(instance_ds.get("NumberOfFocalPlanes", None))
        distance_between_focal_planes = _get_non_negative_float(instance_ds.get("DistanceBetweenFocalPlanes", None))
        data_store.whole_slide_extended_depth_of_field_list.append((number_of_focal_planes, distance_between_focal_planes))
        logger.debug(" "*(indent+0) + f"Whole-slide Extended Depth of Field: YES, Number of Focal Planes: '{number_of_focal_planes}'," +
                     f" Distance Between Focal Planes: '{distance_between_focal_planes}' um")
    else:
        data_store.whole_slide_extended_depth_of_field_no_count += 1

    #
    # Optical Path Sequence (0048,0105): the SDPI OpticalPaths (with the SDPI schema only)
    #

    collect_whole_slide_optical_paths(instance_ds, context, indent=indent)


#
# Edwin 2026-12-22
#
def check_imaged_volume(instance_ds: Dataset, columns: int|None, rows: int|None, context: Context, indent: int=0) -> bool|None:
    """
    Checks the Imaged Volume Width (0048,0001) and Height (0048,0002), in mm, against Total Pixel Matrix x Pixel Spacing.
    The Imaged Volume is not stored. Many scanners write it wrongly (docs/SDPI-Implementation-Brief.md), so a difference of
        more than WSI_IMAGED_VOLUME_TOLERANCE gives one warning per series.
    Returns True if it matches, False if not, None if it cannot be checked.
    """
    assert isinstance(instance_ds, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger
    data_store = context.data_store

    width = _get_non_negative_float(instance_ds.get("ImagedVolumeWidth", None))
    height = _get_non_negative_float(instance_ds.get("ImagedVolumeHeight", None))
    pixel_spacing = get_whole_slide_pixel_spacing(instance_ds)

    if columns is None or rows is None or width is None or height is None or pixel_spacing is None:
        return None

    row_spacing, column_spacing = pixel_spacing
    if row_spacing <= 0.0 or column_spacing <= 0.0 or width <= 0.0 or height <= 0.0:
        return None

    computed_width = columns * column_spacing
    computed_height = rows * row_spacing

    width_difference = abs(computed_width - width) / width
    height_difference = abs(computed_height - height) / height

    if width_difference <= WSI_IMAGED_VOLUME_TOLERANCE and height_difference <= WSI_IMAGED_VOLUME_TOLERANCE:
        return True

    message = " "*(indent+0) + "Whole-slide Imaged Volume Width x Height" + \
        f" '{width:.4g} x {height:.4g}' mm differs from Total Pixel Matrix x Pixel Spacing" + \
        f" '{computed_width:.4g} x {computed_height:.4g}' mm by more than {WSI_IMAGED_VOLUME_TOLERANCE:.0%}" + \
        f" in series '{data_store.series_instance_uid}' (the Imaged Volume is not stored)"

    if not data_store.whole_slide_imaged_volume_warning_logged:
        logger.warning(message)
        data_store.whole_slide_imaged_volume_warning_logged = True
    else:
        logger.debug(message)

    return False


#
# Edwin 2026-12-22
#
def get_whole_slide_pixel_spacing(instance_ds: Dataset) -> tuple[float, float]|None:
    """
    Returns the Pixel Spacing (0028,0030) of a whole-slide instance, (row spacing, column spacing) in mm:
        from the Pixel Measures Sequence of the Shared Functional Groups, else at the top level. None if not found.
    """
    assert isinstance(instance_ds, Dataset)

    candidates = []
    shared = instance_ds.get("SharedFunctionalGroupsSequence", None)
    if shared:
        pixel_measures = shared[0].get("PixelMeasuresSequence", None)
        if pixel_measures:
            candidates.append(pixel_measures[0].get("PixelSpacing", None))
    candidates.append(instance_ds.get("PixelSpacing", None))

    for value in candidates:
        if value is None:
            continue
        try:
            if len(value) == 2:
                return (float(value[0]), float(value[1]))
        except (TypeError, ValueError):
            continue
    return None


# -----------------------------------------------------------------------------------------------------------------
# Optical paths (Optical Path Sequence (0048,0105))
# -----------------------------------------------------------------------------------------------------------------

#
# Edwin 2026-12-22
#
def log_whole_slide_warning_once(message: str, context: Context, indent: int=0) -> None:
    """
    Logs the message as a warning the first time in the series, and as a debug message after that
        (data_store.whole_slide_logged_message_set). Many instances of a series repeat the same optical path.
    """
    assert is_valid_string(message)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    data_store = context.data_store
    if message in data_store.whole_slide_logged_message_set:
        context.logger.debug(" "*(indent+0) + message)
    else:
        data_store.whole_slide_logged_message_set.add(message)
        context.logger.warning(" "*(indent+0) + message)


#
# Edwin 2026-12-22
#
def convert_whole_slide_code_item(code_item: Dataset, source_name: str, context: Context, indent: int=0) -> tuple[str, str, str|None]|None:
    """
    Returns (coding system, identifier, code meaning) of a DICOM code item, or None with a warning:
        - SNOMED CT ("SCT"): ("SNOMED", code value)
        - SNOMED-RT ("SRT", "SNM3"): converted to SNOMED CT with DataConverter.snomed_rt_to_snomed_ct_dict
        - DCM: ("DCM", code value)
        - other coding schemes, or a SNOMED-RT code without a SNOMED CT code: None
    The code meaning is only used in the log; the code is matched on the code value, never on the meaning.
    """
    assert isinstance(code_item, Dataset)
    assert is_valid_string(source_name)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    coding_scheme_designator = get_coding_scheme_designator_from_dicom(code_item, context, indent=indent+2)
    code_value = get_code_value_from_dicom(code_item, context, indent=indent+2)
    code_meaning = get_code_meaning_from_dicom(code_item, context, indent=indent+2)

    if coding_scheme_designator is None or code_value is None:
        log_whole_slide_warning_once(f"Whole-slide {source_name} item has no coding scheme designator or code value; not stored", context, indent)
        return None

    lookup_coding_scheme_designator = get_lookup_coding_scheme_designator(coding_scheme_designator)

    if lookup_coding_scheme_designator == "SCT":
        return ("SNOMED", code_value, code_meaning)
    if lookup_coding_scheme_designator == "SRT":
        snomed_ct_code_value = DataConverter.snomed_rt_to_snomed_ct_dict.get(code_value, None)
        if snomed_ct_code_value is None:
            log_whole_slide_warning_once(f"Whole-slide {source_name} SNOMED-RT code"
                                         f" '{(coding_scheme_designator, code_value, code_meaning)}' has no known SNOMED CT code; not stored", context, indent)
            return None
        return ("SNOMED", snomed_ct_code_value, code_meaning)
    if lookup_coding_scheme_designator == "DCM":
        return ("DCM", code_value, code_meaning)

    log_whole_slide_warning_once(f"Whole-slide {source_name} code '{(coding_scheme_designator, code_value, code_meaning)}'"
                                 " is not a SNOMED CT or DCM code; not stored", context, indent)
    return None


#
# Edwin 2026-12-22
#
def get_allowed_whole_slide_codes(code_item_list, source_name: str, allowed: frozenset[tuple[str, str]], allow_descendants: bool,
                                  context: Context, indent: int=0) -> list[SPHNCode]:
    """
    Returns the codes of a DICOM code sequence that the SDPI schema allows, as SPHN Codes (no duplicates, in DICOM order).
    The others are left out with a warning (once per series).
        - allowed: the (coding system, identifier) pairs of the schema restriction (SPHNSchemaGraph.get_allowed_terminology_codes)
        - allow_descendants: True when the schema allows the SNOMED CT descendants of the allowed codes (no "no subclasses
          allowed" scope note). The descendants are checked with the SNOMED CT terminology (context.snomed_ct); without
          it only the allowed codes themselves are accepted.
    """
    assert is_valid_string(source_name)
    assert isinstance(allowed, frozenset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    sphn_schema = context.data_store.sphn_schema
    snomed_ct = context.snomed_ct

    codes: list[SPHNCode] = []
    for code_item in code_item_list or []:
        converted = convert_whole_slide_code_item(code_item, source_name, context, indent)
        if converted is None:
            continue
        coding_system, identifier, code_meaning = converted

        is_allowed = (coding_system, identifier) in allowed
        if not is_allowed and allow_descendants and coding_system == "SNOMED":
            if snomed_ct is not None:
                is_allowed = any(snomed_ct.is_descendant_of(identifier, ancestor, include_self=True)
                                 for (system, ancestor) in allowed if system == "SNOMED")
            else:
                log_whole_slide_warning_once(f"Whole-slide {source_name} code '{(coding_system, identifier, code_meaning)}'"
                                             " cannot be checked without the SNOMED CT terminology; not stored", context, indent)
                continue

        if not is_allowed:
            log_whole_slide_warning_once(f"Whole-slide {source_name} code '{(coding_system, identifier, code_meaning)}'"
                                         f" is not allowed by the SDPI schema (allowed: {sorted(allowed)}" +
                                         (" and their SNOMED CT descendants" if allow_descendants else "") + "); not stored", context, indent)
            continue

        code = SPHNCode(sphn_schema=sphn_schema, has_coding_system_and_version=coding_system, has_identifier=identifier)
        if code not in codes:
            codes.append(code)

    return codes


#
# Edwin 2026-12-22
#
def get_whole_slide_illuminator_from_dicom(optical_path_item: Dataset, context: Context, indent: int=0) -> SDPIIlluminator|None:
    """
    Returns the SDPI Illuminator of an Optical Path Sequence item, or None if the item describes none:
        - has type code: Illuminator Type Code Sequence (0048,0100)
        - has color code: Illumination Color Code Sequence (0048,0108)
        - has wavelength: Illumination Wave Length (0022,0055) in nm; 0 means no value (written by many scanners)
    """
    assert isinstance(optical_path_item, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    sphn_schema = context.data_store.sphn_schema

    type_codes = get_allowed_whole_slide_codes(
        optical_path_item.get("IlluminatorTypeCodeSequence", None), "Illuminator Type",
        sphn_schema.get_allowed_terminology_codes(SDPI.Illuminator, SPHN.hasTypeCode), True, context, indent)
    if len(type_codes) > 1:
        log_whole_slide_warning_once(f"Whole-slide Illuminator Type has {len(type_codes)} codes; only the first is stored", context, indent)

    color_codes = get_allowed_whole_slide_codes(
        optical_path_item.get("IlluminationColorCodeSequence", None), "Illumination Color",
        sphn_schema.get_allowed_terminology_codes(SDPI.Illuminator, SDPI.hasColorCode), True, context, indent)

    wavelength = _get_positive_float(optical_path_item.get("IlluminationWaveLength", None))

    if len(type_codes) == 0 and len(color_codes) == 0 and wavelength is None:
        return None

    return SDPIIlluminator(
        sphn_schema = sphn_schema,
        has_type_code = type_codes[0] if len(type_codes) > 0 else None,
        has_color_code_list = color_codes if len(color_codes) > 0 else None,
        has_wavelength = _create_quantity(wavelength, WSI_UNIT_NANOMETER, context) if wavelength is not None else None
    )


#
# Edwin 2026-12-22
#
def get_whole_slide_optical_lenses_from_dicom(optical_path_item: Dataset, context: Context, indent: int=0) -> list[SDPIOpticalLens]:
    """
    Returns the SDPI OpticalLenses of an Optical Path Sequence item (an empty list if it describes none):
        - has type code: Lenses Code Sequence (0022,0019), only the codes of the schema (no subclasses allowed)
        - has optical magnification: Objective Lens Power (0048,0112), unit {#}
        - has numerical aperture: Objective Lens Numerical Aperture (0048,0113), unit {#}. A value above
          WSI_NUMERICAL_APERTURE_MAXIMUM is not plausible (e.g. '075' for 0.75): it is not stored, with a warning.
    DICOM gives the objective power and aperture per optical path, not per lens. With one lens code (or none) they
        describe that lens; with more lens codes each code gives a lens, and the power and aperture a lens of their own.
    """
    assert isinstance(optical_path_item, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    sphn_schema = context.data_store.sphn_schema

    type_codes = get_allowed_whole_slide_codes(
        optical_path_item.get("LensesCodeSequence", None), "Lenses",
        sphn_schema.get_allowed_terminology_codes(SDPI.OpticalLens, SPHN.hasTypeCode), False, context, indent)

    magnification = _get_positive_float(optical_path_item.get("ObjectiveLensPower", None))

    numerical_aperture = _get_positive_float(optical_path_item.get("ObjectiveLensNumericalAperture", None))
    if numerical_aperture is not None and numerical_aperture > WSI_NUMERICAL_APERTURE_MAXIMUM:
        log_whole_slide_warning_once(f"Whole-slide Objective Lens Numerical Aperture '{numerical_aperture}' is above"
                                     f" {WSI_NUMERICAL_APERTURE_MAXIMUM} and not plausible; not stored", context, indent)
        numerical_aperture = None

    objective = None
    if magnification is not None or numerical_aperture is not None:
        objective = {
            "has_optical_magnification": _create_quantity(magnification, WSI_UNIT_DIMENSIONLESS, context) if magnification is not None else None,
            "has_numerical_aperture": _create_quantity(numerical_aperture, WSI_UNIT_DIMENSIONLESS, context) if numerical_aperture is not None else None,
        }

    if len(type_codes) <= 1:
        if len(type_codes) == 0 and objective is None:
            return []
        return [SDPIOpticalLens(sphn_schema=sphn_schema, has_type_code=type_codes[0] if len(type_codes) == 1 else None, **(objective or {}))]

    lenses = [SDPIOpticalLens(sphn_schema=sphn_schema, has_type_code=code) for code in type_codes]
    if objective is not None:
        lenses.append(SDPIOpticalLens(sphn_schema=sphn_schema, **objective))
    return lenses


#
# Edwin 2026-12-22
#
def get_whole_slide_optical_filter_from_dicom(optical_path_item: Dataset, location: str, illumination_wavelength: float|None,
                                              context: Context, indent: int=0) -> SDPIOpticalFilter|None:
    """
    Returns the SDPI OpticalFilter of the light path or the image path group of an Optical Path Sequence item, or None:
        - location 'LightPath': Light Path Filter Type Stack Code Sequence (0022,0017),
          Light Path Filter Pass-Through Wavelength (0022,0001), Light Path Filter Pass Band (0022,0002)
        - location 'ImagePath': Image Path Filter Type Stack Code Sequence (0022,0018),
          Image Path Filter Pass-Through Wavelength (0022,0003), Image Path Filter Pass Band (0022,0004)
    The pass-through wavelength is the central wavelength; the two values of the pass band are cut-on and cut-off (nm).
    A group with only the type DCM 111609 |No filter| gives no filter. The filter type is not stored (has type is left
        out, see sdpi_optical_filter.py); another type code gives a filter with a warning that the type is not stored.
    """
    assert isinstance(optical_path_item, Dataset)
    assert location in ("LightPath", "ImagePath")
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    prefix = "LightPath" if location == "LightPath" else "ImagePath"
    group_name = "Light Path" if location == "LightPath" else "Image Path"

    type_codes = []
    for code_item in optical_path_item.get(f"{prefix}FilterTypeStackCodeSequence", None) or []:
        converted = convert_whole_slide_code_item(code_item, f"{group_name} Filter Type", context, indent)
        if converted is not None:
            type_codes.append(converted)

    central = _get_positive_float(optical_path_item.get(f"{prefix}FilterPassThroughWavelength", None))

    cut_on, cut_off = None, None
    pass_band = optical_path_item.get(f"{prefix}FilterPassBand", None)
    if pass_band is not None:
        values = list(pass_band) if isinstance(pass_band, (list, tuple, pydicom.multival.MultiValue)) else [pass_band]
        if len(values) == 2:
            cut_on, cut_off = _get_positive_float(values[0]), _get_positive_float(values[1])
        elif len(values) > 0:
            log_whole_slide_warning_once(f"Whole-slide {group_name} Filter Pass Band has {len(values)} values instead of 2; not stored", context, indent)

    has_wavelengths = central is not None or cut_on is not None or cut_off is not None
    other_types = [code for code in type_codes if (code[0], code[1]) != WSI_NO_FILTER_CODE]

    if not has_wavelengths and len(other_types) == 0:
        # No filter group, or only "No filter"
        return None

    if len(other_types) > 0:
        log_whole_slide_warning_once(f"Whole-slide {group_name} Filter Type {[(c[0], c[1], c[2]) for c in other_types]}"
                                     " is not stored: the SPHN value set of the Optical Filter type is missing from the SPHN schema", context, indent)
    elif len(type_codes) > 0:
        log_whole_slide_warning_once(f"Whole-slide {group_name} Filter Type is 'No filter', but filter wavelengths are given;"
                                     " the filter is stored", context, indent)

    if location == "LightPath" and central is not None and illumination_wavelength is not None and central > illumination_wavelength:
        log_whole_slide_warning_once(f"Whole-slide Light Path Filter Pass-Through Wavelength '{central}' nm is longer than the"
                                     f" Illumination Wave Length '{illumination_wavelength}' nm: it is probably an emission filter"
                                     " of the image path; stored as the file says (Light Path)", context, indent)

    sphn_schema = context.data_store.sphn_schema
    return SDPIOpticalFilter(
        sphn_schema = sphn_schema,
        has_optical_path_location = location,
        has_central_wavelength = _create_quantity(central, WSI_UNIT_NANOMETER, context) if central is not None else None,
        has_cut_on_wavelength = _create_quantity(cut_on, WSI_UNIT_NANOMETER, context) if cut_on is not None else None,
        has_cut_off_wavelength = _create_quantity(cut_off, WSI_UNIT_NANOMETER, context) if cut_off is not None else None
    )


#
# Edwin 2026-12-22
#
def get_whole_slide_optical_path_from_dicom(optical_path_item: Dataset, context: Context, indent: int=0) -> SDPIOpticalPath|None:
    """
    Returns the SDPI OpticalPath of an Optical Path Sequence (0048,0105) item, or None if the item describes nothing:
        - has description: Optical Path Description (0048,0107)
        - has illumination type code: Illumination Type Code Sequence (0022,0016), only the DCM codes of the schema
        - has illuminator, has optical lens, has optical filter: see the functions above
    The Optical Path Identifier (0048,0106) is not stored. Needs the SDPI schema.
    """
    assert isinstance(optical_path_item, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    sphn_schema = context.data_store.sphn_schema

    description = optical_path_item.get("OpticalPathDescription", None)
    description = str(description).strip() if description is not None and str(description).strip() != "" else None

    illumination_type_codes = get_allowed_whole_slide_codes(
        optical_path_item.get("IlluminationTypeCodeSequence", None), "Illumination Type",
        sphn_schema.get_allowed_terminology_codes(SDPI.OpticalPath, SDPI.hasIlluminationTypeCode), False, context, indent)

    illuminator = get_whole_slide_illuminator_from_dicom(optical_path_item, context, indent)
    lenses = get_whole_slide_optical_lenses_from_dicom(optical_path_item, context, indent)

    illumination_wavelength = _get_positive_float(optical_path_item.get("IlluminationWaveLength", None))
    filters = [optical_filter for optical_filter in (
        get_whole_slide_optical_filter_from_dicom(optical_path_item, location, illumination_wavelength, context, indent)
        for location in ("LightPath", "ImagePath")) if optical_filter is not None]

    if description is None and len(illumination_type_codes) == 0 and illuminator is None and len(lenses) == 0 and len(filters) == 0:
        return None

    return SDPIOpticalPath(
        sphn_schema = sphn_schema,
        has_description = description,
        has_illumination_type_code_list = illumination_type_codes if len(illumination_type_codes) > 0 else None,
        has_illuminator = illuminator,
        has_optical_lens_list = lenses if len(lenses) > 0 else None,
        has_optical_filter_list = filters if len(filters) > 0 else None
    )


#
# Edwin 2026-12-22
#
def collect_whole_slide_optical_paths(instance_ds: Dataset, context: Context, indent: int=0) -> None:
    """
    Adds the SDPI OpticalPaths of the Optical Path Sequence (0048,0105) of an instance to
        data_store.whole_slide_optical_path_list, without duplicates (compared by content). Only with the SDPI schema.
    """
    assert isinstance(instance_ds, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    data_store = context.data_store

    if not isinstance(data_store.sphn_imaging_series, SDPIWholeSlideImagingSeries):
        return

    for optical_path_item in instance_ds.get("OpticalPathSequence", None) or []:
        optical_path = get_whole_slide_optical_path_from_dicom(optical_path_item, context, indent)
        if optical_path is None:
            continue
        if optical_path not in data_store.whole_slide_optical_path_list:
            data_store.whole_slide_optical_path_list.append(optical_path)
            context.logger.debug(" "*(indent+0) + f"Added whole-slide optical path '{optical_path.has_description}'" +
                                 f" (number {len(data_store.whole_slide_optical_path_list)} of the series)")


# -----------------------------------------------------------------------------------------------------------------
# Series level
# -----------------------------------------------------------------------------------------------------------------

#
# Edwin 2026-12-22
#
def set_whole_slide_imaging_series_metadata(context: Context, indent: int=0) -> None:
    """
    Sets the optical paths, the Focus Method code and the Extended Depth of Field on the SDPI WholeSlideImagingSeries, from
        the values of its instances (collected by get_whole_slide_imaging_metadata_from_dicom). Call it after the last instance.
    The optical paths of all instances are set (without duplicates). For the Focus Method and the Extended Depth of Field,
        when the instances do not agree, the value is not set and a warning is logged.
    For a general SPHN ImagingSeries (no SDPI schema) nothing is set.
    """
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger
    data_store = context.data_store
    series = data_store.sphn_imaging_series

    if not isinstance(series, SDPIWholeSlideImagingSeries):
        if len(data_store.whole_slide_focus_method_list) > 0 or len(data_store.whole_slide_extended_depth_of_field_list) > 0:
            logger.debug(" "*(indent+0) + "Whole-slide Focus Method, Extended Depth of Field and optical paths not stored: no SDPI schema")
        return

    sphn_schema = data_store.sphn_schema

    #
    # Optical paths: all different optical paths of the instances (e.g. one per channel)
    #

    if len(data_store.whole_slide_optical_path_list) > 0:
        series.has_optical_path_list = list(data_store.whole_slide_optical_path_list)
        logger.debug(" "*(indent+0) + f"Added {len(series.has_optical_path_list)} SDPI OpticalPath(s) to the SDPI WholeSlideImagingSeries")

    #
    # Focus Method
    #

    focus_methods = set(data_store.whole_slide_focus_method_list)

    if len(focus_methods) == 1:
        focus_method = next(iter(focus_methods))
        snomed_code = WSI_FOCUS_METHOD_CODES.get(focus_method)
        if snomed_code is not None:
            series.has_focus_method_code = SPHNCode(
                sphn_schema = sphn_schema,
                has_coding_system_and_version = "SNOMED",
                has_identifier = snomed_code
            )
            logger.debug(" "*(indent+0) + f"Whole-slide Focus Method '{focus_method}': SNOMED CT '{snomed_code}'")
        else:
            logger.warning(" "*(indent+0) + f"Whole-slide Focus Method '{focus_method}' is unknown (allowed: AUTO, MANUAL); not stored")
    elif len(focus_methods) > 1:
        logger.warning(" "*(indent+0) + f"The whole-slide instances of series '{data_store.series_instance_uid}'" +
                       f" have different Focus Methods {sorted(focus_methods)}; not stored")

    #
    # Extended Depth of Field
    #

    edof_values = set(data_store.whole_slide_extended_depth_of_field_list)

    if len(edof_values) == 0:
        return

    if len(edof_values) > 1 or data_store.whole_slide_extended_depth_of_field_no_count > 0:
        logger.warning(" "*(indent+0) + f"The whole-slide instances of series '{data_store.series_instance_uid}'" +
                       " do not agree on the Extended Depth of Field; not stored")
        return

    number_of_focal_planes, distance_between_focal_planes = next(iter(edof_values))

    series.has_extended_depth_of_field = SDPIExtendedDepthOfField(
        sphn_schema = sphn_schema,
        has_number_of_focal_planes = _create_quantity(number_of_focal_planes, ("UCUM", "cblnbcbr", "{#}"), context)
            if number_of_focal_planes is not None else None,
        has_focal_plane_spacing = _create_quantity(distance_between_focal_planes, ("UCUM", "um", "um"), context)
            if distance_between_focal_planes is not None else None
    )
    logger.debug(" "*(indent+0) + "Added the SDPI ExtendedDepthOfField to the SDPI WholeSlideImagingSeries")


# -----------------------------------------------------------------------------------------------------------------
# Helpers
# -----------------------------------------------------------------------------------------------------------------

#
# Edwin 2026-12-22
#
def _create_quantity(value: int|float, unit_code: tuple[str, str, str], context: Context) -> SPHNQuantity:
    sphn_schema = context.data_store.sphn_schema
    return SPHNQuantity(
        sphn_schema = sphn_schema,
        has_value = value,
        has_unit = SPHNUnit(
            sphn_schema = sphn_schema,
            has_code = SPHNCode(
                sphn_schema = sphn_schema,
                has_coding_system_and_version = unit_code[0],
                has_identifier = unit_code[1],
                has_name = unit_code[2]
            )
        )
    )


#
# Edwin 2026-12-22
#
def _get_positive_int(value) -> int|None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = int(str(value).strip()) if not isinstance(value, int) else value
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


#
# Edwin 2026-12-22
#
def _get_positive_float(value) -> float|None:
    number = _get_non_negative_float(value)
    return number if number is not None and number > 0.0 else None


#
# Edwin 2026-12-22
#
def _get_non_negative_float(value) -> float|None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number >= 0.0 else None
