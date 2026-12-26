"""File location helpers (local files and URLs).

Minimal port of legacy ``pycam.Utils.URIHandler`` and
``pycam.Utils.locations.open_file_context``.
"""

import contextlib
import os
from urllib.parse import urlparse
from urllib.request import url2pathname, urlopen


class URIHandler:

    DEFAULT_PREFIX = "file://"

    def __init__(self, location):
        self._uri = None
        self.set_location(location)

    def __str__(self):
        if self.is_local():
            return self.get_local_path()
        else:
            return self._uri.geturl()

    def set_location(self, location):
        if isinstance(location, URIHandler):
            self._uri = location._uri
        elif not location:
            self._uri = urlparse(self.DEFAULT_PREFIX)
        else:
            location = str(location)
            self._uri = urlparse(location)
            if not self._uri.scheme:
                # always fill the "scheme" field - some functions expect this
                self._uri = urlparse(self.DEFAULT_PREFIX
                                     + os.path.realpath(os.path.abspath(location)))

    def is_local(self):
        return bool(self and (not self._uri.scheme or (self._uri.scheme == "file")))

    def get_local_path(self):
        if self.is_local():
            return self.get_path()
        else:
            return None

    def get_path(self):
        return url2pathname(self._uri.path)

    def get_url(self):
        return self._uri.geturl()

    def open(self):
        if self.is_local():
            return open(self.get_local_path(), "rb")
        else:
            return urlopen(self.get_url())

    def __bool__(self):
        return self.get_url() != self.DEFAULT_PREFIX

    __nonzero__ = __bool__

    def exists(self):
        if not self:
            return False
        elif self.is_local():
            return os.path.exists(self.get_local_path())
        else:
            try:
                handle = self.open()
                handle.close()
                return True
            except OSError:
                return False

    def __eq__(self, other):
        if hasattr(other, "split"):
            return self == URIHandler(other)
        elif self.__class__ == other.__class__:
            if self.is_local() and other.is_local():
                return self._uri.path == other._uri.path
            else:
                return self.get_url() == other.get_url()
        else:
            return hash(self) == hash(other)

    def __ne__(self, other):
        return not self == other


@contextlib.contextmanager
def open_file_context(filename, mode, is_text):
    if isinstance(filename, URIHandler):
        filename = filename.get_path()
    if filename is None:
        raise OSError("missing filename")
    if mode not in ("r", "w"):
        raise ValueError("Invalid 'mode' given: {}".format(mode))
    opened_file = open(filename, mode)
    try:
        yield opened_file
    finally:
        opened_file.close()
