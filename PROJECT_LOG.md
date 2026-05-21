# 项目记录（提交 & TODO）

本文件记录每次有意义提交的变更摘要与待办，便于串链路、回顾决策。  
格式：最新提交在上。

---

## TODO（当前）

平台侧补齐 **bash / curl / jq**（与 Cursor 上跑 aihot 同类能力），Skill 尽量零改动。

- [ ] 新增 `run_shell`（或等价工具）：执行 SKILL 里的 shell 命令（`UA=...`、`curl`、`jq` 管道、`date` 算 since 等）
- [ ] 安全策略：命令前缀白名单（curl / jq / date / python3）、curl URL 主机白名单、禁止 `;` / `|` 滥用与危险子命令、超时与 stdout 上限
- [ ] 运行环境：部署镜像或本机安装 `bash`、`curl`、`jq`
- [ ] 验收：aihot SKILL 可去掉「Widget Agent 接入」段，按原文 curl 示例跑通（`http_request` / `run_skill_script` 可保留作备选，非必须删）

---

## 提交记录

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
