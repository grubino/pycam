"""Pydantic domain schema for CAM projects.

Designed as a clean replacement for legacy ``pycam/workspace/data_models.py``
(and compatible with its YAML flow format for imports).  A Project document
holds all named collections: models, tools, processes, bounds, tasks,
toolpaths, export_settings and exports.
"""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field, model_validator

from cam.engine.toolpath import ToolpathPathMode
from cam.engine.toolpath.MotionGrid import (
    GridDirection, MillingStyle, PocketingType, SpiralDirection)
from cam.engine.units import LengthUnit


class ToolShape(str, Enum):
    FLAT_BOTTOM = "flat_bottom"
    BALL_NOSE = "ball_nose"
    TORUS = "torus"


class ProcessStrategy(str, Enum):
    SLICE = "slice"
    CONTOUR = "contour"
    SURFACE = "surface"
    ENGRAVE = "engrave"


class PathPattern(str, Enum):
    SPIRAL = "spiral"
    GRID = "grid"


class ModelTransformationAction(str, Enum):
    SCALE = "scale"
    SHIFT = "shift"
    ROTATE = "rotate"
    MULTIPLY_MATRIX = "multiply_matrix"
    PROJECTION = "projection"
    TOGGLE_POLYGON_DIRECTIONS = "toggle_polygon_directions"
    REVISE_POLYGON_DIRECTIONS = "revise_polygon_directions"


class ModelScaleTarget(str, Enum):
    FACTOR = "factor"
    SIZE = "size"


class PositionShiftTarget(str, Enum):
    DISTANCE = "distance"
    ALIGN_MIN = "align_min"
    ALIGN_MAX = "align_max"
    CENTER = "center"


class BoundsSpecification(str, Enum):
    ABSOLUTE = "absolute"
    MARGINS = "margins"


class ToolBoundaryMode(str, Enum):
    INSIDE = "inside"
    ALONG = "along"
    AROUND = "around"


class SupportBridgesLayout(str, Enum):
    GRID = "grid"
    DISTRIBUTED = "distributed"


class DistributionStrategy(str, Enum):
    CORNERS = "corners"
    EVENLY = "evenly"


class GCodeDialect(str, Enum):
    LINUXCNC = "linuxcnc"
    GRBL = "grbl"
    MARLIN = "marlin"


class FormatType(str, Enum):
    GCODE = "gcode"
    MODEL = "model"


class FileType(str, Enum):
    STL = "stl"


class ToolpathTransformationAction(str, Enum):
    CROP = "crop"
    CLONE = "clone"
    SHIFT = "shift"


class AxesValues(BaseModel):
    """Three optional axis values (accepts scalar, [x, y, z] or {x, y, z})."""

    x: float | None = None
    y: float | None = None
    z: float | None = None

    @model_validator(mode="before")
    @classmethod
    def _convert(cls, data):
        if isinstance(data, AxesValues):
            return data.model_dump()
        if isinstance(data, (int, float)) and not isinstance(data, bool):
            return {"x": float(data), "y": float(data), "z": float(data)}
        if isinstance(data, (list, tuple)):
            if len(data) != 3:
                raise ValueError("axes list must contain exactly 3 items")
            return {"x": data[0], "y": data[1], "z": data[2]}
        return data

    def as_tuple(self):
        return (self.x, self.y, self.z)


class PercentAxes(BaseModel):
    """Three axis values that may be percentages (e.g. "110%")."""

    x: float | str | None = None
    y: float | str | None = None
    z: float | str | None = None

    @model_validator(mode="before")
    @classmethod
    def _convert(cls, data):
        if isinstance(data, PercentAxes):
            return data.model_dump()
        if isinstance(data, (int, float)) and not isinstance(data, bool):
            return {"x": float(data), "y": float(data), "z": float(data)}
        if isinstance(data, (list, tuple)):
            if len(data) != 3:
                raise ValueError("axes list must contain exactly 3 items")
            return {"x": data[0], "y": data[1], "z": data[2]}
        return data

    def resolved(self, dimensions):
        """Resolve values into floats - percentages are relative to 'dimensions'."""
        result = []
        for value, dim in zip((self.x, self.y, self.z), dimensions):
            if value is None:
                result.append(0.0)
            elif isinstance(value, str):
                if not value.endswith("%"):
                    raise ValueError("Invalid percentage axis value: {}".format(value))
                result.append(float(value[:-1]) / 100.0 * dim)
            else:
                result.append(float(value))
        return tuple(result)


