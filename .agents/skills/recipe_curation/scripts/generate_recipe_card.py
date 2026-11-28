#!/usr/bin/env python3
"""
Generate a printable 4x6 photo-sized (4in x 6in) ingredients-only PDF & JPEG recipe card
with a QR code linking to the full recipe on Yolanda's YoloCookBlob GitHub Pages site.

Zero external Python dependencies (uses Python stdlib + macOS Google Chrome headless).
"""

import argparse
import base64
import html
import mimetypes
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import List, Optional, Tuple

BASE_BLOG_URL = "https://yolanda-ht.github.io/YoloCookBlob"

CHROME_CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
    "google-chrome",
    "chromium",
]


# ---------------------------------------------------------------------------
# Pure-Python ISO/IEC 18004 QR Code Generator (Byte Mode, EC Level M, V1-V12)
# ---------------------------------------------------------------------------

# Version -> (total_data_codewords, ec_per_block, [(num_blocks, data_per_block), ...])
_QR_EC_M_TABLE = {
    1: (16, 10, [(1, 16)]),
    2: (28, 16, [(1, 28)]),
    3: (44, 26, [(1, 44)]),
    4: (64, 18, [(2, 32)]),
    5: (86, 24, [(2, 43)]),
    6: (108, 16, [(4, 27)]),
    7: (124, 18, [(4, 31)]),
    8: (154, 22, [(2, 38), (2, 39)]),
    9: (182, 22, [(3, 36), (2, 37)]),
    10: (216, 26, [(4, 43), (1, 44)]),
    11: (254, 30, [(1, 50), (4, 51)]),
    12: (290, 22, [(6, 36), (2, 37)]),
}

_ALIGNMENT_COORDS = {
    1: [],
    2: [6, 18],
    3: [6, 22],
    4: [6, 26],
    5: [6, 30],
    6: [6, 34],
    7: [6, 22, 38],
    8: [6, 24, 42],
    9: [6, 26, 46],
    10: [6, 28, 50],
    11: [6, 30, 54],
    12: [6, 32, 58],
}

# GF(256) with primitive polynomial 0x11d
_GF_EXP = [0] * 512
_GF_LOG = [0] * 256
_x = 1
for _i in range(255):
    _GF_EXP[_i] = _x
    _GF_LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _GF_EXP[_i] = _GF_EXP[_i - 255]


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _rs_generator_poly(degree: int) -> List[int]:
    poly = [1]
    for i in range(degree):
        next_poly = [0] * (len(poly) + 1)
        factor = _GF_EXP[i]
        for j, coef in enumerate(poly):
            next_poly[j] ^= coef
            next_poly[j + 1] ^= _gf_mul(coef, factor)
        poly = next_poly
    return poly


def _rs_encode(data: List[int], ec_len: int) -> List[int]:
    gen = _rs_generator_poly(ec_len)
    rem = list(data) + [0] * ec_len
    for i in range(len(data)):
        coef = rem[i]
        if coef != 0:
            for j in range(1, len(gen)):
                rem[i + j] ^= _gf_mul(gen[j], coef)
    return rem[len(data):]


def _bch_format_bits(ec_bits: int, mask: int) -> int:
    data = (ec_bits << 3) | mask
    rem = data << 10
    for i in range(14, 9, -1):
        if rem & (1 << i):
            rem ^= 0x537 << (i - 10)
    return ((data << 10) | rem) ^ 0x5412


def _bch_version_bits(version: int) -> int:
    rem = version << 12
    for i in range(17, 11, -1):
        if rem & (1 << i):
            rem ^= 0x1F25 << (i - 12)
    return (version << 12) | rem


