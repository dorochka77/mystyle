"""Рендер анимированного баннера для роликов в соцсети (запускается вручную, один раз).

Итог — backend/app/infrastructure/generation/assets/social_banner.webm: 1080×300, VP9 с прозрачностью,
3 с по кругу, 30 к/с. Сервер только накладывает его на видео (ffmpeg), без генерации.
Нужны Pillow и шрифты Unbounded/Manrope (Google Fonts).
"""

import math
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS, FRAMES, SS = 1080, 300, 30, 90, 2  # SS — суперсэмплинг для гладких краёв
PAPER, INK, ACCENT, ON_ACCENT = (13, 12, 11), (245, 239, 230), (255, 106, 61), (20, 12, 8)
FONTS = Path("/usr/share/fonts/truetype/sand-box/google")
OUT = Path(__file__).resolve().parents[2] / "backend/app/infrastructure/generation/assets/social_banner.webm"


def font(name: str, size: int, weight: int) -> ImageFont.FreeTypeFont:
    path = next((FONTS / name).glob("*VariableFont*.ttf"))
    f = ImageFont.truetype(str(path), size * SS)
    f.set_variation_by_axes([weight])
    return f


TITLE = font("Unbounded", 54, 700)
SUB = font("Manrope", 35, 700)
PILL = font("Manrope", 33, 800)


def s(v: float) -> int:
    return round(v * SS)


def frame(i: int) -> Image.Image:
    t = i / FPS
    img = Image.new("RGBA", (W * SS, H * SS), (0, 0, 0, 0))
    # Тень и карточка.
    shadow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle(
        (s(40), s(30), s(1040), s(286)), s(46), fill=(0, 0, 0, 120)
    )
    img.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(s(14))))
    card = (s(36), s(18), s(1044), s(278))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(card, s(44), fill=(*PAPER, 222), outline=(*ACCENT, 150), width=s(3))

    # Блик: диагональная полоса проходит по карточке в первую секунду цикла.
    if t < 1.2:
        x = -300 + (t / 1.2) * 1500
        band = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(band).polygon(
            [(s(x), s(0)), (s(x + 90), s(0)), (s(x - 30), s(300)), (s(x - 120), s(300))],
            fill=(255, 255, 255, 46),
        )
        band = band.filter(ImageFilter.GaussianBlur(s(10)))
        mask = Image.new("L", img.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle(card, s(44), fill=255)
        clipped = Image.new("RGBA", img.size, (0, 0, 0, 0))
        clipped.paste(band, (0, 0), mask)
        img.alpha_composite(clipped)
        d = ImageDraw.Draw(img)

    # Смайл-логотип; на 2-й секунде подмигивает.
    cx, cy, r = 160, 148, 84
    d.ellipse((s(cx - r), s(cy - r), s(cx + r), s(cy + r)), fill=ACCENT)
    d.ellipse((s(cx - 27), s(cy - 22), s(cx - 13), s(cy - 8)), fill=ON_ACCENT)
    wink = 1.9 <= t < 2.15
    if wink:
        d.line((s(cx + 11), s(cy - 15), s(cx + 29), s(cy - 15)), fill=ON_ACCENT, width=s(6))
    else:
        d.ellipse((s(cx + 13), s(cy - 22), s(cx + 27), s(cy - 8)), fill=ON_ACCENT)
    d.arc((s(cx - 32), s(cy - 22), s(cx + 32), s(cy + 34)), 25, 155, fill=ON_ACCENT, width=s(8))

    x0 = 276
    d.text((s(x0), s(44)), "myfacevideo.ru", font=TITLE, fill=INK)
    d.text((s(x0), s(116)), "Видео со своим лицом по одному фото", font=SUB, fill=(*INK, 215))

    # Кнопка-подсказка пульсирует, стрелка подпрыгивает (период 1,5 с — цикл бесшовный).
    phase = math.sin(2 * math.pi * t / 1.5)
    label = "Ссылка в шапке профиля"
    tw = d.textlength(label, font=PILL) / SS
    pw, ph = tw + 40 + 46, 58
    grow = 1 + 0.035 * (phase + 1) / 2
    pcx, pcy = x0 + pw / 2, 206
    hw, hh = pw * grow / 2, ph * grow / 2
    glow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(glow).rounded_rectangle(
        (s(pcx - hw - 6), s(pcy - hh - 6), s(pcx + hw + 6), s(pcy + hh + 6)),
        s(hh + 6),
        fill=(*ACCENT, int(60 + 60 * (phase + 1) / 2)),
    )
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(s(10))))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((s(pcx - hw), s(pcy - hh), s(pcx + hw), s(pcy + hh)), s(hh), fill=ACCENT)
    tx = pcx - hw + 22 * grow
    d.text((s(tx), s(pcy)), label, font=PILL, fill=ON_ACCENT, anchor="lm")
    ax, ay = tx + tw + 24, pcy - 4 + 5 * phase
    d.line((s(ax), s(ay - 10), s(ax), s(ay + 12)), fill=ON_ACCENT, width=s(5))
    d.line((s(ax - 10), s(ay), s(ax), s(ay - 11)), fill=ON_ACCENT, width=s(5))
    d.line((s(ax + 10), s(ay), s(ax), s(ay - 11)), fill=ON_ACCENT, width=s(5))
    return img.resize((W, H), Image.Resampling.LANCZOS)


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for i in range(FRAMES):
            frame(i).save(Path(tmp) / f"f{i:03d}.png")
        if "--png" in sys.argv:
            frame(0).save(OUT.with_suffix(".png"))
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-framerate", str(FPS), "-i", f"{tmp}/f%03d.png",
             "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-b:v", "0", "-crf", "24",
             "-row-mt", "1", "-auto-alt-ref", "0", str(OUT)],
            check=True,
        )  # fmt: skip


if __name__ == "__main__":
    main()
