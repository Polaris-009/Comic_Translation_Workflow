"""Text fitting, ink removal and lettering on a single image."""
import re

import numpy as np
from PIL import Image, ImageFont

from ink import erase_isolated_ink

FONTS = {
    "dialogue": ("C:/Windows/Fonts/simhei.ttf", 0),
    "caption": ("C:/Windows/Fonts/simhei.ttf", 0),
    "headline": ("C:/Windows/Fonts/msyhbd.ttc", 0),
    "title": ("C:/Windows/Fonts/msyhbd.ttc", 0),
    "body": ("C:/Windows/Fonts/msyh.ttc", 0),
    "body_b": ("C:/Windows/Fonts/simhei.ttf", 0),
    "kaishu": ("C:/Windows/Fonts/simkai.ttf", 0),
    "serif": ("C:/Windows/Fonts/simsun.ttc", 0),
}

TOKEN_RE = re.compile(r"——|…+|\.\.\.|[A-Za-z0-9][A-Za-z0-9'’\-\.]*|[\u4e00-\u9fff]|\s+|.", re.S)
FORBID_START = "，。、；：？！…—）》」』”’,.;:?!)]}"


def wrap_text(text, font, max_w):
    """Wrap (CJK aware). Returns list of lines."""
    lines = []
    for para in text.split("\n"):
        if not para:
            lines.append("")
            continue
        tokens = TOKEN_RE.findall(para)
        cur = ""
        for tok in tokens:
            if tok.isspace():
                if cur:
                    cur += " " if not cur.endswith(" ") else ""
                continue
            trial = cur + tok
            if font.getlength(trial) <= max_w or not cur:
                cur = trial
            else:
                lines.append(cur.rstrip())
                cur = tok
        if cur:
            lines.append(cur.rstrip())
    # CJK kinsoku: no line may start with closing punctuation / small kana etc.
    i = 1
    while i < len(lines):
        while lines[i] and lines[i][0] in FORBID_START:
            lines[i - 1] += lines[i][0]
            lines[i] = lines[i][1:]
        if not lines[i]:
            lines.pop(i)
            continue
        i += 1
    # a line made only of a long dash/ellipsis is ugly: glue to previous line
    for i in range(len(lines) - 1, 0, -1):
        if lines[i] and all(ch in "…—" for ch in lines[i]):
            lines[i - 1] += lines[i]
            lines.pop(i)
    return lines


def fit_text(draw, text, font_path, idx, max_w, max_h, size_max, size_min=9,
             line_height=1.0):
    best = None
    size = int(size_max)
    while size >= size_min:
        font = ImageFont.truetype(font_path, size, index=idx)
        lines = wrap_text(text, font, max_w)
        lh = int(size * (1.12 if line_height == 1.0 else line_height))
        total_h = lh * len(lines)
        widest = max((font.getlength(l) for l in lines), default=0)
        if total_h <= max_h and widest <= max_w:
            best = (font, lines, lh, size)
            break
        size -= 1
    if best is None:
        font = ImageFont.truetype(font_path, size_min, index=idx)
        lines = wrap_text(text, font, max_w)
        lh = int(size_min * 1.12)
        best = (font, lines, lh, size_min)
    return best


def erase_all(region, thresh=195, bg=None):
    """Wipe every ink pixel inside the box and fill with the local background colour."""
    a = np.asarray(region).astype(np.int16)
    gray = a.mean(axis=2)
    ink = gray < thresh
    out = a.copy()
    if bg is None:
        bright = a[~ink]
        if len(bright) == 0:
            bg = [255, 255, 255]
        else:
            bg = np.median(bright, axis=0).astype(int).tolist()
    out[ink] = bg
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)), ink


