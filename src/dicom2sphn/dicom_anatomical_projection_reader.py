"""
dicom_anatomical_projection_reader.py:
    Part of the example dicom2sphn package.
    It contains the functions for reading the DICOM metadata for the SPHN AnatomicalProjection of a frame: the Image Orientation,
    the Patient Orientation, the View Code Sequence, the View Position and the positioner angles, and for deriving the
    projection codes from them. See docs/Anatomical-Projection.md.
"""

from collections.abc import Mapping

import numpy as np
import pydicom
from pydicom import Dataset
from pydicom.sequence import Sequence

from .context import Context
from .data_converter import DataConverter
from .dicom_body_position_reader import (
    convert_patient_equipment_relationship_code_sequence_to_codes,
    convert_patient_gantry_relationship_code_sequence_to_codes,
    get_patient_equipment_relationship_code_sequence_from_dicom,
    get_patient_gantry_relationship_code_sequence_from_dicom,
    get_patient_position_from_dicom,
)
from .dicom_code_sequence_tags_reader import (
    get_code_meaning_from_dicom,
    get_code_value_from_dicom,
    get_coding_scheme_designator_from_dicom,
)
from .sphn_concepts.sphn_anatomical_projection import SPHNAnatomicalProjection
from .sphn_concepts.sphn_code import SPHNCode
from .tools import (
    get_lookup_coding_scheme_designator,
    is_valid_string,
)
from .value_selection import select_first_available_value

type CodeTuple = tuple[str, str, str]  # (coding scheme designator, code value, description) as used in the DataConverter dictionaries
type ImageOrientation = tuple[tuple[float, float, float], tuple[float, float, float]]  # ((row_x, row_y, row_z), (column_x, column_y, column_z))

# The maximum angle (in degrees) between an image plane and the closest primary imaging plane (axial, coronal or sagittal)
# for which the primary imaging plane code is used for the SPHN AnatomicalProjection: more oblique image planes get the code for oblique
IMAGING_PLANE_MAXIMUM_OBLIQUE_ANGLE_DEGREES: float = 30.0

# The tolerance (in degrees) around 0, 90 and 180 degrees of the C-arm PositionerPrimaryAngle for the frontal and lateral projections,
# and around 0 degrees of the PositionerSecondaryAngle for no cranial or caudal angulation
POSITIONER_ANGLE_TOLERANCE_DEGREES: float = 5.0

# The directions of the DICOM PatientOrientation (0020,0020) letters in the DICOM LPS patient coordinate system
PATIENT_ORIENTATION_LETTER_DIRECTIONS: dict[str, tuple[float, float, float]] = {
    "L": ( 1.0,  0.0,  0.0),    # Left
    "R": (-1.0,  0.0,  0.0),    # Right
    "P": ( 0.0,  1.0,  0.0),    # Posterior
    "A": ( 0.0, -1.0,  0.0),    # Anterior
    "H": ( 0.0,  0.0,  1.0),    # Head
    "F": ( 0.0,  0.0, -1.0),    # Foot
}


# -----------------------------------------------------------------------------------------------------------------
# Create SPHN objects from DICOM data, and derive the projection codes
# -----------------------------------------------------------------------------------------------------------------


