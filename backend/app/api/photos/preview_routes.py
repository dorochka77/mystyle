"""HTTP-слой бесплатного мини-разбора: запуск, опрос готовности и выдача образа с водяным знаком."""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Cookie, Depends, Request, Response, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.auth.deps import UserId, set_cookie
from app.api.deps import (
    SettingsDep,
    get_free_preview_processor,
    get_photo_repo,
    get_storage,
)
from app.api.limits import FREE_PREVIEW, client_ip
from app.api.photos.media import redirect_to
from app.application.funnel import service as funnel
from app.application.photos.ports import PhotoRepo
from app.application.photos.service import owned_photo
from app.application.photos.storage import ObjectStorage
from app.application.razbor import free_preview as fp
from app.domain.errors import NotFoundError
from app.domain.photos.drafts import DRAFT_COOKIE
from app.infrastructure.persistence.deps import get_session
from app.infrastructure.persistence.models import FreePreview

router = APIRouter(tags=["photos"])

Repo = Annotated[PhotoRepo, Depends(get_photo_repo)]
Storage = Annotated[ObjectStorage, Depends(get_storage)]
PreviewProcessor = Annotated[fp.FreePreviewProcessor, Depends(get_free_preview_processor)]
DbSession = Annotated[Session, Depends(get_session)]
DraftCookie = Annotated[str | None, Cookie(alias=DRAFT_COOKIE)]
VisitorCookie = Annotated[str | None, Cookie(alias=funnel.VISITOR_COOKIE)]
DeviceCookie = Annotated[str | None, Cookie(alias=fp.DEVICE_COOKIE)]


class FreePreviewSwatchOut(BaseModel):
    name: str
    hex: str


class FreePreviewLookOut(BaseModel):
    cut_name: str
    cut_description: str
    shade_name: str
    shade_hex: str | None = None
    technique_name: str | None = None


class FreePreviewResultOut(BaseModel):
    face_shape_name: str
    face_shape_note: str
    color_type_name: str
    color_type_signs: str
    summary: str
    palette: list[FreePreviewSwatchOut]
    look: FreePreviewLookOut | None = None
    image_url: str | None = None


class FreePreviewOut(BaseModel):
    id: uuid.UUID
    photo_id: uuid.UUID
    status: Literal["queued", "running", "succeeded", "failed", "limited"]
    limit_reason: str | None = None
    error_code: str | None = None
    result: FreePreviewResultOut | None = None

    @classmethod
    def of(cls, row: FreePreview) -> "FreePreviewOut":
        payload = fp.build_result_payload(row, row.photo_id)
        return cls(
            id=row.id,
            photo_id=row.photo_id,
            status=row.status,  # type: ignore[arg-type]
            limit_reason=row.limit_reason,
            error_code=row.error_code,
            result=FreePreviewResultOut.model_validate(payload) if payload else None,
        )


@router.post(
    "/photos/{photo_id}/free-preview",
    dependencies=[Depends(FREE_PREVIEW)],
)
def start_free_preview(
    photo_id: uuid.UUID,
    request: Request,
    response: Response,
    settings: SettingsDep,
    repo: Repo,
    session: DbSession,
    processor: PreviewProcessor,
    user_id: UserId,
    draft: DraftCookie = None,
    visitor: VisitorCookie = None,
    device: DeviceCookie = None,
) -> FreePreviewOut:
    """Запустить бесплатный мини-разбор (текст, палитра и 1 образ с водяным знаком)."""
    photo = owned_photo(repo, photo_id, draft, user_id, ready=True)
    v_token = funnel.visitor_token(visitor)
    d_token = fp.device_token(device)
    set_cookie(request, response, funnel.VISITOR_COOKIE, v_token, funnel.VISITOR_COOKIE_MAX_AGE, True)
    set_cookie(request, response, fp.DEVICE_COOKIE, d_token, fp.DEVICE_COOKIE_MAX_AGE, True)

    row, should_enqueue = fp.request_preview(
        session,
        photo,
        visitor_hash=funnel.token_hash(v_token),
        device_hash=fp.hash_value(d_token),
        ip_hash=fp.hash_value(client_ip(request)),
        settings=settings,
    )
    if should_enqueue:
        processor.submit(row.id)
        session.refresh(row)
        if row.status in (fp.STATUS_QUEUED, fp.STATUS_RUNNING):
            response.status_code = status.HTTP_202_ACCEPTED
    return FreePreviewOut.of(row)


@router.get("/photos/{photo_id}/free-preview")
def get_free_preview(
    photo_id: uuid.UUID,
    repo: Repo,
    session: DbSession,
    user_id: UserId,
    draft: DraftCookie = None,
) -> FreePreviewOut:
    """Получить статус или готовый результат бесплатного мини-разбора."""
    owned_photo(repo, photo_id, draft, user_id, ready=True)
    row = fp.get_preview_for_photo(session, photo_id)
    if row is None:
        raise NotFoundError("free_preview_not_found")
    return FreePreviewOut.of(row)


@router.get("/photos/{photo_id}/free-preview/image")
def get_free_preview_image(
    photo_id: uuid.UUID,
    repo: Repo,
    storage: Storage,
    session: DbSession,
    user_id: UserId,
    draft: DraftCookie = None,
) -> Response:
    """Выдать картинку 1 образа с водяным знаком владельцу черновика."""
    owned_photo(repo, photo_id, draft, user_id, ready=True)
    row = fp.get_preview_for_photo(session, photo_id)
    if row is None or row.status != fp.STATUS_SUCCEEDED or not row.image_key:
        raise NotFoundError("free_preview_not_found")
    return redirect_to(storage, row.image_key)
