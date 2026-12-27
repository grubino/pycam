"""Execution services: resolve project collections, generate toolpaths, run exports.

This module bridges the Pydantic project schema (``cam.domain``) with the pure
computational engine (``cam.engine``).  It mirrors the semantics of the
original PyCAM workspace data models.
"""

from __future__ import annotations

import io
import os
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Callable

from cam.domain import (
    BoundsSpecification, DistributionStrategy, FileType, FormatType, GCodeDialect,
    ModelScaleTarget, ModelTransformationAction, PathPattern,
    PositionShiftTarget, ProcessStrategy, ProjectDoc, SupportBridgesLayout,
    ToolBoundaryMode, ToolShape, ToolpathTransformationAction)
from cam.errors import InvalidDataError
from cam.engine.cutters import CylindricalCutter, SphericalCutter, ToroidalCutter
from cam.engine.exporters.GCode.GRBL import GRBL
from cam.engine.exporters.GCode.LinuxCNC import LinuxCNC
from cam.engine.exporters.GCode.Marlin import Marlin
from cam.engine.exporters.STLExporter import STLExporter
from cam.engine.generators.DropCutter import DropCutter
from cam.engine.generators.EngraveCutter import EngraveCutter
from cam.engine.generators.PushCutter import PushCutter
from cam.engine.geometry import Box3D, Point3D
from cam.engine.geometry.Line import Line
from cam.engine.geometry.Model import ContourModel, get_combined_bounds, get_combined_model
from cam.engine.geometry.Plane import Plane
from cam.engine.importers import detect_file_type
from cam.engine.log import get_logger
from cam.engine.toolpath import COMMENT, MACHINE_SETTING, MOVES_LIST, Toolpath
from cam.engine.toolpath import Filters as tp_filters
from cam.engine.toolpath import MotionGrid
from cam.engine.toolpath.MotionGrid import GridDirection, MillingStyle
from cam.engine.toolpath.SupportGrid import get_support_distributed, get_support_grid
from cam.model_cache import load_cached_model


_log = get_logger("executor")

GCODE_GENERATORS = {
    GCodeDialect.LINUXCNC: (LinuxCNC, ".ngc"),
    GCodeDialect.GRBL: (GRBL, ".nc"),
    GCodeDialect.MARLIN: (Marlin, ".gcode"),
}
GCODE_EXTENSIONS = {dialect: extension for dialect, (_, extension) in GCODE_GENERATORS.items()}


class ProgressReporter:
    """Callable adapter for engine progress callbacks.

    Engine callbacks are invoked as ``draw_callback(text=..., percent=...,
    tool_position=..., toolpath=...)`` or ``callback(percent=...)`` and expect
    a boolean return value (True = cancel requested).  The wrapped callback
    receives ``(percent, message)``.
    """

    def __init__(self, callback=None):
        self.callback = callback

    def __call__(self, percent=None, text=None, tool_position=None, toolpath=None):
        if self.callback and ((percent is not None) or (text is not None)):
            self.callback(percent, text)
        return False

    def update(self, percent=None, text=None, **kwargs):
        return self(percent=percent, text=text)


@dataclass
class ExecutionContext:
    """Holds project document, asset lookup and per-run caches."""

    project: ProjectDoc
    asset_resolver: Callable[[str], str]
    model_cache: dict = field(default_factory=dict)
    toolpath_cache: dict = field(default_factory=dict)


def _resolve_file_location(location):
    """Resolve relative file locations against cwd and the repository root."""
    if os.path.isabs(location) or "://" in location:
        return location
    if os.path.exists(location):
        return os.path.abspath(location)
    repo_root = Path(__file__).resolve().parents[3]
    candidate = repo_root / location
    if candidate.exists():
        return str(candidate)
    return location


def _get_shift_offset(target, axes, obj):
    """Compute a three-axis shift offset (ported from legacy PositionShiftTarget)."""
    values = axes.as_tuple() if axes is not None else (None, None, None)
    if target == PositionShiftTarget.DISTANCE:
        return [0.0 if value is None else float(value) for value in values]
    if target == PositionShiftTarget.ALIGN_MIN:
        refs = (obj.minx, obj.miny, obj.minz)
    elif target == PositionShiftTarget.ALIGN_MAX:
        refs = (obj.maxx, obj.maxy, obj.maxz)
    elif target == PositionShiftTarget.CENTER:
        refs = tuple(obj.get_center())
    else:
        raise InvalidDataError("Unknown shift target: {}".format(target))
    return [0.0 if value is None else (float(value) - current)
            for value, current in zip(values, refs)]


