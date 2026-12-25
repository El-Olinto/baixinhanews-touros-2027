"""Módulo gráfico editorial do Baixinha News (1080x1920) para o vídeo de boas-vindas.

Paleta assinatura:
- Magenta/Rosa Baixinha: #E00064
- Preto Editorial Profundo: #0A060D -> #16081A
- Branco Puro: #FFFFFF
- Oráculo Pythos (Informática): #00D2FF
- Oráculo Chef Brasa (Gastronomia): #FF9F1C

Construído em Pillow + NumPy com caches em memória e supersampling 2x no X Falante
para renderização rápida em 2.200+ frames e zero overflow de tipografia.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple, Union

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageSequence

# ---------------------------------------------------------------------------
# Constantes de Tela e Marca
# ---------------------------------------------------------------------------

W = 1080
H = 1920

BRAND_PINK = "#E00064"
BRAND_PINK_HOT = "#FF2A85"
BRAND_PINK_SOFT = "#FF4D94"
BRAND_DARK = "#0A060D"
BRAND_DARK_2 = "#16081A"
BRAND_WHITE = "#FFFFFF"
BRAND_INK = "#160612"

INFO_CYAN = "#00D2FF"
GASTRO_AMBER = "#FF9F1C"

SAFE_MARGIN_X = 56
CAPTION_MAX_WIDTH = 940
CAPTION_Y_CENTER = 1575

BASE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BASE_DIR.parent
PUBLIC_ASSETS_DIR = PROJECT_ROOT / "public" / "assets"
FONTS_DIR = BASE_DIR / "assets" / "fonts"

# Curvas Bézier cúbicas oficiais do "X" extraídas de public/favicon.svg (viewBox 64x64)
_BAIXINHA_X_BEZIER_SEGS: Tuple[Tuple[Tuple[float, float], ...], ...] = (
    ((48.40, 20.08), (48.87, 16.91), (44.62, 12.87), (42.38, 14.14)),
    ((42.38, 14.14), (40.14, 15.42), (38.40, 27.71), (34.94, 27.73)),
    ((34.94, 27.73), (31.48, 27.74), (24.85, 15.51), (21.63, 14.25)),
    ((21.63, 14.25), (19.28, 13.34), (15.08, 17.22), (15.61, 20.19)),
    ((15.61, 20.19), (16.13, 23.15), (24.78, 28.06), (24.78, 32.03)),
    ((24.78, 32.03), (24.78, 35.99), (16.13, 40.99), (15.61, 43.97)),
    ((15.61, 43.97), (15.08, 46.95), (19.33, 51.04), (21.63, 49.90)),
    ((21.63, 49.90), (24.37, 48.56), (28.59, 35.90), (32.05, 35.88)),
    ((32.05, 35.88), (35.51, 35.86), (39.66, 48.46), (42.38, 49.79)),
    ((42.38, 49.79), (44.68, 50.92), (48.87, 46.64), (48.40, 43.86)),
    ((48.40, 43.86), (47.93, 41.09), (39.56, 37.11), (39.56, 33.15)),
    ((39.56, 33.15), (39.56, 29.18), (47.93, 23.24), (48.40, 20.08)),
)

# Caches em memória (garantem altíssima velocidade em 2.200+ frames)
_ASSETS_CACHE: Optional[Dict[str, object]] = None
_FONT_CACHE: Dict[Tuple[str, int], ImageFont.FreeTypeFont] = {}
_BG_BASE_CACHE: Dict[str, Image.Image] = {}
_HALFTONE_CACHE: Optional[Image.Image] = None
_STRIPE_TOP_CACHE: Optional[Image.Image] = None
_STRIPE_BOT_CACHE: Optional[Image.Image] = None
_LOGO_HEADER_CACHE: Dict[int, Image.Image] = {}
_MEDALLION_CACHE: Dict[Tuple[int, str], Tuple[Image.Image, Image.Image]] = {}
_X_POLY_CACHE: Optional[np.ndarray] = None
_ORACLE_FRAME_CACHE: Dict[Tuple[str, int, int], Image.Image] = {}
_ORACLE_MASK_CACHE: Dict[int, Image.Image] = {}
_TRANSITION_GRID_CACHE: Dict[str, np.ndarray] = {}

ColorLike = Union[str, Tuple[int, int, int], Tuple[int, int, int, int]]


# ---------------------------------------------------------------------------
# Helpers Matemáticos, Cores e Tipografia
# ---------------------------------------------------------------------------

def clamp(value: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if value < lo else (hi if value > hi else value)


def ease_out_cubic(p: float) -> float:
    p = clamp(p)
    return 1.0 - (1.0 - p) ** 3


def ease_out_back(p: float, overshoot: float = 1.70158) -> float:
    p = clamp(p)
    c3 = overshoot + 1.0
    return 1.0 + c3 * (p - 1.0) ** 3 + overshoot * (p - 1.0) ** 2


def ease_in_out_cubic(p: float) -> float:
    p = clamp(p)
    if p < 0.5:
        return 4.0 * p * p * p
    return 1.0 - ((-2.0 * p + 2.0) ** 3) / 2.0


def hex_to_rgb(h: str) -> Tuple[int, int, int]:
    """Converte '#RGB', '#RRGGBB' ou '#RRGGBBAA' para tupla RGB (0..255)."""
    s = h.strip().lstrip("#")
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    if len(s) >= 6:
        return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
    raise ValueError(f"Cor hex inválida: {h!r}")


def _to_rgba(color: ColorLike, default_alpha: int = 255) -> Tuple[int, int, int, int]:
    if isinstance(color, str):
        s = color.strip().lstrip("#")
        if len(s) == 3:
            s = "".join(ch * 2 for ch in s)
        if len(s) == 8:
            return (
                int(s[0:2], 16),
                int(s[2:4], 16),
                int(s[4:6], 16),
                int(s[6:8], 16),
            )
        r, g, b = hex_to_rgb(color)
        return (r, g, b, default_alpha)
    if len(color) == 3:
        return (int(color[0]), int(color[1]), int(color[2]), default_alpha)
    return (int(color[0]), int(color[1]), int(color[2]), int(color[3]))


def blend_rgb(
    c1: Union[str, Tuple[int, int, int]],
    c2: Union[str, Tuple[int, int, int]],
    t: float,
) -> Tuple[int, int, int]:
    """Interpola linearmente duas cores RGB (ou strings hex)."""
    r1, g1, b1 = hex_to_rgb(c1) if isinstance(c1, str) else c1[:3]
    r2, g2, b2 = hex_to_rgb(c2) if isinstance(c2, str) else c2[:3]
    k = clamp(t)
    return (
        int(round(r1 + (r2 - r1) * k)),
        int(round(g1 + (g2 - g1) * k)),
        int(round(b1 + (b2 - b1) * k)),
    )


def _contrast_text_color(bg_hex_or_rgb: Union[str, Tuple[int, int, int]]) -> Tuple[int, int, int, int]:
    r, g, b = hex_to_rgb(bg_hex_or_rgb) if isinstance(bg_hex_or_rgb, str) else bg_hex_or_rgb[:3]
    # Luminância perceptual (sRGB) -> preto profundo em ciano #00D2FF / âmbar #FF9F1C; branco em #E00064
    lum = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0
    if lum > 0.55:
        return (10, 6, 13, 255)
    return (255, 255, 255, 255)


def _resolve_font_candidates(role: str) -> List[Tuple[Path, Optional[int]]]:
    """Retorna lista ordenada de candidatos (caminho, variation_weight) para um papel tipográfico."""
    r = role.lower().strip()
    sys_m = Path("/usr/share/fonts/truetype/montserrat")
    sys_l = Path("/usr/share/fonts/truetype/liberation")
    sys_d = Path("/usr/share/fonts/truetype/dejavu")

    mapping: Dict[str, List[Tuple[Path, Optional[int]]]] = {
        "display": [
            (FONTS_DIR / "Montserrat-Black.ttf", None),
            (sys_m / "Montserrat-Black.ttf", None),
        ],
        "black": [
            (FONTS_DIR / "Montserrat-Black.ttf", None),
            (sys_m / "Montserrat-Black.ttf", None),
        ],
        "black_italic": [
            (FONTS_DIR / "Montserrat-BlackItalic.ttf", None),
            (sys_m / "Montserrat-BlackItalic.ttf", None),
            (FONTS_DIR / "Montserrat-Black.ttf", None),
        ],
        "extrabold": [
            (FONTS_DIR / "Montserrat-ExtraBold.ttf", None),
            (sys_m / "Montserrat-ExtraBold.ttf", None),
        ],
        "extrabold_italic": [
            (FONTS_DIR / "Montserrat-ExtraBoldItalic.ttf", None),
            (sys_m / "Montserrat-ExtraBoldItalic.ttf", None),
        ],
        "bold": [
            (FONTS_DIR / "Montserrat-Bold.ttf", None),
            (sys_m / "Montserrat-Bold.ttf", None),
        ],
        "semibold": [
            (FONTS_DIR / "Montserrat-SemiBold.ttf", None),
            (sys_m / "Montserrat-SemiBold.ttf", None),
        ],
        "medium": [
            (FONTS_DIR / "Montserrat-Medium.ttf", None),
            (sys_m / "Montserrat-Medium.ttf", None),
        ],
        "regular": [
            (FONTS_DIR / "Montserrat-Regular.ttf", None),
            (sys_m / "Montserrat-Regular.ttf", None),
        ],
        "serif_italic": [
            (FONTS_DIR / "PlayfairDisplay-BoldItalic.ttf", 700),
            (FONTS_DIR / "LiberationSerif-BoldItalic.ttf", None),
            (sys_l / "LiberationSerif-BoldItalic.ttf", None),
        ],
        "serif": [
            (FONTS_DIR / "PlayfairDisplay-BoldItalic.ttf", 700),
            (FONTS_DIR / "LiberationSerif-BoldItalic.ttf", None),
            (sys_l / "LiberationSerif-BoldItalic.ttf", None),
        ],
        "serif_liberation": [
            (FONTS_DIR / "LiberationSerif-BoldItalic.ttf", None),
            (sys_l / "LiberationSerif-BoldItalic.ttf", None),
        ],
        "mono": [
            (FONTS_DIR / "SpaceMono-Bold.ttf", None),
            (FONTS_DIR / "DejaVuSansMono-Bold.ttf", None),
            (sys_d / "DejaVuSansMono-Bold.ttf", None),
        ],
        "mono_alt": [
            (FONTS_DIR / "DejaVuSansMono-Bold.ttf", None),
            (sys_d / "DejaVuSansMono-Bold.ttf", None),
        ],
    }
    if r not in mapping:
        return mapping["bold"]
    return mapping[r]


def get_font(role: str, size: int) -> ImageFont.FreeTypeFont:
    """Carrega e faz cache de fontes do Baixinha News pelo papel editorial."""
    px = max(8, int(round(size)))
    key = (role.lower().strip(), px)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]

    for path, weight in _resolve_font_candidates(key[0]):
        if path.exists():
            font = ImageFont.truetype(str(path), px)
            if weight is not None:
                try:
                    font.set_variation_by_axes([weight])
                except Exception:
                    pass
            _FONT_CACHE[key] = font
            return font

    fallback = ImageFont.load_default()
    _FONT_CACHE[key] = fallback  # type: ignore[assignment]
    return fallback  # type: ignore[return-value]


def _text_width(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont) -> float:
    if not text:
        return 0.0
    try:
        return float(draw.textlength(text, font=font))
    except Exception:
        bbox = draw.textbbox((0, 0), text, font=font)
        return float(bbox[2] - bbox[0])


def wrap_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont,
    max_width: float,
) -> List[str]:
    """Quebra texto em linhas garantindo que nenhuma ultrapasse max_width (zero overflow)."""
    if not text or not text.strip():
        return []

    safe_max = max(40.0, float(max_width))
    lines: List[str] = []

    for paragraph in text.splitlines():
        words = paragraph.split()
        if not words:
            continue
        current = words[0]
        if _text_width(draw, current, font) > safe_max:
            # Quebra palavra isolada excessivamente longa por caractere
            chunk = ""
            for ch in current:
                cand = chunk + ch
                if chunk and _text_width(draw, cand, font) > safe_max:
                    lines.append(chunk)
                    chunk = ch
                else:
                    chunk = cand
            current = chunk

        for word in words[1:]:
            candidate = f"{current} {word}"
            if _text_width(draw, candidate, font) <= safe_max:
                current = candidate
            else:
                lines.append(current)
                if _text_width(draw, word, font) <= safe_max:
                    current = word
                else:
                    chunk = ""
                    for ch in word:
                        cand = chunk + ch
                        if chunk and _text_width(draw, cand, font) > safe_max:
                            lines.append(chunk)
                            chunk = ch
                        else:
                            chunk = cand
                    current = chunk
        if current:
            lines.append(current)

    return lines


# ---------------------------------------------------------------------------
# Carregamento e Preparação de Assets de Marca
# ---------------------------------------------------------------------------

def _extract_white_logo_from_pink(img: Image.Image) -> Image.Image:
    """Extrai o wordmark branco puro de logo-baixinha-news.png com alfa sub-pixel limpo."""
    rgba = np.array(img.convert("RGBA"), dtype=np.float32)
    # Fundo oficial é #E00064 -> G=0; letras são #FFFFFF -> G=255.
    # Projeção no segmento magenta -> branco elimina qualquer halo rosa nas bordas antialiasadas.
    bg = np.array([224.0, 0.0, 100.0], dtype=np.float32)
    fg = np.array([255.0, 255.0, 255.0], dtype=np.float32)
    diff = fg - bg
    denom = float(np.dot(diff, diff))
    rgb = rgba[:, :, :3]
    alpha = np.clip(np.sum((rgb - bg) * diff, axis=2) / denom, 0.0, 1.0)
    # Limpa ruído imperceptível no fundo
    alpha = np.where(alpha < 0.03, 0.0, alpha)
    alpha = np.where(alpha > 0.985, 1.0, alpha)

    out = np.zeros_like(rgba, dtype=np.uint8)
    out[:, :, 0] = 255
    out[:, :, 1] = 255
    out[:, :, 2] = 255
    out[:, :, 3] = np.clip(np.round(alpha * 255.0), 0, 255).astype(np.uint8)

    pil_out = Image.fromarray(out, mode="RGBA")
    bbox = pil_out.getbbox()
    if bbox:
        pil_out = pil_out.crop(bbox)
    return pil_out


def _trim_rgba(img: Image.Image, pad: int = 0) -> Image.Image:
    rgba = img.convert("RGBA")
    bbox = rgba.getbbox()
    if not bbox:
        return rgba
    x0 = max(0, bbox[0] - pad)
    y0 = max(0, bbox[1] - pad)
    x1 = min(rgba.width, bbox[2] + pad)
    y1 = min(rgba.height, bbox[3] + pad)
    return rgba.crop((x0, y0, x1, y1))


def _load_gif_frames(path: Path) -> List[Image.Image]:
    frames: List[Image.Image] = []
    with Image.open(path) as gif:
        for frame in ImageSequence.Iterator(gif):
            frames.append(frame.convert("RGBA").copy())
    return frames


def load_brand_assets() -> Dict[str, object]:
    """Carrega e faz cache de fontes, logos oficiais e frames dos oráculos."""
    global _ASSETS_CACHE
    if _ASSETS_CACHE is not None:
        return _ASSETS_CACHE

    logo_news_raw = Image.open(PUBLIC_ASSETS_DIR / "logo-baixinha-news.png").convert("RGBA")
    logo_news_white = _extract_white_logo_from_pink(logo_news_raw)
    logo_x_raw = Image.open(PUBLIC_ASSETS_DIR / "logo-baixinha-x.png").convert("RGBA")
    logo_x = _trim_rgba(logo_x_raw, pad=2)

    pythos_frames = _load_gif_frames(PUBLIC_ASSETS_DIR / "avatars" / "info" / "pythos_anim.gif")
    chef_brasa_frames = _load_gif_frames(PUBLIC_ASSETS_DIR / "avatars" / "gastro" / "chef_brasa_anim.gif")

    _ASSETS_CACHE = {
        "fonts_dir": FONTS_DIR,
        "get_font": get_font,
        "logo_news": logo_news_white,
        "logo_news_raw": logo_news_raw,
        "logo_x": logo_x,
        "logo_x_raw": logo_x_raw,
        "pythos_frames": pythos_frames,
        "chef_brasa_frames": chef_brasa_frames,
        "oracles": {
            "informatica": {
                "frames": pythos_frames,
                "accent": INFO_CYAN,
                "label": "PYTHOS • INFO",
            },
            "gastronomia": {
                "frames": chef_brasa_frames,
                "accent": GASTRO_AMBER,
                "label": "CHEF BRASA • GASTRO",
            },
        },
    }
    return _ASSETS_CACHE


def _get_header_logo(height: int = 54) -> Image.Image:
    h = int(height)
    if h in _LOGO_HEADER_CACHE:
        return _LOGO_HEADER_CACHE[h]
    logo = load_brand_assets()["logo_news"]
    assert isinstance(logo, Image.Image)
    aspect = logo.width / max(1, logo.height)
    target_w = int(round(h * aspect))
    resized = logo.resize((target_w, h), Image.Resampling.LANCZOS)
    _LOGO_HEADER_CACHE[h] = resized
    return resized


# ---------------------------------------------------------------------------
# Fundo Editorial Baixinha News (Cacheado em NumPy + Parallax)
# ---------------------------------------------------------------------------

def _get_bg_base(accent: str) -> Image.Image:
    key = accent.upper().strip()
    if key in _BG_BASE_CACHE:
        return _BG_BASE_CACHE[key]

    # Renderiza em 1/4 da resolução (270x480) com dithering anti-banding e escala BICUBIC.
    lw, lh = 270, 480
    yy, xx = np.mgrid[0:lh, 0:lw].astype(np.float32)
    nx = xx / (lw - 1.0)
    ny = yy / (lh - 1.0)

    c_dark = np.array(hex_to_rgb(BRAND_DARK), dtype=np.float32)
    c_dark2 = np.array(hex_to_rgb(BRAND_DARK_2), dtype=np.float32)
    c_pink = np.array(hex_to_rgb(BRAND_PINK), dtype=np.float32)
    c_acc = np.array(hex_to_rgb(key), dtype=np.float32)

    # Gradiente vertical profundo #0A060D -> #16081A -> #09050C
    mid_band = np.exp(-((ny - 0.42) / 0.42) ** 2)
    img = c_dark[None, None, :] * (1.0 - mid_band[:, :, None]) + c_dark2[None, None, :] * mid_band[:, :, None]

    # Bloom radial superior/central do accent
    d_acc = np.sqrt(((nx - 0.50) * 1.15) ** 2 + ((ny - 0.25) * 0.92) ** 2)
    g_acc = np.exp(-(d_acc ** 2) / 0.16) * 0.24
    img += (c_acc[None, None, :] - img) * g_acc[:, :, None]

    # Bloom magenta assinatura lateral direita / meio-baixo
    d_pink = np.sqrt(((nx - 0.88) * 1.25) ** 2 + ((ny - 0.62) * 0.85) ** 2)
    g_pink = np.exp(-(d_pink ** 2) / 0.17) * 0.16
    img += (c_pink[None, None, :] - img) * g_pink[:, :, None]

    # Contra-brilho sutil magenta perto do X Falante / legenda
    d_bot = np.sqrt(((nx - 0.16) * 1.35) ** 2 + ((ny - 0.83) * 1.05) ** 2)
    g_bot = np.exp(-(d_bot ** 2) / 0.14) * 0.11
    img += (c_pink[None, None, :] - img) * g_bot[:, :, None]

    # Vinheta suave nas bordas para profundidade de estúdio
    dv = np.sqrt(((nx - 0.5) * 1.9) ** 2 + ((ny - 0.5) * 1.85) ** 2)
    vig = np.clip((dv - 0.55) / 0.95, 0.0, 1.0)
    img *= (1.0 - 0.34 * (vig[:, :, None] ** 1.6))

    # Micro-dithering determinístico (elimina banding em H.264/YUV420p)
    rng = np.random.default_rng(202701)
    img += rng.uniform(-0.75, 0.75, size=img.shape).astype(np.float32)

    base_low = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8), mode="RGB")
    base = base_low.resize((W, H), Image.Resampling.BICUBIC).convert("RGBA")
    _BG_BASE_CACHE[key] = base
    return base


def _get_halftone_tile() -> Image.Image:
    """Tile editorial de halftone/grade pontilhada em baixa opacidade para parallax rápido."""
    global _HALFTONE_CACHE
    if _HALFTONE_CACHE is not None:
        return _HALFTONE_CACHE

    step = 48
    tile = Image.new("RGBA", (step, step), (0, 0, 0, 0))
    td = ImageDraw.Draw(tile)
    # Ponto principal sutil + ponto cruzado ainda menor
    td.ellipse((21, 21, 26, 26), fill=(255, 255, 255, 16))
    td.ellipse((0, 0, 3, 3), fill=(224, 0, 100, 14))

    full = Image.new("RGBA", (W + step, H + step), (0, 0, 0, 0))
    for y in range(0, H + step, step):
        for x in range(0, W + step, step):
            full.paste(tile, (x, y))
    _HALFTONE_CACHE = full
    return full


def _get_corner_stripes() -> Tuple[Image.Image, Image.Image]:
    """Faixas diagonais dinâmicas #E00064 no topo e canto inferior (estilo jornalismo pop)."""
    global _STRIPE_TOP_CACHE, _STRIPE_BOT_CACHE
    if _STRIPE_TOP_CACHE is not None and _STRIPE_BOT_CACHE is not None:
        return _STRIPE_TOP_CACHE, _STRIPE_BOT_CACHE

    pink_rgb = hex_to_rgb(BRAND_PINK)
    hot_rgb = hex_to_rgb(BRAND_PINK_HOT)

    # Faixas superiores direitas (compactas, sem invadir centro nem selo)
    top = Image.new("RGBA", (W, 290), (0, 0, 0, 0))
    dt = ImageDraw.Draw(top)
    dt.polygon([(740, -10), (805, -10), (655, 145), (590, 145)], fill=(*pink_rgb, 28))
    dt.polygon([(838, -10), (960, -10), (772, 185), (650, 185)], fill=(*pink_rgb, 42))
    dt.polygon([(995, -10), (1095, -10), (890, 200), (790, 200)], fill=(*pink_rgb, 78))
    dt.polygon([(1052, -10), (1090, -10), (1090, 118), (945, 260), (925, 260)], fill=(*hot_rgb, 24))

    # Faixas inferiores esquerdas (bem abaixo do miolo editorial)
    bot = Image.new("RGBA", (W, 280), (0, 0, 0, 0))
    db = ImageDraw.Draw(bot)
    db.polygon([(-20, 140), (190, -20), (242, -20), (-20, 182)], fill=(*pink_rgb, 30))
    db.polygon([(-20, 198), (275, -20), (350, -20), (-20, 258)], fill=(*pink_rgb, 56))
    db.polygon([(-20, 252), (165, 116), (186, 116), (-20, 272)], fill=(255, 255, 255, 24))

    _STRIPE_TOP_CACHE = top
    _STRIPE_BOT_CACHE = bot
    return top, bot


