"""
OPC-UA Industrial Gateway Dashboard
Real-time visualization of OPC-UA server, PLC data and industrial network.

Author: Wassim BELAID
Run: streamlit run dashboard/app.py
"""

import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import streamlit as st
from streamlit_autorefresh import st_autorefresh
import plotly.graph_objects as go
import plotly.express as px
from plotly.subplots import make_subplots
import pandas as pd
import numpy as np
from datetime import datetime, timedelta

from server.opcua_server import SimulatedOPCUAServer, AccessLevel
from plc_simulator.plc import PLCSimulator, PLCState

st.set_page_config(page_title="🔌 OPC-UA Gateway", page_icon="🔌", layout="wide")
st_autorefresh(interval=1000, key="opcua_refresh")

st.markdown("""
<style>
.main{background:#0a0e1a;}
.server-card{background:#141824;border-radius:10px;padding:16px;border:1px solid #1e2535;}
.node-read{color:#00cc66;}
.node-write{color:#2196F3;}
.node-alarm{color:#ff4444;}
.quality-good{color:#00cc66;font-weight:bold;}
.quality-bad{color:#ff4444;font-weight:bold;}
.quality-uncertain{color:#ff8c00;font-weight:bold;}
.plc-running{color:#00cc66;font-weight:bold;}
.plc-fault{color:#ff4444;font-weight:bold;}
.log-entry{background:#141824;border-left:3px solid #2196F3;padding:6px 10px;margin:2px 0;border-radius:0 4px 4px 0;font-family:monospace;font-size:11px;}
.log-alarm{border-left-color:#ff4444;}
.log-write{border-left-color:#FF9800;}
</style>""", unsafe_allow_html=True)

# ── Session init ──────────────────────────────────────────────────────────────
if "opcua_init" not in st.session_state:
    st.session_state.server = SimulatedOPCUAServer("opc.tcp://localhost:4840/sibea/server/")
    st.session_state.plc = PLCSimulator()
    st.session_state.tick = 0
    st.session_state.communication_log = []
    st.session_state.data_history = {eq: {"temp": [], "vib": [], "current": [], "t": []}
                                      for eq in ["E001","E002","E003","E004","E005","E006","E007","E008"]}
    st.session_state.throughput_history = []
    st.session_state.alarm_history = []

    # Add simulated clients
    st.session_state.server.add_simulated_client("SCADA_WinCC", "192.168.1.10")
    st.session_state.server.add_simulated_client("HMI_Panel_1", "192.168.1.20")
    st.session_state.server.add_simulated_client("Python_Client", "192.168.1.50")
    st.session_state.opcua_init = True

server = st.session_state.server
plc = st.session_state.plc
st.session_state.tick += 1

# ── Run PLC scan and update OPC-UA ────────────────────────────────────────────
plc_data = plc.scan()

for eq_id, data in plc_data.items():
    data["equipment_id"] = eq_id
    server.update_from_sensor_data(data)

    # Update history
    h = st.session_state.data_history[eq_id]
    h["temp"].append(data["temperature_c"])
    h["vib"].append(data["vibration_mms"])
    h["current"].append(data["current_a"])
    h["t"].append(st.session_state.tick)
    if len(h["temp"]) > 120:
        for k in h:
            h[k].pop(0)

    # Log alarms
    if data.get("high_temp_alarm") or data.get("high_vib_alarm"):
        alarm_msg = f"[ALARM] {eq_id}: {'HighTemp' if data.get('high_temp_alarm') else ''} {'HighVib' if data.get('high_vib_alarm') else ''}"
        st.session_state.alarm_history.append({
            "time": datetime.now().strftime("%H:%M:%S"),
            "equipment": eq_id,
            "message": alarm_msg,
            "severity": "HIGH",
        })

