"""Cooperative cancellation and safe output replacement, independent of Qt."""
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
import os
import tempfile
import time


class JobCancelled(Exception):
    """The user requested interruption at a safe point."""


_event = ContextVar('job_cancel_event', default=None)


@contextmanager
def cancellation_scope(event):
    token = _event.set(event)
    try:
        yield
    finally:
        _event.reset(token)


def checkpoint():
    event = _event.get()
    if event is not None and event.is_set():
        raise JobCancelled()


def pause(seconds):
    event = _event.get()
    if event is None:
        time.sleep(seconds)
    elif event.wait(seconds):
        raise JobCancelled()


@contextmanager
def staged_file(path):
    """Keep the last successful result until the new file is complete."""
    target = Path(path)
    with tempfile.NamedTemporaryFile(dir=target.parent, prefix='.dorinha-', suffix=target.suffix,
                                     delete=False) as handle:
        tmp = Path(handle.name)
    try:
        yield tmp
        os.replace(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)


def save_text(path, text):
    with staged_file(path) as tmp:
        tmp.write_text(text, encoding='utf-8')
