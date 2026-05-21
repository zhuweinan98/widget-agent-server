#!/usr/bin/env python3
"""
AI HOT 每日新闻推送
用法: python3 ai_hot_daily.py
"""

import json
import subprocess
import sys
from datetime import datetime, timezone, timedelta

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
BASE_URL = "https://aihot.virxact.com"

def fetch_news(since_hours=24, take=20):
    """拉取过去 N 小时的精选 AI 新闻"""
    # 计算 since 时间
    now = datetime.now(timezone.utc)
    since = now - timedelta(hours=since_hours)
    since_str = since.strftime('%Y-%m-%dT%H:%M:%SZ')
    
    url = f"{BASE_URL}/api/public/items?mode=selected&since={since_str}&take={take}"
    
    result = subprocess.run(
        ["curl", "-s", "-H", f"User-Agent: {UA}", url],
        capture_output=True, text=True
    )
    
    if result.returncode != 0:
        print(f"ERROR: curl failed: {result.stderr}")
        return None
    
    try:
        data = json.loads(result.stdout)
        return data.get("items", [])
    except json.JSONDecodeError:
        print(f"ERROR: JSON parse failed: {result.stdout[:200]}")
        return None

def format_news(items):
    """格式化新闻为中文简报"""
    if not items:
        return "今日暂无精选 AI 动态，休息日？"
    
    lines = []
    lines.append(f"🤖 AI HOT 每日简报 ({datetime.now().strftime('%m/%d')})\n")
    lines.append(f"过去 24 小时共 {len(items)} 条精选动态：\n")
    
    # 按类别分组
    categories = {
        "ai-products": "🚀 产品/模型",
        "industry": "📊 行业动态",
        "tip": "💡 技巧/教程",
        "research": "🔬 论文/研究",
    }
    
    grouped = {}
    for item in items:
        cat = item.get("category", "other")
        if cat not in grouped:
            grouped[cat] = []
        grouped[cat].append(item)
    
    for cat_key, cat_name in categories.items():
        if cat_key not in grouped:
            continue
        
        lines.append(f"── {cat_name} ──")
        for item in grouped[cat_key]:
            title = item.get("title", "无标题")
            summary = item.get("summary", "")
            url = item.get("url", "")
            
            # 截断摘要
            if len(summary) > 80:
                summary = summary[:80] + "..."
            
            lines.append(f"• {title}")
            if summary:
                lines.append(f"  {summary}")
            if url:
                lines.append(f"  {url}")
            lines.append("")
    
    # 其他未分组的
    for cat_key, cat_items in grouped.items():
        if cat_key in categories:
            continue
        lines.append(f"── 其他 ──")
        for item in cat_items:
            title = item.get("title", "无标题")
            lines.append(f"• {title}")
            lines.append("")
    
    return "\n".join(lines)

def main():
    items = fetch_news(since_hours=24, take=20)
    if items is None:
        print("获取新闻失败")
        sys.exit(1)
    
    report = format_news(items)
    print(report)

if __name__ == '__main__':
    main()
