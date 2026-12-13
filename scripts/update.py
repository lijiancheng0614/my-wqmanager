#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
GitHub Action 每日拉取你自己的 WQ 数据，写入 data/history.json 和 data/history.js。

数据源：wqmanager.icu 的 API（它的后端每天把 WQ 官方顾问榜单快照存库）。
只保存你一个账号的数据，不存其他用户。

设计要点（针对数据源偶发 522/超时的容错）：
  1. 所有请求带指数退避重试（默认 5 次：2/4/8/16/32 秒 + 随机抖动）
  2. 合并式写入：新数据按 record_date 覆盖同日记录，但保留本地已有历史，
     避免某次 API 返回残缺数据时把历史冲掉
  3. 数据源彻底不可用时：优雅跳过（exit 0，不写文件），让 Action 保持绿色，
     等下一次定时再试；不会误报失败

用法：
  python3 scripts/update.py JL18516
  WQ_USER=JL18516 python3 scripts/update.py
  MAX_RETRIES=8 RETRY_BASE=3 python3 scripts/update.py   # 调整重试策略
"""
import os
import sys
import json
import time
import random
import datetime
from pathlib import Path

try:
    import requests
except ImportError:
    print("需要 requests: pip install requests")
    sys.exit(1)

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
API = "https://wqmanager.icu/api/v1"

WQ_USER = os.environ.get("WQ_USER") or (sys.argv[1] if len(sys.argv) > 1 else "JL18516")
DAYS = int(os.environ.get("FETCH_DAYS", "730"))
MAX_RETRIES = int(os.environ.get("MAX_RETRIES", "5"))
RETRY_BASE = float(os.environ.get("RETRY_BASE", "2"))

# 这些状态码视为"暂时性故障"，值得重试
RETRY_STATUS = {408, 425, 429, 500, 502, 503, 504, 520, 521, 522, 523, 524}


def log(msg):
    print(f"[{datetime.datetime.now():%Y-%m-%d %H:%M:%S}] {msg}", flush=True)


def request_retry(session, method, url, **kwargs):
    """带指数退避的请求；返回 Response 或 None（彻底失败）。"""
    last = ""
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            r = session.request(method, url, timeout=(10, 40), **kwargs)
            if 200 <= r.status_code < 300:
                if attempt > 1:
                    log(f"  第 {attempt} 次尝试成功")
                return r
            last = f"HTTP {r.status_code}"
            if r.status_code in RETRY_STATUS:
                wait = RETRY_BASE ** (attempt - 1) + random.uniform(0, 1)
                log(f"  {last}（暂时性故障），{wait:.1f}s 后重试 [{attempt}/{MAX_RETRIES}]")
                if attempt < MAX_RETRIES:
                    time.sleep(wait)
                continue
            # 其它 4xx（如 401）不重试
            log(f"  {last}（非暂时性故障），不重试")
            return r
        except requests.exceptions.RequestException as e:
            last = f"{type(e).__name__}: {e}"
            wait = RETRY_BASE ** (attempt - 1) + random.uniform(0, 1)
            log(f"  请求异常 {last}，{wait:.1f}s 后重试 [{attempt}/{MAX_RETRIES}]")
            if attempt < MAX_RETRIES:
                time.sleep(wait)
    log(f"  请求彻底失败：{last}")
    return None


def load_existing():
    """读取已有的 history.json，返回 (records, out) 或 ([], None)。"""
    p = DATA_DIR / "history.json"
    if not p.exists():
        return [], None
    try:
        out = json.loads(p.read_text(encoding="utf-8"))
        return out.get("history", []), out
    except Exception as e:
        log(f"  读取已有数据失败（将忽略）: {e}")
        return [], None


def merge_by_date(old, new, key):
    """按日期键合并：新记录覆盖同日旧记录，保留旧记录，追加全新日期。"""
    idx = {x.get(key): i for i, x in enumerate(old) if x.get(key)}
    added = 0
    for rec in new:
        d = rec.get(key)
        if not d:
            continue
        if d in idx:
            old[idx[d]] = rec          # 更新同日
        else:
            old.append(rec)            # 新增
            idx[d] = len(old) - 1
            added += 1
    old.sort(key=lambda x: x.get(key) or "")
    return old, added


def main():
    session = requests.Session()
    session.headers.update({
        "accept": "application/json;version=2.0",
        "content-type": "application/json",
        "origin": "https://platform.worldquantbrain.com",
        "referer": "https://platform.worldquantbrain.com/",
        "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                      "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/154.0.0.0 Safari/537.36",
    })

    log(f"开始拉取 {WQ_USER}（重试上限 {MAX_RETRIES} 次）")

    # 1) 登录
    r = request_retry(session, "POST", API + "/auth/login", json={"wq_id": WQ_USER})
    if r is None or not (200 <= r.status_code < 300):
        log("⚠️ 登录接口不可用，本次跳过更新（保留已有数据）")
        return 0
    try:
        token = r.json().get("access_token")
    except Exception:
        token = None
    if not token:
        log(f"⚠️ 登录未返回 token，本次跳过。响应: {r.text[:200]}")
        return 0
    session.headers["Authorization"] = "Bearer " + token

    # 2) 拉取历史与季度指标
    r = request_retry(session, "GET", f"{API}/user/profile/history?limit_days={DAYS}")
    if r is None or not (200 <= r.status_code < 300):
        log("⚠️ 历史接口不可用，本次跳过更新（保留已有数据）")
        return 0
    try:
        records = r.json().get("data", [])
    except Exception:
        records = []

    r2 = request_retry(session, "GET", f"{API}/leaderboard/user-metric-trends?user={WQ_USER}")
    metric = {}
    if r2 is not None and 200 <= r2.status_code < 300:
        try:
            metric = r2.json()
        except Exception:
            metric = {}
    else:
        log("  季度指标接口不可用，本次仅更新每日历史")

    if not records:
        log("⚠️ 历史接口返回空数据，疑似异常，本次跳过（不覆盖已有数据）")
        return 0

    # 3) 合并写入（保护已有历史）
    existing, prev_out = load_existing()
    merged, added = merge_by_date(list(existing), records, "record_date")
    if len(merged) < len(existing):
        log("⚠️ 合并后记录数反而减少，异常，本次跳过")
        return 0

    # 季度指标也做合并
    metric_trend = merge_by_date(
        list((prev_out or {}).get("metric_trend", [])),
        metric.get("value_factor_trend", []),
        "update_date",
    )[0]
    combined_trend = merge_by_date(
        list((prev_out or {}).get("combined_trend", [])),
        metric.get("combined_trend", []),
        "update_date",
    )[0]

    out = {
        "user": WQ_USER,
        "updated_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "source": "wqmanager.icu",
        "history": merged,
        "metric_trend": metric_trend,
        "combined_trend": combined_trend,
    }

    DATA_DIR.mkdir(exist_ok=True)
    (DATA_DIR / "history.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    (DATA_DIR / "history.js").write_text(
        "window.WQ_DATA = " + json.dumps(out, ensure_ascii=False, separators=(",", ":")) + ";\n",
        encoding="utf-8")

    last = merged[-1]
    log(f"✅ 完成：共 {len(merged)} 条（新增/更新 {added} 条），最新 {last['record_date']}: "
        f"weight={last.get('weight_factor')}, vf={last.get('value_factor')}, "
        f"osmosis={last.get('daily_osmosis_rank')}")
    log(f"   季度指标 {len(metric_trend)} 期，Combined {len(combined_trend)} 期")
    return 0


if __name__ == "__main__":
    sys.exit(main())