#
# Edwin 2026-12-10
#
def create_sphn_anatomical_projection_for_frame(frame_number: int, context: Context, indent: int=0) -> SPHNAnatomicalProjection|None:
    """
    Returns a new SPHN AnatomicalProjection for the current frame, or None if no projection could be determined,
        created from the values in the data_store, in the following order of preference for the code:
        1) ViewCodeSequence (instance level)
        2) ViewPosition (instance level)
        3) The C-arm projection derived from the PositionerPrimaryAngle (with a cranial/caudal modifier from the PositionerSecondaryAngle):
           PerFrame, with Shared frame and instance level (including the DYNAMIC angle increments) as fallbacks
        4) The imaging plane (axial, coronal, sagittal or oblique) derived from the ImageOrientationPatient:
           PerFrame, with Shared frame and instance level as fallbacks
        5) The projection axis (frontal, lateral, axial or oblique) derived from the PatientOrientation:
           PerFrame (PatientOrientationInFrameSequence), with Shared frame and instance level as fallbacks
    The modifier codes (ViewModifierCodeSequence) are only added when the code is taken from the ViewCodeSequence or ViewPosition,
        as they describe the same view.
    For a column positioner (Positioner Type COLUMN, RF) a cranial or caudal modifier derived from the column angulation
        is added to the ViewCodeSequence or ViewPosition code (PerFrame, with Shared frame and instance level as fallbacks),
        unless the ViewModifierCodeSequence already contains a cranial or caudal modifier.
    Parameters:
        - frame_number: The frame number (1-based index)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert isinstance(frame_number, int) and frame_number>0
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger
    data_store = context.data_store
    sphn_schema = data_store.sphn_schema

    #
    # Select the code
    #

    code = None
    modifier_code_list = None

    # 1) ViewCodeSequence
    if data_store.instance_level_view_code is not None:
        code = data_store.instance_level_view_code
        modifier_code_list = data_store.instance_level_view_modifier_code_list
        logger.debug(" "*(indent+0) + f"Using the ViewCodeSequence code: '{code}'")

    # 2) ViewPosition
    if code is None and data_store.instance_level_view_position_code is not None:
        code = data_store.instance_level_view_position_code
        modifier_code_list = data_store.instance_level_view_modifier_code_list
        logger.debug(" "*(indent+0) + f"Using the ViewPosition code: '{code}'")

    # Column angulation: a cranial or caudal modifier for the ViewCodeSequence or ViewPosition code
    # (not added when the ViewModifierCodeSequence already contains a cranial or caudal modifier)
    if code is not None and data_store.instance_level_column_angulation_applicable:

        column_angulation = select_first_available_value((
            ("PerFrame", data_store.perframe_frame_column_angulation),
            ("Shared frame", data_store.shared_frame_column_angulation),
            ("Instance level", data_store.instance_level_column_angulation)
        ), "column angulation (patient-based)", context, indent=indent)

        column_modifier_code = get_cranio_caudal_modifier_code_from_angle(column_angulation) if column_angulation is not None else None

        if column_modifier_code is not None:
            if modifier_code_list is not None and any(item in DataConverter.cranio_caudal_modifier_codes for item in modifier_code_list):
                logger.debug(" "*(indent+0) + f"Column angulation modifier: '{column_modifier_code}' not added:" +
                             " the ViewModifierCodeSequence already contains a cranial or caudal modifier")
            else:
                # A new list: the instance level modifier code list is used by all frames
                modifier_code_list = (list(modifier_code_list) if modifier_code_list is not None else []) + [column_modifier_code]
                logger.debug(" "*(indent+0) + f"Column angulation modifier added: '{column_modifier_code}'")

    # 3) C-arm positioner angles
    if code is None and data_store.instance_level_positioner_angles_applicable:

        primary_angle = select_first_available_value((
            ("PerFrame", data_store.perframe_frame_positioner_primary_angle),
            ("Shared frame", data_store.shared_frame_positioner_primary_angle),
            ("Instance level", get_positioner_angle_for_frame(
                data_store.instance_level_positioner_primary_angle,
                data_store.instance_level_positioner_primary_angle_increment_list,
                frame_number, "PositionerPrimaryAngle", context, indent=indent+2))
        ), "PositionerPrimaryAngle", context, indent=indent)

        secondary_angle = select_first_available_value((
            ("PerFrame", data_store.perframe_frame_positioner_secondary_angle),
            ("Shared frame", data_store.shared_frame_positioner_secondary_angle),
            ("Instance level", get_positioner_angle_for_frame(
                data_store.instance_level_positioner_secondary_angle,
                data_store.instance_level_positioner_secondary_angle_increment_list,
                frame_number, "PositionerSecondaryAngle", context, indent=indent+2))
        ), "PositionerSecondaryAngle", context, indent=indent)

        if primary_angle is not None:
            code, positioner_modifier_code = get_projection_codes_from_positioner_angles(primary_angle, secondary_angle, context, indent=indent+2)
            modifier_code_list = [positioner_modifier_code] if positioner_modifier_code is not None else None

    # 4) Imaging plane from the ImageOrientationPatient
    if code is None:

        image_orientation = select_first_available_value((
            ("PerFrame", data_store.perframe_frame_image_orientation),
            ("Shared frame", data_store.shared_frame_image_orientation),
            ("Instance level", data_store.instance_level_image_orientation)
        ), "ImageOrientationPatient", context, indent=indent)

        if image_orientation is not None:
            code = get_imaging_plane_code_from_image_orientation(image_orientation, context, indent=indent+2)

    # 5) Projection axis from the PatientOrientation
    if code is None:

        patient_orientation = select_first_available_value((
            ("PerFrame", data_store.perframe_frame_patient_orientation),
            ("Shared frame", data_store.shared_frame_patient_orientation),
            ("Instance level", data_store.instance_level_patient_orientation)
        ), "PatientOrientation", context, indent=indent)

        if patient_orientation is not None:
            code = get_projection_code_from_patient_orientation(patient_orientation, context, indent=indent+2)

    if code is None:
        return None

    #
    # Create the SPHN Codes and the SPHN AnatomicalProjection
    #

    def create_sphn_code(code_tuple: CodeTuple) -> SPHNCode:
        assert isinstance(code_tuple, tuple) and len(code_tuple) == 3 and all(is_valid_string(item) for item in code_tuple)
        return SPHNCode(
            sphn_schema=sphn_schema,
            has_coding_system_and_version=code_tuple[0],
            has_identifier=code_tuple[1],
            has_name=code_tuple[2]
        )

    sphn_anatomical_projection = SPHNAnatomicalProjection(
        sphn_schema=sphn_schema,
        has_code=create_sphn_code(code),
        has_modifier_code_list=[create_sphn_code(modifier_code) for modifier_code in modifier_code_list] \
            if modifier_code_list is not None and len(modifier_code_list) > 0 else None
    )

    return sphn_anatomical_projection


#
# Edwin 2026-12-10
#
def get_closest_patient_axis_of_image_plane(
        row_direction: tuple[float, float, float],
        column_direction: tuple[float, float, float]
    ) -> tuple[int, float]|None:
    """
    Returns a tuple with the index of the patient axis (0: x Left-Right, 1: y Anterior-Posterior, 2: z Head-Foot) closest to
        the normal of the image plane, and the angle in degrees between the normal and that axis (0 degrees: not oblique),
        or None if the row and column directions do not define a valid image plane (not (nearly) orthogonal unit vectors).
    The normal of the image plane is the cross product of the row and column directions (in the DICOM LPS patient coordinate system).
    Parameters:
        - row_direction: The direction of the rows (x, y, z)
        - column_direction: The direction of the columns (x, y, z)
    """

    # Check
    assert isinstance(row_direction, tuple) and len(row_direction) == 3
    assert isinstance(column_direction, tuple) and len(column_direction) == 3

    normal_np = np.cross(np.array(row_direction, dtype=float), np.array(column_direction, dtype=float))
    normal_length = float(np.linalg.norm(normal_np))

    if normal_length < 0.5:
        return None

    normal_np = normal_np / normal_length
    axis_index = int(np.argmax(np.abs(normal_np)))

    # Angle between the image plane normal and the closest patient axis
    angle_degrees = float(np.degrees(np.arccos(min(1.0, abs(float(normal_np[axis_index]))))))

    return (axis_index, angle_degrees)


#
# Edwin 2026-12-10
#
def get_imaging_plane_code_from_image_orientation(image_orientation: ImageOrientation, context: Context, indent: int=0) -> CodeTuple|None:
    """
    Returns the SNOMED-CT code of the primary imaging plane (axial, coronal or sagittal) closest to the image plane
        defined by the DICOM ImageOrientationPatient, or None if the orientation is not valid.
    If the image plane is too oblique (more than IMAGING_PLANE_MAXIMUM_OBLIQUE_ANGLE_DEGREES from the closest primary plane),
        the SNOMED-CT code for oblique is returned (DataConverter.imaging_plane_oblique_code).
    The normal of the image plane is the cross product of the row and column direction cosines:
        its largest absolute component (in the DICOM LPS patient coordinate system) indicates the closest primary plane:
        - x (Left-Right):           Sagittal
        - y (Anterior-Posterior):   Coronal
        - z (Superior-Inferior):    Axial
    Parameters:
        - image_orientation: The ImageOrientationPatient ((row_x, row_y, row_z), (column_x, column_y, column_z))
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert isinstance(image_orientation, tuple) and len(image_orientation) == 2
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    closest_axis = get_closest_patient_axis_of_image_plane(image_orientation[0], image_orientation[1])

    # The row and column direction cosines should be (nearly) orthogonal unit vectors
    if closest_axis is None:
        logger.warning(" "*(indent+0) + f"DICOM ImageOrientationPatient: '{image_orientation}' does not define a valid image plane")
        return None

    axis_index, angle_degrees = closest_axis

    plane_code = (
        DataConverter.imaging_plane_sagittal_code,
        DataConverter.imaging_plane_coronal_code,
        DataConverter.imaging_plane_axial_code
    )[axis_index]

    # Too oblique for a primary imaging plane: use the code for oblique
    # (a small tolerance avoids floating point rounding deciding the outcome exactly at the maximum angle)
    if angle_degrees > IMAGING_PLANE_MAXIMUM_OBLIQUE_ANGLE_DEGREES + 1e-6:
        logger.debug(" "*(indent+0) + f"Image plane is oblique: {angle_degrees:.1f} degrees from the closest primary plane '{plane_code}'" +
                     f" (maximum: {IMAGING_PLANE_MAXIMUM_OBLIQUE_ANGLE_DEGREES} degrees), using: '{DataConverter.imaging_plane_oblique_code}'")
        return DataConverter.imaging_plane_oblique_code

    logger.debug(" "*(indent+0) + f"Imaging plane derived from ImageOrientationPatient: '{plane_code}'" +
                 f" (angle to the primary plane: {angle_degrees:.1f} degrees)")

    return plane_code


