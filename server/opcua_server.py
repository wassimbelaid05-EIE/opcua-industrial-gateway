"""
OPC-UA Industrial Server
Implements a full OPC-UA server exposing industrial equipment data.

Standard: IEC 62541 (OPC Unified Architecture)
Based on: opcua-asyncio library

Author: Wassim BELAID
"""

import asyncio
import logging
import numpy as np
from datetime import datetime
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field
from enum import Enum

logger = logging.getLogger(__name__)


# ── OPC-UA Node Types ─────────────────────────────────────────────────────────

class NodeType(Enum):
    OBJECT  = "Object"
    VARIABLE = "Variable"
    METHOD  = "Method"
    FOLDER  = "Folder"


class DataType(Enum):
    FLOAT   = "Float"
    DOUBLE  = "Double"
    INT32   = "Int32"
    UINT32  = "UInt32"
    BOOL    = "Boolean"
    STRING  = "String"
    DATETIME = "DateTime"


class AccessLevel(Enum):
    READ_ONLY  = "ReadOnly"
    READ_WRITE = "ReadWrite"
    WRITE_ONLY = "WriteOnly"


@dataclass
class OPCUAVariable:
    """Represents one OPC-UA variable (data point)."""
    node_id: str           # e.g. "ns=2;s=E001.Temperature"
    browse_name: str       # Human-readable name
    display_name: str      # UI display name
    description: str       # Variable description
    data_type: DataType
    unit: str              # Engineering unit (°C, mm/s, A...)
    access_level: AccessLevel
    value: Any = 0.0
    timestamp: Optional[datetime] = None
    quality: str = "Good"  # OPC-UA quality: Good, Uncertain, Bad
    min_value: float = 0.0
    max_value: float = 100.0
    engineering_range_low: float = 0.0
    engineering_range_high: float = 100.0

    def update(self, value: Any, quality: str = "Good"):
        self.value = value
        self.timestamp = datetime.now()
        self.quality = quality

    def to_dict(self) -> dict:
        return {
            "node_id": self.node_id,
            "display_name": self.display_name,
            "value": self.value,
            "unit": self.unit,
            "quality": self.quality,
            "timestamp": self.timestamp.isoformat() if self.timestamp else None,
            "data_type": self.data_type.value,
        }


@dataclass
class OPCUAObject:
    """OPC-UA Object node — represents one equipment."""
    node_id: str
    browse_name: str
    display_name: str
    object_type: str    # e.g. "Compressor", "Pump"
    variables: Dict[str, OPCUAVariable] = field(default_factory=dict)
    children: Dict[str, 'OPCUAObject'] = field(default_factory=dict)


# ── Information Model ─────────────────────────────────────────────────────────

