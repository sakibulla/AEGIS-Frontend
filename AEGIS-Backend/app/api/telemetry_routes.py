from datetime import datetime, timezone
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, Request, WebSocket, WebSocketDisconnect
from pydantic import BaseModel

from app.core.config import get_settings
from app.schemas.telemetry import BotStatus, IncidentLog, MapPacket, VisionDetection
from app.services.ip_poller import IPPoller

router = APIRouter(prefix="/api/v1", tags=["telemetry"])

EMERGENCY_SERVICES = ["FIRE", "POLICE", "AMBULANCE"]


def _make_incident(bot_id: str, title: str, incident_type: str, message: str, severity: str = "CRITICAL") -> Dict[str, Any]:
    incident = IncidentLog(
        id=f"INC-{bot_id[:3].upper()}-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}",
        title=title,
        severity=severity,
        type=incident_type,
        message=message,
        bot_id=bot_id,
        timestamp=datetime.now(timezone.utc),
        active=True,
    )
    return incident.model_dump(mode="json")


async def _broadcast_emergency_status(bot_id: str, emergency_type: str, source: str, simulator: Any | None = None) -> None:
    payload = {
        "type": "EMERGENCY_STATUS",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "bot_id": bot_id,
        "emergency_type": emergency_type,
        "mode": "AUTOMATIC" if source == "automatic" else "MANUAL",
        "services_notified": EMERGENCY_SERVICES,
        "triggered": True,
        "description": f"{source.capitalize()} emergency dispatch from {bot_id}.",
    }

    await manager.broadcast(payload)
    if simulator is not None:
        incident = _make_incident(
            bot_id,
            f"{emergency_type.replace('_', ' ').title()} dispatched",
            "MEDICAL_HELP" if source == "manual" else ("FIRE" if emergency_type == "FIRE_AND_GAS" else "INTRUDER"),
            f"Automated dispatch payload sent for {bot_id} ({emergency_type}).",
        )
        simulator.record_incident(IncidentLog(**incident))

    print(f"[AEGIS] Emergency dispatch simulated: {payload}")


async def _evaluate_automatic_emergency(bot: Dict[str, Any], simulator: Any | None = None) -> bool:
    hazard = bot.get("hazard_data") or {}
    gas_alert = hazard.get("gas_alert") is True
    fire_detected = hazard.get("fire_detected") is True
    wake_word = bot.get("wake_word_triggered") is True
    vision = bot.get("vision_detections") or []
    is_threat = any(isinstance(det, dict) and det.get("is_threat") for det in vision)

    if not (gas_alert or fire_detected or wake_word or is_threat):
        return False

    emergency_type = "FIRE_AND_GAS" if gas_alert and fire_detected else "POLICE_AND_AMBULANCE"
    await _broadcast_emergency_status(bot.get("bot_id", "Unknown"), emergency_type, "automatic", simulator)
    return True


class TelemetryIngest(BaseModel):
    """Incoming telemetry payload from an ESP32 board or simulator."""

    bot_id: str
    kind: str
    payload: Dict[str, Any]


class ConnectionManager:
    """Manages live WebSocket clients connected to the dashboard."""

    def __init__(self) -> None:
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket) -> None:
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

    async def broadcast(self, message: Dict[str, Any]) -> None:
        dead_connections: List[WebSocket] = []
        for connection in self.active_connections:
            try:
                await connection.send_json(message)
            except Exception:
                dead_connections.append(connection)
        for connection in dead_connections:
            self.disconnect(connection)


manager = ConnectionManager()
poller = IPPoller(manager)

