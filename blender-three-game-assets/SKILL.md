---
name: blender-three-game-assets
description: 游戏 3D 资产交付管线（不是"AI 建模器"）：先搜 CC0 素材库并复用，缺什么才用声明式 spec 补，再导出 glb、在 three.js 渲染多视角、与参考图对比迭代。Use when the user gives concept art or a scene reference and wants a 3D model / three.js scene render, wants Blender assets exported to .glb, asks whether to reuse an asset library or model it, or says 建模/导出glb/场景还原/three.js 里搭场景.
license: MIT
---

# blender-three-game-assets

把「参考图」变成「能在 three.js 里跑起来的 glb + 可验收的渲染」。

**先说清楚能力边界**：本 skill 不雕刻、不画贴图。它能交付的档次是
**素材拼装 + 布局 + 打光 + 参数化补件**（游戏 jam / 中核关卡级）。
hero 资产（角色面部、有机曲面、手绘材质）不在能力范围内，遇到要如实说，不要用基本体硬凑。

## 命令入口（Claude Code：`/blender-three-game-assets <子命令>`）

在 Claude Code 里不要手动敲 python，直接用斜杠命令。`$ARGUMENTS` 的第一个词决定动作，
**直接执行对应脚本，不要重新规划流程**：

| 你输入 | 实际执行 |
|---|---|
| `/blender-three-game-assets` 或 `help` | 打印这张表 |
| `/blender-three-game-assets assets-list` | `python3 scripts/assets.py list` |
| `/blender-three-game-assets assets-on polyhaven polypizza` | `assets.py enable …` |
| `/blender-three-game-assets assets-off sketchfab` | `assets.py disable …` |
| `/blender-three-game-assets assets-add studio --local ~/Assets/Props` | `assets.py add studio --kind local --path …` |
| `/blender-three-game-assets assets-add team --http https://…/index.json` | `assets.py add team --kind http --index-url …` |
| `/blender-three-game-assets assets-rm studio` | `assets.py remove studio` |
| `/blender-three-game-assets assets-find "wooden chest" --type models [--max-tris 20000]` | `assets.py search …` |
| `/blender-three-game-assets assets-get polyhaven treasure_chest --out assets` | `assets.py fetch …` |
| `/blender-three-game-assets doctor` | `python3 scripts/doctor.py` |
| `/blender-three-game-assets build specs/chest.json models/chest.glb` | `blender -b -P scripts/build_scene.py -- …` |
| `/blender-three-game-assets check models/chest.glb --height 0.7` | `python3 scripts/validate_glb.py …` |
| `/blender-three-game-assets shot models/chest.glb renders/chest.png` | `./scripts/shot.sh …` |
| `/blender-three-game-assets compare ref.png renders/chest.png` | `python3 scripts/compare_sheet.py …` |
| `/blender-three-game-assets compare-metrics ref.png renders/front.png` | `python3 scripts/compare_metrics.py …` |

执行规则：
- 脚本在本 skill 目录下的 `scripts/`；先 `cd` 到 skill 目录再跑，或用绝对路径。
- 只执行 + 一句话汇总结果（例：「已关闭 sketchfab。当前启用：polyhaven, ambientcg」），
  不要复述脚本实现。
- `assets-*` 一律走 `assets.py`，**不要绕过开关直接调 API**。
- 参数没给全时（如 `assets-add` 少了 `--local/--http`），按上表补齐再执行，不要反问。
- 面数预算默认**只标注**（超 20k 的条目带 `!`）；只有显式 `--max-tris N` 才真过滤——
  不要自己加过滤，避免把形状最对但面数高的资产静默丢掉。
- 宿主没有 `/` 语法时（Codex 说 "use blender-three-game-assets"、Hermes 自动加载），
  把上表当作自然语言意图映射即可。

## 四条硬规则

1. **素材优先是强制的**，不是可选项。hero 道具/建筑/植被/地面材质，必须先搜**已启用的**
   素材库（默认 polyhaven / ambientcg；polypizza / sketchfab 默认关闭）。
   搜不到才允许自建，且汇报里必须写：查了哪些库、搜了什么关键词、命中几个、为什么不用。
   **关闭的库不得绕过开关直接调 API**——那是用户设的边界。
2. **交付分两级，不许混**：
   - **blockout**：纯色基本体、无贴图、只用于布局/白盒/机位确认
   - **deliverable**：带贴图或至少分层 PBR 材质 + 倒角细节 + 与参考剪影对得上
   纯色基本体**永远不能**当 deliverable 交，也不能用"风格化"解释。
3. **没看到渲染就等于没做完**。每轮必须出图并自己看（Claude 直接读 png；用 mcp 的 `look` 也行）。
   看不了图的 agent 不要用本 skill。
