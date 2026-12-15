# JourneyGuard AI: customer journey friction detection (hackathon prototype)

A working prototype that detects why e-commerce shoppers drop off, scores abandonment risk, explains the likely cause, and routes a recovery action to the owning team. **Everything runs locally.** Each cloud service is mimicked by a local mock inside one FastAPI app, and all data is synthetic.

## Presentation

The use-case deck (problem, architecture, mock cloud, five modules, 6-hour plan, scope, evaluation) is in [docs/journeyguard-usecase-deck.pptx](docs/journeyguard-usecase-deck.pptx).

## Run it

Requirements: Python 3.10+ and Node 18+.

```powershell
.\start.ps1          # Windows
./start.sh           # macOS / Linux / Git Bash
```

Then open http://127.0.0.1:8000. The first run installs packages, builds the frontend and trains the model (about 1 minute).

**Developer mode** (hot reload): run `python -m uvicorn app.main:app --port 8000 --reload` in `backend/`, and `npm run dev` in `frontend/`, then open http://localhost:5173.

## Demo script (5 minutes)

1. **Scenario simulator** tab: click *Payment trouble*. Watch the live session panel: snapshot, risk gauge, friction tag, mock LLM reasoning and the customer inbox message.
2. Run *Shipping shock*, *Delivery worrier* and *Unhappy customer* (which also creates an agent ticket with a drafted reply).
3. Run *Recovered sale*: the shopper buys after the recovery message and counts as recovered.
4. Click **Add 30 background shoppers**, then open **Business dashboard**: KPIs, friction and team charts, interventions filtered by team, model metrics.
5. Open **Mock cloud**: the flow, service health per mock service, recent service calls and the raw event stream.
6. **Storefront** tab: shop by hand. Use "Force: payment fails", "Check delivery date", remove items after opening the cart, or "Simulate 10 minutes idle".

## Five modules (one per student)

| Module | Owner | Code |
|---|---|---|
| 1. Storefront and mock payment | Student 1 | `frontend/src/Storefront.jsx`, `backend/app/module1_store.py` (`/api/products`, `/mock-pay/*`) |
| 2. Mock cloud backbone and journey tracking | Student 2 | `backend/app/main.py` (gateway, request log, worker), `module2_backbone.py` (`/api/events`, anonymization, event stream consumer, session snapshot), `db.py` |
| 3. Data and risk prediction | Student 3 | `module3_ml.py` (synthetic data, training, `mock_bucket/`, `/mock-ml/predict`, `/mock-ml/feedback-theme`, `/mock-ml/metrics`) |
| 4. Friction, AI reasoning, recovery | Student 4 | `module4_recovery.py` (friction rules, `/mock-llm/reason`, `/mock-notify/send`, recovery engine) |
| 5. Dashboard, monitoring, integration | Student 5 | `frontend/src/Dashboard.jsx`, `System.jsx`, `Simulator.jsx`, `module5_dashboard.py` (`/api/dashboard/*`, `/api/health`, `/api/demo/*`), start scripts |

## Mock cloud map

| Cloud component | Local mock |
|---|---|
| API gateway | One FastAPI app, one router per service |
| Event stream (Kafka, Kinesis) | SQLite `events` table + background worker |
| Object storage (S3) | `backend/mock_bucket/` (dataset, `model.pkl`, `metrics.json`) |
| ML endpoint | `POST /mock-ml/predict` |
| LLM service | `POST /mock-llm/reason` (templated JSON, same shape a real LLM would return) |
| Notifications | `POST /mock-notify/send` (in-app inbox, team queue, agent tickets) |
| Scheduler | Worker loop every 1.5 s (`config.WORKER_INTERVAL`) |
| Payment gateway | `POST /mock-pay/charge` with a configurable failure rate |
| Monitoring | `request_log` table and `GET /api/health` |

Services call each other over HTTP (`service_client.py`), as cloud services would. `config.MOCK_MODE` keeps the switch to real services in one place (only mocks are implemented).

## Design notes

- **No data leakage:** the risk model is trained and scored on a *session snapshot* (what is known at that moment), not the finished session.
- **Privacy:** raw customer IDs are replaced by a salted hash token at ingest and never stored.
- **Risk levels:** low below 30%, medium 30% to 70%, high above 70% (`config.py`). The engine intervenes when a friction is detected and risk is at least 30%, once per friction per session.
- **Model metrics** are measured on synthetic data only and are not evidence of real-world performance. Delete `backend/mock_bucket/` or call `POST /mock-ml/retrain` to retrain.