# Communication log entry
st.session_state.communication_log.append({
    "time": datetime.now().strftime("%H:%M:%S.%f")[:-3],
    "type": "DataChange",
    "count": len(plc_data) * 10,
    "message": f"Published {len(plc_data)*10} data changes to {len(server._connected_clients)} clients",
})
if len(st.session_state.communication_log) > 50:
    st.session_state.communication_log.pop(0)
if len(st.session_state.alarm_history) > 100:
    st.session_state.alarm_history.pop(0)

server_status = server.get_server_status()
plc_status = plc.get_plc_status()

# ── SIDEBAR ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("## 🔌 OPC-UA Gateway")
    st.caption("IEC 62541 Industrial Protocol")
    st.divider()

    st.subheader("🖥️ Server")
    st.markdown(f"""
    ```
    Endpoint: opc.tcp://
    localhost:4840/sibea/
    Status: ✅ {server_status['status']}
    Uptime: {server_status['uptime_str']}
    ```
    """)

    st.divider()
    st.subheader("🔧 PLC Control")
    selected_eq = st.selectbox("Equipment", list(plc_data.keys()),
                                format_func=lambda x: f"{x}")

    new_speed = st.slider("Speed Setpoint (RPM)", 0, 3000,
                          int(plc._nominals.get(selected_eq, {}).get("speed", 1480)))
    if st.button("✍️ Write Setpoint", use_container_width=True):
        plc.write_setpoint(selected_eq, "Speed_Setpoint", new_speed)
        server.write_variable(f"ns=2;s={selected_eq}.Ctrl.SpeedSetpoint", new_speed)
        st.session_state.communication_log.append({
            "time": datetime.now().strftime("%H:%M:%S.%f")[:-3],
            "type": "Write",
            "count": 1,
            "message": f"WRITE ns=2;s={selected_eq}.Ctrl.SpeedSetpoint = {new_speed} RPM",
        })
        st.toast(f"Written: {selected_eq} Speed = {new_speed} RPM", icon="✍️")

    fault_codes = {0: "None", 1: "Imbalance", 2: "Misalignment",
                   4: "Bearing Fault", 6: "Cavitation"}
    fault_sel = st.selectbox("Inject Fault", list(fault_codes.keys()),
                             format_func=lambda x: fault_codes[x])
    col_f1, col_f2 = st.columns(2)
    with col_f1:
        if st.button("💥 Inject", use_container_width=True):
            plc.inject_fault(selected_eq, fault_sel)
            st.toast(f"Fault injected: {fault_codes[fault_sel]}", icon="⚠️")
    with col_f2:
        if st.button("✅ Clear", use_container_width=True):
            plc.clear_fault(selected_eq)

    st.divider()
    st.subheader("👥 Connected Clients")
    for client in server._connected_clients:
        st.markdown(f"🟢 **{client['name']}** ({client['ip']})")

# ── HEADER ────────────────────────────────────────────────────────────────────
st.markdown("## 🔌 OPC-UA Industrial Gateway")
st.caption(f"IEC 62541 | Namespace: {server_status['namespace']} | Scan #{st.session_state.tick}")

# ── SERVER STATUS CARDS ───────────────────────────────────────────────────────
c1, c2, c3, c4, c5, c6 = st.columns(6)
c1.metric("Server Status", server_status["status"], "Online")
c2.metric("Variables", server_status["variable_count"])
c3.metric("Clients", server_status["connected_clients"])
c4.metric("Total Reads", f"{server_status['total_reads']:,}")
c5.metric("Total Writes", f"{server_status['total_writes']:,}")
c6.metric("Notifications", f"{server_status['total_notifications']:,}")

st.divider()

tab1, tab2, tab3, tab4, tab5 = st.tabs([
    "📡 Address Space", "🏭 PLC Data Blocks",
    "📈 Live Trends", "🚨 Alarms", "📋 Comm Log"
])