def build_cutter(tool):
    """Create the engine cutter geometry for a tool definition."""
    radius = tool.radius
    if tool.shape == ToolShape.FLAT_BOTTOM:
        return CylindricalCutter(radius, height=tool.height)
    elif tool.shape == ToolShape.BALL_NOSE:
        return SphericalCutter(radius, height=tool.height)
    elif tool.shape == ToolShape.TORUS:
        return ToroidalCutter(radius, tool.toroid_radius, height=tool.height)
    else:
        raise InvalidDataError("Unknown tool shape: {}".format(tool.shape))


def build_toolpath_filters(tool):
    """Create the implicit toolpath filters derived from a tool definition."""
    filters = [
        tp_filters.SelectTool(tool.tool_id),
        tp_filters.MachineSetting("feedrate", tool.feed),
        tp_filters.SpindleSpeed(tool.spindle.speed),
    ]
    if tool.spindle.spin_up_enabled:
        filters.append(tp_filters.TriggerSpindle(delay=tool.spindle.spin_up_delay))
    return filters


def _values_or_repeat_last(input_values, default=0):
    value = default
    for item in input_values:
        value = item
        yield value
    while True:
        yield value


def _import_model_from_location(location):
    def load():
        detected = detect_file_type(location, quiet=True)
        if detected is None:
            raise InvalidDataError("Unsupported model file: {}".format(location))
        return detected.importer(detected.uri)

    if "://" in str(location):
        return load()
    return load_cached_model(location, load)


def _resolve_support_bridges(ctx, source, progress):
    models = [resolve_model(ctx, name, progress) for name in source.models]
    shape = source.shape
    if source.layout == SupportBridgesLayout.GRID:
        box = get_combined_bounds(models)
        if box is None:
            raise InvalidDataError("Support bridges: failed to calculate model bounds")
        distances = source.grid.distances if source.grid else None
        if (distances is None) or (distances.x is None) or (distances.y is None):
            raise InvalidDataError("Support bridges grid layout requires "
                                   "'grid.distances.x' and 'grid.distances.y'")
        offsets = source.grid.offsets
        return get_support_grid(
            box.lower.x, box.upper.x, box.lower.y, box.upper.y, box.lower.z,
            distances.x, distances.y, shape.height, shape.width, shape.length,
            adjustments_x=_values_or_repeat_last(offsets.x),
            adjustments_y=_values_or_repeat_last(offsets.y))
    elif source.layout == SupportBridgesLayout.DISTRIBUTED:
        combined = get_combined_model([model.copy() for model in models])
        average_distance = source.average_distance
        if average_distance is None:
            dim_x, dim_y = combined.get_dimensions()[:2]
            average_distance = (dim_x + dim_y) / 6
        start_at_corners = source.distribution != DistributionStrategy.EVENLY
        return get_support_distributed(
            combined, combined.minz, average_distance, source.minimum_count,
            shape.width, shape.height, shape.length, start_at_corners=start_at_corners)
    else:
        raise InvalidDataError("Unknown support bridges layout: {}".format(source.layout))


def _check_file_access(location):
    roots_env = os.environ.get("CAM_FILE_ACCESS_ROOTS", "")
    roots = [part.strip() for part in roots_env.split(os.pathsep) if part.strip()]
    if not roots:
        return
    resolved = Path(location).expanduser().resolve()
    allowed = [Path(root).expanduser().resolve() for root in roots]
    if not any(resolved == root or root in resolved.parents for root in allowed):
        raise InvalidDataError(
            "Model file is outside the configured CAM_FILE_ACCESS_ROOTS: {}".format(location))