#
# Edwin 2026-12-10
#
def get_projection_code_from_patient_orientation(patient_orientation: tuple[str, str], context: Context, indent: int=0) -> CodeTuple|None:
    """
    Returns the SNOMED-CT code of the projection axis (frontal, lateral or axial) derived from the DICOM PatientOrientation,
        or None if the PatientOrientation does not define a valid image plane (e.g. 'L\\R').
    The PatientOrientation gives the patient directions of the rows and the columns: the normal of the image plane
        (their cross product) is the projection axis:
        - x (Left-Right):           lateral
        - y (Anterior-Posterior):   frontal
        - z (Head-Foot):            axial
    The direction of the X-ray beam (e.g. AP or PA) can not be derived: an AP and a PA chest radiograph are both displayed as 'L\\F'.
    A value with more than one letter (e.g. 'LP') is oblique: each letter is given the same weight.
    If the projection is too oblique (more than IMAGING_PLANE_MAXIMUM_OBLIQUE_ANGLE_DEGREES from the closest axis),
        the SNOMED-CT code for oblique is returned (DataConverter.patient_orientation_oblique_code).
    Parameters:
        - patient_orientation: The PatientOrientation (row direction, column direction), e.g. ('L', 'F')
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert isinstance(patient_orientation, tuple) and len(patient_orientation) == 2
    assert all(is_valid_string(item) and all(letter in PATIENT_ORIENTATION_LETTER_DIRECTIONS for letter in item) for item in patient_orientation)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    def get_direction(orientation_value: str) -> tuple[float, float, float]:
        direction_np = np.sum([PATIENT_ORIENTATION_LETTER_DIRECTIONS[letter] for letter in orientation_value], axis=0)
        direction_np = direction_np / np.linalg.norm(direction_np)
        return (float(direction_np[0]), float(direction_np[1]), float(direction_np[2]))

    closest_axis = get_closest_patient_axis_of_image_plane(get_direction(patient_orientation[0]), get_direction(patient_orientation[1]))

    # E.g. 'L\R' or 'L\LP': the rows and columns are (nearly) parallel
    if closest_axis is None:
        logger.warning(" "*(indent+0) + f"DICOM PatientOrientation: '{patient_orientation}' does not define a valid image plane")
        return None

    axis_index, angle_degrees = closest_axis

    projection_code = (
        DataConverter.patient_orientation_lateral_code,
        DataConverter.patient_orientation_frontal_code,
        DataConverter.patient_orientation_axial_code
    )[axis_index]

    # Too oblique for one of the projection axes: use the code for oblique
    if angle_degrees > IMAGING_PLANE_MAXIMUM_OBLIQUE_ANGLE_DEGREES + 1e-6:
        logger.debug(" "*(indent+0) + f"PatientOrientation is oblique: {angle_degrees:.1f} degrees from the closest projection '{projection_code}'" +
                     f" (maximum: {IMAGING_PLANE_MAXIMUM_OBLIQUE_ANGLE_DEGREES} degrees), using: '{DataConverter.patient_orientation_oblique_code}'")
        return DataConverter.patient_orientation_oblique_code

    logger.debug(" "*(indent+0) + f"Projection derived from PatientOrientation: '{projection_code}'" +
                 f" (angle to the projection axis: {angle_degrees:.1f} degrees)")

    return projection_code


#
# Edwin 2026-12-10
#
def get_positioner_angle_for_frame(
        angle: float|None,
        increment_list: list[float]|None,
        frame_number: int,
        keyword: str,
        context: Context,
        indent: int=0
    ) -> float|None:
    """
    Returns the instance level positioner angle (in degrees) for the given frame, or None if not available.
    The instance level PositionerPrimaryAngle and PositionerSecondaryAngle apply to the first frame;
        for a moving C-arm (Positioner Motion DYNAMIC) the angle increments give the angles of the other frames
        (DICOM PS3.3 C.8.7.5.1.3):
        - one increment per frame: the offsets from the (initial) angle
        - a single increment: the average angular change per frame (an approximation of the angle of each frame)
    Parameters:
        - angle: The instance level angle (the first frame), or None
        - increment_list: The angle increments, or None (no DYNAMIC motion)
        - frame_number: The frame number (1-based index)
        - keyword: The DICOM keyword of the angle (used for logging), e.g. "PositionerPrimaryAngle"
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert angle is None or isinstance(angle, float)
    assert increment_list is None or (isinstance(increment_list, list) and len(increment_list) > 0)
    assert isinstance(frame_number, int) and frame_number>0
    assert keyword in ("PositionerPrimaryAngle", "PositionerSecondaryAngle")
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger
    number_of_frames = context.data_store.number_of_frames_in_instance

    if angle is None:
        return None

    if increment_list is None:
        return angle

    if len(increment_list) == number_of_frames:
        frame_angle = angle + increment_list[frame_number-1]
    elif len(increment_list) == 1:
        frame_angle = angle + (frame_number-1) * increment_list[0]
    else:
        logger.warning(" "*(indent+0) + f"DICOM {keyword}Increment has {len(increment_list)} values" +
                       f" for {number_of_frames} frames: the angle is only known for the first frame")
        return angle if frame_number == 1 else None

    # Keep the primary angle within the range -180 to +180 degrees
    if keyword == "PositionerPrimaryAngle":
        frame_angle = ((frame_angle + 180.0) % 360.0) - 180.0

    logger.debug(" "*(indent+0) + f"{keyword} for frame {frame_number}: '{frame_angle}' degrees")

    return frame_angle


