#!/usr/bin/env python3
"""Renderizador Motion Graphics MP4 — Vídeo de Boas-Vindas Baixinha News (IFRN Campus Touros 2027.1).

Especificações de saída:
- 1080 x 1920 (9:16 vertical Reels / Stories)
- 30 FPS, H.264 (yuv420p) + AAC 192k 48kHz, +faststart
- Pipe rawvideo rgb24 direto para ffmpeg (sem gravar frames temporários em disco)
- Sincronizado com build/scene_timings.json, build/captions_timeline.json e build/voice_envelope.json
"""

from __future__ import annotations

import bisect
import json
import math
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFilter

# Garante import local de baixinha_gfx mesmo se chamado de outro diretório
BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import baixinha_gfx as gfx  # noqa: E402

# ---------------------------------------------------------------------------
# Constantes e Caminhos
# ---------------------------------------------------------------------------

W, H = gfx.W, gfx.H
FPS = 30
MARGIN_X = 64
CONTENT_MAX_W = W - 2 * MARGIN_X  # 952px
SAFE_CONTENT_BOTTOM = 1465
CAPTION_Y_CENTER = 1575
TRANSITION_DUR = 0.28  # ~8 frames em 30fps

STORYBOARD_PATH = BASE_DIR / "storyboard.json"
TIMINGS_PATH = BASE_DIR / "build" / "scene_timings.json"
CAPTIONS_PATH = BASE_DIR / "build" / "captions_timeline.json"
ENVELOPE_PATH = BASE_DIR / "build" / "voice_envelope.json"
MASTER_AUDIO_PATH = BASE_DIR / "build" / "master_audio.wav"

OUTPUT_DIR = BASE_DIR / "output"
OUTPUT_MP4 = OUTPUT_DIR / "boas-vindas-baixinha-touros-2027.mp4"

PUBLIC_ASSETS_DIR = BASE_DIR.parent / "public" / "assets"
PUBLIC_MP4 = PUBLIC_ASSETS_DIR / "boas-vindas-touros-2027.mp4"
PUBLIC_POSTER = PUBLIC_ASSETS_DIR / "boas-vindas-poster.png"

_BIG_LOGO_CACHE: Dict[int, Image.Image] = {}
_GLOW_CACHE: Dict[Tuple[int, int, str, int], Image.Image] = {}
_CONFETTI_PARTICLES: Optional[List[Dict[str, float]]] = None


# ---------------------------------------------------------------------------
# Utilitários de Texto, Layout e Easing
# ---------------------------------------------------------------------------

def map_mood(scene_mood: str) -> str:
    """Mapeia o mood editorial do storyboard para as expressões suportadas por draw_talking_x."""
    m = (scene_mood or "energetic").lower().strip()
    if m in ("celebrate", "finale", "tech_hype", "culinary_hype"):
        return "celebrate"
    if m in ("proud", "tech", "culinary"):
        return "focused"
    if m in ("welcome", "invite"):
        return "warm"
    return "energetic"


def contrast_ink(hex_color: str) -> Tuple[int, int, int, int]:
    """Retorna preto profundo para fundos claros (#00D2FF / #FF9F1C) e branco para escuros (#E00064)."""
    r, g, b = gfx.hex_to_rgb(hex_color)
    lum = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0
    return (10, 6, 13, 255) if lum > 0.55 else (255, 255, 255, 255)


def fit_wrapped_font(
    draw: ImageDraw.ImageDraw,
    text: str,
    role: str,
    max_width: float,
    max_lines: int,
    start_size: int,
    min_size: int,
) -> Tuple[ImageDraw.ImageDraw, object, List[str], int]:
    """Escolhe o maior tamanho de fonte que cabe em max_width e max_lines, evitando órfã única."""
    for sz in range(start_size, min_size - 1, -2):
        font = gfx.get_font(role, sz)
        lines = gfx.wrap_text(draw, text, font, max_width)
        if len(lines) <= max_lines:
            # Rebalanceia se a última linha tiver apenas 1 palavra curta
            if len(lines) == 2 and len(lines[1].split()) == 1 and len(lines[0].split()) >= 3:
                words = text.split()
                best = lines
                best_diff = 1e9
                for k in range(1, len(words)):
                    l1 = " ".join(words[:k])
                    l2 = " ".join(words[k:])
                    w1 = gfx._text_width(draw, l1, font)
                    w2 = gfx._text_width(draw, l2, font)
                    if w1 <= max_width and w2 <= max_width and abs(w1 - w2) < best_diff:
                        best_diff = abs(w1 - w2)
                        best = [l1, l2]
                lines = best
            return draw, font, lines, sz
    font = gfx.get_font(role, min_size)
    lines = gfx.wrap_text(draw, text, font, max_width)
    return draw, font, lines, min_size


def draw_centered_multiline(
    draw: ImageDraw.ImageDraw,
    cx: float,
    y_top: float,
    lines: List[str],
    font,
    fill: Tuple[int, int, int, int],
    line_height: float,
    shadow_offset: Tuple[int, int] = (0, 0),
    shadow_fill: Tuple[int, int, int, int] = (0, 0, 0, 180),
) -> float:
    """Desenha texto multilinha centralizado e retorna o y final."""
    cur_y = y_top
    sx, sy = shadow_offset
    for line in lines:
        if sx or sy:
            draw.text((cx + sx, cur_y + sy), line, font=font, fill=shadow_fill, anchor="mt")
        draw.text((cx, cur_y), line, font=font, fill=fill, anchor="mt")
        cur_y += line_height
    return cur_y


def get_big_logo(height: int = 96) -> Image.Image:
    h = int(height)
    if h in _BIG_LOGO_CACHE:
        return _BIG_LOGO_CACHE[h]
    logo = gfx.load_brand_assets()["logo_news"]
    assert isinstance(logo, Image.Image)
    aspect = logo.width / max(1, logo.height)
    tw = int(round(h * aspect))
    resized = logo.resize((tw, h), Image.Resampling.LANCZOS)
    _BIG_LOGO_CACHE[h] = resized
    return resized


def get_soft_glow(w: int, h: int, color_hex: str, blur_radius: int = 24) -> Image.Image:
    key = (int(w), int(h), color_hex.upper(), int(blur_radius))
    if key in _GLOW_CACHE:
        return _GLOW_CACHE[key]
    pad = blur_radius * 2
    img = Image.new("RGBA", (w + pad * 2, h + pad * 2), (0, 0, 0, 0))
    rgb = gfx.hex_to_rgb(color_hex)
    ImageDraw.Draw(img).rounded_rectangle(
        (pad, pad, pad + w, pad + h),
        radius=min(w, h) // 2,
        fill=(*rgb, 115),
    )
    img = img.filter(ImageFilter.GaussianBlur(radius=blur_radius))
    _GLOW_CACHE[key] = img
    return img


