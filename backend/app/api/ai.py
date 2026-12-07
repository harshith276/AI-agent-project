import httpx
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func
from pydantic import BaseModel, Field
from typing import Dict, Any
from datetime import date

from app.api.deps import get_db, get_current_user
from app.models.user import User
from app.models.usage import UsageLog
from app.models.appliance import Appliance
from app.services.billing import calculate_slab_bill
from app.core.config import settings

router = APIRouter()
class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)

@router.get("/budget-warning", response_model=Dict[str, Any])
async def get_budget_warning(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    today = date.today()
    units = db.query(func.sum(UsageLog.kwh_consumed)).filter_by(user_id=current_user.id, date=today).scalar() or 0.0
    projected = calculate_slab_bill(units * 30)
    budget = current_user.budget or 0.0
    return {"warning": f"Estimated monthly bill ₹{projected:.2f} exceeds your ₹{budget:.2f} budget." if projected > budget else None}

# NOTE: This endpoint is intentionally stateless.
# No chat messages are written to the database — every call is independent.
@router.post("/chat", response_model=Dict[str, Any])
async def chat_with_ai(
    request: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    try:
        # 1. Gather context — budget
        budget = current_user.budget

        # 2. Calculate total kWh consumed this month
        today = date.today()
        start_of_month = today.replace(day=1)

        total_kwh = db.query(func.sum(UsageLog.kwh_consumed)).filter(
            UsageLog.user_id == current_user.id,
            func.date(UsageLog.recorded_at) >= start_of_month
        ).scalar() or 0.0

        total_kwh = round(total_kwh, 2)
        current_bill_amount = calculate_slab_bill(total_kwh)

        # 3. Fetch currently active appliances from the database
        active_appliances = db.query(Appliance).filter(
            Appliance.user_id == current_user.id,
            Appliance.is_active == True
        ).all()

        if active_appliances:
            active_names = ", ".join(a.name for a in active_appliances)
            active_watts = sum(a.watts for a in active_appliances)
            appliance_context = (
                f"The user currently has these appliances turned ON: {active_names} "
                f"(total active load: {active_watts}W). "
            )
        else:
            appliance_context = "The user currently has no appliances turned ON. "

        # 4. Construct the prompt with full context
        prompt = (
            f"You are Volt, a highly advanced and concise home energy advisor. "
            f"The user's monthly budget is \u20b9{budget} and they have consumed {total_kwh} kWh so far this month. "
            f"Based on demonstration slab tariffs, their current bill is estimated at \u20b9{current_bill_amount}. "
            f"{appliance_context}"
            f"The user asks: {request.message}\n\n"
            f"CRITICAL RULES FOR YOUR RESPONSE:\n"
            f"1. Be extremely concise, conversational, and direct.\n"
            f"2. Never use more than 2 or 3 short bullet points.\n"
            f"3. Do not write introductory or concluding essays. Give the answer immediately."
        )

        # 5. Send request to local Ollama (no response stored in DB — stateless)
        ollama_url = settings.OLLAMA_URL.rstrip("/") + "/api/generate"
        payload = {
            "model": settings.OLLAMA_MODEL,
            "prompt": prompt,
            "stream": False
        }

        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(ollama_url, json=payload)
            response.raise_for_status()
            data = response.json()
            return {"response": data.get("response", "I'm sorry, I couldn't generate a response.")}

    except Exception as e:
        
        return {"response": "Local Ollama assistant unavailable. Start Ollama and install the configured model. The energy optimization agent works independently."}
