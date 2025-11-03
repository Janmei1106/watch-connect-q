from __future__ import annotations
import argparse
import asyncio
import datetime as dt
from typing import List, Dict, Any

from features import summarize_window
from bangle_ble import stream_hr_json_demo, stream_hr_json_ble


def format_row(now: dt.datetime, hr, rmssd, score, status, remain_s):
    return f"{now:%H:%M:%S}  {hr:>3}  {rmssd:>5}   {score:>4}  {status:<6}   {remain_s:>5.1f}s"


def to_status(score):
    if score is None:
        return "離腕"
    if score >= 0.8:
        return "高度緊張"
    if score >= 0.6:
        return "中度緊張"
    if score >= 0.4:
        return "輕度緊張"
    return "放鬆"


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", choices=["demo", "ble"], default="demo",
                    help="demo 使用假資料；ble 連真錶")
    ap.add_argument("--win-sec", type=int, default=60, help="特徵窗口秒數")
    ap.add_argument("--step-ms", type=int, default=500, help="螢幕更新步長（毫秒）")
    ap.add_argument("--min-conf", type=int, default=75, help="有效樣本的最低信心值（0~100）")
    ap.add_argument("--offwrist-sec", dest="offwrist_sec", type=int, default=10,
                    help="連續多少秒無有效樣本就判定離腕")
    args = ap.parse_args()

    # 為了能做離腕偵測，BLE 端先不過濾低信心（全部收進來）
    stream = stream_hr_json_demo() if args.source == "demo" else stream_hr_json_ble(min_conf=0)

    print("時間      HR  RMSSD  Score  狀態     倒數")
    window_all: List[Dict[str, Any]] = []   # 收所有樣本（含低信心），供離腕判定
    last_valid_ms: int | None = None        # 最近一次「有效樣本」(conf>=min_conf) 的時間戳
    win_ms = args.win_sec * 1000
    last_print = 0

    async for sample in stream:
        # 時間戳與基本欄位
        t_ms = int(sample.get("t") or int(dt.datetime.now().timestamp()*1000))
        sample["t"] = t_ms
        conf = int(sample.get("conf", 0) or 0)

        # 收進所有樣本視窗
        window_all.append(sample)
        t0 = t_ms - win_ms
        window_all = [s for s in window_all if int(s.get("t", 0)) >= t0]

        # 若本筆屬於有效樣本，更新最近有效時間
        if conf >= args.min_conf:
            last_valid_ms = t_ms

        # 是否到達列印時間
        if (t_ms - last_print) >= args.step_ms:
            last_print = t_ms

            # 判定離腕：最近有效樣本距今超過 offwrist-sec
            offwrist = (last_valid_ms is None) or ((t_ms - last_valid_ms) >= args.offwrist_sec * 1000)

            if offwrist:
                # 離腕：HR=0，RMSSD/Score 顯示 —
                now = dt.datetime.now()
                remain = args.win_sec if len(window_all) < 2 else max(
                    0.0, win_ms/1000 - (window_all[-1]["t"] - window_all[0]["t"])/1000
                )
                print(format_row(now, 0, "  — ", " — ", "離腕", remain))
                continue

            # 不是離腕：用「有效樣本」計算摘要
            valid_window = [s for s in window_all if int(s.get("conf", 0) or 0) >= args.min_conf]
            summary = summarize_window(valid_window)

            hr_val = summary["hr"]
            rmssd_val = summary["rmssd"]
            score_val = summary["score"]

            # 顯示用格式
            hr_show = int(round(hr_val)) if hr_val is not None else 0
            rmssd_show = f"{rmssd_val:.1f}" if rmssd_val is not None else "  — "
            score_show = f"{score_val:.2f}" if score_val is not None else " — "
            status = to_status(score_val)

            now = dt.datetime.now()
            remain = max(0.0, win_ms/1000 - (window_all[-1]["t"] - window_all[0]["t"])/1000) if len(window_all) >= 2 else float(args.win_sec)
            print(format_row(now, hr_show, rmssd_show, score_show, status, remain))


if __name__ == "__main__":
    asyncio.run(main())
