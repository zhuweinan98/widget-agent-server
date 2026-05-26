#!/usr/bin/env python3
"""
按基金代码查询最新重仓，拉取行情，估算各基金及组合今日加权涨跌。
用法: python3 scripts/fund_report.py 000979 019004
      或 script_args="000979,019004"
"""

from __future__ import annotations

import re
import ssl
import sys
import urllib.request
from datetime import datetime

UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

ROW_RE = re.compile(
    r"<tr><td>\d+</td>"
    r"<td><a href='//quote\.eastmoney\.com/unify/r/([^']+)'[^>]*>(\d+)</a></td>"
    r"<td class='tol'><a[^>]*>([^<]+)</a></td>"
    r".*?"
    r"<td class='tor'>([\d.]+)%</td>",
    re.DOTALL,
)
FUND_NAME_RE = re.compile(
    r"<a title='([^']+)' href='http://fund\.eastmoney\.com/(\d+)\.html'>"
)
PERIOD_RE = re.compile(r"截止至：<font class='px12'>(\d{4}-\d{2}-\d{2})</font>")


def _ssl_ctx() -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def _http_get(url: str, referer: str, encoding: str = "utf-8") -> str:
    req = urllib.request.Request(
        url, headers={"User-Agent": UA, "Referer": referer}
    )
    with urllib.request.urlopen(req, context=_ssl_ctx(), timeout=15) as resp:
        return resp.read().decode(encoding, errors="ignore")


def parse_amount(text: str) -> float | None:
    """解析持有金额：纯数字或「10万」「1.5w」。"""
    s = (text or "").strip().replace(",", "").replace("，", "")
    if not s:
        return None
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*万", s, re.IGNORECASE)
    if m:
        return float(m.group(1)) * 10_000
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*[wW]", s)
    if m:
        return float(m.group(1)) * 10_000
    if re.fullmatch(r"\d+(?:\.\d+)?", s):
        v = float(s)
        return v if v > 0 else None
    return None


def parse_fund_entries(argv: list[str]) -> list[tuple[str, float | None]]:
    """
    从命令行解析 (基金代码, 持有金额可选)。
    支持：
      - 000979_100000 或 000979-10万（单参数）
      - 000979 100000（代码与金额相邻两参数）
      - 仅 000979（无金额 → 组合层等权）
    """
    raw: list[tuple[str, float | None]] = []
    i = 0
    while i < len(argv):
        arg = argv[i].strip()
        i += 1
        if not arg:
            continue

        combo = re.match(r"^(\d{6})[_\-:\s]+(.+)$", arg)
        if combo:
            raw.append((combo.group(1), parse_amount(combo.group(2))))
            continue

        if re.fullmatch(r"\d{6}", arg):
            amount = None
            if i < len(argv):
                nxt = argv[i].strip()
                # 下一项若也是 6 位纯数字，视为下一只基金代码，避免与 100000 元混淆
                if not re.fullmatch(r"\d{6}", nxt):
                    amt = parse_amount(nxt)
                    if amt is not None:
                        amount = amt
                        i += 1
            raw.append((arg, amount))
            continue

        for part in re.split(r"[\s,，、]+", arg):
            if not re.fullmatch(r"\d{6}", part):
                continue
            raw.append((part, None))

    seen: set[str] = set()
    out: list[tuple[str, float | None]] = []
    for code, amount in raw:
        if code in seen:
            continue
        seen.add(code)
        out.append((code, amount))
    return out


def portfolio_return(
    fund_returns: dict[str, float], amounts: dict[str, float]
) -> tuple[float, str]:
    """组合收益：有齐全持有金额则金额加权，否则等权。"""
    if not fund_returns:
        return 0.0, ""
    if amounts and all(fc in amounts and amounts[fc] > 0 for fc in fund_returns):
        total = sum(amounts[fc] for fc in fund_returns)
        wavg = sum(amounts[fc] * fund_returns[fc] for fc in fund_returns) / total
        return wavg, "按持有金额加权"
    n = len(fund_returns)
    return sum(fund_returns.values()) / n, "等权平均（未提供各基持有金额）"


