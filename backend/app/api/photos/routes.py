"""HTTP-слой фото: загрузка в два шага и выдача превью владельцу черновика."""

import logging
import uuid
from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, File, Form, Request, Response, UploadFile, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.auth.deps import UserId, set_cookie
from app.api.deps import SettingsDep, get_photo_processor, get_photo_repo, get_storage
from app.api.limits import PHOTO_UPLOAD, PHOTO_UPLOAD_CHUNK, PHOTO_UPLOAD_FALLBACK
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
from app.application.photos.uploads import (
    MAX_CHUNK_BYTES,
    UploadFormOut,
    assemble_upload_chunks,
    new_upload_form,
    received_upload_chunks,
    store_upload,
    store_upload_chunk,
)
from app.domain.errors import AppError, NotFoundError
from app.domain.photos.drafts import DRAFT_COOKIE, DRAFT_COOKIE_MAX_AGE, draft_token
from app.domain.photos.entities import Photo
from app.domain.photos.status import CHECKED, PROCESSING
from app.domain.photos.validation import MAX_UPLOAD_BYTES
from app.infrastructure.alerts import photo_reject_ru, safe_alert
from app.infrastructure.persistence.deps import get_session

router = APIRouter(tags=["photos"])
log = logging.getLogger(__name__)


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
        return f"отказ: {photo_reject_ru(photo.reject_code)}"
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


class UploadFileOut(BaseModel):
    upload_id: uuid.UUID


@router.post(
    "/photos/uploads/{upload_id}/file",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(PHOTO_UPLOAD_FALLBACK)],
)
def upload_file_fallback(
    upload_id: uuid.UUID,
    storage: Storage,
    file: Annotated[UploadFile, File()],
    reason: Annotated[str, Form()] = "",
    draft: DraftCookie = None,
) -> UploadFileOut:
    """Запасной шаг 1: если браузер не смог положить файл в хранилище сам (обрыв мобильной
    сети), он шлёт тот же файл сюда. Лимит размера тот же, проверку делает воркер как обычно."""
    if not draft:
        # Форму выдаёт POST /photos/uploads, он же ставит cookie черновика.
        raise NotFoundError("photo_upload_missing")
    data = file.file.read(MAX_UPLOAD_BYTES + 1)
    log.warning(
        "photo upload fallback upload_id=%s bytes=%s reason=%s",
        upload_id,
        len(data),
        reason[:80].replace("\n", " "),
    )
    store_upload(storage, upload_id, data, file.content_type)
    return UploadFileOut(upload_id=upload_id)


class UploadChunkOut(BaseModel):
    upload_id: uuid.UUID
    chunk_index: int
    total_chunks: int


class UploadChunksStatusOut(BaseModel):
    upload_id: uuid.UUID
    received: list[int]
    complete: bool


class CompleteChunksIn(BaseModel):
    total_chunks: int
    content_type: str | None = None
    reason: str = ""


@router.get("/photos/uploads/{upload_id}/chunks")
def upload_chunks_status(
    upload_id: uuid.UUID,
    total_chunks: int,
    storage: Storage,
    draft: DraftCookie = None,
) -> UploadChunksStatusOut:
    """Статус докачки по частям: какие фрагменты уже на сервере."""
    if not draft:
        raise NotFoundError("photo_upload_missing")
    received = received_upload_chunks(storage, upload_id, total_chunks)
    return UploadChunksStatusOut(
        upload_id=upload_id,
        received=received,
        complete=len(received) == total_chunks,
    )


@router.post(
    "/photos/uploads/{upload_id}/chunks/complete",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(PHOTO_UPLOAD_FALLBACK)],
)
def complete_upload_chunks(
    upload_id: uuid.UUID,
    body: CompleteChunksIn,
    storage: Storage,
    draft: DraftCookie = None,
) -> UploadFileOut:
    """Сборка загруженных фрагментов в единый файл для дальнейшей проверки воркером."""
    if not draft:
        raise NotFoundError("photo_upload_missing")
    log.warning(
        "photo chunked upload complete upload_id=%s chunks=%s reason=%s",
        upload_id,
        body.total_chunks,
        body.reason[:80].replace("\n", " "),
    )
    assemble_upload_chunks(storage, upload_id, body.total_chunks, body.content_type)
    return UploadFileOut(upload_id=upload_id)


@router.post(
    "/photos/uploads/{upload_id}/chunks/{chunk_index}",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(PHOTO_UPLOAD_CHUNK)],
)
def upload_file_chunk(
    upload_id: uuid.UUID,
    chunk_index: int,
    storage: Storage,
    file: Annotated[UploadFile, File()],
    total_chunks: Annotated[int, Form()],
    draft: DraftCookie = None,
) -> UploadChunkOut:
    """Загрузка одного фрагмента файла (докачка для медленной или нестабильной связи)."""
    if not draft:
        raise NotFoundError("photo_upload_missing")
    data = file.file.read(MAX_CHUNK_BYTES + 1)
    store_upload_chunk(storage, upload_id, chunk_index, total_chunks, data)
    return UploadChunkOut(
        upload_id=upload_id,
        chunk_index=chunk_index,
        total_chunks=total_chunks,
    )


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
    v_token = funnel.visitor_token(visitor)
    v_hash = funnel.token_hash(v_token)
    try:
        accepted = submit_upload(
            repo,
            storage,
            body.upload_id,
            user_id,
            draft,
            settings=settings,
            processor=processor,
            visitor_hash=v_hash,
        )
    except AppError as exc:
        # Нет файла или чужой черновик: человек фото не загружал.
        if exc.code not in {"photo_upload_missing", "photo_not_found"}:
            if not funnel.is_bot(request.headers.get("user-agent")):
                try:
                    funnel.record(session, v_hash, funnel.PHOTO_REJECTED, reason=exc.code)
                except Exception:
                    session.rollback()
            _alert_upload(request, body.upload_id, f"отказ: {photo_reject_ru(exc.code)}")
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
