"""Trava exclusiva da aba do WhatsApp (so um processo envia por vez)."""
import fcntl
from contextlib import contextmanager
from pathlib import Path

LOCK = Path(__file__).resolve().parent / ".aba.lock"


@contextmanager
def trava():
    with LOCK.open("w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)