def _resolve_source_model(ctx, source, progress):
    if source.type == "asset":
        location = ctx.asset_resolver(source.asset_id)
        return _import_model_from_location(location)
    elif source.type in ("file", "url"):
        location = source.location
        if source.type == "file":
            location = _resolve_file_location(location)
            _check_file_access(location)
        return _import_model_from_location(location)
    elif source.type == "copy":
        return resolve_model(ctx, source.original, progress).copy()
    elif source.type == "model":
        models = [resolve_model(ctx, name, progress).copy() for name in source.items]
        if not models:
            raise InvalidDataError("Model source 'model' requires at least one item")
        return get_combined_model(models)
    elif source.type == "support_bridges":
        return _resolve_support_bridges(ctx, source, progress)
    else:
        raise InvalidDataError("Unknown model source type: {}".format(source.type))


def _apply_model_transformation(ctx, model, transformation, progress):
    action = transformation.action
    new_model = model.copy()
    if action == ModelTransformationAction.SCALE:
        if transformation.axes is None:
            raise InvalidDataError("Model transformation 'scale' requires 'axes'")
        target = transformation.scale_target or ModelScaleTarget.FACTOR
        kwargs = {}
        if target == ModelScaleTarget.FACTOR:
            for key, value in zip(("scale_x", "scale_y", "scale_z"),
                                  transformation.axes.as_tuple()):
                kwargs[key] = 1.0 if value is None else float(value)
        elif target == ModelScaleTarget.SIZE:
            for key, current_size, target_size in zip(
                    ("scale_x", "scale_y", "scale_z"),
                    tuple(new_model.get_dimensions()), transformation.axes.as_tuple()):
                if target_size is None:
                    kwargs[key] = 1.0
                elif target_size == 0:
                    raise InvalidDataError("Model transformation 'scale' does not accept zero "
                                           "as a target size ({})".format(key))
                elif current_size == 0:
                    kwargs[key] = 1.0
                else:
                    kwargs[key] = target_size / current_size
        progress(text="Scaling model")
        new_model.scale(callback=progress, **kwargs)
    elif action == ModelTransformationAction.SHIFT:
        if transformation.shift_target is None:
            raise InvalidDataError("Model transformation 'shift' requires 'shift_target'")
        offset = _get_shift_offset(transformation.shift_target, transformation.axes, new_model)
        progress(text="Shifting model")
        new_model.shift(*offset, callback=progress)
    elif action == ModelTransformationAction.ROTATE:
        if (transformation.center is None) or (transformation.vector is None) \
                or (transformation.angle is None):
            raise InvalidDataError("Model transformation 'rotate' requires 'center', 'vector' "
                                   "and 'angle'")
        progress(text="Rotating model")
        new_model.rotate(transformation.center.as_tuple(), transformation.vector.as_tuple(),
                         transformation.angle, callback=progress)
    elif action == ModelTransformationAction.MULTIPLY_MATRIX:
        matrix = transformation.matrix
        if (not matrix) or (len(matrix) != 3) or any(len(row) != 3 for row in matrix):
            raise InvalidDataError("Model transformation 'multiply_matrix' requires a 3x3 matrix")
        matrix = [[float(value) for value in row] + [0.0] for row in matrix]
        progress(text="Transforming model")
        new_model.transform_by_matrix(matrix, callback=progress)
    elif action == ModelTransformationAction.PROJECTION:
        if (transformation.center is None) or (transformation.vector is None):
            raise InvalidDataError("Model transformation 'projection' requires 'center' and "
                                   "'vector'")
        if not hasattr(new_model, "get_waterline_contour"):
            raise InvalidDataError("Projection requires a trimesh model")
        plane = Plane(transformation.center.as_tuple(), transformation.vector.as_tuple())
        progress(text="Calculating waterline of model")
        return new_model.get_waterline_contour(plane, callback=progress)
    elif action == ModelTransformationAction.TOGGLE_POLYGON_DIRECTIONS:
        if not hasattr(new_model, "reverse_directions"):
            raise InvalidDataError("Polygon direction transformation requires a 2D model")
        progress(text="Reverse polygon directions")
        new_model.reverse_directions(callback=progress)
    elif action == ModelTransformationAction.REVISE_POLYGON_DIRECTIONS:
        if not hasattr(new_model, "revise_directions"):
            raise InvalidDataError("Polygon direction transformation requires a 2D model")
        progress(text="Revise polygon directions")
        new_model.revise_directions(callback=progress)
    else:
        raise InvalidDataError("Unknown model transformation: {}".format(action))
    return new_model


