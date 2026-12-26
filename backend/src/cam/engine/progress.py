"""Progress reporting helpers for the CAM engine.

Ported from legacy ``pycam.Utils.ProgressCounter`` with the GUI/event-bus
coupling removed: callers simply pass a plain callback function.
"""


class ProgressCounter:

    def __init__(self, max_value, update_callback=None):
        if max_value <= 0:
            # prevent divide-by-zero in "get_percent"
            self.max_value = 100
        else:
            self.max_value = max_value
        self.current_value = 0
        self.update_callback = update_callback

    def increment(self, increment=1):
        self.current_value += increment
        return self.update()

    def update(self):
        if self.update_callback:
            # "True" means: "quit requested via GUI"
            return self.update_callback(percent=self.get_percent())
        else:
            return False

    def get_percent(self):
        return min(100, max(0, 100.0 * self.current_value / self.max_value))
