#!/usr/bin/env python3
"""
环境体检：换一台机器/换一个 agent 宿主时，先跑这个。

  python3 scripts/doctor.py [--json]

检查：python / Pillow / Blender / Chrome / 配置 / 已启用库 / 网络 / MCP 注册。
退出码 0 = 可用；1 = 有硬缺口（缺 Blender 或 Chrome）。
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import urllib.request

CONFIG = os.environ.get("GAME_ASSETS_CONFIG") or os.path.expanduser(
    "~/.config/game-assets/libraries.json")

BLENDER_CANDIDATES = [
    "/Applications/Blender.app/Contents/MacOS/Blender",
    "/usr/bin/blender", "/usr/local/bin/blender", "/opt/homebrew/bin/blender",
]
CHROME_CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/usr/bin/google-chrome", "/usr/bin/chromium",
]


def first_exe(paths, fallback=""):
    for p in paths:
        if p and os.path.exists(p) and os.access(p, os.X_OK):
            return p
    if fallback:
        return shutil.which(fallback) or ""
    return ""


def check():
    r = {}

    r["python"] = {"value": f"{sys.version.split()[0]}  ({sys.executable})",
                   "ok": sys.version_info >= (3, 9)}

    try:
        from PIL import Image, ImageStat  # noqa: F401
        r["pillow"] = {"value": "installed", "ok": True}
    except Exception:
        r["pillow"] = {"value": "missing（截图自检/度量会降级）。"
                                "装：python3 -m pip install pillow，"
                                "或 uv run --with pillow python scripts/doctor.py",
                       "ok": False}

    b = first_exe(BLENDER_CANDIDATES, "blender")
    r["blender"] = {"value": b or "not found", "ok": bool(b)}
    if b:
        try:
            out = subprocess.run([b, "--version"], capture_output=True, text=True, timeout=20)
            r["blender"]["version"] = out.stdout.split("\n")[0].strip()
        except Exception as e:
            r["blender"]["version"] = f"error: {e}"

    c = first_exe(CHROME_CANDIDATES, "google-chrome")
    r["chrome"] = {"value": c or "not found", "ok": bool(c)}

    cfg_ok = os.path.exists(CONFIG)
    libs = {}
    if cfg_ok:
        try:
            with open(CONFIG) as f:
                libs = json.load(f).get("libraries", {})
        except Exception:
            cfg_ok = False
    enabled = [n for n, l in libs.items() if l.get("enabled")]
    r["config"] = {"value": CONFIG if cfg_ok else f"missing: {CONFIG}", "ok": cfg_ok}
    r["libraries"] = {"value": ", ".join(enabled) or "(none)", "ok": bool(enabled)}

    net = False
    try:
        import ssl
        cands = [os.environ.get("SSL_CERT_FILE"), "/etc/ssl/cert.pem",
                 "/opt/homebrew/etc/openssl@3/cert.pem"]
        try:
            import certifi
            cands.insert(1, certifi.where())
        except Exception:
            pass
        ctx = ssl.create_default_context(
            cafile=next((c for c in cands if c and os.path.exists(c)), None))
        req = urllib.request.Request("https://api.polyhaven.com/assets?t=models",
                                     headers={"User-Agent": "doctor/1.0"})
        with urllib.request.urlopen(req, timeout=15, context=ctx) as resp:
            net = resp.status == 200
    except Exception as e:
        r["network"] = {"value": f"polyhaven api unreachable: {e}", "ok": False}
    if "network" not in r:
        r["network"] = {"value": "polyhaven api ok", "ok": net}

    # MCP 注册（可选）
    mcp = []
    for path in (os.path.expanduser("~/.claude.json"), os.path.expanduser("~/.codex/config.toml")):
        if not os.path.exists(path):
            continue
        try:
            if path.endswith(".json"):
                with open(path) as f:
                    d = json.load(f)
                if "blender" in (d.get("mcpServers") or {}):
                    mcp.append("claude:user")
            else:
                if "[mcp_servers.blender]" in open(path).read():
                    mcp.append("codex")
        except Exception:
            pass
    r["mcp_blender"] = {"value": ", ".join(mcp) or "not registered (可选)", "ok": True}

    return r


def main():
    r = check()
    if "--json" in sys.argv:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        print(f"{'CHECK':<14} {'RESULT':<8} DETAIL")
        for k, v in r.items():
            print(f"{k:<14} {'OK' if v['ok'] else 'MISSING':<8} {v['value']}")
            if v.get("version"):
                print(f"{'':<14} {'':<8} {v['version']}")
    hard = [k for k in ("blender", "chrome") if not r[k]["ok"]]
    if hard:
        print(f"\n硬缺口: {', '.join(hard)} — 先装再跑 skill", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
