"""CPU-only procedural illustration and configurable MP4 video renderer.

This is a deterministic graphics renderer, not a diffusion model. It produces
original prompt-directed cartoon-style PNG artwork and configurable MP4 motion clips using Pillow and
an FFmpeg binary supplied by imageio-ffmpeg (or a system ffmpeg installation).
It is suitable for low-resource hosting and as a no-GPU fallback.
"""
from __future__ import annotations

import math
import random
import os
import shutil
import subprocess
from pathlib import Path
from typing import Callable

from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageFilter, ImageEnhance

from .config import settings
from .store import update_job


def _font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    candidates = []
    if os.name == "nt":
        candidates += [
            r"C:\Windows\Fonts\arialbd.ttf" if bold else r"C:\Windows\Fonts\arial.ttf",
            r"C:\Windows\Fonts\segoeuib.ttf" if bold else r"C:\Windows\Fonts\segoeui.ttf",
        ]
    candidates += [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
    ]
    for candidate in candidates:
        try:
            return ImageFont.truetype(candidate, size=size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _gradient(size: tuple[int, int], top: tuple[int, int, int], bottom: tuple[int, int, int]) -> Image.Image:
    width, height = size
    image = Image.new("RGB", size)
    draw = ImageDraw.Draw(image)
    denom = max(1, height - 1)
    for y in range(height):
        t = y / denom
        color = tuple(int(top[i] * (1 - t) + bottom[i] * t) for i in range(3))
        draw.line((0, y, width, y), fill=color)
    return image


def _center_text(draw: ImageDraw.ImageDraw, xy: tuple[int, int], text: str, font: ImageFont.ImageFont, fill, stroke_fill=None, stroke_width=0):
    box = draw.textbbox((0, 0), text, font=font, stroke_width=stroke_width)
    x = xy[0] - (box[2] - box[0]) / 2
    draw.text((x, xy[1]), text, font=font, fill=fill, stroke_width=stroke_width, stroke_fill=stroke_fill)


def _draw_hanuman(draw: ImageDraw.ImageDraw, w: int, h: int, bob: float = 0.0, prompt: str = ""):
    """Respectful, stylized devotional cartoon interpretation of Hanuman Ji."""
    s = min(w, h) / 768.0
    X = lambda value: int(value * s)
    Y = lambda value: int(value * s + bob)
    lower = prompt.lower()
    skin = (76, 128, 194) if "blue skin" in lower or "blue-skinned" in lower else (231, 137, 68)
    skin_light = (131, 174, 222) if skin[0] < 100 else (244, 173, 105)
    if "white dhoti" in lower or "white clothes" in lower:
        dhoti = (235, 231, 217)
    elif "blue dhoti" in lower or "blue clothes" in lower:
        dhoti = (45, 83, 160)
    elif "green dhoti" in lower or "green clothes" in lower:
        dhoti = (48, 126, 78)
    elif "yellow dhoti" in lower or "yellow clothes" in lower:
        dhoti = (238, 183, 47)
    else:
        dhoti = (205, 43, 49)
    aura = (105, 174, 255) if "blue aura" in lower or "blue divine light" in lower else (185, 128, 255) if "purple aura" in lower else (255, 215, 115)

    # Halo and rays
    cx, cy = X(384), Y(274)
    for angle in range(0, 360, 15):
        a = math.radians(angle)
        x1, y1 = cx + int(math.cos(a) * X(112)), cy + int(math.sin(a) * X(112))
        x2, y2 = cx + int(math.cos(a) * X(155)), cy + int(math.sin(a) * X(155))
        draw.line((x1, y1, x2, y2), fill=aura, width=max(1, X(3)))
    draw.ellipse((X(224), Y(112), X(544), Y(432)), fill=(*aura, 235), outline=(255, 239, 184), width=max(2, X(8)))
    draw.ellipse((X(246), Y(134), X(522), Y(410)), fill=(255, 226, 155), outline=(225, 151, 55), width=max(2, X(5)))

    # Tail curling behind the figure
    draw.arc((X(285), Y(302), X(560), Y(610)), start=195, end=510, fill=skin, width=max(8, X(20)))
    draw.ellipse((X(510), Y(346), X(556), Y(392)), fill=skin, outline=(116, 54, 31), width=max(2, X(4)))

    # Legs and dhoti
    draw.ellipse((X(285), Y(574), X(390), Y(692)), fill=skin, outline=(117, 53, 31), width=max(2, X(5)))
    draw.ellipse((X(378), Y(574), X(483), Y(692)), fill=skin, outline=(117, 53, 31), width=max(2, X(5)))
    draw.polygon([(X(278),Y(500)),(X(490),Y(500)),(X(472),Y(660)),(X(385),Y(631)),(X(296),Y(660))], fill=dhoti, outline=(116,35,36))
    draw.polygon([(X(278),Y(500)),(X(490),Y(500)),(X(385),Y(556))], fill=(245,177,48))
    draw.line((X(385),Y(545),X(385),Y(649)), fill=(255,220,132), width=X(7))

    # Torso and shoulders
    draw.rounded_rectangle((X(290),Y(374),X(480),Y(572)), radius=X(68), fill=skin, outline=(118,57,34), width=max(3,X(6)))
    # Arms
    draw.line((X(314),Y(420),X(224),Y(515)), fill=skin, width=X(48))
    draw.ellipse((X(197),Y(492),X(246),Y(544)), fill=skin_light, outline=(118,57,34), width=max(2,X(4)))
    draw.line((X(456),Y(418),X(541),Y(514)), fill=skin, width=X(47))
    draw.ellipse((X(516),Y(493),X(565),Y(545)), fill=skin_light, outline=(118,57,34), width=max(2,X(4)))

    # Necklace and ornaments
    draw.arc((X(306),Y(390),X(465),Y(535)), start=10, end=170, fill=(255,220,105), width=X(13))
    for px, py in [(340,455),(365,472),(390,478),(415,470),(440,452)]:
        draw.ellipse((X(px-7),Y(py-7),X(px+7),Y(py+7)), fill=(255,226,120), outline=(156,91,31), width=max(1,X(2)))

    # Head, ears, muzzle
    draw.ellipse((X(250),Y(204),X(332),Y(296)), fill=skin, outline=(109,51,30), width=max(3,X(5)))
    draw.ellipse((X(436),Y(204),X(518),Y(296)), fill=skin, outline=(109,51,30), width=max(3,X(5)))
    draw.ellipse((X(276),Y(164),X(492),Y(389)), fill=skin, outline=(117,55,34), width=max(3,X(6)))
    draw.ellipse((X(318),Y(270),X(450),Y(365)), fill=(255,215,165), outline=(137,73,44), width=max(2,X(4)))
    draw.ellipse((X(350),Y(291),X(418),Y(332)), fill=skin_light, outline=(137,73,44), width=max(2,X(3)))
    # Eyes and brows
    draw.arc((X(316),Y(240),X(370),Y(277)), start=190, end=350, fill=(86,43,33), width=X(6))
    draw.arc((X(398),Y(240),X(452),Y(277)), start=190, end=350, fill=(86,43,33), width=X(6))
    draw.ellipse((X(339),Y(255),X(354),Y(270)), fill=(39,29,25))
    draw.ellipse((X(414),Y(255),X(429),Y(270)), fill=(39,29,25))
    draw.ellipse((X(359),Y(302),X(371),Y(313)), fill=(67,39,31))
    draw.ellipse((X(397),Y(302),X(409),Y(313)), fill=(67,39,31))
    draw.arc((X(354),Y(317),X(414),Y(350)), start=5, end=175, fill=(122,56,39), width=X(4))
    # Tilak
    draw.polygon([(X(384),Y(210)),(X(367),Y(252)),(X(384),Y(242)),(X(401),Y(252))], fill=(197,39,43))
    draw.line((X(384),Y(214),X(384),Y(246)), fill=(255,242,203), width=X(5))

    # Crown
    draw.polygon([(X(285),Y(207)),(X(301),Y(122)),(X(350),Y(157)),(X(384),Y(91)),(X(420),Y(157)),(X(468),Y(122)),(X(483),Y(207))], fill=(239,174,53), outline=(133,83,30))
    draw.line((X(301),Y(190),X(468),Y(190)), fill=(255,225,125), width=X(10))
    draw.ellipse((X(368),Y(116),X(400),Y(148)), fill=(197,42,51), outline=(255,224,130), width=X(4))
    for px in [322,348,420,448]:
        draw.ellipse((X(px-7),Y(169),X(px+7),Y(183)), fill=(255,242,185), outline=(137,83,30), width=max(1,X(2)))

    # Golden gada at the right
    if "without gada" not in lower and "no gada" not in lower:
        draw.line((X(548),Y(280),X(590),Y(627)), fill=(220,158,54), width=X(16))
        draw.line((X(544),Y(283),X(586),Y(622)), fill=(255,224,133), width=X(5))
        draw.ellipse((X(501),Y(218),X(604),Y(321)), fill=(238,174,55), outline=(130,80,28), width=X(7))
        draw.arc((X(515),Y(232),X(590),Y(307)), start=200, end=345, fill=(255,234,156), width=X(6))
        draw.ellipse((X(539),Y(255),X(566),Y(282)), fill=(255,236,166))
    if "no crown" in lower or "without crown" in lower:
        draw.rectangle((X(275),Y(88),X(493),Y(206)), fill=(30, 26, 54, 255))
    if "namaste" in lower or "folded hands" in lower or "prayer pose" in lower or "praying" in lower:
        draw.line((X(316),Y(420),X(370),Y(500)), fill=skin, width=X(42))
        draw.line((X(456),Y(418),X(401),Y(500)), fill=skin, width=X(42))
        draw.ellipse((X(360),Y(480),X(405),Y(525)), fill=skin_light, outline=(118,57,34), width=max(2,X(3)))


def _draw_generic_character(draw: ImageDraw.ImageDraw, w: int, h: int, prompt: str, bob: float = 0.0):
    s = min(w, h) / 768.0
    X = lambda value: int(value*s)
    Y = lambda value: int(value*s + bob)
    is_robot = any(word in prompt.lower() for word in ("robot", "android", "machine"))
    if is_robot:
        draw.rounded_rectangle((X(260),Y(260),X(508),Y(560)), radius=X(55), fill=(116,183,205), outline=(30,69,91), width=max(3,X(9)))
        draw.rounded_rectangle((X(278),Y(120),X(490),Y(330)), radius=X(70), fill=(151,210,223), outline=(30,69,91), width=max(3,X(9)))
        draw.line((X(384),Y(120),X(384),Y(76)), fill=(30,69,91), width=X(9))
        draw.ellipse((X(365),Y(51),X(403),Y(88)), fill=(255,189,91), outline=(30,69,91), width=X(4))
        for px in (330,430):
            draw.ellipse((X(px-23),Y(206),X(px+23),Y(252)), fill=(36,74,101))
            draw.ellipse((X(px-10),Y(215),X(px),Y(225)), fill=(225,248,255))
        draw.rounded_rectangle((X(332),Y(390),X(436),Y(465)), radius=X(23), fill=(35,95,116))
        draw.line((X(278),Y(340),X(191),Y(450)), fill=(113,182,204), width=X(34))
        draw.line((X(490),Y(340),X(575),Y(450)), fill=(113,182,204), width=X(34))
        draw.line((X(330),Y(548),X(301),Y(657)), fill=(70,124,148), width=X(40))
        draw.line((X(436),Y(548),X(466),Y(657)), fill=(70,124,148), width=X(40))
        return
    # Friendly cartoon person
    draw.ellipse((X(298),Y(125),X(470),Y(300)), fill=(242,190,145), outline=(112,69,51), width=max(3,X(7)))
    draw.pieslice((X(293),Y(110),X(475),Y(260)), 180, 360, fill=(63,44,34))
    draw.ellipse((X(339),Y(205),X(355),Y(222)), fill=(42,36,32))
    draw.ellipse((X(410),Y(205),X(426),Y(222)), fill=(42,36,32))
    draw.arc((X(360),Y(225),X(410),Y(255)), 5, 175, fill=(132,66,66), width=X(4))
    draw.rounded_rectangle((X(270),Y(290),X(500),Y(560)), radius=X(58), fill=(75,130,204), outline=(35,65,105), width=max(3,X(8)))
    draw.line((X(288),Y(350),X(190),Y(500)), fill=(242,190,145), width=X(42))
    draw.line((X(483),Y(350),X(580),Y(500)), fill=(242,190,145), width=X(42))
    draw.line((X(335),Y(535),X(312),Y(664)), fill=(50,56,75), width=X(48))
    draw.line((X(432),Y(535),X(455),Y(664)), fill=(50,56,75), width=X(48))



def _draw_animal_character(draw: ImageDraw.ImageDraw, w: int, h: int, prompt: str, bob: float = 0.0) -> None:
    """Draw a recognizable lightweight animal preset selected by the prompt."""
    lower = prompt.lower()
    scale = min(w, h) / 768.0
    X = lambda value: int(value * scale)
    Y = lambda value: int(value * scale + bob)
    elephant = "elephant" in lower or "hathi" in lower
    tiger = "tiger" in lower or "bagh" in lower
    lion = "lion" in lower or "sher" in lower
    dog = "dog" in lower or "puppy" in lower or "kutta" in lower
    cat = "cat" in lower or "kitten" in lower or "billi" in lower
    base = (132, 143, 146) if elephant else (211, 137, 61) if tiger else (188, 128, 65) if lion else (150, 111, 79) if dog else (170, 145, 122)
    light = (218, 218, 205) if elephant else (245, 211, 163)
    dark = (42, 34, 30)
    # Body, legs and tail.
    draw.ellipse((X(220),Y(390),X(560),Y(625)), fill=base, outline=dark, width=max(2,X(5)))
    for x in (285, 380, 475):
        draw.rounded_rectangle((X(x),Y(535),X(x+54),Y(690)), radius=X(20), fill=base, outline=dark, width=max(2,X(4)))
    draw.arc((X(500),Y(420),X(660),Y(650)), 285, 90, fill=base, width=max(5,X(18)))
    # Head silhouette and species features.
    draw.ellipse((X(385),Y(210),X(610),Y(445)), fill=base, outline=dark, width=max(2,X(5)))
    if elephant:
        draw.ellipse((X(335),Y(250),X(455),Y(430)), fill=light, outline=dark, width=max(2,X(4)))
        draw.ellipse((X(540),Y(250),X(660),Y(430)), fill=light, outline=dark, width=max(2,X(4)))
        draw.rounded_rectangle((X(470),Y(340),X(535),Y(580)), radius=X(28), fill=base, outline=dark, width=max(2,X(4)))
        draw.arc((X(482),Y(490),X(580),Y(620)), 20, 160, fill=light, width=max(3,X(8)))
    elif tiger or lion or dog or cat:
        if cat or tiger or lion or dog:
            draw.polygon([(X(400),Y(270)),(X(415),Y(135)),(X(505),Y(246))], fill=base, outline=dark)
            draw.polygon([(X(520),Y(244)),(X(610),Y(135)),(X(610),Y(290))], fill=base, outline=dark)
        if lion:
            draw.ellipse((X(360),Y(180),X(630),Y(470)), fill=(111,65,39), outline=dark, width=max(2,X(6)))
            draw.ellipse((X(405),Y(230),X(585),Y(420)), fill=base, outline=dark, width=max(2,X(4)))
        draw.ellipse((X(430),Y(335),X(590),Y(440)), fill=light, outline=dark, width=max(2,X(3)))
        if tiger:
            for x in (440, 480, 520, 560):
                draw.polygon([(X(x),Y(220)),(X(x+18),Y(260)),(X(x-2),Y(315))], fill=dark)
    # Eyes and nose.
    for x in (455, 548):
        draw.ellipse((X(x-13),Y(315),X(x+13),Y(344)), fill=(250,239,211))
        draw.ellipse((X(x-5),Y(320),X(x+6),Y(342)), fill=dark)
    draw.ellipse((X(492),Y(370),X(526),Y(394)), fill=dark)
    if "no collar" not in lower and not elephant:
        collar = (191, 52, 55) if "red collar" in lower else (216, 169, 56)
        draw.arc((X(390),Y(385),X(608),Y(520)), 10, 170, fill=collar, width=max(4,X(12)))


def _prompt_palette(prompt: str) -> dict[str, tuple[int, int, int]]:
    lower = prompt.lower()
    if any(word in lower for word in ("space", "galaxy", "cosmic", "nebula", "universe")):
        return {"top": (5, 9, 35), "bottom": (44, 31, 83), "ground": (21, 26, 61), "accent": (153, 133, 255), "glow": (130, 176, 255)}
    if any(word in lower for word in ("forest", "jungle", "rainforest", "woods", "jangal", "jungle mein")):
        return {"top": (9, 49, 47), "bottom": (103, 145, 76), "ground": (32, 76, 51), "accent": (121, 185, 99), "glow": (205, 239, 151)}
    if any(word in lower for word in ("ocean", "sea", "beach", "underwater", "waterfall", "samundar", "sagar", "nadi", "river", "lake")):
        return {"top": (9, 54, 91), "bottom": (76, 171, 188), "ground": (18, 94, 115), "accent": (71, 179, 206), "glow": (177, 240, 246)}
    if any(word in lower for word in ("city", "cityscape", "urban", "cyberpunk", "street", "shehar", "shahar", "market")):
        return {"top": (17, 19, 46), "bottom": (85, 54, 104), "ground": (29, 36, 57), "accent": (230, 103, 161), "glow": (255, 178, 121)}
    if any(word in lower for word in ("desert", "sand dunes", "sahara", "registan", "ret")):
        return {"top": (129, 74, 66), "bottom": (239, 170, 103), "ground": (183, 117, 66), "accent": (232, 159, 89), "glow": (255, 223, 167)}
    if any(word in lower for word in ("snow", "snowfall", "ice", "winter", "glacier", "barf", "him")):
        return {"top": (54, 93, 133), "bottom": (190, 218, 235), "ground": (100, 143, 173), "accent": (188, 225, 246), "glow": (241, 250, 255)}
    if any(word in lower for word in ("night", "midnight", "moonlight", "dark", "raat", "chandni")):
        return {"top": (12, 17, 43), "bottom": (55, 52, 94), "ground": (31, 34, 61), "accent": (102, 123, 196), "glow": (206, 218, 255)}
    if any(word in lower for word in ("sunset", "dusk", "evening", "golden hour", "shaam", "sham", "suraj dhal", "sunset")):
        return {"top": (91, 43, 83), "bottom": (244, 137, 84), "ground": (91, 57, 71), "accent": (252, 173, 95), "glow": (255, 221, 162)}
    if any(word in lower for word in ("mountain", "himalaya", "himalayan", "cliff", "peak", "pahad", "parvat")):
        return {"top": (38, 74, 119), "bottom": (178, 190, 193), "ground": (62, 79, 89), "accent": (151, 184, 204), "glow": (255, 221, 171)}
    if any(word in lower for word in ("blue light", "blue aura", "blue glow", "neela prakash")):
        return {"top": (17, 36, 83), "bottom": (89, 133, 190), "ground": (31, 53, 94), "accent": (75, 153, 255), "glow": (179, 222, 255)}
    return {"top": (36, 34, 84), "bottom": (244, 126, 46), "ground": (69, 49, 67), "accent": (205, 127, 66), "glow": (255, 220, 146)}



def _apply_prompt_lighting(palette: dict[str, tuple[int, int, int]], prompt: str) -> dict[str, tuple[int, int, int]]:
    """Layer time-of-day and color-grade choices over the selected environment."""
    result = dict(palette)
    lower = prompt.lower()
    if any(word in lower for word in ("night", "midnight", "moonlight", "raat", "chandni", "dark cinematic")):
        result.update({"top": (7, 12, 34), "bottom": (39, 48, 87), "ground": (22, 29, 52), "glow": (174, 202, 255)})
    elif any(word in lower for word in ("sunset", "dusk", "evening", "golden hour", "shaam", "sham", "suraj dhal")):
        result.update({"top": (87, 42, 81), "bottom": (246, 143, 83), "ground": (103, 61, 65), "glow": (255, 215, 154)})
    elif any(word in lower for word in ("sunrise", "dawn", "subah", "morning")):
        result.update({"top": (58, 85, 137), "bottom": (255, 183, 119), "glow": (255, 231, 180)})
    if "blue aura" in lower or "blue lighting" in lower or "neela prakash" in lower:
        result["glow"] = (126, 190, 255)
        result["accent"] = (67, 139, 240)
    elif "purple aura" in lower or "purple lighting" in lower:
        result["glow"] = (190, 145, 255)
        result["accent"] = (128, 83, 207)
    elif "red aura" in lower or "red lighting" in lower:
        result["glow"] = (255, 123, 104)
        result["accent"] = (206, 67, 62)
    return result


def _apply_prompt_grade(image: Image.Image, prompt: str) -> Image.Image:
    """Apply only deterministic, prompt-selected edits to a supplied image."""
    lower = prompt.lower()
    result = image.convert("RGB")
    if any(word in lower for word in ("black and white", "black-and-white", "grayscale", "monochrome")):
        result = ImageOps.grayscale(result).convert("RGB")
    elif "sepia" in lower or "vintage" in lower:
        gray = ImageOps.grayscale(result)
        result = ImageOps.colorize(gray, black=(43, 28, 25), white=(232, 195, 139)).convert("RGB")
    elif any(word in lower for word in ("cartoon", "comic", "cel shaded", "cel-shaded", "anime style")):
        result = ImageOps.posterize(result, 4).filter(ImageFilter.EDGE_ENHANCE_MORE)
    if any(word in lower for word in ("cinematic", "movie look", "film look", "dramatic")):
        result = ImageEnhance.Contrast(result).enhance(1.24)
        result = ImageEnhance.Color(result).enhance(1.13)
        result = ImageEnhance.Sharpness(result).enhance(1.18)
    if any(word in lower for word in ("golden", "warm light", "warm tone")):
        overlay = Image.new("RGB", result.size, (255, 176, 73))
        result = Image.blend(result, overlay, 0.12)
    if any(word in lower for word in ("blue tone", "cool tone", "moonlight", "blue lighting")):
        overlay = Image.new("RGB", result.size, (65, 113, 190))
        result = Image.blend(result, overlay, 0.15)
    if "vibrant" in lower or "saturated" in lower:
        result = ImageEnhance.Color(result).enhance(1.45)
    if "soft focus" in lower or "dreamy" in lower:
        result = result.filter(ImageFilter.GaussianBlur(radius=1.1))
    if "sharp" in lower or "high detail" in lower:
        result = ImageEnhance.Sharpness(result).enhance(1.5)
    return result


def _draw_prompt_environment(draw: ImageDraw.ImageDraw, width: int, height: int, prompt: str, palette: dict) -> None:
    lower = prompt.lower()
    scale = min(width, height) / 768.0
    def p(x: float, y: float) -> tuple[int, int]:
        return int(x * scale), int(y * scale)
    ground_y = int(height * 0.78)
    if any(word in lower for word in ("forest", "jungle", "rainforest", "woods", "jangal", "jungle mein")):
        draw.rectangle((0, ground_y, width, height), fill=palette["ground"])
        for x in (50, 150, 610, 710):
            xx = int(x * scale)
            draw.rectangle((xx - 11, ground_y - int(190 * scale), xx + 11, height), fill=(62, 54, 39))
            for k in range(3):
                cy = ground_y - int((220 - k * 42) * scale)
                radius = int((82 - k * 8) * scale)
                draw.ellipse((xx-radius, cy-radius, xx+radius, cy+radius), fill=(28 + k*8, 92 + k*16, 58 + k*7))
    elif any(word in lower for word in ("ocean", "sea", "beach", "underwater", "waterfall", "samundar", "sagar", "nadi", "river", "lake")):
        draw.rectangle((0, ground_y, width, height), fill=palette["ground"])
        for y in range(ground_y + 20, height, max(18, int(28 * scale))):
            draw.arc((0, y, width, y + int(30 * scale)), 190, 350, fill=(*palette["glow"], 190), width=max(1, int(2 * scale)))
    elif any(word in lower for word in ("city", "cityscape", "urban", "cyberpunk", "street", "shehar", "shahar", "market")):
        draw.rectangle((0, ground_y, width, height), fill=palette["ground"])
        for i, x in enumerate(range(10, width, max(38, int(72 * scale)))):
            bw = max(24, int(54 * scale)); bh = int((150 + (i * 37) % 170) * scale)
            draw.rectangle((x, ground_y-bh, x+bw, ground_y), fill=(24, 30, 56), outline=(*palette["accent"], 180), width=max(1, int(2*scale)))
            for wy in range(ground_y-bh+12, ground_y-8, max(13,int(22*scale))):
                for wx in range(x+8, x+bw-4, max(10,int(15*scale))):
                    draw.rectangle((wx,wy,wx+4,wy+6), fill=(*palette["glow"], 170))
    elif any(word in lower for word in ("desert", "sand dunes", "sahara", "registan", "ret")):
        draw.polygon([p(0, 590), p(170, 490), p(350, 590), p(560, 470), p(768, 600), p(768, 768), p(0, 768)], fill=palette["ground"])
        arc_start = p(120, 540); arc_end = p(620, 690)
        draw.arc((*arc_start, *arc_end), 190, 345, fill=(*palette["glow"], 210), width=max(2, int(5*scale)))
    elif any(word in lower for word in ("space", "galaxy", "cosmic", "nebula", "universe")):
        for i in range(95):
            x=(i*83+17)%width; y=(i*47+11)%max(1,ground_y)
            r=1+(i%3)
            draw.ellipse((x-r,y-r,x+r,y+r), fill=(235,236,255,175))
        draw.ellipse((width*.72,height*.22,width*.91,height*.48), fill=(116,91,194,80), outline=(193,167,255,170), width=2)
    elif any(word in lower for word in ("mountain", "himalaya", "himalayan", "cliff", "peak", "pahad", "parvat")):
        draw.polygon([p(0,630),p(125,355),p(255,610),p(415,300),p(600,620),p(710,390),p(768,620),p(768,768),p(0,768)], fill=(65,83,110))
        draw.polygon([p(125,355),p(174,465),p(215,502),p(160,450)], fill=(236,239,241))
        draw.polygon([p(415,300),p(482,450),p(535,505),p(455,425)], fill=(238,244,247))
        draw.polygon([p(710,390),p(744,485),p(768,500),p(736,470)], fill=(229,239,247))
    else:
        draw.rectangle((0, ground_y, width, height), fill=palette["ground"])
        for x in (70, 630):
            xx = x*scale; base_y = 625*scale
            if any(word in lower for word in ("temple", "mandir", "devotional", "hanuman", "bajrang")):
                draw.rectangle((xx,base_y-145*scale,xx+72*scale,base_y),fill=(83,46,54,230))
                draw.polygon([(xx-18*scale,base_y-145*scale),(xx+36*scale,base_y-220*scale),(xx+90*scale,base_y-145*scale)],fill=(128,63,57,240))
                draw.line((xx+36*scale,base_y-220*scale,xx+36*scale,base_y-252*scale),fill=(255,205,108,240),width=max(2,int(4*scale)))
            else:
                draw.rectangle((xx,base_y-100*scale,xx+112*scale,base_y),fill=(127,76,60,230))
                draw.polygon([(xx-12*scale,base_y-100*scale),(xx+55*scale,base_y-160*scale),(xx+124*scale,base_y-100*scale)],fill=(177,89,65,235))


def render_illustration(prompt: str, width: int = 768, height: int = 768, frame_phase: float = 0.0, seed: int | None = None) -> Image.Image:
    """Create a lightweight, prompt-directed procedural cartoon illustration."""
    width = max(320, min(int(width), 1920))
    height = max(320, min(int(height), 1920))
    lower = prompt.lower()
    hanuman = any(word in lower for word in ("hanuman", "bajrang", "bajrangbali", "anjaneya", "hanumant", "हनुमान", "बजरंगबली"))
    robot = any(word in lower for word in ("robot", "android", "machine"))
    animal = any(word in lower for word in ("lion", "tiger", "elephant", "dog", "puppy", "cat", "kitten", "hathi", "bagh", "sher", "billi", "kutta"))
    palette = _apply_prompt_lighting(_prompt_palette(prompt), prompt)
    rng = random.Random(seed if seed is not None else int.from_bytes(os.urandom(8), "big"))
    image = _gradient((width, height), palette["top"], palette["bottom"]).convert("RGBA")
    draw = ImageDraw.Draw(image, "RGBA")
    glow_x = width * (0.68 if not hanuman else 0.5) + rng.uniform(-0.025, 0.025) * width
    glow_y = height * (0.22 if "sunset" not in lower else 0.34) + rng.uniform(-0.025, 0.025) * height
    glow_r = min(width, height) * (0.18 if "close up" not in lower else 0.11) * rng.uniform(0.94, 1.08)
    for ring in range(5, 0, -1):
        radius = glow_r * ring / 5
        draw.ellipse((glow_x-radius,glow_y-radius,glow_x+radius,glow_y+radius), fill=(*palette["glow"], max(12, 31-ring*4)))
    draw.ellipse((glow_x-glow_r*.5,glow_y-glow_r*.5,glow_x+glow_r*.5,glow_y+glow_r*.5), fill=(*palette["glow"], 190))
    _draw_prompt_environment(draw, width, height, prompt, palette)
    bob = math.sin(frame_phase * math.tau) * 6 * min(width,height) / 768
    bob += rng.uniform(-7, 7) * min(width, height) / 768
    if any(word in lower for word in ("flying", "fly", "udte hue", "aakash mein")):
        bob -= int(68 * min(width, height) / 768)
    character_draw = ImageDraw.Draw(image, "RGBA")
    if hanuman:
        _draw_hanuman(character_draw, width, height, bob, prompt)
    elif animal:
        _draw_animal_character(character_draw, width, height, prompt, bob)
    elif not any(word in lower for word in ("mountain", "pahad", "parvat", "landscape", "sunrise", "sunset", "ocean", "beach", "forest", "jungle", "jangal", "skyline", "cityscape", "space", "galaxy", "desert", "registan", "snow", "barf", "samundar", "sagar", "nadi", "river", "lake")):
        _draw_generic_character(character_draw, width, height, prompt, bob)
    # Prompt-controlled overlays. "no particles" really disables particles.
    if not any(word in lower for word in ("no particles", "without particles", "particles mat", "bina particles")):
        particle_color = palette["glow"]
        if "petal" in lower or "flower" in lower or "phool" in lower:
            particle_color = (255, 151, 186)
        elif "snow" in lower or "barf" in lower:
            particle_color = (241, 250, 255)
        elif "ember" in lower or "fire" in lower or "aag" in lower:
            particle_color = (255, 137, 58)
        amount = 34 if "many particles" in lower or "particles" in lower else 17
        for i in range(amount):
            x=(int(rng.uniform(0, width)) + int(frame_phase*width*.12))%width
            y=(int(rng.uniform(0, height)) + int(frame_phase*height*.18))%height
            radius=max(2,int((2.0+(i%3))*min(width,height)/768))
            draw.ellipse((x-radius,y-radius,x+radius,y+radius), fill=(*particle_color, 150))
    if any(word in lower for word in ("lightning", "electric", "bijli")):
        for x in (int(width*.22), int(width*.78)):
            points=[(x,0),(x-int(width*.025),int(height*.2)),(x+int(width*.02),int(height*.37)),(x-int(width*.03),int(height*.58)),(x+int(width*.01),height)]
            draw.line(points, fill=(165,215,255,220), width=max(2,int(min(width,height)/260)))
    if any(word in lower for word in ("rain", "rainfall", "barish")):
        for i in range(48):
            x=(i*83+19)%width; y=(i*59+int(frame_phase*height*.2))%height
            draw.line((x,y,x-int(width*.008),y+int(height*.045)),fill=(185,218,244,145),width=max(1,int(min(width,height)/640)))
    if any(word in lower for word in ("light beam", "light beams", "god ray", "god rays", "volumetric", "cinematic vfx", "cinematic lighting", "movie look")):
        overlay=Image.new("RGBA",(width,height),(0,0,0,0)); od=ImageDraw.Draw(overlay,"RGBA")
        for x in (int(width*.30), int(width*.68)):
            od.polygon([(x-int(width*.04),0),(x+int(width*.015),0),(x+int(width*.18),height),(x+int(width*.10),height)], fill=(*palette["glow"], 25))
        image=Image.alpha_composite(image.convert("RGBA"),overlay)
    if any(word in lower for word in ("poster", "title", "text overlay", "with text")) and not any(word in lower for word in ("no text", "without text", "no title")):
        title = "HANUMAN JI" if hanuman else "YOUR SCENE"
        d=ImageDraw.Draw(image,"RGBA")
        d.rounded_rectangle((width*.15,height*.89,width*.85,height*.97), radius=max(8,int(12*min(width,height)/768)), fill=(17,25,43,185), outline=(*palette["glow"],190), width=2)
        _center_text(d,(width//2,int(height*.9)),title,_font(max(14,int(22*min(width,height)/768)),True),(255,247,225,255))
    return image.convert("RGB")


def _render_reference_image(source_image: Image.Image, prompt: str, width: int, height: int) -> Image.Image:
    """Keep the user's uploaded image as the source; only apply requested CPU effects."""
    image = ImageOps.fit(source_image.convert("RGB"), (width, height), method=Image.Resampling.LANCZOS)
    image = _apply_prompt_grade(image, prompt)
    lower = prompt.lower()
    if any(word in lower for word in ("vignette", "cinematic")):
        mask = Image.new("L", image.size, 0)
        md = ImageDraw.Draw(mask)
        w,h=image.size
        md.ellipse((-w*.2,-h*.35,w*1.2,h*1.35), fill=180)
        mask = mask.filter(ImageFilter.GaussianBlur(max(12, int(min(w,h)*.07))))
        dark = Image.new("RGB", image.size, (5,8,18))
        image = Image.composite(image, dark, mask)
    if "border" in lower or "framed" in lower:
        border = max(5, min(width,height)//45)
        image = ImageOps.expand(image, border=border, fill=(226,181,92))
    return image


def _write_mp4(frames, output_path: Path, width: int, height: int, fps: int, duration_seconds: int, audio_path: Path | None = None) -> None:
    """Encode a streamed sequence of frames to MP4, optionally muxing a user audio track."""
    try:
        import imageio_ffmpeg
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("MP4 renderer unavailable. Install imageio-ffmpeg or make ffmpeg available on PATH.")
    command = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
        "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{width}x{height}", "-r", str(fps), "-i", "-"]
    has_audio = bool(audio_path and audio_path.is_file())
    if has_audio:
        command += ["-stream_loop", "-1", "-i", str(audio_path)]
        command += ["-map", "0:v:0", "-map", "1:a:0", "-c:a", "aac", "-b:a", "128k", "-shortest"]
    else:
        command += ["-an"]
    command += ["-t", str(duration_seconds), "-c:v", "libx264", "-preset", "ultrafast", "-crf", "25", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(output_path)]
    process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        assert process.stdin is not None
        for frame in frames:
            process.stdin.write(frame.convert("RGB").tobytes())
        process.stdin.close()
        stderr = process.stderr.read().decode("utf-8", errors="replace") if process.stderr else ""
        return_code = process.wait(timeout=max(240, duration_seconds * 15))
        if return_code != 0:
            raise RuntimeError(f"FFmpeg failed ({return_code}): {stderr[-1200:]}")
    except Exception:
        process.kill()
        process.wait()
        raise


def _render_video(poster: Image.Image, prompt: str, output_path: Path, progress: Callable[[int], None],
                  duration_seconds: int = 5, fps: int = 8, width: int = 854, height: int = 480,
                  audio_path: Path | None = None, quality: str = "sd") -> None:
    """Make a prompt-directed 2.5D video from an image; streams frames to FFmpeg."""
    width = max(320, min(int(width), 1920))
    height = max(320, min(int(height), 1920))
    fps = max(5, min(int(fps), 24))
    duration_seconds = max(1, min(int(duration_seconds), 600))
    # Keep CPU defaults modest. HD/FHD are supported but can take substantially longer.
    source = ImageOps.fit(poster.convert("RGB"), (width, height), method=Image.Resampling.LANCZOS)
    lower = prompt.lower()
    zoom_out = "zoom out" in lower or "pull back" in lower
    zoom_in = not zoom_out
    pan_left = "pan left" in lower or "move left" in lower
    pan_right = "pan right" in lower or "move right" in lower
    palette = _apply_prompt_lighting(_prompt_palette(prompt), prompt)
    hdr_style = quality == "hdr-style" or "hdr" in lower
    if hdr_style:
        source = ImageEnhance.Contrast(source).enhance(1.18)
        source = ImageEnhance.Color(source).enhance(1.22)
        source = ImageEnhance.Brightness(source).enhance(1.04)
    if "snow" in lower or "barf" in lower:
        particle = (239, 248, 255)
    elif "petal" in lower or "flower" in lower or "phool" in lower:
        particle = (255, 150, 190)
    elif "blue lightning" in lower or "electric" in lower or "lightning" in lower:
        particle = (116, 190, 255)
    elif "fire" in lower or "ember" in lower:
        particle = (255, 112, 42)
    else:
        particle = palette["glow"]
    frame_count = fps * duration_seconds
    def frames():
        for index in range(frame_count):
            t = index / max(1, frame_count - 1)
            zoom = 1.0 + (0.075 * t if zoom_in else -0.10 * t)
            if zoom_in:
                scaled_w = max(width, int(width * zoom)); scaled_h = max(height, int(height * zoom))
                scaled = source.resize((scaled_w, scaled_h), Image.Resampling.BILINEAR)
                overflow_x=max(0,scaled.width-width); overflow_y=max(0,scaled.height-height)
                if pan_left: fx=1-t
                elif pan_right: fx=t
                else: fx=0.5
                dx=int(overflow_x*fx); dy=int(overflow_y*(0.5 + 0.18*math.sin(t*math.pi)))
                frame=scaled.crop((dx,dy,dx+width,dy+height))
            else:
                scaled_w=max(1,int(width*zoom)); scaled_h=max(1,int(height*zoom))
                scaled=source.resize((scaled_w,scaled_h),Image.Resampling.BILINEAR)
                frame=source.copy()
                px=(width-scaled_w)//2 + (int((t-.5)*18) if pan_right else -int((t-.5)*18) if pan_left else 0)
                py=(height-scaled_h)//2
                frame.paste(scaled,(px,py))
            overlay=Image.new("RGBA",(width,height),(0,0,0,0)); od=ImageDraw.Draw(overlay,"RGBA")
            if "no particles" not in lower and "without particles" not in lower:
                particle_count=22 if "many particles" in lower else 12
                for j in range(particle_count):
                    x=(j*43 + int(t*78*(1 if not pan_left else -1)))%width
                    y=(j*29 + int(t*54))%height
                    r=max(1, int((1+(j%3))*min(width,height)/480))
                    if "petal" in lower or "flower" in lower or "phool" in lower:
                        od.ellipse((x-r*2,y-r,x+r*2,y+r),fill=(*particle,155))
                    elif "rain" in lower:
                        od.line((x,y,x-5,y+13),fill=(184,216,244,155),width=max(1, width//854))
                    elif "snow" in lower or "barf" in lower:
                        od.ellipse((x-r,y-r,x+r,y+r),fill=(*particle,190))
                    else:
                        od.ellipse((x-r,y-r,x+r,y+r),fill=(*particle,145))
            if any(word in lower for word in ("light beams", "god rays", "volumetric", "cinematic vfx", "cinematic lighting")):
                for x in (int(width*.3),int(width*.68)):
                    od.polygon([(x-int(width*.012),0),(x+int(width*.006),0),(x+int(width*.10),height),(x+int(width*.05),height)],fill=(*palette["glow"],22))
            if "lightning" in lower or "electric" in lower:
                for x in (int(width*.22),int(width*.8)):
                    points=[(x,0),(x-12,45),(x+8,83),(x-14,132),(x+5,190),(x-7,height)]
                    od.line(points,fill=(*particle,210),width=max(2,width//240))
            if "flash" in lower or "explosion" in lower:
                radius=int(9+25*math.sin(t*math.pi))
                od.ellipse((width*.5-radius,height*.46-radius,width*.5+radius,height*.46+radius),fill=(255,244,199,35))
            frame=Image.alpha_composite(frame.convert("RGBA"),overlay).convert("RGB")
            progress(5+int((index+1)/frame_count*90))
            yield frame
    _write_mp4(frames(), output_path, width, height, fps, duration_seconds, audio_path)


def _platform_dimensions(request_data: dict, kind: str) -> tuple[int, int]:
    ratio = str(request_data.get("aspect_ratio") or "16:9")
    quality = str(request_data.get("quality") or "sd")
    long_edge = {"sd": 854, "hd": 1280, "full-hd": 1920, "hdr-style": 1280}.get(quality, 854)
    if quality == "sd":
        long_edge = 854
    ratio_map = {"16:9": (16,9), "9:16": (9,16), "1:1": (1,1), "4:5": (4,5), "4:3": (4,3)}
    rw, rh = ratio_map.get(ratio, (16,9))
    width = int(long_edge if rw >= rh else long_edge * rw / rh)
    height = int(long_edge if rh > rw else long_edge * rh / rw)
    # yuv420p encoders require even dimensions.
    return max(320, width - width % 2), max(320, height - height % 2)


def submit_cpu_generation(job: dict, request_data: dict) -> dict:
    job_id = job["id"]
    kind = job["kind"]
    prompt = job["prompt"]
    output_dir = settings.absolute_generated_dir / job_id
    output_dir.mkdir(parents=True, exist_ok=True)
    update_job(job_id, status="running", progress=2, engine="CPU prompt-directed renderer", error=None)

    video_width, video_height = _platform_dimensions(request_data, kind)
    duration_seconds = max(1, min(int(request_data.get("duration_seconds") or 5), 600))
    fps = max(5, min(int(request_data.get("fps") or 8), 24))
    quality = str(request_data.get("quality") or "sd")
    if quality in {"hd", "full-hd"} and (video_width * video_height * fps > 1280 * 720 * 12):
        # Supported, but deliberately cap CPU-heavy frame rate for safer low-memory operation.
        fps = min(fps, 8)

    if kind == "image":
        requested_width = max(320, int(request_data.get("width") or video_width))
        requested_height = max(320, int(request_data.get("height") or video_height))
        width = min(1920, requested_width)
        height = min(1920, requested_height)
    else:
        poster_scale = min(1.0, 1024 / max(video_width, video_height))
        width = max(320, int(video_width * poster_scale))
        height = max(320, int(video_height * poster_scale))

    reference_used = False
    input_asset_id = request_data.get("input_asset_id")
    if input_asset_id:
        safe_id = Path(str(input_asset_id)).name
        if safe_id != input_asset_id:
            raise ValueError("Invalid uploaded reference image ID.")
        reference_path = settings.absolute_upload_dir / safe_id
        if not reference_path.is_file() or reference_path.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp"}:
            raise ValueError("Uploaded reference image was not found or has an unsupported format.")
        with Image.open(reference_path) as source_image:
            poster = _render_reference_image(source_image, prompt, width, height)
        reference_used = True
    else:
        raw_seed = request_data.get("seed")
        generation_seed = int(raw_seed) if raw_seed is not None else int(job_id.replace("-", "")[:8], 16)
        poster = render_illustration(prompt, width, height, seed=generation_seed)

    poster_path = output_dir / "preview.png"
    poster.save(poster_path, format="PNG", optimize=True)
    assets = [{"filename": poster_path.name, "media_type": "images", "storage": "local",
               "relative_path": f"{job_id}/{poster_path.name}", "type": "generated"}]

    audio_path = None
    audio_asset_id = request_data.get("audio_asset_id")
    if audio_asset_id:
        safe_audio_id = Path(str(audio_asset_id)).name
        if safe_audio_id != audio_asset_id:
            raise ValueError("Invalid uploaded audio asset ID.")
        candidate = settings.absolute_upload_dir / safe_audio_id
        if not candidate.is_file() or candidate.suffix.lower() not in {".mp3", ".wav", ".m4a", ".ogg", ".flac"}:
            raise ValueError("Uploaded audio track was not found or is unsupported.")
        audio_path = candidate

    generation_mode = request_data.get("generation_mode") or ("text-to-image" if kind == "image" else "text-to-video")
    # All video requests output a still poster plus the MP4 video. Image-only requests output PNG.
    if kind in {"video", "cartoon"}:
        video_path = output_dir / "animation.mp4"
        def set_progress(value: int):
            update_job(job_id, status="running", progress=value)
        _render_video(poster, prompt, video_path, set_progress,
                      duration_seconds=duration_seconds, fps=fps,
                      width=video_width, height=video_height,
                      audio_path=audio_path, quality=quality)
        assets.append({"filename": video_path.name, "media_type": "videos", "storage": "local",
                       "relative_path": f"{job_id}/{video_path.name}", "type": "generated"})

    notes = []
    notes.append("The uploaded reference image was used as the source frame." if reference_used else "A prompt-directed procedural illustration was created.")
    if audio_path:
        notes.append("Your uploaded audio was muxed into the MP4 soundtrack.")
    else:
        notes.append("No audio track was supplied; the MP4 has no soundtrack.")
    if quality == "hdr-style":
        notes.append("HDR-style means an enhanced SDR color grade, not true 10-bit HDR output.")
    notes.append("CPU renderer: motion is 2.5D camera/VFX animation, not neural photorealistic video generation or rigged 3D animation.")
    if duration_seconds > 60:
        notes.append("Long CPU renders can take a long time. Keep the backend process running until the job completes.")

    return update_job(job_id, status="completed", progress=100, engine="CPU prompt-directed renderer",
        result={"engine": "CPU prompt-directed renderer", "assets": assets,
                "reference_used": reference_used, "audio_used": bool(audio_path),
                "generation_mode": generation_mode, "platform": request_data.get("platform"),
                "aspect_ratio": request_data.get("aspect_ratio"), "quality": quality,
                "duration_seconds": duration_seconds if kind in {"video", "cartoon"} else None,
                "fps": fps if kind in {"video", "cartoon"} else None,
                "output_format": "mp4" if kind in {"video", "cartoon"} else "png",
                "note": " ".join(notes)}, error=None)