class IndustrialInformationModel:
    """
    Defines the OPC-UA information model for the industrial plant.

    Namespace: 2 (plant namespace, namespace 0 is OPC-UA base)

    Object hierarchy:
    Root/
    └── Objects/
        └── PlantSIBEA/             (ns=2;s=Plant)
            ├── Zone_A/
            │   ├── Compressor_E001/
            │   │   ├── ProcessData/
            │   │   │   ├── Temperature    (ns=2;s=E001.Temperature)
            │   │   │   ├── Vibration      (ns=2;s=E001.Vibration)
            │   │   │   ├── Current        (ns=2;s=E001.Current)
            │   │   │   └── Speed          (ns=2;s=E001.Speed)
            │   │   ├── Alarms/
            │   │   │   ├── HighTemp       (ns=2;s=E001.Alarm.HighTemp)
            │   │   │   └── HighVibration  (ns=2;s=E001.Alarm.HighVibration)
            │   │   └── Control/
            │   │       ├── Setpoint       (ns=2;s=E001.Ctrl.Setpoint)
            │   │       └── Running        (ns=2;s=E001.Ctrl.Running)
            └── ...
    """

    NAMESPACE_URI = "urn:sibea.industrial.plant:opcua"
    NAMESPACE_IDX = 2

    def __init__(self):
        self._variables: Dict[str, OPCUAVariable] = {}
        self._objects: Dict[str, OPCUAObject] = {}
        self._build_model()

    def _build_model(self):
        """Build the complete information model."""
        equipment_defs = [
            # (eq_id, name, zone, type, nom_temp, nom_vib, nom_curr, nom_speed, has_pressure, has_flow)
            ("E001", "Compressor_A", "Zone_A", "Compressor", 65, 2.8, 145, 2980, True,  False),
            ("E002", "Pump_B",       "Zone_B", "Pump",       55, 1.8, 92,  1480, True,  True),
            ("E003", "Motor_C",      "Zone_C", "Motor",      70, 1.5, 62,  1470, False, False),
            ("E004", "Conveyor_D",   "Zone_D", "Conveyor",   45, 3.5, 48,  960,  False, False),
            ("E005", "Compressor_E", "Zone_A", "Compressor", 68, 2.5, 175, 2960, True,  False),
            ("E006", "Pump_F",       "Zone_B", "Pump",       58, 2.1, 110, 990,  True,  True),
            ("E007", "Motor_G",      "Zone_C", "Motor",      62, 1.2, 38,  1460, False, False),
            ("E008", "Fan_H",        "Zone_E", "Fan",        40, 4.2, 23,  1480, False, False),
        ]

        for (eq_id, name, zone, eq_type, nom_temp, nom_vib,
             nom_curr, nom_speed, has_pressure, has_flow) in equipment_defs:

            prefix = f"E{eq_id[1:]}"

            # Process data variables
            self._add_variable(OPCUAVariable(
                node_id=f"ns={self.NAMESPACE_IDX};s={eq_id}.Temperature",
                browse_name=f"{eq_id}.Temperature",
                display_name="Temperature",
                description=f"Bearing temperature of {name}",
                data_type=DataType.FLOAT, unit="°C",
                access_level=AccessLevel.READ_ONLY,
                min_value=0, max_value=200,
                engineering_range_low=0, engineering_range_high=150,
                value=float(nom_temp),
            ))

            self._add_variable(OPCUAVariable(
                node_id=f"ns={self.NAMESPACE_IDX};s={eq_id}.Vibration",
                browse_name=f"{eq_id}.Vibration",
                display_name="Vibration RMS",
                description=f"Vibration RMS velocity of {name} (ISO 10816)",
                data_type=DataType.FLOAT, unit="mm/s",
                access_level=AccessLevel.READ_ONLY,
                min_value=0, max_value=50,
                engineering_range_low=0, engineering_range_high=11.2,
                value=float(nom_vib),
            ))

            self._add_variable(OPCUAVariable(
                node_id=f"ns={self.NAMESPACE_IDX};s={eq_id}.Current",
                browse_name=f"{eq_id}.Current",
                display_name="Motor Current",
                description=f"RMS phase current of {name}",
                data_type=DataType.FLOAT, unit="A",
                access_level=AccessLevel.READ_ONLY,
                min_value=0, max_value=500,
                engineering_range_low=0, engineering_range_high=nom_curr * 1.5,
                value=float(nom_curr),
            ))

            self._add_variable(OPCUAVariable(
                node_id=f"ns={self.NAMESPACE_IDX};s={eq_id}.Speed",
                browse_name=f"{eq_id}.Speed",
                display_name="Rotational Speed",
                description=f"Shaft speed of {name}",
                data_type=DataType.FLOAT, unit="RPM",
                access_level=AccessLevel.READ_ONLY,
                min_value=0, max_value=nom_speed * 1.2,
                engineering_range_low=0, engineering_range_high=nom_speed,
                value=float(nom_speed),
            ))

            self._add_variable(OPCUAVariable(
                node_id=f"ns={self.NAMESPACE_IDX};s={eq_id}.PowerKW",
                browse_name=f"{eq_id}.PowerKW",
                display_name="Active Power",
                description=f"Active power consumption of {name}",
                data_type=DataType.FLOAT, unit="kW",
                access_level=AccessLevel.READ_ONLY,
                value=0.0,
            ))

            self._add_variable(OPCUAVariable(
                node_id=f"ns={self.NAMESPACE_IDX};s={eq_id}.PowerFactor",
                browse_name=f"{eq_id}.PowerFactor",
                display_name="Power Factor",
                description="Displacement power factor",
                data_type=DataType.FLOAT, unit="",
                access_level=AccessLevel.READ_ONLY,
                min_value=0, max_value=1.0,
                value=0.92,
            ))

            self._add_variable(OPCUAVariable(
                node_id=f"ns={self.NAMESPACE_IDX};s={eq_id}.VibrationKurtosis",
                browse_name=f"{eq_id}.VibrationKurtosis",
                display_name="Vibration Kurtosis",
                description="Statistical kurtosis — bearing fault indicator (ISO 13373)",
                data_type=DataType.FLOAT, unit="",
                access_level=AccessLevel.READ_ONLY,
                min_value=0, max_value=50,
                value=3.0,
            ))

            # Pressure and flow for pumps/compressors
            if has_pressure:
                self._add_variable(OPCUAVariable(
                    node_id=f"ns={self.NAMESPACE_IDX};s={eq_id}.Pressure",
                    browse_name=f"{eq_id}.Pressure",
                    display_name="Discharge Pressure",
                    description=f"Outlet pressure of {name}",
                    data_type=DataType.FLOAT, unit="bar",
                    access_level=AccessLevel.READ_ONLY,
                    min_value=0, max_value=20,
                    value=6.5,
                ))

            if has_flow:
                self._add_variable(OPCUAVariable(
                    node_id=f"ns={self.NAMESPACE_IDX};s={eq_id}.FlowLPM",
                    browse_name=f"{eq_id}.FlowLPM",
                    display_name="Flow Rate",
                    description=f"Volumetric flow rate of {name}",
                    data_type=DataType.FLOAT, unit="L/min",
                    access_level=AccessLevel.READ_ONLY,
                    value=100.0,
                ))

            # Alarm variables
            self._add_variable(OPCUAVariable(
                node_id=f"ns={self.NAMESPACE_IDX};s={eq_id}.Alarm.HighTemperature",
                browse_name=f"{eq_id}.Alarm.HighTemperature",
                display_name="High Temperature Alarm",
                description=f"Temperature exceeds limit on {name}",
                data_type=DataType.BOOL, unit="",
                access_level=AccessLevel.READ_ONLY,
                value=False,
            ))

            self._add_variable(OPCUAVariable(
                node_id=f"ns={self.NAMESPACE_IDX};s={eq_id}.Alarm.HighVibration",
                browse_name=f"{eq_id}.Alarm.HighVibration",
                display_name="High Vibration Alarm",
                description=f"Vibration exceeds ISO 10816 Zone C on {name}",
                data_type=DataType.BOOL, unit="",
                access_level=AccessLevel.READ_ONLY,
                value=False,
            ))

            self._add_variable(OPCUAVariable(
                node_id=f"ns={self.NAMESPACE_IDX};s={eq_id}.Alarm.Fault",
                browse_name=f"{eq_id}.Alarm.Fault",
                display_name="Equipment Fault",
                description=f"General fault status of {name}",
                data_type=DataType.BOOL, unit="",
                access_level=AccessLevel.READ_ONLY,
                value=False,
            ))

            # Control variables (writable)
            self._add_variable(OPCUAVariable(
                node_id=f"ns={self.NAMESPACE_IDX};s={eq_id}.Ctrl.SpeedSetpoint",
                browse_name=f"{eq_id}.Ctrl.SpeedSetpoint",
                display_name="Speed Setpoint",
                description=f"Speed reference for VFD of {name}",
                data_type=DataType.FLOAT, unit="RPM",
                access_level=AccessLevel.READ_WRITE,
                min_value=0, max_value=nom_speed * 1.1,
                value=float(nom_speed),
            ))

            self._add_variable(OPCUAVariable(
                node_id=f"ns={self.NAMESPACE_IDX};s={eq_id}.Ctrl.Running",
                browse_name=f"{eq_id}.Ctrl.Running",
                display_name="Running Command",
                description=f"Start/Stop command for {name}",
                data_type=DataType.BOOL, unit="",
                access_level=AccessLevel.READ_WRITE,
                value=True,
            ))

            self._add_variable(OPCUAVariable(
                node_id=f"ns={self.NAMESPACE_IDX};s={eq_id}.Status.HealthPct",
                browse_name=f"{eq_id}.Status.HealthPct",
                display_name="Health Score",
                description=f"ML-computed health score of {name} (0-100%)",
                data_type=DataType.FLOAT, unit="%",
                access_level=AccessLevel.READ_ONLY,
                min_value=0, max_value=100,
                value=100.0,
            ))

            self._add_variable(OPCUAVariable(
                node_id=f"ns={self.NAMESPACE_IDX};s={eq_id}.Status.RULDays",
                browse_name=f"{eq_id}.Status.RULDays",
                display_name="Remaining Useful Life",
                description=f"ML-predicted RUL of {name} in days",
                data_type=DataType.FLOAT, unit="days",
                access_level=AccessLevel.READ_ONLY,
                min_value=0, max_value=365,
                value=90.0,
            ))

            self._add_variable(OPCUAVariable(
                node_id=f"ns={self.NAMESPACE_IDX};s={eq_id}.Status.ActiveFault",
                browse_name=f"{eq_id}.Status.ActiveFault",
                display_name="Active Fault",
                description=f"ML-detected fault type on {name}",
                data_type=DataType.STRING, unit="",
                access_level=AccessLevel.READ_ONLY,
                value="none",
            ))

        # Plant-level aggregates
        self._add_variable(OPCUAVariable(
            node_id=f"ns={self.NAMESPACE_IDX};s=Plant.TotalPowerKW",
            browse_name="Plant.TotalPowerKW",
            display_name="Total Plant Power",
            description="Sum of all equipment power consumption",
            data_type=DataType.FLOAT, unit="kW",
            access_level=AccessLevel.READ_ONLY,
            value=0.0,
        ))

        self._add_variable(OPCUAVariable(
            node_id=f"ns={self.NAMESPACE_IDX};s=Plant.ActiveAlarms",
            browse_name="Plant.ActiveAlarms",
            display_name="Active Alarm Count",
            description="Number of active alarms across all equipment",
            data_type=DataType.INT32, unit="",
            access_level=AccessLevel.READ_ONLY,
            value=0,
        ))

    def _add_variable(self, var: OPCUAVariable):
        self._variables[var.node_id] = var

    def get_variable(self, node_id: str) -> Optional[OPCUAVariable]:
        return self._variables.get(node_id)

    def update_variable(self, node_id: str, value: Any, quality: str = "Good"):
        var = self._variables.get(node_id)
        if var:
            var.update(value, quality)
            return True
        return False

    def get_all_variables(self) -> Dict[str, OPCUAVariable]:
        return self._variables

    def get_equipment_variables(self, eq_id: str) -> Dict[str, OPCUAVariable]:
        return {nid: var for nid, var in self._variables.items()
                if f";s={eq_id}." in nid}

    def get_variable_list(self) -> list:
        """Return list of all variables as dicts (for display)."""
        return [v.to_dict() for v in self._variables.values()]

    @property
    def namespace_uri(self) -> str:
        return self.NAMESPACE_URI

    @property
    def variable_count(self) -> int:
        return len(self._variables)