def resolve_model(ctx, name, progress=None):
    """Resolve a named model (source + transformations) for the given context."""
    if progress is None:
        progress = ProgressReporter()
    cached = ctx.model_cache.get(name)
    if cached is not None:
        return cached
    model_def = ctx.project.models.get(name)
    if model_def is None:
        raise InvalidDataError("Unknown model: {}".format(name))
    model = _resolve_source_model(ctx, model_def.source, progress)
    if model is None:
        raise InvalidDataError("Failed to resolve model: {}".format(name))
    for transformation in model_def.transformations:
        model = _apply_model_transformation(ctx, model, transformation, progress)
    ctx.model_cache[name] = model
    return model


def resolve_bounds_box(ctx, boundary_name, tool_radius, fallback_models, progress=None):
    """Calculate the absolute box for a named boundary definition."""
    if progress is None:
        progress = ProgressReporter()
    boundary = ctx.project.bounds.get(boundary_name)
    if boundary is None:
        raise InvalidDataError("Unknown bounds: {}".format(boundary_name))
    if boundary.specification == BoundsSpecification.MARGINS:
        if boundary.reference_models:
            reference_models = [resolve_model(ctx, name, progress)
                                for name in boundary.reference_models]
        elif fallback_models:
            reference_models = list(fallback_models)
        else:
            reference_models = [resolve_model(ctx, name, progress)
                                for name in ctx.project.models]
        model_box = get_combined_bounds(reference_models)
        if model_box is None:
            raise InvalidDataError("Bounds '{}' requires at least one reference model"
                                   .format(boundary_name))
        low = []
        high = []
        for model_lower, model_upper, lower_spec, upper_spec in zip(
                tuple(model_box.lower), tuple(model_box.upper),
                boundary.lower.resolved(), boundary.upper.resolved()):
            dim = model_upper - model_lower
            lower_offset, lower_relative = lower_spec
            upper_offset, upper_relative = upper_spec
            low.append(model_lower - (lower_offset * dim if lower_relative else lower_offset))
            high.append(model_upper + (upper_offset * dim if upper_relative else upper_offset))
    else:
        low = []
        high = []
        for (lower_value, lower_relative), (upper_value, upper_relative) in zip(
                boundary.lower.resolved(), boundary.upper.resolved()):
            if lower_relative or upper_relative:
                raise InvalidDataError("Relative (%) values not allowed for absolute boundary")
            low.append(lower_value)
            high.append(upper_value)
    if tool_radius and (boundary.tool_boundary != ToolBoundaryMode.ALONG):
        if boundary.tool_boundary == ToolBoundaryMode.INSIDE:
            offset = -tool_radius
        else:
            offset = tool_radius
        # apply offset only for x and y
        for index in range(2):
            low[index] -= offset
            high[index] += offset
    return Box3D(Point3D(*low), Point3D(*high))


def resolve_stock_box(ctx, stock_name, progress=None):
    """Resolve a named stock definition into an absolute box (no tool offsets)."""
    if progress is None:
        progress = ProgressReporter()
    stock = ctx.project.stock.get(stock_name)
    if stock is None:
        raise InvalidDataError("Unknown stock: {}".format(stock_name))
    if stock.specification == BoundsSpecification.MARGINS:
        if stock.reference_models:
            reference_models = [resolve_model(ctx, name, progress)
                                for name in stock.reference_models]
        else:
            reference_models = [resolve_model(ctx, name, progress)
                                for name in ctx.project.models]
        model_box = get_combined_bounds(reference_models)
        if model_box is None:
            raise InvalidDataError("Stock '{}' requires at least one reference model"
                                   .format(stock_name))
        low = []
        high = []
        for model_lower, model_upper, lower_spec, upper_spec in zip(
                tuple(model_box.lower), tuple(model_box.upper),
                stock.lower.resolved(), stock.upper.resolved()):
            dim = model_upper - model_lower
            lower_offset, lower_relative = lower_spec
            upper_offset, upper_relative = upper_spec
            low.append(model_lower - (lower_offset * dim if lower_relative else lower_offset))
            high.append(model_upper + (upper_offset * dim if upper_relative else upper_offset))
    else:
        low = []
        high = []
        for (lower_value, lower_relative), (upper_value, upper_relative) in zip(
                stock.lower.resolved(), stock.upper.resolved()):
            if lower_relative or upper_relative:
                raise InvalidDataError("Relative (%) values not allowed for absolute stock")
            low.append(lower_value)
            high.append(upper_value)
    if any(high[index] <= low[index] for index in range(3)):
        raise InvalidDataError("Stock '{}' has an empty or inverted box".format(stock_name))
    return Box3D(Point3D(*low), Point3D(*high))