def em_code_to_market(em_path: str, display_code: str) -> str:
    """eastmoney unify path -> (code, market)."""
    prefix = em_path.split(".")[0] if "." in em_path else ""
    code = display_code
    if prefix == "116":
        return code.zfill(5) if len(code) < 5 else code, "hk"
    if prefix == "1":
        return code, "sh"
    if prefix == "0":
        return code, "sz"
    if code.startswith("6") or code.startswith("5"):
        return code, "sh"
    if len(code) == 5:
        return code, "hk"
    return code, "sz"


def fetch_fund_holdings(fund_code: str) -> tuple[str, str, list[dict]]:
    """返回 (基金名, 报告期, [{code, name, weight, market}, ...])"""
    referer = f"https://fundf10.eastmoney.com/jjcc_{fund_code}.html"
    year = datetime.now().year
    last_err = ""
    for y in (year, year - 1):
        for month in (12, 9, 6, 3):
            url = (
                "https://fundf10.eastmoney.com/FundArchivesDatas.aspx"
                f"?type=jjcc&code={fund_code}&topline=10&year={y}&month={month}"
            )
            try:
                text = _http_get(url, referer, encoding="utf-8")
            except Exception as e:
                last_err = str(e)
                continue
            rows = ROW_RE.findall(text)
            if not rows:
                continue
            name_m = FUND_NAME_RE.search(text)
            fund_name = name_m.group(1) if name_m else fund_code
            period_m = PERIOD_RE.search(text)
            period = period_m.group(1) if period_m else f"{y}-{month:02d}"
            holdings = []
            for em_path, disp_code, stk_name, weight_s in rows:
                code, market = em_code_to_market(em_path, disp_code)
                holdings.append(
                    {
                        "code": code,
                        "name": stk_name.strip(),
                        "weight": float(weight_s),
                        "market": market,
                    }
                )
            return fund_name, period, holdings
    raise RuntimeError(last_err or f"未获取到基金 {fund_code} 重仓数据")


def fetch_change_percent(code: str, market: str) -> float:
    try:
        if market == "hk":
            url = f"https://hq.sinajs.cn/list=hk{code}"
        else:
            prefix = "sh" if market == "sh" else "sz"
            url = f"https://hq.sinajs.cn/list={prefix}{code}"
        text = _http_get(url, "https://finance.sina.com.cn", encoding="gb2312")
        m = re.search(r'="([^"]+)"', text)
        if not m:
            return 0.0
        parts = m.group(1).split(",")
        if market == "hk" and len(parts) >= 7:
            prev, cur = float(parts[3] or 0), float(parts[6] or 0)
        elif len(parts) >= 4:
            prev, cur = float(parts[2] or 0), float(parts[3] or 0)
        else:
            return 0.0
        if prev > 0:
            return (cur - prev) / prev * 100
    except Exception:
        pass
    return 0.0