# ══════════════════════════════════════════════════════════════════════════════
# TAB 1: ADDRESS SPACE
# ══════════════════════════════════════════════════════════════════════════════
with tab1:
    st.subheader("🌳 OPC-UA Address Space — Node Browser")

    col_filter, col_eq = st.columns([1, 2])
    with col_filter:
        filter_type = st.selectbox("Filter by", ["All", "Process Data", "Alarms", "Control", "Status"])
    with col_eq:
        eq_filter = st.selectbox("Equipment", ["All"] + list(plc_data.keys()))

    # Get all variables
    all_vars = server.model.get_all_variables()
    var_list = []
    for node_id, var in all_vars.items():
        # Apply filters
        if eq_filter != "All" and eq_filter not in node_id:
            continue
        if filter_type == "Process Data" and any(x in node_id for x in ["Alarm", "Ctrl", "Status"]):
            continue
        if filter_type == "Alarms" and "Alarm" not in node_id:
            continue
        if filter_type == "Control" and "Ctrl" not in node_id:
            continue
        if filter_type == "Status" and "Status" not in node_id:
            continue

        quality_class = f"quality-{var.quality.lower()}" if var.quality in ["Good", "Bad", "Uncertain"] else "quality-good"
        access = "📖 R" if var.access_level == AccessLevel.READ_ONLY else "📝 RW"

        val = var.value
        if isinstance(val, float):
            val_str = f"{val:.3f}"
        elif isinstance(val, bool):
            val_str = "TRUE" if val else "FALSE"
        else:
            val_str = str(val)

        var_list.append({
            "Node ID": var.node_id,
            "Display Name": var.display_name,
            "Value": val_str,
            "Unit": var.unit,
            "Type": var.data_type.value,
            "Access": access,
            "Quality": var.quality,
            "Timestamp": var.timestamp.strftime("%H:%M:%S") if var.timestamp else "—",
        })

    var_df = pd.DataFrame(var_list)
    st.markdown(f"**{len(var_df)} nodes** in address space")
    st.dataframe(var_df, use_container_width=True, hide_index=True, height=400)

    # Variable type distribution
    col_d1, col_d2 = st.columns(2)
    with col_d1:
        type_counts = var_df["Type"].value_counts()
        fig_types = px.pie(values=type_counts.values, names=type_counts.index,
                           title="Variable Data Types",
                           color_discrete_sequence=px.colors.qualitative.Set3)
        fig_types.update_layout(template="plotly_dark", height=280,
            margin=dict(l=0,r=0,t=30,b=0))
        st.plotly_chart(fig_types, use_container_width=True)

    with col_d2:
        access_counts = var_df["Access"].value_counts()
        fig_access = px.bar(x=access_counts.index, y=access_counts.values,
                            title="Access Level Distribution",
                            color_discrete_sequence=["#2196F3"])
        fig_access.update_layout(template="plotly_dark", height=280,
            margin=dict(l=0,r=0,t=30,b=0))
        st.plotly_chart(fig_access, use_container_width=True)

