"""Utility-based load shedding for VoltVision's virtual appliance simulator.

No LLM or new dependencies. Only explicitly authorized appliances can be
switched off; the agent never switches devices back on automatically.
"""
from dataclasses import asdict, dataclass
from itertools import combinations
from math import isfinite
from datetime import datetime, timezone
from typing import Iterable, Mapping

from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String, JSON
from app.database import Base
from app.models.appliance import Appliance
from app.models.automation import Automation

MAX_CANDIDATES = 16  # bound exponential search to 65,536 combinations


class AgentDecision(Base):
    __tablename__ = 'agent_decisions'
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False, index=True)
    created_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None))
    before_watts = Column(Float, nullable=False)
    after_watts = Column(Float, nullable=False)
    target_watts = Column(Float, nullable=False)
    status = Column(String, nullable=False)
    details = Column(JSON, nullable=False)


# New tables are additive: create_all upgrades existing SQLite databases
# without modifying or deleting existing user, appliance or decision records.
PRIORITY_COST = {'low': 1, 'medium': 3, 'high': 9, 'essential': 27}


class AgentSettings(Base):
    __tablename__ = 'agent_settings'
    user_id = Column(Integer, ForeignKey('users.id'), primary_key=True)
    enabled = Column(Boolean, nullable=False, default=False)
    target_watts = Column(Float, nullable=False, default=2000)
    mode = Column(String, nullable=False, default='live')
    manual_watts = Column(Float, nullable=False, default=500)


class AppliancePermission(Base):
    __tablename__ = 'agent_appliance_permissions'
    appliance_id = Column(Integer, ForeignKey('appliances.id', ondelete='CASCADE'), primary_key=True)
    allowed = Column(Boolean, nullable=False, default=False)
    priority = Column(String, nullable=False, default='medium')


def permission_map(db, rows):
    ids = [a.id for a in rows]
    if not ids:
        return {}
    return {p.appliance_id: p for p in db.query(AppliancePermission).filter(
        AppliancePermission.appliance_id.in_(ids)).all()}


def read_base(db, user_id, simulator):
    config = db.get(AgentSettings, user_id)
    if config is not None:
        return config.manual_watts if config.mode == 'manual' else simulator.base_watts
    return simulator.read(user_id)


@dataclass(frozen=True)
class Device:
    id: int
    name: str
    watts: float
    active: bool
    authorized: bool = False
    interruption_cost: int = 1  # larger means harder to interrupt


@dataclass(frozen=True)
class Plan:
    off_ids: tuple[int, ...]
    before_watts: float
    expected_watts: float
    target_watts: float
    alternatives: int
    score: tuple[float, int, float, int]
    status: str
    comparison: tuple = ()  # detailed alternatives for small, explainable scenarios


def plan_load(base_watts: float, devices: Iterable[Device], target_watts: float) -> Plan:
    """Exact bounded subset search, minimizing a lexicographic utility loss.

    First minimize unresolved overload, then interruption cost, then needless
    reduction below target, then number of interrupted devices. IDs break ties.
    """
    devices = tuple(devices)
    if any(not isfinite(v) or v < 0 for v in (base_watts, target_watts)) or target_watts == 0:
        raise ValueError('base must be nonnegative and target must be positive')
    if len({d.id for d in devices}) != len(devices):
        raise ValueError('duplicate appliance IDs')
    if any(not isfinite(d.watts) or d.watts <= 0 or d.interruption_cost < 1 for d in devices):
        raise ValueError('invalid appliance wattage or interruption cost')
    before = round(base_watts + sum(d.watts for d in devices if d.active), 6)
    eligible = sorted((d for d in devices if d.active and d.authorized), key=lambda d: d.id)

    def score(group):
        after = round(before - sum(d.watts for d in group), 6)
        return (round(max(0, after - target_watts), 6),
                sum(d.interruption_cost for d in group),
                round(max(0, target_watts - after), 6), len(group))

    if before <= target_watts:
        return Plan((), before, before, target_watts, 1, score(()), 'within_limit')
    if len(eligible) > MAX_CANDIDATES:
        return Plan((), before, before, target_watts, 0, score(()), 'search_limit')
    best = ()
    best_key = (score(best), ())
    evaluated = 0
    comparison = []
    for count in range(len(eligible) + 1):
        for group in combinations(eligible, count):
            evaluated += 1
            key = (score(group), tuple(d.id for d in group))
            if len(eligible) <= 4:
                comparison.append({"off_ids": key[1], "expected_watts": round(before - sum(d.watts for d in group), 6), "score": key[0]})
            if key < best_key:
                best, best_key = group, key
    expected = round(before - sum(d.watts for d in best), 6)
    status = 'target_met' if expected <= target_watts else 'target_unreachable'
    return Plan(tuple(d.id for d in best), before, expected, target_watts,
                evaluated, best_key[0], status, tuple(comparison))