def get_confetti_particles() -> List[Dict[str, float]]:
    """Partículas determinísticas para o Grand Finale (scene_10)."""
    global _CONFETTI_PARTICLES
    if _CONFETTI_PARTICLES is not None:
        return _CONFETTI_PARTICLES

    palette = [gfx.BRAND_PINK, gfx.BRAND_WHITE, gfx.INFO_CYAN, gfx.GASTRO_AMBER, gfx.BRAND_PINK_HOT]
    particles: List[Dict[str, float]] = []
    # Pseudo-aleatório determinístico simples
    seed = 20270153
    def rnd() -> float:
        nonlocal seed
        seed = (seed * 1664525 + 1013904223) & 0xFFFFFFFF
        return seed / 4294967296.0

    for i in range(44):
        particles.append({
            "x0": 48.0 + rnd() * (W - 96.0),
            "y0": rnd() * (SAFE_CONTENT_BOTTOM - 160.0),
            "speed_y": 55.0 + rnd() * 95.0,
            "sway_amp": 14.0 + rnd() * 28.0,
            "sway_freq": 1.4 + rnd() * 2.4,
            "phase": rnd() * math.pi * 2.0,
            "size": 5.0 + rnd() * 9.0,
            "kind": float(i % 3),  # 0=sparkle, 1=dot, 2=bar
            "color": palette[i % len(palette)],  # type: ignore[dict-item]
        })
    _CONFETTI_PARTICLES = particles
    return particles


# ---------------------------------------------------------------------------
# Componentes Visuais Editoriais
# ---------------------------------------------------------------------------

def draw_kicker_pill(
    canvas: Image.Image,
    text: str,
    cx: float,
    y_top: float,
    accent_hex: str,
    entry_p: float = 1.0,
    font_size: int = 19,
) -> float:
    """Desenha pílula de kicker centralizada e retorna a coordenada y inferior."""
    if entry_p <= 0.01:
        return y_top + 42
    e = gfx.ease_out_back(entry_p, overshoot=1.25)
    y_off = (1.0 - gfx.ease_out_cubic(entry_p)) * 18.0
    label = (text or "").strip().upper()
    draw = ImageDraw.Draw(canvas, "RGBA")
    font = gfx.get_font("mono", font_size)
    tw = gfx._text_width(draw, label, font)
    pad_x = 24
    pw = min(CONTENT_MAX_W, int(round((tw + pad_x * 2) * (0.85 + 0.15 * e))))
    ph = font_size + 22
    x0 = int(round(cx - pw / 2.0))
    y0 = int(round(y_top + y_off))
    x1 = x0 + pw
    y1 = y0 + ph

    acc_rgb = gfx.hex_to_rgb(accent_hex)
    alpha = int(round(255 * gfx.clamp(entry_p * 1.6)))
    txt_rgba = contrast_ink(accent_hex)
    txt_rgba = (txt_rgba[0], txt_rgba[1], txt_rgba[2], alpha)

    gfx.draw_rounded_card(
        canvas,
        (x0, y0, x1, y1),
        fill=(*acc_rgb, alpha),
        outline=(255, 255, 255, int(alpha * 0.25)),
        radius=ph // 2,
        width=2,
    )
    draw = ImageDraw.Draw(canvas, "RGBA")
    draw.text(
        (cx, (y0 + y1) / 2.0),
        label,
        font=font,
        fill=txt_rgba,
        anchor="mm",
    )
    return y_top + ph


def draw_stagger_card(
    canvas: Image.Image,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    badge: str,
    text: str,
    accent_hex: str,
    entry_p: float,
    order_num: Optional[int] = None,
    compact: bool = False,
) -> None:
    """Card editorial escuro translúcido (#140918) com barra esquerda, pílula badge e texto nítido."""
    if entry_p <= 0.005:
        return

    e_move = gfx.ease_out_cubic(entry_p)
    e_pop = gfx.ease_out_back(entry_p, overshoot=1.18)
    alpha = gfx.clamp(entry_p * 1.8)

    # Desliza levemente de baixo + pop sutil
    dy = (1.0 - e_move) * 34.0
    dx = (1.0 - e_pop) * -14.0
    cx0 = x0 + dx
    cx1 = x1 + dx * 0.25
    cy0 = y0 + dy
    cy1 = y1 + dy
    card_h = cy1 - cy0

    acc_rgb = gfx.hex_to_rgb(accent_hex)
    fill_rgba = (20, 9, 24, int(round(236 * alpha)))
    outline_rgba = (*acc_rgb, int(round(128 * alpha)))
    radius = 20 if card_h >= 120 else 16

    gfx.draw_rounded_card(
        canvas,
        (cx0, cy0, cx1, cy1),
        fill=fill_rgba,
        outline=outline_rgba,
        radius=radius,
        width=2,
    )

    # Barra vertical vibrante à esquerda (com pontas arredondadas)
    bar_w = 10
    bar_pad_y = 14 if not compact else 10
    gfx.draw_rounded_card(
        canvas,
        (cx0 + 12, cy0 + bar_pad_y, cx0 + 12 + bar_w, cy1 - bar_pad_y),
        fill=(*acc_rgb, int(round(255 * alpha))),
        radius=5,
        width=0,
    )

    # Recria ImageDraw após alpha_composite
    draw = ImageDraw.Draw(canvas, "RGBA")

    inner_x = cx0 + 38
    right_reserve = 78 if order_num is not None else 24
    inner_max_w = (cx1 - right_reserve) - inner_x

    # Número de ordem discreto à direita (para cards de grade curricular)
    if order_num is not None:
        num_font = gfx.get_font("mono", 28 if card_h >= 128 else 24)
        num_txt = f"{order_num:02d}"
        draw.text(
            (cx1 - 24, (cy0 + cy1) / 2.0),
            num_txt,
            font=num_font,
            fill=(*acc_rgb, int(round(92 * alpha))),
            anchor="rm",
        )

    # Pílula badge
    b_txt = (badge or "").strip().upper()
    b_font_sz = 17 if card_h >= 125 else 15
    b_font = gfx.get_font("mono", b_font_sz)
    btw = gfx._text_width(draw, b_txt, b_font)
    b_pad_x = 14
    b_h = b_font_sz + 14
    b_w = min(inner_max_w, btw + b_pad_x * 2)

    if card_h >= 138:
        by0 = cy0 + 22
        text_y_start = by0 + b_h + 14
        t_start_sz = 30
        t_min_sz = 23
    elif card_h >= 114:
        by0 = cy0 + 15
        text_y_start = by0 + b_h + 10
        t_start_sz = 27
        t_min_sz = 21
    else:
        by0 = cy0 + 12
        text_y_start = by0 + b_h + 8
        t_start_sz = 24
        t_min_sz = 19

    gfx.draw_rounded_card(
        canvas,
        (inner_x, by0, inner_x + b_w, by0 + b_h),
        fill=(*acc_rgb, int(round(255 * alpha))),
        radius=b_h // 2,
        width=0,
    )
    draw = ImageDraw.Draw(canvas, "RGBA")
    b_ink = contrast_ink(accent_hex)
    draw.text(
        (inner_x + b_w / 2.0, by0 + b_h / 2.0),
        b_txt,
        font=b_font,
        fill=(b_ink[0], b_ink[1], b_ink[2], int(round(255 * alpha))),
        anchor="mm",
    )

    # Texto principal branco nítido (auto-sizing até 2 linhas)
    draw, t_font, t_lines, t_sz = fit_wrapped_font(
        draw,
        text,
        "bold",
        inner_max_w,
        max_lines=2,
        start_size=t_start_sz,
        min_size=t_min_sz,
    )
    line_h = int(round(t_sz * 1.24))
    avail_h = (cy1 - 12) - text_y_start
    block_h = len(t_lines) * line_h
    ty = text_y_start + max(0.0, (avail_h - block_h) / 2.0)
    txt_alpha = int(round(250 * alpha))
    for ln in t_lines[:2]:
        draw.text((inner_x, ty), ln, font=t_font, fill=(255, 255, 255, txt_alpha), anchor="lt")
        ty += line_h


