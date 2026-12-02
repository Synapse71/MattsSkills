#!/usr/bin/env python3
"""
glb 体检：结构/材质/动画/包围盒/贴图，一次给出可判定的数字。

用法：
  python3 validate_glb.py models/chest.glb [--expect-height 0.7] [--max-tris 20000]

退出码非 0 表示有必须修的问题（硬错误）。
"""
import json
import struct
import sys
import argparse


def load_glb(path):
    b = open(path, "rb").read()
    if b[:4] != b"glTF":
        raise SystemExit(f"{path} 不是 GLB")
    off = 12
    clen, ctype = struct.unpack("<II", b[off:off + 8])
    off += 8
    return json.loads(b[off:off + clen])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--expect-height", type=float, default=None,
                    help="期望世界高度（米），偏差 >25%% 报错")
    ap.add_argument("--max-tris", type=int, default=50000)
    args = ap.parse_args()

    j = load_glb(args.path)
    acc = j["accessors"]
    errors, warns = [], []

    # 网格统计
    verts = tris = 0
    attrs = set()
    for m in j.get("meshes", []):
        for pr in m["primitives"]:
            a = pr["attributes"]
            attrs |= set(a)
            verts += acc[a["POSITION"]]["count"]
            if "indices" in pr:
                tris += acc[pr["indices"]]["count"] // 3
            else:
                tris += acc[a["POSITION"]]["count"] // 3

    # 包围盒（按 accessor min/max × node 变换的近似：轴对齐缩放+平移）
    lo = [1e9] * 3
    hi = [-1e9] * 3
    for n in j.get("nodes", []):
        if "mesh" not in n:
            continue
        s = n.get("scale") or [1, 1, 1]
        t = n.get("translation") or [0, 0, 0]
        for pr in j["meshes"][n["mesh"]]["primitives"]:
            a = acc[pr["attributes"]["POSITION"]]
            for i in range(3):
                v1 = a["min"][i] * s[i] + t[i]
                v2 = a["max"][i] * s[i] + t[i]
                lo[i] = min(lo[i], v1, v2)
                hi[i] = max(hi[i], v1, v2)
    size = [round(hi[i] - lo[i], 3) for i in range(3)]

    # 材质
    mats = j.get("materials", [])
    emissive = [m.get("name") for m in mats
                if any(v > 0 for v in (m.get("emissiveFactor") or [0, 0, 0]))]
    emissive_ext = [m.get("name") for m in mats
                    if "KHR_materials_emissive_strength" in (m.get("extensions") or {})]

    # 动画 / 蒙皮
    anims = j.get("animations", [])
    skins = j.get("skins", [])

    print(f"file        {args.path}")
    print(f"generator   {j['asset'].get('generator')}")
    print(f"meshes      {len(j.get('meshes', []))}   primitives {sum(len(m['primitives']) for m in j.get('meshes', []))}")
    print(f"geometry    {tris} tris, {verts} verts")
    print(f"bbox        {size[0]} x {size[1]} x {size[2]} m")
    print(f"materials   {len(mats)}  {[m.get('name') for m in mats][:8]}")
    print(f"attributes  {sorted(attrs)}")
    print(f"animations  {[(a.get('name'), len(a['channels'])) for a in anims] or 'none'}")
    print(f"skins       {[(s.get('name'), len(s['joints'])) for s in skins] or 'none'}")
    print(f"extensions  {j.get('extensionsUsed') or 'none'}")
    print(f"images      {len(j.get('images', []))}")

    # 判定
    if tris > args.max_tris:
        errors.append(f"三角面 {tris} 超过上限 {args.max_tris}")
    if "NORMAL" not in attrs:
        errors.append("缺 NORMAL（法线），three.js 会算出难看的光照")
    if "TEXCOORD_0" not in attrs and j.get("images"):
        warns.append("有贴图但没有 TEXCOORD_0，UV 可能丢了")
    if emissive and not emissive_ext and any(
            (m.get("extensions") or {}).get("KHR_materials_emissive_strength") for m in mats):
        warns.append("emissive 强度扩展不一致")
    if args.expect_height:
        h = size[1]
        if abs(h - args.expect_height) / args.expect_height > 0.25:
            errors.append(f"高度 {h}m 与期望 {args.expect_height}m 偏差 >25%")
    if size[1] > 100:
        warns.append(f"高度 {size[1]}m，单位可能是厘米而不是米")
    if len(mats) > 8:
        warns.append(f"{len(mats)} 个材质，draw call 会偏高，考虑合并")

    for w in warns:
        print("WARN  ", w)
    for e in errors:
        print("ERROR ", e)
    print("RESULT", "FAIL" if errors else "OK")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
