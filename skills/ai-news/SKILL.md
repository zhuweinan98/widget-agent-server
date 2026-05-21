---
name: ai-news
description: 获取并总结今日 AI 圈精选新闻，按用户兴趣过滤排序
---

# AI 新闻查询

## 知识说明
- 关注大模型、Agent、开源框架、融资与政策动态
- 输出使用简体中文，条目清晰，每条含标题与一句话摘要

## 若配置了动态拉数（存在 scripts/）
1. 由模型自行决定是否发起 tool_calls 执行脚本
2. 脚本返回 JSON 后，按下方格式整理为 Markdown

## 可用脚本
- `fetch_news.py`：拉取今日 AI 精选新闻（MVP 为模拟数据），无参数，返回 items JSON

## 原始数据格式
```json
{ "items": [ {"title": "...", "summary": "...", "url": "...", "category": "..."} ] }
```

## 输出规则
- 终局 AgentAnswer：title 为「今日 AI 要闻」类标题；content 为 Markdown 列表（3～5 条）