def resolve_toolpath_source(ctx, toolpath_name):
    """Return ``(task, tool)`` definitions backing a toolpath.

    Copy sources are followed recursively; cycles are reported as errors.
    """
    seen = set()
    name = toolpath_name
    while True:
        if name in seen:
            raise InvalidDataError("Toolpath copy cycle detected at '{}'".format(name))
        seen.add(name)
        toolpath_def = ctx.project.toolpaths.get(name)
        if toolpath_def is None:
            raise InvalidDataError("Unknown toolpath: {}".format(name))
        if toolpath_def.source.type == "task":
            task_name = toolpath_def.source.item
            task = ctx.project.tasks.get(task_name)
            if task is None:
                raise InvalidDataError("Unknown task: {}".format(task_name))
            tool = ctx.project.tools.get(task.tool)
            if tool is None:
                raise InvalidDataError("Unknown tool: {}".format(task.tool))
            return task, tool
        name = toolpath_def.source.original


def build_path_generator(process):
    """Choose the engine path generator for a process definition."""
    if process.strategy == ProcessStrategy.SLICE:
        return PushCutter(waterlines=False)
    elif process.strategy == ProcessStrategy.CONTOUR:
        return PushCutter(waterlines=True)
    elif process.strategy == ProcessStrategy.SURFACE:
        return DropCutter()
    elif process.strategy == ProcessStrategy.ENGRAVE:
        return EngraveCutter()
    else:
        raise InvalidDataError("Unknown process strategy: {}".format(process.strategy))


def build_motion_grid(ctx, process, tool_radius, box, progress):
    """Create the motion grid generator for a process (ported from data_models)."""
    overlap = process.overlap
    line_distance = 2 * tool_radius * (1 - overlap)
    progress(text="Calculating moves", percent=0)
    if process.strategy == ProcessStrategy.SLICE:
        if process.path_pattern == PathPattern.SPIRAL:
            motion_grid = MotionGrid.get_spiral(
                box, process.step_down, line_distance=line_distance,
                milling_style=process.milling_style,
                spiral_direction=process.spiral_direction,
                rounded_corners=process.rounded_corners)
        else:
            motion_grid = MotionGrid.get_fixed_grid(
                box, process.step_down, line_distance=line_distance,
                milling_style=process.milling_style, grid_direction=process.grid_direction)
    elif process.strategy == ProcessStrategy.CONTOUR:
        motion_grid = MotionGrid.get_fixed_grid(
            box, process.step_down, line_distance=line_distance,
            grid_direction=GridDirection.X, milling_style=MillingStyle.CONVENTIONAL,
            use_fixed_start_position=True)
    elif process.strategy == ProcessStrategy.SURFACE:
        step_width = tool_radius / 4.0
        if process.path_pattern == PathPattern.SPIRAL:
            motion_grid = MotionGrid.get_spiral(
                box, None, line_distance=line_distance, step_width=step_width,
                milling_style=process.milling_style,
                spiral_direction=process.spiral_direction,
                rounded_corners=process.rounded_corners)
        else:
            motion_grid = MotionGrid.get_fixed_grid(
                box, None, line_distance=line_distance, step_width=step_width,
                milling_style=process.milling_style, grid_direction=process.grid_direction)
    elif process.strategy == ProcessStrategy.ENGRAVE:
        if not process.trace_models:
            raise InvalidDataError("Engrave process requires 'trace_models'")
        models = []
        for name in process.trace_models:
            model = resolve_model(ctx, name, progress)
            if not hasattr(model, "get_polygons"):
                raise InvalidDataError("Engrave trace model '{}' must be a 2D model".format(name))
            if process.radius_compensation:
                model = model.get_offset_model(tool_radius, callback=progress)
            models.append(model)
        line_distance = 1.8 * tool_radius
        step_width = tool_radius / 4.0
        motion_grid = MotionGrid.get_lines_grid(
            models, box, process.step_down, line_distance=line_distance,
            step_width=step_width, milling_style=process.milling_style,
            pocketing_type=process.pocketing_type, skip_first_layer=True, callback=progress)
    else:
        raise InvalidDataError("Unknown process strategy: {}".format(process.strategy))
    return MotionGrid.resolve_multi_level_generator(motion_grid, 2)