class Size3D(BaseModel):
    """Positive three-axis dimensions (e.g. a machine work area)."""

    x: float
    y: float
    z: float

    @model_validator(mode="before")
    @classmethod
    def _convert(cls, data):
        if isinstance(data, Size3D):
            return data.model_dump()
        if isinstance(data, (list, tuple)):
            if len(data) != 3:
                raise ValueError("size list must contain exactly 3 items")
            return {"x": data[0], "y": data[1], "z": data[2]}
        return data

    @model_validator(mode="after")
    def _validate(self):
        for axis in ("x", "y", "z"):
            if getattr(self, axis) <= 0:
                raise ValueError("Size '{}' must be positive".format(axis))
        return self


class Limit3D(BaseModel):
    """Lower/upper boundary limits: absolute values or relative percentages."""

    x: float | str = 0
    y: float | str = 0
    z: float | str = 0

    @model_validator(mode="before")
    @classmethod
    def _convert(cls, data):
        if isinstance(data, Limit3D):
            return data.model_dump()
        if isinstance(data, (list, tuple)):
            if len(data) != 3:
                raise ValueError("limit needs exactly three items")
            return {"x": data[0], "y": data[1], "z": data[2]}
        return data

    def resolved(self):
        """Return list of (value, is_relative) tuples."""
        result = []
        for value in (self.x, self.y, self.z):
            if isinstance(value, str):
                if not value.endswith("%"):
                    raise ValueError("Invalid percentage limit value: {}".format(value))
                result.append((float(value[:-1]) / 100.0, True))
            else:
                result.append((float(value), False))
        return result


class GridOffsets(BaseModel):
    x: list[float] = Field(default_factory=list)
    y: list[float] = Field(default_factory=list)


class GridSpec(BaseModel):
    distances: AxesValues = Field(default_factory=AxesValues)
    offsets: GridOffsets = Field(default_factory=GridOffsets)


class BridgeShape(BaseModel):
    height: float = 2.0
    width: float = 1.0
    length: float = 10.0


class ModelSource(BaseModel):
    type: str = Field(description="asset, file, copy, model or support_bridges")
    asset_id: str | None = None
    location: str | None = None
    original: str | None = None
    items: list[str] = Field(default_factory=list)
    models: list[str] = Field(default_factory=list)
    layout: SupportBridgesLayout | None = None
    distribution: DistributionStrategy | None = None
    grid: GridSpec | None = None
    shape: BridgeShape = Field(default_factory=BridgeShape)
    average_distance: float | None = None
    minimum_count: int = 3

    @model_validator(mode="after")
    def _validate(self):
        allowed = {"asset", "file", "url", "copy", "model", "support_bridges"}
        if self.type not in allowed:
            raise ValueError("Unknown model source type: {}".format(self.type))
        if (self.type == "asset") and not self.asset_id:
            raise ValueError("Model source 'asset' requires 'asset_id'")
        if (self.type in ("file", "url")) and not self.location:
            raise ValueError("Model source '{}' requires 'location'".format(self.type))
        if (self.type == "copy") and not self.original:
            raise ValueError("Model source 'copy' requires 'original'")
        if self.type == "support_bridges":
            if self.layout is None:
                self.layout = SupportBridgesLayout.GRID
            if not self.models:
                raise ValueError("Model source 'support_bridges' requires 'models'")
        return self


class ModelTransformation(BaseModel):
    action: ModelTransformationAction
    scale_target: ModelScaleTarget | None = None
    shift_target: PositionShiftTarget | None = None
    axes: AxesValues | None = None
    center: AxesValues | None = None
    vector: AxesValues | None = None
    angle: float | None = None
    matrix: list[list[float]] | None = None


class ModelDef(BaseModel):
    source: ModelSource
    transformations: list[ModelTransformation] = Field(default_factory=list)


class SpindleConfig(BaseModel):
    speed: float = 1000
    spin_up_delay: float = 0
    spin_up_enabled: bool = True