#
# Edwin 2026-12-10
#
def get_projection_codes_from_positioner_angles(
        primary_angle: float,
        secondary_angle: float|None,
        context: Context,
        indent: int=0
    ) -> tuple[CodeTuple, CodeTuple|None]:
    """
    Returns a tuple with the SNOMED-CT projection code derived from the C-arm PositionerPrimaryAngle
        and the cranial or caudal modifier code derived from the PositionerSecondaryAngle (None if not angulated or not available).
    The angles are the position of the image intensifier (detector) with respect to the patient (DICOM PS3.3 C.8.7.5.1.2),
        within POSITIONER_ANGLE_TOLERANCE_DEGREES of 0, 90 or 180 degrees the frontal or lateral projection is used:
        - Primary angle   0:          postero-anterior (the patient faces the detector)
        - Primary angle   0 to +90:   left anterior oblique (LAO)       - Primary angle   0 to -90:   right anterior oblique (RAO)
        - Primary angle  +90:         left lateral                      - Primary angle  -90:         right lateral
        - Primary angle +90 to +180:  left posterior oblique (LPO)      - Primary angle -90 to -180:  right posterior oblique (RPO)
        - Primary angle 180:          antero-posterior
        - Secondary angle > 0:        cranial (cephalic)                - Secondary angle < 0:        caudal
    Parameters:
        - primary_angle: The PositionerPrimaryAngle in degrees (-180 to +180)
        - secondary_angle: The PositionerSecondaryAngle in degrees (-90 to +90), or None
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert isinstance(primary_angle, float) and -180.0 <= primary_angle <= 180.0
    assert secondary_angle is None or isinstance(secondary_angle, float)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger
    tolerance = POSITIONER_ANGLE_TOLERANCE_DEGREES

    #
    # Projection from the PositionerPrimaryAngle
    #

    left = primary_angle > 0
    absolute_angle = abs(primary_angle)

    if absolute_angle <= tolerance:
        code = DataConverter.positioner_postero_anterior_code
    elif absolute_angle >= 180.0 - tolerance:
        code = DataConverter.positioner_antero_posterior_code
    elif abs(absolute_angle - 90.0) <= tolerance:
        code = DataConverter.positioner_left_lateral_code if left else DataConverter.positioner_right_lateral_code
    elif absolute_angle < 90.0:
        code = DataConverter.positioner_left_anterior_oblique_code if left else DataConverter.positioner_right_anterior_oblique_code
    else:
        code = DataConverter.positioner_left_posterior_oblique_code if left else DataConverter.positioner_right_posterior_oblique_code

    #
    # Cranial or caudal modifier from the PositionerSecondaryAngle
    #

    modifier_code = get_cranio_caudal_modifier_code_from_angle(secondary_angle) if secondary_angle is not None else None

    logger.debug(" "*(indent+0) + f"Projection derived from PositionerPrimaryAngle: '{primary_angle}' degrees: '{code}'" +
                 f", modifier derived from PositionerSecondaryAngle: '{secondary_angle}' degrees: '{modifier_code}'")

    return (code, modifier_code)


#
# Edwin 2026-12-10
#
def get_cranio_caudal_modifier_code_from_angle(angle: float) -> CodeTuple|None:
    """
    Returns the cranial (cephalic) or caudal modifier code for a patient-based cranio-caudal angle in degrees
        (positive: towards the head of the patient), or None if the angle is within POSITIONER_ANGLE_TOLERANCE_DEGREES of 0 degrees.
    Used for the C-arm PositionerSecondaryAngle and for the column angulation.
    Parameters:
        - angle: The cranio-caudal angle in degrees
    """

    # Check
    assert isinstance(angle, float)

    if angle > POSITIONER_ANGLE_TOLERANCE_DEGREES:
        return DataConverter.positioner_cranial_modifier_code
    if angle < -POSITIONER_ANGLE_TOLERANCE_DEGREES:
        return DataConverter.positioner_caudal_modifier_code
    return None


# -----------------------------------------------------------------------------------------------------------------
# DICOM tag reading functions at instance level
# -----------------------------------------------------------------------------------------------------------------


#
# Edwin 2026-08-02
#
def get_image_orientation_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> ImageOrientation | None:
    """
    Returns the values corresponding to the values of the DICOM ImageOrientationPatient tag,
        specifies the direction cosines of the first row and the first column with respect to the patient,
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0020,0037)
    # Keyword:              ImageOrientationPatient
    # Value Representation: Decimal String (DS)
    # Type:	                Required (1)
    # Value Multiplicity:   6

    # Note:
    #   Not available in CR, DX
    #   Available in CT, MR, PT, enhanced CT, enhanced MR, enhanced PT

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = dataset.get("ImageOrientationPatient", None)
    if value is None:
        logger.debug(" "*(indent+0) + "DICOM ImageOrientationPatient tag was not found or empty")
        return None

    # It should be a multi-valued tag with 6 values
    if not isinstance(value, pydicom.multival.MultiValue) or len(value) != 6 or \
        not isinstance(value[0], pydicom.valuerep.DSfloat) or \
        not isinstance(value[1], pydicom.valuerep.DSfloat) or \
        not isinstance(value[2], pydicom.valuerep.DSfloat) or \
        not isinstance(value[3], pydicom.valuerep.DSfloat) or \
        not isinstance(value[4], pydicom.valuerep.DSfloat) or \
        not isinstance(value[5], pydicom.valuerep.DSfloat):
        logger.warning(" "*(indent+0) + "DICOM ImageOrientationPatient tag has an unknown format")
        return None
            
    # Try to convert DSfloat to float
    try:
        row_x_value = float(value[0])
        row_y_value = float(value[1])
        row_z_value = float(value[2])
        column_x_value = float(value[3])
        column_y_value = float(value[4])
        column_z_value = float(value[5])
    except (ValueError, TypeError):
        logger.warning(" "*(indent+0) + "DICOM ImageOrientationPatient tag values could not be converted to float values")
        return None

    return ((row_x_value, row_y_value, row_z_value), (column_x_value, column_y_value, column_z_value))


