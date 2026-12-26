"""
Copyright 2008 Lode Leroy
Copyright 2010 Lars Kruse <devel@sumpfralle.de>

This file is part of PyCAM.

PyCAM is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

PyCAM is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with PyCAM.  If not, see <http://www.gnu.org/licenses/>.
"""

import collections

from cam.engine.locations import URIHandler
import cam.engine.log


_log = cam.engine.log.get_logger()


DetectedFileType = collections.namedtuple("DetectedFileType", ("extension", "importer", "uri"))


SUPPORTED_EXTENSIONS = ("stl", "dxf", "svg")


def detect_file_type(filename, quiet=False):
    # also accept URI input
    uri = URIHandler(filename)
    filename = uri.get_path()
    # check all listed importers
    if filename.lower().endswith(".stl"):
        import cam.engine.importers.STLImporter
        return DetectedFileType("stl", cam.engine.importers.STLImporter.import_model, uri)
    elif filename.lower().endswith(".dxf"):
        import cam.engine.importers.DXFImporter
        return DetectedFileType("dxf", cam.engine.importers.DXFImporter.import_model, uri)
    elif filename.lower().endswith(".svg"):
        import cam.engine.importers.SVGDirectImporter
        return DetectedFileType("svg", cam.engine.importers.SVGDirectImporter.import_model, uri)
    else:
        if not quiet:
            _log.error("Importers: Failed to detect the model type of '%s'. Is the file extension "
                       "(stl/dxf/svg) correct?", filename)
        return None


def import_model(filename, **kwargs):
    """Detect the file type of 'filename' and return the imported model."""
    detected = detect_file_type(filename)
    if detected is None:
        raise ValueError("Unsupported model file type: {}".format(filename))
    return detected.importer(detected.uri, **kwargs)