TEST_SCENARIOS = [
    {
        "name": "Normal Patrol",
        "automatic_emergency_called": False,
        "emergency_type": None,
        "bots": [
            {
                "bot_id": "Pathfinder",
                "status": "MAPPING",
                "battery_pct": 92,
                "system_info": {"free_heap": 132000, "psram": 256000},
                "wifi_rssi": -58,
                "ip_address": "192.168.0.101",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "map_packet": {
                    "total_snaps": 10,
                    "snap_index": 3,
                    "x_coord": 0.18,
                    "y_coord": 0.50,
                    "ultrasonic_distances_cm": [48, 47, 45, 43, 41, 39, 38, 36, 35, 34, 33, 34, 36, 38, 41, 43, 45, 47, 49],
                    "has_door": True,
                },
                "vision_detections": [
                    {
                        "label": "class_door",
                        "confidence": 92.3,
                        "is_threat": False,
                        "owner_id": None,
                        "bbox": {"x": 19.5, "y": 24.7, "w": 15.2, "h": 38.1},
                    },
                ],
            },
            {
                "bot_id": "Guardian",
                "status": "PATROL",
                "battery_pct": 84,
                "system_info": {"free_heap": 118000, "psram": 250000},
                "wifi_rssi": -61,
                "ip_address": "192.168.0.102",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "wake_word_triggered": False,
                "wake_word_label": "Hi ESP",
                "first_aid_status": {"box_attached": True, "delivered": False},
                "vision_detections": [
                    {
                        "label": "Person",
                        "confidence": 76.2,
                        "is_threat": False,
                        "owner_id": 1,
                        "bbox": {"x": 12.0, "y": 18.0, "w": 33.0, "h": 42.0},
                    },
                ],
            },
            {
                "bot_id": "Warden",
                "status": "PATROL",
                "battery_pct": 76,
                "system_info": {"free_heap": 124000, "psram": 262000},
                "wifi_rssi": -64,
                "ip_address": "192.168.0.103",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "hazard_data": {
                    "gas_ppm": 210.0,
                    "gas_alert": False,
                    "fire_detected": False,
                    "temperature_c": 28.4,
                },
                "door_sweep_status": {"in_progress": False, "current_room_checking": None},
                "vision_detections": [
                    {
                        "label": "Equipment",
                        "confidence": 84.1,
                        "is_threat": False,
                        "owner_id": None,
                        "bbox": {"x": 10.0, "y": 15.0, "w": 40.0, "h": 40.0},
                    },
                ],
            },
        ],
        "incidents": [],
    },
    {
        "name": "Critical Gas & Fire Hazard",
        "automatic_emergency_called": True,
        "emergency_type": "FIRE_AND_GAS",
        "bots": [
            {
                "bot_id": "Pathfinder",
                "status": "MAPPING",
                "battery_pct": 89,
                "system_info": {"free_heap": 126000, "psram": 256000},
                "wifi_rssi": -59,
                "ip_address": "192.168.0.101",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "map_packet": {
                    "total_snaps": 10,
                    "snap_index": 5,
                    "x_coord": 0.31,
                    "y_coord": 0.55,
                    "ultrasonic_distances_cm": [46, 45, 44, 43, 42, 40, 40, 38, 37, 36, 37, 39, 40, 42, 43, 45, 47, 49, 52],
                    "has_door": True,
                },
                "vision_detections": [
                    {
                        "label": "Elevator",
                        "confidence": 88.1,
                        "is_threat": False,
                        "owner_id": None,
                        "bbox": {"x": 22.1, "y": 20.3, "w": 18.0, "h": 38.5},
                    },
                ],
            },
            {
                "bot_id": "Guardian",
                "status": "PATROL",
                "battery_pct": 78,
                "system_info": {"free_heap": 114500, "psram": 249500},
                "wifi_rssi": -63,
                "ip_address": "192.168.0.102",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "wake_word_triggered": False,
                "wake_word_label": "Hi ESP",
                "first_aid_status": {"box_attached": True, "delivered": False},
                "vision_detections": [
                    {
                        "label": "Person",
                        "confidence": 81.4,
                        "is_threat": False,
                        "owner_id": 3,
                        "bbox": {"x": 14.5, "y": 22.8, "w": 30.2, "h": 40.0},
                    },
                ],
            },
            {
                "bot_id": "Warden",
                "status": "ALERT",
                "battery_pct": 69,
                "system_info": {"free_heap": 119000, "psram": 260000},
                "wifi_rssi": -70,
                "ip_address": "192.168.0.103",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "hazard_data": {
                    "gas_ppm": 1850.0,
                    "gas_alert": True,
                    "fire_detected": True,
                    "temperature_c": 58.8,
                },
                "door_sweep_status": {"in_progress": True, "current_room_checking": "Storage"},
                "vision_detections": [
                    {
                        "label": "Flame",
                        "confidence": 96.5,
                        "is_threat": True,
                        "owner_id": None,
                        "bbox": {"x": 8.0, "y": 12.0, "w": 35.0, "h": 45.0},
                    },
                ],
            },
        ],
        "incidents": [
            {
                "id": "INC-FIRE-001",
                "title": "Fire and gas hazard detected",
                "severity": "CRITICAL",
                "type": "FIRE",
                "message": "Warden detected a severe gas leak with active flames.",
                "bot_id": "Warden",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "active": True,
            },
        ],
    },
    {
        "name": "Intruder Threat & Medical Emergency",
        "automatic_emergency_called": True,
        "emergency_type": "POLICE_AND_AMBULANCE",
        "bots": [
            {
                "bot_id": "Pathfinder",
                "status": "PATROL",
                "battery_pct": 87,
                "system_info": {"free_heap": 129000, "psram": 256000},
                "wifi_rssi": -60,
                "ip_address": "192.168.0.101",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "map_packet": {
                    "total_snaps": 10,
                    "snap_index": 7,
                    "x_coord": 0.52,
                    "y_coord": 0.38,
                    "ultrasonic_distances_cm": [50, 50, 48, 46, 45, 44, 43, 42, 41, 41, 41, 43, 44, 45, 47, 48, 50, 52, 54],
                    "has_door": False,
                },
                "vision_detections": [
                    {
                        "label": "class_door",
                        "confidence": 79.0,
                        "is_threat": False,
                        "owner_id": None,
                        "bbox": {"x": 16.2, "y": 27.1, "w": 14.8, "h": 36.2},
                    },
                ],
            },
            {
                "bot_id": "Guardian",
                "status": "ALERT",
                "battery_pct": 73,
                "system_info": {"free_heap": 112000, "psram": 248000},
                "wifi_rssi": -66,
                "ip_address": "192.168.0.102",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "wake_word_triggered": True,
                "wake_word_label": "Help",
                "first_aid_status": {"box_attached": False, "delivered": False},
                "vision_detections": [
                    {
                        "label": "INTRUDER - WEAPON DETECTED",
                        "confidence": 94.7,
                        "is_threat": True,
                        "owner_id": 13,
                        "bbox": {"x": 18.0, "y": 14.0, "w": 36.0, "h": 50.0},
                    },
                ],
            },
            {
                "bot_id": "Warden",
                "status": "PATROL",
                "battery_pct": 70,
                "system_info": {"free_heap": 121000, "psram": 261000},
                "wifi_rssi": -62,
                "ip_address": "192.168.0.103",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "hazard_data": {
                    "gas_ppm": 230.0,
                    "gas_alert": False,
                    "fire_detected": False,
                    "temperature_c": 29.1,
                },
                "door_sweep_status": {"in_progress": False, "current_room_checking": None},
                "vision_detections": [
                    {
                        "label": "Clear",
                        "confidence": 92.0,
                        "is_threat": False,
                        "owner_id": None,
                        "bbox": {"x": 11.0, "y": 18.0, "w": 38.0, "h": 42.0},
                    },
                ],
            },
        ],
        "incidents": [
            {
                "id": "INC-INTRU-001",
                "title": "Intruder threat detected",
                "severity": "HIGH",
                "type": "INTRUDER",
                "message": "Guardian identified an armed intruder and wake-word help signal.",
                "bot_id": "Guardian",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "active": True,
            },
        ],
    },
    {
        "name": "Hardware Failure / Offline",
        "automatic_emergency_called": False,
        "emergency_type": None,
        "bots": [
            {
                "bot_id": "Pathfinder",
                "status": "OFFLINE",
                "battery_pct": 0,
                "system_info": {"free_heap": 0, "psram": 0},
                "wifi_rssi": -128,
                "ip_address": "0.0.0.0",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "map_packet": {
                    "total_snaps": 0,
                    "snap_index": 0,
                    "x_coord": 0.0,
                    "y_coord": 0.0,
                    "ultrasonic_distances_cm": [0] * 19,
                    "has_door": False,
                },
                "vision_detections": [],
            },
            {
                "bot_id": "Guardian",
                "status": "PATROL",
                "battery_pct": 65,
                "system_info": {"free_heap": 107000, "psram": 247000},
                "wifi_rssi": -67,
                "ip_address": "192.168.0.102",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "wake_word_triggered": False,
                "wake_word_label": "Hi ESP",
                "first_aid_status": {"box_attached": True, "delivered": False},
                "vision_detections": [
                    {
                        "label": "Person",
                        "confidence": 78.0,
                        "is_threat": False,
                        "owner_id": 5,
                        "bbox": {"x": 14.0, "y": 22.0, "w": 28.0, "h": 42.0},
                    },
                ],
            },
            {
                "bot_id": "Warden",
                "status": "PATROL",
                "battery_pct": 72,
                "system_info": {"free_heap": 120000, "psram": 260500},
                "wifi_rssi": -66,
                "ip_address": "192.168.0.103",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "hazard_data": {
                    "gas_ppm": 220.0,
                    "gas_alert": False,
                    "fire_detected": False,
                    "temperature_c": 28.6,
                },
                "door_sweep_status": {"in_progress": False, "current_room_checking": None},
                "vision_detections": [
                    {
                        "label": "Normal",
                        "confidence": 80.0,
                        "is_threat": False,
                        "owner_id": None,
                        "bbox": {"x": 12.0, "y": 18.0, "w": 32.0, "h": 40.0},
                    },
                ],
            },
        ],
        "incidents": [
            {
                "id": "INC-OFFLINE-001",
                "title": "Pathfinder offline",
                "severity": "MEDIUM",
                "type": "INTRUDER",
                "message": "Pathfinder lost connection and is not responding.",
                "bot_id": "Pathfinder",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "active": True,
            },
        ],
    },
]