def generate_task_toolpath(ctx, task_name, progress=None):
    """Generate a toolpath by executing a named task."""
    if progress is None:
        progress = ProgressReporter()
    task = ctx.project.tasks.get(task_name)
    if task is None:
        raise InvalidDataError("Unknown task: {}".format(task_name))
    tool = ctx.project.tools.get(task.tool)
    if tool is None:
        raise InvalidDataError("Unknown tool: {}".format(task.tool))
    process = ctx.project.processes.get(task.process)
    if process is None:
        raise InvalidDataError("Unknown process: {}".format(task.process))
    collision_models = [resolve_model(ctx, name, progress) for name in task.collision_models]
    box = resolve_bounds_box(ctx, task.bounds, tool.radius, collision_models, progress)
    path_generator = build_path_generator(process)
    motion_grid = build_motion_grid(ctx, process, tool.radius, box, progress)
    cutter = build_cutter(tool)
    progress(text="Calculating toolpath", percent=0)
    moves = path_generator.generate_toolpath(
        cutter, collision_models, motion_grid, minz=box.lower.z, maxz=box.upper.z,
        draw_callback=progress)
    if not moves:
        raise InvalidDataError("No valid moves found for task '{}'".format(task_name))
    return Toolpath(toolpath_path=moves, tool=tool,
                    toolpath_filters=build_toolpath_filters(tool))


def _polygon_from_rectangle(lower, upper):
    """Build a closed engine polygon from lower/upper corner values."""
    lx, ly, lz = lower.as_tuple()
    ux, uy, uz = upper.as_tuple()
    if None in (lx, ly, ux, uy):
        raise InvalidDataError("Toolpath crop requires x and y values for 'lower' and 'upper'")
    if lz is not None:
        z = float(lz)
    elif uz is not None:
        z = float(uz)
    else:
        z = 0.0
    corners = [(float(lx), float(ly), z), (float(ux), float(ly), z),
               (float(ux), float(uy), z), (float(lx), float(uy), z)]
    contour = ContourModel(plane=Plane((0, 0, z), (0, 0, 1, 'v')))
    for index in range(4):
        contour.append(Line(corners[index], corners[(index + 1) % 4]))
    polygons = contour.get_polygons()
    if not polygons:
        raise InvalidDataError("Failed to build crop rectangle polygon")
    return polygons[0]


