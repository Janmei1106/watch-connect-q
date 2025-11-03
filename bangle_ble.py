from __future__ import annotations
import asyncio
import json
from typing import AsyncIterator, Dict, Any
from bleak import BleakClient, BleakScanner, BleakError

# Nordic UART Service (NUS)
NUS_SERVICE = "6e400001-b5a3-f393-e0a9-e50e24dcca9e"
RX_UUID     = "6e400003-b5a3-f393-e0a9-e50e24dcca9e"  # Notify: watch -> host

async def _find_bangle(timeout: float = 8.0):
    """掃描並挑出 Bangle.js 或含 NUS 的裝置"""
    def _match(dev, ad):
        name = (dev.name or "")
        if name.startswith("Bangle.js"):
            return True
        uuids = set(ad.service_uuids or [])
        return NUS_SERVICE in uuids
    return await BleakScanner.find_device_by_filter(_match, timeout=timeout)

async def stream_hr_json_demo() -> AsyncIterator[Dict[str, Any]]:
    """假資料（每 500ms 一筆）"""
    import random, time
    hr, conf = 78, 95
    while True:
        hr += random.choice([-1, 0, 0, 1])
        hr = max(55, min(120, hr + random.randint(-1, 1)))
        conf = max(60, min(100, conf + random.randint(-3, 3)))
        yield {"t": int(time.time()*1000), "hr": hr, "conf": conf}
        await asyncio.sleep(0.5)

async def stream_hr_json_ble(min_conf: int = 0, reconnect_backoff: float = 3.0) -> AsyncIterator[Dict[str, Any]]:
    """
    真 BLE 串流（async generator）：
    逐筆 yield 形如 {"t":ms, "hr":bpm, "conf":0~100} 的 dict
    """
    queue: "asyncio.Queue[Dict[str, Any]]" = asyncio.Queue()
    buf = bytearray()

    async def _run_once():
        dev = await _find_bangle(timeout=8.0)
        if not dev:
            raise BleakError("找不到 Bangle.js，請喚醒手錶並靠近電腦。")
        async with BleakClient(dev) as cli:
            if not cli.is_connected:
                raise BleakError("BLE 連線建立失敗")

            def _on_notify(_: int, data: bytearray):
                nonlocal buf
                buf.extend(data)
                try:
                    while b"\n" in buf:
                        line, _, rest = buf.partition(b"\n")
                        buf = bytearray(rest)
                        if not line:
                            continue
                        try:
                            obj = json.loads(line.decode("utf-8", errors="ignore"))
                            if isinstance(obj, dict) and "t" in obj and "hr" in obj:
                                c = int(obj.get("conf", 0) or 0)
                                if c >= min_conf:
                                    queue.put_nowait(obj)
                        except json.JSONDecodeError:
                            pass
                except Exception:
                    pass

            await cli.start_notify(RX_UUID, _on_notify)

            while cli.is_connected:
                try:
                    item = await asyncio.wait_for(queue.get(), timeout=2.0)
                    # 關鍵：逐筆送出
                    yield item
                except asyncio.TimeoutError:
                    await asyncio.sleep(0.05)

    # 自動重連
    while True:
        try:
            async for obj in _run_once():
                yield obj
        except Exception as e:
            print(f"[BLE] 斷線/連線失敗：{e}，{reconnect_backoff:.1f}s 後重試…")
            await asyncio.sleep(reconnect_backoff)
