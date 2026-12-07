from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.api.deps import get_db, get_current_user
from app.models.user import User
from app.api.agent import Load, run
router = APIRouter()

@router.post('/set-load')
async def set_simulator_load(payload: Load, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    result = await run(payload, db, current_user)
    return {'status': 'ok', 'watts': result['after_watts'], 'user_id': current_user.id}
