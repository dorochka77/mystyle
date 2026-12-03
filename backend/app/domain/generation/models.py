"""Проверяемые возможности видеомодели, без HTTP и состояния приложения."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.domain.errors import RejectedError

ImageMode = Literal["first_frame", "references"]
ModelKind = Literal["video", "photo"]
# Кадр товара: ролик — вертикальный, картинка — 3:4 (так их показывает витрина).
VIDEO_ASPECT = "9:16"
PHOTO_ASPECT = "3:4"
PositiveInt = Annotated[int, Field(strict=True, gt=0)]


class PriceRow(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    unit: str
    variant: str | None = None
    resolution: str | None = None
    price: float


class VideoModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(min_length=1, max_length=120)
    name: str = Field(min_length=1, max_length=200)
    # video — ролик (/videos), photo — картинка (/images).
    kind: ModelKind = "video"
    durations: tuple[PositiveInt, ...]
    resolutions: tuple[str, ...]
    aspect_ratios: tuple[str, ...]
    frame_types: tuple[Literal["first_frame", "last_frame"], ...] = ()
    supports_text: bool = False
    supports_references: bool = False
    max_image_references: PositiveInt | None = None
    # Что ещё модель принимает на вход: видео (референс/исходник) и аудио.
    supports_video_input: bool = False
    supports_audio_input: bool = False
    # Кадры и референсы в одном запросе: True — с кадрами референсы игнорируются.
    frames_exclusive_with_references: bool = False
    # Входное видео оплачивается отдельно (у провайдера своя ставка).
    video_input_billed: bool = False
    # Генерирует звуковую дорожку; None — провайдер не сообщил.
    generates_audio: bool | None = None
    # Звук можно выключить параметром generate_audio: у провайдера есть цена «without_audio».
    silenceable: bool = False
    supports_seed: bool | None = None
    supported_parameters: tuple[str, ...] = ()
    # Все строки прайса провайдера как есть: единица, вариант, качество, цена ₽.
    price_rows: tuple["PriceRow", ...] = ()
    description: str = ""

    def modes(self) -> tuple[ImageMode, ...]:
        """Как модель принимает фото: первым кадром и/или образцом (референсом)."""
        out: list[ImageMode] = []
        if self.kind == "video" and "first_frame" in self.frame_types:
            out.append("first_frame")
        if self.supports_references:
            out.append("references")
        return tuple(out)

    def photo_limit(self, mode: ImageMode) -> int:
        """Сколько фото модель принимает в этом режиме; 0 — режим не умеет."""
        if mode not in self.modes():
            return 0
        if mode == "first_frame":
            return 2 if "last_frame" in self.frame_types else 1
        # Лимит не сообщён — обещаем одно фото, не больше.
        return self.max_image_references or 1

    def suitable(self) -> bool:
        """Может ли модель вообще делать наши товары: нужный кадр и вход для фото."""
        if self.kind == "video":
            return (
                bool(self.durations and self.resolutions)
                and VIDEO_ASPECT in self.aspect_ratios
                and bool(self.modes())
            )
        return PHOTO_ASPECT in self.aspect_ratios and self.supports_references

    def price_per_second(self, resolution: str, *, audio: bool = True) -> float | None:
        """₽ за секунду при этом качестве и звуке; None — провайдер считает не в секундах."""
        rows = [r for r in self.price_rows if r.unit == "second"]
        wanted = {None, "with_audio"} if audio else {"without_audio"}
        if not audio and not any(r.variant == "without_audio" for r in rows):
            return None
        for res in (resolution, None):
            for r in rows:
                if r.variant in wanted and r.resolution == res:
                    return r.price
        return None

    def check(
        self,
        *,
        duration_s: int,
        resolution: str,
        image_mode: ImageMode = "first_frame",
        photo_count: int = 1,
        reference_video: bool = False,
        audio: bool = True,
    ) -> None:
        if self.kind == "photo":
            if PHOTO_ASPECT not in self.aspect_ratios:
                raise RejectedError("model_aspect_ratio_invalid")
            if self.resolutions and resolution not in self.resolutions:
                raise RejectedError("model_resolution_invalid")
            if image_mode != "references" or not self.supports_references:
                raise RejectedError("model_references_unsupported")
            if photo_count > self.photo_limit("references"):
                raise RejectedError("model_photo_limit_exceeded")
            return
        if not self.durations or not self.resolutions or not self.aspect_ratios:
            raise RejectedError("model_capabilities_unknown")
        if duration_s not in self.durations:
            raise RejectedError("model_duration_invalid")
        if resolution not in self.resolutions:
            raise RejectedError("model_resolution_invalid")
        if VIDEO_ASPECT not in self.aspect_ratios:
            raise RejectedError("model_aspect_ratio_invalid")
        if not audio and not self.silenceable:
            raise RejectedError("model_audio_not_switchable")
        if photo_count < 0:
            raise RejectedError("photo_count_invalid")
        if reference_video:
            if not self.supports_video_input:
                raise RejectedError("model_video_unsupported")
            if photo_count and image_mode != "references":
                # С первым кадром референсы у части моделей молча игнорируются.
                raise RejectedError("reference_video_needs_references")
        if not photo_count:
            if not self.supports_text:
                raise RejectedError("model_text_unsupported")
            return
        if image_mode == "first_frame":
            if "first_frame" not in self.frame_types:
                raise RejectedError("model_first_frame_unsupported")
            # Первое фото — первый кадр, второе — последний (если модель умеет).
            if photo_count > (2 if "last_frame" in self.frame_types else 1):
                raise RejectedError("model_photo_limit_exceeded")
        else:
            if not self.supports_references:
                raise RejectedError("model_references_unsupported")
            if self.max_image_references is None and photo_count > 1:
                # Неизвестное ограничение — не разрешение обещать покупателю любое число фото.
                raise RejectedError("model_photo_limit_unknown")
            if self.max_image_references is not None and photo_count > self.max_image_references:
                raise RejectedError("model_photo_limit_exceeded")