4. **坐标一律 Y-up + 米制**（x 右、y 上、z 朝观察者）。混用 Z-up 是第一事故源。

## 质量来源（按贡献排序）

| 来源 | 贡献 | 怎么做 |
|---|---|---|
| 素材库的现成几何 + PBR 贴图 | **最大** | `import_asset`，用 `target_size` 归一化 |
| 布局/比例/机位/灯光 | 大 | spec 摆位 + `shot.sh --focus/--dist/--warm` |
| 倒角与分件细节 | 中 | spec `bevel`，或素材导入后不改 |
| 程序化补件（重复件、地形、模块） | 中 | `build_scene.py` |
| AI 图生 3D（generate_3d） | 中，但需清理 | 单件；产物尺度/朝向任意，要减面；**可能计费，先问** |

## 流程（每步都有闸门）

### 0. 读图拆解（先产出文字清单）
主体部件与比例、材质分层与主色、光位与色温、相机高度与构图、**量纲**（用参照物换算成米）。
闸门：材质/尺寸不清 → 先问，不要猜。

### 1. 素材检索（强制，先看开关）

**先查开关，再搜。** 注册表 `~/.config/game-assets/libraries.json`（可用 `GAME_ASSETS_CONFIG` 覆盖），
CLI 是 `scripts/assets.py`：

```bash
python3 scripts/assets.py list                      # 挂了哪些、哪些是开的
python3 scripts/assets.py search "wooden chest" --type models --limit 8
python3 scripts/assets.py fetch polyhaven treasure_chest --out assets/
```

开关与挂载：

```bash
python3 scripts/assets.py enable  polyhaven polypizza
python3 scripts/assets.py disable sketchfab
python3 scripts/assets.py add studio --kind local --path ~/Assets/Props --license CC0
python3 scripts/assets.py add team   --kind http --index-url https://example.com/assets/index.json
python3 scripts/assets.py remove studio
```

规则：
- **只有 enabled 的库参与检索**；对关闭的库显式 `--lib` 检索会报错退出。
- 需要新库（本地目录或在线索引）先问用户，再 `add`。
- `fetch` 产物：polyhaven → gltf+bin+贴图目录；ambientcg → zip；local → 原文件路径；http → 下载到 `--out`。
- 拿不到 key/OAuth 时（polypizza、sketchfab）：先用 blender-mcp 的 `search_assets`，或让用户手动下载，
  **不要爬网页**。

选型看：剪影是否接近参考、真实尺寸、面数、授权。
闸门：至少试过 2 个已启用库、3 组英文关键词，或明确说明为何不可用。

### 2. 导入 + 归一化
```
import_asset(source="polyhaven", id="wooden_crate_01", asset_type="models", target_size=1.0)
```
导入后立刻 `get_scene_info(fields=["size","location","ground"])` 核尺寸、再 `look` 看一眼。
常见修正：落地面、朝向、多件合并、按参考改尺寸。

### 3. 补件（只补素材缺的）
用 `specs/*.json` + `build_scene.py` 补：地形、重复件（栅栏/台阶/砖墙）、被遮挡的支撑结构、
参考里有但库里没有的独特形状。
闸门：**能用素材就不拼基本体**；拼出来的件要能说清"为什么必须自建"。

### 4. 导出 + 校验
```bash
blender -b -P scripts/build_scene.py -- specs/x.json models/x.glb
python3 scripts/validate_glb.py models/x.glb --expect-height 0.7
```
闸门：`RESULT OK`；缺 NORMAL / 高度偏差 >25% / 超面数 = 必须修。

### 5. 渲染（three.js，不是 Blender 视口）
```bash
./scripts/shot.sh --model models/x.glb --out renders/x.png \
  --views three_quarter,front,right,top --tile 760 --cols 2
```
场景：
```bash
./scripts/shot.sh --model models/scene.glb --out renders/scene.png \
  --views hero,three_quarter --tile 760 --cols 2 \
  --focus 0,1,0.4 --dist 6.5 --warm 0.2,0.55,0.3
```

### 6. 对比 + 迭代（≥2 轮，每轮只改最差一条）
```bash
uv run --with pillow python scripts/compare_sheet.py \
  --ref concept/x.png --render renders/x.png --out renders/compare.png --title "X v2"
```
把对比板当验收单：逐条打勾/打叉，记"改了什么 → 哪条变好 → 有无回归"。

**没有视觉的宿主**（如 Hermes 里的文本模型）：改成跑
`python3 scripts/compare_metrics.py --ref <参考单主体裁图> --render <单视图渲染>`，
按 aspect / coverage / fill / palette 四项数字迭代，并在报告里注明"降级验收"。
详见 `references/portability.md`。
连续两轮没有可量化改善 → 停下来问人（通常是读图阶段就理解错了）。