def draw_energy_link(
    canvas: Image.Image,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    accent_hex: str,
    t: float,
    voice_amp: float,
) -> None:
    """Linha energética pulsante conectando o X Falante ao Oráculo do curso."""
    draw = ImageDraw.Draw(canvas, "RGBA")
    acc_rgb = gfx.hex_to_rgb(accent_hex)
    pink_rgb = gfx.hex_to_rgb(gfx.BRAND_PINK)
    steps = 16
    for i in range(steps):
        p0 = i / steps
        p1 = (i + 0.58) / steps
        px0 = x1 + (x2 - x1) * p0
        py0 = y1 + (y2 - y1) * p0
        px1 = x1 + (x2 - x1) * p1
        py1 = y1 + (y2 - y1) * p1
        col = gfx.blend_rgb(pink_rgb, acc_rgb, p0)
        al = int(round(120 + 95 * voice_amp))
        draw.line((px0, py0, px1, py1), fill=(*col, al), width=5)

    # Pulso luminoso viajando ida e volta
    bead_p = 0.5 + 0.44 * math.sin(t * 4.4)
    bx = x1 + (x2 - x1) * bead_p
    by = y1 + (y2 - y1) * bead_p
    b_col = gfx.blend_rgb(pink_rgb, acc_rgb, bead_p)
    r_glow = 15 + 7 * voice_amp
    draw.ellipse((bx - r_glow, by - r_glow, bx + r_glow, by + r_glow), fill=(*b_col, 95))
    draw.ellipse((bx - 7, by - 7, bx + 7, by + 7), fill=(255, 255, 255, 250))


def draw_date_alert_strip(
    canvas: Image.Image,
    y_top: float,
    t: float,
    entry_p: float,
) -> None:
    """Destaque visual de urgência editorial para a Pré-Matrícula (scene_08)."""
    if entry_p <= 0.01:
        return
    alpha = gfx.clamp(entry_p * 1.8)
    dy = (1.0 - gfx.ease_out_cubic(entry_p)) * 20.0
    x0 = MARGIN_X
    x1 = W - MARGIN_X
    y0 = y_top + dy
    y1 = y0 + 66

    pulse = 0.5 + 0.5 * math.sin(t * 6.0)
    pink_rgb = gfx.hex_to_rgb(gfx.BRAND_PINK)
    hot_rgb = gfx.hex_to_rgb(gfx.BRAND_PINK_HOT)

    gfx.draw_rounded_card(
        canvas,
        (x0, y0, x1, y1),
        fill=(*pink_rgb, int(round((220 + 25 * pulse) * alpha))),
        outline=(255, 255, 255, int(round(190 * alpha))),
        radius=18,
        width=2,
    )
    draw = ImageDraw.Draw(canvas, "RGBA")
    dot_cx = x0 + 36
    dot_cy = (y0 + y1) / 2.0
    dr = 8 + 4 * pulse
    draw.ellipse((dot_cx - dr, dot_cy - dr, dot_cx + dr, dot_cy + dr), fill=(255, 255, 255, int(110 * alpha)))
    draw.ellipse((dot_cx - 6, dot_cy - 6, dot_cx + 6, dot_cy + 6), fill=(255, 255, 255, int(255 * alpha)))

    f_main = gfx.get_font("mono", 24)
    draw.text(
        (dot_cx + 22, dot_cy),
        "07 A 12/01/2027",
        font=f_main,
        fill=(255, 255, 255, int(255 * alpha)),
        anchor="lm",
    )
    # Pílula GOV.BR à direita
    gb_x1 = x1 - 14
    gb_x0 = gb_x1 - 178
    gb_y0 = y0 + 11
    gb_y1 = y1 - 11
    gfx.draw_rounded_card(
        canvas,
        (gb_x0, gb_y0, gb_x1, gb_y1),
        fill=(10, 6, 13, int(round(240 * alpha))),
        outline=(*hot_rgb, int(round(255 * alpha))),
        radius=12,
        width=2,
    )
    draw = ImageDraw.Draw(canvas, "RGBA")
    draw.text(
        ((gb_x0 + gb_x1) / 2.0, (gb_y0 + gb_y1) / 2.0),
        "GOV.BR",
        font=gfx.get_font("mono", 22),
        fill=(255, 255, 255, int(255 * alpha)),
        anchor="mm",
    )


