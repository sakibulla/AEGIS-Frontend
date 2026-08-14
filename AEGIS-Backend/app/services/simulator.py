import asyncio
import random
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

from app.schemas.telemetry import BotStatus, IncidentLog, MapPacket, VisionDetection


class TelemetrySimulator:
    """Background simulator for AEGIS bot telemetry and alert generation."""

    def __init__(self, manager: Any) -> None:
        self.manager = manager
        self._task: asyncio.Task | None = None
        self._running = False
        self._bot_states: Dict[str, Dict[str, Any]] = {}
        self._incidents: List[IncidentLog] = []
        self._incident_counter = 0
        self._bot_order = ["Pathfinder", "Guardian", "Warden"]

    async def start(self) -> None:
        if self._task and not self._task.done():
            return
        self._running = True
        self._task = asyncio.create_task(self._run_loop())

    async def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def _run_loop(self) -> None:
        while self._running:
            await self._tick()
            await asyncio.sleep(1.0)

    async def _tick(self) -> None:
        self._update_bot_states()
        frame = self._build_frame()
        await self.manager.broadcast(frame)

    def _update_bot_states(self) -> None:
        now = datetime.now(timezone.utc)
        for bot_id in self._bot_order:
            state = self._bot_states.setdefault(
                bot_id,
                {
                    "bot_id": bot_id,
                    "status": "PATROL",
                    "battery_pct": 92,
                    "free_heap": 180000,
                    "last_seen": now,
                    "ip_address": f"10.0.0.{10 + self._bot_order.index(bot_id)}",
                    "wake_word_active": False,
                    "map_snap": 0,
                    "x": 0.0,
                    "y": 0.0,
                    "door_open": False,
                    "vision_seed": 0,
                    "gas_ppm": 200,
                    "thermal": 28.0,
                    "packet_drop": False,
                },
            )

            if bot_id == "Pathfinder":
                state["status"] = "MAPPING"
                state["battery_pct"] = max(10, state["battery_pct"] - 1)
                state["free_heap"] = max(80000, state["free_heap"] - 1200)
                state["map_snap"] = (state["map_snap"] + 1) % 10
                state["x"] += 0.15
                state["y"] += 0.05
                state["door_open"] = random.choice([True, False])
                state["vision_seed"] += 1
            elif bot_id == "Guardian":
                state["status"] = random.choice(["PATROL", "ALERT", "RESCUE"])
                state["battery_pct"] = max(5, state["battery_pct"] - 2)
                state["free_heap"] = max(60000, state["free_heap"] - 1800)
                state["wake_word_active"] = random.choice([True, False])
                state["vision_seed"] += 1
            else:
                state["status"] = random.choice(["PATROL", "ALERT"])
                state["battery_pct"] = max(8, state["battery_pct"] - 3)
                state["free_heap"] = max(70000, state["free_heap"] - 1600)
                state["gas_ppm"] = max(150, min(800, state["gas_ppm"] + random.randint(-30, 40)))
                state["thermal"] = max(24.0, min(95.0, state["thermal"] + random.uniform(-1.2, 1.4)))

            state["last_seen"] = now
            if random.random() < 0.1:
                state["packet_drop"] = True
            elif random.random() < 0.25:
                state["packet_drop"] = False

            if state.get("packet_drop"):
                state["status"] = "OFFLINE"

    def _build_frame(self) -> Dict[str, Any]:
        bots = []
        incidents = []
        for bot_id in self._bot_order:
            state = self._bot_states[bot_id]
            if state.get("packet_drop"):
                status_value = "OFFLINE"
            else:
                status_value = state["status"]

            bots.append({
                "bot_id": bot_id,
                "status": status_value,
                "battery_pct": state["battery_pct"],
                "system_info": {"free_heap": state["free_heap"], "psram": 280000},
                "wifi_rssi": -60,
                "ip_address": state["ip_address"],
                "timestamp": state["last_seen"].isoformat(),
                "wake_word_triggered": state["wake_word_active"],
            })

            if bot_id == "Pathfinder":
                packet = MapPacket(
                    total_snaps=10,
                    snap_index=state["map_snap"],
                    x_coord=round(state["x"], 2),
                    y_coord=round(state["y"], 2),
                    ultrasonic_distances_cm=self._make_distance_profile(state["map_snap"], state["door_open"]),
                    has_door=state["door_open"],
                )
                incidents.extend(self._maybe_emit_incident(bot_id, state))
                state["current_map_packet"] = packet.model_dump(mode="json")
            elif bot_id == "Guardian":
                state["current_vision"] = [
                    VisionDetection(
                        label="UNKNOWN FACE / INTRUDER" if state["vision_seed"] % 3 == 0 else "Non-Dangerous object",
                        confidence=round(70 + (state["vision_seed"] % 5) * 4.5, 1),
                        bbox={"x": 20.0, "y": 30.0, "w": 55.0, "h": 65.0},
                        is_threat=state["vision_seed"] % 3 == 0,
                    ).model_dump(mode="json")
                ]
                if state["wake_word_active"]:
                    incidents.extend(self._maybe_emit_incident(bot_id, state, title="Help wake-word", incident_type="MEDICAL_HELP"))
            else:
                state["current_vision"] = [
                    VisionDetection(
                        label="fire" if state["thermal"] > 70 else "gas_leak",
                        confidence=round(min(100.0, max(20.0, state["gas_ppm"] / 8.0)), 1),
                        bbox={"x": 10.0, "y": 15.0, "w": 40.0, "h": 40.0},
                        is_threat=state["gas_ppm"] > 650 or state["thermal"] > 70,
                    ).model_dump(mode="json")
                ]
                if state["gas_ppm"] > 650:
                    incidents.extend(self._maybe_emit_incident(bot_id, state, title="Gas concentration spike", incident_type="GAS_LEAK"))
                if state["thermal"] > 75:
                    incidents.extend(self._maybe_emit_incident(bot_id, state, title="Thermal signature above threshold", incident_type="FIRE"))

        frame = {
            "type": "TELEMETRY_FRAME",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "bots": bots,
            "map_packets": {
                bot_id: self._bot_states[bot_id].get("current_map_packet")
                for bot_id in self._bot_order
                if bot_id == "Pathfinder"
            },
            "vision": {
                bot_id: self._bot_states[bot_id].get("current_vision", [])
                for bot_id in self._bot_order
                if bot_id in {"Guardian", "Warden"}
            },
            "incidents": incidents,
        }
        return frame

    def _maybe_emit_incident(self, bot_id: str, state: Dict[str, Any], title: str | None = None, incident_type: str | None = None) -> List[dict]:
        if random.random() < 0.25:
            self._incident_counter += 1
            incident = IncidentLog(
                id=f"INC-{self._incident_counter:03d}",
                title=title or "Obstacle or door detected",
                severity="HIGH" if incident_type in {"FIRE", "GAS_LEAK"} else "MEDIUM",
                type=incident_type or "INTRUDER",
                message=f"{bot_id} flagged a new event during the latest sweep.",
                bot_id=bot_id,
                timestamp=datetime.now(timezone.utc),
                active=True,
            )
            self._incidents.append(incident.model_dump(mode="json"))
            return [incident.model_dump(mode="json")]
        return []

    def record_incident(self, incident: Any) -> None:
        if isinstance(incident, IncidentLog):
            self._incidents.append(incident.model_dump(mode="json"))
        elif isinstance(incident, dict):
            self._incidents.append(incident)

    def _make_distance_profile(self, snap_index: int, has_door: bool) -> List[int]:
        base = 650 + snap_index * 60
        if has_door:
            base += 80
        return [max(120, base + i * 25) for i in range(19)]

    def get_bots(self) -> List[Dict[str, Any]]:
        bots = []
        for bot_id in self._bot_order:
            state = self._bot_states.get(bot_id, {})
            if not state:
                continue
            bots.append(
                {
                    "bot_id": state.get("bot_id", bot_id),
                    "status": state.get("status", "PATROL"),
                    "battery_pct": state.get("battery_pct", 0),
                    "free_heap": state.get("free_heap", 0),
                    "last_seen": state.get("last_seen", datetime.now(timezone.utc)),
                    "ip_address": state.get("ip_address", "0.0.0.0"),
                    "wake_word_active": state.get("wake_word_active", False),
                }
            )
        return bots

    def get_incidents(self) -> List[Dict[str, Any]]:
        return list(self._incidents)
