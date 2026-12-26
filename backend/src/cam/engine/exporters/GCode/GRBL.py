"""GRBL 1.1 GCode dialect (3-axis CNC with manual tool changes).

GRBL supports ``;`` and ``( )`` comments, ``G0/G1``, ``G4 P<seconds>``,
``G20/G21``, ``G90``, ``M3/M5`` and ``F``/``S`` words.  Unsupported LinuxCNC
commands (tool compensation, path control modes) are omitted, and tool
changes use a program pause (``M0``) after a comment because GRBL has no
automatic tool changer.
"""

import os

import cam.engine.exporters.GCode
from cam.engine.units import LengthUnit

DEFAULT_HEADER = (
    ("G17", "XY plane"),
    ("G90", "absolute positioning"),
    ("G94", "feed rate per minute"),
)

DEFAULT_DIGITS = 3


def _render_number(number):
    if float(number).is_integer():
        return "%d" % number
    rendered = ("%%.%df" % DEFAULT_DIGITS) % number
    return rendered.rstrip("0").rstrip(".") or "0"


def _sanitize_comment(comment):
    return str(comment).replace("(", "[").replace(")", "]")


class GRBL(cam.engine.exporters.GCode.BaseGenerator):

    def add_header(self):
        for command, comment in DEFAULT_HEADER:
            self.add_command(command, comment=comment)

    def add_footer(self):
        self.add_command("M2", "end program")

    def add_comment(self, comment):
        self.destination.write("(%s)%s" % (_sanitize_comment(comment), os.linesep))

    def add_command(self, command, comment=None):
        if comment:
            self.destination.write("%s (%s)%s"
                                   % (command, _sanitize_comment(comment), os.linesep))
        else:
            self.destination.write(command + os.linesep)

    def add_move(self, coordinates, is_rapid=False):
        components = []
        if self._get_cache("rapid_move", None) != is_rapid:
            components.append("G0" if is_rapid else "G1")
        axes = "XYZABCUVW"
        previous = self._get_cache("position", [None] * len(coordinates))
        for axis, value, last in zip(axes, coordinates, previous):
            if (last is None) or (last != value):
                components.append("%s%s" % (axis, _render_number(value)))
        command = " ".join(components)
        if command.strip():
            self.add_command(command)

    def command_feedrate(self, feedrate):
        self.add_command("F%s" % _render_number(feedrate), "set feedrate")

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
        self.add_command("G4 P%s" % _render_number(seconds),
                         "wait for {} seconds".format(seconds))

    def command_unit(self, unit):
        if unit == LengthUnit.METRIC_MM:
            self.add_command("G21", "metric")
        elif unit == LengthUnit.IMPERIAL_INCH:
            self.add_command("G20", "imperial")
        else:
            assert False, "Invalid unit requested: {}".format(unit)

    def command_corner_style(self, extra_args):
        # GRBL has no continuous-path tolerance modes; ignore corner style.
        return