class ToolDef(BaseModel):
    shape: ToolShape
    tool_id: int = 1
    radius: float | None = None
    diameter: float | None = None
    toroid_radius: float | None = None
    height: float = 10
    feed: float = 300
    flutes: int = 2
    spindle: SpindleConfig = Field(default_factory=SpindleConfig)

    @model_validator(mode="after")
    def _validate(self):
        if self.radius is None:
            if self.diameter is None:
                raise ValueError("A tool requires either 'radius' or 'diameter'")
            self.radius = self.diameter / 2.0
        if self.diameter is None:
            self.diameter = 2.0 * self.radius
        if (self.shape == ToolShape.TORUS) and (self.toroid_radius is None):
            raise ValueError("A torus tool requires 'toroid_radius'")
        if (self.shape == ToolShape.TORUS) and (self.toroid_radius is not None):
            if self.toroid_radius <= 0 or self.toroid_radius > self.radius:
                raise ValueError("Toroid radius must be positive and not larger "
                                 "than the tool radius")
        if self.radius <= 0:
            raise ValueError("Tool radius must be positive")
        if self.flutes < 1:
            raise ValueError("Tool flutes must be at least 1")
        return self


class ProcessDef(BaseModel):
    strategy: ProcessStrategy
    milling_style: MillingStyle = MillingStyle.IGNORE
    overlap: float = 0.0
    step_down: float = 1.0
    path_pattern: PathPattern = PathPattern.GRID
    grid_direction: GridDirection = GridDirection.X
    spiral_direction: SpiralDirection = SpiralDirection.OUT
    rounded_corners: bool = True
    radius_compensation: bool = False
    trace_models: list[str] = Field(default_factory=list)
    pocketing_type: PocketingType = PocketingType.NONE


class BoundaryDef(BaseModel):
    specification: BoundsSpecification = BoundsSpecification.MARGINS
    reference_models: list[str] = Field(default_factory=list)
    lower: Limit3D = Field(default_factory=Limit3D)
    upper: Limit3D = Field(default_factory=Limit3D)
    tool_boundary: ToolBoundaryMode = ToolBoundaryMode.ALONG


class MachineDef(BaseModel):
    """CNC machine: work envelope, spindle/feed limits and post processor settings."""

    work_area: Size3D = Field(default_factory=lambda: Size3D(x=300, y=200, z=80))
    work_origin: AxesValues = Field(
        default_factory=lambda: AxesValues(x=0, y=0, z=0))
    spindle_speed_min: float = 0
    spindle_speed_max: float = 24000
    max_feed: float = 5000
    rapid_feed: float = 5000
    acceleration: float | None = None
    tool_change_time: float = 10
    dialect: GCodeDialect = GCodeDialect.LINUXCNC
    units: LengthUnit = LengthUnit.METRIC_MM
    description: str = ""

    @model_validator(mode="after")
    def _validate(self):
        if self.spindle_speed_min < 0:
            raise ValueError("Machine spindle_speed_min must not be negative")
        if self.spindle_speed_max <= 0:
            raise ValueError("Machine spindle_speed_max must be positive")
        if self.spindle_speed_min > self.spindle_speed_max:
            raise ValueError("Machine spindle_speed_min must not exceed spindle_speed_max")
        if self.max_feed <= 0:
            raise ValueError("Machine max_feed must be positive")
        if self.rapid_feed <= 0:
            raise ValueError("Machine rapid_feed must be positive")
        if self.acceleration is not None and self.acceleration <= 0:
            raise ValueError("Machine acceleration must be positive when set")
        if self.tool_change_time < 0:
            raise ValueError("Machine tool_change_time must not be negative")
        return self


class MaterialDef(BaseModel):
    """Workpiece material with base cutting data for the feeds & speeds advisor."""

    cutting_speed: float = 200.0
    chipload_factor: float = 0.01
    description: str = ""

    @model_validator(mode="after")
    def _validate(self):
        if self.cutting_speed <= 0:
            raise ValueError("Material cutting_speed must be positive")
        if self.chipload_factor <= 0:
            raise ValueError("Material chipload_factor must be positive")
        return self


class StockDef(BaseModel):
    """Workpiece stock: material reference and box definition (margins or absolute)."""

    material: str | None = None
    specification: BoundsSpecification = BoundsSpecification.MARGINS
    reference_models: list[str] = Field(default_factory=list)
    lower: Limit3D = Field(default_factory=lambda: Limit3D(x="10%", y="10%", z=0))
    upper: Limit3D = Field(default_factory=lambda: Limit3D(x="10%", y="10%", z=2))


