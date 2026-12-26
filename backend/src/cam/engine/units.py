"""Shared enums (ported from ``pycam.workspace``)."""

from enum import Enum


class LengthUnit(Enum):
    METRIC_MM = "metric_mm"
    IMPERIAL_INCH = "imperial_inch"
