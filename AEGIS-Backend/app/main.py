from typing import Optional

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import manager, router
from app.services.simulator import TelemetrySimulator

app = FastAPI(
    title="A.E.G.I.S. Central Dashboard Server",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)

simulator: Optional[TelemetrySimulator] = None


@app.on_event("startup")
async def startup_event() -> None:
    """Create the simulator once the application is ready."""
    global simulator
    if simulator is None:
        simulator = TelemetrySimulator(manager)
        app.state.simulator = simulator
    # Do not auto-start the simulator on backend startup. This preserves static test scenario payloads
    # until the dashboard user explicitly advances to the next test scenario.


@app.get("/")
async def root() -> dict:
    """Health check for the backend service."""
    return {"status": "online", "system": "A.E.G.I.S. Backend active"}


@app.post("/api/v1/incidents/report")
async def report_incident(payload: dict) -> dict:
    """Broadcast an incident report to all connected clients."""
    await manager.broadcast({"type": "ALERT", "payload": payload})
    return {"status": "success", "received": payload}