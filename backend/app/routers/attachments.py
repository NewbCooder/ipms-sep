"""Upload, list, download, re-tag and delete an invention's documents."""

from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Response, UploadFile
from fastapi.responses import FileResponse

from .. import schemas as s
from ..deps import apply_update, CurrentUser, DB, get_or_404, require
from ..enums import Permission as P
from ..enums import AttachmentKind
from ..models import Attachment, Invention
from ..storage import check_extension, clean_filename, content_type_for, delete_stored, save_upload, stored_path

router = APIRouter(prefix="/api", tags=["attachments"])


@router.get("/inventions/{invention_id}/attachments", response_model=list[s.AttachmentOut])
def list_attachments(invention_id: int, db: DB):
    return get_or_404(db, Invention, invention_id).attachments


@router.post("/inventions/{invention_id}/attachments", dependencies=[require(P.DOCUMENTS_MANAGE)], response_model=s.AttachmentOut, status_code=201)
def upload_attachment(
    invention_id: int,
    db: DB,
    user: CurrentUser,
    file: Annotated[UploadFile, File()],
    kind: Annotated[AttachmentKind, Form()] = AttachmentKind.OTHER,
    note: Annotated[str | None, Form()] = None,
):
    inv = get_or_404(db, Invention, invention_id)
    filename = clean_filename(file.filename)
    check_extension(filename)
    stored_name, size = save_upload(file)
    attachment = Attachment(
        kind=kind,
        filename=filename,
        stored_name=stored_name,
        content_type=content_type_for(filename),
        size_bytes=size,
        note=(note or "").strip() or None,
        uploaded_by_id=user.id,
    )
    inv.attachments.append(attachment)
    try:
        db.commit()
    except Exception:
        delete_stored([stored_name])  # don't leave an orphan file behind
        raise
    return attachment


@router.get("/attachments/{attachment_id}/download")
def download_attachment(attachment_id: int, db: DB):
    attachment = get_or_404(db, Attachment, attachment_id)
    path = stored_path(attachment.stored_name)
    if not path.exists():
        raise HTTPException(status_code=404, detail="The file is missing on the server.")
    # Always offered as a download, never shown inline in the browser.
    return FileResponse(path, media_type=attachment.content_type, filename=attachment.filename)


@router.patch("/attachments/{attachment_id}", dependencies=[require(P.DOCUMENTS_MANAGE)], response_model=s.AttachmentOut)
def update_attachment(attachment_id: int, body: s.AttachmentUpdate, db: DB):
    attachment = get_or_404(db, Attachment, attachment_id)
    apply_update(attachment, body)
    db.commit()
    return attachment


@router.delete("/attachments/{attachment_id}", dependencies=[require(P.DOCUMENTS_MANAGE)], status_code=204)
def delete_attachment(attachment_id: int, db: DB):
    attachment = get_or_404(db, Attachment, attachment_id)
    stored_name = attachment.stored_name
    db.delete(attachment)
    db.commit()
    delete_stored([stored_name])
    return Response(status_code=204)
