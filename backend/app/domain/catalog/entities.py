"""Domain records, independent of persistence and delivery frameworks.

Черновик (Template) живёт в Студии и редактируется. Готовый шаблон (Product)
создаётся из загруженного примера или из успешной генерации черновика и запечатан:
видео, промпт, поля, длительность и параметры генерации не меняются. Меняются
название, описание, цена, категория витрины, порядок в ленте и активность.
"""

from datetime import datetime

from app.domain.entities import Entity


class Category(Entity):
    id: int
    name: str
    slug: str
    kind: str
    sort_order: int
    created_at: datetime


class Template(Entity):
    id: int
    slug: str
    title: str
    description: str
    prompt: str
    duration_s: int
    price_kopecks: int | None = None
    generation_config: dict[str, object] | None = None
    fields: list[dict[str, object]] | None = None
    # Необязательный пример заполнения текстовых полей покупателя.
    sample_inputs: dict[str, str] | None = None
    created_at: datetime
    updated_at: datetime


class Product(Entity):
    id: int
    slug: str
    title: str
    prompt: str
    sort_order: int
    is_active: bool
    generation_config: dict[str, object]
    description: str
    duration_s: int
    price_kopecks: int
    example_video_s3_key: str
    poster_s3_key: str
    # Настройки примера: загруженный файл или снимок удачного прогона.
    example_snapshot: dict[str, object]
    fields: list[dict[str, object]] | None = None
    category_id: int | None = None
    created_at: datetime