# ── Simulated OPC-UA Server ───────────────────────────────────────────────────

class SimulatedOPCUAServer:
    """
    Simulated OPC-UA server for dashboard demo.
    In production, this would use asyncua library.

    Simulates:
    - Server connection/disconnection
    - Subscription mechanism
    - Data change notifications
    - Write operations
    - Security configuration
    """

    def __init__(self, endpoint: str = "opc.tcp://localhost:4840/sibea/server/"):
        self.endpoint = endpoint
        self.model = IndustrialInformationModel()
        self._connected_clients: List[dict] = []
        self._subscriptions: List[dict] = []
        self._server_status = "Running"
        self._start_time = datetime.now()
        self._total_reads = 0
        self._total_writes = 0
        self._total_notifications = 0

    def update_from_sensor_data(self, sensor_readings: dict):
        """Update OPC-UA variables from sensor readings."""
        eq_id = sensor_readings.get("equipment_id", "")
        if not eq_id:
            return

        mapping = {
            "temperature_c":         f"ns=2;s={eq_id}.Temperature",
            "vibration_mms":         f"ns=2;s={eq_id}.Vibration",
            "current_a":             f"ns=2;s={eq_id}.Current",
            "speed_rpm":             f"ns=2;s={eq_id}.Speed",
            "power_kw":              f"ns=2;s={eq_id}.PowerKW",
            "power_factor":          f"ns=2;s={eq_id}.PowerFactor",
            "vibration_kurtosis":    f"ns=2;s={eq_id}.VibrationKurtosis",
            "pressure_bar":          f"ns=2;s={eq_id}.Pressure",
            "flow_lpm":              f"ns=2;s={eq_id}.FlowLPM",
            "health_pct":            f"ns=2;s={eq_id}.Status.HealthPct",
            "rul_days":              f"ns=2;s={eq_id}.Status.RULDays",
            "active_fault":          f"ns=2;s={eq_id}.Status.ActiveFault",
        }

        for sensor_key, node_id in mapping.items():
            value = sensor_readings.get(sensor_key)
            if value is not None:
                quality = "Good" if sensor_readings.get("health_pct", 100) > 20 else "Uncertain"
                self.model.update_variable(node_id, value, quality)
                self._total_notifications += 1

        # Update alarms
        temp = sensor_readings.get("temperature_c", 0)
        vib = sensor_readings.get("vibration_mms", 0)
        self.model.update_variable(f"ns=2;s={eq_id}.Alarm.HighTemperature", temp > 100)
        self.model.update_variable(f"ns=2;s={eq_id}.Alarm.HighVibration", vib > 4.5)
        self.model.update_variable(f"ns=2;s={eq_id}.Alarm.Fault",
                                    sensor_readings.get("active_fault", "none") != "none")
        self._total_reads += len(mapping)

    def write_variable(self, node_id: str, value: Any) -> bool:
        """Simulate write operation."""
        var = self.model.get_variable(node_id)
        if var and var.access_level == AccessLevel.READ_WRITE:
            var.update(value)
            self._total_writes += 1
            return True
        return False

    def add_simulated_client(self, client_name: str, ip: str):
        self._connected_clients.append({
            "name": client_name, "ip": ip,
            "connected_at": datetime.now().strftime("%H:%M:%S"),
            "session_id": f"ses_{len(self._connected_clients):04d}",
        })

    def get_server_status(self) -> dict:
        uptime = (datetime.now() - self._start_time).total_seconds()
        return {
            "status": self._server_status,
            "endpoint": self.endpoint,
            "namespace": self.model.namespace_uri,
            "variable_count": self.model.variable_count,
            "connected_clients": len(self._connected_clients),
            "total_reads": self._total_reads,
            "total_writes": self._total_writes,
            "total_notifications": self._total_notifications,
            "uptime_s": round(uptime, 0),
            "uptime_str": f"{int(uptime//3600)}h {int((uptime%3600)//60)}m",
        }
