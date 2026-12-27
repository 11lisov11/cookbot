"""Opt-in observation inbox. No clock synchronization or robot commands."""

import math
import secrets
import time
from typing import Literal

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .vision import LABELS, MAX_AGE


class ObjectPoint(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    label: Literal["cup", "apple", "bottle"]
    center: tuple[float, float]
    confidence: float = Field(ge=0.55, le=1)
    estimate_mm: tuple[float, float] | None = None


class Packet(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    session: str = Field(min_length=1, max_length=128)
    frame_id: int = Field(gt=0)
    captured_ms: int = Field(gt=0)
    nonce: str
    calibration_id: str | None = Field(max_length=128)
    test: bool
    objects: list[ObjectPoint] = Field(max_length=32)


class LegacyObservation(Packet):
    version: Literal[1]
    sent_ms: int = Field(gt=0)


class Observation(Packet):
    version: Literal[2]
    camera_session: str = Field(min_length=1, max_length=128)
    age_ms: int = Field(ge=0)
    statuses: dict[str, Literal["multiple", "uncertain", "missing", "found"]]

    @model_validator(mode="after")
    def consistent(self):
        if set(self.statuses) != set(LABELS.values()):
            raise ValueError("incomplete_classes")
        found = sorted(k for k, v in self.statuses.items() if v == "found")
        if sorted(o.label for o in self.objects) != found:
            raise ValueError("ambiguous_targets")
        return self


class Inbox:
    """One writer on the event loop. Readers take one packet/origin pair."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.latest = None
        self.nonce = None
        self.issued = 0.0
        self.router = APIRouter(prefix="/vision/inbox")
        self.router.get("/challenge")(self.challenge)
        self.router.post("")(self.receive)
        self.router.get("")(self.current)

    def check(self, token):
        if not self.cfg.observation_session or not self.cfg.observation_token:
            raise HTTPException(404, "inbox_disabled")
        if (
            not self.cfg.api_token
            or not token
            or not secrets.compare_digest(
                self.cfg.observation_token.encode(), token.encode()
            )
        ):
            raise HTTPException(401, "observation_token_required")

    async def challenge(self, x_observation_token: str = Header("")):
        self.check(x_observation_token)
        self.nonce, self.issued = secrets.token_hex(16), time.monotonic()
        return {"nonce": self.nonce}

    async def receive(
        self,
        packet: Observation | LegacyObservation,
        x_observation_token: str = Header(""),
    ):
        self.check(x_observation_token)
        if packet.session != self.cfg.observation_session:
            raise HTTPException(403, "unknown_session")
        if packet.nonce != self.nonce or (
            self.latest and packet.frame_id <= self.latest[0].frame_id
        ):
            raise HTTPException(409, "replay")
        if isinstance(packet, LegacyObservation):
            if self.cfg.camera == "pc":
                raise HTTPException(422, "observation_v2_required")
            age = packet.sent_ms - packet.captured_ms
        else:
            age = packet.age_ms
        if (
            not 0 <= age < MAX_AGE
            or time.monotonic() - self.issued >= (MAX_AGE - age) / 1000
        ):
            raise HTTPException(409, "stale")
        if not packet.calibration_id and any(obj.estimate_mm for obj in packet.objects):
            raise HTTPException(422, "missing_calibration")
        self.nonce = None
        self.latest = (packet, self.issued - age / 1000)
        return {"accepted": True, "frame_id": packet.frame_id}

    def read(self):
        pair = self.latest
        if not pair:
            return None, 0
        packet, origin = pair
        age = math.ceil((time.monotonic() - origin) * 1000)
        return (packet if 0 <= age < MAX_AGE else None), age

    async def current(self, x_observation_token: str = Header("")):
        self.check(x_observation_token)
        packet, age = self.read()
        if packet is None:
            return None
        data = packet.model_dump(exclude={"nonce"}, exclude_none=True)
        data["calibration_id"] = packet.calibration_id
        return dict(data, age_ms=age)

    def observe(self, label=None):
        packet, age = self.read()
        if not packet:
            configured = (
                self.cfg.api_token
                and self.cfg.observation_session
                and self.cfg.observation_token
            )
            status = (
                ("stale" if self.latest else "waiting")
                if configured
                else "unconfigured"
            )
            return dict(
                source="pc",
                status=status,
                label=label,
                frame=None,
                target=None,
                objects=[],
                calibrated=False,
                calibration_id=None,
                test=None,
            )
        status = packet.statuses[label] if label else "preview"
        objects = [
            o.model_dump(exclude_none=True) for o in packet.objects if o.label == label
        ]
        return dict(
            source="pc",
            frame=None,
            frame_id=packet.frame_id,
            session=packet.session,
            camera_session=packet.camera_session,
            age_ms=age,
            max_age_ms=MAX_AGE,
            processing_ms=0,
            test=packet.test,
            calibrated=bool(packet.calibration_id),
            calibration_id=packet.calibration_id,
            label=label,
            status=status,
            objects=objects,
            target=objects[0] if objects else None,
        )