def draw_baixinha_background(
    frame_idx: int,
    t: float,
    progress_total: float = 0.0,
    accent: str = BRAND_PINK,
    scene_num: int = 1,
    total_scenes: int = 10,
    kicker_top: str = "BOAS-VINDAS • 2027.1",
) -> Image.Image:
    """Compõe o fundo editorial Baixinha News (1080x1920 RGBA) com header, progresso e rodapé."""
    canvas = _get_bg_base(accent).copy()

    # Parallax suave da grade halftone (crop PIL direto sem cópia NumPy)
    ht = _get_halftone_tile()
    ox = int((t * 14.0) % 48)
    oy = int((t * 18.0) % 48)
    crop = ht.crop((ox, oy, ox + W, oy + H))
    canvas.alpha_composite(crop)

    # Faixas diagonais dinâmicas com respiração horizontal mínima
    stripe_top, stripe_bot = _get_corner_stripes()
    drift = int(round(math.sin(t * 0.7) * 14.0))
    canvas.alpha_composite(stripe_top, (drift, 0))
    canvas.alpha_composite(stripe_bot, (-drift, H - stripe_bot.height))

    # Camada vetorial leve para barra de progresso, molduras, cabeçalho e rodapé
    draw = ImageDraw.Draw(canvas, "RGBA")
    pink_rgb = hex_to_rgb(BRAND_PINK)
    hot_rgb = hex_to_rgb(BRAND_PINK_HOT)
    soft_rgb = hex_to_rgb(BRAND_PINK_SOFT)
    acc_rgb = hex_to_rgb(accent)

    # 1. Barra de progresso superior (y = 0..10)
    prog = clamp(progress_total)
    draw.rectangle((0, 0, W, 10), fill=(255, 255, 255, 26))
    if prog > 0.0:
        px = max(10, int(round(W * prog)))
        draw.rectangle((0, 0, px, 10), fill=(*pink_rgb, 255))
        tip_x0 = max(0, px - 56)
        draw.rectangle((tip_x0, 0, px, 10), fill=(*hot_rgb, 255))
        # Micro-brilho na ponta
        draw.rectangle((max(0, px - 8), 0, px, 10), fill=(255, 255, 255, 210))

    # 2. Cabeçalho editorial compacto (y = 40..136)
    logo = _get_header_logo(height=52)
    logo_x = SAFE_MARGIN_X
    logo_y = 42
    canvas.alpha_composite(logo, (logo_x, logo_y))

    # Selo direito: IFRN TOUROS • 01/10 em Space Mono Bold dentro de borda fina
    badge_text = f"IFRN TOUROS • {int(scene_num):02d}/{int(total_scenes):02d}"
    badge_font = get_font("mono", 19)
    bt_w = _text_width(draw, badge_text, badge_font)
    dot_d = 9
    pad_l = 16
    pad_r = 17
    gap_dot = 10
    badge_w = int(round(pad_l + dot_d + gap_dot + bt_w + pad_r))
    badge_h = 42
    bx1 = W - SAFE_MARGIN_X
    bx0 = bx1 - badge_w
    by0 = 47
    by1 = by0 + badge_h

    draw.rounded_rectangle(
        (bx0, by0, bx1, by1),
        radius=21,
        fill=(10, 6, 13, 192),
        outline=(255, 255, 255, 72),
        width=2,
    )
    # Ponto vivo pulsante no selo
    pulse = 0.55 + 0.45 * math.sin(t * 4.2 + frame_idx * 0.0)
    dot_cx = bx0 + pad_l + dot_d // 2
    dot_cy = (by0 + by1) // 2
    r_glow = int(round(7 + 2 * pulse))
    draw.ellipse(
        (dot_cx - r_glow, dot_cy - r_glow, dot_cx + r_glow, dot_cy + r_glow),
        fill=(*pink_rgb, int(55 + 65 * pulse)),
    )
    draw.ellipse(
        (dot_cx - 4, dot_cy - 4, dot_cx + 4, dot_cy + 4),
        fill=(*hot_rgb, 255),
    )
    draw.text(
        (bx0 + pad_l + dot_d + gap_dot, by0 + badge_h // 2),
        badge_text,
        font=badge_font,
        fill=(255, 255, 255, 240),
        anchor="lm",
    )

    # Hairline editorial + kicker superior esquerdo compacto (y = 106..132)
    draw.line((SAFE_MARGIN_X, 108, W - SAFE_MARGIN_X, 108), fill=(255, 255, 255, 38), width=1)
    # Filete de acento vibrante à esquerda da hairline
    draw.rectangle((SAFE_MARGIN_X, 107, SAFE_MARGIN_X + 82, 110), fill=(*acc_rgb, 245))
    kicker_clean = (kicker_top or "").strip().upper()
    if kicker_clean:
        k_font = get_font("mono", 18)
        max_k_w = W - 2 * SAFE_MARGIN_X - 10
        if _text_width(draw, kicker_clean, k_font) > max_k_w:
            while len(kicker_clean) > 8 and _text_width(draw, kicker_clean + "…", k_font) > max_k_w:
                kicker_clean = kicker_clean[:-1]
            kicker_clean = kicker_clean.rstrip() + "…"
        draw.text(
            (SAFE_MARGIN_X, 129),
            kicker_clean,
            font=k_font,
            fill=(*soft_rgb, 224),
            anchor="lm",
        )

    # 3. Rodapé minimalista (y = 1805..1855)
    draw.line((SAFE_MARGIN_X, 1796, W - SAFE_MARGIN_X, 1796), fill=(255, 255, 255, 32), width=1)
    draw.rectangle((W - SAFE_MARGIN_X - 54, 1795, W - SAFE_MARGIN_X, 1798), fill=(*pink_rgb, 220))

    foot_font = get_font("mono", 19)
    fy = 1830
    draw.text(
        (SAFE_MARGIN_X, fy),
        "baixinha-touros.onrender.com",
        font=foot_font,
        fill=(255, 255, 255, 148),
        anchor="lm",
    )
    draw.text(
        (W - SAFE_MARGIN_X, fy),
        "@baixinhanews",
        font=foot_font,
        fill=(*soft_rgb, 212),
        anchor="rm",
    )

    return canvas


# ---------------------------------------------------------------------------
# O X Falante do Baixinha News (Supersampling 2x + Bézier Oficial)
# ---------------------------------------------------------------------------

def _get_x_polygon_64() -> np.ndarray:
    """Amostra densamente as curvas Bézier cúbicas do favicon.svg (viewBox 64x64)."""
    global _X_POLY_CACHE
    if _X_POLY_CACHE is not None:
        return _X_POLY_CACHE

    chunks: List[np.ndarray] = []
    n_samples = 36
    tt = np.linspace(0.0, 1.0, n_samples, endpoint=False)[:, None]
    for p0, p1, p2, p3 in _BAIXINHA_X_BEZIER_SEGS:
        a = np.asarray(p0, dtype=np.float32)
        b = np.asarray(p1, dtype=np.float32)
        c = np.asarray(p2, dtype=np.float32)
        d = np.asarray(p3, dtype=np.float32)
        pts = ((1.0 - tt) ** 3) * a + 3.0 * ((1.0 - tt) ** 2) * tt * b + 3.0 * (1.0 - tt) * (tt ** 2) * c + (tt ** 3) * d
        chunks.append(pts)
    _X_POLY_CACHE = np.vstack(chunks)
    return _X_POLY_CACHE


def _get_talking_x_medallion_2x(size_px: int, accent: str) -> Tuple[Image.Image, Image.Image]:
    """Renderiza e faz cache do medalhão circular #E00064 + X branco + máscara do X em 2x."""
    s_key = max(48, int(round(size_px / 2.0) * 2))
    key = (s_key, accent.upper().strip())
    if key in _MEDALLION_CACHE:
        return _MEDALLION_CACHE[key]

    # Renderiza internamente em 2x sobre margem de respiro para borda/glow nítidos
    s2 = s_key * 2
    pad2 = int(round(s2 * 0.08))
    dim = s2 + 2 * pad2
    base = Image.new("RGBA", (dim, dim), (0, 0, 0, 0))
    cx = dim / 2.0
    cy = dim / 2.0
    r_outer = s2 * 0.495
    border_w = max(6.0, s2 * 0.030)
    r_pink = r_outer - border_w * 0.85

    # Sombra suave e borda externa crispada branca
    shadow = Image.new("RGBA", (dim, dim), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).ellipse(
        (cx - r_outer, cy - r_outer + s2 * 0.016, cx + r_outer, cy + r_outer + s2 * 0.016),
        fill=(0, 0, 0, 120),
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=max(3.0, s2 * 0.022)))
    base.alpha_composite(shadow)

    draw = ImageDraw.Draw(base, "RGBA")
    pink_rgb = hex_to_rgb(BRAND_PINK)
    hot_rgb = hex_to_rgb(BRAND_PINK_HOT)

    # Aro branco puro ao redor do medalhão (garante destaque máximo no preto)
    draw.ellipse((cx - r_outer, cy - r_outer, cx + r_outer, cy + r_outer), fill=(255, 255, 255, 255))
    # Círculo oficial #E00064
    draw.ellipse((cx - r_pink, cy - r_pink, cx + r_pink, cy + r_pink), fill=(*pink_rgb, 255))

    # Brilho editorial 2.5D bem suave no topo do círculo rosa (mascarado)
    gloss = Image.new("RGBA", (dim, dim), (0, 0, 0, 0))
    gd = ImageDraw.Draw(gloss, "RGBA")
    gd.ellipse(
        (cx - r_pink * 0.88, cy - r_pink * 1.10, cx + r_pink * 0.88, cy - r_pink * 0.02),
        fill=(*hot_rgb, 72),
    )
    gd.ellipse(
        (cx - r_pink * 0.60, cy - r_pink * 0.90, cx + r_pink * 0.22, cy - r_pink * 0.42),
        fill=(255, 255, 255, 28),
    )
    mask = Image.new("L", (dim, dim), 0)
    ImageDraw.Draw(mask).ellipse((cx - r_pink, cy - r_pink, cx + r_pink, cy + r_pink), fill=255)
    gloss_masked = Image.new("RGBA", (dim, dim), (0, 0, 0, 0))
    gloss_masked.paste(gloss, (0, 0), mask)
    base.alpha_composite(gloss_masked)

    # Vignette sutil na metade inferior do círculo rosa para profundidade
    bot_shade = Image.new("RGBA", (dim, dim), (0, 0, 0, 0))
    ImageDraw.Draw(bot_shade).ellipse(
        (cx - r_pink * 0.96, cy + r_pink * 0.26, cx + r_pink * 0.96, cy + r_pink * 1.26),
        fill=(115, 0, 50, 62),
    )
    bot_masked = Image.new("RGBA", (dim, dim), (0, 0, 0, 0))
    bot_masked.paste(bot_shade, (0, 0), mask)
    base.alpha_composite(bot_masked)

    # Path oficial do "X" em branco puro + máscara para conter bochechas dentro do branco
    poly64 = _get_x_polygon_64()
    x_scale = (r_pink * 2.0) / 62.0 * 1.04
    origin_x = cx - 32.0 * x_scale
    origin_y = cy - 32.0 * x_scale
    pts = [(float(origin_x + px * x_scale), float(origin_y + py * x_scale)) for px, py in poly64]

    sh_pts = [(px, py + s2 * 0.010) for px, py in pts]
    sh_layer = Image.new("RGBA", (dim, dim), (0, 0, 0, 0))
    ImageDraw.Draw(sh_layer).polygon(sh_pts, fill=(100, 0, 42, 92))
    sh_layer = sh_layer.filter(ImageFilter.GaussianBlur(radius=max(1.5, s2 * 0.009)))
    base.alpha_composite(sh_layer)

    ImageDraw.Draw(base, "RGBA").polygon(pts, fill=(255, 255, 255, 255))
    x_mask = Image.new("L", (dim, dim), 0)
    ImageDraw.Draw(x_mask).polygon(pts, fill=255)

    result = (base, x_mask)
    _MEDALLION_CACHE[key] = result
    return result