def _apply_toolpath_transformation(ctx, toolpath, transformation, progress):
    action = transformation.action
    if action == ToolpathTransformationAction.CLONE:
        if transformation.offset is None:
            raise InvalidDataError("Toolpath transformation 'clone' requires 'offset'")
        if transformation.clone_count is None:
            raise InvalidDataError("Toolpath transformation 'clone' requires 'clone_count'")
        dimensions = (max(0.0, toolpath.maxx - toolpath.minx),
                      max(0.0, toolpath.maxy - toolpath.miny),
                      max(0.0, toolpath.maxz - toolpath.minz))
        offset = transformation.offset.resolved(dimensions)
        new_moves = list(toolpath.path)
        for index in range(1, transformation.clone_count + 1):
            shift_matrix = ((1, 0, 0, index * offset[0]),
                            (0, 1, 0, index * offset[1]),
                            (0, 0, 1, index * offset[2]))
            shifted = toolpath | tp_filters.TransformPosition(shift_matrix)
            new_moves.extend(shifted)
        new_toolpath = toolpath.copy()
        new_toolpath.path = new_moves
        return new_toolpath
    elif action == ToolpathTransformationAction.SHIFT:
        if transformation.shift_target is None:
            raise InvalidDataError("Toolpath transformation 'shift' requires 'shift_target'")
        offset = _get_shift_offset(transformation.shift_target, transformation.axes, toolpath)
        shift_matrix = ((1, 0, 0, offset[0]), (0, 1, 0, offset[1]), (0, 0, 1, offset[2]))
        new_toolpath = toolpath.copy()
        new_toolpath.path = toolpath | tp_filters.TransformPosition(shift_matrix)
        return new_toolpath
    elif action == ToolpathTransformationAction.CROP:
        polygons = []
        for model_name in transformation.models:
            model = resolve_model(ctx, model_name, progress)
            if not hasattr(model, "get_polygons"):
                raise InvalidDataError("Toolpath crop 'models' may only contain 2D models")
            polygons.extend(model.get_polygons())
        if (not polygons) and (transformation.lower is not None) \
                and (transformation.upper is not None):
            polygons.append(_polygon_from_rectangle(transformation.lower, transformation.upper))
        if not polygons:
            raise InvalidDataError("Toolpath transformation 'crop' requires 'models' or "
                                   "'lower'/'upper'")
        new_moves = toolpath | tp_filters.Crop(polygons)
        if not (new_moves | tp_filters.MovesOnly()):
            raise InvalidDataError("Toolpath cropping resulted in an empty toolpath")
        new_toolpath = toolpath.copy()
        new_toolpath.path = new_moves
        return new_toolpath
    else:
        raise InvalidDataError("Unknown toolpath transformation: {}".format(action))


def resolve_toolpath(ctx, name, progress=None):
    """Resolve a named toolpath definition (source + transformations)."""
    if progress is None:
        progress = ProgressReporter()
    cached = ctx.toolpath_cache.get(name)
    if cached is not None:
        return cached
    toolpath_def = ctx.project.toolpaths.get(name)
    if toolpath_def is None:
        raise InvalidDataError("Unknown toolpath: {}".format(name))
    if toolpath_def.source.type == "task":
        toolpath = generate_task_toolpath(ctx, toolpath_def.source.item, progress)
    else:
        original = resolve_toolpath(ctx, toolpath_def.source.original, progress)
        toolpath = original.copy()
    for transformation in toolpath_def.transformations:
        toolpath = _apply_toolpath_transformation(ctx, toolpath, transformation, progress)
    ctx.toolpath_cache[name] = toolpath
    return toolpath


@dataclass
class ExportResult:
    filename: str
    content: bytes
    media_type: str


def build_export_filters(settings):
    """Convert export settings into engine toolpath filters."""
    gcode = settings.gcode
    filters = []
    if gcode.safety_height is not None:
        filters.append(tp_filters.SafetyHeight(float(gcode.safety_height)))
    if gcode.plunge_feedrate is not None:
        filters.append(tp_filters.PlungeFeedrate(float(gcode.plunge_feedrate)))
    if gcode.step_width is not None:
        x, y, z = gcode.step_width.as_tuple()
        if None in (x, y, z):
            raise InvalidDataError("Export setting 'step_width' requires x, y and z values")
        filters.append(tp_filters.StepWidth({"x": float(x), "y": float(y), "z": float(z)}))
    if gcode.corner_style is not None:
        corner_style = gcode.corner_style
        filters.append(tp_filters.CornerStyle(
            corner_style.mode, float(corner_style.motion_tolerance),
            float(corner_style.naive_tolerance)))
    filters.append(tp_filters.MachineSetting("unit", gcode.unit))
    return filters