## 交付闸门（不满足就不是 deliverable）

| 项 | 阈值 |
|---|---|
| 贴图/材质 | 有 PBR 贴图，或至少 3 层以上分材质；**纯色单材质 = blockout** |
| 剪影 | 与参考长宽高比误差 ≤ 15% |
| 尺度 | bbox 与设定一致（人 1.5–1.9m、门 2.1m、桶 1.0m） |
| 几何 | 无穿地/悬空/破面；法线朝外（`FrontSide` 下不消失） |
| 面数 | 道具 ≤ 20k tris；场景 ≤ 150k；超出要减面 |
| 证据 | `renders/compare.png` + `validate_glb.py` 输出 |

## 委托给 agent 的契约

**给它的输入**：参考图绝对路径、量纲锚点（如"箱子高约 0.7m"）、风格说明、预算（是否允许 generate_3d）、
交付目录。

**要求它产出**：`models/*.glb`、`renders/*.png`（多视角）、`renders/compare.png`、
`validate_glb.py` 输出、以及一份"检索记录 + 差异 + 下一轮计划"。

**必须停下来问人的条件**：
- 参考图关键信息读不准（材质/尺寸/遮挡关系）
- 需要调用 `generate_3d`（花钱/花次数）
- 连续两轮无量化改善
- 素材库授权不明（sketchfab 逐件核对）

**验收 agent 的产出**：不认文字总结，只认 `compare.png` + 校验输出 + 渲染图。

## 反例（必须避免）

- 直接开始写 bpy 拼基本体，不搜素材 → 产出"彩色积木"，返工重来
- 用 `renders/` 里的图当"完成"，但自己没看过 → 比例/穿地全错却宣称达标
- 用 DoubleSide 掩盖背面问题
- 素材导入后不核尺寸，结果 40 米高的桶
- 把 blockout 当交付，用"低模风格"当解释
- **给贴图素材加自建零件时不匹配材质**：素材是 PBR 贴图，加件是纯色 → 接缝一眼可见
  （实测：CC0 宝箱 + 自建锁扣/铁脚，主体 75–90 分，锁扣拖成"占位片"）。
  要么复用素材的 atlas 贴图，要么把加件藏在轮廓里，要么干脆不加。

## 已实测的边界（别越界承诺）

同一张宝箱概念图，三种来源的实际结果：

| 来源 | 面数/材质 | 观感 |
|---|---|---|
| 纯基本体 + 倒角 | 1632 tris / 5 纯色 | blockout，玩具感 |
| CC0 素材直出（Poly Haven） | 6576 tris / 1 PBR | 商业级质感，但剪影不是"宝箱" |
| agent 按本 skill 跑（素材为主 + 少量补件） | 17547 tris / 5 材质 | 中档可用道具，锁扣与接缝是短板 |

结论：本 skill 稳定交付上限是**中档游戏道具 / 场景拼装**。hero 资产、手绘贴图、雕刻形体
不在范围内，遇到直接说明，不要硬做。

## 渲染与 MCP 的两个实测故障

- **空白截图**：贴图多的模型，首次截图可能落在贴图解码前。已修：viewer 用动画循环持续出帧，
  `shot.sh` 内置空白自检 + 加长 budget 重试。若仍空白，先查模型是否在相机内。
- **MCP 连不上**：`claude mcp list` 显示 `✘ Failed to connect` 时，直接走 API/命令行
  （`api.polyhaven.com`、`poly.pizza/search/...`）+ `blender -b -P` 导入，不要卡住。
  同一时间只让一个 MCP 客户端连 Blender，多开会抢 9876 端口。

## 文件

- `scripts/assets.py` — 素材库注册表：开关 / 挂载 / 检索 / 取回
- `scripts/doctor.py` — 换机器/换宿主先跑：Blender/Chrome/Pillow/网络/开关体检
- `scripts/build_scene.py` — spec→glb（Y-up、倒角、材质、人形、重复件）**仅用于补件/blockout**
- `scripts/validate_glb.py` — 结构/尺寸/材质体检
- `scripts/compare_metrics.py` — 无视觉兜底：长宽比/覆盖率/填充率/主色距离
- `scripts/shot.sh` + `viewer.html` + `viewer.js` — three.js 多视角 contact sheet
- `scripts/compare_sheet.py` — 参考图 vs 渲染 的验收板
- `specs/chest.json`、`specs/scene.json` — 样例
- `references/asset-libraries.md` — 源/授权/开关/自定义索引
- `references/blender-gotchas.md` — 坐标、join、导出坑位
- `references/acceptance.md` — 判定方法与迭代协议
- `references/portability.md` — Claude / Codex / DeepSeek 适配差异与降级方案