current_scenario_index = 0


def get_current_scenario() -> Dict[str, Any]:
    scenario = TEST_SCENARIOS[current_scenario_index]
    payload = {
        "type": "TELEMETRY_FRAME",
        "scenario_index": current_scenario_index + 1,
        "scenario_count": len(TEST_SCENARIOS),
        "scenario_name": scenario["name"],
        "bots": scenario["bots"],
        "incidents": scenario.get("incidents", []),
        "automatic_emergency_called": scenario.get("automatic_emergency_called", False),
        "emergency_type": scenario.get("emergency_type"),
    }
    return {
        "scenario_index": current_scenario_index + 1,
        "scenario_count": len(TEST_SCENARIOS),
        "scenario_name": scenario["name"],
        "payload": payload,
    }


async def broadcast_current_scenario() -> None:
    await manager.broadcast(get_current_scenario()["payload"])


def get_simulator(request: Request) -> Any:
    """Resolve the running simulator from the FastAPI app state."""
    sim = getattr(request.app.state, "simulator", None)
    if sim is None:
        raise HTTPException(status_code=503, detail="Simulator not initialized")
    return sim


@router.get("/bots", response_model=List[BotStatus])
async def get_bots(simulator: Any = Depends(get_simulator)) -> List[BotStatus]:
    """Return the latest cached bot status snapshot."""
    return [BotStatus(**bot) for bot in simulator.get_bots()]


