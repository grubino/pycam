"""Logging helpers for the CAM engine.

The legacy PyCAM modules all call ``pycam.Utils.log.get_logger()``.  This
module provides the equivalent for the ported engine, based on the standard
library ``logging`` module.
"""

import logging

_BASE_LOGGER_NAME = "cam.engine"


def get_logger(suffix=None):
    if suffix:
        name = "%s.%s" % (_BASE_LOGGER_NAME, suffix)
    else:
        name = _BASE_LOGGER_NAME
    logger = logging.getLogger(name)
    # legacy PyCAM used a custom "debug2" level (below DEBUG)
    if not hasattr(logger, "debug2"):
        def debug2(*args, **kwargs):
            logger.log(logging.DEBUG - 1, *args, **kwargs)
        logger.debug2 = debug2
    return logger