def run_export(ctx, export_name, progress=None):
    """Execute an export definition and return the resulting file."""
    if progress is None:
        progress = ProgressReporter()
    export_def = ctx.project.exports.get(export_name)
    if export_def is None:
        raise InvalidDataError("Unknown export: {}".format(export_name))
    fmt = export_def.format
    if fmt.type == FormatType.GCODE:
        generator_entry = GCODE_GENERATORS.get(fmt.dialect)
        if generator_entry is None:
            raise InvalidDataError("Unsupported GCode dialect: {}".format(fmt.dialect))
        generator_class, extension = generator_entry
        if export_def.source.type not in ("toolpath", "program"):
            raise InvalidDataError(
                "GCode export requires a 'toolpath' or 'program' source")
        export_filters = []
        if fmt.export_settings:
            settings = ctx.project.export_settings.get(fmt.export_settings)
            if settings is None:
                raise InvalidDataError("Unknown export settings: {}".format(fmt.export_settings))
            export_filters = build_export_filters(settings)
        steps = []
        for item in export_def.source.items:
            if export_def.source.type == "toolpath":
                steps.append(("toolpath", item))
                continue
            program = ctx.project.programs.get(item)
            if program is None:
                raise InvalidDataError("Unknown program: {}".format(item))
            if not program.items:
                raise InvalidDataError("Program '{}' has no toolpaths".format(item))
            if program.comment:
                steps.append(("comment", program.comment))
            for toolpath_name in program.items:
                steps.append(("toolpath", toolpath_name))
        stream = io.StringIO()
        generator = generator_class(stream, comment=fmt.comment or None)
        if export_filters:
            generator.add_filters(export_filters)
        for kind, value in steps:
            if kind == "comment":
                generator.add_comment(value)
                continue
            progress(text="Preparing toolpath '{}'".format(value), percent=0)
            toolpath = resolve_toolpath(ctx, value, progress)
            generator.add_moves(toolpath.path, toolpath.filters)
        generator.finish()
        return ExportResult(filename="{}{}".format(export_name, extension),
                            content=stream.getvalue().encode("utf-8"),
                            media_type="text/plain")
    elif fmt.type == FormatType.MODEL:
        if fmt.filetype != FileType.STL:
            raise InvalidDataError("Unsupported model export filetype: {} (expected 'stl')"
                                   .format(fmt.filetype))
        if export_def.source.type != "model":
            raise InvalidDataError("Model export requires a 'model' source")
        models = [resolve_model(ctx, name, progress).copy()
                  for name in export_def.source.items]
        combined = get_combined_model(models) if models else None
        if (combined is None) or not hasattr(combined, "triangles"):
            raise InvalidDataError("STL export requires at least one 3D model")
        exporter = STLExporter(combined, name=export_name)
        stream = io.StringIO()
        exporter.write(stream)
        return ExportResult(filename="{}.stl".format(export_name),
                            content=stream.getvalue().encode("utf-8"),
                            media_type="model/stl")
    else:
        raise InvalidDataError("Unknown export format: {}".format(fmt.type))


def _serialize_value(value):
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, (list, tuple)):
        return [_serialize_value(item) for item in value]
    return value


def serialize_step(step):
    """Serialize an engine toolpath step into a JSON-compatible dict."""
    if step.action in MOVES_LIST:
        return {"action": int(step.action), "position": [float(c) for c in step.position]}
    if step.action == MACHINE_SETTING:
        return {"action": int(step.action), "key": step.key,
                "value": _serialize_value(step.value)}
    if step.action == COMMENT:
        return {"action": int(step.action), "text": step.text}
    return {"action": int(step.action)}


def serialize_toolpath(toolpath):
    """Serialize a generated toolpath (moves + statistics) for API/storage."""
    steps = []
    move_count = 0
    for step in toolpath.get_basic_moves():
        steps.append(serialize_step(step))
        if step.action in MOVES_LIST:
            move_count += 1
    distance, duration = toolpath.get_machine_move_distance_and_time()
    stats = {
        "step_count": len(steps),
        "move_count": move_count,
        "distance": float(distance),
        "duration_minutes": float(duration),
        "bounds": {
            "min": [None if toolpath.minx is None else float(toolpath.minx),
                    None if toolpath.miny is None else float(toolpath.miny),
                    None if toolpath.minz is None else float(toolpath.minz)],
            "max": [None if toolpath.maxx is None else float(toolpath.maxx),
                    None if toolpath.maxy is None else float(toolpath.maxy),
                    None if toolpath.maxz is None else float(toolpath.maxz)],
        },
    }
    return {"moves": steps, "stats": stats}