def draw_portal_url_bar(
    canvas: Image.Image,
    url: str,
    y_top: float,
    t: float,
    entry_p: float,
    cta_label: str = "ACESSE AGORA",
    height: int = 78,
) -> None:
    """Barra estilo navegador brilhante destacando baixinha-touros.onrender.com."""
    if entry_p <= 0.01:
        return
    alpha = gfx.clamp(entry_p * 1.8)
    dy = (1.0 - gfx.ease_out_cubic(entry_p)) * 22.0
    x0 = MARGIN_X
    x1 = W - MARGIN_X
    y0 = y_top + dy
    y1 = y0 + height

    pulse = 0.5 + 0.5 * math.sin(t * 4.6)
    glow = get_soft_glow(x1 - x0 - 20, height - 10, gfx.BRAND_PINK_HOT, blur_radius=20)
    gx = int(round((W - glow.width) / 2.0))
    gy = int(round((y0 + y1) / 2.0 - glow.height / 2.0))
    canvas.alpha_composite(glow, (gx, gy))

    gfx.draw_rounded_card(
        canvas,
        (x0, y0, x1, y1),
        fill=(14, 7, 19, int(round(246 * alpha))),
        outline=(*gfx.hex_to_rgb(gfx.BRAND_PINK_HOT), int(round((200 + 55 * pulse) * alpha))),
        radius=height // 2,
        width=3,
    )
    draw = ImageDraw.Draw(canvas, "RGBA")
    cy = (y0 + y1) / 2.0

    # Três bolinhas minimalistas estilo browser
    dots_x = x0 + 30
    for i, col in enumerate(((255, 42, 133), (255, 159, 28), (0, 210, 255))):
        dx = dots_x + i * 18
        draw.ellipse((dx - 5, cy - 5, dx + 5, cy + 5), fill=(*col, int(235 * alpha)))

    # Texto da URL
    url_font = gfx.get_font("mono", 24 if height >= 74 else 22)
    draw.text(
        (dots_x + 62, cy),
        url,
        font=url_font,
        fill=(255, 255, 255, int(255 * alpha)),
        anchor="lm",
    )

    # Selo CTA à direita
    if cta_label:
        c_font = gfx.get_font("mono", 16)
        cw = gfx._text_width(draw, cta_label, c_font) + 28
        cx1 = x1 - 12
        cx0 = cx1 - cw
        cy0 = y0 + 13
        cy1 = y1 - 13
        gfx.draw_rounded_card(
            canvas,
            (cx0, cy0, cx1, cy1),
            fill=(*gfx.hex_to_rgb(gfx.BRAND_PINK), int(round(255 * alpha))),
            radius=(cy1 - cy0) // 2,
            width=0,
        )
        draw = ImageDraw.Draw(canvas, "RGBA")
        draw.text(
            ((cx0 + cx1) / 2.0, (cy0 + cy1) / 2.0),
            cta_label,
            font=c_font,
            fill=(255, 255, 255, int(255 * alpha)),
            anchor="mm",
        )


def draw_course_progress_strip(
    canvas: Image.Image,
    scene_id: str,
    y_top: float,
    accent_hex: str,
    entry_p: float,
) -> None:
    """Indicador editorial compacto da progressão da grade curricular (Info ou Gastro)."""
    if entry_p <= 0.01:
        return
    alpha = gfx.clamp(entry_p * 1.8)
    acc_rgb = gfx.hex_to_rgb(accent_hex)

    if scene_id in ("scene_04", "scene_05"):
        items = ["1º ANO", "2º ANO", "3º ANO", "4º ANO", "3.995H"]
        active_set = {0, 1, 4} if scene_id == "scene_04" else {2, 3, 4}
    else:
        items = ["COZINHA", "CONFEITARIA", "GESTÃO"]
        active_set = {0} if scene_id == "scene_06" else {0, 1, 2}

    gap = 12
    n = len(items)
    total_w = CONTENT_MAX_W
    chip_w = (total_w - gap * (n - 1)) / n
    chip_h = 36
    x_cur = MARGIN_X

    for idx, label in enumerate(items):
        active = idx in active_set
        fill_col = (*acc_rgb, int(round((245 if active else 28) * alpha)))
        out_col = (*acc_rgb, int(round((255 if active else 120) * alpha)))
        gfx.draw_rounded_card(
            canvas,
            (x_cur, y_top, x_cur + chip_w, y_top + chip_h),
            fill=fill_col,
            outline=out_col,
            radius=18,
            width=1 if not active else 2,
        )
        draw = ImageDraw.Draw(canvas, "RGBA")
        txt_col = (10, 6, 13, int(255 * alpha)) if active else (255, 255, 255, int(195 * alpha))
        draw.text(
            (x_cur + chip_w / 2.0, y_top + chip_h / 2.0),
            label,
            font=gfx.get_font("mono", 15 if n == 5 else 16),
            fill=txt_col,
            anchor="mm",
        )
        x_cur += chip_w + gap


def draw_confetti_layer(canvas: Image.Image, t: float, voice_amp: float) -> None:
    """Sparkles e confetes editoriais suaves subindo no Grand Finale."""
    draw = ImageDraw.Draw(canvas, "RGBA")
    for p in get_confetti_particles():
        y = (p["y0"] - t * p["speed_y"]) % (SAFE_CONTENT_BOTTOM - 160.0) + 145.0
        x = p["x0"] + math.sin(t * p["sway_freq"] + p["phase"]) * p["sway_amp"]
        rgb = gfx.hex_to_rgb(str(p["color"]))
        al = int(round(125 + 85 * (0.5 + 0.5 * math.sin(t * 4.5 + p["phase"])) * (0.7 + 0.3 * voice_amp)))
        sz = p["size"]
        kind = int(p["kind"])
        if kind == 0:
            gfx._draw_sparkle_4pt(draw, x, y, sz * 1.15, (*rgb, al))
        elif kind == 1:
            draw.ellipse((x - sz * 0.55, y - sz * 0.55, x + sz * 0.55, y + sz * 0.55), fill=(*rgb, al))
        else:
            draw.rounded_rectangle(
                (x - sz * 0.9, y - sz * 0.32, x + sz * 0.9, y + sz * 0.32),
                radius=3,
                fill=(*rgb, al),
            )


# ---------------------------------------------------------------------------
# Renderizadores por host_mode
# ---------------------------------------------------------------------------

