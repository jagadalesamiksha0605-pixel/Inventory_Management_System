# 09 — Technology Stack Explanation

Every technology actually present in the project (verified from `package.json`, `requirements.txt`, `vite.config.js`).

## Frontend

| Tech | What it is | Why used | Where | Alternatives | Fit for Inventory Management System |
|---|---|---|---|---|---|
| **React 18** | UI library | Component-based UI, huge ecosystem, fast | All `src/` | Vue, Angular, Svelte | Industry standard; team familiarity |
| **JSX** | Syntax extension | Write HTML-like UI in JS | All `.jsx` | — (React requires it or `React.createElement`) | Readable component templates |
| **Vite** | Build tool + dev server | Instant HMR, fast builds, ES modules | `vite.config.js`, `npm run dev/build` | Webpack, esbuild, Parcel | Much faster dev experience than Webpack |
| **react-router-dom** | Client-side routing | SPA navigation without reloads | `App.jsx` routes, Sidebar `nav()` | TanStack Router | Standard choice |
| **recharts** | Charting library | Donut, bar, line charts for dashboard | InventoryDonut, StockMovement, etc. | Chart.js, D3 | React-native, simple API |
| **lucide-react** | Icon library | Consistent SVG icons | Icon.jsx, cards | react-icons, FontAwesome | Clean, tree-shakeable |

## Backend

| Tech | What it is | Why used | Where | Alternatives | Fit |
|---|---|---|---|---|---|
| **Python 3.13** | Language | Fast to write, pandas for analytics, huge libs | All `backend/` | Java, Node, Go | Best fit for data-heavy analytics |
| **FastAPI** | Web framework | Auto-validation (Pydantic), auto-docs, async-capable, type hints | `main.py`, all routers | Flask, Django REST, Spring Boot | Modern, minimal boilerplate, self-documenting |
| **Uvicorn** | ASGI server | Runs FastAPI, fast, standard | `uvicorn app.main:app` | Gunicorn+uvicorn workers, Hypercorn | The standard ASGI server |
| **Pydantic v2** | Validation lib | Request body validation → auto 422 | All `*In` payload models | marshmallow, cerberus | Fast, integrates with FastAPI |
| **SQLAlchemy 2.x** | ORM | Maps Python classes→tables, sessions, relationships | `models/`, `database.py`, all routers | Django ORM, raw SQL, Tortoise | Mature, flexible, explicit |
| **psycopg** | PostgreSQL driver | Connects Python→Postgres (v3, binary) | `database.py` via `postgresql+psycopg://` | psycopg2, asyncpg | Modern v3 driver |
| **PostgreSQL** | Relational DB | ACID, relational integrity, JSON support | `current configured database`, 51 tables | MySQL, SQL Server, MongoDB | Correct choice for transactional ERP data |
| **PyJWT** | JWT lib | Sign/verify auth tokens | `security.py` | python-jose, authlib | Standard JWT |
| **pwdlib[argon2]** | Password hashing | argon2 — modern, secure hashing | `security.py` `hash_password` | bcrypt lib | argon2 is the recommended algorithm |
| **pandas** | Data analysis | DataFrames, groupby, windows for demand engine | `analytics/` | polars, pure Python | Essential for the analytics pipeline |
| **numpy** | Numeric computing | Array math under pandas | analytics (transitive) | — | pandas dependency |
| **pydantic-settings** | Config | `.env` → typed Settings | `config.py` | python-dotenv, os.environ | Clean env handling |
| **python-multipart** | File upload | GRN document uploads | `inward.py` `/document` | — | Required for multipart forms |
| **alembic** | DB migrations | Schema versioning (in requirements; `create_all` used at boot instead) | requirements.txt | — | Present for future migrations |
| **pytest + httpx** | Testing | Backend test suite | `backend/tests/` | unittest | `test_inventory_backend.py` |

## Dev tooling / infra

| Tech | Role |
|---|---|
| **Node.js/npm** | Runs Vite + installs frontend deps ONLY — not a runtime backend |
| **Vite proxy** | `/api/*` → `http://127.0.0.1:8000` in dev (`vite.config.js`) |
| **localStorage** | JWT token + UI prefs (`rios:v1:*`, `rios:token`) |
| **Context API** | Global state (`StoreProvider`) — no Redux |
| **CSS (App.css)** | All styling — custom properties, animations, no CSS framework |
| **PostgreSQL `current configured database`** | The single database |

## What is deliberately NOT used

- No Express/Node backend — Python does everything server-side
- No Redux/Zustand — one Context is enough given the bootstrap-snapshot design
- No axios — browser `fetch` only
- No Tailwind/Bootstrap — hand-written CSS (full control over the premium look/animations)
- No Celery/Redis — analytics runs on-demand, not scheduled
- No WebSockets — polling/refresh model (refresh after each mutation)
- No ORM migrations in active use — `Base.metadata.create_all` at startup (alembic installed but not wired)
- No ML library (sklearn/torch) — analytics is rule-based pandas
