from datetime import datetime, timedelta, timezone
from uuid import uuid4

import jwt
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import func
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile as StarletteUploadFile

from app.auth.jwt_handler import decodeJWT
from app.chat.models import ChatMessage, ChatSession
from app.chat.service import generate_chat_reply
from app.detection.service import (
    ImageValidationError,
    MAX_IMAGE_BYTES,
    NVIDIAConfigurationError,
    NVIDIAProviderError,
    analyze_crop_image,
)
from app.model import User
from database import SessionLocal


router = APIRouter(tags=["chat"])


class ChatInput(BaseModel):
    session_id: str | None = Field(default=None, min_length=1, max_length=36)
    message: str | None = Field(default=None, max_length=4000)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_current_user(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> User:
    scheme, separator, token = (authorization or "").partition(" ")
    if not separator or scheme.lower() != "bearer" or not token:
        raise HTTPException(status_code=401, detail="A valid bearer token is required")

    try:
        payload = decodeJWT(token)
    except (jwt.InvalidTokenError, KeyError, TypeError):
        payload = None

    email = payload.get("userID") if payload else None
    user = db.query(User).filter(User.email == email).first() if email else None
    if not user:
        raise HTTPException(status_code=401, detail="The token is invalid or expired")
    return user


def _parse_chat_input(payload: object) -> ChatInput:
    try:
        return ChatInput.model_validate(payload)
    except (ValidationError, TypeError) as exc:
        raise HTTPException(status_code=422, detail="Invalid chat request") from exc


async def _read_chat_input(request: Request) -> tuple[ChatInput, StarletteUploadFile | None]:
    content_type = request.headers.get("content-type", "")
    if content_type.startswith("multipart/form-data"):
        form = await request.form()
        image = form.get("image")
        if image is not None and not isinstance(image, StarletteUploadFile):
            raise HTTPException(status_code=422, detail="The image field must be a file")
        return _parse_chat_input(
            {
                "session_id": form.get("session_id"),
                "message": form.get("message"),
            }
        ), image

    if content_type.startswith("application/json"):
        try:
            payload = await request.json()
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Request body must be valid JSON") from exc
        return _parse_chat_input(payload), None

    raise HTTPException(status_code=415, detail="Use JSON or multipart form data")


def _get_owned_session(db: Session, session_id: str, user_id: int) -> ChatSession:
    session = db.query(ChatSession).filter(ChatSession.id == session_id).first()
    if not session or session.user_id != user_id:
        raise HTTPException(status_code=404, detail="Chat session not found")
    return session


@router.post("/chat")
async def send_chat_message(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    chat_input, image_file = await _read_chat_input(request)
    user_text = (chat_input.message or "").strip()
    if not user_text and image_file is None:
        raise HTTPException(status_code=422, detail="Add a message or upload an image")

    session_id = chat_input.session_id or str(uuid4())
    session = db.query(ChatSession).filter(ChatSession.id == session_id).first()
    if session and session.user_id != user.id:
        raise HTTPException(status_code=404, detail="Chat session not found")
    if not session:
        session = ChatSession(id=session_id, user_id=user.id)
        db.add(session)
        db.flush()

    prior_records = (
        db.query(ChatMessage)
        .filter(ChatMessage.session_id == session.id)
        .order_by(ChatMessage.created_at.desc())
        .limit(8)
        .all()
    )
    prior_messages = [
        {
            "role": message.role,
            "content": message.content,
            "diagnosis": message.diagnosis,
        }
        for message in reversed(prior_records)
    ]

    diagnosis = None
    if image_file is not None:
        try:
            image_bytes = await image_file.read(MAX_IMAGE_BYTES + 1)
            diagnosis = await run_in_threadpool(
                analyze_crop_image,
                image_bytes,
                image_file.content_type,
                user_question=user_text or None,
            )
        except ImageValidationError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
        except NVIDIAConfigurationError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except NVIDIAProviderError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        finally:
            await image_file.close()

    stored_user_text = user_text or "Uploaded a crop image."
    try:
        reply = await run_in_threadpool(
            generate_chat_reply,
            session.summary,
            prior_messages,
            stored_user_text,
            diagnosis,
        )
    except NVIDIAConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except NVIDIAProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    now = datetime.now(timezone.utc)
    assistant_time = now + timedelta(microseconds=1)
    user_message = ChatMessage(
        id=str(uuid4()),
        session_id=session.id,
        role="user",
        content=stored_user_text,
        has_image=image_file is not None,
        created_at=now,
    )
    assistant_message = ChatMessage(
        id=str(uuid4()),
        session_id=session.id,
        role="assistant",
        content=reply.response,
        diagnosis=diagnosis,
        context_related=reply.is_related,
        created_at=assistant_time,
    )
    session.messages.extend([user_message, assistant_message])
    session.summary = reply.summary
    session.updated_at = assistant_time
    if not session.title:
        session.title = (
            (diagnosis or {}).get("predicted_class")
            or user_text
            or "Plant diagnosis"
        )[:120]

    db.commit()
    return {
        "session_id": session.id,
        "assistant_message": {
            "id": assistant_message.id,
            "type": "ai",
            "text": assistant_message.content,
            "diagnosis": assistant_message.diagnosis,
            "context_related": assistant_message.context_related,
            "timestamp": assistant_time,
        },
    }


@router.get("/history")
def list_chat_sessions(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    sessions = (
        db.query(ChatSession)
        .filter(ChatSession.user_id == user.id)
        .order_by(ChatSession.updated_at.desc())
        .limit(100)
        .all()
    )
    session_ids = [session.id for session in sessions]
    message_counts = dict(
        db.query(ChatMessage.session_id, func.count(ChatMessage.id))
        .filter(ChatMessage.session_id.in_(session_ids))
        .group_by(ChatMessage.session_id)
        .all()
    ) if session_ids else {}
    latest_diagnoses = {}
    if session_ids:
        diagnosis_messages = (
            db.query(ChatMessage)
            .filter(
                ChatMessage.session_id.in_(session_ids),
                ChatMessage.role == "assistant",
            )
            .order_by(ChatMessage.created_at.desc())
            .all()
        )
        for message in diagnosis_messages:
            if message.diagnosis is not None:
                latest_diagnoses.setdefault(message.session_id, message.diagnosis)

    return [
        {
            "id": session.id,
            "title": session.title,
            "date": session.updated_at,
            "message_count": message_counts.get(session.id, 0),
            "diagnosis": latest_diagnoses.get(session.id),
        }
        for session in sessions
    ]


@router.get("/history/{session_id}")
def get_chat_session(
    session_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    session = _get_owned_session(db, session_id, user.id)
    return {
        "id": session.id,
        "title": session.title,
        "date": session.updated_at,
        "messages": [
            {
                "id": message.id,
                "type": "ai" if message.role == "assistant" else "user",
                "text": message.content,
                "diagnosis": message.diagnosis,
                "has_image": message.has_image,
                "context_related": message.context_related,
                "timestamp": message.created_at,
            }
            for message in session.messages
        ],
    }


__all__ = ["router"]