def _draw_thick_arc(
    draw: ImageDraw.ImageDraw,
    pts: Sequence[Tuple[float, float]],
    color: Tuple[int, int, int, int],
    width: float,
) -> None:
    """Desenha traço arredondado suave (linha com pontas circulares)."""
    w = max(2, int(round(width)))
    r = w / 2.0
    draw.line(pts, fill=color, width=w, joint="curve")
    for px, py in (pts[0], pts[-1]):
        draw.ellipse((px - r, py - r, px + r, py + r), fill=color)


def _draw_sparkle_4pt(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    radius: float,
    fill: Tuple[int, int, int, int],
) -> None:
    inner = radius * 0.28
    pts = [
        (cx, cy - radius),
        (cx + inner, cy - inner),
        (cx + radius, cy),
        (cx + inner, cy + inner),
        (cx, cy + radius),
        (cx - inner, cy + inner),
        (cx - radius, cy),
        (cx - inner, cy - inner),
    ]
    draw.polygon(pts, fill=fill)


def _draw_talking_x_face_2x(
    img: Image.Image,
    x_mask: Image.Image,
    size_px: int,
    voice_amp: float,
    t: float,
    mood: str,
) -> None:
    """Desenha olhos, piscada, sobrancelhas, bochechas (mascaradas) e boca dentro do X branco."""
    dim = img.width
    s2 = size_px * 2
    cx = dim / 2.0
    cy = dim / 2.0
    r_outer = s2 * 0.495
    border_w = max(6.0, s2 * 0.030)
    r_pink = r_outer - border_w * 0.85
    u = (r_pink * 2.0) / 62.0 * 1.04  # unidade equivalente ao viewBox 64x64

    def vx(x64: float) -> float:
        return cx + (x64 - 32.0) * u

    def vy(y64: float) -> float:
        return cy + (y64 - 32.0) * u

    amp = clamp(voice_amp)
    m = (mood or "energetic").lower().strip()

    # Piscada natural a cada ~3.1s (duração 0.14s)
    blink_cycle = t % 3.1
    is_blinking = (2.78 <= blink_cycle <= 2.92)
    look_x = math.sin(t * 1.9) * 0.24 * u
    look_y = math.cos(t * 1.4) * 0.14 * u

    # Coordenadas refinadas 100% dentro da silhueta Bézier do favicon.svg
    eye_y = vy(29.35 - 0.15 * amp)
    eye_lx = vx(28.55)
    eye_rx = vx(36.05)
    eye_rx_rad = 1.80 * u
    eye_ry_rad = (2.18 + 0.14 * amp) * u

    # Patch local central para bochechas mascaradas + boca rápida (evita buffers dim x dim!)
    px0 = max(0, int(math.floor(vx(22.0))))
    py0 = max(0, int(math.floor(vy(29.8))))
    px1 = min(dim, int(math.ceil(vx(42.5))))
    py1 = min(dim, int(math.ceil(vy(37.2))))
    pw = px1 - px0
    ph = py1 - py0

    # Bochechinhas rosadas mascaradas pelo shape exato do X (zero vazamento no fundo rosa!)
    cheek_alpha = 115 if m != "focused" else 62
    if m == "celebrate":
        cheek_alpha = 142
    cheek_patch = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
    chd = ImageDraw.Draw(cheek_patch, "RGBA")
    cheek_rx = 1.68 * u
    cheek_ry = 0.88 * u
    cheek_y = vy(31.85) - py0
    for ch_x in (vx(26.45) - px0, vx(38.15) - px0):
        chd.ellipse(
            (ch_x - cheek_rx, cheek_y - cheek_ry, ch_x + cheek_rx, cheek_y + cheek_ry),
            fill=(255, 92, 160, cheek_alpha),
        )
    sub_x_mask = x_mask.crop((px0, py0, px1, py1))
    ch_alpha = cheek_patch.getchannel("A")
    cheek_patch.putalpha(ImageChops.multiply(ch_alpha, sub_x_mask))
    img.alpha_composite(cheek_patch, (px0, py0))

    draw = ImageDraw.Draw(img, "RGBA")
    ink = (*hex_to_rgb(BRAND_INK), 255)

    # Olhos expressivos (piscando ou abertos)
    for ex in (eye_lx, eye_rx):
        if is_blinking:
            arc_pts = [
                (ex - 1.8 * u, eye_y + 0.35 * u),
                (ex - 0.65 * u, eye_y - 0.62 * u),
                (ex + 0.65 * u, eye_y - 0.62 * u),
                (ex + 1.8 * u, eye_y + 0.35 * u),
            ]
            _draw_thick_arc(draw, arc_pts, ink, width=0.92 * u)
        elif m == "celebrate" and amp > 0.78 and math.sin(t * 9.0) > 0.72:
            arc_pts = [
                (ex - 1.8 * u, eye_y + 0.60 * u),
                (ex, eye_y - 1.10 * u),
                (ex + 1.8 * u, eye_y + 0.60 * u),
            ]
            _draw_thick_arc(draw, arc_pts, ink, width=0.92 * u)
        else:
            draw.ellipse(
                (ex - eye_rx_rad, eye_y - eye_ry_rad, ex + eye_rx_rad, eye_y + eye_ry_rad),
                fill=ink,
            )
            draw.ellipse(
                (
                    ex - eye_rx_rad * 0.55 + look_x * 0.4,
                    eye_y + eye_ry_rad * 0.14,
                    ex + eye_rx_rad * 0.55 + look_x * 0.4,
                    eye_y + eye_ry_rad * 0.78,
                ),
                fill=(136, 12, 72, 180),
            )
            gl_r = 0.74 * u
            gl_cx = ex - 0.52 * u + look_x * 0.5
            gl_cy = eye_y - 0.80 * u + look_y * 0.5
            draw.ellipse((gl_cx - gl_r, gl_cy - gl_r, gl_cx + gl_r, gl_cy + gl_r), fill=(255, 255, 255, 255))
            gl2_r = 0.32 * u
            gl2_cx = ex + 0.65 * u + look_x * 0.5
            gl2_cy = eye_y + 0.50 * u + look_y * 0.5
            draw.ellipse(
                (gl2_cx - gl2_r, gl2_cy - gl2_r, gl2_cx + gl2_r, gl2_cy + gl2_r),
                fill=(255, 255, 255, 235),
            )

    # Sobrancelhas 100% ancoradas sobre os braços superiores brancos do X (y≈25.4..26.9)
    brow_lift = 0.36 * amp
    brow_w = max(3.0, 0.82 * u)
    if m == "celebrate":
        l_pts = [(vx(25.3), vy(25.9 - brow_lift)), (vx(27.1), vy(25.0 - brow_lift)), (vx(28.9), vy(25.4 - brow_lift))]
        r_pts = [(vx(39.2), vy(25.5 - brow_lift)), (vx(40.7), vy(24.9 - brow_lift)), (vx(42.2), vy(25.8 - brow_lift))]
    elif m == "focused":
        # Determinado e confiante (sem cara de bravo!)
        l_pts = [(vx(25.6), vy(25.9 - brow_lift * 0.3)), (vx(29.2), vy(26.45 - brow_lift * 0.1))]
        r_pts = [(vx(39.0), vy(26.45 - brow_lift * 0.1)), (vx(42.0), vy(25.85 - brow_lift * 0.3))]
    elif m == "warm":
        l_pts = [(vx(25.3), vy(26.35 - brow_lift * 0.4)), (vx(27.2), vy(25.65 - brow_lift * 0.4)), (vx(29.1), vy(26.0 - brow_lift * 0.4))]
        r_pts = [(vx(39.0), vy(26.0 - brow_lift * 0.4)), (vx(40.6), vy(25.55 - brow_lift * 0.4)), (vx(42.1), vy(26.35 - brow_lift * 0.4))]
    else:  # "energetic"
        l_pts = [(vx(25.4), vy(26.25 - brow_lift)), (vx(27.2), vy(25.35 - brow_lift)), (vx(29.1), vy(25.75 - brow_lift))]
        r_pts = [(vx(39.1), vy(25.75 - brow_lift)), (vx(40.6), vy(25.25 - brow_lift)), (vx(42.2), vy(26.15 - brow_lift))]

    _draw_thick_arc(draw, l_pts, ink, width=brow_w)
    _draw_thick_arc(draw, r_pts, ink, width=brow_w)

    # Boca / sorriso expressivo no patch local da cintura inferior do X
    m_cx = vx(32.25)
    m_top = vy(32.35 - 0.12 * amp)

    if amp < 0.10:
        mw = 3.05 * u
        md = (1.35 if m != "focused" else 0.85) * u
        smile_pts = [
            (m_cx - mw, m_top + 0.15 * u),
            (m_cx - mw * 0.42, m_top + md),
            (m_cx + mw * 0.42, m_top + md),
            (m_cx + mw, m_top + 0.15 * u),
        ]
        _draw_thick_arc(draw, smile_pts, ink, width=0.86 * u)
    else:
        half_w = (2.75 + 1.05 * amp) * u
        mouth_h = (1.10 + 2.25 * amp) * u
        mx = m_cx - px0
        my = m_top - py0

        cav_mask = Image.new("L", (pw, ph), 0)
        ImageDraw.Draw(cav_mask).pieslice(
            (mx - half_w, my - mouth_h * 0.85, mx + half_w, my + mouth_h),
            start=0,
            end=180,
            fill=255,
        )
        cav = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
        cvd = ImageDraw.Draw(cav, "RGBA")
        cvd.rectangle((mx - half_w - 2, my - 2, mx + half_w + 2, my + mouth_h + 2), fill=(32, 6, 20, 255))

        t_rx = half_w * 0.68
        t_ry = mouth_h * 0.56
        t_cy = my + mouth_h * 0.86
        cvd.ellipse((mx - t_rx, t_cy - t_ry, mx + t_rx, t_cy + t_ry), fill=(224, 0, 100, 255))
        cvd.ellipse(
            (mx - t_rx * 0.78, t_cy - t_ry * 0.72, mx + t_rx * 0.78, t_cy + t_ry * 0.62),
            fill=(255, 92, 160, 255),
        )
        if amp > 0.32:
            teeth_h = min(mouth_h * 0.28, 0.70 * u)
            cvd.rounded_rectangle(
                (mx - half_w * 0.88, my - 0.12 * u, mx + half_w * 0.88, my + teeth_h),
                radius=max(2, int(round(teeth_h * 0.45))),
                fill=(255, 255, 255, 250),
            )
        cav.putalpha(cav_mask)
        img.alpha_composite(cav, (px0, py0))

        draw.arc(
            (m_cx - half_w, m_top - mouth_h * 0.85, m_cx + half_w, m_top + mouth_h),
            start=0,
            end=180,
            fill=ink,
            width=max(2, int(round(0.44 * u))),
        )
        draw.line(
            [(m_cx - half_w, m_top + 0.08 * u), (m_cx + half_w, m_top + 0.08 * u)],
            fill=ink,
            width=max(2, int(round(0.46 * u))),
        )