def render_x_hero(
    canvas: Image.Image,
    scene: Dict,
    t_global: float,
    t_local: float,
    voice_amp: float,
    timing: Dict,
) -> Image.Image:
    accent = scene.get("accent_color", gfx.BRAND_PINK)
    scene_id = scene["id"]
    mood = map_mood(scene.get("mood", "energetic"))
    dur = float(timing["duration"])
    voice_dur = float(timing["voice_duration"])

    # Pop triunfal na entrada (em scene_01 brilha durante a intro solo do piano!)
    x_entry = gfx.clamp(t_local / (0.65 if scene_id == "scene_01" else 0.42))
    x_scale = 0.62 + 0.38 * gfx.ease_out_back(x_entry, overshoot=1.55)
    x_size = 242 * x_scale

    # Onda extra triunfal na introdução de piano (scene_01: 0..1.35s)
    if scene_id == "scene_01" and t_local < 1.35:
        d = ImageDraw.Draw(canvas, "RGBA")
        ring_p = gfx.clamp(t_local / 1.15)
        rr = 120 + 215 * gfx.ease_out_cubic(ring_p)
        al = int(round((1.0 - ring_p) * 185))
        d.ellipse((540 - rr, 388 - rr, 540 + rr, 388 + rr), outline=(255, 42, 133, al), width=6)

    gfx.draw_talking_x(canvas, cx=540, cy=388, size=x_size, voice_amp=voice_amp, t=t_global, mood=mood, accent=accent)

    # Kicker pill
    k_delay = 0.16 if scene_id == "scene_01" else 0.08
    k_p = gfx.clamp((t_local - k_delay) / 0.36)
    draw_kicker_pill(canvas, scene["kicker"], cx=540, y_top=550, accent_hex=accent, entry_p=k_p, font_size=19)

    # Headline
    h_delay = 0.24 if scene_id == "scene_01" else 0.14
    h_p = gfx.clamp((t_local - h_delay) / 0.40)
    h_dy = (1.0 - gfx.ease_out_cubic(h_p)) * 24.0
    h_alpha = int(round(255 * gfx.clamp(h_p * 1.8)))
    draw = ImageDraw.Draw(canvas, "RGBA")
    draw, h_font, h_lines, h_sz = fit_wrapped_font(
        draw,
        scene["headline"],
        "black",
        CONTENT_MAX_W,
        max_lines=2,
        start_size=58,
        min_size=44,
    )
    h_lh = int(round(h_sz * 1.08))
    h_end_y = draw_centered_multiline(
        draw,
        cx=540,
        y_top=608 + h_dy,
        lines=h_lines,
        font=h_font,
        fill=(255, 255, 255, h_alpha),
        line_height=h_lh,
        shadow_offset=(0, 4),
        shadow_fill=(10, 6, 13, int(round(190 * gfx.clamp(h_p * 1.5)))),
    )

    # Subheadline (editorial italic; URL em mono/semibold para scene_09)
    sub_y = max(h_end_y + 10, 728)
    s_p = gfx.clamp((t_local - (h_delay + 0.10)) / 0.38)
    s_alpha = int(round(230 * gfx.clamp(s_p * 1.8)))
    if scene_id != "scene_09":
        draw, s_font, s_lines, s_sz = fit_wrapped_font(
            draw,
            scene["subheadline"],
            "serif_italic",
            CONTENT_MAX_W - 24,
            max_lines=2,
            start_size=30,
            min_size=24,
        )
        draw_centered_multiline(
            draw,
            cx=540,
            y_top=sub_y + (1.0 - gfx.ease_out_cubic(s_p)) * 16.0,
            lines=s_lines,
            font=s_font,
            fill=(255, 214, 233, s_alpha),
            line_height=int(round(s_sz * 1.2)),
        )

    # Área especial e cards
    cards = scene.get("cards", [])
    n_cards = len(cards)

    if scene_id == "scene_08":
        # Destaque visual 07 A 12/01/2027 • GOV.BR
        strip_p = gfx.clamp((t_local - 0.32) / 0.42)
        draw_date_alert_strip(canvas, y_top=798, t=t_global, entry_p=strip_p)
        area_top = 890
        area_bot = 1438
    elif scene_id == "scene_09":
        # Barra estilo navegador brilhante com URL oficial
        bar_p = gfx.clamp((t_local - 0.28) / 0.42)
        draw_portal_url_bar(
            canvas,
            url="baixinha-touros.onrender.com",
            y_top=762,
            t=t_global,
            entry_p=bar_p,
            cta_label="ABRIR",
            height=80,
        )
        area_top = 876
        area_bot = 1420
    else:
        area_top = 830
        area_bot = 1420

    # Stagger dinâmico distribuído pela duração da cena
    gap = 22 if n_cards <= 3 else 18
    card_h = min(172, (area_bot - area_top - gap * max(0, n_cards - 1)) / max(1, n_cards))
    first_card_t = 1.05 if scene_id == "scene_01" else 0.42
    span = max(0.8, min(voice_dur * 0.68, dur - first_card_t - 1.15))
    step_t = span / max(1, n_cards)

    for idx, card in enumerate(cards):
        c_start = first_card_t + idx * step_t
        c_p = gfx.clamp((t_local - c_start) / 0.46)
        cy0 = area_top + idx * (card_h + gap)
        cy1 = cy0 + card_h
        draw_stagger_card(
            canvas,
            x0=MARGIN_X,
            y0=cy0,
            x1=W - MARGIN_X,
            y1=cy1,
            badge=card["badge"],
            text=card["text"],
            accent_hex=accent,
            entry_p=c_p,
            order_num=None,
        )

    return canvas