#
# Edwin 2026-12-10
#
def get_patient_orientation_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> tuple[str, str] | None:
    """
    Returns the two values of the DICOM PatientOrientation tag (the patient directions of the rows and the columns of the image),
        e.g. ('L', 'F'), or None if not available or not valid
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0020,0020)
    # Keyword:              PatientOrientation
    # Value Representation: Code String (CS)
    # Type:	                Conditionally required (2C), (1) in some projection IODs (e.g. DX, MG)
    # Value Multiplicity:   2

    # Note:
    #   The first value is the direction of the rows (from left to right), the second value the direction of the columns (from top to bottom)
    #   Each value consists of one or more of the letters: A (anterior), P (posterior), R (right), L (left), H (head), F (foot),
    #   the letters ordered by their contribution to the direction, e.g. 'LP' (oblique: mostly left and partly posterior)
    #   Quadrupeds use other letters (e.g. CR, CD, D, V, ...): these are not supported
    #   Also read from the PatientOrientationInFrameSequence (0020,9450) items of enhanced multi-frame instances

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = dataset.get("PatientOrientation", None)
    if value is None or value == "" or (isinstance(value, pydicom.multival.MultiValue) and len(value) == 0):
        logger.debug(" "*(indent+0) + "DICOM PatientOrientation tag was not found or empty")
        return None

    # It should be a multi-valued tag with 2 values
    if not isinstance(value, pydicom.multival.MultiValue) or len(value) != 2 or \
        not all(isinstance(item, str) for item in value):
        logger.warning(" "*(indent+0) + f"DICOM PatientOrientation tag has an unknown format: '{value}'")
        return None

    orientation_values = tuple(str(item).strip().upper() for item in value)

    for orientation_value in orientation_values:
        # Only the letters A, P, R, L, H and F, each letter only once, and no opposite directions in the same value
        if orientation_value == "" or \
            any(letter not in "APRLHF" for letter in orientation_value) or \
            len(set(orientation_value)) != len(orientation_value) or \
            any(first in orientation_value and second in orientation_value for first, second in (("A", "P"), ("R", "L"), ("H", "F"))):
            logger.warning(" "*(indent+0) + f"DICOM PatientOrientation tag has unknown or unsupported values: '{value}'")
            return None

    return (orientation_values[0], orientation_values[1])


#
# Edwin 2026-12-10
#
def get_view_code_sequence_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> Sequence|None:
    """
    Returns the DICOM ViewCodeSequence, or None if not available
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0054,0220)
    # Keyword:              ViewCodeSequence
    # Value Representation: Sequence (SQ)
    # Type:	                Optional (3) or Required (1/2) depending on the IOD (e.g. DX, MG, IO)
    # Value Multiplicity:   1 (one item)

    # Defined terms (SNOMED-CT): DICOM CID 26, 27, 4010, 4014 (depending on the IOD)

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = dataset.get("ViewCodeSequence", None)
    if value is None or (isinstance(value, Sequence) and len(value) == 0):
        logger.debug(" "*(indent+0) + "DICOM ViewCodeSequence tag was not found or empty")
        return None

    if not isinstance(value, Sequence):
        logger.warning(" "*(indent+0) + "DICOM ViewCodeSequence tag has an unknown format")
        return None

    # Only a single item is permitted: use the first item
    if len(value) > 1:
        logger.warning(" "*(indent+0) + f"DICOM ViewCodeSequence tag has {len(value)} items, only the first item is used")

    return value


#
# Edwin 2026-12-10
#
def get_view_modifier_code_sequence_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> Sequence|None:
    """
    Returns the DICOM ViewModifierCodeSequence nested in a ViewCodeSequence item, or None if not available
    Parameters:
        - dataset: The DICOM ViewCodeSequence item (Dataset)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0054,0222)
    # Keyword:              ViewModifierCodeSequence
    # Value Representation: Sequence (SQ)
    # Type:	                Optional (3) or Required (2C) depending on the IOD
    # Value Multiplicity:   1 (zero or more items)

    # Location:
    #   ViewCodeSequence > ViewModifierCodeSequence

    # Defined terms (SNOMED-CT, DCM): DICOM CID 23, 4011, 4015 (depending on the IOD)

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = dataset.get("ViewModifierCodeSequence", None)
    if value is None or (isinstance(value, Sequence) and len(value) == 0):
        logger.debug(" "*(indent+0) + "DICOM ViewModifierCodeSequence tag was not found or empty")
        return None

    if not isinstance(value, Sequence):
        logger.warning(" "*(indent+0) + "DICOM ViewModifierCodeSequence tag has an unknown format")
        return None

    return value


#
# Edwin 2026-12-10
#
def get_view_position_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> str|None:
    """
    Returns the value of the DICOM ViewPosition tag, or None if not available
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0018,5101)
    # Keyword:              ViewPosition
    # Value Representation: Code String (CS)
    # Type:	                Optional (2) in CR, Required (2) in DX
    # Value Multiplicity:   1

    # Defined terms: AP, PA, LL, RL, RLD, LLD, RLO, LLO

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = dataset.get("ViewPosition", None)
    if value is None or not isinstance(value, str) or len(value.strip()) == 0:
        logger.debug(" "*(indent+0) + "DICOM ViewPosition tag was not found or empty")
        return None

    return value.strip()


