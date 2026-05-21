# Widget Agent Server

AI 桌面任务平台后端（技术方案 v11.0 MVP）：以 **LangGraph ReAct Agent** 为核心，通过 **Skill 知识包** + **白名单 Tool** 驱动多轮 LLM 决策。

## 功能

- `POST /api/v1/agent/chat` — 统一对话入口（实时 / 预设 / Widget 定时共用）
- `POST /api/v1/agent/chat/stream` — SSE 调试 Trace + 终局 `WidgetResult`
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

测试页已默认 `local-dev-key`（与 `.env` 中 `API_KEY` 一致），直接点「发送」即可。

### 调用示例（curl）

```bash
curl -s http://127.0.0.1:8000/api/v1/skills \
  -H "X-API-Key: local-dev-key"

curl -s http://127.0.0.1:8000/api/v1/agent/chat \
  -H "Content-Type: application/json" \
  -H "X-API-Key: local-dev-key" \
  -d '{"user_id":"u1","message":"今天 AI 圈有什么大事？"}'
```

## 架构要点

| 概念 | 说明 |
|------|------|
| **Skill** | `skills/*/SKILL.md` 知识包，启动时 `SkillRegistry.scan()` |
| **Tool** | `load_skill_context` / `run_skill_script` / `get_user_profile` |
| **Agent** | `create_react_agent` + `AgentAnswer` 结构化终局输出 |
| **Trace** | 统一经 `RequestTrace.emit`，写入 `debug_trace` 与日志 |

## 目录

```
widget-agent-server/
├── app/                 # FastAPI + Agent 引擎
├── skills/              # Skill 目录（ai-news、daily-quote 等）
├── data/                # SQLite（自动创建）
├── requirements.txt
└── .env.example
```

## 环境变量（本地）

| 变量 | 作用 |
|------|------|
| `API_KEY` | 访问本后端的 `X-API-Key` |
| `LLM_MODE` | 固定 `ollama` |
| `OLLAMA_MODEL` | 本机已拉取的模型名，如 `qwen3:4b` |

上云 DeepSeek 时再改 `LLM_MODE=openai` 并配置 `OPENAI_API_KEY`（不必写进日常 `.env`）。

## 下一步（方案 Week 2）

Android 客户端 `ai-widget-app`：Retrofit + Widget + WorkManager，对接本后端。
