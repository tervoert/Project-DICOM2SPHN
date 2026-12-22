"""
dicom_whole_slide_imaging_reader.py:
    Part of the example dicom2sphn package.
    It reads the DICOM VL Whole Slide Microscopy Image instances (see docs/Whole-Slide-Imaging.md):
        - selects the instances of a series to convert, from the image type and the pyramid level
          (configuration section [whole_slide_imaging])
        - reads the Total Pixel Matrix into the image dimensions of the SPHN ImagingFrame (one per instance)
        - checks the Imaged Volume against the Total Pixel Matrix x Pixel Spacing (a warning, not stored)
        - collects the Focus Method and the Extended Depth of Field of the instances, and sets them on the
          SDPI WholeSlideImagingSeries after the last instance
"""
import pydicom
from pydicom import Dataset

from .context import Context
from .sdpi_concepts.sdpi_extended_depth_of_field import SDPIExtendedDepthOfField
from .sdpi_concepts.sdpi_whole_slide_imaging_series import SDPIWholeSlideImagingSeries
from .sphn_concepts.sphn_code import SPHNCode
from .sphn_concepts.sphn_quantity import SPHNQuantity
from .sphn_concepts.sphn_unit import SPHNUnit
from .tools import is_valid_string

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


# -----------------------------------------------------------------------------------------------------------------
# Selection of the instances of a series
# -----------------------------------------------------------------------------------------------------------------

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
        - the Focus Method and the Extended Depth of Field are collected for the series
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
# Series level
# -----------------------------------------------------------------------------------------------------------------

#
# Edwin 2026-12-22
#
def set_whole_slide_imaging_series_metadata(context: Context, indent: int=0) -> None:
    """
    Sets the Focus Method code and the Extended Depth of Field on the SDPI WholeSlideImagingSeries, from the values of
        its instances (collected by get_whole_slide_imaging_metadata_from_dicom). Call it after the last instance.
    When the instances do not agree, the value is not set and a warning is logged.
    For a general SPHN ImagingSeries (no SDPI schema) nothing is set.
    """
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger
    data_store = context.data_store
    series = data_store.sphn_imaging_series

    if not isinstance(series, SDPIWholeSlideImagingSeries):
        if len(data_store.whole_slide_focus_method_list) > 0 or len(data_store.whole_slide_extended_depth_of_field_list) > 0:
            logger.debug(" "*(indent+0) + "Whole-slide Focus Method and Extended Depth of Field not stored: no SDPI schema")
        return

    sphn_schema = data_store.sphn_schema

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
def _get_non_negative_float(value) -> float|None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number >= 0.0 else None
