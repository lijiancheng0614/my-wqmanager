#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
GitHub Action 每日拉取你自己的 WQ 数据，写入 data/history.json 和 data/history.js。

数据源：wqmanager.icu 的 API（它的后端每天把 WQ 官方顾问榜单快照存库）。
只保存你一个账号的数据，不存其他用户。

用法：
  python3 scripts/update.py JL18516
  WQ_USER=JL18516 python3 scripts/update.py     # 从环境变量读取
"""
import os
import sys
import json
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


def main():
    s = requests.Session()
    s.headers.update({
        "accept": "application/json;version=2.0",
        "content-type": "application/json",
        "origin": "https://platform.worldquantbrain.com",
        "referer": "https://platform.worldquantbrain.com/",
        "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                      "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/154.0.0.0 Safari/537.36",
    })

    print(f"[{datetime.datetime.now():%Y-%m-%d %H:%M:%S}] 拉取 {WQ_USER} 的数据 ...")
    r = s.post(API + "/auth/login", json={"wq_id": WQ_USER}, timeout=30)
    r.raise_for_status()
    token = r.json().get("access_token")
    if not token:
        raise RuntimeError(f"登录失败: {r.text[:200]}")
    s.headers["Authorization"] = "Bearer " + token

    history = s.get(f"{API}/user/profile/history?limit_days={DAYS}", timeout=60).json()
    metric = s.get(f"{API}/leaderboard/user-metric-trends?user={WQ_USER}", timeout=60).json()

    records = history.get("data", [])
    if not records:
        raise RuntimeError("没有拿到任何历史记录，API 可能异常")

    out = {
        "user": WQ_USER,
        "updated_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "source": "wqmanager.icu",
        "history": records,
        "metric_trend": metric.get("value_factor_trend", []),
        "combined_trend": metric.get("combined_trend", []),
    }

    DATA_DIR.mkdir(exist_ok=True)
    (DATA_DIR / "history.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    # 同时输出可直接被 <script> 引用的 JS 版本，避免 file:// 下 fetch 受限
    (DATA_DIR / "history.js").write_text(
        "window.WQ_DATA = " + json.dumps(out, ensure_ascii=False, separators=(",", ":")) + ";\n",
        encoding="utf-8")

    last = records[-1]
    print(f"[完成] {len(records)} 条记录，最新 {last['record_date']}: "
          f"weight={last.get('weight_factor')}, vf={last.get('value_factor')}, "
          f"osmosis={last.get('daily_osmosis_rank')}")
    print(f"[完成] 季度指标 {len(out['metric_trend'])} 期，Combined {len(out['combined_trend'])} 期")


if __name__ == "__main__":
    main()
