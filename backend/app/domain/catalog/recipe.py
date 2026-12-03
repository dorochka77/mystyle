"""Рецепт генерации товара. Не зависит от HTTP, ORM или инфраструктуры.

Рецепт выбирается вручную под задачу товара: модель, способ передать фото, качество и звук.
Ничего из этого не подставляется автоматически по возможностям модели.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class GenerationRecipe(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

    # video — ролик через /videos; photo — одна картинка через /images.
    kind: Literal["video", "photo"] = "video"
    model: str = Field(min_length=1, max_length=120, pattern=r"^[A-Za-z0-9_./:-]+$")
    # first_frame — фото покупателя это точный первый (и последний) кадр;
    # references — фото это образец человека для нового кадра.
    image_mode: Literal["first_frame", "references"] = "first_frame"
    # Качество из списка модели ("720p", "1080p", "2K"…); "" — модель картинок без выбора размера.
    resolution: str = Field(default="", max_length=20, pattern=r"^[A-Za-z0-9.]*$")
    # False — звук выключается параметром API (если модель это умеет).
    audio: bool = True
    # Необязательный ролик-референс (движения, сцена) — ключ в S3. Только в режиме references.
    reference_video: str | None = Field(
        default=None, max_length=80, pattern=r"^references/[0-9a-f]{32}\.mp4$"
    )
