"""Opt-in observation inbox. No clock synchronization or robot commands."""

import secrets
import time
from typing import Literal

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from .vision import MAX_AGE


class ObjectPoint(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    label: Literal["cup", "apple", "bottle"]
    center: tuple[float, float]
    confidence: float = Field(ge=0.55, le=1)
    estimate_mm: tuple[float, float] | None = None


class Observation(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    version: Literal[1]
    session: str
    frame_id: int = Field(gt=0)
    captured_ms: int = Field(gt=0)
    sent_ms: int = Field(gt=0)
    nonce: str
    calibration_id: str | None
    test: bool
    objects: list[ObjectPoint] = Field(max_length=32)


def inbox(cfg):
    router = APIRouter(prefix="/vision/inbox")
    latest = None
    nonce = None
    issued = 0.0
    deadline = 0.0

    def check(token):
        if not cfg.observation_session or not cfg.observation_token:
            raise HTTPException(404, "inbox_disabled")
        if (
            not cfg.api_token
            or not token
            or not secrets.compare_digest(
                cfg.observation_token.encode(), token.encode()
            )
        ):
            raise HTTPException(401, "observation_token_required")

    @router.get("/challenge")
    async def challenge(x_observation_token: str = Header("")):
        nonlocal issued, nonce
        check(x_observation_token)
        nonce, issued = secrets.token_hex(16), time.monotonic()
        return {"nonce": nonce}

    @router.post("")
    async def receive(packet: Observation, x_observation_token: str = Header("")):
        nonlocal latest, deadline, nonce
        check(x_observation_token)
        age = packet.sent_ms - packet.captured_ms
        if packet.session != cfg.observation_session:
            raise HTTPException(403, "unknown_session")
        if packet.nonce != nonce or (latest and packet.frame_id <= latest.frame_id):
            raise HTTPException(409, "replay")
        nonce = None
        # Both intervals use a single clock each. Their sum conservatively bounds age.
        if age < 0 or age + (time.monotonic() - issued) * 1000 >= MAX_AGE:
            raise HTTPException(409, "stale")
        if not packet.calibration_id and any(obj.estimate_mm for obj in packet.objects):
            raise HTTPException(422, "missing_calibration")
        latest = packet
        deadline = issued + (MAX_AGE - age) / 1000
        return {"accepted": True}

    @router.get("")
    async def current(x_observation_token: str = Header("")):
        check(x_observation_token)
        return latest if time.monotonic() < deadline else None

    return router