# ══════════════════════════════════════════════════════════════════════════════
# TAB 2: PLC DATA BLOCKS
# ══════════════════════════════════════════════════════════════════════════════
with tab2:
    st.subheader("🏭 PLC Data Blocks (Siemens S7-1500 Style)")

    plc_col1, plc_col2 = st.columns([1, 2])

    with plc_col1:
        st.markdown(f"""
        <div class="server-card">
            <h4 style="color:#aaa">PLC Status</h4>
            <p>State: <span class="plc-running">{plc_status['state']}</span></p>
            <p>Scan Count: <b style="color:white">{plc_status['scan_count']:,}</b></p>
            <p>Cycle: <b style="color:white">{plc_status['scan_cycle_ms']} ms</b></p>
            <p>Active Machines: <b style="color:white">{plc_status['active_machines']}/{plc_status['total_machines']}</b></p>
            <p>Active Alarms: <b style="color:{'#ff4444' if plc_status['total_alarms'] > 0 else '#00cc66'}">{plc_status['total_alarms']}</b></p>
        </div>
        """, unsafe_allow_html=True)

        db_select = st.selectbox("View Data Block", [1, 2, 3, 4, 5],
                                  format_func=lambda x: {
                                      1: "DB1 — Production Data",
                                      2: "DB2 — Process Measurements",
                                      3: "DB3 — Alarms & Faults",
                                      4: "DB4 — Maintenance Data",
                                      5: "DB5 — Control Setpoints",
                                  }[x])

    with plc_col2:
        db_snapshot = plc.get_db_snapshot(db_select)
        if db_snapshot:
            st.markdown(f"**{db_snapshot['db_name']}** — {len(db_snapshot['variables'])} variables")

            db_rows = []
            for var_name, value in db_snapshot["variables"].items():
                if isinstance(value, float):
                    val_str = f"{value:.3f}"
                elif isinstance(value, bool):
                    val_str = "TRUE ✅" if value else "FALSE"
                else:
                    val_str = str(value)

                db_rows.append({"Variable": var_name, "Value": val_str})

            db_df = pd.DataFrame(db_rows)
            st.dataframe(db_df, use_container_width=True, hide_index=True, height=380)

    # Machine data overview table
    st.subheader("📊 All Machines — Current Process Values")
    machine_rows = []
    for eq_id, data in plc_data.items():
        alarm = "🔴 FAULT" if data.get("fault_active") else ("🟡 ALARM" if data.get("high_temp_alarm") or data.get("high_vib_alarm") else "🟢 OK")
        machine_rows.append({
            "Equipment": eq_id,
            "Temp (°C)": data["temperature_c"],
            "Vib (mm/s)": data["vibration_mms"],
            "Current (A)": data["current_a"],
            "Speed (RPM)": data["speed_rpm"],
            "Power (kW)": data["power_kw"],
            "Pressure (bar)": data.get("pressure_bar", 0),
            "Degradation (%)": data["degradation_pct"],
            "Status": alarm,
        })

    machines_df = pd.DataFrame(machine_rows)
    st.dataframe(machines_df, use_container_width=True, hide_index=True)