def render_x_duet(
    canvas: Image.Image,
    scene: Dict,
    t_global: float,
    t_local: float,
    voice_amp: float,
    timing: Dict,
) -> Image.Image:
    """Layout para x_with_pythos (Informática) e x_with_chef_brasa (Gastronomia)."""
    accent = scene.get("accent_color", gfx.INFO_CYAN)
    scene_id = scene["id"]
    host_mode = scene["host_mode"]
    mood = map_mood(scene.get("mood", "focused"))
    course = "informatica" if "pythos" in host_mode else "gastronomia"
    oracle_label = "PYTHOS • INFO" if course == "informatica" else "CHEF BRASA • GASTRO"
    dur = float(timing["duration"])
    voice_dur = float(timing["voice_duration"])

    # Entrada em oposição suave do X Falante e do Oráculo
    e_in = gfx.ease_out_back(gfx.clamp(t_local / 0.45), overshoot=1.22)
    x_cx = 285 - (1.0 - e_in) * 140
    o_cx = 795 + (1.0 - e_in) * 140
    stage_cy = 308

    # Linha energética conectando a dupla
    if t_local > 0.14:
        draw_energy_link(canvas, x_cx + 96, stage_cy, o_cx - 98, stage_cy, accent, t_global, voice_amp)

    gfx.draw_talking_x(canvas, cx=x_cx, cy=stage_cy, size=182, voice_amp=voice_amp, t=t_global, mood=mood, accent=accent)
    gfx.draw_oracle_cameo(canvas, course=course, cx=o_cx, cy=stage_cy, size=182, frame_idx=int(round(t_global * FPS)), label=oracle_label)

    # Kicker pill
    k_p = gfx.clamp((t_local - 0.10) / 0.36)
    draw_kicker_pill(canvas, scene["kicker"], cx=540, y_top=452, accent_hex=accent, entry_p=k_p, font_size=18)

    # Headline
    h_p = gfx.clamp((t_local - 0.16) / 0.38)
    h_alpha = int(round(255 * gfx.clamp(h_p * 1.8)))
    h_dy = (1.0 - gfx.ease_out_cubic(h_p)) * 20.0
    draw = ImageDraw.Draw(canvas, "RGBA")
    draw, h_font, h_lines, h_sz = fit_wrapped_font(
        draw,
        scene["headline"],
        "black",
        CONTENT_MAX_W,
        max_lines=2,
        start_size=52,
        min_size=38,
    )
    h_end_y = draw_centered_multiline(
        draw,
        cx=540,
        y_top=506 + h_dy,
        lines=h_lines,
        font=h_font,
        fill=(255, 255, 255, h_alpha),
        line_height=int(round(h_sz * 1.08)),
        shadow_offset=(0, 3),
        shadow_fill=(10, 6, 13, int(185 * gfx.clamp(h_p * 1.5))),
    )

    # Subheadline
    sub_y = max(h_end_y + 8, 594)
    s_p = gfx.clamp((t_local - 0.24) / 0.36)
    s_alpha = int(round(230 * gfx.clamp(s_p * 1.8)))
    draw, s_font, s_lines, s_sz = fit_wrapped_font(
        draw,
        scene["subheadline"],
        "semibold",
        CONTENT_MAX_W - 12,
        max_lines=2,
        start_size=24,
        min_size=20,
    )
    s_end_y = draw_centered_multiline(
        draw,
        cx=540,
        y_top=sub_y,
        lines=s_lines[:1],
        font=s_font,
        fill=(*gfx.blend_rgb(gfx.BRAND_WHITE, accent, 0.28), s_alpha),
        line_height=int(round(s_sz * 1.2)),
    )

    # Strip indicador da grade curricular
    strip_y = max(s_end_y + 12, 636)
    draw_course_progress_strip(canvas, scene_id=scene_id, y_top=strip_y, accent_hex=accent, entry_p=gfx.clamp((t_local - 0.28) / 0.38))

    # Cards da Matriz Curricular Oficial (4 ou 5 cards cabendo folgadamente em 700..1440!)
    cards = scene.get("cards", [])
    n_cards = len(cards)
    area_top = max(strip_y + 58, 702)
    area_bot = 1442
    gap = 22 if n_cards <= 4 else 18
    card_h = (area_bot - area_top - gap * max(0, n_cards - 1)) / max(1, n_cards)

    first_card_t = 0.38
    span = max(1.0, min(voice_dur * 0.70, dur - first_card_t - 1.0))
    step_t = span / max(1, n_cards)

    for idx, card in enumerate(cards):
        c_start = first_card_t + idx * step_t
        c_p = gfx.clamp((t_local - c_start) / 0.44)
        cy0 = area_top + idx * (card_h + gap)
        cy1 = cy0 + card_h
        draw_stagger_card(
            canvas,
            x0=MARGIN_X,
            y0=cy0,
            x1=W - MARGIN_X,
            y1=cy1,
            badge=card["badge"],
            text=card["text"],
            accent_hex=accent,
            entry_p=c_p,
            order_num=idx + 1,
            compact=(n_cards >= 5),
        )

    return canvas


def render_x_trio(
    canvas: Image.Image,
    scene: Dict,
    t_global: float,
    t_local: float,
    voice_amp: float,
    timing: Dict,
) -> Image.Image:
    """Grand Finale (scene_10): Trio Épico + Logo grande + 3 cards + Banner Portal."""
    dur = float(timing["duration"])
    voice_dur = float(timing["voice_duration"])
    frame_idx = int(round(t_global * FPS))

    # Sparkles & confetes celebrando o clímax de Beethoven
    draw_confetti_layer(canvas, t_global, voice_amp)

    # Entrada triunfal do trio
    e_p = gfx.ease_out_back(gfx.clamp(t_local / 0.52), overshoot=1.35)
    py_cx = 212 - (1.0 - e_p) * 160
    cb_cx = 868 + (1.0 - e_p) * 160
    x_size = 248 * (0.68 + 0.32 * e_p)

    # Arcos energéticos ligando os três mascotes
    if t_local > 0.16:
        draw_energy_link(canvas, py_cx + 84, 468, 540 - 118, 418, gfx.INFO_CYAN, t_global, voice_amp)
        draw_energy_link(canvas, 540 + 118, 418, cb_cx - 84, 468, gfx.GASTRO_AMBER, t_global + 0.6, voice_amp)

    gfx.draw_oracle_cameo(canvas, course="informatica", cx=py_cx, cy=488, size=164, frame_idx=frame_idx, label="PYTHOS")
    gfx.draw_oracle_cameo(canvas, course="gastronomia", cx=cb_cx, cy=488, size=164, frame_idx=frame_idx, label="CHEF BRASA")
    gfx.draw_talking_x(canvas, cx=540, cy=426, size=x_size, voice_amp=voice_amp, t=t_global, mood="celebrate", accent=gfx.BRAND_PINK)

    # Logo oficial Baixinha News em destaque grande
    logo_p = gfx.clamp((t_local - 0.18) / 0.42)
    logo_big = get_big_logo(height=92)
    glow = get_soft_glow(logo_big.width + 20, logo_big.height, gfx.BRAND_PINK, blur_radius=26)
    canvas.alpha_composite(glow, (int(round((W - glow.width) / 2.0)), int(round(664 - glow.height / 2.0))))
    lx = int(round((W - logo_big.width) / 2.0))
    ly = int(round(664 - logo_big.height / 2.0 + (1.0 - gfx.ease_out_cubic(logo_p)) * 18.0))
    canvas.alpha_composite(logo_big, (lx, ly))

    # Headline & Subheadline
    h_p = gfx.clamp((t_local - 0.28) / 0.42)
    h_alpha = int(round(255 * gfx.clamp(h_p * 1.8)))
    draw = ImageDraw.Draw(canvas, "RGBA")
    draw, h_font, h_lines, h_sz = fit_wrapped_font(
        draw,
        scene["headline"],
        "black",
        CONTENT_MAX_W,
        max_lines=2,
        start_size=54,
        min_size=40,
    )
    h_end_y = draw_centered_multiline(
        draw,
        cx=540,
        y_top=730,
        lines=h_lines,
        font=h_font,
        fill=(255, 255, 255, h_alpha),
        line_height=int(round(h_sz * 1.08)),
        shadow_offset=(0, 4),
        shadow_fill=(10, 6, 13, 200),
    )

    s_p = gfx.clamp((t_local - 0.36) / 0.40)
    s_alpha = int(round(238 * gfx.clamp(s_p * 1.8)))
    draw, s_font, s_lines, s_sz = fit_wrapped_font(
        draw,
        scene["subheadline"],
        "serif_italic",
        CONTENT_MAX_W,
        max_lines=1,
        start_size=28,
        min_size=22,
    )
    draw_centered_multiline(
        draw,
        cx=540,
        y_top=max(h_end_y + 8, 840),
        lines=s_lines,
        font=s_font,
        fill=(255, 214, 233, s_alpha),
        line_height=int(round(s_sz * 1.15)),
    )

    # 3 cards compactos com cor de cada mascote
    cards = scene.get("cards", [])
    card_accents = [gfx.BRAND_PINK, gfx.INFO_CYAN, gfx.GASTRO_AMBER]
    area_top = 906
    card_h = 114
    gap = 18
    first_card_t = 0.55
    span = max(0.8, min(voice_dur * 0.62, dur - 2.6))
    step_t = span / max(1, len(cards))

    for idx, card in enumerate(cards):
        c_p = gfx.clamp((t_local - (first_card_t + idx * step_t)) / 0.44)
        cy0 = area_top + idx * (card_h + gap)
        cy1 = cy0 + card_h
        draw_stagger_card(
            canvas,
            x0=MARGIN_X,
            y0=cy0,
            x1=W - MARGIN_X,
            y1=cy1,
            badge=card["badge"],
            text=card["text"],
            accent_hex=card_accents[idx % len(card_accents)],
            entry_p=c_p,
            compact=True,
        )

    # Banner final do portal antes da legenda
    bar_p = gfx.clamp((t_local - 0.90) / 0.45)
    draw_portal_url_bar(
        canvas,
        url="baixinha-touros.onrender.com",
        y_top=1326,
        t=t_global,
        entry_p=bar_p,
        cta_label="@BAIXINHANEWS",
        height=76,
    )

    # Glow suave de encerramento nos últimos 1.2s (acorde final de Beethoven)
    rem = dur - t_local
    if rem < 1.2:
        glow_k = gfx.clamp((1.2 - rem) / 1.2)
        bloom = Image.new("RGBA", (W, H), (*gfx.hex_to_rgb(gfx.BRAND_PINK_HOT), int(round(36 * math.sin(glow_k * math.pi)))))
        canvas.alpha_composite(bloom)
        if rem < 0.42:
            fade_k = gfx.clamp((0.42 - rem) / 0.42)
            dark = Image.new("RGBA", (W, H), (10, 6, 13, int(round(130 * fade_k))))
            canvas.alpha_composite(dark)

    return canvas


