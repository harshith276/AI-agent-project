"""VoltVision API and autonomous five-second perception/action cycle."""
import asyncio
import logging
from contextlib import asynccontextmanager, suppress
from datetime import datetime
from pathlib import Path
from fastapi.responses import FileResponse
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func
from app.database import Base, engine, SessionLocal
from app.models.user import User
from app.models.usage import UsageLog
from app.services.energy_agent import run_energy_cycle, read_base
from app.services.simulation import simulator
from app.services.billing import calculate_slab_bill
from app.api import auth, user, appliances, usage, ai, automations, simulator as simulator_api, agent
from app.api.deps import user_from_token

logger = logging.getLogger(__name__)
connections: dict[int, set[WebSocket]] = {}

async def broadcast(user_id, payload):
    for ws in tuple(connections.get(user_id, ())):
        try:
            await asyncio.wait_for(ws.send_json(payload), timeout=2)
        except Exception:
            connections.get(user_id, set()).discard(ws)

async def run_simulator_task():
    while True:
        simulator.advance()
        timestamp = datetime.now()
        payloads = []
        with SessionLocal() as db:
            for user_id, in db.query(User.id).all():
                try:
                    watts = run_energy_cycle(db, user_id, read_base(db, user_id, simulator))
                    increment = watts * 5 / 3_600_000
                    db.add(UsageLog(user_id=user_id, watts=watts, kwh_consumed=increment,
                                    recorded_at=timestamp, date=timestamp.date()))
                    db.flush()
                    today = db.query(func.sum(UsageLog.kwh_consumed)).filter_by(user_id=user_id, date=timestamp.date()).scalar() or 0
                    db.commit()
                    payloads.append((user_id, {'current_watts': round(watts, 2), 'kwh_increment': round(increment, 6),
                                     'total_kwh': round(today, 6), 'projected_bill_inr': calculate_slab_bill(today * 30),
                                     'timestamp': timestamp.strftime('%H:%M:%S')}))
                except Exception:
                    db.rollback()
                    logger.exception('Simulator cycle failed for user %s', user_id)
        for user_id, payload in payloads:
            await broadcast(user_id, payload)
        await asyncio.sleep(5)

@asynccontextmanager
async def lifespan(app):
    Base.metadata.create_all(engine)
    task = asyncio.create_task(run_simulator_task())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task

app = FastAPI(title='VoltVision AI', lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=['http://localhost:5173', 'http://127.0.0.1:5173',
    'http://localhost:5174', 'http://127.0.0.1:5174', 'http://localhost:3000'],
    allow_credentials=True, allow_methods=['*'], allow_headers=['*'])

@app.get('/agent-lab', include_in_schema=False)
@app.get('/demo', include_in_schema=False)
def demo_page():
    return FileResponse(Path(__file__).parent / 'static' / 'agent_demo.html')

@app.get('/')
def home():
    return {'status': 'VoltVision AI API running', 'agent': 'utility-based search'}

for name, module in [('auth', auth), ('user', user), ('appliances', appliances), ('usage', usage),
                     ('ai', ai), ('automations', automations), ('simulator', simulator_api), ('agent', agent)]:
    app.include_router(module.router, prefix=f'/api/{name}', tags=[name])

@app.websocket('/ws/live-status')
async def websocket_endpoint(ws: WebSocket):
    # First frame authenticates, rather than exposing a JWT in the URL.
    await ws.accept()
    user_id = None
    try:
        data = await asyncio.wait_for(ws.receive_json(), timeout=5)
        with SessionLocal() as db:
            user_id = user_from_token(data.get('token', ''), db).id
        connections.setdefault(user_id, set()).add(ws)
        while True:
            await ws.receive_text()
    except (HTTPException, asyncio.TimeoutError, ValueError, AttributeError):
        await ws.close(code=1008)
    except WebSocketDisconnect:
        pass
    finally:
        if user_id is not None:
            connections.get(user_id, set()).discard(ws)
