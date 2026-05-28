# 项目记录（提交 & TODO）

本文件记录每次有意义提交的变更摘要与待办，便于串链路、回顾决策。  
格式：最新提交在上。

---

## TODO（当前）

- [ ] `run_shell` 支持 `date` / `jq`（若 SKILL 需要管道，再设计更严的白名单策略）
- [ ] Docker 镜像确保含 `curl`、`python3`
- [ ] 验收：aihot 全文仅通过 `http_request` + `run_shell` 跑通

---

## 提交记录

### 2026-05-28 — 两阶段终局 + render_card（Widget 三布局）

**目的**：与 App 结构化 Widget 对齐；终局改 FC，不再解析自然语言 JSON。

**摘要**：

- 阶段 1：ReAct 取数（`build_agent_graph`）→ `build_phase1_context` 拼 transcript
- 阶段 2：仅 `render_card`（`build_final_graph`）；Widget：`list_card` / `icon_title` / `image_card`；Chat：`chat_text`（HTTP 仍只返回 title+content）
- 删除 `answer_parse.py`；`WidgetResult` 扩展 template/items/headline 等；校验在 `render_card.py`
- 协议说明见 `README.md`「Widget 响应字段」

### 2026-05-21 — 移除 run_skill_script，新增 run_shell

**目的**：统一用通用命令执行替代 Skill 专用脚本 API；平台层无业务逻辑。

**变更摘要**：

- 删除 `app/agent/tool_runtime.py`、`run_skill_script` Tool
- 新增 `app/agent/shell_runtime.py` + Tool `run_shell`（白名单 `curl` / `python3`）
- `python3` 仅允许 `skills/*/scripts/*.py`；`curl` URL 走 `HTTP_ALLOWLIST_HOSTS`
- 更新 aihot / fund-tracker SKILL 与测试页预设

**fund-tracker 用法**：`run_shell('python3 skills/fund-tracker/scripts/fund_report.py 000979 019004')`

---

### 2026-05-21 — Integrate aihot skill, http_request tool, and test UI presets

**目的**：接上真实 AI 资讯（aihot.virxact.com），测试页能串通 Agent 链路。

**变更摘要**：

- 新增 Skill `skills/aihot/`（SKILL.md + `ai_hot_daily.py` / `ai_hot_hourly.py`）
- 移除 mock `skills/ai-news/`
- 新增 `app/agent/http_runtime.py` + 工具 `http_request`（GET、UA、域名白名单）
- 保留 `run_skill_script`；`engine` system 补充工具说明
- `http_request` 域名白名单写死在代码（默认 `aihot.virxact.com`，MVP 不配 env）
- `app/static/test.html`：AI HOT 快捷（24h、1h、今日日报、指定日期）

**已知限制**：

- 模型侧无 bash/curl/jq；SKILL 内含「Widget Agent 接入」映射段
- `http_request` 与脚本内 curl 是两套出站路径，白名单仅约束 `http_request`

---

### 2026-05-21 — Initial commit: Widget Agent Server MVP backend

**目的**：FastAPI + LangGraph ReAct、Skill 注册、SQLite、Ollama/DeepSeek 配置。

**变更摘要**：

- `app/` API、`agent/` 引擎与 `load_skill_context` / `run_skill_script` / `get_user_profile`
- Skills：`ai-news`（mock）、`daily-quote`
- `/test` 调试页、`README`、`.env.example`

---

## 使用说明

- 每次合并或推 main 前，在本文件 **「提交记录」** 顶部的模板下追加一节。
- **TODO** 完成项改为 `[x]`，新项往下加；不必删历史提交节。

**追加模板**：

```markdown
### YYYY-MM-DD — 简短标题

**目的**：（一句）

**变更摘要**：
- ...

**已知限制**（可选）：
- ...
```
