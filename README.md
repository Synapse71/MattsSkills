# MattsSkills

给编码 agent 用的一组 skill。每个 skill 一个独立目录，遵循
[agentskills.io](https://agentskills.io) 的 `SKILL.md` 格式（Claude Code / Codex /
Antigravity 都能读，差别只在安装目录）。

```
MattsSkills/
└── blender-three-game-assets/     # 游戏 3D 资产交付管线
```

## 推荐用 Claude 运行

本仓库的 skill 依赖三件事：**看得见图、能连续调工具、能跑长任务**。

`blender-three-game-assets` 的核心闭环是「渲染 → 看图 → 改」。没有视觉能力的模型
（纯文本 LLM）会跳过"看图"，然后自信地交付一个比例错、穿地、没贴图的模型。

| 宿主 | 建议 |
|---|---|
| **Claude Code** | ✅ 推荐主力：斜杠命令 + 视觉 + 长任务 + MCP 都具备 |
| Codex / GPT | ✅ 可用：用自然语言触发，需注册 Blender MCP 并放行 `blender -b` |
| Hermes / DeepSeek | ⚠️ 只能跑脚本与数值验收（无视觉），见 `references/portability.md` |
| 无工具的网页对话 | ❌ 跑不了，只能当提示词参考 |

## 安装

```bash
git clone git@github.com:Synapse71/MattsSkills.git
cd MattsSkills
./install.sh          # 软链到 ~/.claude/skills 和 ~/.agents/skills
```

装完在 Claude Code 里输入 `/skills` 能看到 `blender-three-game-assets`。

---

# blender-three-game-assets

把**概念图 / 场景参考图**变成能在 three.js 里渲染的 `.glb`：先检索 CC0 素材库并复用，
缺什么才用声明式 spec 补，再导出、校验、多视角渲染、与参考图对比迭代。

**它不是 AI 建模器。** 上限是「素材拼装 + 布局 + 打光 + 参数化补件」这一档
（游戏 jam / 中核关卡用的中档道具）。雕刻形体、手绘贴图不在范围内。

## 命令速查（Claude Code）

安装后所有操作都走**斜杠命令**，不用自己敲 python：

| 命令 | 作用 |
|---|---|
| `/blender-three-game-assets` | 打印命令表 |
| `/blender-three-game-assets assets-list` | 看挂了哪些素材库、哪些开着 |
| `/blender-three-game-assets assets-on polyhaven polypizza` | 开启素材库 |
| `/blender-three-game-assets assets-off sketchfab` | 关闭素材库 |
| `/blender-three-game-assets assets-add studio --local ~/Assets/Props` | 挂载本地素材目录 |
| `/blender-three-game-assets assets-add team --http https://…/index.json` | 挂载在线素材索引 |
| `/blender-three-game-assets assets-rm studio` | 卸载素材库 |
| `/blender-three-game-assets assets-find "wooden chest" --type models [--max-tris 20000]` | 检索（只查已启用的库；面数超预算的标 `!`，加 `--max-tris` 才过滤） |
| `/blender-three-game-assets assets-get polyhaven treasure_chest --out assets` | 取回资产 |
| `/blender-three-game-assets doctor` | 环境体检（Blender / Chrome / 网络 / 开关） |
| `/blender-three-game-assets build specs/chest.json models/chest.glb` | spec → glb |
| `/blender-three-game-assets check models/chest.glb --height 0.7` | glb 体检 |
| `/blender-three-game-assets shot models/chest.glb renders/chest.png` | three.js 多视角截图 |
| `/blender-three-game-assets compare ref.png renders/chest.png` | 参考 vs 渲染 验收板 |

**典型对话**

```
/blender-three-game-assets doctor
/blender-three-game-assets assets-list
/blender-three-game-assets assets-find "wooden chest" --type models
/blender-three-game-assets assets-get polyhaven treasure_chest --out assets
/blender-three-game-assets shot models/chest.glb renders/chest.png
/blender-three-game-assets compare concept/chest.png renders/chest.png
```

或者直接说人话——skill 会自动走这套流程：

> 用 blender-three-game-assets 按 concept/chest.png 做一个战利品宝箱，
> 长边 1.0m，先在已启用的素材库里找，找不到的再自己补。

## 依赖

| 依赖 | 用途 | 检查 |
|---|---|---|
| Blender 5.x（`blender` 在 PATH） | 生成/导入/导出 glb | `blender --version` |
| Google Chrome / Chromium | headless 渲染 three.js | 自动探测 |
| Python 3.9+ 与 Pillow | 截图自检、对比板、指标 | `python3 -c "import PIL"` |
| 网络（可选） | 素材库 API；离线可用本地库 | `/blender-three-game-assets doctor` |

## 素材库开关

注册表：`~/.config/game-assets/libraries.json`（`GAME_ASSETS_CONFIG` 可改路径）。
**只有 enabled 的库参与检索**；显式检索关闭的库会报错退出。

```bash
/blender-three-game-assets assets-list
```

```
LIBRARY      STATE     KIND        LICENSE    NOTE
polyhaven    on        polyhaven   CC0        公开 API，无需 key
ambientcg    on        ambientcg   CC0        公开 API，无需 key
polypizza    off       polypizza   CC0/CC-BY  需要 API key；CC-BY 要署名
sketchfab    off       sketchfab   varies     授权逐件不同，需 OAuth
```

| 库 | 默认 | 授权 | 说明 |
|---|---|---|---|
| polyhaven | **on** | CC0 | 模型 / PBR 贴图 / HDRI |
| ambientcg | **on** | CC0 | 2000+ PBR 材质 |
| polypizza | off | CC0/CC-BY | 需 `POLYPIZZA_API_KEY` |
| sketchfab | off | 逐件不同 | 需 OAuth |

自定义库索引格式（本地 `index.json` 与在线索引通用）：

```json
{
  "name": "team-props",
  "assets": [
    { "id": "chest_v4", "name": "Loot Chest v4", "file": "chest_v4.glb",
      "tags": ["chest", "loot", "wood"], "size_m": 1.0, "license": "CC0" }
  ]
}
```

本地目录没有 `index.json` 时会自动扫描 `*.glb/*.gltf/*.fbx/*.obj/*.blend`。

> 合规：Poly Haven 的 CC0 只覆盖资产本身，站点 ToS 禁止抓站 → 只走 `api.polyhaven.com`。
> 没有 key 的库用 blender-mcp 的 `search_assets` 或人工下载，不要爬网页。

## 没有视觉的模型（降级模式）

```bash
/blender-three-game-assets compare-metrics concept/chest_front_ref.png renders/chest_front.png
```

输出 `aspect` / `coverage` / `fill` / `palette-dist` 四项数字与阈值判定，
用于**同一任务多轮之间**判断有没有变好；不是审美判断。

## 非 Claude 宿主 / 手动执行

Codex 没有 `/` 语法，用自然语言触发（"use blender-three-game-assets, list asset libraries"）；
Hermes 会自动加载 skill。想直接跑脚本也可以：

```bash
cd blender-three-game-assets
python3 scripts/doctor.py
python3 scripts/assets.py list
python3 scripts/assets.py search "wooden chest" --type models
python3 scripts/assets.py fetch polyhaven treasure_chest --out assets/
blender -b -P scripts/build_scene.py -- specs/chest.json models/chest.glb
python3 scripts/validate_glb.py models/chest.glb --expect-height 0.7
./scripts/shot.sh --model models/chest.glb --out renders/chest.png \
  --views three_quarter,front,right,top --tile 760 --cols 2
python3 scripts/compare_sheet.py --ref concept/chest.png \
  --render renders/chest.png --out renders/compare.png --title "LOOT CHEST v1"
```

场景取景：

```bash
./scripts/shot.sh --model models/scene.glb --out renders/scene.png \
  --views hero,three_quarter --tile 760 --cols 2 \
  --focus 0,1,0.4 --dist 6.5 --warm 0.2,0.55,0.3
```

## 验收标准

**物品概念图 → three.js 渲染**：`renders/compare.png` 存在；剪影长宽比误差 ≤15%；
材质分层与主色一致；发光件真的发光；四视图无穿地/悬空/破面；`validate_glb.py` 为 OK。

**场景 + 人物参考图 → 场景渲染**：元素逐项可见（缺的要写明）；人物为低模人形、
双脚落地、身高 1.5–1.9m；光源方向一致，有火/灯处有暖光；主体占画面 ≥50%。

**blockout ≠ 交付**：纯色基本体只能用于布局/白盒，不允许当成品交，也不允许用
"风格化"解释形体错误。

## 目录结构

```
blender-three-game-assets/
├── SKILL.md                  # 给 agent 的主指令（含斜杠命令分发表）
├── scripts/
│   ├── assets.py             # 素材库注册表：开关/挂载/检索/取回
│   ├── doctor.py             # 环境体检
│   ├── build_scene.py        # spec(JSON) → glb（Y-up、倒角、材质、人形）
│   ├── validate_glb.py       # 结构/尺寸/材质体检
│   ├── shot.sh               # three.js 多视角 headless 截图
│   ├── viewer.html/.js       # 截图用的渲染页
│   ├── compare_sheet.py      # 参考 vs 渲染 的验收板
│   └── compare_metrics.py    # 无视觉兜底指标
├── specs/                    # 可直接跑的样例 spec
├── references/               # 素材库、坑位、验收、跨宿主
└── examples/                 # 渲染示例
```

## License

MIT。素材库里的资产各自遵循其原始授权（Poly Haven / ambientCG 为 CC0）。
