"""Run slow AI work after the request has finished, so saving never waits for the AI.

This uses a thread, which is enough for one server. A job queue would replace it in production.
Tests set AI_INLINE so the work runs straight away and can be checked.
"""
import logging
import threading
import time

from django.conf import settings
from django.db import close_old_connections, transaction

logger = logging.getLogger(__name__)
_running = set()


def _run(function, *args, in_thread=True):
    try:
        function(*args)
    except Exception:
        logger.exception("Background work %s failed", function.__name__)
    finally:
        if in_thread:
            close_old_connections()  # The thread opened its own database connection.
            _running.discard(threading.current_thread())


def run_after_commit(function, *args):
    """Start the work only once the change that prompted it is saved."""

    def start():
        if settings.AI_INLINE:
            _run(function, *args, in_thread=False)  # Inline work shares the request's connection.
        else:
            thread = threading.Thread(target=_run, args=(function, *args), daemon=True)
            _running.add(thread)
            thread.start()

    transaction.on_commit(start)


def finish(seconds=180):
    """Wait for work already started, up to a limit. A command calls this before it ends, or its work would be lost.

    The web server never needs it, as it keeps running.
    """
    until = time.monotonic() + seconds
    while _running and (left := until - time.monotonic()) > 0:
        next(iter(set(_running))).join(min(left, 1))