#
# Edwin 2026-12-10
#
def convert_code_sequence_item_to_code(
        dataset: Dataset,
        mapping: Mapping[tuple[str, str], CodeTuple],
        sequence_name: str,
        context: Context,
        indent: int=0
    ) -> CodeTuple|None:
    """
    Returns the code corresponding to the code in a DICOM code sequence item (e.g. a ViewCodeSequence item),
        mapped with the given mapping dictionary (e.g. DataConverter.dicom_view_code_dict), or None if it could not be mapped
    Parameters:
        - dataset: The DICOM code sequence item (Dataset)
        - mapping: The mapping dictionary: (DICOM coding scheme designator, code value) -> (coding scheme designator, code value, description)
        - sequence_name: The name of the DICOM code sequence (for logging)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(mapping, Mapping)
    assert is_valid_string(sequence_name)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    # Get the coded info from DICOM
    coding_scheme_designator = get_coding_scheme_designator_from_dicom(dataset, context, indent=indent+2)
    code_value = get_code_value_from_dicom(dataset, context, indent=indent+2)
    code_descr = get_code_meaning_from_dicom(dataset, context, indent=indent+2)

    if coding_scheme_designator is None or code_value is None:
        logger.debug(" "*(indent+0) + f"DICOM {sequence_name} item has no coding scheme designator or code value")
        return None

    # Map the DICOM code (older DICOM data may use "SNM3" instead of "SRT")
    result = mapping.get((get_lookup_coding_scheme_designator(coding_scheme_designator), code_value), None)

    if result is None:
        logger.warning(" "*(indent+0) + f"DICOM {sequence_name} item code '{(coding_scheme_designator, code_value, code_descr)}' could not be mapped to a known code")
        return None

    assert isinstance(result, tuple) and len(result) == 3 and all(is_valid_string(item) for item in result)

    logger.debug(" "*(indent+0) + f"Successfully mapped the DICOM coding: '{(coding_scheme_designator, code_value, code_descr)}' to the coding: '{result}'")

    return result


#
# Edwin 2026-12-10
#
def get_positioner_type_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> str|None:
    """
    Returns the value of the DICOM PositionerType tag (upper case), or None if not available
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0018,1508)
    # Keyword:              PositionerType
    # Value Representation: Code String (CS)
    # Type:	                Required (2) in DX Positioning, Required (1) in XA/XRF Acquisition (enhanced)
    # Value Multiplicity:   1

    # Defined terms: CARM, COLUMN, MAMMOGRAPHIC, PANORAMIC, CEPHALOSTAT, RIGID, NONE

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = dataset.get("PositionerType", None)
    if value is None or not isinstance(value, str) or len(value.strip()) == 0:
        logger.debug(" "*(indent+0) + "DICOM PositionerType tag was not found or empty")
        return None

    return value.strip().upper()


#
# Edwin 2026-12-10
#
def get_positioner_motion_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> str|None:
    """
    Returns the value of the DICOM PositionerMotion tag (upper case), or None if not available
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0018,1500)
    # Keyword:              PositionerMotion
    # Value Representation: Code String (CS)
    # Type:	                Conditional (2C) in the XA Positioner Module: required if multi-frame
    # Value Multiplicity:   1

    # Defined terms: DYNAMIC, STATIC

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = dataset.get("PositionerMotion", None)
    if value is None or not isinstance(value, str) or len(value.strip()) == 0:
        logger.debug(" "*(indent+0) + "DICOM PositionerMotion tag was not found or empty")
        return None

    return value.strip().upper()


#
# Edwin 2026-12-10
#
def get_positioner_angle_from_dicom(dataset: Dataset, keyword: str, minimum: float, maximum: float, context: Context, indent: int=0) -> float|None:
    """
    Returns the value of a DICOM positioner angle tag (PositionerPrimaryAngle or PositionerSecondaryAngle) in degrees,
        or None if not available or not within the range [minimum, maximum]
    Parameters:
        - dataset: The DICOM Dataset that contains the tag (the instance level dataset or a PositionerPositionSequence item)
        - keyword: The DICOM keyword of the tag: "PositionerPrimaryAngle" or "PositionerSecondaryAngle"
        - minimum: The minimum allowed value in degrees
        - maximum: The maximum allowed value in degrees
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert isinstance(dataset, Dataset)
    assert keyword in ("PositionerPrimaryAngle", "PositionerSecondaryAngle")
    assert isinstance(minimum, float) and isinstance(maximum, float) and minimum < maximum
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = dataset.get(keyword, None)
    if value is None or (isinstance(value, str) and len(value.strip()) == 0):
        logger.debug(" "*(indent+0) + f"DICOM {keyword} tag was not found or empty")
        return None

    try:
        angle = float(value)
    except (ValueError, TypeError):
        logger.warning(" "*(indent+0) + f"DICOM {keyword} tag value: '{value}' could not be converted to a float value")
        return None

    if not (minimum <= angle <= maximum):
        logger.warning(" "*(indent+0) + f"DICOM {keyword} tag value: '{angle}' is not within the range [{minimum}, {maximum}] degrees")
        return None

    return angle


#
# Edwin 2026-12-10
#
def get_positioner_angles_from_dicom(dataset: Dataset, level: str, context: Context, indent: int=0) -> tuple[float|None, float|None]:
    """
    Returns a tuple with the values (in degrees) of the DICOM PositionerPrimaryAngle and PositionerSecondaryAngle tags
        (each None if not available) found directly in the given dataset.
    The dataset can be the instance level dataset (XA Positioner Module, DX Positioning Module) or a PositionerPositionSequence item
        of the Shared or PerFrame functional groups (Enhanced XA/XRF: X-Ray Positioner Macro).
    Parameters:
        - dataset: The DICOM Dataset that contains the DICOM DataElements (tags)
        - level: A description of where the dataset comes from (used for logging), e.g. "Instance level"
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0018,1510)
    # Keyword:              PositionerPrimaryAngle
    # Value Representation: Decimal String (DS)
    # Value Multiplicity:   1
    # Definition:           Position of the X-Ray Image Intensifier about the patient from the RAO to LAO direction
    #                       where movement from RAO to vertical is positive (-180 to +180 degrees)

    # Tag:                  (0018,1511)
    # Keyword:              PositionerSecondaryAngle
    # Value Representation: Decimal String (DS)
    # Value Multiplicity:   1
    # Definition:           Position of the X-Ray Image Intensifier about the patient from the CAU to CRA direction
    #                       where movement from CAU to vertical is positive (-90 to +90 degrees)

    # Note:
    #   The angles are defined with respect to the patient (DICOM PS3.3 C.8.7.5.1.2):
    #   0 and 0 degrees: the patient faces the image intensifier (detector),
    #   primary +90: the patient's left hand side (LAO), primary -90: the patient's right hand side (RAO),
    #   secondary +90: the cranial direction

    # Check
    assert isinstance(dataset, Dataset)
    assert is_valid_string(level)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    primary_angle = get_positioner_angle_from_dicom(dataset, "PositionerPrimaryAngle", -180.0, 180.0, context, indent=indent)
    secondary_angle = get_positioner_angle_from_dicom(dataset, "PositionerSecondaryAngle", -90.0, 90.0, context, indent=indent)

    logger.debug(" "*(indent+0) + f"{level} PositionerPrimaryAngle: '{primary_angle}' degrees" +
                 f", PositionerSecondaryAngle: '{secondary_angle}' degrees")

    return (primary_angle, secondary_angle)


#
# Edwin 2026-12-10
#
def get_positioner_angle_increment_list_from_dicom(dataset: Dataset, keyword: str, context: Context, indent: int=0) -> list[float]|None:
    """
    Returns the values (in degrees) of a DICOM positioner angle increment tag as a list, or None if not available
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - keyword: The DICOM keyword of the tag: "PositionerPrimaryAngleIncrement" or "PositionerSecondaryAngleIncrement"
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0018,1520) PositionerPrimaryAngleIncrement, (0018,1521) PositionerSecondaryAngleIncrement
    # Value Representation: Decimal String (DS)
    # Type:	                Conditional (2C): required if PositionerMotion is DYNAMIC
    # Value Multiplicity:   1-n

    # Note (DICOM PS3.3 C.8.7.5.1.3):
    #   Either a single value: the average angular change per frame,
    #   or one value per frame: the offsets from the (initial) PositionerPrimaryAngle or PositionerSecondaryAngle

    # Check
    assert isinstance(dataset, Dataset)
    assert keyword in ("PositionerPrimaryAngleIncrement", "PositionerSecondaryAngleIncrement")
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = dataset.get(keyword, None)
    if value is None or (isinstance(value, str) and len(value.strip()) == 0):
        logger.debug(" "*(indent+0) + f"DICOM {keyword} tag was not found or empty")
        return None

    values = value if isinstance(value, pydicom.multival.MultiValue) else [value]

    try:
        increment_list = [float(item) for item in values]
    except (ValueError, TypeError):
        logger.warning(" "*(indent+0) + f"DICOM {keyword} tag values could not be converted to float values")
        return None

    return increment_list if len(increment_list) > 0 else None


