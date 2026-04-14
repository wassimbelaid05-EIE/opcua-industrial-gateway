# 🔌 OPC-UA Industrial Gateway

[![Python](https://img.shields.io/badge/Python-3.10+-blue?logo=python)](https://python.org)
[![OPC-UA](https://img.shields.io/badge/OPC--UA-IEC%2062541-orange)](https://opcfoundation.org)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.32+-red)](https://streamlit.io)
[![License](https://img.shields.io/badge/License-MIT-green)](LICENSE)

> Full **OPC-UA Industrial Gateway** implementing IEC 62541 communication between a simulated Siemens S7-1500 PLC and Python clients, with real-time monitoring dashboard.

OPC-UA is the **standard industrial protocol for Industry 4.0** in Switzerland and Europe. This project demonstrates mastery of industrial communication architecture used in SIBEA-type plants.

---

## 🏭 Industrial Context

In modern industrial plants, OPC-UA (IEC 62541) is the backbone of:
- **SCADA ↔ PLC** communication
- **MES ↔ Field devices** integration
- **Cloud ↔ Factory** connectivity (IIoT)
- **Digital Twin** data feeds

This gateway simulates the exact architecture deployed in real Swiss industrial plants (ABB, Siemens, Rockwell environments).

---

## 🏗️ Architecture

```
┌──────────────────────────────────────────────────────────────┐
│                    FIELD LEVEL                               │
│                                                              │
│  ┌─────────────────────────────────────────────────────┐    │
│  │         Siemens S7-1500 PLC (Simulated)             │    │
│  │                                                     │    │
│  │  DB1: Production Data    DB2: Process Measurements  │    │
│  │  DB3: Alarms & Faults    DB4: Maintenance Data      │    │
│  │  DB5: Control Setpoints                             │    │
│  │                                                     │    │
│  │  8 machines: Compressors, Pumps, Motors, Fans      │    │
│  └──────────────────────┬──────────────────────────────┘    │
└─────────────────────────│────────────────────────────────────┘
                          │ OPC-UA (IEC 62541)
                          │ opc.tcp://localhost:4840/
                          │ Security: SignAndEncrypt
                          │ Policy: Basic256Sha256
┌─────────────────────────│────────────────────────────────────┐
│                 SUPERVISORY LEVEL                            │
│                                                              │
│  ┌───────────────────────────────────────────────────────┐  │
│  │              OPC-UA Server                            │  │
│  │                                                       │  │
│  │  Namespace: urn:sibea.industrial.plant:opcua          │  │
│  │  100+ nodes organized hierarchically:                 │  │
│  │                                                       │  │
│  │  Plant/                                               │  │
│  │  ├── Zone_A/Compressor_E001/                          │  │
│  │  │   ├── ProcessData/ (Temperature, Vibration...)     │  │
│  │  │   ├── Alarms/ (HighTemp, HighVib, Fault)          │  │
│  │  │   └── Control/ (SpeedSetpoint, Running)           │  │
│  │  ├── Zone_B/Pump_E002/ ...                           │  │
│  │  └── Plant/ (TotalPower, ActiveAlarms)               │  │
│  └───────────────────────────────────────────────────────┘  │
│                          │                                   │
│         ┌────────────────┼────────────────┐                  │
│         ↓                ↓                ↓                  │
│  ┌────────────┐  ┌────────────┐  ┌────────────┐             │
│  │SCADA WinCC │  │ HMI Panel  │  │Python Client│            │
│  │192.168.1.10│  │192.168.1.20│  │192.168.1.50│            │
│  └────────────┘  └────────────┘  └────────────┘             │
└──────────────────────────────────────────────────────────────┘
```

---

## 🎯 Features

### OPC-UA Server (IEC 62541)
- **100+ address space nodes** organized by zone and equipment
- **Hierarchical information model** — Plant → Zone → Equipment → ProcessData/Alarms/Control
- **Data quality** — Good / Uncertain / Bad per OPC-UA specification
- **Security** — SignAndEncrypt mode, Basic256Sha256 policy
- **Multi-client** — simultaneous SCADA, HMI and Python connections
- **Subscriptions** — data change notifications at configurable rate

### PLC Simulator (Siemens S7-1500 Style)
- **5 data blocks** (DB1–DB5) with realistic variable naming
- **Physics-based process** — temperature, vibration, current, pressure
- **Fault injection** — bearing fault, imbalance, misalignment, cavitation
- **10ms scan cycle** simulation
- **Bidirectional** — speed setpoints writable from SCADA/OPC-UA

### Real-Time Dashboard
- **Address space browser** — full node list with values, quality, timestamps
- **PLC data block viewer** — inspect DB1 to DB5 live
- **Live trend charts** — multi-equipment, multi-variable
- **Alarm & event system** — active alarms, history, statistics
- **Communication log** — real-time protocol traffic monitor

---

## 📁 Project Structure

```
opcua-industrial-gateway/
├── server/
│   └── opcua_server.py       # OPC-UA server + information model (100+ nodes)
├── plc_simulator/
│   └── plc.py                # Siemens S7-1500 PLC simulator (DB1-DB5)
├── dashboard/
│   └── app.py                # Streamlit monitoring dashboard
├── client/                   # OPC-UA client (extensible)
├── config/                   # Server configuration
├── tests/                    # Unit tests
├── requirements.txt
└── README.md
```

---

## ⚡ Quick Start

```bash
git clone https://github.com/wassimbelaid05-EIE/opcua-industrial-gateway.git
cd opcua-industrial-gateway
pip install -r requirements.txt
streamlit run dashboard/app.py
```

---

## 🔐 Security Configuration

| Parameter | Value |
|-----------|-------|
| Security Mode | SignAndEncrypt |
| Security Policy | Basic256Sha256 |
| Authentication | Username / Password |
| Transport | opc.tcp:// |
| Port | 4840 (standard OPC-UA) |

---

## 📊 OPC-UA Information Model

| Node Category | Count | Access |
|--------------|-------|--------|
| Process Data | 48 | Read Only |
| Alarm nodes | 24 | Read Only |
| Control nodes | 16 | Read/Write |
| Status nodes | 24 | Read Only |
| Plant aggregates | 2 | Read Only |
| **Total** | **114** | — |

---

## 🏭 Equipment Registry

| ID | Equipment | Zone | OPC-UA Path |
|----|-----------|------|-------------|
| E001 | Compressor A | Zone A | ns=2;s=E001.* |
| E002 | Pump B | Zone B | ns=2;s=E002.* |
| E003 | Motor C | Zone C | ns=2;s=E003.* |
| E004 | Conveyor D | Zone D | ns=2;s=E004.* |
| E005 | Compressor E | Zone A | ns=2;s=E005.* |
| E006 | Pump F | Zone B | ns=2;s=E006.* |
| E007 | Motor G | Zone C | ns=2;s=E007.* |
| E008 | Fan H | Zone E | ns=2;s=E008.* |

---

## 💼 Why This Matters for Swiss Industry

OPC-UA is mandatory in:
- **Swiss smart factory** initiatives (Industrie 2025)
- **Siemens MindSphere** connectivity
- **ABB Ability** platform
- **SAP Manufacturing** integration
- **Azure IoT Hub** industrial connector

This project demonstrates you can design and implement the full OPC-UA stack — from PLC data blocks to SCADA connectivity — a key skill for automation roles in Switzerland.

---

## 👤 Author

**Wassim BELAID**
MSc Electrical Engineering — HES-SO Lausanne, Switzerland
Former maintenance engineer at SIBEA Industrial Plant
[GitHub](https://github.com/wassimbelaid05-EIE)
