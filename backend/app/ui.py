"""Serve the built screens from the backend, so the whole tool runs from one address.

Used by the desktop launcher. In development the Vite dev server is used instead.
Any path that is not an API call or a real file gets index.html, so the app's own
page addresses (e.g. /inventions/3) work when opened directly.
"""

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

from .config import get_settings


def mount_ui(app: FastAPI) -> None:
    @app.get("/{path:path}", include_in_schema=False)
    def serve_ui(path: str):
        if path == "api" or path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found")
        ui_dir = get_settings().ui_dir
        root = Path(ui_dir).resolve() if ui_dir else None
        if root is None or not (root / "index.html").is_file():
            raise HTTPException(status_code=404, detail="The screens are not built. Run: npm run build:desktop")

        candidate = (root / path).resolve()
        # Never serve anything outside the UI folder.
        if path and candidate.is_relative_to(root) and candidate.is_file():
            # Built assets have content hashes in their names, so they can be cached for long.
            cache = "public, max-age=31536000, immutable" if path.startswith("assets/") else "no-cache"
            return FileResponse(candidate, headers={"Cache-Control": cache})
        return FileResponse(root / "index.html", headers={"Cache-Control": "no-cache"})
