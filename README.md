# Widget Agent Server

AI 桌面任务平台后端（技术方案 v11.0 MVP）：以 **LangGraph ReAct Agent** 为核心，通过 **Skill 知识包** + **白名单 Tool** 驱动多轮 LLM 决策。

## 功能

- `POST /api/v1/widget/run` — Widget / 定时 / 一键任务（无会话，每次新 thread）
- `POST /api/v1/chat` — 多轮聊天（`session_id` + LangGraph Checkpointer）
- `GET /api/v1/chat/sessions` / `GET .../messages` / `DELETE .../sessions/{id}` — 会话同步
- `POST /api/v1/chat/stream`、`/widget/run/stream` — SSE Trace + 终局
- `GET /api/v1/skills` — Skill 元数据（name + description）
- `GET/PUT/PATCH /api/v1/user/profile` — 用户文档

## 快速开始

```bash
cd widget-agent-server
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# 本地默认已够用；换 Ollama 模型时改 OLLAMA_MODEL

uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### 浏览器测试页（推荐）

启动服务后打开：**http://127.0.0.1:8000/test**

测试页已默认 `local-dev-key`（与 `.env` 中 `API_KEY` 一致）。**基金加权**：`000979+019004` 快捷按钮；**AI HOT 快捷**：24h 精选、1h 速报、今日日报、指定日期日报；点按钮会填入带 `run_shell` / `http_request` 提示的 message，再点「发送」即可。

### 调用示例（curl）

```bash
curl -s http://127.0.0.1:8000/api/v1/skills \
  -H "X-API-Key: local-dev-key"

curl -s http://127.0.0.1:8000/api/v1/widget/run \
  -H "Content-Type: application/json" \
  -H "X-API-Key: local-dev-key" \
  -d '{"user_id":"u1","message":"今天 AI 圈有什么大事？"}'

# 基金重仓加权（fund-tracker，基金号写在 message 里）
curl -s http://127.0.0.1:8000/api/v1/widget/run \
  -H "Content-Type: application/json" \
  -H "X-API-Key: local-dev-key" \
  -d '{"user_id":"u1","message":"基金 000979,019004，按重仓加权估算今日涨跌。使用 fund-tracker Skill。"}'
```

## Widget 响应字段（`POST /api/v1/widget/run`）

终局由阶段 2 `render_card` 产出；App 解析 `WidgetResult` JSON。

| 根字段 | 说明 |
|--------|------|
| `status` | `ok` / `error` |
| `title` | 顶栏标题 |
| `template` | `list_card` \| `icon_title` \| `image_card` |
| `content` | 原文 Tab 用 Markdown（**必填**） |
| `items` | 列表类布局，最多 5 条 |
| `headline` / `subtitle` / `image_url` | 仅 `image_card` |

**template 与 items**

| template | items 每行 | 其它 |
|----------|------------|------|
| `list_card` | `icon`（`up`/`down`/空）、`title`、`value?` | — |
| `icon_title` | `icon`（`high`/`medium`/`low`/空）、`title` | 不要 `value` |
| `image_card` | 不要 `items` | `headline` 必填 |

**icon 码表**：`up`→↑ `down`→↓ `high`→‼ `medium`→! `low`/空→无。

**Chat**：`POST /api/v1/chat` 仍只返回 `title` + `content`，无 `template`（服务端内部 `chat_text` FC，App 无需处理）。

Android 展示与校验以 **ai-widget-app** 仓库内实现为准（与后端同版本联调；若有 `docs/` 协议说明以 App 侧文档为主）。

```bash
curl -s -X POST http://127.0.0.1:8000/api/v1/widget/run \
  -H "Content-Type: application/json" -H "X-API-Key: local-dev-key" \
  -d '{"user_id":"t","message":"最近一小时 AI 圈有什么重要新闻？"}' | jq '.template,.items'
```

## 架构要点

| 概念 | 说明 |
|------|------|
| **Skill** | `skills/*/SKILL.md` 知识包，启动时 `SkillRegistry.scan()` |
| **Tool** | `load_skill_context` / `http_request` / `run_shell` / `get_user_profile` |
| **Agent** | 两阶段：阶段1 ReAct 取数 → 阶段2 `render_card` 结构化终局 |
| **Trace** | 统一经 `RequestTrace.emit`，写入 `debug_trace` 与日志 |

## 目录

```
widget-agent-server/
├── app/                 # FastAPI + Agent 引擎
├── skills/              # Skill 目录（aihot、fund-tracker 等）
├── data/                # SQLite（自动创建）
├── requirements.txt
└── .env.example
```

## 环境变量

见 `.env.example`：**通用** + **本地（Ollama）** + **云端（OpenAI 兼容）** 三段；`cp .env.example .env` 后 LLM 只保留其中一段生效。

| 场景 | `LLM_MODE` | 必填 |
|------|------------|------|
| 本地 | `ollama` | `OLLAMA_MODEL`（如 `qwen3:4b`） |
| 云端 | `openai` | `OPENAI_API_KEY` |

通用：`API_KEY`（`X-API-Key`）。

## 服务器部署（Docker Compose）

项目根目录 `deploy.sh`：拉代码并重建容器。

```bash
chmod +x deploy.sh   # 首次
./deploy.sh          # 默认拉 main
```

等价于手动执行 `git pull` + `docker compose up -d --build --force-recreate`（脚本会处理 `docker-compose` 旧命令名）。

## 下一步（方案 Week 2）

Android 客户端 `ai-widget-app`：Retrofit + Widget + WorkManager，对接本后端。
