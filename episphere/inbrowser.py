"""EpiSphere inside a web browser, on the visitor's own reports.

The same screens and the same method as the copy on a computer, but run by the
browser itself. There is no server: a small script hands each click to this
module and shows what comes back. The reports are kept in the browser's own
storage on that computer and are never sent anywhere.
"""
from __future__ import annotations

from typing import Tuple

from .store import Store
from .web import App, ask


class Session:
    def __init__(self, path: str):
        self.path = path
        self.app = App(Store(path), inbrowser=True)
        self._seen = self.app.store.db.total_changes    # opening the file is not a change worth writing back

    def request(self, method: str, url: str, body: bytes = b"", kind: str = "") -> Tuple[int, str, str, str, bytes]:
        """Returns the status, where to go next (after a form), the kind of content, a file name (for a download) and the content."""
        if hasattr(body, "to_bytes"):   # the browser hands over its own kind of byte array
            body = body.to_bytes()
        status, headers, out = ask(self.app, method, url, bytes(body), kind)
        name = headers.get("Content-Disposition", "").partition('filename="')[2].rstrip('"')
        return status, headers.get("Location", ""), headers.get("Content-Type", ""), name, out

    def changed(self) -> bool:
        """True once after anything was saved, so the browser knows when to write its copy to disk."""
        self.app.store.db.commit()
        now = self.app.store.db.total_changes
        was, self._seen = getattr(self, "_seen", 0), now
        return now != was