# ══════════════════════════════════════════════════════════════════════════════
# TAB 3: LIVE TRENDS
# ══════════════════════════════════════════════════════════════════════════════
with tab3:
    st.subheader("📈 Real-Time Process Trends (via OPC-UA Subscription)")

    trend_eq = st.multiselect("Select equipment", list(plc_data.keys()),
                               default=["E001", "E004"])
    trend_var = st.selectbox("Variable", ["temperature_c", "vibration_mms", "current_a", "speed_rpm"],
                              format_func=lambda x: {"temperature_c": "Temperature (°C)",
                                                     "vibration_mms": "Vibration (mm/s)",
                                                     "current_a": "Current (A)",
                                                     "speed_rpm": "Speed (RPM)"}[x])

    if trend_eq:
        fig_trend = go.Figure()
        colors = ["#cc0000", "#2196F3", "#FF9800", "#9C27B0", "#00cc66",
                  "#ff4444", "#00bcd4", "#ffcc00"]

        for i, eq_id in enumerate(trend_eq):
            h = st.session_state.data_history.get(eq_id, {})
            y_data = h.get(trend_var.replace("_mms", "").replace("_c", "").replace("_a", "").replace("_rpm", ""), [])

            key_map = {"temperature_c": "temp", "vibration_mms": "vib",
                       "current_a": "current", "speed_rpm": "t"}
            y_key = key_map.get(trend_var, "temp")
            y_data = h.get(y_key, [])
            x_data = list(range(len(y_data)))

            if y_data:
                fig_trend.add_trace(go.Scatter(
                    x=x_data, y=y_data, mode="lines",
                    name=eq_id, line=dict(color=colors[i % len(colors)], width=2),
                ))

        # Add alarm limits
        limits = {"temperature_c": (100, "High Temp Limit"), "vibration_mms": (4.5, "ISO Zone C")}
        if trend_var in limits:
            lim_val, lim_name = limits[trend_var]
            fig_trend.add_hline(y=lim_val, line_dash="dash", line_color="orange",
                                annotation_text=lim_name)

        fig_trend.update_layout(template="plotly_dark", height=350,
            margin=dict(l=0,r=0,t=10,b=0),
            xaxis_title="Samples (OPC-UA subscription)", yaxis_title=trend_var)
        st.plotly_chart(fig_trend, use_container_width=True)

    # Multi-variable subplot
    st.subheader("📊 Multi-Variable View — Single Equipment")
    multi_eq = st.selectbox("Equipment for detail", list(plc_data.keys()), key="multi_eq")
    h = st.session_state.data_history.get(multi_eq, {})

    if h.get("temp"):
        fig_multi = make_subplots(rows=2, cols=2,
            subplot_titles=["Temperature (°C)", "Vibration (mm/s)",
                            "Current (A)", "Speed (RPM)"],
            vertical_spacing=0.15)

        for (key, row, col, color) in [
            ("temp", 1, 1, "#FF9800"), ("vib", 1, 2, "#cc0000"),
            ("current", 2, 1, "#2196F3"), ("t", 2, 2, "#9C27B0"),
        ]:
            data_arr = h.get(key, [])
            if data_arr and key != "t":
                fig_multi.add_trace(go.Scatter(y=data_arr, mode="lines",
                    line=dict(color=color, width=1.5), showlegend=False), row=row, col=col)
                fig_multi.add_trace(go.Scatter(
                    y=pd.Series(data_arr).rolling(10).mean().values,
                    mode="lines", line=dict(color="white", width=1, dash="dot"),
                    showlegend=False), row=row, col=col)

        # Speed separately
        speed_data = [plc_data.get(multi_eq, {}).get("speed_rpm", 0)]
        fig_multi.add_trace(go.Scatter(y=h.get("t", []), mode="lines",
            line=dict(color="#9C27B0", width=1.5), showlegend=False), row=2, col=2)

        fig_multi.update_layout(template="plotly_dark", height=380,
            margin=dict(l=0,r=0,t=30,b=0))
        st.plotly_chart(fig_multi, use_container_width=True)

# ══════════════════════════════════════════════════════════════════════════════
# TAB 4: ALARMS
# ══════════════════════════════════════════════════════════════════════════════
with tab4:
    st.subheader("🚨 OPC-UA Alarm & Event System (IEC 62541-9)")

    # Current alarms
    col_al1, col_al2 = st.columns([1, 1])
    with col_al1:
        st.markdown("#### Active Alarms")
        active_count = 0
        for eq_id, data in plc_data.items():
            if data.get("high_temp_alarm"):
                st.markdown(f'<div class="log-entry log-alarm">🌡️ <b>{eq_id}</b> HIGH TEMPERATURE — {data["temperature_c"]:.1f}°C</div>', unsafe_allow_html=True)
                active_count += 1
            if data.get("high_vib_alarm"):
                st.markdown(f'<div class="log-entry log-alarm">📳 <b>{eq_id}</b> HIGH VIBRATION — {data["vibration_mms"]:.2f} mm/s (ISO Zone C)</div>', unsafe_allow_html=True)
                active_count += 1
            if data.get("fault_active"):
                fault_names = {1: "Imbalance", 2: "Misalignment", 4: "Bearing Fault", 6: "Cavitation"}
                fname = fault_names.get(data["fault_code"], f"Code {data['fault_code']}")
                st.markdown(f'<div class="log-entry log-alarm">⚠️ <b>{eq_id}</b> FAULT: {fname}</div>', unsafe_allow_html=True)
                active_count += 1

        if active_count == 0:
            st.success("✅ No active alarms")

    with col_al2:
        st.markdown("#### Alarm History")
        for alarm in reversed(st.session_state.alarm_history[-15:]):
            st.markdown(
                f'<div class="log-entry log-alarm"><b>{alarm["time"]}</b> [{alarm["equipment"]}] {alarm["message"]}</div>',
                unsafe_allow_html=True
            )

    # Alarm statistics
    if st.session_state.alarm_history:
        st.subheader("📊 Alarm Statistics")
        alarm_df = pd.DataFrame(st.session_state.alarm_history)
        by_eq = alarm_df.groupby("equipment").size().reset_index(columns=["count"])
        by_eq.columns = ["Equipment", "Alarm Count"]
        fig_alm = px.bar(by_eq, x="Equipment", y="Alarm Count",
                         color="Alarm Count", color_continuous_scale="Reds",
                         title="Alarms by Equipment")
        fig_alm.update_layout(template="plotly_dark", height=280,
            margin=dict(l=0,r=0,t=30,b=0))
        st.plotly_chart(fig_alm, use_container_width=True)

