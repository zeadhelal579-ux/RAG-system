"""Encode UTF-8 server-sent events for the Bayan V1 client."""

import json

from pydantic import BaseModel


def event(name: str, payload: dict | BaseModel) -> str:
    if isinstance(payload, BaseModel):
        payload = payload.model_dump(mode="json")
    return (
        f"event: {name}\ndata: {json.dumps(payload, ensure_ascii=False, separators=(',', ':'))}\n\n"
    )