class BotIPUpdateRequest(BaseModel):
    Pathfinder: str | None = None
    Guardian: str | None = None
    Warden: str | None = None
    bot_ips: Dict[str, str] | None = None


@router.post("/bots/update-ips")
async def update_bot_ips(payload: BotIPUpdateRequest) -> Dict[str, Any]:
    """Update configured bot IP addresses at runtime."""
    settings = get_settings()
    ip_map: Dict[str, str] = payload.bot_ips or {}
    for key in ("Pathfinder", "Guardian", "Warden"):
        if getattr(payload, key):
            ip_map[key] = getattr(payload, key)

    if "Pathfinder" in ip_map:
        settings.PATHFINDER_IP = ip_map["Pathfinder"]
    if "Guardian" in ip_map:
        settings.GUARDIAN_IP = ip_map["Guardian"]
    if "Warden" in ip_map:
        settings.WARDEN_IP = ip_map["Warden"]

    poller.update_ips(ip_map)
    return {
        "status": "ok",
        "bot_ips": settings.bot_ips,
    }


@router.get("/incidents", response_model=List[IncidentLog])
async def get_incidents(simulator: Any = Depends(get_simulator)) -> List[IncidentLog]:
    """Return historical and active incident logs."""
    return [IncidentLog(**incident) for incident in simulator.get_incidents()]


