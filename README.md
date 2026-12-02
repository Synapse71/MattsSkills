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
（纯文本 LLM）会跳过"看图"，然后自信地交付一个比例错、穿地、没贴图的模型——
这一点在实测里出现过。所以：

| 宿主 | 建议 |
|---|---|
| **Claude Code** | ✅ 推荐，作为主力（视觉 + 长任务 + MCP 都具备） |
| Codex / GPT | ✅ 可用，需额外注册 Blender MCP 并放行沙箱里的 `blender -b` |
| Hermes / DeepSeek | ⚠️ 只能跑脚本与数值验收（无视觉），见 skill 的 `references/portability.md` |
| 无工具的网页对话 | ❌ 跑不了，只能当提示词参考 |

## 安装

```bash
git clone git@github.com:Synapse71/MattsSkills.git
cd MattsSkills
./install.sh          # 软链到 ~/.claude/skills 和 ~/.agents/skills
```

手动安装任意一个：

```bash
# Claude Code
ln -sfn "$PWD/MattsSkills/blender-three-game-assets" ~/.claude/skills/blender-three-game-assets
# Codex / Antigravity
ln -sfn "$PWD/MattsSkills/blender-three-game-assets" ~/.agents/skills/blender-three-game-assets
# Hermes
cp -R MattsSkills/blender-three-game-assets ~/.hermes/skills/creative/
```

装完在 Claude Code 里输入 `/skills` 应该能看到 `blender-three-game-assets`。

---

# blender-three-game-assets

把**概念图 / 场景参考图**变成能在 three.js 里渲染的 `.glb`：先检索 CC0 素材库并复用，
缺什么才用声明式 spec 补，再导出、校验、多视角渲染、与参考图对比迭代。

**它不是 AI 建模器。** 能力上限是「素材拼装 + 布局 + 打光 + 参数化补件」这一档
（游戏 jam / 中核关卡用的中档道具）。雕刻形体、手绘贴图不在范围内。

## 依赖

| 依赖 | 用途 | 检查 |
|---|---|---|
| Blender 5.x（`blender` 在 PATH） | 生成/导入/导出 glb | `blender --version` |
| Google Chrome 或 Chromium | headless 渲染 three.js | 自动探测 |
| Python 3.9+ + Pillow | 截图自检、对比板、指标 | `python3 -c "import PIL"` |
| 网络 | 素材库 API | 可选，离线可用本地库 |

一次体检全部检查：

```bash
python3 blender-three-game-assets/scripts/doctor.py
```

## 五分钟跑通

```bash
cd blender-three-game-assets

# 1. 环境
python3 scripts/doctor.py

# 2. 素材库：看开关 → 搜 → 取回
python3 scripts/assets.py list
python3 scripts/assets.py search "wooden chest" --type models --limit 6
python3 scripts/assets.py fetch polyhaven treasure_chest --out assets/

# 3. 建模（spec → glb）
blender -b -P scripts/build_scene.py -- specs/chest.json models/chest.glb
python3 scripts/validate_glb.py models/chest.glb --expect-height 0.7

# 4. three.js 四视图
./scripts/shot.sh --model models/chest.glb --out renders/chest.png \
  --views three_quarter,front,right,top --tile 760 --cols 2

# 5. 与参考图对比（验收板）
python3 scripts/compare_sheet.py --ref concept/chest.png \
  --render renders/chest.png --out renders/compare.png --title "LOOT CHEST v1"
```

场景要手动取景，别把整块地面塞进画面：

```bash
./scripts/shot.sh --model models/scene.glb --out renders/scene.png \
  --views hero,three_quarter --tile 760 --cols 2 \
  --focus 0,1,0.4 --dist 6.5 --warm 0.2,0.55,0.3
```

## 素材库开关（最常用的一组命令）

注册表：`~/.config/game-assets/libraries.json`（可用 `GAME_ASSETS_CONFIG` 改路径）。
**只有 enabled 的库会参与检索**；显式检索关闭的库会报错退出。

```bash
# 看：挂了哪些 / 哪些开着
python3 scripts/assets.py list
python3 scripts/assets.py list --json

# 开关
python3 scripts/assets.py enable  polyhaven polypizza
python3 scripts/assets.py disable sketchfab

# 挂载自定义库（本地目录 / 在线索引）
python3 scripts/assets.py add studio --kind local --path ~/Assets/Props --license CC0
python3 scripts/assets.py add team   --kind http  --index-url https://example.com/assets/index.json
python3 scripts/assets.py remove studio

# 检索与取回
python3 scripts/assets.py search "barrel" --type models --limit 8
python3 scripts/assets.py search chest --lib studio          # 只查某个库
python3 scripts/assets.py fetch polyhaven treasure_chest --out assets/ --res 1k
python3 scripts/assets.py fetch studio barrel_01 --out assets/
```

自定义库索引格式（`index.json`，本地与在线通用）：

```json
{
  "name": "team-props",
  "assets": [
    { "id": "chest_v4", "name": "Loot Chest v4", "file": "chest_v4.glb",
      "tags": ["chest", "loot", "wood"], "size_m": 1.0, "license": "CC0" }
  ]
}
```

预置库与默认状态：

| 库 | 默认 | 授权 | 说明 |
|---|---|---|---|
| polyhaven | **on** | CC0 | 模型 / PBR 贴图 / HDRI |
| ambientcg | **on** | CC0 | 2000+ PBR 材质 |
| polypizza | off | CC0/CC-BY | 需 `POLYPIZZA_API_KEY` |
| sketchfab | off | 逐件不同 | 需 OAuth |

> 合规：Poly Haven 的 CC0 只覆盖资产本身，站点 ToS 禁止抓站 → 只走 `api.polyhaven.com`。
> 没有 key 的库用 blender-mcp 的 `search_assets` 或人工下载，不要爬网页。

## 没有视觉的模型怎么用（降级模式）

```bash
python3 scripts/compare_metrics.py --ref concept/chest_front_ref.png \
  --render renders/chest_front.png
```

输出 `aspect` / `coverage` / `fill` / `palette-dist` 四项数字与阈值判定，
用于**同一任务的多轮之间**判断有没有变好。它不是审美判断，能看图时必须看图。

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
├── SKILL.md                  # 给 agent 的主指令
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
