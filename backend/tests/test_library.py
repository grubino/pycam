"""Feeds & speeds advisor, library presets and Phase 3 domain validation tests."""

import math

import pytest
from pydantic import ValidationError

from cam.domain import (MachineDef, MaterialDef, Size3D, StockDef, ToolDef)
from cam.errors import InvalidDataError
from cam.library import OPERATION_FACTORS, advise_feeds_speeds, get_library


def _tool(diameter=6.0, flutes=2):
    return ToolDef(shape="flat_bottom", diameter=diameter, flutes=flutes)


def _material(cutting_speed=250.0, chipload_factor=0.008):
    return MaterialDef(cutting_speed=cutting_speed, chipload_factor=chipload_factor)


def _machine(spindle_min=1000.0, spindle_max=24000.0, max_feed=3000.0):
    return MachineDef(spindle_speed_min=spindle_min, spindle_speed_max=spindle_max,
                      max_feed=max_feed)


def test_library_presets_validate_as_domain_models():
    library = get_library()
    assert library["operations"] == ["engraving", "finishing", "roughing"]
    assert "desktop_router" in library["machines"]
    assert "aluminum_6061" in library["materials"]
    for preset in library["machines"].values():
        MachineDef.model_validate(preset)
    for preset in library["materials"].values():
        MaterialDef.model_validate(preset)


def test_advisor_aluminum_on_desktop_router():
    result = advise_feeds_speeds(
        _tool(), _material(), _machine(10000, 24000, 3000), "roughing")
    expected_rpm = 1000.0 * 250.0 / (math.pi * 6.0)
    assert result["raw"]["spindle_speed"] == pytest.approx(expected_rpm, abs=0.2)
    assert result["chip_load"] == pytest.approx(0.008 * 6.0, abs=1e-6)
    expected_feed = expected_rpm * 2 * 0.048
    assert result["raw"]["feed"] == pytest.approx(expected_feed, abs=0.5)
    assert result["recommended"]["spindle_speed"] == pytest.approx(expected_rpm, abs=0.2)
    assert result["recommended"]["feed"] == pytest.approx(expected_feed, abs=0.5)
    assert result["recommended"]["plunge_feedrate"] == pytest.approx(
        expected_feed * 0.4, abs=0.5)
    assert result["recommended"]["step_down"] == pytest.approx(3.0, abs=1e-6)
    assert result["limits"]["spindle_clamped"] is False
    assert result["limits"]["feed_clamped"] is False
    assert result["warnings"] == []


def test_advisor_clamps_to_machine_limits():
    # steel on a high-speed router -> spindle raised to the 10000 rpm minimum
    steel = advise_feeds_speeds(
        _tool(), _material(80.0, 0.005), _machine(10000, 24000, 3000), "roughing")
    assert steel["limits"]["spindle_clamped"] is True
    assert steel["recommended"]["spindle_speed"] == pytest.approx(10000.0)
    chip_load = 0.005 * 6.0
    assert steel["recommended"]["feed"] == pytest.approx(10000.0 * 2 * chip_load, abs=0.5)
    assert any("minimum" in warning for warning in steel["warnings"])
    # hardwood on the same router -> feed exceeds max_feed and is clamped
    wood = advise_feeds_speeds(
        _tool(), _material(300.0, 0.02), _machine(10000, 24000, 3000), "roughing")
    assert wood["limits"]["feed_clamped"] is True
    assert wood["recommended"]["feed"] == pytest.approx(3000.0)
    assert any("maximum" in warning for warning in wood["warnings"])
    # small spindle maximum clamps down high speed recommendations
    slow = advise_feeds_speeds(
        _tool(), _material(250.0, 0.008), _machine(1000, 5000, 3000), "roughing")
    assert slow["limits"]["spindle_clamped"] is True
    assert slow["recommended"]["spindle_speed"] == pytest.approx(5000.0)


def test_advisor_operation_factors_and_errors():
    finishing = advise_feeds_speeds(_tool(), _material(), None, "finishing")
    roughing = advise_feeds_speeds(_tool(), _material(), None, "roughing")
    factor = OPERATION_FACTORS["finishing"]["chipload"]
    assert finishing["chip_load"] == pytest.approx(0.048 * factor, abs=1e-6)
    assert finishing["recommended"]["spindle_speed"] == roughing["recommended"]["spindle_speed"]
    assert finishing["recommended"]["feed"] == pytest.approx(
        roughing["recommended"]["feed"] * factor, abs=1.0)
    assert finishing["recommended"]["step_down"] == pytest.approx(6.0 * 0.25, abs=1e-6)
    assert finishing["limits"]["spindle_min"] is None
    assert finishing["limits"]["max_feed"] is None
    with pytest.raises(InvalidDataError):
        advise_feeds_speeds(_tool(), _material(), None, "polishing")


def test_phase3_domain_validation():
    with pytest.raises(ValidationError):
        Size3D(x=10, y=0, z=5)
    with pytest.raises(ValidationError):
        MachineDef(work_area={"x": -1, "y": 10, "z": 10})
    with pytest.raises(ValidationError):
        MachineDef(spindle_speed_min=100, spindle_speed_max=50)
    with pytest.raises(ValidationError):
        MachineDef(max_feed=0)
    with pytest.raises(ValidationError):
        MachineDef(rapid_feed=0)
    with pytest.raises(ValidationError):
        MachineDef(acceleration=-10)
    with pytest.raises(ValidationError):
        MachineDef(tool_change_time=-1)
    with pytest.raises(ValidationError):
        MaterialDef(cutting_speed=0)
    with pytest.raises(ValidationError):
        MaterialDef(chipload_factor=-0.1)
    with pytest.raises(ValidationError):
        ToolDef(shape="flat_bottom", diameter=6, flutes=0)
    with pytest.raises(ValidationError):
        ToolDef(shape="torus", diameter=6, toroid_radius=4)
    tool = ToolDef(shape="flat_bottom", diameter=6)
    assert tool.flutes == 2
    stock = StockDef()
    assert stock.lower.x == "10%"
    assert stock.upper.z == 2
    assert stock.specification == "margins"