def generate_qr_matrix(text: str) -> List[List[bool]]:
    payload = text.encode("utf-8")
    n_bytes = len(payload)

    version = None
    for v in range(1, 13):
        cap = _QR_EC_M_TABLE[v][0]
        count_bits = 8 if v <= 9 else 16
        needed_bits = 4 + count_bits + n_bytes * 8
        if needed_bits <= cap * 8:
            version = v
            break
    if version is None:
        raise ValueError(f"URL too long for QR V1-V12 ({n_bytes} bytes)")

    total_data_cw, ec_len, block_specs = _QR_EC_M_TABLE[version]
    count_bits = 8 if version <= 9 else 16

    # Build bit stream: mode 0100 (byte), length, payload, terminator, pad bytes
    bits: List[int] = []

    def push_bits(val: int, length: int) -> None:
        for shift in range(length - 1, -1, -1):
            bits.append((val >> shift) & 1)

    push_bits(0b0100, 4)
    push_bits(n_bytes, count_bits)
    for b in payload:
        push_bits(b, 8)

    max_bits = total_data_cw * 8
    term = min(4, max_bits - len(bits))
    push_bits(0, term)
    while len(bits) % 8 != 0:
        bits.append(0)

    codewords = [
        int("".join(str(b) for b in bits[i : i + 8]), 2)
        for i in range(0, len(bits), 8)
    ]
    pad_bytes = [0xEC, 0x11]
    pad_idx = 0
    while len(codewords) < total_data_cw:
        codewords.append(pad_bytes[pad_idx % 2])
        pad_idx += 1

    # Split into blocks and compute RS EC
    data_blocks: List[List[int]] = []
    ec_blocks: List[List[int]] = []
    offset = 0
    for num_blocks, data_per_block in block_specs:
        for _ in range(num_blocks):
            blk = codewords[offset : offset + data_per_block]
            offset += data_per_block
            data_blocks.append(blk)
            ec_blocks.append(_rs_encode(blk, ec_len))

    # Interleave codewords
    interleaved: List[int] = []
    max_data_len = max(len(b) for b in data_blocks)
    for i in range(max_data_len):
        for blk in data_blocks:
            if i < len(blk):
                interleaved.append(blk[i])
    for i in range(ec_len):
        for blk in ec_blocks:
            interleaved.append(blk[i])

    bit_stream: List[int] = []
    for cw in interleaved:
        for shift in range(7, -1, -1):
            bit_stream.append((cw >> shift) & 1)

    size = 17 + 4 * version
    modules: List[List[Optional[bool]]] = [[None] * size for _ in range(size)]
    is_function: List[List[bool]] = [[False] * size for _ in range(size)]

    def set_func(r: int, c: int, val: bool) -> None:
        modules[r][c] = val
        is_function[r][c] = True

    # Finder patterns + separators
    def draw_finder(r0: int, c0: int) -> None:
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = r0 + dr, c0 + dc
                if 0 <= r < size and 0 <= c < size:
                    in_outer = 0 <= dr <= 6 and 0 <= dc <= 6
                    on_border = dr in (0, 6) or dc in (0, 6)
                    in_center = 2 <= dr <= 4 and 2 <= dc <= 4
                    set_func(r, c, in_outer and (on_border or in_center))

    draw_finder(0, 0)
    draw_finder(0, size - 7)
    draw_finder(size - 7, 0)

    # Timing patterns
    for i in range(size):
        if not is_function[6][i]:
            set_func(6, i, i % 2 == 0)
        if not is_function[i][6]:
            set_func(i, 6, i % 2 == 0)

    # Alignment patterns
    coords = _ALIGNMENT_COORDS[version]
    for r in coords:
        for c in coords:
            if is_function[r][c]:
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    val = max(abs(dr), abs(dc)) != 1
                    set_func(r + dr, c + dc, val)

    # Reserve format info + dark module
    for i in range(9):
        if not is_function[8][i]:
            set_func(8, i, False)
        if not is_function[i][8]:
            set_func(i, 8, False)
    for i in range(size - 8, size):
        if not is_function[8][i]:
            set_func(8, i, False)
        if not is_function[i][8]:
            set_func(i, 8, False)
    set_func(size - 8, 8, True)  # Dark module

    # Version info for V >= 7
    if version >= 7:
        vbits = _bch_version_bits(version)
        for i in range(18):
            bit = bool((vbits >> i) & 1)
            a = size - 11 + (i % 3)
            b = i // 3
            set_func(b, a, bit)
            set_func(a, b, bit)

    # Place data bits in zigzag
    bit_idx = 0
    col = size - 1
    upward = True
    while col > 0:
        if col == 6:
            col -= 1
        row_range = range(size - 1, -1, -1) if upward else range(size)
        for row in row_range:
            for c in (col, col - 1):
                if not is_function[row][c]:
                    val = bool(bit_stream[bit_idx]) if bit_idx < len(bit_stream) else False
                    bit_idx += 1
                    modules[row][c] = val
        upward = not upward
        col -= 2

    def mask_cond(m: int, r: int, c: int) -> bool:
        if m == 0:
            return (r + c) % 2 == 0
        if m == 1:
            return r % 2 == 0
        if m == 2:
            return c % 3 == 0
        if m == 3:
            return (r + c) % 3 == 0
        if m == 4:
            return ((r // 2) + (c // 3)) % 2 == 0
        if m == 5:
            return ((r * c) % 2) + ((r * c) % 3) == 0
        if m == 6:
            return (((r * c) % 2) + ((r * c) % 3)) % 2 == 0
        return (((r + c) % 2) + ((r * c) % 3)) % 2 == 0

    def apply_mask_and_format(m: int) -> List[List[bool]]:
        grid = [
            [
                (bool(modules[r][c]) ^ mask_cond(m, r, c))
                if not is_function[r][c]
                else bool(modules[r][c])
                for c in range(size)
            ]
            for r in range(size)
        ]
        # Format bits for EC Level M (00)
        fbits = _bch_format_bits(0b00, m)
        # First copy (top-left)
        for i in range(6):
            grid[8][i] = bool((fbits >> (14 - i)) & 1)
        grid[8][7] = bool((fbits >> 8) & 1)
        grid[8][8] = bool((fbits >> 7) & 1)
        grid[7][8] = bool((fbits >> 6) & 1)
        for i in range(6):
            grid[5 - i][8] = bool((fbits >> (5 - i)) & 1)
        # Second copy (bottom-left & top-right)
        for i in range(7):
            grid[size - 1 - i][8] = bool((fbits >> (14 - i)) & 1)
        for i in range(8):
            grid[8][size - 8 + i] = bool((fbits >> (7 - i)) & 1)
        return grid

    def penalty(grid: List[List[bool]]) -> int:
        score = 0
        # Rule 1: runs of >= 5
        for r in range(size):
            run = 1
            for c in range(1, size):
                if grid[r][c] == grid[r][c - 1]:
                    run += 1
                    if run == 5:
                        score += 3
                    elif run > 5:
                        score += 1
                else:
                    run = 1
        for c in range(size):
            run = 1
            for r in range(1, size):
                if grid[r][c] == grid[r - 1][c]:
                    run += 1
                    if run == 5:
                        score += 3
                    elif run > 5:
                        score += 1
                else:
                    run = 1
        # Rule 2: 2x2 blocks
        for r in range(size - 1):
            for c in range(size - 1):
                v = grid[r][c]
                if v == grid[r][c + 1] == grid[r + 1][c] == grid[r + 1][c + 1]:
                    score += 3
        # Rule 4: dark ratio balance
        dark = sum(1 for r in range(size) for c in range(size) if grid[r][c])
        pct = (dark * 100) / (size * size)
        score += int(abs(pct - 50) // 5) * 10
        return score

    best_grid = None
    best_score = 10**9
    for m in range(8):
        g = apply_mask_and_format(m)
        s = penalty(g)
        if s < best_score:
            best_score = s
            best_grid = g
    assert best_grid is not None
    return best_grid


def qr_to_svg(url: str, dark_color: str = "#2C241E", quiet_zone: int = 2) -> str:
    matrix = generate_qr_matrix(url)
    n = len(matrix)
    dim = n + quiet_zone * 2
    rects = []
    for r, row in enumerate(matrix):
        for c, val in enumerate(row):
            if val:
                rects.append(
                    f'<rect x="{c + quiet_zone}" y="{r + quiet_zone}" width="1" height="1"/>'
                )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {dim} {dim}" '
        f'shape-rendering="crispEdges">'
        f'<rect width="{dim}" height="{dim}" fill="#FFFFFF"/>'
        f'<g fill="{dark_color}">{"".join(rects)}</g></svg>'
    )


# ---------------------------------------------------------------------------
# Recipe Markdown Parser (Ingredients Only)
# ---------------------------------------------------------------------------

def parse_recipe_markdown(md_path: Path) -> dict:
    text = md_path.read_text(encoding="utf-8")
    lines = text.splitlines()

    title = md_path.stem.replace("_", " ")
    meta_lines: List[str] = []
    image_rel: Optional[str] = None

    for line in lines:
        s = line.strip()
        if s.startswith("# ") and not s.startswith("## "):
            title = s[2:].strip()
            break

    for line in lines:
        s = line.strip()
        if s.startswith(">"):
            cleaned = re.sub(r"<br\s*/?>", "", s.lstrip(">").strip(), flags=re.I).strip()
            if cleaned:
                meta_lines.append(cleaned)
        if image_rel is None:
            m = re.search(r"!\[[^\]]*\]\(([^)]+)\)", s)
            if m:
                image_rel = m.group(1).strip()

    # Extract only the Ingredients section
    in_ingredients = False
    sections: List[Tuple[Optional[str], List[Tuple[int, str]]]] = []
    current_heading: Optional[str] = None
    current_items: List[Tuple[int, str]] = []

    def flush_section() -> None:
        nonlocal current_heading, current_items
        if current_heading is not None or current_items:
            sections.append((current_heading, current_items))
        current_heading = None
        current_items = []

    for line in lines:
        stripped = line.strip()
        if re.match(r"^##\s+", stripped):
            if re.search(r"ingredients", stripped, flags=re.I):
                in_ingredients = True
                continue
            elif in_ingredients:
                break
        if not in_ingredients:
            continue

        if re.match(r"^###\s+", stripped):
            flush_section()
            heading = re.sub(r"^###\s*", "", stripped)
            # Strip leading numbering like "1.1 " and bold markers
            heading = re.sub(r"^\d+(\.\d+)*\.?\s*", "", heading)
            heading = re.sub(r"^[_*]+|[_*]+$", "", heading).strip().rstrip(":")
            current_heading = heading
            continue

        m_bullet = re.match(r"^(\s*)[-*+]\s+(.*)$", line)
        if m_bullet:
            indent = len(m_bullet.group(1))
            level = 1 if indent >= 2 else 0
            item_text = m_bullet.group(2).strip()
            current_items.append((level, item_text))
        elif stripped and not stripped.startswith("---"):
            # Standalone sub-label like "__Peach mix:__"
            label = re.sub(r"^[_*]+|[_*]+$", "", stripped).strip().rstrip(":")
            if label:
                flush_section()
                current_heading = label

    flush_section()

    # Resolve image path relative to markdown file
    image_path: Optional[Path] = None
    if image_rel:
        candidate = (md_path.parent / image_rel).resolve()
        if candidate.exists():
            image_path = candidate

    return {
        "title": title,
        "meta": meta_lines,
        "sections": sections,
        "image_path": image_path,
    }


def derive_blog_url(md_path: Path, repo_root: Path) -> str:
    rel = md_path.resolve().relative_to(repo_root.resolve())
    rel_no_ext = rel.with_suffix(".html").as_posix()
    return f"{BASE_BLOG_URL}/{rel_no_ext}"


def format_inline_md(text: str) -> str:
    escaped = html.escape(text)
    escaped = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"__(.+?)__", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"\*(.+?)\*", r"<em>\1</em>", escaped)
    return escaped


def image_to_data_uri(img_path: Path) -> str:
    mime, _ = mimetypes.guess_type(str(img_path))
    if not mime:
        mime = "image/png"
    b64 = base64.b64encode(img_path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{b64}"


def build_card_html(
    title: str,
    meta: List[str],
    sections: List[Tuple[Optional[str], List[Tuple[int, str]]]],
    url: str,
    image_path: Optional[Path] = None,
) -> str:
    total_items = sum(len(items) for _, items in sections)
    total_headings = sum(1 for h, _ in sections if h)
    density = total_items + total_headings * 1.6

    # Adaptive typography & layout so everything fits cleanly on one 4x6 card
    total_chars = sum(len(t) for _, items in sections for _, t in items)
    use_two_cols = density > 12 or total_chars > 460
    title_pt = 13.8 if len(title) <= 26 else (12.0 if len(title) <= 44 else 10.6)
    if density <= 10 and total_chars <= 360:
        font_pt, line_h, heading_pt = 9.4, 1.34, 8.8
    elif density <= 18 and total_chars <= 680:
        font_pt, line_h, heading_pt = 8.4, 1.28, 7.9
    elif density <= 26 and total_chars <= 1050:
        font_pt, line_h, heading_pt = 7.4, 1.22, 7.1
    else:
        font_pt, line_h, heading_pt = 6.8, 1.18, 6.7

    # Keep only concise yield/category metadata for the card header
    yield_or_cat = [
        m for m in meta if re.match(r"^(yield|category|servings|makes)", m, flags=re.I)
    ]
    meta_html = (
        f'<div class="meta">{" &middot; ".join(html.escape(m) for m in yield_or_cat)}</div>'
        if yield_or_cat
        else ""
    )

    thumb_html = ""
    if image_path and image_path.exists():
        uri = image_to_data_uri(image_path)
        thumb_html = f'<div class="thumb-wrap"><img src="{uri}" alt="{html.escape(title)}"/></div>'

    sec_blocks = []
    for heading, items in sections:
        parts = ['<div class="ing-group">']
        if heading:
            parts.append(f'<div class="ing-heading">{html.escape(heading)}</div>')
        parts.append('<ul class="ing-list">')
        for level, text in items:
            cls = ' class="sub-item"' if level > 0 else ""
            # Highlight ingredient name before colon if present
            if ":" in text and level == 0:
                name, qty = text.split(":", 1)
                rendered = (
                    f'<span class="ing-name">{format_inline_md(name.strip())}</span>'
                    f'<span class="ing-qty"> — {format_inline_md(qty.strip())}</span>'
                )
            else:
                rendered = format_inline_md(text)
            parts.append(f"<li{cls}>{rendered}</li>")
        parts.append("</ul></div>")
        sec_blocks.append("".join(parts))

    qr_svg = qr_to_svg(url)
    cols_css = "column-count: 2; column-gap: 0.16in;" if use_two_cols else ""

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>{html.escape(title)} — Ingredients Card</title>
<style>
  @page {{
    size: 4in 6in;
    margin: 0;
  }}
  * {{
    box-sizing: border-box;
    margin: 0;
    padding: 0;
  }}
  html, body {{
    width: 4in;
    height: 6in;
    overflow: hidden;
    background: #FDFBF7;
    color: #2C241E;
    font-family: -apple-system, BlinkMacSystemFont, "Helvetica Neue", Arial, sans-serif;
    -webkit-print-color-adjust: exact;
    print-color-adjust: exact;
  }}
  .card {{
    width: 4in;
    height: 6in;
    padding: 0.24in 0.25in 0.22in 0.25in;
    display: flex;
    flex-direction: column;
    position: relative;
  }}
  .card::before {{
    content: "";
    position: absolute;
    inset: 0.11in;
    border: 1px solid #DFD3C3;
    border-radius: 5px;
    pointer-events: none;
  }}
  .header {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 0.14in;
    padding-bottom: 0.11in;
    border-bottom: 1.5px solid #C89F72;
  }}
  .header-text {{
    flex: 1;
    min-width: 0;
  }}
  .eyebrow {{
    font-size: 6.2pt;
    letter-spacing: 0.13em;
    text-transform: uppercase;
    color: #9A6B3F;
    font-weight: 600;
    margin-bottom: 0.03in;
  }}
  h1 {{
    font-family: Georgia, "Times New Roman", serif;
    font-size: {title_pt}pt;
    line-height: 1.15;
    color: #241C16;
    font-weight: 700;
  }}
  .meta {{
    margin-top: 0.04in;
    font-size: 6.8pt;
    color: #6B5B4D;
    line-height: 1.25;
  }}
  .thumb-wrap {{
    width: 0.76in;
    height: 0.76in;
    flex-shrink: 0;
    border-radius: 7px;
    overflow: hidden;
    border: 1px solid #DFD3C3;
    background: #FBF7F0;
  }}
  .thumb-wrap img {{
    width: 100%;
    height: 100%;
    object-fit: contain;
    display: block;
  }}
  .section-label {{
    margin-top: 0.10in;
    margin-bottom: 0.06in;
    font-size: 6.8pt;
    letter-spacing: 0.12em;
    text-transform: uppercase;
    color: #9A6B3F;
    font-weight: 700;
  }}
  .ingredients {{
    flex: 1;
    overflow: hidden;
    {cols_css}
  }}
  .ing-group {{
    break-inside: avoid;
    margin-bottom: 0.10in;
  }}
  .ing-heading {{
    font-family: Georgia, "Times New Roman", serif;
    font-size: {heading_pt}pt;
    font-weight: 700;
    color: #5E4027;
    margin-bottom: 0.04in;
    border-bottom: 0.5px solid #E8DEC8;
    padding-bottom: 0.02in;
  }}
  .ing-list {{
    list-style: none;
    font-size: {font_pt}pt;
    line-height: {line_h};
  }}
  .ing-list li {{
    position: relative;
    padding-left: 0.14in;
    margin-bottom: 0.025in;
  }}
  .ing-list li::before {{
    content: "";
    position: absolute;
    left: 0.01in;
    top: 0.36em;
    width: 0.065in;
    height: 0.065in;
    border: 0.8px solid #A47B52;
    border-radius: 1.5px;
  }}
  .ing-list li.sub-item {{
    padding-left: 0.24in;
    color: #5B4E43;
    font-size: 92%;
  }}
  .ing-list li.sub-item::before {{
    left: 0.12in;
    border-radius: 50%;
    width: 0.04in;
    height: 0.04in;
    top: 0.45em;
    background: #A47B52;
    border: none;
  }}
  .ing-name {{
    font-weight: 600;
    color: #2C241E;
  }}
  .ing-qty {{
    color: #5A4D41;
  }}
  .qr-inline {{
    break-inside: avoid;
    margin-top: 0.10in;
    padding-top: 0.08in;
    border-top: 0.8px solid #E2D6C5;
    display: flex;
    flex-direction: column;
    align-items: center;
    text-align: center;
    gap: 0.05in;
  }}
  .qr-label {{
    font-family: Georgia, "Times New Roman", serif;
    font-size: 7.2pt;
    font-weight: 700;
    color: #5E4027;
  }}
  .qr-box {{
    width: 0.84in;
    height: 0.84in;
    padding: 0.035in;
    background: #FFFFFF;
    border: 1px solid #DFD3C3;
    border-radius: 5px;
  }}
  .qr-box svg {{
    width: 100%;
    height: 100%;
    display: block;
  }}
</style>
</head>
<body>
  <div class="card">
    <div class="header">
      <div class="header-text">
        <div class="eyebrow">Yolofoodblob Ingredients Card</div>
        <h1>{html.escape(title)}</h1>
        {meta_html}
      </div>
      {thumb_html}
    </div>
    <div class="section-label">Ingredients</div>
    <div class="ingredients">
      {"".join(sec_blocks)}
      <div class="qr-inline">
        <div class="qr-label">Scan for Full Recipe &amp; Steps</div>
        <div class="qr-box">{qr_svg}</div>
      </div>
    </div>
  </div>
  <script>
    (function fitIngredients() {{
      const box = document.querySelector('.ingredients');
      const lists = document.querySelectorAll('.ing-list');
      const headings = document.querySelectorAll('.ing-heading');
      const groups = document.querySelectorAll('.ing-group');
      if (!box || !lists.length) return;
      let fontPt = {font_pt};
      let headPt = {heading_pt};
      let lineH = {line_h};
      let guard = 0;
      while ((box.scrollWidth > box.clientWidth + 1 || box.scrollHeight > box.clientHeight + 1) && guard < 24) {{
        guard++;
        fontPt = Math.max(5.5, fontPt - 0.35);
        headPt = Math.max(5.8, headPt - 0.30);
        lineH = Math.max(1.08, lineH - 0.025);
        lists.forEach(el => {{
          el.style.fontSize = fontPt + 'pt';
          el.style.lineHeight = String(lineH);
        }});
        headings.forEach(el => {{
          el.style.fontSize = headPt + 'pt';
        }});
        groups.forEach(el => {{
          el.style.marginBottom = Math.max(0.04, 0.09 - guard * 0.005) + 'in';
        }});
      }}
    }})();
  </script>
</body>
</html>
"""


def find_chrome() -> str:
    for candidate in CHROME_CANDIDATES:
        if os.path.isabs(candidate) and os.path.exists(candidate):
            return candidate
        # Check PATH
        res = subprocess.run(["which", candidate], capture_output=True, text=True)
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip()
    raise RuntimeError(
        "Google Chrome/Chromium not found. Install Chrome or pass a Chromium binary."
    )


def render_pdf_and_jpeg(
    html_content: str, output_pdf: Path, output_jpg: Optional[Path] = None
) -> None:
    chrome = find_chrome()
    output_pdf.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmpdir:
        html_file = Path(tmpdir) / "card.html"
        html_file.write_text(html_content, encoding="utf-8")
        file_url = f"file://{html_file.resolve()}"

        # 1. Render 5x7 in PDF
        cmd_pdf = [
            chrome,
            "--headless=new",
            "--disable-gpu",
            "--no-pdf-header-footer",
            f"--print-to-pdf={output_pdf.resolve()}",
            file_url,
        ]
        res = subprocess.run(cmd_pdf, capture_output=True, text=True)
        if res.returncode != 0 or not output_pdf.exists():
            raise RuntimeError(
                f"Chrome PDF rendering failed (rc={res.returncode}): {res.stderr}"
            )

        # 2. Render high-res 4x6 JPEG (384x576 CSS px @ 3x = 1152x1728 px, ~288 DPI)
        if output_jpg is not None:
            output_jpg.parent.mkdir(parents=True, exist_ok=True)
            tmp_png = Path(tmpdir) / "card.png"
            cmd_png = [
                chrome,
                "--headless=new",
                "--disable-gpu",
                "--hide-scrollbars",
                "--window-size=384,576",
                "--force-device-scale-factor=3",
                f"--screenshot={tmp_png.resolve()}",
                file_url,
            ]
            res_png = subprocess.run(cmd_png, capture_output=True, text=True)
            if res_png.returncode != 0 or not tmp_png.exists():
                raise RuntimeError(
                    f"Chrome screenshot rendering failed (rc={res_png.returncode}): {res_png.stderr}"
                )
            res_jpg = subprocess.run(
                [
                    "sips",
                    "-s",
                    "format",
                    "jpeg",
                    "-s",
                    "formatOptions",
                    "92",
                    str(tmp_png),
                    "--out",
                    str(output_jpg.resolve()),
                ],
                capture_output=True,
                text=True,
            )
            if res_jpg.returncode != 0 or not output_jpg.exists():
                raise RuntimeError(
                    f"JPEG conversion failed (rc={res_jpg.returncode}): {res_jpg.stderr}"
                )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate a 4x6 printable ingredients-only PDF & JPEG recipe card with QR code."
    )
    parser.add_argument("--md", required=True, help="Path to the recipe Markdown file.")
    parser.add_argument(
        "--output",
        help="Output PDF path (default: same folder as markdown, <Recipe_Name>_4x6.pdf).",
    )
    parser.add_argument(
        "--jpg-output",
        help="Output JPEG path (default: same path as PDF with .jpg extension).",
    )
    parser.add_argument(
        "--no-jpg",
        action="store_true",
        help="Skip generating the 4x6 JPEG version.",
    )
    parser.add_argument(
        "--url",
        help="Full blog recipe URL for QR code (auto-derived from repo path if omitted).",
    )
    parser.add_argument(
        "--image",
        help="Optional path to dish illustration image (auto-detected from markdown if omitted).",
    )
    parser.add_argument(
        "--no-image",
        action="store_true",
        help="Omit dish thumbnail even if the markdown embeds an image.",
    )
    parser.add_argument(
        "--repo-root",
        default="/Users/yolandatiao/1_Repos/YoloCookBlob",
        help="Root directory of the YoloCookBlob repository.",
    )
    args = parser.parse_args()

    md_path = Path(args.md).resolve()
    repo_root = Path(args.repo_root).resolve()
    if not md_path.exists():
        print(f"Error: Markdown file not found: {md_path}", file=sys.stderr)
        return 1

    parsed = parse_recipe_markdown(md_path)
    if not parsed["sections"]:
        print(
            f"Warning: No ingredients found under '## ... Ingredients' in {md_path}",
            file=sys.stderr,
        )

    url = args.url or derive_blog_url(md_path, repo_root)
    if args.no_image:
        img_path = None
    elif args.image:
        img_path = Path(args.image).resolve()
    else:
        img_path = parsed["image_path"]

    if args.output:
        output_pdf = Path(args.output).resolve()
    else:
        output_pdf = md_path.parent / f"{md_path.stem}_4x6.pdf"

    if args.no_jpg:
        output_jpg = None
    elif args.jpg_output:
        output_jpg = Path(args.jpg_output).resolve()
    else:
        output_jpg = output_pdf.with_suffix(".jpg")

    html_content = build_card_html(
        title=parsed["title"],
        meta=parsed["meta"],
        sections=parsed["sections"],
        url=url,
        image_path=img_path,
    )
    render_pdf_and_jpeg(html_content, output_pdf, output_jpg)
    print(f"Generated 4x6 recipe card PDF: {output_pdf}")
    if output_jpg is not None:
        print(f"Generated 4x6 recipe card JPEG: {output_jpg}")
    print(f"QR code URL: {url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