# ══════════════════════════════════════════════════════════════════════════════
# TAB 5: COMMUNICATION LOG
# ══════════════════════════════════════════════════════════════════════════════
with tab5:
    st.subheader("📋 OPC-UA Communication Log")

    col_log1, col_log2 = st.columns([2, 1])

    with col_log1:
        st.markdown("#### Live Communication Stream")
        for entry in reversed(st.session_state.communication_log[-20:]):
            css = "log-write" if entry["type"] == "Write" else "log-entry"
            icon = "✍️" if entry["type"] == "Write" else "📡"
            st.markdown(
                f'<div class="{css}">{icon} <b>{entry["time"]}</b> [{entry["type"]}] {entry["message"]}</div>',
                unsafe_allow_html=True
            )

    with col_log2:
        st.markdown("#### Protocol Statistics")
        st.markdown(f"""
        <div class="server-card">
            <p>🔌 <b>Endpoint:</b></p>
            <code style="font-size:10px">opc.tcp://localhost:4840/</code>
            <hr style="border-color:#1e2535">
            <p>📊 <b>Session Stats:</b></p>
            <p>Total Reads: <b style="color:white">{server_status['total_reads']:,}</b></p>
            <p>Total Writes: <b style="color:white">{server_status['total_writes']:,}</b></p>
            <p>Notifications: <b style="color:white">{server_status['total_notifications']:,}</b></p>
            <hr style="border-color:#1e2535">
            <p>🔐 <b>Security:</b></p>
            <p>Mode: <b style="color:#00cc66">SignAndEncrypt</b></p>
            <p>Policy: <b style="color:white">Basic256Sha256</b></p>
            <p>Auth: <b style="color:white">Username/Password</b></p>
            <hr style="border-color:#1e2535">
            <p>🌐 <b>Namespace:</b></p>
            <p style="font-size:10px">urn:sibea.industrial.plant:opcua</p>
        </div>
        """, unsafe_allow_html=True)

        # Throughput chart
        st.session_state.throughput_history.append(server_status["total_notifications"])
        if len(st.session_state.throughput_history) > 60:
            st.session_state.throughput_history.pop(0)

        fig_thr = go.Figure(go.Scatter(
            y=np.diff(st.session_state.throughput_history).tolist()
              if len(st.session_state.throughput_history) > 1 else [0],
            mode="lines+markers",
            line=dict(color="#2196F3", width=2),
            fill="tozeroy", fillcolor="rgba(33,150,243,0.1)",
            marker=dict(size=4),
        ))
        fig_thr.update_layout(template="plotly_dark", height=180,
            margin=dict(l=0,r=0,t=0,b=0),
            title="Notification Throughput",
            yaxis_title="notifications/s",
            showlegend=False)
        st.plotly_chart(fig_thr, use_container_width=True)