def main() -> int:
    entries = parse_fund_entries(sys.argv[1:])
    if not entries:
        print(
            "用法: python3 scripts/fund_report.py <基金代码> [持有金额] ...\n"
            "示例: python3 scripts/fund_report.py 000979 019004\n"
            "      python3 scripts/fund_report.py 000979_100000 019004_50000\n"
            "      python3 scripts/fund_report.py 000979 100000 019004 50000"
        )
        return 1

    fund_codes = [c for c, _ in entries]
    hold_amounts: dict[str, float] = {
        c: a for c, a in entries if a is not None and a > 0
    }

    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    print(f"📊 基金重仓加权估算 ({now})")
    if hold_amounts:
        parts = [f"{c}:{hold_amounts[c]:.0f}元" for c in fund_codes if c in hold_amounts]
        print(f"   你的持有（用于组合加权）: {', '.join(parts)}")
    print("=" * 52)

    change_cache: dict[tuple[str, str], float] = {}
    fund_returns: dict[str, float] = {}
    fund_meta: dict[str, dict] = {}
    stock_contribs: list[dict] = []

    for fc in fund_codes:
        try:
            fund_name, period, holdings = fetch_fund_holdings(fc)
        except Exception as e:
            print(f"\n❌ {fc}: 重仓获取失败 — {e}")
            continue

        if not holdings:
            print(f"\n❌ {fc}: 无重仓数据")
            continue

        total_w = sum(h["weight"] for h in holdings)
        weighted_sum = 0.0
        for h in holdings:
            key = (h["code"], h["market"])
            if key not in change_cache:
                change_cache[key] = fetch_change_percent(h["code"], h["market"])
            chg = change_cache[key]
            contrib = h["weight"] * chg
            weighted_sum += contrib
            stock_contribs.append(
                {
                    "fund": fc,
                    "fund_name": fund_name,
                    "code": h["code"],
                    "name": h["name"],
                    "weight": h["weight"],
                    "change": chg,
                    "contrib": contrib,
                }
            )

        est = weighted_sum / total_w if total_w > 0 else 0.0
        fund_returns[fc] = est
        fund_meta[fc] = {"name": fund_name, "period": period, "n": len(holdings)}

        print(f"\n📁 {fc} {fund_name}")
        print(f"   重仓期 {period} · Top{len(holdings)} 估算 {est:+.2f}%")
        print("   " + "-" * 44)
        for h in holdings:
            key = (h["code"], h["market"])
            chg = change_cache[key]
            emoji = "📈" if chg >= 0 else "📉"
            print(
                f"   {emoji} {h['name']:<8} {h['code']:>6} "
                f"{chg:+.2f}% × {h['weight']:.2f}%"
            )

    if not fund_returns:
        print("\n未能计算任何基金，请检查基金代码或网络。")
        return 1

    avg, avg_mode = portfolio_return(fund_returns, hold_amounts)
    print("\n" + "=" * 52)
    print("📊 汇总")
    print("-" * 52)
    for fc, ret in fund_returns.items():
        meta = fund_meta[fc]
        emoji = "📈" if ret >= 0 else "📉"
        hold = hold_amounts.get(fc)
        hold_s = f" · 持有 {hold:,.0f} 元" if hold else ""
        print(f"  {emoji} {fc} {meta['name']}: {ret:+.2f}%{hold_s}")

    print(
        f"\n💰 组合整体估算: {avg:+.2f}%（{len(fund_returns)} 只基金，{avg_mode}）"
    )

    summary: dict[str, dict] = {}
    for sc in stock_contribs:
        key = sc["code"]
        if key not in summary:
            summary[key] = {
                "name": sc["name"],
                "change": sc["change"],
                "contrib": sc["contrib"],
                "funds": [sc["fund"]],
            }
        else:
            summary[key]["contrib"] += sc["contrib"]
            if sc["fund"] not in summary[key]["funds"]:
                summary[key]["funds"].append(sc["fund"])

    details = sorted(summary.values(), key=lambda x: x["contrib"], reverse=True)
    print("\n📈 正贡献 TOP 3:")
    for d in [x for x in details if x["contrib"] > 0][:3]:
        tags = "/".join(d["funds"])
        print(
            f"  +{d['contrib']:.2f}  {d['name']} {d['change']:+.2f}% ({tags})"
        )
    print("\n📉 负贡献 TOP 3:")
    for d in [x for x in reversed(details) if x["contrib"] < 0][:3]:
        tags = "/".join(d["funds"])
        print(
            f"   {d['contrib']:.2f}  {d['name']} {d['change']:+.2f}% ({tags})"
        )

    print(f"\n🎯 综合估算: 今日组合约 {avg:+.2f}%（重仓加权粗估，非投资建议）")
    print("=" * 52)
    return 0


if __name__ == "__main__":
    sys.exit(main())
