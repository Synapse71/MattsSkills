#!/usr/bin/env python3
"""
素材库注册表 + 开关 + 检索/下载。

配置文件：$GAME_ASSETS_CONFIG 或 ~/.config/game-assets/libraries.json

命令：
  assets.py list [--json]
  assets.py enable  <name> [...]
  assets.py disable <name> [...]
  assets.py add <name> --kind local --path DIR [--label L] [--license CC0]
  assets.py add <name> --kind http  --index-url URL [--label L] [--license CC0]
  assets.py remove <name>
  assets.py search <query> [--lib NAME]... [--type models|textures] [--limit N] [--json]
  assets.py fetch <lib> <id> --out DIR [--res 1k] [--json]

约定：**只有 enabled 的库参与检索**；对 disabled 的库显式检索会报错退出。
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import urllib.error
import urllib.parse
import urllib.request

CONFIG_PATH = os.environ.get("GAME_ASSETS_CONFIG") or os.path.expanduser(
    "~/.config/game-assets/libraries.json")

UA = {"User-Agent": "game-asset-libraries/1.0"}

DEFAULT_LIBRARIES = {
    "polyhaven": {
        "kind": "polyhaven", "label": "Poly Haven", "enabled": True,
        "license": "CC0", "types": ["models", "textures", "hdris"],
        "note": "公开 API，无需 key",
    },
    "ambientcg": {
        "kind": "ambientcg", "label": "ambientCG", "enabled": True,
        "license": "CC0", "types": ["textures"],
        "note": "公开 API，无需 key",
    },
    "polypizza": {
        "kind": "polypizza", "label": "Poly Pizza", "enabled": False,
        "license": "CC0/CC-BY", "types": ["models"],
        "requires": "POLYPIZZA_API_KEY",
        "note": "需要 API key；CC-BY 要署名",
    },
    "sketchfab": {
        "kind": "sketchfab", "label": "Sketchfab", "enabled": False,
        "license": "varies", "types": ["models"],
        "requires": "oauth",
        "note": "授权逐件不同，需 OAuth",
    },
}


# ---------------------------------------------------------------- 配置
def load_config():
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH) as f:
            cfg = json.load(f)
    else:
        cfg = {"version": 1, "libraries": {}}
    cfg.setdefault("version", 1)
    cfg.setdefault("libraries", {})
    changed = False
    for name, spec in DEFAULT_LIBRARIES.items():
        if name not in cfg["libraries"]:
            cfg["libraries"][name] = dict(spec)
            changed = True
    if changed:
        save_config(cfg)
    return cfg


def save_config(cfg):
    os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
    tmp = CONFIG_PATH + ".tmp"
    with open(tmp, "w") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    os.replace(tmp, CONFIG_PATH)


def get_lib(cfg, name, need_enabled=True):
    lib = cfg["libraries"].get(name)
    if not lib:
        sys.exit(f"未知素材库: {name}（用 list 查看已挂载的）")
    if need_enabled and not lib.get("enabled"):
        sys.exit(f"素材库 {name} 是关闭状态。先 `assets.py enable {name}`，"
                 f"或改用已启用的库（`assets.py list`）")
    return lib



def match_score(hay, query):
    """相关度 = 命中的查询词数（按整词，容忍简单复数）；0 表示不相关。
    单词命中即可召回（'loot chest' 也能找到只有 chest 标签的资产），多词命中排前面。"""
    import re
    toks = re.findall(r"[a-z0-9]+", (query or "").lower())
    if not toks:
        return 1
    words = set(re.findall(r"[a-z0-9]+", hay))

    def has(t):
        return t in words or (t + "s") in words or (t + "es") in words

    return sum(1 for t in toks if has(t))



def _api_key(lib):
    """按顺序找 key：环境变量 → ~/.claude/settings*.json 的 env → 库条目里的 api_key。
    这样在 Claude Code 里配好的 key，命令行直接跑也能用上。"""
    name = lib.get("requires") or "POLYPIZZA_API_KEY"
    v = os.environ.get(name)
    if v:
        return v
    for path in ("~/.claude/settings.json", "~/.claude/settings.local.json"):
        try:
            with open(os.path.expanduser(path)) as f:
                v = (json.load(f).get("env") or {}).get(name)
            if v:
                return v
        except Exception:
            pass
    return lib.get("api_key")


def pick(d, *names, default=None):
    """按多个候选名取值，大小写不敏感（Poly Pizza 的字段是首字母大写的）。"""
    if not isinstance(d, dict):
        return default
    for n in names:
        if n in d and d[n] is not None:
            return d[n]
    low = {str(k).lower(): v for k, v in d.items()}
    for n in names:
        v = low.get(n.lower())
        if v is not None:
            return v
    return default


POLYPIZZA_LICENCES = {0: "CC-BY", 1: "CC0"}

# 面数预算：soft 只做标注，hard 才真过滤。默认 hard=None（不静默丢结果），
# 软阈值 20k 来自 SKILL.md 的道具预算；场景可用 --max-tris 150000。
BUILTIN_DEFAULTS = {"soft_tris": 20000, "hard_tris": None}


def config_defaults(cfg):
    d = dict(BUILTIN_DEFAULTS)
    d.update(cfg.get("defaults") or {})
    return d


def _polypizza_record(rec):
    """把 Poly Pizza 的原始记录（ID / Title / Creator / Licence / Tri Count …）
    转成统一的搜索结果；顺带产出 CC-BY 必需的署名文本。"""
    rid = pick(rec, "ID", "id")
    title = pick(rec, "Title", "name") or ""
    creator = pick(rec, "Creator", "creator") or {}
    who = creator.get("Username") or creator.get("username") if isinstance(creator, dict) else creator
    lic = pick(rec, "Licence", "License", "license")
    licence = POLYPIZZA_LICENCES.get(lic, str(lic) if lic is not None else "CC0/CC-BY")
    return {
        "library": "polypizza",
        "id": str(rid) if rid is not None else "",
        "name": title,
        "tags": (pick(rec, "Tags", "tags") or [])[:6],
        "size_m": None,
        "tris": pick(rec, "Tri Count", "TriCount", "triCount", "tris"),
        "license": licence,
        "attribution": (pick(rec, "Attribution", "attribution")
                        or (title + (f" by {who}" if who else ""))),
        "url": f"https://poly.pizza/m/{rid}",
        "download": pick(rec, "Download", "download"),
    }

# ---------------------------------------------------------------- HTTP
def _ssl_ctx():
    """macOS 的 python.org 版常常没有 CA 证书，逐级找可用的。"""
    import ssl
    cands = [os.environ.get("SSL_CERT_FILE")]
    try:
        import certifi
        cands.append(certifi.where())
    except Exception:
        pass
    cands += ["/etc/ssl/cert.pem", "/opt/homebrew/etc/openssl@3/cert.pem",
              "/usr/local/etc/openssl@3/cert.pem"]
    for c in cands:
        if c and os.path.exists(c):
            return ssl.create_default_context(cafile=c)
    return ssl.create_default_context()


SSL_CTX = None


def http_get(url, headers=None, timeout=30):
    global SSL_CTX
    if SSL_CTX is None:
        SSL_CTX = _ssl_ctx()
    req = urllib.request.Request(url, headers={**UA, **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=SSL_CTX) as r:
            return r.read()
    except urllib.error.URLError as e:
        if "CERTIFICATE_VERIFY_FAILED" in str(e):
            sys.exit(f"TLS 证书校验失败（{url}）。设 SSL_CERT_FILE 指向 ca 包，"
                     f"或安装 certifi：uv pip install certifi")
        raise


def http_json(url, headers=None, timeout=30):
    return json.loads(http_get(url, headers, timeout))


def download(url, dest_dir, filename=None, headers=None):
    os.makedirs(dest_dir, exist_ok=True)
    name = filename or os.path.basename(urllib.parse.urlparse(url).path) or "asset.bin"
    path = os.path.join(dest_dir, name)
    data = http_get(url, headers, timeout=180)
    with open(path, "wb") as f:
        f.write(data)
    return path


# ---------------------------------------------------------------- 各源：搜索
def search_polyhaven(lib, query, asset_type, limit):
    t = "models" if asset_type in (None, "models") else asset_type
    data = http_json(f"https://api.polyhaven.com/assets?t={t}")
    out = []
    for aid, meta in data.items():
        hay = " ".join([aid, meta.get("name", ""),
                        " ".join(meta.get("tags", []) or [])]).lower()
        sc = match_score(hay, query)
        if not sc:
            continue
        dims = meta.get("dimensions")
        size_m = round(max(dims) / 1000.0, 3) if isinstance(dims, list) and dims else None
        out.append({
            "library": "polyhaven", "id": aid,
            "name": meta.get("name") or aid,
            "tags": (meta.get("tags") or [])[:6],
            "size_m": size_m, "license": "CC0", "_score": sc,
            "tris": meta.get("polycount"),          # Poly Haven 发布的 polycount（原始面数）
            "_dl": int(meta.get("download_count", 0)),
            "url": f"https://polyhaven.com/a/{aid}",
        })
    out.sort(key=lambda x: (-x["_score"], -x["_dl"]))
    return out[:limit]


def search_ambientcg(lib, query, asset_type, limit):
    url = ("https://ambientcg.com/api/v2/full_json?type=Material"
           f"&q={urllib.parse.quote(query or '')}&limit={limit}&include=previewData")
    data = http_json(url)
    out = []
    for a in data.get("foundAssets", []):
        out.append({
            "library": "ambientcg", "id": a.get("assetId"),
            "name": a.get("displayName") or a.get("assetId"),
            "tags": (a.get("tags") or [])[:6], "size_m": None, "license": "CC0",
            "url": f"https://ambientcg.com/a/{a.get('assetId')}",
        })
    return out[:limit]


def search_polypizza(lib, query, asset_type, limit):
    key = _api_key(lib)
    if not key:
        sys.exit("polypizza 需要 API key：export POLYPIZZA_API_KEY=... "
                 "（或写进 ~/.claude/settings.json 的 env）；"
                 "也可改用 blender-mcp 的 search_assets，或人工下载")
    # 注意：poly.pizza 的查询参数是首字母大写的，小写会被 200 静默忽略
    url = (f"https://api.poly.pizza/v1.1/search/{urllib.parse.quote(query)}"
           f"?Limit={int(limit)}")
    data = http_json(url, {"x-auth-token": key})
    out = [_polypizza_record(a) for a in (pick(data, "results", "models") or [])
           if isinstance(a, dict)]
    return out[:limit]


def fetch_polypizza(lib, asset_id, out_dir, res=None):
    key = _api_key(lib)
    if not key:
        sys.exit("polypizza 需要 API key：export POLYPIZZA_API_KEY=... "
                 "（或写进 ~/.claude/settings.json 的 env）")
    rec = http_json(f"https://api.poly.pizza/v1.1/model/{urllib.parse.quote(str(asset_id))}",
                    {"x-auth-token": key})
    url = pick(rec, "Download", "download")
    if not url:
        sys.exit(f"polypizza {asset_id} 没有可下载的 GLB")
    # CDN 是独立域名，不带 API key
    return download(url, out_dir, f"{asset_id}.glb")


def search_sketchfab(lib, query, asset_type, limit):
    sys.exit("sketchfab 需要 OAuth，本 CLI 不代登。用 blender-mcp 的 search_assets(source=sketchfab)")


# ---------------------------------------------------------------- 自定义库
def read_local_index(path):
    idx = os.path.join(path, "index.json")
    if os.path.exists(idx):
        with open(idx) as f:
            data = json.load(f)
        assets = data.get("assets", data if isinstance(data, list) else [])
        for a in assets:
            a.setdefault("file", a.get("id"))
        return assets
    assets = []
    for root, _, files in os.walk(path):
        for fn in files:
            if os.path.splitext(fn)[1].lower() not in (".glb", ".gltf", ".fbx", ".obj", ".blend"):
                continue
            rel = os.path.relpath(os.path.join(root, fn), path)
            stem = os.path.splitext(fn)[0]
            assets.append({
                "id": rel, "name": stem, "file": rel,
                "tags": stem.replace("_", " ").replace("-", " ").split(),
            })
    return assets


def search_local(lib, query, asset_type, limit):
    assets = read_local_index(lib["path"])
    out = []
    for a in assets:
        hay = " ".join([str(a.get("id", "")), a.get("name", ""),
                        " ".join(a.get("tags") or [])]).lower()
        sc = match_score(hay, query)
        if not sc:
            continue
        out.append({
            "library": lib["_name"], "id": a.get("id"), "name": a.get("name") or a.get("id"),
            "tags": (a.get("tags") or [])[:6], "size_m": a.get("size_m"), "_score": sc,
            "tris": a.get("tris") or a.get("tri_count"),
            "license": a.get("license") or lib.get("license") or "unknown",
            "url": os.path.join(lib["path"], a.get("file") or a.get("id")),
        })
    return out[:limit]


def search_http(lib, query, asset_type, limit):
    data = http_json(lib["index_url"])
    assets = data.get("assets", data if isinstance(data, list) else [])
    q = (query or "").lower()
    base = lib["index_url"].rsplit("/", 1)[0] + "/"
    out = []
    for a in assets:
        hay = " ".join([str(a.get("id", "")), a.get("name", ""),
                        " ".join(a.get("tags") or [])]).lower()
        sc = match_score(hay, query)
        if not sc:
            continue
        url = a.get("url") or a.get("file") or ""
        if url and not url.startswith("http"):
            url = urllib.parse.urljoin(base, url)
        out.append({
            "library": lib["_name"], "id": a.get("id"), "name": a.get("name") or a.get("id"),
            "tags": (a.get("tags") or [])[:6], "size_m": a.get("size_m"), "_score": sc,
            "tris": a.get("tris") or a.get("tri_count"),
            "license": a.get("license") or lib.get("license") or "unknown", "url": url,
        })
    return out[:limit]


# ---------------------------------------------------------------- 各源：取回
def fetch_polyhaven(lib, asset_id, out_dir, res="1k"):
    files = http_json(f"https://api.polyhaven.com/files/{asset_id}")
    gl = (files.get("gltf") or {}).get(res) or {}
    url = (gl.get("gltf") or {}).get("url")
    if not url:
        sys.exit(f"polyhaven {asset_id} 没有 {res} 的 gltf")
    target = os.path.join(out_dir, asset_id)
    os.makedirs(target, exist_ok=True)
    gltf_path = download(url, target)
    doc = json.load(open(gltf_path))
    base = url.rsplit("/", 1)[0] + "/"

    # 贴图放在另一条路径下（/Models/jpg/1k/...），按文件名建立索引
    by_name = {}

    def walk(node):
        if isinstance(node, dict):
            u = node.get("url")
            if isinstance(u, str):
                by_name[os.path.basename(u).lower()] = u
            else:
                for v in node.values():
                    walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(files)

    for b in doc.get("buffers", []):
        uri = b.get("uri")
        if uri and not uri.startswith("data:"):
            download(urllib.parse.urljoin(base, uri),
                     os.path.join(target, os.path.dirname(uri)))
    missing = []
    for im in doc.get("images", []):
        uri = im.get("uri")
        if not uri or uri.startswith("data:"):
            continue
        src = by_name.get(os.path.basename(uri).lower()) or urllib.parse.urljoin(base, uri)
        try:
            download(src, os.path.join(target, os.path.dirname(uri)))
        except urllib.error.HTTPError as e:
            missing.append(f"{uri} ({e.code})")
    if missing:
        print("WARN 缺贴图: " + ", ".join(missing), file=sys.stderr)
    return gltf_path


def fetch_ambientcg(lib, asset_id, out_dir, res="1k"):
    zip_url = f"https://ambientcg.com/get?file={asset_id}_1K-JPG.zip"
    return download(zip_url, out_dir, f"{asset_id}.zip")


def fetch_simple(lib, asset_id, out_dir):
    """local / http：返回本地路径（local 直接给源文件，http 下载）"""
    results = search_impl(lib, "", None, 10000)
    hit = next((r for r in results if str(r["id"]) == str(asset_id)), None)
    if not hit:
        sys.exit(f"{lib['_name']} 里找不到 id={asset_id}")
    url = hit["url"]
    if lib["kind"] == "local":
        return url
    return download(url, out_dir)


def search_impl(lib, query, asset_type, limit):
    k = lib["kind"]
    if k == "polyhaven":
        return search_polyhaven(lib, query, asset_type, limit)
    if k == "ambientcg":
        return search_ambientcg(lib, query, asset_type, limit)
    if k == "polypizza":
        return search_polypizza(lib, query, asset_type, limit)
    if k == "sketchfab":
        return search_sketchfab(lib, query, asset_type, limit)
    if k == "local":
        return search_local(lib, query, asset_type, limit)
    if k == "http":
        return search_http(lib, query, asset_type, limit)
    sys.exit(f"{lib['_name']}: 不支持的 kind={k}")


# ---------------------------------------------------------------- 命令
def cmd_list(cfg, args):
    libs = cfg["libraries"]
    if args.json:
        print(json.dumps(libs, ensure_ascii=False, indent=2))
        return
    print(f"config: {CONFIG_PATH}\n")
    print(f"{'LIBRARY':<12} {'STATE':<9} {'KIND':<11} {'LICENSE':<10} NOTE")
    for name, lib in libs.items():
        state = "on" if lib.get("enabled") else "off"
        extra = lib.get("note") or ""
        if lib.get("kind") in ("local",) and lib.get("path"):
            extra = f"path={lib['path']}"
        if lib.get("kind") == "http" and lib.get("index_url"):
            extra = f"index={lib['index_url']}"
        req = lib.get("requires")
        if req and not os.environ.get(req, "" if req != "oauth" else "x"):
            extra = f"{extra} (needs {req})".strip()
        print(f"{name:<12} {state:<9} {lib.get('kind',''):<11} "
              f"{lib.get('license',''):<10} {extra}")
    on = [n for n, l in libs.items() if l.get("enabled")]
    print(f"\nenabled: {', '.join(on) if on else '(none)'}")


def _set_state(cfg, names, state):
    for n in names:
        if n not in cfg["libraries"]:
            sys.exit(f"未知素材库: {n}")
        cfg["libraries"][n]["enabled"] = state
    save_config(cfg)
    print(f"{'enabled' if state else 'disabled'}: {', '.join(names)}")


def cmd_add(cfg, args):
    if args.name in cfg["libraries"]:
        sys.exit(f"{args.name} 已存在；先 remove 或用 enable/disable 调整")
    if args.kind == "local":
        if not args.path or not os.path.isdir(os.path.expanduser(args.path)):
            sys.exit("--kind local 需要 --path 指向已存在的目录")
        cfg["libraries"][args.name] = {
            "kind": "local", "label": args.label or args.name, "enabled": True,
            "license": args.license or "unknown",
            "path": os.path.abspath(os.path.expanduser(args.path)),
        }
    elif args.kind == "http":
        if not args.index_url:
            sys.exit("--kind http 需要 --index-url")
        cfg["libraries"][args.name] = {
            "kind": "http", "label": args.label or args.name, "enabled": True,
            "license": args.license or "unknown", "index_url": args.index_url,
        }
    else:
        sys.exit("--kind 只支持 local 或 http（内置源已预挂载）")
    save_config(cfg)
    print(f"mounted {args.name} ({args.kind}) -> enabled")


def cmd_remove(cfg, args):
    if args.name not in cfg["libraries"]:
        sys.exit(f"未知素材库: {args.name}")
    del cfg["libraries"][args.name]
    save_config(cfg)
    print(f"removed {args.name}")


def cmd_search(cfg, args):
    names = args.lib or [n for n, l in cfg["libraries"].items() if l.get("enabled")]
    results = []
    for n in names:
        lib = dict(get_lib(cfg, n, need_enabled=True))
        lib["_name"] = n
        if not lib.get("enabled") and args.lib:
            continue
        try:
            results.extend(search_impl(lib, args.query, args.type, args.limit))
        except SystemExit as e:
            print(f"[{n}] {e}", file=sys.stderr)
        except Exception as e:
            print(f"[{n}] 检索失败: {e}", file=sys.stderr)
    d = config_defaults(cfg)
    hard = args.max_tris if args.max_tris is not None else d.get("hard_tris")
    soft = args.max_tris if args.max_tris is not None else d.get("soft_tris")
    if hard:
        results = [r for r in results if not r.get("tris") or int(r["tris"]) <= int(hard)]
    for r in results:
        r["over_budget"] = bool(soft and r.get("tris") and int(r["tris"]) > int(soft))

    results.sort(key=lambda r: -r.get("_score", 1))
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return
    if not results:
        print("no results")
        return
    print(f"{'LIB':<11} {'ID':<26} {'NAME':<26} {'SIZE':<7} {'TRIS':<7} LICENSE")
    over = 0
    for r in results:
        size = f"{r['size_m']}m" if r.get("size_m") else "-"
        tris = str(r.get("tris")) if r.get("tris") else "-"
        if r.get("over_budget"):
            tris += "!"
            over += 1
        print(f"{r['library']:<11} {str(r['id'])[:25]:<26} {str(r['name'])[:25]:<26} "
              f"{size:<7} {tris:<7} {r.get('license','')}")
    if over:
        print(f"\n! = 超过面数软预算 {soft} tris（{over} 条，未过滤；"
              f"用 --max-tris N 硬过滤）")


def cmd_fetch(cfg, args):
    lib = dict(get_lib(cfg, args.lib, need_enabled=True))
    lib["_name"] = args.lib
    out = os.path.abspath(os.path.expanduser(args.out))
    os.makedirs(out, exist_ok=True)
    k = lib["kind"]
    try:
        path = _fetch_by_kind(lib, args.id, out, args.res)
    except SystemExit:
        raise
    except Exception as e:
        sys.exit(f"{args.lib}: 取回失败: {e}")
    if args.json:
        print(json.dumps({"library": args.lib, "id": args.id, "path": path},
                         ensure_ascii=False))
    else:
        print(path)


def _fetch_by_kind(lib, asset_id, out, res):
    k = lib["kind"]
    if k == "polyhaven":
        return fetch_polyhaven(lib, asset_id, out, res)
    if k == "ambientcg":
        return fetch_ambientcg(lib, asset_id, out, res)
    if k == "polypizza":
        return fetch_polypizza(lib, asset_id, out)
    if k in ("local", "http"):
        return fetch_simple(lib, asset_id, out)
    sys.exit(f"{lib['_name']}: 该源不支持 fetch，用 MCP 或手动下载")


def main():
    ap = argparse.ArgumentParser(prog="assets.py")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("list"); p.add_argument("--json", action="store_true")
    p = sub.add_parser("enable"); p.add_argument("names", nargs="+")
    p = sub.add_parser("disable"); p.add_argument("names", nargs="+")
    p = sub.add_parser("remove"); p.add_argument("name")
    p = sub.add_parser("add")
    p.add_argument("name")
    p.add_argument("--kind", required=True, choices=["local", "http"])
    p.add_argument("--path"); p.add_argument("--index-url")
    p.add_argument("--label"); p.add_argument("--license")

    p = sub.add_parser("search")
    p.add_argument("query", nargs="?", default="")
    p.add_argument("--lib", action="append")
    p.add_argument("--type", choices=["models", "textures", "hdris"])
    p.add_argument("--limit", type=int, default=10)
    p.add_argument("--max-tris", type=int, default=None,
                   help="硬过滤：丢弃超过该三角面数的结果（不设则只在表格里标 !）")
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("fetch")
    p.add_argument("lib"); p.add_argument("id")
    p.add_argument("--out", default="./assets")
    p.add_argument("--res", default="1k")
    p.add_argument("--json", action="store_true")

    args = ap.parse_args()
    cfg = load_config()

    if args.cmd == "list":
        cmd_list(cfg, args)
    elif args.cmd == "enable":
        _set_state(cfg, args.names, True)
    elif args.cmd == "disable":
        _set_state(cfg, args.names, False)
    elif args.cmd == "add":
        cmd_add(cfg, args)
    elif args.cmd == "remove":
        cmd_remove(cfg, args)
    elif args.cmd == "search":
        cmd_search(cfg, args)
    elif args.cmd == "fetch":
        cmd_fetch(cfg, args)


if __name__ == "__main__":
    main()