class TaskDef(BaseModel):
    type: str = "milling"
    tool: str
    process: str
    bounds: str
    collision_models: list[str] = Field(default_factory=list)
    machine: str | None = None

    @model_validator(mode="after")
    def _validate(self):
        if self.type != "milling":
            raise ValueError("Unsupported task type: {} (expected 'milling')".format(self.type))
        return self


class ToolpathSource(BaseModel):
    type: str = Field(description="task or copy")
    item: str | None = None
    original: str | None = None

    @model_validator(mode="after")
    def _validate(self):
        if self.type == "task":
            if not self.item:
                raise ValueError("Toolpath source 'task' requires 'item'")
        elif self.type == "copy":
            if not self.original:
                raise ValueError("Toolpath source 'copy' requires 'original'")
        else:
            raise ValueError("Unknown toolpath source type: {}".format(self.type))
        return self


class ToolpathTransformation(BaseModel):
    action: ToolpathTransformationAction
    offset: PercentAxes | None = None
    clone_count: int | None = None
    lower: AxesValues | None = None
    upper: AxesValues | None = None
    shift_target: PositionShiftTarget | None = None
    axes: AxesValues | None = None
    models: list[str] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def _accept_count_alias(cls, data):
        if isinstance(data, dict) and ("count" in data) and ("clone_count" not in data):
            data = dict(data)
            data["clone_count"] = data.pop("count")
        return data


class ToolpathDef(BaseModel):
    source: ToolpathSource
    transformations: list[ToolpathTransformation] = Field(default_factory=list)


class ProgramDef(BaseModel):
    """An ordered sequence of toolpath definitions exported as one program."""

    items: list[str] = Field(default_factory=list)
    comment: str = ""

    @model_validator(mode="after")
    def _validate(self):
        for item in self.items:
            if not item or not item.strip():
                raise ValueError("Program items must be non-empty toolpath names")
        return self


class CornerStyleSettings(BaseModel):
    mode: ToolpathPathMode = ToolpathPathMode.CORNER_STYLE_OPTIMIZE_TOLERANCE
    motion_tolerance: float = 0.0
    naive_tolerance: float = 0.0


class GCodeSettings(BaseModel):
    safety_height: float | None = None
    plunge_feedrate: float | None = None
    step_width: AxesValues | None = None
    corner_style: CornerStyleSettings | None = None
    unit: LengthUnit = LengthUnit.METRIC_MM


class ExportSettingsDef(BaseModel):
    gcode: GCodeSettings = Field(default_factory=GCodeSettings)


class ExportFormat(BaseModel):
    type: FormatType = FormatType.GCODE
    dialect: GCodeDialect = GCodeDialect.LINUXCNC
    filetype: FileType | None = None
    comment: str = ""
    export_settings: str | None = None


class ExportTarget(BaseModel):
    type: str = "file"
    location: str | None = None


class ExportSource(BaseModel):
    type: str = "toolpath"
    items: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate(self):
        if self.type not in ("toolpath", "model", "program"):
            raise ValueError("Unknown export source type: {}".format(self.type))
        return self


class ExportDef(BaseModel):
    source: ExportSource
    format: ExportFormat = Field(default_factory=ExportFormat)
    target: ExportTarget = Field(default_factory=ExportTarget)


class ProjectDoc(BaseModel):
    """A complete CAM project: named collections (legacy-compatible)."""

    models: dict[str, ModelDef] = Field(default_factory=dict)
    tools: dict[str, ToolDef] = Field(default_factory=dict)
    processes: dict[str, ProcessDef] = Field(default_factory=dict)
    bounds: dict[str, BoundaryDef] = Field(default_factory=dict)
    tasks: dict[str, TaskDef] = Field(default_factory=dict)
    toolpaths: dict[str, ToolpathDef] = Field(default_factory=dict)
    programs: dict[str, ProgramDef] = Field(default_factory=dict)
    export_settings: dict[str, ExportSettingsDef] = Field(default_factory=dict)
    exports: dict[str, ExportDef] = Field(default_factory=dict)
    machines: dict[str, MachineDef] = Field(default_factory=dict)
    materials: dict[str, MaterialDef] = Field(default_factory=dict)
    stock: dict[str, StockDef] = Field(default_factory=dict)
