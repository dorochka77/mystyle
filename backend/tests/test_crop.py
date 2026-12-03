from app.domain.photos.crop import crop_size, default_crop
from app.domain.photos.faces import Face


def test_crop_is_9_16_and_fits() -> None:
    for w, h in [(1536, 2048), (2048, 1536), (720, 1280), (2048, 2048), (1000, 3000)]:
        cw, ch = crop_size(w, h)
        assert cw <= w
        assert ch <= h
        assert abs(cw * 16 - ch * 9) <= 16


def test_landscape_crop_centers_on_face() -> None:
    c = default_crop(2048, 1536, Face(1500, 400, 200, 260, 0.9))
    assert c.x <= 1600 <= c.x + c.w  # центр лица в кадре
    assert c.x + c.w <= 2048
    assert c.h == 1536  # кадр во всю высоту
    assert -round(c.h * 0.25) <= c.y <= 0  # над головой можно добавить фон


def test_face_near_edge_is_clamped() -> None:
    c = default_crop(2048, 1536, Face(10, 10, 100, 120, 0.9))
    assert c.x == -round(c.w * 0.25)  # вышли за край не больше чем на четверть
    assert c.y == -round(c.h * 0.25)


def test_tall_photo_puts_face_in_upper_part() -> None:
    c = default_crop(1000, 3000, Face(400, 1400, 200, 200, 0.9))
    face_cy = 1500
    assert c.y < face_cy < c.y + c.h
    assert 0.3 < (face_cy - c.y) / c.h < 0.45


def test_crop_never_goes_below_photo() -> None:
    c = default_crop(1150, 1280, Face(160, 760, 416, 516, 0.9))
    assert c.y + c.h <= 1280


def test_no_face_centers() -> None:
    c = default_crop(2048, 1536, None)
    assert c.x == (2048 - c.w) // 2


def test_face_slightly_off_center_gets_centered_with_overflow() -> None:
    # Альбомное фото, лицо у левого края: кадр выходит за край, лицо по центру.
    c = default_crop(2048, 1536, Face(100, 500, 300, 380, 0.9))
    assert c.x < 0
    assert c.x + c.w // 2 == 250


def test_tiny_overflow_is_snapped_inside() -> None:
    # Фото уже 9:16, лицо чуть левее центра: не дорисовываем, кадр = всё фото.
    c = default_crop(720, 1280, Face(252, 514, 196, 259, 0.9))
    assert (c.x, c.y, c.w, c.h) == (0, 0, 720, 1280)