# ---------------------------------------------------------------------------
# Composição de Frame & Busca Rápida de Legenda
# ---------------------------------------------------------------------------

def render_scene_frame(
    scene: Dict,
    scene_idx: int,
    total_scenes: int,
    timing: Dict,
    frame_idx: int,
    t_global: float,
    total_dur: float,
    voice_amp: float,
    t_local_override: Optional[float] = None,
) -> Image.Image:
    t_local = max(0.0, t_global - float(timing["start"])) if t_local_override is None else max(0.0, t_local_override)
    accent = scene.get("accent_color", gfx.BRAND_PINK)
    kicker_top = f"ATO {scene_idx + 1:02d} • {scene.get('act', 'BOAS-VINDAS')}"
    canvas = gfx.draw_baixinha_background(
        frame_idx=frame_idx,
        t=t_global,
        progress_total=gfx.clamp(t_global / max(0.001, total_dur)),
        accent=accent,
        scene_num=scene_idx + 1,
        total_scenes=total_scenes,
        kicker_top=kicker_top,
    )

    host_mode = scene.get("host_mode", "x_hero")
    if host_mode == "x_trio":
        return render_x_trio(canvas, scene, t_global, t_local, voice_amp, timing)
    if host_mode in ("x_with_pythos", "x_with_chef_brasa"):
        return render_x_duet(canvas, scene, t_global, t_local, voice_amp, timing)
    return render_x_hero(canvas, scene, t_global, t_local, voice_amp, timing)


def find_active_caption(
    captions: List[Dict],
    caption_starts: List[float],
    t_global: float,
) -> Optional[Tuple[List[str], int, str]]:
    """Busca binária O(log n) pelo chunk e palavra ativa na timeline."""
    idx = bisect.bisect_right(caption_starts, t_global) - 1
    if idx < 0 or idx >= len(captions):
        return None
    chunk = captions[idx]
    if t_global > float(chunk["end"]):
        return None
    words_meta = chunk.get("words", [])
    if not words_meta:
        return None
    words = [str(w["text"]) for w in words_meta]
    active_idx = 0
    for i, w in enumerate(words_meta):
        if t_global >= float(w["start"]):
            active_idx = i
        else:
            break
    return words, active_idx, str(chunk.get("scene_id", ""))


# ---------------------------------------------------------------------------
# Pipeline Principal de Renderização + Pipe FFmpeg
# ---------------------------------------------------------------------------

