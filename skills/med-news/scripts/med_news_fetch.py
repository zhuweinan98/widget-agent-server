#!/usr/bin/env python3
"""
医学新闻资讯速报 — 爬虫脚本
用法: python3 med_news_fetch.py [--dept 科室名] [--keyword 关键词]
数据源: 医学界 (yxj.org.cn) + 医脉通 (news.medlive.cn)
"""

from __future__ import annotations

import re
import sys
from datetime import datetime

import requests
from bs4 import BeautifulSoup

UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

YXJ_URL = "https://www.yxj.org.cn"
MEDLIVE_URL = "https://news.medlive.cn/all/info-progress/list.html?ver=branch"

YXJ_SKIP = (
    "登录",
    "移动端",
    "临床决策助手",
    "扫码",
    "APP",
    "中文",
    "免密码",
    "密码登录",
    "获取短信",
    "注册",
    "隐私协议",
    "医学界医生站",
    "下载医学界",
    "关注医生站",
    "泰山奖",
    "查看全部",
    "首页 课程",
    "医米调研",
    "关于",
    "医学界",
)


def fetch_yxj() -> list[dict]:
    """抓取医学界新闻"""
    try:
        r = requests.get(YXJ_URL, headers={"User-Agent": UA}, timeout=12)
        r.raise_for_status()
        soup = BeautifulSoup(r.text, "html.parser")

        news: list[dict] = []
        seen: set[str] = set()
        current_category: str | None = None

        for tag in soup.find_all(["h1", "h2", "h3", "h4", "h5", "h6"]):
            text = tag.get_text().strip()
            if text and len(text) < 20:
                current_category = text

        for tag in soup.find_all("div"):
            text = tag.get_text().strip()
            if len(text) <= 8 or len(text) >= 150:
                continue
            if any(s in text for s in YXJ_SKIP):
                continue
            if text in seen:
                continue
            seen.add(text)

            date_match = re.search(r"(\d{2}月\d{2}日|\d{4}年\d{2}月\d{2}日)", text)
            date = date_match.group(1) if date_match else ""

            news.append(
                {
                    "title": text,
                    "summary": "",
                    "date": date,
                    "source": "医学界",
                    "url": "",
                    "category": current_category or "综合",
                }
            )

        return news[:12]
    except Exception as e:
        print(f"  ❌ 医学界抓取失败: {e}", file=sys.stderr)
        return []


def fetch_medlive() -> list[dict]:
    """抓取医脉通新闻"""
    try:
        r = requests.get(MEDLIVE_URL, headers={"User-Agent": UA}, timeout=12)
        r.raise_for_status()
        soup = BeautifulSoup(r.text, "html.parser")

        news: list[dict] = []
        for a in soup.find_all("a"):
            href = a.get("href", "")
            if "info-progress/show" not in href and "info-news/show" not in href:
                continue

            text = a.get_text().strip()
            lines = [line.strip() for line in text.split("\n") if line.strip()]

            if len(lines) < 2:
                continue

            title = lines[0]
            summary = lines[1] if len(lines) > 1 else ""
            date = lines[-1] if re.match(r"\d{4}-\d{2}-\d{2}", lines[-1]) else ""

            if len(title) < 5:
                continue

            news.append(
                {
                    "title": title,
                    "summary": summary,
                    "date": date,
                    "source": "医脉通",
                    "url": f"https://news.medlive.cn{href}" if href.startswith("/") else href,
                }
            )

        return news[:12]
    except Exception as e:
        print(f"  ❌ 医脉通抓取失败: {e}", file=sys.stderr)
        return []


def filter_news(
    news_list: list[dict], dept: str | None = None, keyword: str | None = None
) -> list[dict]:
    if not dept and not keyword:
        return news_list

    filtered: list[dict] = []
    for item in news_list:
        text = (
            item.get("title", "")
            + " "
            + item.get("summary", "")
            + " "
            + item.get("category", "")
        )

        if dept and dept.lower() in text.lower():
            filtered.append(item)
        elif keyword and keyword.lower() in text.lower():
            filtered.append(item)

    return filtered


def format_report(news_list: list[dict], today_str: str) -> str:
    lines = [f"## 📋 医学新闻速报 — {today_str}\n"]

    if not news_list:
        lines.append("⚠️ 未能抓取到今日新闻，请稍后重试。")
        return "\n".join(lines)

    yxj_news = [n for n in news_list if n.get("source") == "医学界"]
    medlive_news = [n for n in news_list if n.get("source") == "医脉通"]

    if medlive_news:
        lines.append("### 🏥 医脉通（最新进展）\n")
        for i, item in enumerate(medlive_news[:8], 1):
            title = item["title"]
            summary = item.get("summary", "")
            date = item.get("date", "")
            url = item.get("url", "")

            line = f"{i}. **{title}**"
            if summary and summary != date:
                line += f"\n   {summary}"
            if date:
                line += f" ({date})"
            if url:
                line += f"\n   🔗 {url}"
            lines.append(line)

    if yxj_news:
        lines.append("")
        lines.append("### 🩺 医学界（精选）\n")

        by_category: dict[str, list[dict]] = {}
        for item in yxj_news[:10]:
            cat = item.get("category", "综合")
            by_category.setdefault(cat, []).append(item)

        for cat, items in by_category.items():
            lines.append(f"**{cat}**")
            for item in items[:4]:
                date = item.get("date", "")
                title = item["title"]
                date_suffix = f" ({date})" if date else ""
                lines.append(f"- {title}{date_suffix}")
            lines.append("")

    lines.append(
        f"> 数据来源：医脉通 + 医学界 | 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}"
    )

    return "\n".join(lines)


def main() -> None:
    dept: str | None = None
    keyword: str | None = None

    args = sys.argv[1:]
    i = 0
    while i < len(args):
        if args[i] in ("--dept", "-d") and i + 1 < len(args):
            dept = args[i + 1]
            i += 2
        elif args[i] in ("--keyword", "-k") and i + 1 < len(args):
            keyword = args[i + 1]
            i += 2
        else:
            i += 1

    today = datetime.now().strftime("%Y-%m-%d")
    print(f"🔍 正在抓取医学新闻... ({today})", file=sys.stderr)

    all_news: list[dict] = []

    print("  📡 抓取医脉通...", file=sys.stderr)
    medlive = fetch_medlive()
    all_news.extend(medlive)
    print(f"    {'✅' if medlive else '❌'} {len(medlive)} 条", file=sys.stderr)

    print("  📡 抓取医学界...", file=sys.stderr)
    yxj = fetch_yxj()
    all_news.extend(yxj)
    print(f"    {'✅' if yxj else '❌'} {len(yxj)} 条", file=sys.stderr)

    if dept or keyword:
        all_news = filter_news(all_news, dept=dept, keyword=keyword)
        print(f"  🔍 过滤后: {len(all_news)} 条", file=sys.stderr)

    seen_titles: set[str] = set()
    unique_news: list[dict] = []
    for item in all_news:
        if item["title"] not in seen_titles:
            seen_titles.add(item["title"])
            unique_news.append(item)

    print(format_report(unique_news, today))


if __name__ == "__main__":
    main()
