# 04 — Frontend Architecture (React + Vite)

## Entry & boot sequence

1. `index.html` loads `/src/main.jsx`
2. `main.jsx` (5 lines) mounts `<App/>` inside `<StoreProvider>`
3. `App.jsx` renders the shell: `<Sidebar/>` + `<Header/>` + `<Routes>` for the 15 pages + global sparkle listener + toast
4. `StoreProvider` (`src/data/store.jsx`) restores a stored session or requests the loopback-only local demo session, then calls `refresh()` → `GET /api/bootstrap?branch=PLT-01`
5. The response fills `data` context; every page reads via `useStore()`

## State management — StoreProvider (`src/data/store.jsx`)

The entire app's server state lives in ONE React Context:

```jsx
const Ctx = createContext(null);
export const useStore = () => useContext(Ctx);
```

`StoreProvider` holds:
- `data` — the full bootstrap snapshot (~35 collections: materials, prs, pos, grns, whstock, ledger, budgets, dashboard, aiOverview...)
- `ui` — persisted UI prefs in `localStorage` under `rios:v1:` prefix (selected plant, date range, settings and read-mode)
- `loading`, `apiError` — fetch status
- `toast` — notification popup (auto-clears in 3s)

Key methods exposed to every page:
- `refresh(branch)` — re-fetch `/api/bootstrap`
- `runApi(fn, successMsg)` — **the universal mutation wrapper**: calls the API fn → `refresh()` → toast. Every create/update/delete in the app goes through this.
- `setColl(key, fn)` — local collection update
- `notify(msg, type)` — toast
- `resetAll()` — POST `/api/ai/analyze` to rerun demand analysis

**Why one context?** The bootstrap endpoint returns the WHOLE dataset at once, so there's no per-page fetching — pages just read slices of `data`. Simple, consistent, no cache invalidation bugs.

## API layer (`src/data/api.js`)

```js
async function request(path, opts = {}) {
  const token = getToken();               // localStorage "rios:token"
  if (token) headers.Authorization = `Bearer ${token}`;
  const res = await fetch(path, { ...opts, headers });
  // parse JSON, throw Error(json.detail) on !res.ok
}
export const apiGet/apiPost/apiPut/apiDelete = ...
```

- JWT stored in `localStorage`, sent as Bearer token on every request. No login form is rendered; local demo startup uses `/api/auth/demo-session`.
- Errors thrown as `Error` with the backend's `detail` message → caught by `runApi` → error toast
- Vite proxy forwards `/api/*` to `http://127.0.0.1:8000` in dev

## Component architecture

### Reusable components (`src/components/`)

| Component | Purpose |
|---|---|
| `CrudPanel.jsx` (278 lines) | **Generic CRUD workhorse** — renders a table + create/edit modal + delete/approve actions driven by a `config` prop (columns, fields, endpoints). Most master-data pages use it. |
| `DataTable.jsx` | Sortable/searchable table wrapper |
| `Modal.jsx` / `Popup.jsx` | Overlay dialogs |
| `Sidebar.jsx` | Logo (clickable → Dashboard, replays entrance animations via location key) + nav grouped by module |
| `Header.jsx` | Top bar: plant selector, date range, notification bell (animated swing + popup with scroll), user menu |
| `KpiCard.jsx` / `StatCard.jsx` | Dashboard metric cards |
| `CountUp.jsx` | Animated number counter |
| `InventoryDonut.jsx`, `StockMovement.jsx`, `TopMaterials.jsx`, `Consumption.jsx`, `AIInsights.jsx`, `Alerts.jsx` | Dashboard chart/panel components (Recharts for charts) |
| `DateRange.jsx`, `SearchBar.jsx`, `Icon.jsx`, `TabbedPage.jsx`, `Factory.jsx`, `NotificationPanel.jsx`, `useTilt.js` | Utilities |

### Pages (`src/pages/`)

Each page is a thin view: reads `data` from `useStore()`, renders tables/cards, calls `runApi(apiPost(...))` on actions. Complex pages have their own modals/forms:

- **Dashboard.jsx** — KPI cards, charts, panels; uses `useLocation().key` as React `key` on `.dash-wrap` so logo re-click remounts and replays entrance animations
- **MaterialMaster.jsx** — materials, categories, suppliers, quotations (via CrudPanel + custom forms)
- **Procurement.jsx** (613 lines) — PRs, POs, quotations comparison, PO delegation, budget indicators
- **InwardGRN.jsx** — gate entries, GRNs, inspections
- **QualityControl.jsx** — inspection queue + accept/reject decisions
- **Warehouse.jsx** — warehouses, zones, stock balances, transfers, audits
- **MaterialIssue.jsx** — issue requests → approval → issues → returns
- **Production.jsx** — production orders, BOM consumption, machines, maintenance
- **FinishedGoods.jsx** — FG receipts
- **Dispatch.jsx** — dispatch orders, gate-out actions
- **Payments.jsx** (476 lines) — supplier invoices, payments, advances, budgets
- **StockAudit.jsx** — physical audit + adjustments
- **Reports.jsx** — wastage, ageing, branch comparison
- **AIIntelligence.jsx** — demand alerts, AI overview
- **Administration.jsx** — users, roles, branches, settings

## Routing (`App.jsx`)

```jsx
<Routes>
  <Route path="/" element={<Dashboard/>}/>
  <Route path="/materials" element={<MaterialMaster/>}/>
  ... 15 routes total
</Routes>
```

Sidebar `nav()` calls `useNavigate()` — client-side, no reload. Logo click does `nav("/")`; because React Router pushes a new history entry with a new `location.key`, Dashboard's keyed wrapper remounts → animations replay.

## Data flow — read path

```
User opens page → useStore().data.xxx → render
                        ▲
        GET /api/bootstrap (once per plant switch / after mutation)
                        │
        FastAPI aggregates all tables → one JSON snapshot
```

## Data flow — write path

```
User submits form → runApi(() => apiPost("/api/prs", body), "PR created")
   → fetch POST → FastAPI validates (Pydantic) → business logic → DB commit
   → runApi calls refresh() → new bootstrap → UI re-renders with new data
   → success toast
```

**Every mutation is followed by a full bootstrap refresh** — simple and always consistent; no optimistic updates, no per-endpoint cache patching.

## Cross-cutting frontend features

- **Entrance animations**: `.dash-wrap` plays `dashIn` (1s fade+rise); KPI/stat cards alternate `inLeft`/`inRight` with ~110ms stagger; 6 panels cascade 500ms→1.1s. Uses CSS `translate` property so it composes with `.tilt` hover transforms without conflict.
- **Tilt cards**: `useTilt.js` + `.tilt` class — perspective rotateX/rotateY on hover only (`transform:none` at rest — this fixed a text-blur bug).
- **Global sparkle**: delegated `click` listener on `document` (capture phase) in `App.jsx` — spawns 18–25 golden particles at cursor; skips keyboard clicks (`e.detail===0`) and form fields; `pointer-events:none`; respects `prefers-reduced-motion`.
- **Notifications**: bell swing on hover, popup with `notifIn`/`notifOut` animations, inner scroll + bottom fade.
- **Toast**: `notify()` → `.toast` element, 3s auto-dismiss.
- **Responsive**: `fluid` mode scales the whole app canvas via `transform: scale()` — which is why the always-on `.tilt` transform caused blurry text (fixed).

## Component communication

- Parent→child: props
- Child→parent: callback props / `runApi`
- App-wide: `useStore()` context
- No Redux, no prop drilling beyond 2 levels — context carries everything.
