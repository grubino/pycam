"""Marlin 2.x GCode dialect (CNC-style use, manual tool changes).

Marlin uses ``;`` comments and ``G0/G1`` moves.  Feedrates are applied on the
following move (some Marlin builds ignore standalone ``F`` words), dwells use
``G4 S<seconds>`` and tool changes emit a comment plus ``M0`` pause.  Path
control modes are not available and are omitted.
"""

import os

import cam.engine.exporters.GCode
from cam.engine.units import LengthUnit

DEFAULT_HEADER = (
    ("G90", "absolute positioning"),
)

DEFAULT_DIGITS = 3


def _render_number(number):
    if float(number).is_integer():
        return "%d" % number
    rendered = ("%%.%df" % DEFAULT_DIGITS) % number
    return rendered.rstrip("0").rstrip(".") or "0"


class Marlin(cam.engine.exporters.GCode.BaseGenerator):

    def add_header(self):
        for command, comment in DEFAULT_HEADER:
            self.add_command(command, comment=comment)

    def add_footer(self):
        self.add_command("M5", "end program")

    def add_comment(self, comment):
        self.destination.write("; %s%s" % (comment, os.linesep))

    def add_command(self, command, comment=None):
        line = command
        if comment:
            line += " ; " + comment
        self.destination.write(line + os.linesep)

    def add_move(self, coordinates, is_rapid=False):
        components = []
        if self._get_cache("rapid_move", None) != is_rapid:
            components.append("G0" if is_rapid else "G1")
        else:
            components.append(" ")
        pending_feedrate = self._get_cache("pending_feedrate", None)
        if pending_feedrate is not None:
            components.append("F%s" % _render_number(pending_feedrate))
            self._cache["pending_feedrate"] = None
        axes = "XYZABCUVW"
        previous = self._get_cache("position", [None] * len(coordinates))
        for axis, value, last in zip(axes, coordinates, previous):
            if (last is None) or (last != value):
                components.append("%s%s" % (axis, _render_number(value)))
        command = " ".join(components)
        if command.strip():
            self.add_command(command)

    def command_feedrate(self, feedrate):
        # Marlin ignores standalone F words on some builds; apply on next move.
        self._cache["pending_feedrate"] = feedrate

    def command_select_tool(self, tool_id):
        self.add_comment("tool change: T%s" % tool_id)
        self.add_command("M0", "pause for tool change")

    def command_spindle_speed(self, speed):
        self.add_command("S%s" % _render_number(speed), "set spindle speed")

    def command_spindle_enabled(self, state):
        if state:
            self.add_command("M3", "start spindle")
        else:
            self.add_command("M5", "stop spindle")

    def command_delay(self, seconds):
        # Marlin G4 uses S for seconds (P is milliseconds).
        self.add_command("G4 S%s" % _render_number(seconds),
                         "wait for {} seconds".format(seconds))

    def command_unit(self, unit):
        if unit == LengthUnit.METRIC_MM:
            self.add_command("G21", "metric")
        elif unit == LengthUnit.IMPERIAL_INCH:
            self.add_command("G20", "imperial")
        else:
            assert False, "Invalid unit requested: {}".format(unit)

    def command_corner_style(self, extra_args):
        # Marlin has no path control modes; ignore corner style.
        return
