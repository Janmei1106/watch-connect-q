import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objs as go
import asyncio
import datetime as dt
import time
from bleak import BleakClient, BleakScanner

# === Bangle.js 2 UUIDs ===
NUS_SERVICE = "6e400001-b5a3-f393-e0a9-e50e24dcca9e"
RX_UUID = "6e400003-b5a3-f393-e0a9-e50e24dcca9e"

# === Streamlit 頁面設定 ===
st.set_page_config(page_title="量子幸福曲線 QHC", page_icon="💫", layout="wide")

st.markdown("<h1 style='text-align:center;'>💓 量子幸福曲線（Quantum Happiness Curve）</h1>", unsafe_allow_html=True)
st.markdown("<p style='text-align:center;'>即時 HR / HRV / 幸福能量波 － 呼吸圈 Biofeedback 模式</p>", unsafe_allow_html=True)

placeholder = st.empty()
breath_placeholder = st.empty()

# === 儲存資料 ===
data = {"time": [], "hr": [], "rmssd": [], "score": []}

# === 模擬 QHC 波動 ===
def compute_qhc_wave(hr, score, t):
    freq = np.interp(score, [0, 1], [0.5, 2.0])  # 分數高→波動快
    amp = np.interp(score, [0, 1], [0.2, 1.0])   # 分數高→波幅大
    return amp * np.sin(freq * t * np.pi)

# === 模擬串流 (沒連錶時使用) ===
async def fake_stream():
    t = 0
    while True:
        hr = 75 + 5 * np.sin(t / 5)
        rmssd = 20 + 10 * np.sin(t / 7)
        score = np.clip((np.sin(t / 15) + 1) / 2, 0, 1)
        yield {"t": dt.datetime.now().strftime("%H:%M:%S"), "hr": hr, "rmssd": rmssd, "score": score}
        t += 1
        await asyncio.sleep(0.5)

# === BLE 串流 ===
async def ble_stream():
    dev = await BleakScanner.find_device_by_filter(lambda d, ad: (d.name or "").startswith("Bangle.js"))
    if not dev:
        st.error("❌ 找不到 Bangle.js，請確認手錶亮著並已開啟藍牙")
        return
    async with BleakClient(dev) as cli:
        queue = asyncio.Queue()
        def on_notify(_, data: bytearray):
            try:
                txt = data.decode("utf-8").strip()
                if txt.startswith("{"):
                    obj = eval(txt)
                    queue.put_nowait(obj)
            except Exception:
                pass
        await cli.start_notify(RX_UUID, on_notify)
        while True:
            msg = await queue.get()
            if "hr" in msg:
                yield {
                    "t": dt.datetime.now().strftime("%H:%M:%S"),
                    "hr": msg.get("hr", 0),
                    "rmssd": 20,  # 模擬值
                    "score": min(msg.get("hr", 0) / 120, 1.0) if msg.get("hr", 0) else 0
                }

# === 呼吸圈動畫 ===
def render_breath_circle(score):
    if score is None:
        score = 0
    # 呼吸速度 (越緊張越快)
    speed = np.interp(score, [0, 1], [5.0, 1.5])
    # 顏色變化
    if score == 0:
        color = "#555555"
    elif score < 0.4:
        color = "#6EC5FF"  # 放鬆：藍
    elif score < 0.7:
        color = "#FFD166"  # 中度：黃
    else:
        color = "#EF476F"  # 緊張：紅
    # 動態圓大小（利用 CSS + sine wave）
    t = time.time()
    radius = 80 + 40 * np.sin(t * (2*np.pi/speed))
    html = f"""
    <div style='text-align:center; margin-top:40px;'>
        <div style="
            width:{radius}px;
            height:{radius}px;
            border-radius:50%;
            background:{color};
            margin:auto;
            box-shadow:0 0 30px {color};
            transition: all 0.3s ease;
        "></div>
        <p style='color:{color}; font-size:18px; margin-top:10px;'>
            { '放鬆呼吸中…' if score < 0.4 else '穩定調整中…' if score < 0.7 else '深呼吸，放鬆自己…' }
        </p>
    </div>
    """
    return html

# === 主程式 ===
async def main(use_ble=False):
    stream = ble_stream() if use_ble else fake_stream()
    async for s in stream:
        data["time"].append(s["t"])
        data["hr"].append(s["hr"])
        data["rmssd"].append(s["rmssd"])
        data["score"].append(s["score"])
        if len(data["time"]) > 200:
            for k in data.keys():
                data[k] = data[k][-200:]

        df = pd.DataFrame(data)
        t_idx = np.arange(len(df))
        qhc_wave = compute_qhc_wave(df["hr"].values, df["score"].values, t_idx)

        # 背景顏色
        color = "rgba(255,120,120,0.1)" if df["score"].iloc[-1] > 0.6 else "rgba(120,180,255,0.1)"

        with placeholder.container():
            st.markdown(f"<h2 style='text-align:center;'>🩺 HR: {df['hr'].iloc[-1]:.1f} bpm ｜ RMSSD: {df['rmssd'].iloc[-1]:.1f} ms ｜ Score: {df['score'].iloc[-1]:.2f}</h2>", unsafe_allow_html=True)
            col1, col2 = st.columns(2)
            with col1:
                fig = go.Figure()
                fig.add_trace(go.Scatter(x=df["time"], y=df["hr"], mode="lines", name="Heart Rate (HR)", line=dict(color="red")))
                fig.add_trace(go.Scatter(x=df["time"], y=df["rmssd"], mode="lines", name="HRV (RMSSD)", line=dict(color="green")))
                fig.update_layout(title="💓 即時 HR / HRV 變化", template="plotly_dark", height=350, plot_bgcolor=color)
                st.plotly_chart(fig, use_container_width=True)
            with col2:
                fig2 = go.Figure()
                fig2.add_trace(go.Scatter(y=qhc_wave, mode="lines", name="Quantum Happiness Curve", line=dict(color="cyan")))
                fig2.update_layout(title="🌊 QHC 幸福能量波", template="plotly_dark", height=350, plot_bgcolor=color, yaxis_range=[-1.2, 1.2])
                st.plotly_chart(fig2, use_container_width=True)

        # 呼吸圈
        with breath_placeholder.container():
            st.markdown(render_breath_circle(df["score"].iloc[-1]), unsafe_allow_html=True)

        await asyncio.sleep(0.5)

# === 啟動 ===
if __name__ == "__main__":
    st.sidebar.header("設定")
    use_ble = st.sidebar.checkbox("使用真錶（Bangle.js 2）", value=False)
    st.sidebar.info("若未勾選，系統會以模擬資料展示。")
    asyncio.run(main(use_ble))