@router.get("/stream/{bot_id}")
async def stream_proxy(bot_id: str) -> Dict[str, Any]:
    """Proxy video stream URL requests for a bot; the actual MJPEG stream is served by the browser using the configured bot IP."""
    settings = get_settings()
    bot_ip = settings.bot_ips.get(bot_id)
    if not bot_ip:
        raise HTTPException(status_code=404, detail=f"Unknown bot: {bot_id}")
    return {
        "status": "ok",
        "bot_id": bot_id,
        "stream_url": f"http://{bot_ip}:81/stream",
    }


@router.post("/telemetry/ingest")
async def ingest_telemetry(payload: TelemetryIngest, simulator: Any = Depends(get_simulator)) -> Dict[str, Any]:
    """Accept real telemetry from ESP32 boards when hardware is available."""

    if payload.kind == "map_packet":
        MapPacket(**payload.payload)
    elif payload.kind == "vision_detection":
        VisionDetection(**payload.payload)

    await manager.broadcast(
        {
            "type": "INGESTED_TELEMETRY",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "bot_id": payload.bot_id,
            "kind": payload.kind,
            "payload": payload.payload,
        }
    )
    return {"status": "accepted", "bot_id": payload.bot_id, "kind": payload.kind}


@router.post("/emergency/manual-call")
async def manual_emergency_call(simulator: Any = Depends(get_simulator)) -> Dict[str, Any]:
    """Trigger a manual emergency dispatch from the dashboard."""
    await _broadcast_emergency_status("manual", "POLICE_AND_AMBULANCE", "manual", simulator)
    return {"status": "ok", "message": "Manual emergency dispatch simulated"}


@router.post("/test/next-scenario")
async def next_test_scenario(simulator: Any = Depends(get_simulator)) -> Dict[str, Any]:
    """Advance to the next test scenario and broadcast its telemetry payload."""
    global current_scenario_index
    current_scenario_index = (current_scenario_index + 1) % len(TEST_SCENARIOS)
    scenario = TEST_SCENARIOS[current_scenario_index]
    payload = get_current_scenario()["payload"]
    await manager.broadcast(payload)

    for bot in scenario["bots"]:
        await _evaluate_automatic_emergency(bot, simulator)

    return {
        "status": "ok",
        "scenario_index": current_scenario_index + 1,
        "scenario_name": scenario["name"],
        "payload": payload,
    }


@router.get("/test/current-scenario")
async def current_test_scenario() -> Dict[str, Any]:
    """Return the currently active test scenario and its payload."""
    return get_current_scenario()


@router.websocket("/ws/telemetry")
async def websocket_endpoint(websocket: WebSocket) -> None:
    """Stream live telemetry frames to connected Expo clients."""
    await manager.connect(websocket)
    await websocket.send_json(get_current_scenario()["payload"])
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket)
