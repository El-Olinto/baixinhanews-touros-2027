#!/usr/bin/env python3
"""
Gerador de Avatares Pixel Art 8-Bit — Gastronomia IFRN Campus Touros 2027.1
Identidade Baixinha News (#E00064) + estética chibi RPG 8-bit nítida (64x64 -> 512x512).

Gera 13 pares (26 arquivos: .png + _anim.gif de 4 frames) em:
  public/assets/avatars/gastro/
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from PIL import Image, ImageDraw

RGBA = Tuple[int, int, int, int]

GRID_SIZE = 64
OUT_SIZE = 512
FRAME_COUNT = 4
GIF_DURATION_MS = 220


def hex_rgba(h: str, a: int = 255) -> RGBA:
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a)


# Paleta Base — Baixinha News Editorial Vinílico / Obsidian
BG_DARK = hex_rgba("#160A18")
BG_GRID = hex_rgba("#2B142E")
BG_SHADOW = hex_rgba("#0B040D")
OUTLINE = hex_rgba("#120914")
WHITE = hex_rgba("#FFFFFF")
OFFWHITE = hex_rgba("#F3EDF7")
TOQUE_SHADE = hex_rgba("#D8D0E4")
TOQUE_DEEP = hex_rgba("#A89BB8")
MAGENTA = hex_rgba("#E00064")
MAGENTA_LIGHT = hex_rgba("#FF4D9A")
MAGENTA_DARK = hex_rgba("#990044")
GOLD_LIGHT = hex_rgba("#FFF2A6")
GOLD = hex_rgba("#F8D872")
GOLD_DARK = hex_rgba("#C88A1B")
SILVER_LIGHT = hex_rgba("#F1F5F9")
SILVER = hex_rgba("#CBD5E1")
SILVER_DARK = hex_rgba("#64748B")
WOOD_LIGHT = hex_rgba("#D99B58")
WOOD = hex_rgba("#A96B32")
WOOD_DARK = hex_rgba("#6E3E18")
CHEEK_PINK = hex_rgba("#F48FB1")
CHEEK_WARM = hex_rgba("#E57373")

# Paletas de pele (light, base, shadow) — diversidade potiguar!
SKINS = {
    "clara": (hex_rgba("#FFE5D0"), hex_rgba("#FBD0B0"), hex_rgba("#DEA480")),
    "dourada": (hex_rgba("#F7CCA2"), hex_rgba("#E6B080"), hex_rgba("#C28454")),
    "morena": (hex_rgba("#E2AC7E"), hex_rgba("#C98C5E"), hex_rgba("#9D643B")),
    "marrom": (hex_rgba("#B67B52"), hex_rgba("#965D39"), hex_rgba("#6E3F22")),
    "retinta": (hex_rgba("#8D5A3C"), hex_rgba("#6D4028"), hex_rgba("#4A2817")),
}


class PixelCanvas:
    """Tela pixel art 64x64 sem anti-aliasing."""

    def __init__(self, width: int = GRID_SIZE, height: int = GRID_SIZE):
        self.w = width
        self.h = height
        self.img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        self.pix = self.img.load()

    def px(self, x: int, y: int, color: RGBA) -> None:
        if 0 <= x < self.w and 0 <= y < self.h:
            if color[3] == 0:
                return
            self.pix[x, y] = color

    def get(self, x: int, y: int) -> RGBA:
        if 0 <= x < self.w and 0 <= y < self.h:
            return self.pix[x, y]
        return (0, 0, 0, 0)

    def rect(self, x: int, y: int, w: int, h: int, color: RGBA) -> None:
        for yy in range(y, y + h):
            for xx in range(x, x + w):
                self.px(xx, yy, color)

    def hline(self, x0: int, x1: int, y: int, color: RGBA) -> None:
        if x0 > x1:
            x0, x1 = x1, x0
        for xx in range(x0, x1 + 1):
            self.px(xx, y, color)

    def vline(self, x: int, y0: int, y1: int, color: RGBA) -> None:
        if y0 > y1:
            y0, y1 = y1, y0
        for yy in range(y0, y1 + 1):
            self.px(x, yy, color)

    def line(self, x0: int, y0: int, x1: int, y1: int, color: RGBA) -> None:
        dx = abs(x1 - x0)
        dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        while True:
            self.px(x0, y0, color)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    def ellipse(self, cx: float, cy: float, rx: float, ry: float, color: RGBA) -> None:
        x0 = int(math.floor(cx - rx - 1))
        x1 = int(math.ceil(cx + rx + 1))
        y0 = int(math.floor(cy - ry - 1))
        y1 = int(math.ceil(cy + ry + 1))
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                if rx <= 0 or ry <= 0:
                    continue
                v = ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2
                if v <= 1.0:
                    self.px(x, y, color)

    def stamp(
        self,
        x0: int,
        y0: int,
        rows: Sequence[str],
        palette: Dict[str, RGBA],
    ) -> None:
        for dy, row in enumerate(rows):
            for dx, ch in enumerate(row):
                if ch != "." and ch != " " and ch in palette:
                    self.px(x0 + dx, y0 + dy, palette[ch])

    def apply_outline(self, color: RGBA = OUTLINE) -> None:
        """Adiciona contorno 1px (4-conectado) em volta dos pixels opacos."""
        to_outline: List[Tuple[int, int]] = []
        for y in range(self.h):
            for x in range(self.w):
                if self.pix[x, y][3] == 0:
                    for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                        if 0 <= nx < self.w and 0 <= ny < self.h:
                            if self.pix[nx, ny][3] > 0:
                                to_outline.append((x, y))
                                break
        for x, y in to_outline:
            self.pix[x, y] = color

    def composite_over(self, other: "PixelCanvas") -> None:
        self.img = Image.alpha_composite(other.img, self.img)
        self.pix = self.img.load()


def make_background(
    shadow_cx: float = 31.5,
    shadow_cy: float = 56.5,
    shadow_rx: float = 13.5,
    shadow_ry: float = 3.0,
) -> PixelCanvas:
    """Fundo editorial obsidian/vinílico #160A18 com grade pontilhada #2B142E."""
    bg = PixelCanvas()
    bg.rect(0, 0, GRID_SIZE, GRID_SIZE, BG_DARK)

    # Grade pontilhada sutil a cada 8px (ritmo clássico dos avatares de Informática)
    for y in range(0, GRID_SIZE):
        for x in range(0, GRID_SIZE):
            if (x % 8 == 0 and y % 2 == 0) or (y % 8 == 0 and x % 2 == 0):
                bg.px(x, y, BG_GRID)

    # Sombra oval suave no chão
    bg.ellipse(shadow_cx, shadow_cy, shadow_rx, shadow_ry, BG_SHADOW)
    return bg


def draw_sparkle(
    c: PixelCanvas, x: int, y: int, color: RGBA, big: bool = True, core: RGBA = WHITE
) -> None:
    if big:
        c.px(x, y, core)
        c.px(x - 1, y, color)
        c.px(x + 1, y, color)
        c.px(x, y - 1, color)
        c.px(x, y + 1, color)
    else:
        c.px(x, y, color)


def draw_heart_mini(c: PixelCanvas, x: int, y: int, color: RGBA, hi: RGBA = WHITE) -> None:
    pattern = [
        ".h.c.",
        "hcccc",
        "ccccc",
        ".ccc.",
        "..c..",
    ]
    c.stamp(x, y, pattern, {"c": color, "h": hi})


def draw_music_note(c: PixelCanvas, x: int, y: int, color: RGBA) -> None:
    pattern = [
        "..ccc",
        "..c..",
        "..c..",
        "ccc..",
        "ccc..",
    ]
    c.stamp(x, y, pattern, {"c": color})


def draw_steam_wisp(
    c: PixelCanvas, x: int, y: int, frame: int, color: RGBA = OFFWHITE, tint: Optional[RGBA] = None
) -> None:
    """Vaporzinho pixelado subindo suavemente conforme o frame."""
    shift = frame % 4
    wiggle = [0, 1, 0, -1]
    col2 = tint or color
    for i in range(4):
        yy = y - i * 2 - (shift % 2)
        xx = x + wiggle[(i + shift) % 4]
        c.px(xx, yy, color if i < 2 else col2)


# ==============================================================================
# BASE CHIBI RPG 8-BIT (usada pelos 12 arquétipos culinários)
# ==============================================================================


def draw_chibi_legs(
    c: PixelCanvas,
    pants_base: RGBA,
    pants_shade: RGBA,
    shoe_base: RGBA,
    shoe_hi: RGBA,
    shoe_sole: RGBA = OUTLINE,
    checkered: bool = False,
) -> None:
    # Perna esquerda (x=24..29, y=47..53) e direita (x=34..39, y=47..53)
    for leg_x in (24, 34):
        for y in range(47, 53):
            for x in range(leg_x, leg_x + 6):
                if checkered:
                    col = pants_base if (x + y) % 2 == 0 else pants_shade
                else:
                    col = pants_shade if (x == leg_x or x == leg_x + 5) else pants_base
                c.px(x, y, col)
        c.vline(leg_x - 1, 47, 53, OUTLINE)
        c.vline(leg_x + 6, 47, 53, OUTLINE)

    # Sapatos (x=23..29 e x=34..40, y=53..56)
    for sx in (23, 34):
        c.rect(sx, 53, 7, 3, shoe_base)
        c.hline(sx + 1, sx + 5, 53, shoe_hi)
        c.hline(sx, sx + 6, 55, shoe_sole)
        c.hline(sx, sx + 6, 52, OUTLINE)