#
# Edwin 2026-12-10
#
def get_column_angulation_from_dicom(dataset: Dataset, keyword: str, context: Context, indent: int=0) -> float|None:
    """
    Returns the value of a DICOM column angulation tag (ColumnAngulation or ColumnAngulationPatient) in degrees,
        or None if not available or not within the range -90 to +90 degrees
    Parameters:
        - dataset: The DICOM Dataset that contains the tag (the instance level dataset or a PositionerPositionSequence item)
        - keyword: The DICOM keyword of the tag: "ColumnAngulation" or "ColumnAngulationPatient"
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0018,1450)
    # Keyword:              ColumnAngulation
    # Value Representation: Decimal String (DS)
    # Type:	                Optional (3) in the DX Positioning Module (only meaningful if Positioner Type is COLUMN) and the XRF Positioner Module
    # Value Multiplicity:   1
    # Definition:           Angle of the X-Ray beam in degree relative to an orthogonal axis to the detector plane.
    #                       Positive values indicate that the tilt is toward the head of the table (equipment-based coordinate system)

    # Tag:                  (0018,9447)
    # Keyword:              ColumnAngulationPatient
    # Value Representation: Floating Point Single (FL)
    # Type:	                Conditional (1C) in the X-Ray Positioner Macro: required if Positioner Type is COLUMN
    # Value Multiplicity:   1
    # Definition:           Angle of the X-Ray beam in degree relative to an orthogonal axis to the detector plane.
    #                       Positive values indicate that the tilt is towards the head of the patient (patient-based coordinate system)

    # Note:
    #   The detector plane is assumed to be parallel to the table plane

    # Check
    assert isinstance(dataset, Dataset)
    assert keyword in ("ColumnAngulation", "ColumnAngulationPatient")
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = dataset.get(keyword, None)
    if value is None or (isinstance(value, str) and len(value.strip()) == 0):
        logger.debug(" "*(indent+0) + f"DICOM {keyword} tag was not found or empty")
        return None

    try:
        angle = float(value)
    except (ValueError, TypeError):
        logger.warning(" "*(indent+0) + f"DICOM {keyword} tag value: '{value}' could not be converted to a float value")
        return None

    if not (-90.0 <= angle <= 90.0):
        logger.warning(" "*(indent+0) + f"DICOM {keyword} tag value: '{angle}' is not within the range [-90, 90] degrees")
        return None

    logger.debug(" "*(indent+0) + f"DICOM {keyword}: '{angle}' degrees")

    return angle


#
# Edwin 2026-12-10
#
def get_patient_head_or_feet_first_from_dicom(dataset: Dataset, context: Context, indent: int=0) -> str|None:
    """
    Returns "HEAD" if the patient is positioned head-first on the table, "FEET" if feet-first, or None if not known (or contradictory).
    The position is taken from the DICOM PatientPosition (e.g. "HFS", "FFP", "HFV"), and otherwise from the
        PatientGantryRelationshipCodeSequence and PatientEquipmentRelationshipCodeSequence (headfirst, feet-first)
    Parameters:
        - dataset: The DICOM Dataset (DICOM header) that contains DICOM DataElements (tags)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Check
    assert isinstance(dataset, Dataset)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    #
    # PatientPosition: "HF..." or "FF..."
    #

    patient_position = get_patient_position_from_dicom(dataset, context, indent=indent+2)

    if patient_position is not None:
        if patient_position.upper().startswith("HF"):
            logger.debug(" "*(indent+0) + f"Patient is positioned head-first (PatientPosition: '{patient_position}')")
            return "HEAD"
        if patient_position.upper().startswith("FF"):
            logger.debug(" "*(indent+0) + f"Patient is positioned feet-first (PatientPosition: '{patient_position}')")
            return "FEET"

    #
    # PatientGantryRelationshipCodeSequence and PatientEquipmentRelationshipCodeSequence: headfirst or feet-first
    #

    code_list: list[CodeTuple] = []

    gantry_relationship_sequence = get_patient_gantry_relationship_code_sequence_from_dicom(dataset, context, indent=indent+2)
    if gantry_relationship_sequence is not None:
        code_list += convert_patient_gantry_relationship_code_sequence_to_codes(gantry_relationship_sequence, context, indent=indent+2)

    equipment_relationship_sequence = get_patient_equipment_relationship_code_sequence_from_dicom(dataset, context, indent=indent+2)
    if equipment_relationship_sequence is not None:
        code_list += convert_patient_equipment_relationship_code_sequence_to_codes(equipment_relationship_sequence, context, indent=indent+2)

    head_first = DataConverter._patient_position_head_first in code_list
    feet_first = DataConverter._patient_position_feet_first in code_list

    if head_first and not feet_first:
        logger.debug(" "*(indent+0) + "Patient is positioned head-first (Patient Gantry/Equipment Relationship Code Sequence)")
        return "HEAD"
    if feet_first and not head_first:
        logger.debug(" "*(indent+0) + "Patient is positioned feet-first (Patient Gantry/Equipment Relationship Code Sequence)")
        return "FEET"

    logger.debug(" "*(indent+0) + "Not known if the patient is positioned head-first or feet-first")
    return None


