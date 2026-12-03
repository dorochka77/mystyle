"""Historical face coordinates for paid crops; no detection for generic inputs."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Face:
    x: int
    y: int
    w: int
    h: int
    score: float