def draw_chibi_body(
    c: PixelCanvas,
    y_off: int,
    shirt_light: RGBA,
    shirt_base: RGBA,
    shirt_shade: RGBA,
    apron_base: Optional[RGBA] = None,
    apron_shade: Optional[RGBA] = None,
    apron_hi: Optional[RGBA] = None,
    trim_color: Optional[RGBA] = None,
    double_buttons: bool = False,
    button_color: RGBA = OUTLINE,
    striped_apron: Optional[RGBA] = None,
    neckerchief: Optional[RGBA] = None,
    bowtie: Optional[RGBA] = None,
    sash_spices: bool = False,
    cape_color: Optional[Tuple[RGBA, RGBA]] = None,
    apron_heart: Optional[RGBA] = None,
    apron_splatters: bool = False,
    brooch_color: Optional[RGBA] = None,
    dark_jacket: bool = False,
) -> None:
    by = 33 + y_off

    # Capa moderna curta (Visionário Potiguar) por trás/ombro
    if cape_color:
        cap_b, cap_s = cape_color
        for row in range(14):
            y = by + row
            c.hline(16 - row // 4, 21, y, cap_s if row % 3 == 0 else cap_b)
            c.hline(42, 47 + row // 4, y, cap_s if row % 3 == 0 else cap_b)
        c.hline(15, 21, by + 13, GOLD)
        c.hline(42, 48, by + 13, GOLD)

    # Tronco / Dólmã (x=22..41, y=by..by+13)
    for row in range(14):
        y = by + row
        inset = 1 if row == 0 or row == 13 else 0
        x0 = 22 + inset
        x1 = 41 - inset
        for x in range(x0, x1 + 1):
            if x <= x0 + 1 or x >= x1 - 1 or row >= 12:
                col = shirt_shade
            elif x <= 29 and row <= 7:
                col = shirt_light
            else:
                col = shirt_base
            c.px(x, y, col)

    # Contorno interno vertical separando tronco dos braços (nitidez chibi!)
    c.vline(22, by + 2, by + 12, OUTLINE)
    c.vline(41, by + 2, by + 12, OUTLINE)

    # Gola V da dólmã
    collar_c = trim_color if trim_color else OUTLINE
    c.line(27, by, 31, by + 3, collar_c)
    c.line(36, by, 32, by + 3, collar_c)
    if dark_jacket and trim_color:
        c.vline(31, by + 3, by + 12, trim_color)
        c.vline(32, by + 3, by + 12, GOLD_DARK)

    # Botões duplos tradicionais de chef
    if double_buttons:
        for yy in (by + 4, by + 7, by + 10):
            c.px(28, yy, button_color)
            c.px(35, yy, button_color)
            c.px(29, yy, OUTLINE if button_color != OUTLINE else shirt_shade)
            c.px(34, yy, OUTLINE if button_color != OUTLINE else shirt_shade)

    # Avental com alças
    if apron_base and apron_shade:
        c.vline(26, by, by + 4, apron_shade)
        c.vline(37, by, by + 4, apron_shade)
        for y in range(by + 3, by + 14):
            for x in range(25, 39):
                if striped_apron and (x % 3 == 0):
                    col = striped_apron
                elif x == 25 or x == 38 or y == by + 13:
                    col = apron_shade
                elif apron_hi and y == by + 4 and 27 <= x <= 36:
                    col = apron_hi
                else:
                    col = apron_base
                c.px(x, y, col)
        c.hline(23, 40, by + 8, apron_shade)
        if trim_color:
            c.hline(25, 38, by + 12, trim_color)
        c.hline(25, 38, by + 3, OUTLINE)

    # Coração bordado no avental (Guardião do Sabor)
    if apron_heart:
        draw_heart_mini(c, 29, by + 5, apron_heart, hi=hex_rgba("#FFE4E6"))

    # Respingos de especiarias (Alquimista)
    if apron_splatters:
        c.px(27, by + 6, hex_rgba("#FDE047"))
        c.px(28, by + 7, hex_rgba("#FB923C"))
        c.px(35, by + 5, hex_rgba("#34D399"))
        c.px(34, by + 10, hex_rgba("#F472B6"))
        c.px(29, by + 11, hex_rgba("#FDE047"))
        c.px(36, by + 9, hex_rgba("#38BDF8"))

    # Broche dourado (Sommelier/Ponte)
    if brooch_color:
        c.rect(34, by + 5, 3, 2, brooch_color)
        c.px(35, by + 4, GOLD_LIGHT)
        c.px(35, by + 7, hex_rgba("#34D399"))

    # Bandoleira de potinhos de especiarias (Explorador de Temperos)
    if sash_spices:
        c.line(23, by + 1, 39, by + 11, WOOD_DARK)
        c.line(23, by + 2, 39, by + 12, WOOD)
        spices = [
            (26, by + 3, hex_rgba("#EF4444")),
            (31, by + 6, hex_rgba("#FACC15")),
            (36, by + 9, hex_rgba("#22C55E")),
        ]
        for sx, sy, scol in spices:
            c.rect(sx, sy, 3, 3, scol)
            c.hline(sx, sx + 2, sy - 1, WOOD_LIGHT)

    # Lenço de chef no pescoço
    if neckerchief:
        c.hline(27, 36, by + 1, neckerchief)
        c.hline(28, 35, by + 2, neckerchief)
        c.px(31, by + 3, neckerchief)
        c.px(32, by + 3, neckerchief)
        c.px(31, by + 4, neckerchief)

    # Gravata-borboleta (Anfitrião)
    if bowtie:
        c.rect(28, by + 1, 2, 3, bowtie)
        c.rect(34, by + 1, 2, 3, bowtie)
        c.rect(30, by + 2, 4, 1, hex_rgba("#FF99C8"))
        c.px(31, by + 2, WHITE)

    # Linha separadora da barra do tronco
    c.hline(23, 40, by + 14, OUTLINE)


def draw_chibi_arms(
    c: PixelCanvas,
    y_off: int,
    sleeve_base: RGBA,
    sleeve_shade: RGBA,
    skin_base: RGBA,
    skin_shade: RGBA,
    left_up: bool = False,
    right_up: bool = False,
    rolled_sleeves: bool = False,
) -> None:
    by = 34 + y_off

    # Braço esquerdo
    if left_up:
        c.rect(18, by + 1, 4, 5, sleeve_base)
        c.vline(18, by + 1, by + 5, sleeve_shade)
        c.rect(16, by - 1, 4, 4, skin_base)
        c.hline(16, 19, by + 2, skin_shade)
        c.vline(20, by, by + 2, OUTLINE)
    else:
        c.rect(18, by + 1, 4, 6 if not rolled_sleeves else 4, sleeve_base)
        c.vline(18, by + 1, by + (6 if not rolled_sleeves else 4), sleeve_shade)
        if rolled_sleeves:
            c.rect(18, by + 5, 4, 2, skin_shade)
        c.rect(18, by + 7, 4, 4, skin_base)
        c.hline(18, 21, by + 10, skin_shade)
        c.hline(18, 21, by + 6, OUTLINE)

    # Braço direito
    if right_up:
        c.rect(42, by + 1, 4, 5, sleeve_base)
        c.vline(45, by + 1, by + 5, sleeve_shade)
        c.rect(44, by - 1, 4, 4, skin_base)
        c.hline(44, 47, by + 2, skin_shade)
        c.vline(43, by, by + 2, OUTLINE)
    else:
        c.rect(42, by + 1, 4, 6 if not rolled_sleeves else 4, sleeve_base)
        c.vline(45, by + 1, by + (6 if not rolled_sleeves else 4), sleeve_shade)
        if rolled_sleeves:
            c.rect(42, by + 5, 4, 2, skin_shade)
        c.rect(42, by + 7, 4, 4, skin_base)
        c.hline(42, 45, by + 10, skin_shade)
        c.hline(42, 45, by + 6, OUTLINE)


def draw_chibi_head(
    c: PixelCanvas,
    y_off: int,
    skin: Tuple[RGBA, RGBA, RGBA],
    eye_accent: RGBA,
    frame: int,
    expression: str = "smile",
    brows_color: Optional[RGBA] = None,
    glasses: Optional[RGBA] = None,
    cheek_color: RGBA = CHEEK_PINK,
) -> None:
    s_hi, s_base, s_shade = skin
    hy = 18 + y_off

    # Orelhinhas
    c.rect(20, hy + 6, 2, 3, s_shade)
    c.px(21, hy + 6, s_base)
    c.rect(42, hy + 6, 2, 3, s_shade)
    c.px(42, hy + 6, s_base)

    # Rosto arredondado chibi (x=22..41, y=hy..hy+13)
    for row in range(14):
        y = hy + row
        inset = 0
        if row == 0:
            inset = 2
        elif row == 1 or row == 12:
            inset = 1
        elif row == 13:
            inset = 2
        x0 = 22 + inset
        x1 = 41 - inset
        for x in range(x0, x1 + 1):
            if row <= 1 or row >= 12 or x == x0 or x == x1:
                col = s_shade
            elif row <= 4 and 24 <= x <= 36:
                col = s_hi
            else:
                col = s_base
            c.px(x, y, col)

    # Contorno interno sob o queixo
    c.hline(25, 38, hy + 14, OUTLINE)

    # Bochechas rosadinhas
    c.px(23, hy + 9, cheek_color)
    c.px(24, hy + 9, cheek_color)
    c.px(39, hy + 9, cheek_color)
    c.px(40, hy + 9, cheek_color)

    # Olhos RPG 8-bit (3x4 px) — pisca no frame 2!
    blink = frame == 2
    for ex in (25, 36):
        if blink:
            if expression in ("happy", "smile", "warm"):
                c.px(ex, hy + 6, OUTLINE)
                c.px(ex + 1, hy + 5, OUTLINE)
                c.px(ex + 2, hy + 6, OUTLINE)
            else:
                c.hline(ex, ex + 2, hy + 6, OUTLINE)
        else:
            c.rect(ex, hy + 4, 3, 4, OUTLINE)
            c.px(ex, hy + 4, WHITE)
            c.px(ex + 2, hy + 6, eye_accent)
            if expression == "dreamy":
                c.px(ex + 1, hy + 7, eye_accent)
                c.px(ex + 2, hy + 4, WHITE)

    # Sobrancelhas expressivas
    if brows_color:
        if expression == "determined":
            c.hline(25, 27, hy + 3, brows_color)
            c.px(28, hy + 4, brows_color)
            c.hline(36, 38, hy + 3, brows_color)
            c.px(35, hy + 4, brows_color)
        elif expression == "focused":
            c.hline(25, 28, hy + 3, brows_color)
            c.hline(35, 38, hy + 3, brows_color)
        else:
            c.hline(25, 27, hy + 2, brows_color)
            c.hline(36, 38, hy + 2, brows_color)

    # Expressão da boca
    mouth_c = hex_rgba("#6E3228")
    if expression == "happy":
        c.hline(29, 34, hy + 10, OUTLINE)
        c.rect(30, hy + 11, 4, 2, hex_rgba("#E11D48"))
        c.hline(30, 33, hy + 10, WHITE)
    elif expression == "smirk":
        c.hline(29, 33, hy + 11, mouth_c)
        c.px(34, hy + 10, mouth_c)
    elif expression == "focused":
        c.hline(29, 34, hy + 11, mouth_c)
    else:  # smile / warm / dreamy / curious
        c.px(29, hy + 10, mouth_c)
        c.hline(30, 33, hy + 11, mouth_c)
        c.px(34, hy + 10, mouth_c)

    # Óculos redondos pixelados com brilho violeta nítido (Paladar Analítico)
    if glasses:
        frame_c = hex_rgba("#2E1065")
        lens_tint = hex_rgba("#EDE9FE")
        glint = WHITE if frame % 2 == 0 else glasses
        for gx in (24, 35):
            # Aro arredondado (sem os 4 cantos!)
            c.hline(gx + 1, gx + 3, hy + 3, frame_c)
            c.hline(gx + 1, gx + 3, hy + 8, frame_c)
            c.vline(gx, hy + 4, hy + 7, frame_c)
            c.vline(gx + 4, hy + 4, hy + 7, frame_c)
            # Reflexo violeta vibrante nos cantinhos da lente
            c.px(gx + 1, hy + 4, glint)
            c.px(gx + 2, hy + 4, lens_tint)
            c.px(gx + 3, hy + 7, glasses)
        # Ponte dos óculos
        c.hline(29, 34, hy + 5, frame_c)


# ==============================================================================
# CHAPÉUS, CABELOS & ACESSÓRIOS DE CABEÇA (12 silhuetas super distintas!)
# ==============================================================================


def draw_hair_sides(
    c: PixelCanvas,
    y_off: int,
    hair_base: RGBA,
    hair_hi: RGBA,
    hair_shade: RGBA,
    style: str = "short",
) -> None:
    hy = 18 + y_off
    if style == "curly":
        for sx in (19, 41):
            c.rect(sx, hy + 2, 3, 6, hair_base)
            c.px(sx + 1, hy + 3, hair_hi)
            c.px(sx, hy + 7, hair_shade)
            c.px(sx + 2, hy + 8, hair_base)
        c.hline(23, 40, hy + 1, hair_base)
        c.px(26, hy + 2, hair_base)
        c.px(30, hy + 2, hair_hi)
        c.px(35, hy + 2, hair_base)
    elif style == "bangs":
        c.rect(22, hy, 20, 3, hair_base)
        c.hline(24, 39, hy + 1, hair_hi)
        c.rect(21, hy + 2, 2, 5, hair_shade)
        c.rect(41, hy + 2, 2, 5, hair_shade)
    elif style == "spiky":
        c.ellipse(31.5, hy - 1, 10.5, 5.2, hair_base)
        c.rect(21, hy - 3, 22, 5, hair_base)
        for sx in (22, 26, 30, 34, 38):
            c.rect(sx, hy - 7, 3, 4, hair_base)
            c.px(sx + 1, hy - 8, hair_hi)
            c.px(sx + 1, hy - 5, hair_hi)
        c.vline(21, hy, hy + 5, hair_shade)
        c.vline(42, hy, hy + 5, hair_shade)
    elif style == "afro_pomp":
        c.ellipse(31.5, hy - 3, 12.5, 7.0, hair_base)
        c.ellipse(27.5, hy - 5, 5.5, 3.8, hair_hi)
        c.ellipse(36.0, hy - 4, 4.8, 3.2, hair_hi)
        c.hline(22, 41, hy + 1, hair_shade)
        c.rect(20, hy, 3, 5, hair_shade)
        c.rect(41, hy, 3, 5, hair_shade)
    elif style == "bun_long":
        c.ellipse(31.5, hy - 7, 5.5, 4.0, hair_base)
        c.ellipse(30.0, hy - 8, 2.5, 1.8, hair_hi)
        c.rect(21, hy - 2, 22, 4, hair_base)
        c.rect(19, hy + 1, 3, 11, hair_base)
        c.rect(42, hy + 1, 3, 11, hair_base)
        c.vline(19, hy + 2, hy + 11, hair_shade)
        c.vline(44, hy + 2, hy + 11, hair_shade)
        c.px(20, hy + 3, hair_hi)
        c.px(43, hy + 3, hair_hi)
    elif style == "wavy_beach":
        c.rect(20, hy + 2, 3, 8, hair_base)
        c.rect(41, hy + 2, 3, 8, hair_base)
        c.px(19, hy + 8, hair_shade)
        c.px(44, hy + 8, hair_shade)
        c.px(21, hy + 4, hair_hi)
        c.px(42, hy + 4, hair_hi)
        c.hline(23, 39, hy + 1, hair_base)
    elif style == "neat_side":
        c.rect(21, hy, 22, 2, hair_base)
        c.rect(20, hy + 1, 3, 6, hair_base)
        c.rect(41, hy + 1, 3, 6, hair_base)
        c.px(21, hy + 2, hair_hi)
        c.px(42, hy + 2, hair_hi)


def draw_toque(
    c: PixelCanvas,
    y_off: int,
    band_color: RGBA,
    band_hi: RGBA,
    style: str = "classic",
    pin_color: Optional[RGBA] = None,
) -> None:
    """Desenha diferentes estilos de chapéu toque de chef."""
    hy = 18 + y_off

    if style == "tall":
        # Toque ALTO imponente (Chef de Brigada) — margem segura do topo!
        c.ellipse(26, hy - 9, 5.2, 4.0, WHITE)
        c.ellipse(32, hy - 10, 5.8, 4.4, WHITE)
        c.ellipse(37, hy - 9, 5.2, 4.0, OFFWHITE)
        c.rect(22, hy - 9, 20, 8, WHITE)
        for px in (25, 29, 34, 38):
            c.vline(px, hy - 9, hy - 3, TOQUE_SHADE)
        c.rect(39, hy - 9, 3, 8, TOQUE_SHADE)
        c.rect(21, hy - 2, 22, 3, band_color)
        c.hline(22, 41, hy - 2, band_hi)
        c.hline(21, 42, hy + 1, OUTLINE)
        if pin_color:
            c.rect(31, hy - 2, 2, 2, pin_color)

    elif style == "tilted":
        # Toque inclinado artístico (Alquimista) com pin de estrelinha dourada bem visível!
        c.ellipse(24, hy - 9, 5.5, 4.2, WHITE)
        c.ellipse(30, hy - 10, 5.8, 4.5, WHITE)
        c.ellipse(36, hy - 8, 5.2, 4.0, TOQUE_SHADE)
        c.rect(21, hy - 8, 20, 7, OFFWHITE)
        c.vline(27, hy - 8, hy - 2, TOQUE_SHADE)
        c.vline(33, hy - 8, hy - 2, TOQUE_SHADE)
        c.rect(21, hy - 2, 22, 3, band_color)
        c.hline(22, 41, hy - 2, band_hi)
        c.hline(21, 42, hy + 1, OUTLINE)
        if pin_color:
            # Estrelinha dourada com base escura sobre o chapéu para saltar!
            c.rect(24, hy - 6, 3, 3, GOLD_DARK)
            draw_sparkle(c, 25, hy - 5, pin_color, big=True, core=WHITE)

    elif style == "low_bandana":
        # Toque baixo + bandana vermelho-brasa na testa
        c.ellipse(27, hy - 7, 5.0, 3.5, WHITE)
        c.ellipse(32, hy - 8, 5.5, 3.8, WHITE)
        c.ellipse(36, hy - 7, 5.0, 3.5, TOQUE_SHADE)
        c.rect(22, hy - 6, 20, 4, OFFWHITE)
        c.rect(21, hy - 2, 22, 4, band_color)
        c.hline(22, 41, hy - 1, band_hi)
        c.hline(21, 42, hy + 2, OUTLINE)

    elif style == "patissier":
        # Chapéu pâtissier arredondado e fofinho com laço dourado-baunilha destacado!
        c.ellipse(31.5, hy - 7, 11.5, 5.8, WHITE)
        c.ellipse(27.5, hy - 9, 5.5, 3.2, WHITE)
        c.ellipse(36.0, hy - 6, 5.5, 3.8, TOQUE_SHADE)
        c.rect(22, hy - 3, 20, 3, band_color)
        c.hline(22, 41, hy - 3, band_hi)
        c.hline(21, 42, hy, OUTLINE)
        # Laço dourado com sombra quente bem legível na lateral
        c.rect(21, hy - 5, 7, 4, GOLD_DARK)
        c.rect(22, hy - 4, 2, 2, GOLD_LIGHT)
        c.rect(25, hy - 4, 2, 2, GOLD_LIGHT)
        c.px(24, hy - 3, WHITE)

    elif style == "visionario":
        c.ellipse(26, hy - 9, 5.5, 4.0, WHITE)
        c.ellipse(32, hy - 10, 6.0, 4.3, WHITE)
        c.ellipse(37, hy - 9, 5.5, 4.0, TOQUE_SHADE)
        c.rect(22, hy - 8, 20, 6, OFFWHITE)
        c.rect(21, hy - 2, 22, 3, band_color)
        c.hline(22, 41, hy - 2, band_hi)
        c.hline(21, 42, hy + 1, OUTLINE)
        c.rect(30, hy - 3, 4, 3, GOLD_DARK)
        c.rect(31, hy - 2, 2, 2, GOLD_LIGHT)
        c.px(31, hy - 2, WHITE)

    elif style == "bistro":
        c.ellipse(31.5, hy - 5, 11.5, 4.2, band_color)
        c.ellipse(28.5, hy - 6, 6.5, 2.5, band_hi)
        c.rect(21, hy - 2, 22, 3, OUTLINE)
        c.hline(22, 41, hy - 1, GOLD)
        c.px(31, hy - 10, GOLD)
        c.px(32, hy - 10, GOLD_LIGHT)

    else:  # classic
        c.ellipse(26, hy - 8, 5.0, 3.6, WHITE)
        c.ellipse(32, hy - 9, 5.5, 4.0, WHITE)
        c.ellipse(37, hy - 8, 5.0, 3.6, TOQUE_SHADE)
        c.rect(22, hy - 7, 20, 6, OFFWHITE)
        c.rect(21, hy - 2, 22, 3, band_color)
        c.hline(22, 41, hy - 2, band_hi)
        c.hline(21, 42, hy + 1, OUTLINE)


# ==============================================================================
# ITENS CULINÁRIOS PIXEL ART (nítidos, maiores e encaixados nas mãozinhas!)
# ==============================================================================


def draw_elixir_flask(c: PixelCanvas, x: int, y: int, frame: int) -> None:
    """Frasco de vidro brilhante com elixir de caju e fumaça cintilante."""
    pal = {
        "k": OUTLINE,
        "w": WOOD_LIGHT,
        "g": hex_rgba("#E0F2FE"),
        "s": hex_rgba("#BAE6FD"),
        "e": hex_rgba("#FF6B9D"),
        "c": hex_rgba("#FBBF24"),
        "h": WHITE,
    }
    rows = [
        "...kwwk...",
        "...kggk...",
        "....gg....",
        "..kkggkk..",
        ".kghccggk.",
        "kghccceegk",
        "kgceeeeeek",
        "kgeeeeeeek",
        ".keeeeeeek",
        "..kkkkkkk.",
    ]
    c.stamp(x, y, rows, pal)
    draw_steam_wisp(c, x + 4, y - 2, frame, hex_rgba("#FF99C8"), GOLD_LIGHT)
    if frame % 2 == 0:
        draw_sparkle(c, x + 8, y - 5, GOLD_LIGHT, big=True)
    else:
        draw_sparkle(c, x + 1, y - 6, hex_rgba("#FF6B9D"), big=True)


def draw_wok_fire(c: PixelCanvas, x: int, y: int, frame: int) -> None:
    """Frigideira wok preta com labareda pixelada ALTA em 4 frames."""
    flames = [
        [
            ".....y....",
            "....yoy...",
            "..y.yoroy.",
            "..yoorooy.",
            ".ryooooor.",
            "..rrrrrrr.",
        ],
        [
            "...y...y..",
            "...yo.yoy.",
            "..yoooroy.",
            ".yrooooor.",
            ".rrooooyr.",
            "..rrrrrrr.",
        ],
        [
            "....y.....",
            "...yoy.y..",
            "..yoooroy.",
            ".yooooorr.",
            ".ryoooorr.",
            "..rrrrrrr.",
        ],
        [
            "......y...",
            "..y..yoy..",
            "..yoorooy.",
            ".yrooooor.",
            ".rroooyrr.",
            "..rrrrrrr.",
        ],
    ]
    fpal = {
        "y": hex_rgba("#FEF08A"),
        "o": hex_rgba("#FB923C"),
        "r": hex_rgba("#FF4D2E"),
    }
    c.stamp(x + 2, y - 6, flames[frame % 4], fpal)

    wpal = {
        "k": OUTLINE,
        "d": hex_rgba("#1E293B"),
        "m": hex_rgba("#475569"),
        "h": SILVER,
        "w": WOOD,
    }
    wok = [
        "wwwkhhhhhhhhhk",
        "...kddddmmmmmk",
        "....kdddddddk.",
        ".....kkkkkkk..",
    ]
    c.stamp(x, y, wok, wpal)


def draw_clipboard(c: PixelCanvas, x: int, y: int) -> None:
    """Prancheta de comandas de brigada."""
    pal = {
        "k": OUTLINE,
        "w": WOOD,
        "l": WOOD_LIGHT,
        "m": GOLD,
        "p": WHITE,
        "t": hex_rgba("#94A3B8"),
        "r": MAGENTA,
    }
    rows = [
        "..kmmk..",
        "klppppwk",
        "klprptwk",
        "klppppwk",
        "klptptwk",
        "klprptwk",
        "klppppwk",
        "kwwwwwwk",
    ]
    c.stamp(x, y, rows, pal)


def draw_tasting_spoon(c: PixelCanvas, x: int, y: int, frame: int) -> None:
    """Colher de degustação prateada brilhante."""
    pal = {"k": OUTLINE, "s": SILVER, "h": WHITE, "d": SILVER_DARK}
    rows = [
        ".khhk.",
        "khssdk",
        "kssddk",
        ".kssk.",
        "..ks..",
        "..ks..",
        "..ks..",
        "..kd..",
        "..kd..",
    ]
    c.stamp(x, y - (1 if frame in (1, 2) else 0), rows, pal)


def draw_mortar_spices(c: PixelCanvas, x: int, y: int, frame: int) -> None:
    """Pilão de madeira com pimentas vermelhas e ervas verdes."""
    pal = {
        "k": OUTLINE,
        "w": WOOD,
        "l": WOOD_LIGHT,
        "d": WOOD_DARK,
        "r": hex_rgba("#EF4444"),
        "o": hex_rgba("#F97316"),
        "g": hex_rgba("#22C55E"),
        "y": hex_rgba("#FACC15"),
    }
    rows = [
        "......ll..",
        ".....lw...",
        ".grrwggg..",
        "krgoyygrrk",
        "klllllllwk",
        "kwwwwwwwdk",
        ".kwwwwwdk.",
        "..kddddk..",
        ".kddddddk.",
    ]
    c.stamp(x, y, rows, pal)
    aroma_y = y - 2 - (frame % 2)
    c.px(x + 2, aroma_y, hex_rgba("#4ADE80"))
    c.px(x + 7, aroma_y - 1, hex_rgba("#FACC15"))


def draw_thermometer(c: PixelCanvas, x: int, y: int, frame: int) -> None:
    """Termômetro culinário digital."""
    led = hex_rgba("#C084FC") if frame % 2 == 0 else hex_rgba("#38BDF8")
    pal = {"k": OUTLINE, "b": hex_rgba("#312E81"), "l": led, "s": SILVER, "h": WHITE}
    rows = [
        ".kkkk.",
        "kbllbk",
        "kbhhbk",
        ".kbbk.",
        "..ks..",
        "..ks..",
        "..ks..",
        "..kh..",
        "..ks..",
    ]
    c.stamp(x, y, rows, pal)


def draw_magnifying_glass(c: PixelCanvas, x: int, y: int, frame: int) -> None:
    """Lupa pixelada de brilho violeta bem reconhecível."""
    pal = {
        "k": OUTLINE,
        "g": hex_rgba("#C4B5FD") if frame % 2 == 0 else hex_rgba("#E9D5FF"),
        "h": WHITE,
        "r": hex_rgba("#7C3AED"),
        "w": WOOD_LIGHT,
    }
    rows = [
        "..kkkkk..",
        ".krhhgrk.",
        "krhggggrk",
        "krgggggrk",
        "krgggggrk",
        ".krgggrk.",
        "..kkkkk..",
        "..kw.....",
        ".kw......",
    ]
    c.stamp(x, y, rows, pal)


def draw_cloche_tray(c: PixelCanvas, x: int, y: int, frame: int) -> None:
    """Bandeja prateada com cloche reluzente."""
    pal = {
        "k": OUTLINE,
        "g": GOLD,
        "h": WHITE,
        "s": SILVER_LIGHT,
        "m": SILVER,
        "d": SILVER_DARK,
    }
    rows = [
        ".....gg.....",
        "...kksskk...",
        "..kshhssmk..",
        ".kshssssmmk.",
        ".ksssssmmdk.",
        "kkmmmmmmmmkk",
        "kddddddddddk",
    ]
    dy = -1 if frame in (1, 2) else 0
    c.stamp(x, y + dy, rows, pal)


def draw_coffee_cup(c: PixelCanvas, x: int, y: int, frame: int) -> None:
    """Xícara de café fumegante."""
    pal = {
        "k": OUTLINE,
        "w": WHITE,
        "s": SILVER,
        "c": hex_rgba("#5C3317"),
        "a": hex_rgba("#F59E0B"),
    }
    rows = [
        "kcccccck..",
        "kwwwwwwkk.",
        "kwwaawwwkk",
        "kwwaawwk.k",
        "kwwwwwskk.",
        ".kssssk...",
    ]
    c.stamp(x, y, rows, pal)
    draw_steam_wisp(c, x + 3, y - 2, frame, WHITE, GOLD_LIGHT)
    draw_steam_wisp(c, x + 6, y - 3, (frame + 2) % 4, OFFWHITE, GOLD)


def draw_chef_knife(c: PixelCanvas, x: int, y: int, frame: int) -> None:
    """Faca do chef prateada icônica com brilho na lâmina."""
    glint = WHITE if frame % 2 == 0 else SILVER_LIGHT
    pal = {
        "k": OUTLINE,
        "h": glint,
        "s": SILVER,
        "d": SILVER_DARK,
        "w": hex_rgba("#27272A"),
        "g": hex_rgba("#F59E0B"),
    }
    rows = [
        "....kk..",
        "...khsk.",
        "..khhsk.",
        "..khssk.",
        ".khhddk.",
        ".khssdk.",
        ".kssddk.",
        "..kgggk.",
        "..kwwk..",
        "..kwwk..",
        "..kwwk..",
    ]
    c.stamp(x, y, rows, pal)


def draw_clay_pot(c: PixelCanvas, x: int, y: int, frame: int) -> None:
    """Panela de barro potiguar fumegante com coração no vapor."""
    pal = {
        "k": OUTLINE,
        "l": hex_rgba("#EA8C55"),
        "b": hex_rgba("#C85A28"),
        "d": hex_rgba("#8C3614"),
        "h": hex_rgba("#FDBA74"),
    }
    rows = [
        "....kllk....",
        "..kkhllbbk..",
        ".kbbbbbbbbk.",
        "kkllllllllkk",
        "kdlbbbbbbddk",
        ".kdbbbbbddk.",
        "..kddddddk..",
        "...kkkkkk...",
    ]
    c.stamp(x, y, rows, pal)
    hy = y - 6 - (frame % 2)
    draw_heart_mini(c, x + 4, hy, hex_rgba("#FB7185"), hi=WHITE)


def draw_taco_skewer(c: PixelCanvas, x: int, y: int, frame: int) -> None:
    """Taco / espetinho tropical super colorido."""
    pal = {
        "k": OUTLINE,
        "t": hex_rgba("#FBBF24"),
        "d": hex_rgba("#D97706"),
        "g": hex_rgba("#22C55E"),
        "r": hex_rgba("#EF4444"),
        "c": hex_rgba("#FEF08A"),
        "p": hex_rgba("#F472B6"),
    }
    rows = [
        "...grcg...",
        "..grprcg..",
        ".kttttttk.",
        "ktttddtttk",
        "kttddddttk",
        ".kddddddk.",
    ]
    dy = -1 if frame in (1, 2) else 0
    c.stamp(x, y + dy, rows, pal)


def draw_palm_leaf(c: PixelCanvas, x: int, y: int, frame: int) -> None:
    """Folha de coqueiro estilizada balançando com a brisa de Touros."""
    pal = {"g": hex_rgba("#10B981"), "l": hex_rgba("#6EE7B7"), "d": hex_rgba("#047857")}
    rows = [
        "....llg...",
        "..llggg...",
        ".lggdgg...",
        "gg.dg.g...",
        "...d......",
        "..d.......",
    ]
    dx = 1 if frame in (1, 2) else 0
    c.stamp(x + dx, y, rows, pal)


def draw_piping_bag(c: PixelCanvas, x: int, y: int, frame: int) -> None:
    """Saco de confeitar rosa-creme com bico metálico e gotinha de glacê."""
    pal = {
        "k": OUTLINE,
        "w": WHITE,
        "p": hex_rgba("#F9A8D4"),
        "m": hex_rgba("#F472B6"),
        "s": SILVER,
        "g": hex_rgba("#EC4899"),
    }
    rows = [
        ".kppk....",
        "kpwwpk...",
        ".kpwwmk..",
        "..kpwmmk.",
        "...kssmk.",
        "....kssk.",
        ".....kg.." if frame % 2 == 0 else ".........",
    ]
    c.stamp(x, y, rows, pal)


def draw_cupcake(c: PixelCanvas, x: int, y: int, frame: int) -> None:
    """Cupcake / entremets milimetricamente decorado com cereja brilhante."""
    pal = {
        "k": OUTLINE,
        "r": hex_rgba("#E11D48"),
        "h": WHITE,
        "p": hex_rgba("#F9A8D4"),
        "m": hex_rgba("#F472B6"),
        "y": hex_rgba("#FDE047"),
        "d": hex_rgba("#CA8A04"),
    }
    rows = [
        "...khrk...",
        "..kppmpk..",
        ".kphppmmk.",
        "kppppmmmmk",
        ".kyyddyyk.",
        ".kydddyyk.",
        "..kddddk..",
    ]
    dy = -1 if frame == 1 else 0
    c.stamp(x, y + dy, rows, pal)


def draw_caju_plate(c: PixelCanvas, x: int, y: int, frame: int) -> None:
    """Prato autoral branco com caju potiguar bem vibrante."""
    pal = {
        "k": OUTLINE,
        "g": hex_rgba("#10B981"),
        "c": hex_rgba("#84CC16"),
        "d": hex_rgba("#4D7C0F"),
        "y": hex_rgba("#FDE047"),
        "o": hex_rgba("#F97316"),
        "r": hex_rgba("#EA580C"),
        "w": WHITE,
        "s": SILVER,
    }
    rows = [
        "....kcdk...",
        "...kccdk...",
        "..kyyoor...",
        "..kyyoor...",
        ".kwwyyrwwk.",
        "kwwwwwwwwwk",
        ".ksssssssk.",
    ]
    dy = -1 if frame in (1, 2) else 0
    c.stamp(x, y + dy, rows, pal)


def draw_mini_lighthouse(c: PixelCanvas, x: int, y: int, frame: int) -> None:
    """Mini Farol de Touros brilhando no canto superior direito!"""
    beam = GOLD_LIGHT if frame % 2 == 0 else GOLD
    pal = {
        "k": OUTLINE,
        "r": hex_rgba("#E00064"),
        "w": WHITE,
        "b": beam,
        "g": GOLD,
    }
    rows = [
        "b...kggk...b",
        ".bbbkbbkbbb.",
        "....kwwk....",
        "...krrrrk...",
        "...kwwwwk...",
        "..krrrrrrk..",
        "..kwwwwwwk..",
        ".krrrrrrrrk.",
    ]
    c.stamp(x, y, rows, pal)


def draw_ruby_glass(c: PixelCanvas, x: int, y: int, frame: int) -> None:
    """Taça de cristal transparente com infusão rubi reluzente."""
    pal = {
        "k": OUTLINE,
        "g": hex_rgba("#E0F2FE"),
        "h": WHITE,
        "r": hex_rgba("#E11D48"),
        "p": hex_rgba("#FB7185"),
    }
    rows = [
        ".kggggk.",
        "kghpprgk",
        "kgrrrrgk",
        ".krrrrk.",
        "..kggk..",
        "...kg...",
        "...kg...",
        "..kggk..",
    ]
    dy = -1 if frame in (1, 2) else 0
    c.stamp(x, y + dy, rows, pal)


def draw_fruit_plate(c: PixelCanvas, x: int, y: int) -> None:
    """Pequeno prato de harmonização com frutas tropicais."""
    pal = {
        "k": OUTLINE,
        "w": WHITE,
        "s": SILVER,
        "p": hex_rgba("#A855F7"),
        "y": hex_rgba("#FACC15"),
        "g": hex_rgba("#22C55E"),
        "r": hex_rgba("#EC4899"),
    }
    rows = [
        "..gp.ry..",
        ".kppryyk.",
        "kwwwwwwwk",
        ".ksssssk.",
    ]
    c.stamp(x, y, rows, pal)


# ==============================================================================
# 0. ORÁCULO — CHEF BRASA (CHAMA VIVA POTIGUAR + CALDEIRÃO CRISTALINO)
# ==============================================================================


def render_chef_brasa(frame: int) -> PixelCanvas:
    bg = make_background(shadow_cx=31.5, shadow_cy=56.0, shadow_rx=16.5, shadow_ry=3.2)
    fg = PixelCanvas()

    bob = -1 if frame in (1, 2) else 0

    F_CORE = hex_rgba("#FFF5B8")
    F_GOLD = hex_rgba("#F8D872")
    F_ORANGE = hex_rgba("#FF6B35")
    F_MAG = MAGENTA

    # --- Corpo principal de chama viva ---
    cy = 34 + bob
    fg.ellipse(31.5, cy + 5, 14.5, 14.2, F_MAG)
    fg.ellipse(31.5, cy - 3, 12.2, 11.5, F_MAG)

    # Linguetas de fogo laterais dançando nos 4 frames
    wiggle_l = [0, -1, 0, 1][frame]
    wiggle_r = [0, 1, 0, -1][frame]
    fg.ellipse(16.5, cy + 2 + wiggle_l, 4.0, 7.5, F_MAG)
    fg.ellipse(15.0, cy - 4 + wiggle_l, 2.5, 4.5, F_MAG)
    fg.px(14, cy - 9 + wiggle_l, F_MAG)
    fg.ellipse(17.5, cy + 3 + wiggle_l, 2.5, 5.5, F_ORANGE)

    fg.ellipse(46.5, cy + 2 + wiggle_r, 4.0, 7.5, F_MAG)
    fg.ellipse(48.0, cy - 4 + wiggle_r, 2.5, 4.5, F_MAG)
    fg.px(49, cy - 9 + wiggle_r, F_MAG)
    fg.ellipse(45.5, cy + 3 + wiggle_r, 2.5, 5.5, F_ORANGE)

    # Camada laranja-brasa
    fg.ellipse(31.5, cy + 5, 12.2, 12.2, F_ORANGE)
    fg.ellipse(31.5, cy - 2, 10.4, 9.5, F_ORANGE)

    # Camada amarelo-dourado
    fg.ellipse(31.5, cy + 4, 9.6, 9.8, F_GOLD)
    fg.ellipse(31.5, cy - 2, 8.8, 7.8, F_GOLD)

    # Núcleo brilhante no rosto
    fg.ellipse(31.5, cy - 1, 6.8, 5.5, F_CORE)

    # Colher de pau encantada (lado esquerdo, inclinada para cima)
    spoon_dy = -1 if frame in (1, 2) else 0
    for i in range(13):
        sx = 10 + i // 2
        sy = 27 + i + spoon_dy
        fg.px(sx, sy, WOOD_DARK)
        fg.px(sx + 1, sy, WOOD)
        if i % 3 == 0:
            fg.px(sx + 1, sy, WOOD_LIGHT)
    fg.ellipse(9.5, 25.0 + spoon_dy, 3.2, 4.2, WOOD)
    fg.ellipse(9.0, 24.5 + spoon_dy, 1.8, 2.5, WOOD_LIGHT)
    fg.px(8, 23 + spoon_dy, GOLD_LIGHT)

    # Mãozinha flamejante esquerda com contorninho interno
    fg.ellipse(16.5, 38.0 + bob, 3.2, 2.6, OUTLINE)
    fg.ellipse(16.5, 38.0 + bob, 2.4, 1.8, F_ORANGE)
    fg.ellipse(16.5, 38.0 + bob, 1.4, 1.1, F_GOLD)

    # Mãozinha flamejante direita pairando magicamente sobre o caldeirão
    hand_dy = -1 if frame in (2, 3) else 0
    fg.ellipse(45.0, 39.0 + hand_dy, 3.4, 2.6, OUTLINE)
    fg.ellipse(45.0, 39.0 + hand_dy, 2.5, 1.8, F_ORANGE)
    fg.ellipse(45.0, 39.0 + hand_dy, 1.5, 1.1, F_GOLD)

    # --- Chapéu Toque de Chef Branco Engomado firmemente assentado (levemente inclinado) ---
    ty = 20 + bob
    fg.ellipse(25.0, ty - 7, 5.5, 4.4, WHITE)
    fg.ellipse(31.5, ty - 9, 6.2, 5.0, WHITE)
    fg.ellipse(38.0, ty - 6, 5.5, 4.4, OFFWHITE)
    fg.rect(22, ty - 7, 21, 7, OFFWHITE)
    fg.vline(26, ty - 8, ty - 2, TOQUE_SHADE)
    fg.vline(31, ty - 9, ty - 2, TOQUE_SHADE)
    fg.vline(36, ty - 8, ty - 2, TOQUE_SHADE)
    fg.rect(39, ty - 6, 3, 5, TOQUE_SHADE)
    # Faixa Magenta Baixinha News (#E00064) assentada sobre a cabeça de fogo
    fg.rect(21, ty - 1, 22, 3, F_MAG)
    fg.hline(22, 41, ty - 1, MAGENTA_LIGHT)
    fg.hline(21, 42, ty + 2, OUTLINE)
    fg.rect(30, ty - 1, 3, 3, GOLD)
    fg.px(31, ty, WHITE)

    # --- Rosto expressivo do Chef Brasa ---
    ey = 25 + bob
    # Sobrancelhas expressivas de faísca (bem nítidas sobre o núcleo dourado!)
    fg.line(24, ey - 1, 27, ey - 2, F_MAG)
    fg.px(25, ey - 2, F_ORANGE)
    fg.line(39, ey - 1, 36, ey - 2, F_MAG)
    fg.px(38, ey - 2, F_ORANGE)

    # Olhos grandes RPG brilhantes acolhedores
    blink = frame == 2
    for ex in (25, 35):
        if blink:
            fg.px(ex, ey + 2, OUTLINE)
            fg.px(ex + 1, ey + 1, OUTLINE)
            fg.px(ex + 2, ey + 1, OUTLINE)
            fg.px(ex + 3, ey + 2, OUTLINE)
        else:
            fg.rect(ex, ey, 4, 5, OUTLINE)
            fg.px(ex + 1, ey + 1, WHITE)
            fg.px(ex, ey + 1, WHITE)
            fg.px(ex + 2, ey + 3, GOLD)
            fg.px(ex + 3, ey + 3, MAGENTA_LIGHT)

    # Bochechas quentes
    fg.rect(22, ey + 5, 2, 2, F_ORANGE)
    fg.rect(39, ey + 5, 2, 2, F_ORANGE)

    # Sorriso acolhedor carismático
    fg.px(28, ey + 6, OUTLINE)
    fg.hline(29, 34, ey + 7, OUTLINE)
    fg.px(35, ey + 6, OUTLINE)
    fg.hline(30, 33, ey + 8, F_MAG)

    # --- Caldeirão Cristalino Translúcido com contorno escuro próprio para saltar do corpo! ---
    cy_pot = 47
    C_LIGHT = hex_rgba("#E0FBFC")
    C_ICE = hex_rgba("#90E0EF")
    C_MID = hex_rgba("#48CAE4")
    C_DEEP = hex_rgba("#0077B6")

    # Contorno escuro interno em volta do caldeirão inteiro para separá-lo da chama
    fg.ellipse(31.5, cy_pot + 1, 10.2, 7.2, OUTLINE)
    fg.rect(22, cy_pot - 6, 20, 4, OUTLINE)

    # Pés dourados do caldeirão
    fg.rect(25, cy_pot + 6, 3, 2, GOLD_DARK)
    fg.rect(36, cy_pot + 6, 3, 2, GOLD_DARK)
    # Alças laterais douradas
    fg.rect(20, cy_pot - 1, 3, 4, OUTLINE)
    fg.rect(21, cy_pot, 1, 2, GOLD)
    fg.rect(41, cy_pot - 1, 3, 4, OUTLINE)
    fg.rect(42, cy_pot, 1, 2, GOLD)
    # Corpo esférico translúcido do caldeirão cristalino
    fg.ellipse(31.5, cy_pot + 1, 9.0, 6.0, C_MID)
    fg.ellipse(31.5, cy_pot + 2, 8.0, 4.6, C_DEEP)
    fg.ellipse(30.5, cy_pot, 7.0, 4.3, C_ICE)
    # Brilho cristalino grande (canto superior esquerdo)
    fg.ellipse(27.5, cy_pot - 0.5, 2.5, 2.0, C_LIGHT)
    fg.px(26, cy_pot - 1, WHITE)
    fg.px(27, cy_pot - 1, WHITE)
    # Estrelinha mágica dentro do caldeirão cristalino
    if frame % 2 == 0:
        draw_sparkle(c=fg, x=35, y=cy_pot + 2, color=GOLD, big=True, core=WHITE)
    else:
        draw_sparkle(c=fg, x=34, y=cy_pot + 1, color=MAGENTA_LIGHT, big=True, core=WHITE)

    # Aro dourado do caldeirão + caldo mágico borbulhante magenta-âmbar
    fg.hline(23, 40, cy_pot - 4, GOLD)
    fg.hline(24, 39, cy_pot - 3, GOLD_DARK)
    fg.hline(24, 39, cy_pot - 5, F_MAG)
    fg.hline(26, 37, cy_pot - 5, MAGENTA_LIGHT)

    # Bolhinhas mágicas subindo da boca do caldeirão
    b1 = [0, -1, -2, -1][frame]
    b2 = [-2, -1, 0, -1][frame]
    fg.rect(26, cy_pot - 8 + b1, 2, 2, MAGENTA_LIGHT)
    fg.px(26, cy_pot - 8 + b1, WHITE)
    fg.rect(35, cy_pot - 8 + b2, 2, 2, GOLD)
    fg.px(35, cy_pot - 8 + b2, WHITE)

    fg.apply_outline(OUTLINE)
    fg.composite_over(bg)

    # Partículas mágicas cintilantes ao redor
    stars = [
        (9, 13, GOLD_LIGHT, frame % 2 == 0),
        (54, 15, MAGENTA_LIGHT, frame % 2 == 1),
        (55, 31, C_ICE, frame % 2 == 0),
        (8, 49, GOLD, frame % 2 == 1),
        (53, 48, GOLD_LIGHT, frame % 2 == 0),
    ]
    for sx, sy, col, big in stars:
        draw_sparkle(fg, sx, sy - (1 if frame == 1 else 0), col, big=big)

    draw_steam_wisp(fg, 47, 29, frame, C_LIGHT, MAGENTA_LIGHT)
    draw_steam_wisp(fg, 13, 18, (frame + 2) % 4, GOLD_LIGHT, F_ORANGE)
    return fg


# ==============================================================================
# OS 12 ARQUÉTIPOS GASTRONÔMICOS (cada um com silhueta, cor e item próprios!)
# ==============================================================================


def render_gastro_alquimista(frame: int) -> PixelCanvas:
    bg = make_background()
    fg = PixelCanvas()
    bob = -1 if frame in (1, 2) else 0

    draw_chibi_legs(
        fg,
        pants_base=hex_rgba("#3B1D38"),
        pants_shade=hex_rgba("#240E22"),
        shoe_base=hex_rgba("#9D174D"),
        shoe_hi=hex_rgba("#FF6B9D"),
    )
    draw_chibi_body(
        fg,
        y_off=bob,
        shirt_light=WHITE,
        shirt_base=hex_rgba("#FDF2F8"),
        shirt_shade=TOQUE_SHADE,
        apron_base=hex_rgba("#9D174D"),
        apron_shade=hex_rgba("#6B0F35"),
        apron_hi=hex_rgba("#DB2777"),
        trim_color=GOLD,
        apron_splatters=True,
    )
    draw_chibi_arms(
        fg,
        y_off=bob,
        sleeve_base=hex_rgba("#FDF2F8"),
        sleeve_shade=TOQUE_SHADE,
        skin_base=SKINS["dourada"][1],
        skin_shade=SKINS["dourada"][2],
        left_up=False,
        right_up=True,
    )
    draw_chibi_head(
        fg,
        y_off=bob,
        skin=SKINS["dourada"],
        eye_accent=hex_rgba("#FF6B9D"),
        frame=frame,
        expression="dreamy",
        brows_color=hex_rgba("#581C3E"),
    )
    draw_hair_sides(
        fg,
        y_off=bob,
        hair_base=hex_rgba("#581C3E"),
        hair_hi=hex_rgba("#8B2D62"),
        hair_shade=hex_rgba("#350E24"),
        style="curly",
    )
    draw_toque(
        fg,
        y_off=bob,
        band_color=hex_rgba("#FF6B9D"),
        band_hi=hex_rgba("#FFB3CD"),
        style="tilted",
        pin_color=GOLD,
    )
    # Item principal: frasco brilhante com elixir de caju encaixado na mão direita
    draw_elixir_flask(fg, 45, 28 + bob, frame)
    # Mini caju na mão esquerda
    fg.ellipse(15, 42 + bob, 2.3, 2.8, hex_rgba("#F59E0B"))
    fg.px(15, 39 + bob, hex_rgba("#84CC16"))

    fg.apply_outline(OUTLINE)
    fg.composite_over(bg)
    draw_sparkle(fg, 10, 16, hex_rgba("#FF6B9D"), big=frame % 2 == 0)
    draw_sparkle(fg, 55, 14, GOLD_LIGHT, big=frame % 2 == 1)
    draw_sparkle(fg, 11, 33, GOLD, big=frame % 2 == 1)
    return fg


def render_gastro_salva_servico(frame: int) -> PixelCanvas:
    bg = make_background()
    fg = PixelCanvas()
    bob = -1 if frame in (1, 2) else 0

    draw_chibi_legs(
        fg,
        pants_base=hex_rgba("#27272A"),
        pants_shade=hex_rgba("#18181B"),
        shoe_base=hex_rgba("#DC2626"),
        shoe_hi=hex_rgba("#FF5E3A"),
    )
    draw_chibi_body(
        fg,
        y_off=bob,
        shirt_light=WHITE,
        shirt_base=hex_rgba("#F1F5F9"),
        shirt_shade=hex_rgba("#CBD5E1"),
        apron_base=hex_rgba("#334155"),
        apron_shade=hex_rgba("#1E293B"),
        trim_color=hex_rgba("#FF5E3A"),
        neckerchief=hex_rgba("#FF5E3A"),
    )
    draw_chibi_arms(
        fg,
        y_off=bob,
        sleeve_base=hex_rgba("#F1F5F9"),
        sleeve_shade=hex_rgba("#CBD5E1"),
        skin_base=SKINS["morena"][1],
        skin_shade=SKINS["morena"][2],
        left_up=False,
        right_up=True,
        rolled_sleeves=True,
    )
    draw_chibi_head(
        fg,
        y_off=bob,
        skin=SKINS["morena"],
        eye_accent=hex_rgba("#FF5E3A"),
        frame=frame,
        expression="smirk",
        brows_color=hex_rgba("#3A241B"),
    )
    draw_hair_sides(
        fg,
        y_off=bob,
        hair_base=hex_rgba("#3A241B"),
        hair_hi=hex_rgba("#5C3B2D"),
        hair_shade=hex_rgba("#1E120D"),
        style="neat_side",
    )
    draw_toque(
        fg,
        y_off=bob,
        band_color=hex_rgba("#FF5E3A"),
        band_hi=hex_rgba("#FF9B71"),
        style="low_bandana",
    )
    # Pontas da bandana esvoaçando para a direita (animadas!)
    by = 17 + bob
    dy1 = 0 if frame % 2 == 0 else -1
    dy2 = 1 if frame % 2 == 0 else 0
    fg.line(43, by, 49, by + dy1, hex_rgba("#FF5E3A"))
    fg.line(43, by + 1, 50, by + 1 + dy1, hex_rgba("#DC2626"))
    fg.line(43, by + 2, 48, by + 3 + dy2, hex_rgba("#FF5E3A"))

    # Item principal: Wok grande em chamas altas na mão direita!
    draw_wok_fire(fg, 45, 34 + bob, frame)
    # Espátula rápida na mão esquerda
    fg.vline(15, 36 + bob, 44 + bob, SILVER_DARK)
    fg.rect(13, 33 + bob, 5, 4, SILVER)
    fg.px(14, 34 + bob, WHITE)

    fg.apply_outline(OUTLINE)
    fg.composite_over(bg)
    draw_sparkle(fg, 10, 15, hex_rgba("#FF5E3A"), big=frame % 2 == 0)
    draw_sparkle(fg, 56, 17, GOLD_LIGHT, big=frame % 2 == 1)
    return fg


def render_gastro_chef_brigada(frame: int) -> PixelCanvas:
    bg = make_background()
    fg = PixelCanvas()
    bob = -1 if frame in (1, 2) else 0

    draw_chibi_legs(
        fg,
        pants_base=hex_rgba("#475569"),
        pants_shade=hex_rgba("#1E293B"),
        shoe_base=hex_rgba("#1E293B"),
        shoe_hi=hex_rgba("#64748B"),
        checkered=True,
    )
    draw_chibi_body(
        fg,
        y_off=bob,
        shirt_light=WHITE,
        shirt_base=OFFWHITE,
        shirt_shade=TOQUE_SHADE,
        trim_color=MAGENTA,
        double_buttons=True,
        button_color=OUTLINE,
        neckerchief=MAGENTA,
    )
    draw_chibi_arms(
        fg,
        y_off=bob,
        sleeve_base=OFFWHITE,
        sleeve_shade=TOQUE_SHADE,
        skin_base=SKINS["marrom"][1],
        skin_shade=SKINS["marrom"][2],
        left_up=True,
        right_up=True,
    )
    draw_chibi_head(
        fg,
        y_off=bob,
        skin=SKINS["marrom"],
        eye_accent=MAGENTA_LIGHT,
        frame=frame,
        expression="determined",
        brows_color=OUTLINE,
        cheek_color=CHEEK_WARM,
    )
    draw_hair_sides(
        fg,
        y_off=bob,
        hair_base=hex_rgba("#2B1C24"),
        hair_hi=hex_rgba("#4D3440"),
        hair_shade=OUTLINE,
        style="neat_side",
    )
    draw_toque(
        fg,
        y_off=bob,
        band_color=MAGENTA,
        band_hi=MAGENTA_LIGHT,
        style="tall",
        pin_color=GOLD,
    )
    # Prancheta de comandas encaixada na esquerda + colher de degustação na direita
    draw_clipboard(fg, 10, 30 + bob)
    draw_tasting_spoon(fg, 46, 28 + bob, frame)

    fg.apply_outline(OUTLINE)
    fg.composite_over(bg)
    draw_sparkle(fg, 11, 14, MAGENTA_LIGHT, big=frame % 2 == 0)
    draw_sparkle(fg, 54, 18, GOLD, big=frame % 2 == 1)
    return fg


def render_gastro_explorador_temperos(frame: int) -> PixelCanvas:
    bg = make_background()
    fg = PixelCanvas()
    bob = -1 if frame in (1, 2) else 0

    draw_chibi_legs(
        fg,
        pants_base=hex_rgba("#57534E"),
        pants_shade=hex_rgba("#292524"),
        shoe_base=WOOD,
        shoe_hi=WOOD_LIGHT,
    )
    draw_chibi_body(
        fg,
        y_off=bob,
        shirt_light=hex_rgba("#84A98C"),
        shirt_base=hex_rgba("#52796F"),
        shirt_shade=hex_rgba("#354F52"),
        sash_spices=True,
    )
    draw_chibi_arms(
        fg,
        y_off=bob,
        sleeve_base=hex_rgba("#52796F"),
        sleeve_shade=hex_rgba("#354F52"),
        skin_base=SKINS["morena"][1],
        skin_shade=SKINS["morena"][2],
        left_up=False,
        right_up=True,
    )
    draw_chibi_head(
        fg,
        y_off=bob,
        skin=SKINS["morena"],
        eye_accent=hex_rgba("#FF9F1C"),
        frame=frame,
        expression="happy",
        brows_color=hex_rgba("#3F2305"),
    )
    draw_hair_sides(
        fg,
        y_off=bob,
        hair_base=hex_rgba("#4A2B0E"),
        hair_hi=hex_rgba("#7C4A1D"),
        hair_shade=hex_rgba("#241202"),
        style="curly",
    )
    # Gorro de cozinha cor açafrão (#FF9F1C) com aba dobrada
    hy = 18 + bob
    fg.ellipse(31.5, hy - 5, 11.2, 5.5, hex_rgba("#FF9F1C"))
    fg.ellipse(28.5, hy - 7, 5.5, 2.8, hex_rgba("#FDE047"))
    fg.ellipse(36.0, hy - 4, 4.5, 3.0, hex_rgba("#D97706"))
    fg.rect(21, hy - 2, 22, 3, hex_rgba("#D97706"))
    fg.hline(22, 41, hy - 2, hex_rgba("#FBBF24"))
    fg.hline(21, 42, hy + 1, OUTLINE)
    # Folhinha e pimenta no gorro
    fg.px(24, hy - 4, hex_rgba("#22C55E"))
    fg.px(23, hy - 5, hex_rgba("#4ADE80"))
    fg.px(25, hy - 5, hex_rgba("#EF4444"))

    # Item principal: pilão de madeira com pimentas e ervas
    draw_mortar_spices(fg, 45, 29 + bob, frame)
    # Pimentinha vermelha na mão esquerda
    fg.line(14, 41 + bob, 16, 44 + bob, hex_rgba("#EF4444"))
    fg.px(15, 42 + bob, hex_rgba("#F97316"))
    fg.px(14, 40 + bob, hex_rgba("#22C55E"))

    fg.apply_outline(OUTLINE)
    fg.composite_over(bg)
    draw_sparkle(fg, 11, 17, hex_rgba("#FF9F1C"), big=frame % 2 == 0)
    draw_sparkle(fg, 54, 15, hex_rgba("#4ADE80"), big=frame % 2 == 1)
    return fg


def render_gastro_paladar_analitico(frame: int) -> PixelCanvas:
    bg = make_background()
    fg = PixelCanvas()
    bob = -1 if frame in (1, 2) else 0

    draw_chibi_legs(
        fg,
        pants_base=hex_rgba("#312E81"),
        pants_shade=hex_rgba("#1E1B4B"),
        shoe_base=hex_rgba("#4C1D95"),
        shoe_hi=hex_rgba("#9B5DE5"),
    )
    draw_chibi_body(
        fg,
        y_off=bob,
        shirt_light=WHITE,
        shirt_base=OFFWHITE,
        shirt_shade=TOQUE_SHADE,
        apron_base=hex_rgba("#7C3AED"),
        apron_shade=hex_rgba("#4C1D95"),
        apron_hi=hex_rgba("#A78BFA"),
        trim_color=hex_rgba("#DDD6FE"),
    )
    draw_chibi_arms(
        fg,
        y_off=bob,
        sleeve_base=OFFWHITE,
        sleeve_shade=TOQUE_SHADE,
        skin_base=SKINS["clara"][1],
        skin_shade=SKINS["clara"][2],
        left_up=True,
        right_up=True,
    )
    draw_chibi_head(
        fg,
        y_off=bob,
        skin=SKINS["clara"],
        eye_accent=hex_rgba("#C4B5FD"),
        frame=frame,
        expression="focused",
        brows_color=hex_rgba("#1E1B4B"),
        glasses=hex_rgba("#9B5DE5"),
    )
    draw_hair_sides(
        fg,
        y_off=bob,
        hair_base=hex_rgba("#2E1F5E"),
        hair_hi=hex_rgba("#5B43A6"),
        hair_shade=OUTLINE,
        style="bangs",
    )
    draw_toque(
        fg,
        y_off=bob,
        band_color=hex_rgba("#9B5DE5"),
        band_hi=hex_rgba("#D8B4FE"),
        style="classic",
    )
    # Termômetro digital encaixado na mão esquerda + lupa maior na mão direita
    draw_thermometer(fg, 12, 28 + bob, frame)
    draw_magnifying_glass(fg, 46, 26 + bob, frame)

    fg.apply_outline(OUTLINE)
    fg.composite_over(bg)
    draw_sparkle(fg, 10, 15, hex_rgba("#C4B5FD"), big=frame % 2 == 0)
    draw_sparkle(fg, 54, 15, hex_rgba("#9B5DE5"), big=frame % 2 == 1)
    return fg


def render_gastro_anfitriao(frame: int) -> PixelCanvas:
    bg = make_background()
    fg = PixelCanvas()
    bob = -1 if frame in (1, 2) else 0

    draw_chibi_legs(
        fg,
        pants_base=hex_rgba("#2D2140"),
        pants_shade=hex_rgba("#160F24"),
        shoe_base=hex_rgba("#241736"),
        shoe_hi=GOLD,
    )
    draw_chibi_body(
        fg,
        y_off=bob,
        shirt_light=WHITE,
        shirt_base=OFFWHITE,
        shirt_shade=TOQUE_SHADE,
        apron_base=hex_rgba("#3D2352"),
        apron_shade=hex_rgba("#221230"),
        apron_hi=hex_rgba("#643B87"),
        trim_color=GOLD,
        bowtie=hex_rgba("#F72585"),
    )
    draw_chibi_arms(
        fg,
        y_off=bob,
        sleeve_base=OFFWHITE,
        sleeve_shade=TOQUE_SHADE,
        skin_base=SKINS["retinta"][1],
        skin_shade=SKINS["retinta"][2],
        left_up=False,
        right_up=True,
    )
    draw_chibi_head(
        fg,
        y_off=bob,
        skin=SKINS["retinta"],
        eye_accent=hex_rgba("#FF99C8"),
        frame=frame,
        expression="happy",
        brows_color=OUTLINE,
        cheek_color=hex_rgba("#F472B6"),
    )
    # Cabelo crespo estiloso com destaque luminoso para contrastar lindamente no fundo escuro!
    draw_hair_sides(
        fg,
        y_off=bob,
        hair_base=hex_rgba("#42284A"),
        hair_hi=hex_rgba("#764982"),
        hair_shade=hex_rgba("#231329"),
        style="afro_pomp",
    )
    fg.rect(24, 12 + bob, 2, 2, GOLD)
    fg.px(25, 12 + bob, WHITE)

    # Bandeja prateada com cloche reluzente erguida na direita
    draw_cloche_tray(fg, 44, 27 + bob, frame)

    fg.apply_outline(OUTLINE)
    fg.composite_over(bg)
    ny = 15 - (frame % 2)
    draw_music_note(fg, 9, ny, hex_rgba("#F72585"))
    draw_music_note(fg, 52, 12 + (frame % 2), GOLD)
    draw_sparkle(fg, 12, 30, GOLD_LIGHT, big=frame % 2 == 0)
    draw_sparkle(fg, 55, 22, hex_rgba("#FF99C8"), big=frame % 2 == 1)
    return fg


def render_gastro_fogo_alto(frame: int) -> PixelCanvas:
    bg = make_background()
    fg = PixelCanvas()
    bob = -1 if frame in (1, 2) else 0

    draw_chibi_legs(
        fg,
        pants_base=hex_rgba("#27272A"),
        pants_shade=OUTLINE,
        shoe_base=hex_rgba("#B45309"),
        shoe_hi=hex_rgba("#F59E0B"),
    )
    draw_chibi_body(
        fg,
        y_off=bob,
        shirt_light=hex_rgba("#52525B"),
        shirt_base=hex_rgba("#32323A"),
        shirt_shade=hex_rgba("#1E1E24"),
        trim_color=hex_rgba("#F59E0B"),
        double_buttons=True,
        button_color=hex_rgba("#F59E0B"),
        dark_jacket=True,
    )
    draw_chibi_arms(
        fg,
        y_off=bob,
        sleeve_base=hex_rgba("#32323A"),
        sleeve_shade=hex_rgba("#1E1E24"),
        skin_base=SKINS["dourada"][1],
        skin_shade=SKINS["dourada"][2],
        left_up=True,
        right_up=True,
    )
    draw_chibi_head(
        fg,
        y_off=bob,
        skin=SKINS["dourada"],
        eye_accent=hex_rgba("#F59E0B"),
        frame=frame,
        expression="determined",
        brows_color=hex_rgba("#1C1917"),
    )
    # Cabelo espetado castanho-torrado bem contrastado contra o fundo vinílico!
    draw_hair_sides(
        fg,
        y_off=bob,
        hair_base=hex_rgba("#5A3B2E"),
        hair_hi=hex_rgba("#8C5D49"),
        hair_shade=hex_rgba("#301E17"),
        style="spiky",
    )
    # Faixa dourada-caramelo na testa (hachimaki de foco!)
    hy = 18 + bob
    fg.rect(21, hy - 1, 22, 3, hex_rgba("#D97706"))
    fg.hline(22, 41, hy, hex_rgba("#FBBF24"))
    fg.hline(21, 42, hy + 2, OUTLINE)

    # Xícara de café fumegante na esquerda + Faca do chef prateada na direita
    draw_coffee_cup(fg, 9, 30 + bob, frame)
    draw_chef_knife(fg, 46, 25 + bob, frame)

    fg.apply_outline(OUTLINE)
    fg.composite_over(bg)
    draw_sparkle(fg, 55, 14, hex_rgba("#F59E0B"), big=frame % 2 == 0)
    draw_sparkle(fg, 10, 17, GOLD_LIGHT, big=frame % 2 == 1)
    return fg


def render_gastro_guardiao_sabor(frame: int) -> PixelCanvas:
    bg = make_background()
    fg = PixelCanvas()
    bob = -1 if frame in (1, 2) else 0

    draw_chibi_legs(
        fg,
        pants_base=hex_rgba("#7C2D12"),
        pants_shade=hex_rgba("#431407"),
        shoe_base=hex_rgba("#9F1239"),
        shoe_hi=hex_rgba("#FB7185"),
    )
    draw_chibi_body(
        fg,
        y_off=bob,
        shirt_light=hex_rgba("#FDA4AF"),
        shirt_base=hex_rgba("#FB7185"),
        shirt_shade=hex_rgba("#BE123C"),
        apron_base=hex_rgba("#FEF3C7"),
        apron_shade=hex_rgba("#E5C787"),
        apron_hi=WHITE,
        apron_heart=hex_rgba("#E11D48"),
    )
    draw_chibi_arms(
        fg,
        y_off=bob,
        sleeve_base=hex_rgba("#FB7185"),
        sleeve_shade=hex_rgba("#BE123C"),
        skin_base=SKINS["marrom"][1],
        skin_shade=SKINS["marrom"][2],
        left_up=False,
        right_up=True,
    )
    draw_chibi_head(
        fg,
        y_off=bob,
        skin=SKINS["marrom"],
        eye_accent=hex_rgba("#FDA4AF"),
        frame=frame,
        expression="warm",
        brows_color=hex_rgba("#2B1610"),
        cheek_color=hex_rgba("#FB7185"),
    )
    draw_hair_sides(
        fg,
        y_off=bob,
        hair_base=hex_rgba("#4F2E22"),
        hair_hi=hex_rgba("#7F4E3B"),
        hair_shade=hex_rgba("#2B1610"),
        style="bun_long",
    )
    # Lenço rosa-goiabada estampado amarrado no cabelo + lacinho fofo destacado!
    hy = 18 + bob
    fg.rect(21, hy - 3, 22, 3, hex_rgba("#FB7185"))
    for px in (23, 27, 31, 35, 39):
        fg.px(px, hy - 2, hex_rgba("#FFE4E6"))
    fg.hline(21, 42, hy, OUTLINE)
    # Lacinho no alto do lenço com contorno sutil
    fg.rect(27, hy - 6, 3, 3, hex_rgba("#E11D48"))
    fg.rect(33, hy - 6, 3, 3, hex_rgba("#E11D48"))
    fg.px(28, hy - 5, hex_rgba("#FDA4AF"))
    fg.px(34, hy - 5, hex_rgba("#FDA4AF"))
    fg.rect(30, hy - 5, 3, 2, hex_rgba("#FFE4E6"))

    # Panela de barro fumegante com coração de aroma
    draw_clay_pot(fg, 44, 31 + bob, frame)

    fg.apply_outline(OUTLINE)
    fg.composite_over(bg)
    draw_sparkle(fg, 11, 18, hex_rgba("#FDA4AF"), big=frame % 2 == 0)
    draw_sparkle(fg, 54, 16, hex_rgba("#FB7185"), big=frame % 2 == 1)
    return fg


def render_gastro_nomade_gourmet(frame: int) -> PixelCanvas:
    bg = make_background()
    fg = PixelCanvas()
    bob = -1 if frame in (1, 2) else 0

    draw_chibi_legs(
        fg,
        pants_base=hex_rgba("#0E7490"),
        pants_shade=hex_rgba("#164E63"),
        shoe_base=hex_rgba("#06B6D4"),
        shoe_hi=hex_rgba("#A5F3FC"),
    )
    draw_chibi_body(
        fg,
        y_off=bob,
        shirt_light=WHITE,
        shirt_base=hex_rgba("#ECFEFF"),
        shirt_shade=hex_rgba("#CFFAFE"),
        apron_base=hex_rgba("#0891B2"),
        apron_shade=hex_rgba("#155E75"),
        striped_apron=hex_rgba("#67E8F9"),
    )
    draw_chibi_arms(
        fg,
        y_off=bob,
        sleeve_base=hex_rgba("#ECFEFF"),
        sleeve_shade=hex_rgba("#A5F3FC"),
        skin_base=SKINS["morena"][1],
        skin_shade=SKINS["morena"][2],
        left_up=False,
        right_up=True,
    )
    draw_chibi_head(
        fg,
        y_off=bob,
        skin=SKINS["morena"],
        eye_accent=hex_rgba("#22D3EE"),
        frame=frame,
        expression="happy",
        brows_color=hex_rgba("#451A03"),
    )
    draw_hair_sides(
        fg,
        y_off=bob,
        hair_base=hex_rgba("#8A4317"),
        hair_hi=hex_rgba("#C26A2B"),
        hair_shade=hex_rgba("#4A2008"),
        style="wavy_beach",
    )
    # Boné turquesa-litoral virado para trás (limpo e super reconhecível!)
    hy = 18 + bob
    fg.ellipse(31.5, hy - 4, 11.2, 5.2, hex_rgba("#06B6D4"))
    fg.ellipse(29.0, hy - 6, 5.5, 2.5, hex_rgba("#67E8F9"))
    fg.rect(21, hy - 2, 22, 3, hex_rgba("#0891B2"))
    # Aba do boné apontando para a esquerda (virado pra trás!)
    fg.rect(14, hy - 2, 8, 3, hex_rgba("#22D3EE"))
    fg.hline(14, 21, hy, hex_rgba("#0E7490"))
    fg.hline(21, 42, hy + 1, OUTLINE)
    # Solzinho na frente do boné
    fg.rect(30, hy - 5, 3, 2, hex_rgba("#FDE047"))

    # Taco / espetinho tropical na direita
    draw_taco_skewer(fg, 45, 30 + bob, frame)

    fg.apply_outline(OUTLINE)
    fg.composite_over(bg)

    # Folha de coqueiro estilizada bem separada no canto superior esquerdo!
    draw_palm_leaf(fg, 5, 7, frame)
    draw_sparkle(fg, 54, 15, hex_rgba("#67E8F9"), big=frame % 2 == 0)
    draw_sparkle(fg, 10, 31, hex_rgba("#FDE047"), big=frame % 2 == 1)
    return fg


def render_gastro_patissier(frame: int) -> PixelCanvas:
    bg = make_background()
    fg = PixelCanvas()
    bob = -1 if frame in (1, 2) else 0

    draw_chibi_legs(
        fg,
        pants_base=hex_rgba("#78350F"),
        pants_shade=hex_rgba("#451A03"),
        shoe_base=hex_rgba("#CA8A04"),
        shoe_hi=hex_rgba("#FEF08A"),
    )
    draw_chibi_body(
        fg,
        y_off=bob,
        shirt_light=WHITE,
        shirt_base=hex_rgba("#FFFBEB"),
        shirt_shade=hex_rgba("#FDE68A"),
        apron_base=hex_rgba("#FDE047"),
        apron_shade=hex_rgba("#CA8A04"),
        apron_hi=hex_rgba("#FEF9C3"),
        trim_color=WHITE,
    )
    draw_chibi_arms(
        fg,
        y_off=bob,
        sleeve_base=hex_rgba("#FFFBEB"),
        sleeve_shade=hex_rgba("#FDE68A"),
        skin_base=SKINS["clara"][1],
        skin_shade=SKINS["clara"][2],
        left_up=True,
        right_up=True,
    )
    draw_chibi_head(
        fg,
        y_off=bob,
        skin=SKINS["clara"],
        eye_accent=hex_rgba("#EAB308"),
        frame=frame,
        expression="smile",
        brows_color=hex_rgba("#713F12"),
    )
    draw_hair_sides(
        fg,
        y_off=bob,
        hair_base=hex_rgba("#92400E"),
        hair_hi=hex_rgba("#D97706"),
        hair_shade=hex_rgba("#451A03"),
        style="neat_side",
    )
    draw_toque(
        fg,
        y_off=bob,
        band_color=hex_rgba("#EAB308"),
        band_hi=hex_rgba("#FEF08A"),
        style="patissier",
    )
    # Bico de confeitar rosa-creme encaixado na esquerda + cupcake com cereja na direita
    draw_piping_bag(fg, 10, 29 + bob, frame)
    draw_cupcake(fg, 45, 29 + bob, frame)

    fg.apply_outline(OUTLINE)
    fg.composite_over(bg)
    draw_sparkle(fg, 11, 15, hex_rgba("#FEF08A"), big=frame % 2 == 0)
    draw_sparkle(fg, 54, 17, hex_rgba("#F9A8D4"), big=frame % 2 == 1)
    return fg


def render_gastro_visionario_potiguar(frame: int) -> PixelCanvas:
    bg = make_background()
    fg = PixelCanvas()
    bob = -1 if frame in (1, 2) else 0

    draw_chibi_legs(
        fg,
        pants_base=hex_rgba("#064E3B"),
        pants_shade=hex_rgba("#022C22"),
        shoe_base=hex_rgba("#059669"),
        shoe_hi=hex_rgba("#6EE7B7"),
    )
    draw_chibi_body(
        fg,
        y_off=bob,
        shirt_light=WHITE,
        shirt_base=hex_rgba("#ECFDF5"),
        shirt_shade=hex_rgba("#A7F3D0"),
        apron_base=hex_rgba("#10B981"),
        apron_shade=hex_rgba("#047857"),
        apron_hi=hex_rgba("#6EE7B7"),
        trim_color=GOLD,
        cape_color=(hex_rgba("#065F46"), hex_rgba("#047857")),
    )
    draw_chibi_arms(
        fg,
        y_off=bob,
        sleeve_base=hex_rgba("#ECFDF5"),
        sleeve_shade=hex_rgba("#A7F3D0"),
        skin_base=SKINS["morena"][1],
        skin_shade=SKINS["morena"][2],
        left_up=False,
        right_up=True,
    )
    draw_chibi_head(
        fg,
        y_off=bob,
        skin=SKINS["morena"],
        eye_accent=hex_rgba("#34D399"),
        frame=frame,
        expression="smile",
        brows_color=OUTLINE,
    )
    draw_hair_sides(
        fg,
        y_off=bob,
        hair_base=hex_rgba("#2B2320"),
        hair_hi=hex_rgba("#524540"),
        hair_shade=OUTLINE,
        style="neat_side",
    )
    draw_toque(
        fg,
        y_off=bob,
        band_color=hex_rgba("#10B981"),
        band_hi=hex_rgba("#6EE7B7"),
        style="visionario",
    )
    # Prato autoral com caju estilizado
    draw_caju_plate(fg, 45, 29 + bob, frame)

    fg.apply_outline(OUTLINE)
    fg.composite_over(bg)

    # Mini Farol de Touros brilhando no canto superior direito!
    draw_mini_lighthouse(fg, 47, 7, frame)
    draw_sparkle(fg, 10, 16, hex_rgba("#6EE7B7"), big=frame % 2 == 0)
    draw_sparkle(fg, 11, 30, GOLD_LIGHT, big=frame % 2 == 1)
    return fg


def render_gastro_sommelier_ponte(frame: int) -> PixelCanvas:
    bg = make_background()
    fg = PixelCanvas()
    bob = -1 if frame in (1, 2) else 0

    draw_chibi_legs(
        fg,
        pants_base=hex_rgba("#4A044E"),
        pants_shade=hex_rgba("#2E0231"),
        shoe_base=hex_rgba("#831843"),
        shoe_hi=hex_rgba("#F472B6"),
    )
    draw_chibi_body(
        fg,
        y_off=bob,
        shirt_light=WHITE,
        shirt_base=hex_rgba("#FFF1F2"),
        shirt_shade=hex_rgba("#FECDD3"),
        apron_base=hex_rgba("#DB2777"),
        apron_shade=hex_rgba("#9D174D"),
        apron_hi=hex_rgba("#F472B6"),
        trim_color=GOLD,
        brooch_color=GOLD,
    )
    draw_chibi_arms(
        fg,
        y_off=bob,
        sleeve_base=hex_rgba("#FFF1F2"),
        sleeve_shade=hex_rgba("#FECDD3"),
        skin_base=SKINS["dourada"][1],
        skin_shade=SKINS["dourada"][2],
        left_up=True,
        right_up=True,
    )
    draw_chibi_head(
        fg,
        y_off=bob,
        skin=SKINS["dourada"],
        eye_accent=hex_rgba("#F472B6"),
        frame=frame,
        expression="warm",
        brows_color=hex_rgba("#4A1D2F"),
    )
    draw_hair_sides(
        fg,
        y_off=bob,
        hair_base=hex_rgba("#5C233A"),
        hair_hi=hex_rgba("#9D3C63"),
        hair_shade=hex_rgba("#2E0F1B"),
        style="neat_side",
    )
    draw_toque(
        fg,
        y_off=bob,
        band_color=hex_rgba("#9D174D"),
        band_hi=hex_rgba("#EC4899"),
        style="bistro",
    )
    # Taça rubi na esquerda + pratinho de harmonização com frutas na direita
    draw_ruby_glass(fg, 11, 28 + bob, frame)
    draw_fruit_plate(fg, 45, 31 + bob)

    fg.apply_outline(OUTLINE)
    fg.composite_over(bg)
    draw_sparkle(fg, 11, 16, hex_rgba("#F472B6"), big=frame % 2 == 0)
    draw_sparkle(fg, 54, 16, GOLD_LIGHT, big=frame % 2 == 1)
    return fg


AVATAR_RENDERERS = [
    ("chef_brasa", render_chef_brasa),
    ("gastro_alquimista", render_gastro_alquimista),
    ("gastro_salva_servico", render_gastro_salva_servico),
    ("gastro_chef_brigada", render_gastro_chef_brigada),
    ("gastro_explorador_temperos", render_gastro_explorador_temperos),
    ("gastro_paladar_analitico", render_gastro_paladar_analitico),
    ("gastro_anfitriao", render_gastro_anfitriao),
    ("gastro_fogo_alto", render_gastro_fogo_alto),
    ("gastro_guardiao_sabor", render_gastro_guardiao_sabor),
    ("gastro_nomade_gourmet", render_gastro_nomade_gourmet),
    ("gastro_patissier", render_gastro_patissier),
    ("gastro_visionario_potiguar", render_gastro_visionario_potiguar),
    ("gastro_sommelier_ponte", render_gastro_sommelier_ponte),
]


def upscale(canvas: PixelCanvas, size: int = OUT_SIZE) -> Image.Image:
    return canvas.img.resize((size, size), Image.Resampling.NEAREST)


def save_avatar(key: str, renderer, out_dir: Path) -> Tuple[Path, Path]:
    frames_rgba = [upscale(renderer(f), OUT_SIZE) for f in range(FRAME_COUNT)]

    png_path = out_dir / f"{key}.png"
    frames_rgba[0].save(png_path, format="PNG", optimize=True)

    # GIF animado nítido (sem dithering para manter pixel art limpinho)
    gif_frames = [
        im.convert("RGB").quantize(
            colors=128,
            method=Image.Quantize.MEDIANCUT,
            dither=Image.Dither.NONE,
        )
        for im in frames_rgba
    ]
    gif_path = out_dir / f"{key}_anim.gif"
    gif_frames[0].save(
        gif_path,
        format="GIF",
        save_all=True,
        append_images=gif_frames[1:],
        duration=GIF_DURATION_MS,
        loop=0,
        optimize=False,
    )
    return png_path, gif_path


def build_contact_sheet(out_dir: Path, sheet_path: Path) -> None:
    """Monta folha de contato 5x3 com todos os 13 PNGs para inspeção visual."""
    thumb = 256
    pad = 16
    label_h = 26
    cols = 5
    rows = 3
    w = cols * (thumb + pad) + pad
    h = rows * (thumb + label_h + pad) + pad

    sheet = Image.new("RGB", (w, h), (16, 7, 18))
    draw = ImageDraw.Draw(sheet)

    for idx, (key, _) in enumerate(AVATAR_RENDERERS):
        r = idx // cols
        c = idx % cols
        x = pad + c * (thumb + pad)
        y = pad + r * (thumb + label_h + pad)
        im = Image.open(out_dir / f"{key}.png").resize((thumb, thumb), Image.Resampling.NEAREST)
        sheet.paste(im.convert("RGB"), (x, y))
        draw.rectangle([x, y, x + thumb - 1, y + thumb - 1], outline=(224, 0, 100))
        draw.text((x + 4, y + thumb + 6), key, fill=(248, 216, 114))

    sheet.save(sheet_path, format="PNG")


def build_anim_strip(key: str, renderer, strip_path: Path) -> None:
    """Monta tira horizontal com os 4 frames de animação de um avatar."""
    thumb = 256
    strip = Image.new("RGB", (thumb * FRAME_COUNT, thumb), (16, 7, 18))
    for f in range(FRAME_COUNT):
        im = upscale(renderer(f), thumb).convert("RGB")
        strip.paste(im, (f * thumb, 0))
    strip.save(strip_path, format="PNG")


def main() -> None:
    parser = argparse.ArgumentParser(description="Gera os 13 pares de avatares 8-bit de Gastronomia.")
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path("/home/antigravity/baixinhanews-touros-2027/public/assets/avatars/gastro"),
        help="Diretório de saída dos PNGs e GIFs",
    )
    parser.add_argument(
        "--contact-sheet",
        type=Path,
        default=None,
        help="Se informado, gera folha de contato PNG para inspeção visual",
    )
    parser.add_argument(
        "--oracle-strip",
        type=Path,
        default=None,
        help="Se informado, gera tira de 4 frames do Chef Brasa",
    )
    args = parser.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    generated: List[str] = []
    for key, renderer in AVATAR_RENDERERS:
        png_p, gif_p = save_avatar(key, renderer, args.out_dir)
        generated.extend([png_p.name, gif_p.name])
        print(f"OK  {png_p.name:34s} + {gif_p.name}")

    if args.contact_sheet:
        build_contact_sheet(args.out_dir, args.contact_sheet)
        print(f"Contact sheet salva em: {args.contact_sheet}")

    if args.oracle_strip:
        build_anim_strip("chef_brasa", render_chef_brasa, args.oracle_strip)
        print(f"Tira de animação do Oráculo salva em: {args.oracle_strip}")

    print(f"Total gerado: {len(generated)} arquivos em {args.out_dir}")


if __name__ == "__main__":
    main()