# -----------------------------------------------------------------------------------------------------------------
# DICOM tag reading functions for the functional groups of enhanced (multi-frame) instances
# -----------------------------------------------------------------------------------------------------------------


#
# Edwin 2026-12-10
#
def get_plane_orientation_dataset_from_functional_group_item(
        functional_group_item: Dataset,
        functional_group_keyword: str,
        context: Context,
        indent: int=0
    ) -> Dataset|None:
    """
    Returns the DICOM PlaneOrientationSequence item (Dataset) of a Shared or Per-Frame functional group item, or None if not available.
    The returned item can contain the ImageOrientationPatient tag.
    Parameters:
        - functional_group_item: An item of the SharedFunctionalGroupsSequence or PerFrameFunctionalGroupsSequence
        - functional_group_keyword: The keyword of the functional groups sequence (used for logging)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0020,9116)
    # Keyword:              PlaneOrientationSequence
    # Value Representation: Sequence (SQ)
    # Type:	                Required (1) in the Plane Orientation (Patient) Macro
    # Value Multiplicity:   1 (exactly one item)

    # Location:
    #   [Shared|PerFrame]FunctionalGroupsSequence > PlaneOrientationSequence > ImageOrientationPatient (0020,0037)

    # Note:
    #   The Plane Orientation (Patient) Macro is either in the SharedFunctionalGroupsSequence or in the PerFrameFunctionalGroupsSequence

    # Check
    assert isinstance(functional_group_item, Dataset)
    assert is_valid_string(functional_group_keyword)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = functional_group_item.get("PlaneOrientationSequence", None)
    if value is None:
        logger.debug(" "*(indent+0) + f"DICOM {functional_group_keyword} > PlaneOrientationSequence tag was not found or empty")
        return None

    # It should be a sequence with exactly one item
    if not isinstance(value, Sequence) or len(value) != 1:
        logger.warning(" "*(indent+0) + f"DICOM {functional_group_keyword} > PlaneOrientationSequence tag has an unknown format")
        return None

    return value[0]


#
# Edwin 2026-12-10
#
def get_positioner_position_dataset_from_functional_group_item(
        functional_group_item: Dataset,
        functional_group_keyword: str,
        context: Context,
        indent: int=0
    ) -> Dataset|None:
    """
    Returns the DICOM PositionerPositionSequence item (Dataset) of a Shared or Per-Frame functional group item, or None if not available.
    The returned item can contain the PositionerPrimaryAngle and PositionerSecondaryAngle tags.
    Parameters:
        - functional_group_item: An item of the SharedFunctionalGroupsSequence or PerFrameFunctionalGroupsSequence
        - functional_group_keyword: The keyword of the functional groups sequence (used for logging)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0018,9405)
    # Keyword:              PositionerPositionSequence
    # Value Representation: Sequence (SQ)
    # Type:	                Required (1) in the X-Ray Positioner Macro (DICOM PS3.3 C.8.19.6.10)
    # Value Multiplicity:   1 (exactly one item)

    # Location:
    #   [Shared|PerFrame]FunctionalGroupsSequence > PositionerPositionSequence > PositionerPrimaryAngle (0018,1510)
    #                                                                          > PositionerSecondaryAngle (0018,1511)

    # Note:
    #   In the SharedFunctionalGroupsSequence: no DYNAMIC motion during the acquisition,
    #   in the PerFrameFunctionalGroupsSequence: DYNAMIC motion (Enhanced XA, Enhanced XRF)

    # Check
    assert isinstance(functional_group_item, Dataset)
    assert is_valid_string(functional_group_keyword)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = functional_group_item.get("PositionerPositionSequence", None)
    if value is None:
        logger.debug(" "*(indent+0) + f"DICOM {functional_group_keyword} > PositionerPositionSequence tag was not found or empty")
        return None

    # It should be a sequence with exactly one item
    if not isinstance(value, Sequence) or len(value) != 1:
        logger.warning(" "*(indent+0) + f"DICOM {functional_group_keyword} > PositionerPositionSequence tag has an unknown format")
        return None

    return value[0]


#
# Edwin 2026-12-10
#
def get_patient_orientation_in_frame_dataset_from_functional_group_item(
        functional_group_item: Dataset,
        functional_group_keyword: str,
        context: Context,
        indent: int=0
    ) -> Dataset|None:
    """
    Returns the DICOM PatientOrientationInFrameSequence item (Dataset) of a Shared or Per-Frame functional group item, or None if not available.
    The returned item can contain the PatientOrientation tag.
    Parameters:
        - functional_group_item: An item of the SharedFunctionalGroupsSequence or PerFrameFunctionalGroupsSequence
        - functional_group_keyword: The keyword of the functional groups sequence (used for logging)
        - context: The Context object that holds the data_store, logger and other relevant information
        - indent: The indentation level for logging (default is 0)
    """

    # Tag:                  (0020,9450)
    # Keyword:              PatientOrientationInFrameSequence
    # Value Representation: Sequence (SQ)
    # Type:	                Required (1) in the Patient Orientation in Frame Macro
    # Value Multiplicity:   1 (exactly one item)

    # Location:
    #   [Shared|PerFrame]FunctionalGroupsSequence > PatientOrientationInFrameSequence > PatientOrientation (0020,0020)

    # Note:
    #   Used in enhanced projection multi-frame instances, e.g. Enhanced XA, Enhanced XRF, Breast Tomosynthesis, Breast Projection X-Ray

    # Check
    assert isinstance(functional_group_item, Dataset)
    assert is_valid_string(functional_group_keyword)
    assert isinstance(context, Context)
    assert isinstance(indent,int) and indent>=0

    logger = context.logger

    value = functional_group_item.get("PatientOrientationInFrameSequence", None)
    if value is None:
        logger.debug(" "*(indent+0) + f"DICOM {functional_group_keyword} > PatientOrientationInFrameSequence tag was not found or empty")
        return None

    # It should be a sequence with exactly one item
    if not isinstance(value, Sequence) or len(value) != 1:
        logger.warning(" "*(indent+0) + f"DICOM {functional_group_keyword} > PatientOrientationInFrameSequence tag has an unknown format")
        return None

    return value[0]
