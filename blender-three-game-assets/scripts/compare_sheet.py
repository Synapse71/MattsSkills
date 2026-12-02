#!/usr/bin/env python3
"""
概念图 / 参考图 与 three.js 渲染 的对比板。

用法：
  python3 compare_sheet.py --ref concept.png --render renders/chest.png \
      --out renders/compare.png --title "loot chest v1"

产出：左参考、右渲染，底部一行验收清单（人工勾）。
"""
import argparse
import os
import sys

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    print("需要 Pillow：uv run --with pillow python compare_sheet.py ...", file=sys.stderr)
    sys.exit(3)

PAD = 28
HEADER = 46
FOOTER = 84
BG = (16, 19, 26)
FG = (208, 224, 240)
MUTED = (122, 143, 168)
ACCENT = (120, 200, 255)

CHECKLIST = [
    "silhouette / proportions match the reference",
    "no clipping through ground, no floating parts",
    "normals outward, no black facets",
    "materials & palette match, emissive reads",
    "scale: bbox height vs reference note",
]


def font(size):
    for p in ("/System/Library/Fonts/PingFang.ttc",
              "/System/Library/Fonts/Helvetica.ttc",
              "/System/Library/Fonts/Supplemental/Arial.ttf"):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def fit(img, w, h):
    r = min(w / img.width, h / img.height)
    return img.resize((max(1, int(img.width * r)), max(1, int(img.height * r))), Image.LANCZOS)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", required=True)
    ap.add_argument("--render", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--title", default="")
    ap.add_argument("--width", type=int, default=1800)
    args = ap.parse_args()

    ref = Image.open(args.ref).convert("RGB")
    ren = Image.open(args.render).convert("RGB")

    cell = (args.width - PAD * 3) // 2
    body_h = int(cell * 0.78)
    H = HEADER + body_h + FOOTER + PAD * 2

    board = Image.new("RGB", (args.width, H), BG)
    d = ImageDraw.Draw(board)

    f_title = font(24)
    f_lab = font(15)
    f_small = font(14)

    d.text((PAD, PAD - 4), args.title or "reference vs render", font=f_title, fill=FG)
    d.text((args.width - PAD - 210, PAD + 2), "ACCEPTANCE SHEET", font=f_small, fill=ACCENT)

    y = HEADER + PAD
    for i, (img, label) in enumerate(((ref, "REFERENCE / CONCEPT"), (ren, "THREE.JS RENDER"))):
        x = PAD + i * (cell + PAD)
        d.rectangle([x, y, x + cell, y + body_h], outline=(38, 46, 60), width=2)
        fitted = fit(img, cell - 8, body_h - 8)
        board.paste(fitted, (x + (cell - fitted.width) // 2, y + (body_h - fitted.height) // 2))
        d.text((x + 4, y + body_h + 8), label, font=f_lab, fill=MUTED)

    fy = y + body_h + 36
    d.line([PAD, fy, args.width - PAD, fy], fill=(38, 46, 60), width=1)
    d.text((PAD, fy + 12), "CHECK", font=f_small, fill=ACCENT)
    col_w = (args.width - PAD * 2) // 3
    for i, item in enumerate(CHECKLIST):
        cx = PAD + (i % 3) * col_w
        cy = fy + 34 + (i // 3) * 22
        d.text((cx, cy), f"[ ] {item}", font=f_small, fill=MUTED)

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    board.save(args.out)
    print("COMPARE_OK", args.out, board.size)


if __name__ == "__main__":
    main()
