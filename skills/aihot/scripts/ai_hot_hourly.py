#!/usr/bin/env python3
"""
AI HOT 每小时新闻推送
用法: python3 ai_hot_hourly.py
"""

import json
import subprocess
import sys
from datetime import datetime, timezone, timedelta

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
BASE_URL = "https://aihot.virxact.com"

def fetch_news(since_hours=1, take=20):
    """拉取过去 N 小时的精选 AI 新闻"""
    now = datetime.now(timezone.utc)
    since = now - timedelta(hours=since_hours)
    since_str = since.strftime('%Y-%m-%dT%H:%M:%SZ')
    
    url = f"{BASE_URL}/api/public/items?mode=selected&since={since_str}&take={take}"
    
    result = subprocess.run(
        ["curl", "-s", "-H", f"User-Agent: {UA}", url],
        capture_output=True, text=True
    )
    
    if result.returncode != 0:
        print(f"ERROR: {result.stderr}")
        return None
    
    try:
        data = json.loads(result.stdout)
        return data.get("items", [])
    except json.JSONDecodeError:
        return None

def is_important(title="", summary=""):
    """判断新闻是否重要（涉及产业、产品、技术突破、市场影响等）"""
    text = ((title or "") + " " + (summary or "")).lower()
    # 重要关键词：技术/产品/市场/公司/政策
    important_kw = [
        "发布", "推出", "上线", "发布", "launch", "release",
        "突破", "upgrade", "升级", "更新",
        "融资", "并购", "收购", "invest", "fund", "acquisition",
        "政策", "监管", "regulation", "ban", "禁令",
        "财报", "revenue", "营收", "利润", "earnings",
        "发布", "model", "芯片", "chip", "gpu", "算力",
        "合作", "partner", "协议", "deal",
        "上市", "IPO", "股价", "stock",
        "部署", "deploy", "机器人", "robot", "部署",
        "计划", "plan", "战略", "战略",
    ]
    # 低价值信号：纯八卦/人事变动/一般性演讲
    noise_kw = ["任命", "辞职", "跳槽", "人事", "出席", "演讲", "获奖", "award"]
    
    has_important = any(kw in text for kw in important_kw)
    is_noise = any(kw in text for kw in noise_kw)
    
    return has_important and not is_noise

def format_news(items):
    """格式化新闻为简报（自动过滤不重要/非利好的消息）"""
    if not items:
        return None  # 没新闻
    
    # 过滤：只保留重要新闻
    important_items = [
        item for item in items
        if is_important(item.get("title", ""), item.get("summary", ""))
    ]
    
    if not important_items:
        return None  # 没有重要新闻，不推送
    
    lines = []
    lines.append(f"🤖 AI HOT 速报 ({datetime.now().strftime('%H:%M')})\n")
    
    for item in important_items:
        title = item.get("title", "")
        summary = item.get("summary", "")
        url = item.get("url", "")
        
        if len(summary) > 60:
            summary = summary[:60] + "..."
        
        lines.append(f"• {title}")
        if summary:
            lines.append(f"  {summary}")
        if url:
            lines.append(f"  {url}")
        lines.append("")
    
    return "\n".join(lines)

if __name__ == '__main__':
    items = fetch_news(since_hours=1, take=15)
    if items is None:
        print("获取失败")
        sys.exit(1)
    
    report = format_news(items)
    if report:
        print(report)
