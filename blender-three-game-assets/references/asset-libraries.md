# 素材库注册表（开关 / 挂载 / 检索）

> **Claude Code 里用子命令，不要手敲 python：**
> `/blender-three-game-assets assets-list`、`assets-on/off`、`assets-add`、`assets-rm`、
> `assets-find`、`assets-get`。
> 下文的 `python3 scripts/assets.py …` 是等价的底层命令，供 Codex / Hermes / 排障使用。

CLI：`scripts/assets.py`；注册表：`~/.config/game-assets/libraries.json`
（换路径：`export GAME_ASSETS_CONFIG=/path/to/libraries.json`）

## 常用命令

```bash
python3 scripts/assets.py list                # 挂了哪些、哪些开着
python3 scripts/assets.py list --json         # 给程序用

python3 scripts/assets.py enable  polyhaven polypizza
python3 scripts/assets.py disable sketchfab

python3 scripts/assets.py search "wooden chest" --type models --limit 8
python3 scripts/assets.py search barrel --lib polyhaven          # 只查某个库
python3 scripts/assets.py search wood --json > results.json      # 结构化

python3 scripts/assets.py fetch polyhaven treasure_chest --out assets/ --res 1k
python3 scripts/assets.py fetch studio barrel_01 --out assets/    # 自定义库
```

规则：**只有 enabled 的库参与检索**。对关闭的库显式检索/fetch 会报错退出（非 0），
这是故意的——别绕过开关直接调 API。

## 预置库

| 名字 | kind | 默认 | 说明 |
|---|---|---|---|
| polyhaven | polyhaven | **on** | 全 CC0；模型/贴图/HDRI；公开 API |
| ambientcg | ambientcg | **on** | 全 CC0；2000+ PBR 材质；公开 API |
| polypizza | polypizza | off | CC0/CC-BY；需要 `POLYPIZZA_API_KEY`；CC-BY 要署名 |
| sketchfab | sketchfab | off | 授权逐件不同；需要 OAuth |

poly.pizza 注意：**查询参数是首字母大写的**（`Limit`），小写会被 200 静默忽略；
结果的字段也是 `ID` / `Title` / `Creator.Username` / `Licence`（0=CC-BY，1=CC0）/
`Tri Count`。`assets.py` 已做大小写兼容，并把 `tris` 与 `attribution` 带进结果；
**CC-BY 的素材必须在交付报告里带上署名文本**。

```bash
export POLYPIZZA_API_KEY=...
python3 scripts/assets.py search tree --lib polypizza
python3 scripts/assets.py fetch polypizza <ID> --out assets/
```

key 的查找顺序：环境变量 `POLYPIZZA_API_KEY` → `~/.claude/settings.json` 的 `env`
→ `~/.claude/settings.local.json` 的 `env`。所以只要 Claude Code 里配好，
命令行直接跑也能用。

`fetch` 的产物：
- polyhaven → `<out>/<id>/` 下 gltf + bin + `textures/`（v1.0 起自动补贴图）
- ambientcg → `<out>/<id>.zip`（1K-JPG）
- polypizza → `<out>/<ID>.glb`（自包含，无 sidecar 贴图）
- local → 直接返回源文件绝对路径（不复制）
- http → 下载到 `<out>/`

面数（`tris`）来源与预算：
- polyhaven → API 的 `polycount`（三角面）；直接决定要不要在导入后减面
- polypizza → API 的 `Tri Count`
- ambientcg → 只有材质，无面数
- local/http 索引里写了 `tris` 就显示，没写就是 `-`

预算规则：默认 `soft_tris=20000`（道具预算，来自验收章节），**只标注不丢弃**——
超预算的条目标 `!`，JSON 带 `over_budget: true`。显式 `--max-tris N` 才硬过滤；
场景类可用 `--max-tris 150000`。也可在注册表里写 `defaults.soft_tris` / `defaults.hard_tris`。

## 挂载自定义库

### 1) 本地目录

```bash
python3 scripts/assets.py add studio --kind local --path ~/Assets/Props --license CC0
```

- 有 `index.json` 就按它读；没有就自动扫描 `*.glb/*.gltf/*.fbx/*.obj/*.blend`
  （id = 相对路径，name = 文件名，tags = 文件名按 `_`/`-` 切词）
- `fetch` 返回源文件路径，适合直接喂给 Blender

### 2) 在线索引

```bash
python3 scripts/assets.py add team --kind http --index-url https://example.com/assets/index.json
```

索引格式（本地库的 `index.json` 也用同一个）：

```json
{
  "name": "team-props",
  "assets": [
    { "id": "chest_v4", "name": "Loot Chest v4", "file": "chest_v4.glb",
      "tags": ["chest", "loot", "wood"], "size_m": 1.0, "license": "CC0" },
    { "id": "crate_02", "name": "Crate 02",
      "url": "https://cdn.example.com/crate_02.glb", "license": "CC-BY" }
  ]
}
```

- `file` 相对索引/目录；`url` 可以是绝对地址（http 库用 `url`，相对路径会按索引地址解析）
- `size_m` 给最大边（米），命中时直接显示，便于选型
- 授权写进 `license`；CC-BY 要在产出里署名

## 什么时候挂新库

- 团队内部资产（本地/内网索引）：必挂，优先级高于公网库
- 项目美术包（同一风格的一套）：挂成 local，避免每次去公网搜风格不一致的资产
- 付费/受限库：挂上但默认 **off**，等用户明确开了再用

## 合规

- Poly Haven：CC0 只覆盖资产；站点 ToS 禁止未授权抓取 → 只用 `api.polyhaven.com`
- poly.pizza：API 要 key；没 key 用 blender-mcp 或人工，不爬搜索页
- sketchfab：OAuth + 逐件授权，没账号不自动抓