def run_ffprobe(path: Path) -> str:
    cmd = [
        "ffprobe",
        "-v", "error",
        "-show_entries", "format=duration,size,bit_rate:stream=index,codec_type,codec_name,width,height,r_frame_rate,pix_fmt,sample_rate,channels",
        "-of", "json",
        str(path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return res.stdout


def main() -> None:
    t0 = time.perf_counter()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    PUBLIC_ASSETS_DIR.mkdir(parents=True, exist_ok=True)

    # Pré-carrega assets de marca
    gfx.load_brand_assets()

    storyboard = json.loads(STORYBOARD_PATH.read_text(encoding="utf-8"))
    timings_data = json.loads(TIMINGS_PATH.read_text(encoding="utf-8"))
    captions = json.loads(CAPTIONS_PATH.read_text(encoding="utf-8"))
    envelope = json.loads(ENVELOPE_PATH.read_text(encoding="utf-8"))

    scenes: List[Dict] = storyboard["scenes"]
    timings: List[Dict] = timings_data["scenes"]
    total_dur = float(timings_data["total_duration"])
    total_frames = len(envelope)  # 2215 frames @ 30fps
    scene_by_id = {s["id"]: (idx, s) for idx, s in enumerate(scenes)}
    timing_starts = [float(tm["start"]) for tm in timings]
    caption_starts = [float(c["start"]) for c in captions]

    print(f"[render] Projeto: {storyboard['meta']['title']}", flush=True)
    print(f"[render] Resolução: {W}x{H} @ {FPS} FPS | Duração: {total_dur:.3f}s | Frames: {total_frames}", flush=True)
    print(f"[render] Cenas: {len(scenes)} | Chunks de legenda: {len(captions)}", flush=True)

    ffmpeg_cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-pix_fmt", "rgb24",
        "-s", f"{W}x{H}",
        "-r", str(FPS),
        "-i", "-",
        "-i", str(MASTER_AUDIO_PATH),
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "21",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-ar", "48000",
        "-movflags", "+faststart",
        "-shortest",
        str(OUTPUT_MP4),
    ]

    proc = subprocess.Popen(
        ffmpeg_cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    assert proc.stdin is not None

    poster_frame_idx = int(round(5.4 * FPS))  # scene_01 nítida, X sorrindo, headline e todos os 3 cards 100% visíveis
    poster_saved = False

    try:
        for frame_idx in range(total_frames):
            t_global = frame_idx / float(FPS)
            amp = float(envelope[frame_idx]) if frame_idx < len(envelope) else 0.0

            # Identifica cena ativa
            tm_idx = bisect.bisect_right(timing_starts, t_global) - 1
            tm_idx = max(0, min(len(timings) - 1, tm_idx))
            timing = timings[tm_idx]
            s_idx, scene = scene_by_id[timing["id"]]
            t_local = t_global - float(timing["start"])

            # Renderiza cena atual
            img = render_scene_frame(
                scene=scene,
                scene_idx=s_idx,
                total_scenes=len(scenes),
                timing=timing,
                frame_idx=frame_idx,
                t_global=t_global,
                total_dur=total_dur,
                voice_amp=amp,
            )

            # Transição rápida nas trocas de cena (0.28s ~ 8 frames)
            if tm_idx > 0 and t_local < TRANSITION_DUR:
                prev_timing = timings[tm_idx - 1]
                prev_s_idx, prev_scene = scene_by_id[prev_timing["id"]]
                prev_t_local = float(prev_timing["duration"])
                prev_img = render_scene_frame(
                    scene=prev_scene,
                    scene_idx=prev_s_idx,
                    total_scenes=len(scenes),
                    timing=prev_timing,
                    frame_idx=frame_idx,
                    t_global=t_global,
                    total_dur=total_dur,
                    voice_amp=0.0,
                    t_local_override=prev_t_local,
                )
                trans_p = t_local / TRANSITION_DUR
                img = gfx.apply_transition(prev_img, img, trans_p, scene.get("transition", "flash_pink"))

            # Salva poster limpo (sem legenda no meio ou já nítida) — preferencialmente frame de destaque sem transição
            if not poster_saved and frame_idx == poster_frame_idx:
                poster_img = img.convert("RGB")
                poster_img.save(PUBLIC_POSTER, format="PNG", optimize=True)
                poster_saved = True
                print(f"[render] Poster salvo em {PUBLIC_POSTER} (frame {frame_idx}, t={t_global:.2f}s)", flush=True)

            # Legenda cinética na faixa exclusiva (y=1490..1690)
            cap = find_active_caption(captions, caption_starts, t_global)
            if cap is not None:
                cap_words, cap_active_idx, cap_scene_id = cap
                cap_accent = scene["accent_color"] if cap_scene_id == scene["id"] else gfx.BRAND_PINK
                gfx.draw_kinetic_caption(
                    img,
                    active_chunk_words=cap_words,
                    active_word_idx=cap_active_idx,
                    accent=cap_accent,
                    y_center=CAPTION_Y_CENTER,
                )

            # Envia bytes rgb24 direto pro ffmpeg
            proc.stdin.write(img.convert("RGB").tobytes())

            if (frame_idx + 1) % 150 == 0 or frame_idx == total_frames - 1:
                elapsed = time.perf_counter() - t0
                fps_eff = (frame_idx + 1) / max(0.001, elapsed)
                print(
                    f"[render] Frame {frame_idx + 1:4d}/{total_frames} "
                    f"({100.0 * (frame_idx + 1) / total_frames:5.1f}%) | "
                    f"t={t_global:5.2f}s | {fps_eff:5.1f} fps | elapsed={elapsed:5.1f}s",
                    flush=True,
                )

        proc.stdin.close()
        stderr_bytes = proc.stderr.read() if proc.stderr else b""
        ret = proc.wait()
        if ret != 0:
            raise RuntimeError(f"ffmpeg falhou (exit {ret}):\n{stderr_bytes.decode('utf-8', errors='replace')}")
    except Exception:
        if proc.poll() is None:
            proc.kill()
        raise

    size_mb = OUTPUT_MP4.stat().st_size / (1024 * 1024)
    print(f"[render] Primeira passagem concluída: {OUTPUT_MP4} ({size_mb:.2f} MB)", flush=True)

    # Ajuste automático se passar de 16 MB
    if size_mb > 16.0:
        print(f"[render] Tamanho {size_mb:.2f} MB > 16 MB. Re-encodando com -crf 23...", flush=True)
        tmp_mp4 = OUTPUT_DIR / "tmp_crf23.mp4"
        subprocess.run(
            [
                "ffmpeg", "-y",
                "-i", str(OUTPUT_MP4),
                "-c:v", "libx264", "-preset", "medium", "-crf", "23", "-pix_fmt", "yuv420p",
                "-c:a", "copy",
                "-movflags", "+faststart",
                str(tmp_mp4),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        tmp_mp4.replace(OUTPUT_MP4)
        size_mb = OUTPUT_MP4.stat().st_size / (1024 * 1024)
        print(f"[render] Re-encode concluído: {OUTPUT_MP4} ({size_mb:.2f} MB)", flush=True)

    # Copia para public/assets/
    shutil.copy2(OUTPUT_MP4, PUBLIC_MP4)
    total_elapsed = time.perf_counter() - t0
    print(f"[render] Copiado para: {PUBLIC_MP4}", flush=True)
    print(f"[render] Poster em: {PUBLIC_POSTER}", flush=True)
    print(f"[render] Tamanho final: {size_mb:.2f} MB | Tempo total: {total_elapsed:.2f}s", flush=True)

    # Exibe ffprobe
    print("[ffprobe]", flush=True)
    print(run_ffprobe(PUBLIC_MP4), flush=True)


if __name__ == "__main__":
    main()
