"""Run slow AI work after the request has finished, so saving never waits for the AI.

This uses a thread, which is enough for one server. A job queue would replace it in production.
Tests set AI_INLINE so the work runs straight away and can be checked.
"""
import logging
import threading

from django.conf import settings
from django.db import close_old_connections, transaction

logger = logging.getLogger(__name__)


def _run(function, *args, in_thread=True):
    try:
        function(*args)
    except Exception:
        logger.exception("Background work %s failed", function.__name__)
    finally:
        if in_thread:
            close_old_connections()  # The thread opened its own database connection.


def run_after_commit(function, *args):
    """Start the work only once the change that prompted it is saved."""

    def start():
        if settings.AI_INLINE:
            _run(function, *args, in_thread=False)  # Inline work shares the request's connection.
        else:
            threading.Thread(target=_run, args=(function, *args), daemon=True).start()

    transaction.on_commit(start)
