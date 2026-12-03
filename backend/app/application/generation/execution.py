"""One request/result contract for purchased videos and administrative examples."""

from collections.abc import Callable

from app.domain.catalog.recipe import GenerationRecipe
from app.domain.generation.execution import InvalidVideoError, VideoRequest

DURATION_TOLERANCE_S = 2.0


def video_request(
    *,
    prompt: str,
    recipe: GenerationRecipe,
    duration_s: int,
    image_jpeg: bytes | None = None,
    images_jpeg: tuple[bytes, ...] = (),
    reference_video_url: str | None = None,
) -> VideoRequest:
    return VideoRequest(
        prompt=prompt,
        image_jpeg=image_jpeg,
        duration_s=duration_s,
        model=recipe.model,
        images_jpeg=images_jpeg,
        image_mode=recipe.image_mode,
        resolution=recipe.resolution,
        reference_video_url=reference_video_url,
        kind=recipe.kind,
        audio=recipe.audio,
    )


def validate_result(
    data: bytes, duration_s: int, inspect_duration: Callable[[bytes], float]
) -> None:
    actual = inspect_duration(data)
    if abs(actual - duration_s) > DURATION_TOLERANCE_S:
        raise InvalidVideoError(f"wrong_duration:{actual:.1f}")
