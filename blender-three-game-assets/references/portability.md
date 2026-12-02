# 跨宿主适配（Claude / GPT-Codex / DeepSeek / 其它）

结论先给：**格式是通用的，能力不是。** 这个 skill 的"看渲染 → 改"闭环依赖
**视觉 + 工具执行 + 多轮长任务**，三者缺一就会退化。

## 一、格式与安装位置

SKILL.md + YAML frontmatter + `scripts/` `references/` 是 agentskills.io 的开放格式，
Claude Code、Codex、Antigravity 都读；差异只在**目录**：

| 宿主 | 放哪里 | 视觉 | 工具/长任务 | 结论 |
|---|---|---|---|---|
| Claude Code | `~/.claude/skills/<name>` | ✅ | ✅ | 全功能（本机已装） |
| Codex（GPT） | `~/.agents/skills/<name>` | ✅（多模态模型） | ✅ | 接近全功能；需单独注册 MCP |
| Antigravity | `~/.gemini/config/skills/<name>` | 取决于模型 | ✅ | 同上 |
| Hermes（DeepSeek 等） | `~/.hermes/skills/...` | ❌ 文本模型 | ✅（靠脚本） | 只能脚本化 + 数字验收 |
| 纯 API / 网页对话 | 无原生机制，把 SKILL.md 贴进上下文 | 取决于模型 | ❌ 无工具 | 只能当提示词模板，跑不了 |

```bash
# 假设仓库已经 clone 到 ~/MattsSkills
REPO="$HOME/MattsSkills/blender-three-game-assets"

ln -sfn "$REPO" ~/.claude/skills/blender-three-game-assets          # Claude Code
ln -sfn "$REPO" ~/.agents/skills/blender-three-game-assets          # Codex
ln -sfn "$REPO" ~/.gemini/config/skills/blender-three-game-assets    # Antigravity
```

或直接跑仓库根的 `./install.sh`（会建前两个链接，并处理 Hermes 目录）。

## 二、换了宿主先跑体检

```bash
python3 scripts/doctor.py          # 或 --json
```

检查 python / Pillow / Blender / Chrome / 注册表 / 已启用库 / 网络 / MCP 注册。
`blender` 或 `chrome` 缺失时退出码 1 —— 这两个是硬依赖，没有就跑不了。

## 三、各宿主的差异（诚实版）

**Claude Code**：最完整。`/skills` 里能看到，能连续跑 60+ 工具调用，能读渲染图。

**Codex / GPT**：格式同源，视觉也在。要注意两点：
- 只放 skill 不够，MCP 要单独注册：`codex mcp add blender -- uvx mcp-for-blender`
- Codex 的沙箱/审批策略可能拦 `blender -b`，必要时在项目里放 `AGENTS.md` 说明允许的命令

**DeepSeek（含 Hermes 里的 deepseek）**：
- 没有原生 skill 机制；在 Hermes 里能用，是因为 Hermes 自己注入 SKILL.md
- **没有视觉**：第 5/6 阶段"看图"做不了 → 用 `scripts/compare_metrics.py` 看数字
- 长任务容易在中途"忘记规则"，SKILL.md 的硬规则要短、要重复

**纯对话（无工具）**：只能起到"照着做"的提示词作用，无法真正交付 glb。

## 四、没有视觉时怎么验收（降级模式）

```bash
# 单视图渲染 vs 参考的单主体裁图
python3 scripts/compare_metrics.py \
  --ref concept/chest_front_ref.png --render renders/chest_front.png
```

输出 aspect（长宽比）、coverage（主体占比）、fill（填充率）、palette-dist（主色距离），
每项带阈值和 OK 判定，退出码 0/2。用途是**同一任务多轮之间比数字**，
不是审美判断；有视觉时必须回到看图。

配套的硬指标（与视觉无关，任何宿主都能跑）：
- `validate_glb.py`：面数、包围盒、材质数、法线/UV、emissive 扩展
- `doctor.py`：环境是否齐

## 五、最小适配清单

1. 目标宿主的 skills 目录建软链
2. 跑 `doctor.py`，补齐 Blender / Chrome
3. 需要 MCP 的（Claude、Codex）注册 `blender` server
4. 没有视觉的宿主：把 `compare_metrics.py` 写进流程，验收只认数字 + 校验输出
5. 交付时在报告里写清"用哪个宿主、哪些环节是降级完成的"
