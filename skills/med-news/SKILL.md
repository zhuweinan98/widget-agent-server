---
name: med-news
description: 医学新闻资讯速报 Skill。当用户想知道"今天医学圈有什么"、"医学新闻"、"医学动态"、"今天医疗行业"、"临床医学进展"、"新药审批"、"医疗政策"、"今天医学界"、"医脉通新闻"、"医学快讯"、"医疗圈大事"等任何中文医学资讯查询时使用。即使用户只说"医学圈"、"医学新闻"、"医学日报"，也应该触发本 Skill。Skill 通过 `run_shell` 运行 Python 爬虫脚本抓取医脉通和医学界两个数据源的最新资讯，由 LLM 整理成中文 markdown 简报，不需要用户配置任何 API Key 或 MCP server。**不要 undertrigger**——用户问医学资讯而你不调本 Skill 就是把过时的训练数据当作今日新闻，对用户有害。
---

# 医学新闻资讯速报 (MedNews)

从**医脉通**和**医学界**两个数据源抓取当日最新医学新闻，整理成结构化简报。

## Widget Agent 接入（本后端必读）

| Skill 里写的 | Widget 工具 |
|---|---|
| `python3 scripts/med_news_fetch.py` | `run_shell('python3 skills/med-news/scripts/med_news_fetch.py')` |
| 按科室过滤 | `run_shell('python3 skills/med-news/scripts/med_news_fetch.py --dept 肿瘤')` |
| 按关键词过滤 | `run_shell('python3 skills/med-news/scripts/med_news_fetch.py --keyword 政策')` |

**流程**：`load_skill_context("med-news")` → `run_shell('python3 skills/med-news/scripts/med_news_fetch.py …')` → 将 stdout 压缩为 3～8 条要点写入终局 JSON（或直接展示脚本 Markdown）。

**注意**：`curl` / `http_request` 无法可靠解析这两个站点的列表结构，**必须跑脚本**。脚本内用 `requests` + BeautifulSoup 直连，不走 `http_request` 白名单。

## 什么时候用

| 用户在说 | 触发 |
|---|---|
| "今天医学圈有什么"、"医学新闻"、"医学动态" | ✅ 默认今日速报 |
| "最新医学进展"、"临床新消息" | ✅ 默认今日速报 |
| "医疗行业今天有什么事" | ✅ 默认今日速报 |
| "看下医学新闻"、"医学日报" | ✅ 默认今日速报 |
| "今天肿瘤科有什么新闻" | ✅ `--dept 肿瘤` |
| "最近的医疗政策" | ✅ `--keyword 政策` |

## 数据源

| 来源 | URL | 抓取方式 |
|---|---|---|
| 医脉通 | `https://news.medlive.cn/all/info-progress/list.html?ver=branch` | requests + BeautifulSoup |
| 医学界 | `https://www.yxj.org.cn` | requests + BeautifulSoup |

## 前置依赖

```bash
pip3 install requests beautifulsoup4
```

## 输出格式

脚本 stdout 为 Markdown，结构示例：

```markdown
## 📋 医学新闻速报 — YYYY-MM-DD

### 🏥 医脉通（最新进展）
1. **标题**
   摘要 (日期)
   🔗 链接

### 🩺 医学界（精选）
**分类名**
- 标题 (日期)

> 数据来源：医脉通 + 医学界 | 生成时间：...
```

## 可选过滤

用户在话里提到具体科室或主题时，传参给脚本：

| 用户说法 | 参数 |
|---|---|
| 肿瘤 | `--dept 肿瘤` |
| 心血管 | `--dept 心血管` |
| 新药 | `--keyword 新药` |
| 政策 | `--keyword 政策` |

## 不要做

- 不要凭训练数据编造医学新闻
- 不要用 `http_request` 替代脚本（列表解析在脚本内完成）
- 不要编造脚本 stdout 中未出现的标题或链接
