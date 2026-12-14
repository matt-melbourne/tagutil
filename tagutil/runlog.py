"""JSON Lines run log (SPEC section 9)."""
from __future__ import annotations

import errno
import json
import os
import sys
from datetime import datetime


def default_log_path() -> str:
    return datetime.now().strftime("tagutil-%Y%m%d-%H%M%S.log")


class RunLog:
    """One JSON object per line. The first record is a header describing the run.

    Three behaviours:
    - default: the file is created at once, header first.
    - `lazy=True`: the file is created only when the first record is written (or `force()` is
      called), so a clean run leaves no file. `path` is None until then.
    - `path=None` (`--no-log`): no file at all; each record is echoed to standard error.
    """

    def __init__(self, path: str | None, lazy: bool = False, **header):
        self.path = path
        self._fh = None
        self._header = {"started": datetime.now().isoformat(timespec="seconds"), **header}
        self._configured = path
        self.disabled = path is None
        if path is None:
            return
        if lazy:
            # Fail now, not half way through a run, if the file could not be created later.
            folder = os.path.dirname(os.path.abspath(path))
            if not os.path.isdir(folder) or not os.access(folder, os.W_OK):
                code = errno.ENOENT if not os.path.isdir(folder) else errno.EACCES
                raise OSError(code, os.strerror(code), folder)
            self.path = None
        else:
            self._open()

    def _open(self) -> None:
        self._fh = open(self._configured, "w", encoding="utf-8")
        self.path = self._configured
        self._emit("header", self._header)

    def _emit(self, type_: str, fields: dict) -> None:
        self._fh.write(json.dumps({"type": type_, **fields}, ensure_ascii=False) + "\n")

    def force(self) -> None:
        """Create the file now if it is lazy and not yet created."""
        if self._fh is None and self._configured is not None:
            self._open()

    def write(self, type_: str, **fields) -> None:
        if self._configured is None:
            path, message = fields.get("path"), fields.get("message")
            text = ": ".join(str(x) for x in (type_, path, message) if x)
            print(text, file=sys.stderr)
            return
        self.force()
        self._emit(type_, fields)

    def close(self) -> None:
        if self._fh is not None:
            self._fh.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
