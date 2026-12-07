"""Authenticated settings, explicit device consent, and energy agent decisions."""
from datetime import timezone
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.api.deps import get_db, get_current_user
from app.models.appliance import Appliance
from app.models.automation import Automation
from app.models.user import User
from app.services.energy_agent import (AgentDecision, AgentSettings, AppliancePermission,
    PRIORITY_COST, permission_map, read_base, run_energy_cycle)
from app.services.simulation import simulator

router = APIRouter()

class Load(BaseModel):
    watts: float = Field(ge=0, le=10000, allow_inf_nan=False)

class SettingsInput(BaseModel):
    enabled: bool
    target_watts: float = Field(gt=0, le=1000000, allow_inf_nan=False)
    mode: Literal['live', 'manual']
    manual_watts: float = Field(ge=0, le=10000, allow_inf_nan=False)

class PermissionInput(BaseModel):
    allowed: bool
    priority: Literal['low', 'medium', 'high', 'essential']

def serialize(row):
    result = {key: getattr(row, key) for key in ('id', 'created_at', 'before_watts', 'after_watts', 'target_watts', 'status', 'details')}
    # SQLite stores naive UTC. Send an explicit offset for correct local rendering.
    value = row.created_at
    result['created_at'] = (value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)).isoformat()
    return result

def state_data(db, user_id):
    apps = db.query(Appliance).filter_by(user_id=user_id).all()
    rules = db.query(Automation).filter_by(user_id=user_id, is_active=True).all()
    config = db.get(AgentSettings, user_id)
    prefs = permission_map(db, apps)
    base = read_base(db, user_id, simulator)
    legacy = config is None
    valid = [q for q in rules if q.target_appliance_id in {a.id for a in apps} and q.threshold_watts > 0]
    settings = {'enabled': bool(valid), 'target_watts': min((q.threshold_watts for q in valid), default=2000),
                'mode': 'manual' if user_id in simulator.overrides else 'live',
                'manual_watts': simulator.overrides.get(user_id, 500)}
    if config is not None:
        settings = {k: getattr(config, k) for k in ('enabled','target_watts','mode','manual_watts')}
    devices = []
    for a in apps:
        thresholds = [q.threshold_watts for q in valid if q.target_appliance_id == a.id]
        pref = prefs.get(a.id)
        priority = pref.priority if pref else 'medium'
        allowed = bool(pref and pref.allowed and priority != 'essential')
        devices.append({'id': a.id, 'name': a.name, 'watts': a.watts, 'active': a.is_active,
                        'thresholds': thresholds, 'allowed': allowed, 'priority': priority,
                        'interruption_cost': PRIORITY_COST[priority]})
    return {'base_watts': base, 'fixed_load': settings['mode'] == 'manual',
            'total_watts': base + sum(a.watts for a in apps if a.is_active),
            'devices': devices, 'settings': settings, 'legacy_mode': legacy,
            'legacy_rules': len(valid)}

@router.get('/state')
async def state(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return state_data(db, user.id)

@router.put('/settings')
async def save_settings(payload: SettingsInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    config = db.get(AgentSettings, user.id)
    if config is None:
        config = AgentSettings(user_id=user.id)
        db.add(config)
    for key, value in payload.model_dump().items():
        setattr(config, key, value)
    db.commit()
    simulator.overrides.pop(user.id, None)
    return state_data(db, user.id)

@router.put('/permissions/{appliance_id}')
async def save_permission(appliance_id: int, payload: PermissionInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if not db.query(Appliance).filter_by(id=appliance_id, user_id=user.id).first():
        raise HTTPException(404, 'Appliance not found')
    pref = db.get(AppliancePermission, appliance_id)
    if pref is None:
        pref = AppliancePermission(appliance_id=appliance_id)
        db.add(pref)
    pref.priority = payload.priority
    pref.allowed = payload.allowed and payload.priority != 'essential'
    db.commit()
    return state_data(db, user.id)

@router.get('/decisions')
async def decisions(limit: int = Query(20, ge=1, le=100), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return [serialize(r) for r in db.query(AgentDecision).filter_by(user_id=user.id).order_by(AgentDecision.id.desc()).limit(limit).all()]

@router.post('/optimize')
async def optimize(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    config = db.get(AgentSettings, user.id)
    if config is None or not config.enabled:
        raise HTTPException(409, 'Save your agent settings and enable the agent before optimizing.')
    base = read_base(db, user.id, simulator)
    after = run_energy_cycle(db, user.id, base, record_noop=True)
    db.commit()
    return {'after_watts': after, 'base_watts': base}

# Preserve legacy API clients, but never create example appliances or rules.
@router.post('/run')
async def run(load: Load, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    config = db.get(AgentSettings, user.id)
    if config is not None:
        config.mode, config.manual_watts = 'manual', load.watts
    result = run_energy_cycle(db, user.id, load.watts, record_noop=True)
    db.commit()
    if config is None:
        simulator.overrides[user.id] = load.watts
    data = state_data(db, user.id)
    return {'after_watts': result, 'base_watts': load.watts,
            'has_permissions': any(a['allowed'] if config is not None else a['thresholds'] for a in data['devices'])}

@router.post('/resume')
async def resume(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    config = db.get(AgentSettings, user.id)
    if config is not None:
        config.mode = 'live'
        db.commit()
    simulator.overrides.pop(user.id, None)
    return {'status': 'live'}