def draw_talking_x(
    canvas: Image.Image,
    cx: float,
    cy: float,
    size: float,
    voice_amp: float,
    t: float,
    mood: str = "energetic",
    accent: str = BRAND_PINK,
) -> Image.Image:
    """Desenha o X Falante do Baixinha News (supersampled 2x, anéis de onda, piscada e lip-sync)."""
    amp = clamp(voice_amp)
    s_base = max(48, int(round(size)))
    pink_rgb = hex_to_rgb(BRAND_PINK)
    hot_rgb = hex_to_rgb(BRAND_PINK_HOT)
    acc_rgb = hex_to_rgb(accent)
    is_custom_acc = accent.upper().strip() != BRAND_PINK

    # 1. Anéis concêntricos de onda sonora pulsando com voice_amp (em patch local rápido)
    ring_max_r = s_base * (0.86 + 0.14 * amp)
    patch_half = int(math.ceil(ring_max_r + 28))
    patch_dim = patch_half * 2
    ring_layer = Image.new("RGBA", (patch_dim, patch_dim), (0, 0, 0, 0))
    rd = ImageDraw.Draw(ring_layer, "RGBA")

    # Halo radial suave atrás do medalhão
    glow_r0 = s_base * (0.56 + 0.05 * amp)
    for frac, alpha_k in ((1.0, 14), (0.84, 24), (0.68, 38)):
        rr = glow_r0 * frac * 1.18
        rd.ellipse(
            (patch_half - rr, patch_half - rr, patch_half + rr, patch_half + rr),
            fill=(*pink_rgb, int(round(alpha_k * (0.75 + 0.65 * amp)))),
        )

    # 3 ondas expansivas em fase
    n_rings = 3
    for i in range(n_rings):
        phase = (t * (0.95 + 0.55 * amp) + i / n_rings) % 1.0
        rr = s_base * (0.51 + (0.28 + 0.16 * amp) * ease_out_cubic(phase))
        alpha = int(round((1.0 - phase) ** 1.35 * (75 + 165 * amp)))
        if alpha <= 4:
            continue
        col = hot_rgb if i == 0 else (acc_rgb if (i == 1 and is_custom_acc) else pink_rgb)
        rw = max(2, int(round((3.0 + 4.5 * amp) * (1.0 - 0.55 * phase))))
        rd.ellipse(
            (patch_half - rr, patch_half - rr, patch_half + rr, patch_half + rr),
            outline=(*col, alpha),
            width=rw,
        )

    # Micro-sparkles pop no mood "celebrate"
    if (mood or "").lower() == "celebrate":
        for k in range(4):
            ang = t * 1.1 + k * (math.pi / 2.0) + 0.55
            dist = s_base * (0.62 + 0.06 * math.sin(t * 5.0 + k))
            sx = patch_half + math.cos(ang) * dist
            sy = patch_half + math.sin(ang) * dist
            sr = s_base * (0.048 + 0.015 * math.sin(t * 6.5 + k * 1.7))
            scol = (255, 255, 255, 235) if k % 2 == 0 else (*acc_rgb, 240)
            _draw_sparkle_4pt(rd, sx, sy, sr, scol)

    canvas.alpha_composite(
        ring_layer,
        (int(round(cx - patch_half)), int(round(cy - patch_half))),
    )

    # 2. Medalhão + X oficial + rostinho em supersampling 2x
    med_base, x_mask = _get_talking_x_medallion_2x(s_base, accent)
    med = med_base.copy()
    _draw_talking_x_face_2x(med, x_mask, s_base, amp, t, mood)

    # Squash-and-stretch vertical suave + bob e rotação senoidal carismática (preserva logo circular)
    bob_y = -math.sin(t * 5.2) * (3.0 + 6.5 * amp) * (s_base / 300.0)
    rot_deg = math.sin(t * 5.0) * 3.8 * (0.65 + 0.35 * amp)
    sy_scale = 1.0 + 0.052 * amp + 0.010 * math.sin(t * 3.8)
    sx_scale = 1.0 - 0.022 * amp - 0.005 * math.sin(t * 3.8)

    # Converte de 2x para 1x com BICUBIC (nítido e ~2.5x mais rápido que LANCZOS)
    final_w = max(24, int(round((med.width / 2.0) * sx_scale)))
    final_h = max(24, int(round((med.height / 2.0) * sy_scale)))
    sprite = med.resize((final_w, final_h), Image.Resampling.BICUBIC)
    if abs(rot_deg) > 0.05:
        sprite = sprite.rotate(rot_deg, resample=Image.Resampling.BICUBIC, expand=True)

    paste_x = int(round(cx - sprite.width / 2.0))
    paste_y = int(round(cy + bob_y - sprite.height / 2.0))
    canvas.alpha_composite(sprite, (paste_x, paste_y))
    return canvas


