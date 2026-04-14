"""
PLC Simulator — Generates industrial process data
Simulates a real PLC (Siemens S7-1500 style) sending data to OPC-UA server.

Author: Wassim BELAID
"""

import numpy as np
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from typing import Dict, List, Optional
from enum import Enum


class PLCState(Enum):
    STOPPED   = "STOPPED"
    STARTING  = "STARTING"
    RUNNING   = "RUNNING"
    FAULT     = "FAULT"
    EMERGENCY = "EMERGENCY_STOP"


@dataclass
class PLCDataBlock:
    """Represents one PLC data block (DB) — Siemens S7 style."""
    db_number: int
    db_name: str
    variables: Dict[str, any] = field(default_factory=dict)

    def read(self, var_name: str) -> Optional[any]:
        return self.variables.get(var_name)

    def write(self, var_name: str, value: any) -> bool:
        if var_name in self.variables:
            self.variables[var_name] = value
            return True
        return False


class PLCSimulator:
    """
    Simulates a Siemens S7-1500 PLC controlling 8 industrial machines.

    Data blocks:
    - DB1: Production data (speeds, outputs)
    - DB2: Process measurements (temperatures, pressures)
    - DB3: Alarms and faults
    - DB4: Maintenance data (counters, hours)
    - DB5: Control setpoints (writable from SCADA/OPC-UA)

    The PLC runs at 10ms scan cycle (simulated slower for demo).
    """

    def __init__(self):
        self._state = PLCState.RUNNING
        self._scan_cycle_ms = 10
        self._scan_count = 0
        self._start_time = datetime.now()
        self._tick = 0

        # Machine states
        self._machines = {
            "E001": {"running": True,  "speed_pct": 100, "load_pct": 78, "fault_code": 0},
            "E002": {"running": True,  "speed_pct": 85,  "load_pct": 65, "fault_code": 0},
            "E003": {"running": True,  "speed_pct": 100, "load_pct": 55, "fault_code": 0},
            "E004": {"running": True,  "speed_pct": 70,  "load_pct": 88, "fault_code": 4},  # bearing fault
            "E005": {"running": True,  "speed_pct": 100, "load_pct": 72, "fault_code": 0},
            "E006": {"running": True,  "speed_pct": 90,  "load_pct": 60, "fault_code": 6},  # cavitation
            "E007": {"running": False, "speed_pct": 0,   "load_pct": 0,  "fault_code": 0},
            "E008": {"running": True,  "speed_pct": 80,  "load_pct": 45, "fault_code": 1},  # imbalance
        }

        # Nominal values per machine
        self._nominals = {
            "E001": {"speed": 2980, "temp": 65, "vib": 2.8, "current": 145, "pressure": 8.5},
            "E002": {"speed": 1480, "temp": 55, "vib": 1.8, "current": 92,  "pressure": 6.2},
            "E003": {"speed": 1470, "temp": 70, "vib": 1.5, "current": 62,  "pressure": 0.0},
            "E004": {"speed": 960,  "temp": 45, "vib": 3.5, "current": 48,  "pressure": 0.0},
            "E005": {"speed": 2960, "temp": 68, "vib": 2.5, "current": 175, "pressure": 9.0},
            "E006": {"speed": 990,  "temp": 58, "vib": 2.1, "current": 110, "pressure": 5.8},
            "E007": {"speed": 1460, "temp": 62, "vib": 1.2, "current": 38,  "pressure": 0.0},
            "E008": {"speed": 1480, "temp": 40, "vib": 4.2, "current": 23,  "pressure": 0.0},
        }

        self._degradation = {
            "E001": 0.35, "E002": 0.20, "E003": 0.15, "E004": 0.55,
            "E005": 0.08, "E006": 0.25, "E007": 0.05, "E008": 0.30,
        }

        # Initialize data blocks
        self._init_data_blocks()

    def _init_data_blocks(self):
        """Initialize PLC data blocks — Siemens S7 style."""
        self.DB1 = PLCDataBlock(1, "Production_Data", {
            **{f"{eq}.Speed_RPM": nom["speed"] for eq, nom in self._nominals.items()},
            **{f"{eq}.Load_Pct": 0.0 for eq in self._nominals},
            **{f"{eq}.Output_Pct": 0.0 for eq in self._nominals},
            "Production_Rate": 95.0,
            "Shift_Hours": 0.0,
        })

        self.DB2 = PLCDataBlock(2, "Process_Measurements", {
            **{f"{eq}.Temperature_C": nom["temp"] for eq, nom in self._nominals.items()},
            **{f"{eq}.Vibration_mms": nom["vib"] for eq, nom in self._nominals.items()},
            **{f"{eq}.Current_A": nom["current"] for eq, nom in self._nominals.items()},
            **{f"{eq}.Pressure_bar": nom["pressure"] for eq, nom in self._nominals.items()},
            **{f"{eq}.PowerFactor": 0.92 for eq in self._nominals},
            **{f"{eq}.PowerKW": 0.0 for eq in self._nominals},
        })

        self.DB3 = PLCDataBlock(3, "Alarms_Faults", {
            **{f"{eq}.HighTemp_Alarm": False for eq in self._nominals},
            **{f"{eq}.HighVib_Alarm": False for eq in self._nominals},
            **{f"{eq}.Fault_Code": 0 for eq in self._nominals},
            **{f"{eq}.Fault_Active": False for eq in self._nominals},
            "Total_Active_Alarms": 0,
            "Emergency_Stop": False,
        })

        self.DB4 = PLCDataBlock(4, "Maintenance_Data", {
            **{f"{eq}.Run_Hours": deg * 2000 for eq, deg in self._degradation.items()},
            **{f"{eq}.Starts_Count": int(deg * 500) for eq, deg in self._degradation.items()},
            **{f"{eq}.Degradation_Pct": deg * 100 for eq, deg in self._degradation.items()},
            **{f"{eq}.RUL_Days": (1 - deg) * 90 for eq, deg in self._degradation.items()},
            **{f"{eq}.Last_Maint_Days": int(deg * 180) for eq, deg in self._degradation.items()},
        })

        self.DB5 = PLCDataBlock(5, "Control_Setpoints", {
            **{f"{eq}.Speed_Setpoint": nom["speed"] for eq, nom in self._nominals.items()},
            **{f"{eq}.Start_Cmd": True for eq in self._nominals},
            **{f"{eq}.Stop_Cmd": False for eq in self._nominals},
            "Plant_Mode": "AUTO",
            "Production_Target_Pct": 100.0,
        })

    def scan(self) -> Dict[str, dict]:
        """
        Execute one PLC scan cycle.
        Returns updated data for all machines.
        """
        self._tick += 1
        self._scan_count += 1
        t = self._tick

        updated_data = {}

        for eq_id, machine in self._machines.items():
            nom = self._nominals[eq_id]
            deg = self._degradation[eq_id]
            fault_code = machine["fault_code"]
            running = machine["running"]

            if not running:
                # Update DBs with zero values
                self.DB2.write(f"{eq_id}.Temperature_C", nom["temp"] * 0.7)
                self.DB1.write(f"{eq_id}.Speed_RPM", 0.0)
                continue

            # Physics simulation
            speed_pct = machine["speed_pct"] / 100
            noise = lambda s: np.random.normal(0, s)

            # Temperature with degradation and thermal inertia
            temp = nom["temp"] * (1 + deg * 0.35) + noise(0.5)
            if fault_code in (4, 6):  # bearing fault or cavitation
                temp += deg * 15 * np.random.exponential(0.5)

            # Vibration with fault signatures
            vib = nom["vib"] * (1 + deg * 2.5) + noise(nom["vib"] * 0.05)
            if fault_code == 4:   # bearing
                vib += deg * nom["vib"] * 3 * abs(noise(1))
            elif fault_code == 1:  # imbalance
                vib += deg * nom["vib"] * 2 * abs(np.sin(t * 0.1))
            elif fault_code == 2:  # misalignment
                vib += deg * nom["vib"] * 1.8

            # Current
            current = nom["current"] * speed_pct * (1 + deg * 0.12) + noise(nom["current"] * 0.02)

            # Speed
            speed = nom["speed"] * speed_pct * (1 - deg * 0.03) + noise(10)

            # Power
            power_kw = (current * 400 * np.sqrt(3) * 0.88) / 1000

            # Update DB2
            self.DB2.write(f"{eq_id}.Temperature_C", round(temp, 2))
            self.DB2.write(f"{eq_id}.Vibration_mms", round(max(0, vib), 4))
            self.DB2.write(f"{eq_id}.Current_A", round(max(0, current), 2))
            self.DB2.write(f"{eq_id}.Pressure_bar", round(nom["pressure"] * (1 - deg * 0.2) + noise(0.05), 3))
            self.DB2.write(f"{eq_id}.PowerKW", round(power_kw, 2))
            self.DB2.write(f"{eq_id}.PowerFactor", round(max(0.6, 0.92 - deg * 0.1 + noise(0.01)), 3))

            # Update DB1
            self.DB1.write(f"{eq_id}.Speed_RPM", round(max(0, speed), 1))
            self.DB1.write(f"{eq_id}.Load_Pct", round(machine["load_pct"] + noise(2), 1))

            # Update alarms in DB3
            high_temp = temp > nom["temp"] * 1.4
            high_vib = vib > 4.5
            self.DB3.write(f"{eq_id}.HighTemp_Alarm", high_temp)
            self.DB3.write(f"{eq_id}.HighVib_Alarm", high_vib)
            self.DB3.write(f"{eq_id}.Fault_Active", fault_code > 0)
            self.DB3.write(f"{eq_id}.Fault_Code", fault_code)

            # Degradation counter
            run_hours = self.DB4.read(f"{eq_id}.Run_Hours") or 0
            self.DB4.write(f"{eq_id}.Run_Hours", run_hours + 1/3600)
            self.DB4.write(f"{eq_id}.Degradation_Pct", round(deg * 100, 2))

            updated_data[eq_id] = {
                "temperature_c": round(temp, 2),
                "vibration_mms": round(max(0, vib), 4),
                "current_a": round(max(0, current), 2),
                "speed_rpm": round(max(0, speed), 1),
                "power_kw": round(power_kw, 2),
                "power_factor": self.DB2.read(f"{eq_id}.PowerFactor"),
                "pressure_bar": self.DB2.read(f"{eq_id}.Pressure_bar") or 0,
                "fault_code": fault_code,
                "fault_active": fault_code > 0,
                "high_temp_alarm": high_temp,
                "high_vib_alarm": high_vib,
                "degradation_pct": round(deg * 100, 1),
                "run_hours": round(run_hours, 1),
            }

        # Update total alarms
        total_alarms = sum(1 for eq in self._nominals
                          if self.DB3.read(f"{eq}.Fault_Active"))
        self.DB3.write("Total_Active_Alarms", total_alarms)

        return updated_data

    def write_setpoint(self, eq_id: str, variable: str, value: any) -> bool:
        """Write a control setpoint to the PLC (from SCADA/OPC-UA)."""
        if variable == "Speed_Setpoint" and eq_id in self._nominals:
            nom_speed = self._nominals[eq_id]["speed"]
            if 0 <= value <= nom_speed * 1.1:
                self.DB5.write(f"{eq_id}.Speed_Setpoint", value)
                self._machines[eq_id]["speed_pct"] = int(value / nom_speed * 100)
                return True
        elif variable == "Start_Cmd":
            self.DB5.write(f"{eq_id}.Start_Cmd", value)
            self._machines[eq_id]["running"] = bool(value)
            return True
        return False

    def inject_fault(self, eq_id: str, fault_code: int):
        """Inject a fault for testing."""
        if eq_id in self._machines:
            self._machines[eq_id]["fault_code"] = fault_code
            self._degradation[eq_id] = min(0.95, self._degradation[eq_id] + 0.1)

    def clear_fault(self, eq_id: str):
        if eq_id in self._machines:
            self._machines[eq_id]["fault_code"] = 0

    def get_plc_status(self) -> dict:
        return {
            "state": self._state.value,
            "scan_count": self._scan_count,
            "scan_cycle_ms": self._scan_cycle_ms,
            "uptime_s": (datetime.now() - self._start_time).total_seconds(),
            "active_machines": sum(1 for m in self._machines.values() if m["running"]),
            "total_machines": len(self._machines),
            "total_alarms": self.DB3.read("Total_Active_Alarms") or 0,
        }

    def get_db_snapshot(self, db_number: int) -> dict:
        """Return snapshot of a data block."""
        db_map = {1: self.DB1, 2: self.DB2, 3: self.DB3, 4: self.DB4, 5: self.DB5}
        db = db_map.get(db_number)
        if not db:
            return {}
        return {"db_number": db_number, "db_name": db.db_name, "variables": db.variables.copy()}
