"""Parallel processing helpers.

Simplified port of legacy ``pycam.Utils.threading.run_in_parallel`` (the
distributed server pool is intentionally not ported).
"""

import multiprocessing
import os


def get_process_count():
    configured = os.environ.get("CAM_MAX_CPUS")
    if configured:
        try:
            return max(1, int(configured))
        except ValueError:
            pass
    return max(1, multiprocessing.cpu_count())


def run_in_parallel(func, args_list, unordered=False, disable_multiprocessing=False,
                    callback=None):
    """Apply 'func' to every item of 'args_list', yielding results in order.

    Uses a local process pool if more than one CPU is available.  The optional
    'callback' is called before each result is yielded; returning True cancels
    the iteration.
    """
    if disable_multiprocessing or (get_process_count() <= 1):
        for arg in args_list:
            if callback and callback():
                break
            yield func(arg)
        return
    pool = multiprocessing.Pool(get_process_count())
    try:
        imap_func = pool.imap_unordered if unordered else pool.imap
        # wrap the iterator - see legacy comment about generator lifetime
        for result in imap_func(func, args_list):
            if callback and callback():
                break
            yield result
    finally:
        pool.terminate()
