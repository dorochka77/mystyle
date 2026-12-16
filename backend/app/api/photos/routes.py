"""HTTP-слой фото: загрузка в два шага и выдача превью владельцу черновика."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, Request, Response, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.auth.deps import UserId, set_cookie
from app.api.deps import SettingsDep, get_photo_processor, get_photo_repo, get_storage
from app.api.limits import PHOTO_UPLOAD
from app.api.photos.media import redirect_to
from app.application.funnel import service as funnel
from app.application.photos.ports import PhotoRepo
from app.application.photos.processor import PhotoProcessor
from app.application.photos.service import (
    owned_photo,
    photo_crop,
    photo_face,
    ready_frame,
    submit_upload,
)
from app.application.photos.storage import ObjectStorage
from app.application.photos.uploads import UploadFormOut, new_upload_form
from app.domain.errors import AppError, NotFoundError
from app.domain.photos.drafts import DRAFT_COOKIE, DRAFT_COOKIE_MAX_AGE, draft_token
from app.domain.photos.entities import Photo
from app.domain.photos.status import CHECKED, PROCESSING
from app.infrastructure.alerts import safe_alert
from app.infrastructure.persistence.deps import get_session

router = APIRouter(tags=["photos"])


class FaceOut(BaseModel):
    x: int
    y: int
    w: int
    h: int


class CropOut(BaseModel):
    x: int
    y: int
    w: int
    h: int


class PhotoOut(BaseModel):
    id: uuid.UUID
    status: str
    width: int | None = None
    height: int | None = None
    reject_code: str | None = None
    face: FaceOut | None = None
    crop: CropOut | None = None

    @classmethod
    def of(cls, p: Photo) -> "PhotoOut":
        if p.status != CHECKED or p.width is None or p.height is None:
            return cls(
                id=p.id, status=p.status, width=p.width, height=p.height, reject_code=p.reject_code
            )
        f = photo_face(p)
        face = FaceOut(x=f.x, y=f.y, w=f.w, h=f.h) if f else None
        return cls(
            id=p.id,
            status=p.status,
            width=p.width,
            height=p.height,
            face=face,
            crop=CropOut(**vars(photo_crop(p))) if face else None,
        )


Repo = Annotated[PhotoRepo, Depends(get_photo_repo)]
Storage = Annotated[ObjectStorage, Depends(get_storage)]
Processor = Annotated[PhotoProcessor, Depends(get_photo_processor)]
DraftCookie = Annotated[str | None, Cookie(alias=DRAFT_COOKIE)]


def _set_draft_cookie(request: Request, response: Response, token: str) -> None:
    # Secure ставим, когда запрос пришёл по HTTPS (Caddy передаёт X-Forwarded-Proto).
    # Пока сайт открыт по IP без HTTPS, браузер не вернул бы Secure-cookie.
    response.set_cookie(
        DRAFT_COOKIE,
        token,
        max_age=DRAFT_COOKIE_MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=request.url.scheme == "https",
        path="/",
    )


def _remember_upload(
    request: Request,
    response: Response,
    session: Session,
    visitor: str | None,
) -> None:
    """Считаем посетителя, который загрузил фото. Ошибка счётчика не ломает загрузку."""
    token = funnel.visitor_token(visitor)
    set_cookie(request, response, funnel.VISITOR_COOKIE, token, funnel.VISITOR_COOKIE_MAX_AGE, True)
    if funnel.is_bot(request.headers.get("user-agent")):
        return
    try:
        funnel.record(session, funnel.token_hash(token), funnel.PHOTO_UPLOADED)
    except Exception:
        session.rollback()



def _upload_result(photo: Photo) -> str:
    if photo.status == CHECKED:
        return "фото принято"
    if photo.status == PROCESSING:
        return "фото на проверке"
    if photo.reject_code:
        return f"отказ, код {photo.reject_code}"
    return photo.status


def _alert_upload(request: Request, upload_id: uuid.UUID, result: str) -> None:
    """Сообщить владельцу, что человек загрузил фото. Сбой Telegram загрузку не ломает."""
    if funnel.is_bot(request.headers.get("user-agent")):
        return
    safe_alert(
        f"📷 Загрузил фото\nРезультат: {result}",
        dedupe=f"photo_upload:{upload_id}",
    )


class PhotoIn(BaseModel):
    upload_id: uuid.UUID


@router.post(
    "/photos/uploads", status_code=status.HTTP_201_CREATED, dependencies=[Depends(PHOTO_UPLOAD)]
)
def start_upload(
    request: Request, response: Response, storage: Storage, draft: DraftCookie = None
) -> UploadFormOut:
    """Establish the anonymous owner before upload/confirmation, including response retries."""
    _set_draft_cookie(request, response, draft_token(draft))
    return new_upload_form(storage)


@router.post("/photos", status_code=status.HTTP_201_CREATED)
def upload_photo(
    settings: SettingsDep,
    body: PhotoIn,
    request: Request,
    response: Response,
    repo: Repo,
    storage: Storage,
    processor: Processor,
    user_id: UserId,
    session: Annotated[Session, Depends(get_session)],
    draft: DraftCookie = None,
    visitor: Annotated[str | None, Cookie(alias=funnel.VISITOR_COOKIE)] = None,
) -> PhotoOut:
    """Шаг 2: API регистрирует загрузку; файл нормализует воркер, не этот запрос."""
    try:
        accepted = submit_upload(
            repo,
            storage,
            body.upload_id,
            user_id,
            draft,
            settings=settings,
            processor=processor,
        )
    except AppError as exc:
        # Нет файла или чужой черновик: человек фото не загружал.
        if exc.code not in {"photo_upload_missing", "photo_not_found"}:
            _alert_upload(request, body.upload_id, f"отказ, код {exc.code}")
        raise
    _set_draft_cookie(request, response, accepted.draft)
    _remember_upload(request, response, session, visitor)
    # Пока фото проверяет процесс разбора, итог ещё неизвестен. Его пришлёт воркер.
    if accepted.photo.status != PROCESSING:
        _alert_upload(request, body.upload_id, _upload_result(accepted.photo))
    if accepted.photo.status == PROCESSING:
        response.status_code = status.HTTP_202_ACCEPTED
    return PhotoOut.of(accepted.photo)


@router.get("/photos/{photo_id}")
def get_photo(
    photo_id: uuid.UUID, repo: Repo, user_id: UserId, draft: DraftCookie = None
) -> PhotoOut:
    return PhotoOut.of(owned_photo(repo, photo_id, draft, user_id))


@router.get("/photos/{photo_id}/image")
def get_photo_image(
    photo_id: uuid.UUID, repo: Repo, storage: Storage, user_id: UserId, draft: DraftCookie = None
) -> Response:
    photo = owned_photo(repo, photo_id, draft, user_id, ready=True)
    if photo.s3_key is None:
        raise NotFoundError("photo_not_found")
    return redirect_to(storage, photo.s3_key)


@router.get("/photos/{photo_id}/frame")
def get_photo_frame(
    photo_id: uuid.UUID, repo: Repo, storage: Storage, user_id: UserId, draft: DraftCookie = None
) -> Response:
    """Полный исходник для новых полей; старые покупки сохраняют прежний кадр."""
    return redirect_to(
        storage, ready_frame(storage, owned_photo(repo, photo_id, draft, user_id, ready=True))
    )