def draw_item(draw, img, item, box, report):
    bbox = [int(v) for v in box["bbox"]]
    if item.get("pad") is not None:
        p = int(item["pad"])
        bbox = [bbox[0] + p, bbox[1] + p, max(6, bbox[2] - 2 * p), max(6, bbox[3] - 2 * p)]
    x, y, w, h = bbox
    # keep inside page
    x = max(0, x); y = max(0, y)
    w = min(w, img.width - x); h = min(h, img.height - y)
    if w < 5 or h < 5:
        report.append({"id": item.get("id"), "error": "bad bbox"})
        return
    style = item.get("style", "dialogue")
    font_path, fidx = FONTS.get(item.get("font", style), FONTS["dialogue"])

    # ---- erase original lettering ----
    crop = img.crop((x, y, x + w, y + h))
    bg_hint = None
    if item.get("bg"):
        c = item["bg"]
        bg_hint = c if isinstance(c, list) else {"white": [255, 255, 255], "yellow": [255, 230, 120],
                                                 "black": [10, 10, 10]}[c]
    mode = item.get("erase", "all")
    eth = int(item.get("erase_thresh", 195))
    if mode == "none":
        cropped = crop
        erased = np.zeros(crop.size[::-1], dtype=bool)
    elif mode == "all":
        cropped, erased = erase_all(crop, thresh=eth, bg=bg_hint)
    elif mode == "invert":
        arr = np.asarray(crop).astype(np.int16)
        light = arr.mean(axis=2) > eth
        bgv = bg_hint or [10, 10, 10]
        arr[light] = bgv
        cropped = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
        erased = light
    elif mode == "red":
        arr = np.asarray(crop).astype(np.int16)
        m = (arr[:, :, 0] > 130) & (arr[:, :, 1] < 110) & (arr[:, :, 2] < 110)
        bgv = bg_hint if bg_hint else [20, 18, 24]
        arr[m] = bgv
        cropped = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
        erased = m
    elif mode == "yellow":
        # wipe yellow/olive/yellowish-AA pixels (keeps black bg and red rules)
        arr = np.asarray(crop).astype(np.int16)
        r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
        m = ((r - b) > 40) & ((g - b) > 25) & (r > 40)
        bgv = bg_hint if bg_hint else [10, 10, 12]
        arr[m] = bgv
        cropped = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
        erased = m
    elif mode == "ctext":
        # erase coloured lettering only: warm (red/orange) or cool (blue) pixels.
        # Black borders/rules and pure white stay untouched, so the box can be
        # generous and may overlap artwork borders (they are not matched).
        arr = np.asarray(crop).astype(np.int16)
        r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
        warm = ((r - b) > 45) & ((r - g) > 40) & (r > 120)
        cool = ((b - r) > 50) & ((b - g) > 25) & (b > 90)
        m = warm | cool
        if bg_hint:
            bgv = bg_hint
        else:
            keep = arr[~m]
            bgv = np.median(keep, axis=0).astype(int).tolist() if len(keep) else [255, 255, 255]
        arr[m] = bgv
        cropped = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
        erased = m
    else:
        cropped, erased = erase_isolated_ink(crop, thresh=eth, bg=bg_hint,
                                       safe_border=int(item.get("safe_border", 4)))
    img.paste(cropped, (x, y))

    if not item.get("zh", "").strip():
        return

    # decide text color from background
    ca = np.asarray(cropped).astype(np.int16)
    bgpix = ca[~erased] if (~erased).any() else ca.reshape(-1, 3)
    bg_lum = float(np.median(bgpix.mean(axis=1)))
    color = item.get("color") or ("white" if bg_lum < 128 else "black")
    if isinstance(color, (list, tuple)):
        color = tuple(int(c) for c in color)

    pad = item.get("padding")
    if pad is None:
        pad = max(3, int(min(w, h) * 0.055))
    max_w = max(10, w - 2 * pad)
    max_h = max(10, h - 2 * pad)

    text = item.get("zh", "")
    vertical = bool(item.get("vertical"))
    size_max = int(item.get("font_size") or min(max_w * 0.95, max_h * 0.62))
    size_max = max(9, size_max)

    if vertical:
        cols = []
        col_chars = []
        max_col_h = max_h
        n = max(1, int(max_col_h // max(9, size_max * 1.05)))
        chars = [c for c in text if not c.isspace()]
        for i in range(0, len(chars), n):
            cols.append(chars[i:i + n])
        size = size_max
        while size >= 9:
            font = ImageFont.truetype(font_path, size, index=fidx)
            cw = size + 2
            th = max((len(c) * int(size * 1.05) for c in cols), default=0)
            if (cw * len(cols) <= max_w and th <= max_h) or size == 9:
                break
            size -= 1
        font = ImageFont.truetype(font_path, size, index=fidx)
        cw = size + 2
        tw = cw * len(cols)
        th = max((len(c) * int(size * 1.05) for c in cols), default=0)
        x0 = x + pad + max(0, (max_w - tw) // 2)
        y0 = y + pad + max(0, (max_h - th) // 2)
        for ci, col in enumerate(cols):
            for ri, ch in enumerate(col):
                draw.text((x0 + ci * cw + cw // 2, y0 + ri * int(size * 1.05)),
                          ch, font=font, fill=color, anchor="ma")
    else:
        font, lines, lh, size = fit_text(draw, text, font_path, fidx, max_w, max_h, size_max)
        total_h = lh * len(lines)
        align = item.get("align", "center")
        y0 = y + pad + max(0, (max_h - total_h) // 2)
        for i, line in enumerate(lines):
            lw = font.getlength(line)
            if align == "left":
                lx = x + pad
            elif align == "right":
                lx = x + w - pad - lw
            else:
                lx = x + pad + max(0, (max_w - lw) / 2)
            draw.text((lx, y0 + i * lh), line, font=font, fill=color)
        if total_h > max_h + 1 or size <= 9:
            report.append({"id": item.get("id"), "overflow": True, "size": size,
                           "need_h": total_h, "box_h": max_h, "lines": len(lines)})
