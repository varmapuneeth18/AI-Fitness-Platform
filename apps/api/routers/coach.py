import base64
import binascii
from datetime import date as date_type
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

import dates
import models
from agents import coach
from database import get_db
from dependencies import get_current_user

router = APIRouter(prefix="/coach", tags=["coach"])

MAX_IMAGE_BYTES = 4 * 1024 * 1024


class ImageIn(BaseModel):
    media_type: Literal["image/jpeg", "image/png", "image/webp", "image/gif"]
    data: str = Field(..., description="Base64, without the data: prefix")


class ChatRequest(BaseModel):
    message: str = Field("", max_length=4000)
    image: Optional[ImageIn] = None
    # The user's local date, so "today" and "yesterday" mean what they mean to the user.
    today: Optional[date_type] = None


@router.post("/chat")
def chat_with_coach(req: ChatRequest, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    # Plain `def`: FastAPI runs it in a worker thread, so the blocking API calls don't stall the server.
    if not req.message.strip() and req.image is None:
        raise HTTPException(status_code=400, detail="Send a message or a photo")
    today = req.today or date_type.today()
    if dates.is_future(today):
        raise HTTPException(status_code=400, detail="Invalid date")
    image = None
    if req.image is not None:
        try:
            raw = base64.b64decode(req.image.data, validate=True)
        except (binascii.Error, ValueError):
            raise HTTPException(status_code=400, detail="The photo couldn't be read")
        if len(raw) > MAX_IMAGE_BYTES:
            raise HTTPException(status_code=413, detail="Photo is too large (max 4 MB)")
        image = {"media_type": req.image.media_type, "data": req.image.data}
    try:
        return coach.chat(db, user, req.message.strip(), today, image=image)
    except coach.CoachUnavailable as e:
        raise HTTPException(status_code=503, detail=str(e))


@router.get("/conversation")
def get_conversation(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    return coach.transcript(db, user)


@router.post("/conversation/new")
def start_new_conversation(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    thread = coach.new_thread(db, user)
    return {"thread_id": thread.id, "messages": []}


@router.get("/memories")
def list_memories(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    rows = db.query(models.CoachMemory).filter(models.CoachMemory.user_id == user.id).order_by(models.CoachMemory.id).all()
    return [{"id": m.id, "note": m.note, "created_at": m.created_at} for m in rows]


@router.delete("/memories/{memory_id}", status_code=204)
def delete_memory(memory_id: int, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    m = db.query(models.CoachMemory).filter(models.CoachMemory.id == memory_id, models.CoachMemory.user_id == user.id).first()
    if m is None:
        raise HTTPException(status_code=404, detail="Not found")
    db.delete(m)
    db.commit()