# ---------------------------------------------------------------------------
# Cameos dos Oráculos (Pythos • Info / Chef Brasa • Gastro)
# ---------------------------------------------------------------------------

def _normalize_oracle_course(course: str) -> str:
    c = (course or "").lower().strip()
    if any(k in c for k in ("gastro", "chef", "brasa", "cozinha")):
        return "gastronomia"
    return "informatica"


def _get_squircle_mask(size: int) -> Image.Image:
    s = int(size)
    if s in _ORACLE_MASK_CACHE:
        return _ORACLE_MASK_CACHE[s]
    # Supersampling 2x só na máscara para cantos arredondados impecáveis
    s2 = s * 2
    rad2 = int(round(s2 * 0.22))
    m2 = Image.new("L", (s2, s2), 0)
    ImageDraw.Draw(m2).rounded_rectangle((0, 0, s2 - 1, s2 - 1), radius=rad2, fill=255)
    m = m2.resize((s, s), Image.Resampling.LANCZOS)
    _ORACLE_MASK_CACHE[s] = m
    return m


def _get_oracle_sprite(course_key: str, size: int, frame_idx: int) -> Image.Image:
    assets = load_brand_assets()
    oracles = assets["oracles"]
    assert isinstance(oracles, dict)
    info = oracles[course_key]
    frames: List[Image.Image] = info["frames"]
    # Anima em ~6 fps a partir de 30 fps
    idx = (int(frame_idx) // 5) % max(1, len(frames))
    cache_key = (course_key, int(size), idx)
    if cache_key in _ORACLE_FRAME_CACHE:
        return _ORACLE_FRAME_CACHE[cache_key]

    raw = frames[idx]
    sq = raw.resize((int(size), int(size)), Image.Resampling.NEAREST).convert("RGBA")
    mask = _get_squircle_mask(int(size))
    clipped = Image.new("RGBA", (int(size), int(size)), (0, 0, 0, 0))
    clipped.paste(sq, (0, 0), mask)
    _ORACLE_FRAME_CACHE[cache_key] = clipped
    return clipped


def draw_oracle_cameo(
    canvas: Image.Image,
    course: str,
    cx: float,
    cy: float,
    size: float,
    frame_idx: int,
    label: Optional[str] = None,
) -> Image.Image:
    """Desenha moldura squircle com oráculo pixel-art NEAREST animado e pílula de nome."""
    course_key = _normalize_oracle_course(course)
    assets = load_brand_assets()
    oracles = assets["oracles"]
    assert isinstance(oracles, dict)
    meta = oracles[course_key]
    acc_hex: str = meta["accent"]
    acc_rgb = hex_to_rgb(acc_hex)
    pill_text = (label if label is not None else meta["label"]).strip().upper()

    s = max(64, int(round(size)))
    radius = int(round(s * 0.22))
    x0 = int(round(cx - s / 2.0))
    y0 = int(round(cy - s / 2.0))
    x1 = x0 + s
    y1 = y0 + s

    # Glow sutil colorido atrás da moldura
    pad_g = max(18, int(round(s * 0.16)))
    g_dim = s + pad_g * 2
    glow = Image.new("RGBA", (g_dim, g_dim), (0, 0, 0, 0))
    ImageDraw.Draw(glow).rounded_rectangle(
        (pad_g - 4, pad_g - 4, pad_g + s + 4, pad_g + s + 4),
        radius=radius + 6,
        fill=(*acc_rgb, 115),
    )
    glow = glow.filter(ImageFilter.GaussianBlur(radius=max(6, int(round(s * 0.08)))))
    canvas.alpha_composite(glow, (x0 - pad_g, y0 - pad_g))

    # Sprite pixel-art NEAREST recortado em squircle
    sprite = _get_oracle_sprite(course_key, s, frame_idx)
    canvas.alpha_composite(sprite, (x0, y0))

    # Borda dupla editorial (escura interna + vibrante externa)
    border_w = max(3, min(7, int(round(s * 0.032))))
    draw_rounded_card(
        canvas,
        (x0 - 1, y0 - 1, x1 + 1, y1 + 1),
        fill=None,
        outline=(*acc_rgb, 255),
        radius=radius + 1,
        width=border_w,
    )
    draw_rounded_card(
        canvas,
        (x0 + border_w - 1, y0 + border_w - 1, x1 - border_w + 1, y1 - border_w + 1),
        fill=None,
        outline=(255, 255, 255, 55),
        radius=max(4, radius - border_w + 1),
        width=1,
    )

    # Pílula de nome limpa logo abaixo da moldura
    if pill_text:
        p_font_sz = max(14, min(20, int(round(s * 0.098))))
        p_font = get_font("mono", p_font_sz)
        tmp_draw = ImageDraw.Draw(canvas, "RGBA")
        # Garante que a pílula não fique desproporcionalmente larga
        max_pill_text_w = max(s + 96, 220)
        if _text_width(tmp_draw, pill_text, p_font) > max_pill_text_w and p_font_sz > 13:
            p_font = get_font("mono", 13)
        tw = _text_width(tmp_draw, pill_text, p_font)
        dot_d = 8
        pill_pad_x = 14
        pill_gap = 8
        pw = int(round(pill_pad_x * 2 + dot_d + pill_gap + tw))
        ph = max(28, int(round(p_font_sz + 14)))
        px0 = int(round(cx - pw / 2.0))
        py0 = y1 - ph // 3
        px1 = px0 + pw
        py1 = py0 + ph

        draw_rounded_card(
            canvas,
            (px0, py0, px1, py1),
            fill=(10, 6, 13, 238),
            outline=(*acc_rgb, 245),
            radius=ph // 2,
            width=2,
        )
        d = ImageDraw.Draw(canvas, "RGBA")
        dcy = (py0 + py1) // 2
        d.ellipse((px0 + pill_pad_x, dcy - dot_d // 2, px0 + pill_pad_x + dot_d, dcy + dot_d // 2), fill=(*acc_rgb, 255))
        d.text(
            (px0 + pill_pad_x + dot_d + pill_gap, dcy),
            pill_text,
            font=p_font,
            fill=(255, 255, 255, 250),
            anchor="lm",
        )

    return canvas


# ---------------------------------------------------------------------------
# Cards Arredondados com Transparência Real RGBA
# ---------------------------------------------------------------------------

def draw_rounded_card(
    canvas: Image.Image,
    box: Tuple[float, float, float, float],
    fill: Optional[ColorLike],
    outline: Optional[ColorLike] = None,
    radius: int = 24,
    width: int = 2,
) -> Image.Image:
    """Desenha um retângulo arredondado usando alpha_composite em patch mínimo (ultrarrápido)."""
    x0, y0, x1, y1 = [int(round(v)) for v in box]
    if x1 <= x0 or y1 <= y0:
        return canvas

    pad = max(2, int(width) + 2)
    ox0 = max(0, x0 - pad)
    oy0 = max(0, y0 - pad)
    ox1 = min(canvas.width, x1 + pad)
    oy1 = min(canvas.height, y1 + pad)
    if ox1 <= ox0 or oy1 <= oy0:
        return canvas

    patch = Image.new("RGBA", (ox1 - ox0, oy1 - oy0), (0, 0, 0, 0))
    pd = ImageDraw.Draw(patch, "RGBA")
    fill_rgba = _to_rgba(fill) if fill is not None else None
    out_rgba = _to_rgba(outline) if outline is not None else None
    max_r = max(0, min((x1 - x0) // 2, (y1 - y0) // 2))
    rad = min(int(radius), max_r)
    pd.rounded_rectangle(
        (x0 - ox0, y0 - oy0, x1 - ox0, y1 - oy0),
        radius=rad,
        fill=fill_rgba,
        outline=out_rgba,
        width=int(width) if out_rgba is not None else 0,
    )
    canvas.alpha_composite(patch, (ox0, oy0))
    return canvas


# ---------------------------------------------------------------------------
# Legenda Cinética (Safe Area Inferior + Destaque #E00064)
# ---------------------------------------------------------------------------

def draw_kinetic_caption(
    canvas: Image.Image,
    active_chunk_words: Sequence[str],
    active_word_idx: int,
    accent: str = BRAND_PINK,
    y_center: int = CAPTION_Y_CENTER,
) -> Image.Image:
    """Renderiza legenda cinética (2-4 palavras) em Montserrat-Black com palavra ativa destacada."""
    words = [str(w).strip().upper() for w in active_chunk_words if str(w).strip()]
    if not words:
        return canvas

    act_idx = int(active_word_idx)
    if act_idx < 0:
        act_idx = -1
    elif act_idx >= len(words):
        act_idx = len(words) - 1

    draw_probe = ImageDraw.Draw(canvas, "RGBA")
    pad_x = 12
    pad_y = 6
    scale_active = 1.06

    def layout_for_size(font_sz: int) -> Tuple[List[List[Tuple[int, str, float]]], ImageFont.FreeTypeFont, ImageFont.FreeTypeFont, float]:
        f_base = get_font("black", font_sz)
        f_act = get_font("black", int(round(font_sz * scale_active)))
        space_w = max(12.0, font_sz * 0.30)

        measured: List[Tuple[int, str, float]] = []
        for idx, w in enumerate(words):
            if idx == act_idx:
                ww = _text_width(draw_probe, w, f_act) + pad_x * 2 + 4
            else:
                ww = _text_width(draw_probe, w, f_base) + 4
            measured.append((idx, w, ww))

        lines: List[List[Tuple[int, str, float]]] = []
        cur: List[Tuple[int, str, float]] = []
        cur_w = 0.0
        for item in measured:
            add_w = item[2] if not cur else space_w + item[2]
            if cur and (cur_w + add_w > CAPTION_MAX_WIDTH):
                lines.append(cur)
                cur = [item]
                cur_w = item[2]
            else:
                cur.append(item)
                cur_w += add_w
        if cur:
            lines.append(cur)
        return lines, f_base, f_act, space_w

    # Tenta 52px descendo até 38px para caber confortavelmente em até 2 linhas (salvaguarda até 30px)
    chosen = None
    for sz in range(52, 37, -2):
        res = layout_for_size(sz)
        lines, _, _, space_w = res
        max_line_w = max(sum(it[2] for it in ln) + space_w * (len(ln) - 1) for ln in lines)
        if len(lines) <= 2 and max_line_w <= CAPTION_MAX_WIDTH:
            chosen = (sz, res)
            break
    if chosen is None:
        for sz in range(36, 29, -2):
            res = layout_for_size(sz)
            lines, _, _, space_w = res
            max_line_w = max(sum(it[2] for it in ln) + space_w * (len(ln) - 1) for ln in lines)
            if len(lines) <= 2 and max_line_w <= CAPTION_MAX_WIDTH:
                chosen = (sz, res)
                break
        if chosen is None:
            chosen = (30, layout_for_size(30))

    font_sz, (lines, f_base, f_act, space_w) = chosen
    line_step = int(round(font_sz * 1.44))
    total_h = (len(lines) - 1) * line_step
    first_cy = int(round(y_center - total_h / 2.0))

    acc_rgb = hex_to_rgb(accent)
    act_text_rgba = _contrast_text_color(acc_rgb)
    stroke_w = max(4, int(round(font_sz * 0.115)))

    # Camada local da legenda (com margem para sombra e stroke)
    y_top = max(0, first_cy - font_sz - 28)
    y_bot = min(H, first_cy + total_h + font_sz + 32)
    layer_h = max(10, y_bot - y_top)
    shadow_layer = Image.new("RGBA", (W, layer_h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow_layer, "RGBA")
    fg_layer = Image.new("RGBA", (W, layer_h), (0, 0, 0, 0))
    fd = ImageDraw.Draw(fg_layer, "RGBA")

    for l_idx, line in enumerate(lines):
        line_w = sum(it[2] for it in line) + space_w * (len(line) - 1)
        x_cursor = (W - line_w) / 2.0
        ly = (first_cy + l_idx * line_step) - y_top

        for idx, word, ww in line:
            if idx == act_idx:
                raw_tw = _text_width(draw_probe, word, f_act)
                bx0 = int(round(x_cursor + (ww - (raw_tw + pad_x * 2)) / 2.0))
                bx1 = int(round(bx0 + raw_tw + pad_x * 2))
                box_h = int(round(font_sz * scale_active + pad_y * 2 + 16))
                by0 = int(round(ly - box_h / 2.0))
                by1 = by0 + box_h

                # Sombra da caixa destacada
                sd.rounded_rectangle(
                    (bx0 + 2, by0 + 6, bx1 + 2, by1 + 6),
                    radius=10,
                    fill=(0, 0, 0, 175),
                )
                # Caixa sólida #E00064 (ou accent) com cantos 10px
                fd.rounded_rectangle(
                    (bx0, by0, bx1, by1),
                    radius=10,
                    fill=(*acc_rgb, 255),
                )
                # Sutil fio de luz superior na caixa para acabamento editorial
                fd.rounded_rectangle(
                    (bx0 + 2, by0 + 1, bx1 - 2, by0 + 4),
                    radius=3,
                    fill=(255, 255, 255, 58),
                )
                # Texto da palavra ativa com contraste garantido e folga para acentos
                tx = (bx0 + bx1) / 2.0
                if act_text_rgba[0] > 200:
                    fd.text(
                        (tx, ly + 1),
                        word,
                        font=f_act,
                        fill=act_text_rgba,
                        anchor="mm",
                        stroke_width=2,
                        stroke_fill=(0, 0, 0, 80),
                    )
                else:
                    fd.text(
                        (tx, ly + 1),
                        word,
                        font=f_act,
                        fill=act_text_rgba,
                        anchor="mm",
                    )
            else:
                tx = x_cursor + ww / 2.0
                # Sombra suave projetada
                sd.text(
                    (tx + 2, ly + 5),
                    word,
                    font=f_base,
                    fill=(0, 0, 0, 170),
                    anchor="mm",
                    stroke_width=stroke_w,
                    stroke_fill=(0, 0, 0, 170),
                )
                # Contorno preto espesso + branco editorial nítido
                fd.text(
                    (tx, ly),
                    word,
                    font=f_base,
                    fill=(255, 255, 255, 236),
                    anchor="mm",
                    stroke_width=stroke_w,
                    stroke_fill=(10, 6, 13, 245),
                )
            x_cursor += ww + space_w

    shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(radius=4.5))
    canvas.alpha_composite(shadow_layer, (0, y_top))
    canvas.alpha_composite(fg_layer, (0, y_top))
    return canvas


# ---------------------------------------------------------------------------
# Transições Cinematográficas (NumPy + Pillow Rápido)
# ---------------------------------------------------------------------------

def _zoom_image(img: Image.Image, scale: float, bg_rgb: Tuple[int, int, int] = (10, 6, 13)) -> Image.Image:
    """Escala centralmente mantendo dimensão (W, H)."""
    if abs(scale - 1.0) < 1e-3:
        return img
    sw = max(2, int(round(W * scale)))
    sh = max(2, int(round(H * scale)))
    resized = img.resize((sw, sh), Image.Resampling.BILINEAR)
    if scale > 1.0:
        x0 = (sw - W) // 2
        y0 = (sh - H) // 2
        return resized.crop((x0, y0, x0 + W, y0 + H))
    out = Image.new("RGBA", (W, H), (*bg_rgb, 255))
    out.paste(resized, ((W - sw) // 2, (H - sh) // 2))
    return out


def _get_slash_coord_grid() -> np.ndarray:
    """Coordenada diagonal normalizada (0..1+) pré-calculada para slash_wipe."""
    key = "slash_x_grid"
    if key in _TRANSITION_GRID_CACHE:
        return _TRANSITION_GRID_CACHE[key]
    yy = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None]
    xx = np.linspace(0.0, 1.0, W, dtype=np.float32)[None, :]
    # Inclinação enérgica da barra diagonal (~16° de inclinação)
    grid = xx + (yy - 0.5) * 0.42
    _TRANSITION_GRID_CACHE[key] = grid
    return grid


def apply_transition(
    prev_img: Image.Image,
    next_img: Image.Image,
    progress: float,
    kind: str = "flash_pink",
) -> Image.Image:
    """Aplica transição editorial entre prev_img e next_img (progress em 0.0..1.0)."""
    p = clamp(progress)
    if p <= 0.0:
        return prev_img.convert("RGBA")
    if p >= 1.0:
        return next_img.convert("RGBA")

    prev_rgba = prev_img.convert("RGBA") if prev_img.mode != "RGBA" else prev_img
    next_rgba = next_img.convert("RGBA") if next_img.mode != "RGBA" else next_img
    if prev_rgba.size != (W, H):
        prev_rgba = prev_rgba.resize((W, H), Image.Resampling.BILINEAR)
    if next_rgba.size != (W, H):
        next_rgba = next_rgba.resize((W, H), Image.Resampling.BILINEAR)

    k = (kind or "flash_pink").lower().strip()
    pink = np.array(hex_to_rgb(BRAND_PINK), dtype=np.float32)
    hot = np.array(hex_to_rgb(BRAND_PINK_HOT), dtype=np.float32)
    white = np.array([255.0, 255.0, 255.0], dtype=np.float32)

    if k == "flash_pink":
        peak = 0.45
        if p < peak:
            z = 1.0 + 0.055 * (p / peak) ** 2
            base_im = _zoom_image(prev_rgba, z).convert("RGB")
            flash = (p / peak) ** 1.65
        else:
            u = (p - peak) / (1.0 - peak)
            z = 1.0 + 0.055 * (1.0 - ease_out_cubic(u))
            base_im = _zoom_image(next_rgba, z).convert("RGB")
            flash = (1.0 - u) ** 1.85

        flash_col = pink * (1.0 - 0.35 * (flash ** 2)) + white * (0.35 * (flash ** 2))
        tint = Image.new("RGB", (W, H), tuple(int(round(v)) for v in flash_col))
        return Image.blend(base_im, tint, clamp(0.92 * flash)).convert("RGBA")

    if k == "slash_wipe":
        e = ease_in_out_cubic(p)
        center = -0.34 + 1.72 * e
        band_half = 0.105
        # Calcula limites horizontais da diagonal em y=0 e y=H (inclinação enérgica ~16°)
        x_top = (center + 0.5 * 0.42) * W
        x_bot = (center - 0.5 * 0.42) * W
        bw = band_half * W
        hw = bw * 0.42
        ew = max(8.0, 0.014 * W)

        # Máscara diagonal rápida (compositing PIL nativo, ~25x mais rápido que NumPy 3D!)
        mask = Image.new("L", (W, H), 0)
        ImageDraw.Draw(mask).polygon(
            [(-W, 0), (x_top, 0), (x_bot, H), (-W, H)],
            fill=255,
        )
        out = Image.composite(next_rgba, prev_rgba, mask)
        od = ImageDraw.Draw(out, "RGBA")
        pink_rgb = hex_to_rgb(BRAND_PINK)
        hot_rgb = hex_to_rgb(BRAND_PINK_HOT)
        # Barra principal #E00064
        od.polygon([(x_top - bw, 0), (x_top + bw, 0), (x_bot + bw, H), (x_bot - bw, H)], fill=(*pink_rgb, 255))
        # Faixa interna vibrante #FF2A85
        od.polygon([(x_top - hw, 0), (x_top + hw, 0), (x_bot + hw, H), (x_bot - hw, H)], fill=(*hot_rgb, 255))
        # Filetes brancos dinâmicos nas duas arestas
        od.polygon([(x_top - bw, 0), (x_top - bw + ew, 0), (x_bot - bw + ew, H), (x_bot - bw, H)], fill=(255, 255, 255, 255))
        od.polygon([(x_top + bw - ew, 0), (x_top + bw, 0), (x_bot + bw, H), (x_bot + bw - ew, H)], fill=(255, 255, 255, 255))
        return out

    if k == "zoom_pull":
        e = ease_in_out_cubic(p)
        prev_z = _zoom_image(prev_rgba, 1.0 - 0.16 * e)
        # Escurece sutilmente o quadro que afasta para a nova cena entrar cristalina
        dark = Image.new("RGBA", (W, H), (10, 6, 13, 255))
        prev_z = Image.blend(prev_z, dark, clamp(e * 0.48))
        next_scale = 1.12 - 0.12 * ease_out_back(p, overshoot=1.05)
        next_z = _zoom_image(next_rgba, next_scale)
        return Image.blend(prev_z, next_z, clamp(e ** 0.85))

    if k == "split_reveal":
        e = ease_in_out_cubic(p)
        half = int(round((W / 2.0) * e))
        cx = W // 2
        x0 = max(0, cx - half)
        x1 = min(W, cx + half)
        out = prev_rgba.copy()
        if x1 > x0:
            out.paste(next_rgba.crop((x0, 0, x1, H)), (x0, 0))
        d = ImageDraw.Draw(out, "RGBA")
        pink_rgb = hex_to_rgb(BRAND_PINK)
        bar_w = max(8, int(round(18 * (1.0 - 0.45 * e))))
        for bx in (x0, x1):
            d.rectangle((bx - bar_w // 2, 0, bx + bar_w // 2, H), fill=(*pink_rgb, 255))
            d.rectangle((bx - 2, 0, bx + 2, H), fill=(255, 255, 255, 240))
        return out

    # Fallback: crossfade suave
    return Image.blend(prev_rgba, next_rgba, ease_in_out_cubic(p))
