#!/usr/bin/env bash
# 服务器一键更新：拉代码 → 构建镜像 → 后台启动/替换容器
# 用法：./deploy.sh [git 分支，默认 main]
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

BRANCH="${1:-main}"

if docker compose version &>/dev/null 2>&1; then
  COMPOSE=(docker compose)
elif command -v docker-compose &>/dev/null; then
  COMPOSE=(docker-compose)
else
  echo "错误：未找到 docker compose，请先安装 Docker Compose 插件。" >&2
  exit 1
fi

if [[ ! -f .env ]]; then
  echo "错误：缺少 .env，请先 cp .env.example .env 并填写 API_KEY、LLM 等。" >&2
  exit 1
fi

echo "==> 拉取代码 (origin/${BRANCH})"
git pull origin "$BRANCH"

echo "==> 构建并启动（--force-recreate 确保用新镜像替换旧容器）"
"${COMPOSE[@]}" up -d --build --force-recreate

echo "==> 容器状态"
"${COMPOSE[@]}" ps

if docker inspect widget-agent-server &>/dev/null; then
  echo "==> 当前容器"
  docker inspect widget-agent-server --format '  Created={{.Created}}  Image={{.Image}}'
fi

if curl -sf -o /dev/null http://127.0.0.1:8000/health 2>/dev/null; then
  echo "==> 健康检查: http://127.0.0.1:8000/health OK"
else
  echo "==> 提示: 健康检查未通过，可执行: docker logs --tail 50 widget-agent-server"
fi

echo "==> 完成。测试页: http://<服务器IP>:8000/test"