def run_energy_cycle(db, user_id: int, base_watts: float,
                     interruption_costs: Mapping[int, int] | None = None, *, record_noop: bool = False) -> float:
    """Observe, search, act, verify and record in the caller's transaction.

    Explicit settings use a single household target and per-device consent.
    Old accounts without settings retain their existing threshold rules.
    """
    costs = interruption_costs or {}
    rows = db.query(Appliance).filter(Appliance.user_id == user_id).all()
    before = round(base_watts + sum(a.watts for a in rows if a.is_active), 6)
    config = db.get(AgentSettings, user_id)
    if config is not None:
        if not config.enabled:
            return before
        target = config.target_watts
        permissions = permission_map(db, rows)
        eligible = {i for i, p in permissions.items()
                    if p.allowed and p.priority != 'essential'}
        costs = {i: PRIORITY_COST.get(p.priority, 3) for i, p in permissions.items()}
        if before <= target and not record_noop:
            return before
    else:
        rules = db.query(Automation).filter(Automation.user_id == user_id,
                                            Automation.is_active.is_(True)).all()
        owned_ids = {a.id for a in rows}
        valid_rules = [r for r in rules if r.target_appliance_id in owned_ids and r.threshold_watts > 0]
        breached = [r for r in valid_rules if before > r.threshold_watts]
        if not valid_rules or (not breached and not record_noop):
            return before
        target = min(r.threshold_watts for r in (breached or valid_rules))
        eligible = {r.target_appliance_id for r in breached}
    owned = {a.id: a for a in rows}
    if any(not isfinite(a.watts) or a.watts <= 0 for a in rows):
        db.add(AgentDecision(user_id=user_id, before_watts=before, after_watts=before,
                             target_watts=target, status='invalid_appliance_data', details={}))
        return before
    state = [Device(a.id, a.name, a.watts, a.is_active, a.id in eligible,
                    costs.get(a.id, 1)) for a in rows]
    plan = plan_load(base_watts, state, target)
    for appliance_id in plan.off_ids:
        owned[appliance_id].is_active = False
    db.flush()
    # Re-read persisted simulated state, not the predicted result alone.
    observed = db.query(Appliance).filter(Appliance.user_id == user_id).populate_existing().all()
    after = round(base_watts + sum(a.watts for a in observed if a.is_active), 6)
    verified = abs(after - plan.expected_watts) < 1e-5
    status = plan.status if verified else 'verification_failed'
    if not plan.off_ids:
        previous = db.query(AgentDecision).filter_by(user_id=user_id).order_by(AgentDecision.id.desc()).first()
        if previous and previous.status == status and previous.target_watts == target and abs(previous.after_watts - after) < 1e-5 and previous.details.get('state') == [asdict(d) for d in state]:
            return after
    db.add(AgentDecision(user_id=user_id, before_watts=before, after_watts=after,
                         target_watts=target, status=status,
                         details={'state': [asdict(d) for d in state],
                                  'plan': asdict(plan), 'verified': verified,
                                  'reduction_watts': round(before - after, 6)}))
    return after
