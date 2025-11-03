"""
features.py — 之後會放 HRV/特徵計算實作（第 2 步會補上正式版本）

這個檔先提供安全的 stub，讓 runner.py 可以先 import 不會壞掉。
"""


from __future__ import annotations

from typing import Iterable, List, Dict, Any, Optional

import math
import statistics as stats


def compute_rmssd(rr_intervals_ms: Iterable[float]) -> Optional[float]:
    """
    粗略版 RMSSD 計算（給開發期先跑得動；第 2 步會換成正式計算）
    參數: rr_intervals_ms — 連續 RR 間期（毫秒）
    回傳: RMSSD（毫秒）；若資料不足回傳 None
    """
    seq: List[float] = list(rr_intervals_ms)
    if len(seq) < 2:
        return None
    diffs = [(seq[i+1]-seq[i]) for i in range(len(seq)-1)]
    squares = [d*d for d in diffs]
    mean_square = sum(squares)/len(squares)
    return math.sqrt(mean_square)


def compute_score(hr: Optional[float], rmssd_ms: Optional[float]) -> Optional[float]:
    """
    先給一個暫時性的 0~1 分數，日後用你指定的模型取代。
    """
    if hr is None or rmssd_ms is None:
        return None
    # 假設 HR 偏高、RMSSD 偏低 → 分數高（較緊張），僅暫時用於 Demo。
    # 做 min-max 壓縮避免極端值（簡單線性壓縮）
    hr_norm = min(max((hr - 50) / 70.0, 0.0), 1.0)      # 約 50~120 bpm
    rmssd_norm = 1.0 - min(max((rmssd_ms - 10) / 80.0, 0.0), 1.0)  # 10~90 ms
    score = 0.6*hr_norm + 0.4*rmssd_norm
    return round(score, 2)


def summarize_window(samples: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    給定一個時間窗樣本（每筆至少包含 {"t": ms, "hr": bpm}），回傳摘要（HR 平均、RMSSD、Score）。
    第 2 步會把 RR 的取得/轉換邏輯補齊；這裡先用 HR 近似推個 RR 供 Demo。
    """
    if not samples:
        return {"hr": None, "rmssd": None, "score": None}
    hrs = [s.get("hr") for s in samples if s.get("hr") is not None]
    hr_avg = round(stats.mean(hrs), 1) if hrs else None

    # 粗估 RR（ms）= 60000 / HR（bpm），僅作為先行版本
    rr_seq = []
    for h in hrs:
        if h and h > 0:
            rr_seq.append(60000.0/float(h))
    rmssd = compute_rmssd(rr_seq) if len(rr_seq) >= 2 else None
    score = compute_score(hr_avg, rmssd if rmssd is not None else None)
    return {"hr": hr_avg, "rmssd": round(rmssd,1) if rmssd is not None else None, "score": score}


