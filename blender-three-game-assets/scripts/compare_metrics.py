#!/usr/bin/env python3
"""
无视觉时也能用的“像不像”指标（给 GPT / DeepSeek 之类只能读文字的宿主兜底）。

  python3 scripts/compare_metrics.py --ref concept.png --render renders/front.png [--json]

算的是可比较的数字，用于**同一任务的多轮之间**判断有没有变好：
  bbox 长宽比、主体覆盖率、主体填充率、主色集合距离。
不是跨图绝对评分，更不是审美判断——有视觉能力时必须还是看图。

退出码：0 通过全部软阈值；2 有指标超阈值。
"""
from __future__ import annotations

import argparse
import json
import sys

try:
    from PIL import Image
except ImportError:
    print("需要 Pillow：uv run --with pillow python scripts/compare_metrics.py ...", file=sys.stderr)
    sys.exit(3)

BG_TOL = 30          # 与背景色的欧氏距离阈值
TOP_COLORS = 6


def load(path, max_side=512):
    im = Image.open(path).convert("RGB")
    w, h = im.size
    s = max(w, h) / max_side
    if s > 1:
        im = im.resize((int(w / s), int(h / s)), Image.LANCZOS)
    return im


def border_bg(im):
    px = im.load()
    w, h = im.size
    pts = [(x, 0) for x in range(0, w, max(1, w // 40))]
    pts += [(x, h - 1) for x in range(0, w, max(1, w // 40))]
    pts += [(0, y) for y in range(0, h, max(1, h // 40))]
    pts += [(w - 1, y) for y in range(0, h, max(1, h // 40))]
    cols = [px[x, y] for x, y in pts]
    cols.sort(key=lambda c: c[0] + c[1] + c[2])
    return cols[len(cols) // 2]


def mask_of(im, bg):
    px = im.load()
    w, h = im.size
    mask = [[False] * w for _ in range(h)]
    n = 0
    for y in range(h):
        for x in range(w):
            c = px[x, y]
            d = ((c[0] - bg[0]) ** 2 + (c[1] - bg[1]) ** 2 + (c[2] - bg[2]) ** 2) ** 0.5
            if d > BG_TOL:
                mask[y][x] = True
                n += 1
    return mask, n, w * h


def bbox(mask, w, h):
    xs, ys = [], []
    for y in range(h):
        row = mask[y]
        for x in range(w):
            if row[x]:
                xs.append(x)
                ys.append(y)
    if not xs:
        return None
    return (min(xs), min(ys), max(xs), max(ys))


def palette(im, mask, bg):
    px = im.load()
    w, h = im.size
    counts = {}
    for y in range(h):
        for x in range(w):
            if not mask[y][x]:
                continue
            c = px[x, y]
            key = (c[0] >> 4 << 4, c[1] >> 4 << 4, c[2] >> 4 << 4)
            counts[key] = counts.get(key, 0) + 1
    top = sorted(counts.items(), key=lambda kv: -kv[1])[:TOP_COLORS]
    total = sum(v for _, v in top) or 1
    return [(k, v / total) for k, v in top]


def palette_distance(pa, pb):
    """pa/pb: 颜色列表 [(r,g,b), ...]；返回每个参考色到最近渲染色的平均距离"""
    if not pa or not pb:
        return 999.0
    acc = 0.0
    for ca in pa:
        best = min(((ca[0] - cb[0]) ** 2 + (ca[1] - cb[1]) ** 2 + (ca[2] - cb[2]) ** 2) ** 0.5
                   for cb in pb)
        acc += best
    return acc / len(pa)


def analyse(path):
    im = load(path)
    bg = border_bg(im)
    mask, n, total = mask_of(im, bg)
    bb = bbox(mask, *im.size)
    w = h = 0
    if bb:
        w = bb[2] - bb[0] + 1
        h = bb[3] - bb[1] + 1
    return {
        "path": path,
        "size": list(im.size),
        "bg": list(bg),
        "coverage": round(n / total, 4),
        "bbox": bb,
        "aspect": round(w / h, 3) if h else 0,
        "fill": round(n / (w * h), 3) if w and h else 0,
        "palette": [[list(c), round(p, 3)] for c, p in palette(im, mask, bg)],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", required=True)
    ap.add_argument("--render", required=True)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--aspect-tol", type=float, default=0.15)
    args = ap.parse_args()

    a = analyse(args.ref)
    b = analyse(args.render)

    aspect_err = abs(a["aspect"] - b["aspect"]) / max(a["aspect"], 1e-6)
    pal_d = palette_distance([tuple(c) for c, _ in a["palette"]],
                             [tuple(c) for c, _ in b["palette"]])
    cov_err = abs(a["coverage"] - b["coverage"])

    verdict = {
        "aspect_ratio": {"ref": a["aspect"], "render": b["aspect"],
                         "rel_error": round(aspect_err, 3),
                         "ok": aspect_err <= args.aspect_tol},
        "coverage": {"ref": a["coverage"], "render": b["coverage"],
                     "abs_diff": round(cov_err, 3), "ok": cov_err <= 0.08},
        "fill": {"ref": a["fill"], "render": b["fill"],
                 "abs_diff": round(abs(a["fill"] - b["fill"]), 3),
                 "ok": abs(a["fill"] - b["fill"]) <= 0.12},
        "palette": {"mean_min_distance": round(pal_d, 1), "ok": pal_d <= 70},
    }
    out = {"ref": a, "render": b, "verdict": verdict,
           "all_ok": all(v["ok"] for v in verdict.values())}
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        print(f"{'METRIC':<14} {'REF':<10} {'RENDER':<10} OK")
        print(f"{'aspect':<14} {a['aspect']:<10} {b['aspect']:<10} {verdict['aspect_ratio']['ok']}")
        print(f"{'coverage':<14} {a['coverage']:<10} {b['coverage']:<10} {verdict['coverage']['ok']}")
        print(f"{'fill':<14} {a['fill']:<10} {b['fill']:<10} {verdict['fill']['ok']}")
        print(f"{'palette-dist':<14} {'-':<10} {verdict['palette']['mean_min_distance']:<10} "
              f"{verdict['palette']['ok']}")
        print("\n注意：这些是形状/颜色统计，不是审美判断。能看图时必须看图。")
    return 0 if out["all_ok"] else 2


if __name__ == "__main__":
    sys.exit(main())
