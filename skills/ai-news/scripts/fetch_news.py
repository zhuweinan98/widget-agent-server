#!/usr/bin/env python3
"""MVP：返回模拟 AI 新闻 JSON（无需外网）。"""

import json
from datetime import date

items = [
    {
        "title": "多模态 Agent 框架更新",
        "summary": "开源社区发布新版本，强化 tool calling 与结构化输出。",
        "url": "https://example.com/1",
        "category": "框架",
    },
    {
        "title": "端侧小模型推理优化",
        "summary": "量化与蒸馏方案在消费级 GPU 上延迟下降约 30%。",
        "url": "https://example.com/2",
        "category": "推理",
    },
    {
        "title": "AI 监管指南征求意见",
        "summary": "多国监管机构就生成式 AI 安全评估发布联合草案。",
        "url": "https://example.com/3",
        "category": "政策",
    },
]

print(
    json.dumps(
        {"date": date.today().isoformat(), "items": items},
        ensure_ascii=False,
    )
)
