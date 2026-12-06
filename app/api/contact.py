import hashlib
import re

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.ratelimit import check_rate_limit
from app.models import Conversation, Lead, Message, User
from app.services.sheets import log_turn

router = APIRouter(prefix="/api/contact", tags=["contact"])


class WebsiteEnquiry(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=5, max_length=180)
    service: str = Field(min_length=1, max_length=120)
    budget: str = Field(default="Not specified", max_length=80)
    message: str = Field(min_length=1, max_length=3000)
    website: str = Field(default="", max_length=200)


@router.post("/enquiry")
def submit_website_enquiry(payload: WebsiteEnquiry, request: Request, db: Session = Depends(get_db)):
    """Store a website enquiry in Marist and forward it to the configured leads sheet."""
    check_rate_limit(request)
    if payload.website.strip():
        return {"ok": True}

    name, email = payload.name.strip(), payload.email.strip().lower()
    service, message = payload.service.strip(), payload.message.strip()
    if not name or not re.fullmatch(r"[^\\s@]+@[^\\s@]+\\.[^\\s@]+", email):
        raise HTTPException(status_code=422, detail="Please enter a valid name and email address.")
    if not service or not message:
        raise HTTPException(status_code=422, detail="Please complete the required enquiry fields.")

    # The existing schema uses a unique contact key for each visitor.
    contact_key = "webform-" + hashlib.sha256(email.encode("utf-8")).hexdigest()[:24]
    user = db.query(User).filter(User.phone_number == contact_key).first()
    if not user:
        user = User(phone_number=contact_key, name=name, preferred_language="en")
        db.add(user)
        db.flush()
    else:
        user.name = name

    conversation = Conversation(user_id=user.id, status="HUMAN_REVIEW")
    db.add(conversation)
    db.flush()
    details = (
        f"Website project enquiry\\nName: {name}\\nEmail: {email}\\n"
        f"Service: {service}\\nBudget: {payload.budget.strip() or 'Not specified'}\\n"
        f"Project details: {message}"
    )
    db.add(Message(conversation_id=conversation.id, direction="inbound",
                   message_type="website_enquiry", content=details, language="en"))
    db.add(Lead(conversation_id=conversation.id, status="NEW", priority="MEDIUM", contact_name=name))
    db.commit()

    log_turn(conversation=f"website-enquiry:{conversation.id}", channel="Website enquiry",
             message=details, reply="New website enquiry received; human follow-up required.",
             email=email, name=name, interest=service)
    return {"ok": True, "lead_id": conversation.id}
