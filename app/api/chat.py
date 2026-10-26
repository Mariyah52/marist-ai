from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.ratelimit import check_rate_limit
from app.models import Message
from app.services.ai import generate_reply
from app.services.analysis import save_opportunity
from app.services.conversation import get_or_create_conversation, recent_history, inbound_texts
from app.services.analysis import infer_category
from app.services.sheets import log_turn, find_email, find_phone
from app.services.language import detect_language

router = APIRouter(prefix="/api/chat", tags=["chat"])


class ChatTurn(BaseModel):
    session_id: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    message: str = Field(min_length=1, max_length=1000)


@router.post("/turn")
def chat_turn(payload: ChatTurn, request: Request, db: Session = Depends(get_db)):
    """Text chat for the website chat box. Same brain as WhatsApp and voice."""
    check_rate_limit(request)
    text = payload.message.strip()
    user, conversation = get_or_create_conversation(db, f"web:{payload.session_id}")
    language = detect_language(text)
    user.preferred_language = language
    db.add(Message(conversation_id=conversation.id, direction="inbound", message_type="web", content=text, language=language))
    db.flush()
    said = inbound_texts(db, conversation.id)
    email, phone = find_email(said), find_phone(said)
    reply = generate_reply(recent_history(db, conversation.id), channel="web", contact_known=bool(email or phone))
    db.add(Message(conversation_id=conversation.id, direction="outbound", message_type="web", content=reply, ai_generated=True, language=language))
    save_opportunity(db, conversation, text, reply)
    db.commit()
    log_turn(conversation=f"web:{payload.session_id}", channel="Website chat", message=text, reply=reply,
             whatsapp=phone, email=email, interest=infer_category(" ".join(said)) or "")
    return {"reply": reply}
