# 17 — Project Gaps & Future Scope

Objective assessment — what's solid, what's partial, what's missing. Verified against the code.

## Fully implemented & solid

- Complete procurement→receipt→QC→stock→issue→production→FG→dispatch→billing chain
- Stock engine correctness: negative-stock prevention, reservation protection, row locking, ledger audit trail, atomic transactions
- Stock buckets (USABLE/QC_HOLD/REJECTED) enforcing quality gating
- Budget reservation lifecycle (PR→PO→payment)
- RBAC with JWT auth
- PO delegation control
- Demand analytics pipeline (12 stages) with dedup + auto-resolve
- Full audit ledger, physical stock audits with variance adjustment
- Inter-branch transfers, supplier payments/advances, customer billing
- Polished UI: animations, sparkles, notifications, responsive scaling

## Partially implemented / needs hardening

| Area | Reality | Gap |
|---|---|---|
| **Auth** | JWT works, RBAC enforced | Dev fallback returns first Active user when no token — **must disable for production**. `jwt_secret` is a dev placeholder. No token refresh/revocation, no password-reset flow, no rate limiting |
| **Migrations** | `Base.metadata.create_all` at boot | Alembic installed but not wired — schema changes aren't versioned/migrated safely for existing data |
| **Analytics scheduling** | Runs on-demand via `/api/ai/analyze` | No cron/celery/background job — alerts only refresh when someone triggers it |
| **Dispatch→invoice** | Dispatch and billing exist | Not fully auto-linked — dispatch doesn't auto-generate invoice; invoice doesn't auto-trigger dispatch (manual linkage) |
| **PR→PO conversion** | Both exist | Manual — planner creates PO from approved PR; no "convert PR to PO" wizard pulling PR lines |
| **Production planning** | BOM + consumption + FG receipt | No MRP (Material Requirements Planning) auto-calculating component needs from production schedule |
| **Notifications** | Bell panel + toasts | In-app only; no email/SMS/push; no backend-generated notification triggers |
| **File uploads** | GRN document upload works | Files stored on local `uploads/` dir — not cloud/object storage; no virus scan, size limits minimal |
| **Multi-tenancy** | Single company, multi-branch | Branches share one DB — fine for one company; not multi-company SaaS |
| **Reporting** | Summary reports | No scheduled report generation, no PDF/Excel export, no custom report builder |
| **Search** | Per-table search | No global cross-module search |

## Static / hardcoded / demo aspects

- `seed.py` inserts **demo data** on first run (suppliers, materials, transactions) — realistic for demo, must be replaced/controlled for production
- `DEFAULT_SETTINGS` in `inventoryData.js` provides fallback settings
- Some UI copy/labels are static
- Dashboard date range defaults to a fixed period stored in localStorage
- `update_demo_data.py`, `init_db.py`, `migrate_finance.py` are manual maintenance scripts

## Security limitations (objective)

- Dev JWT secret hardcoded fallback in `config.py` (`"<existing development JWT secret>"`)
- CORS `allow_origins` includes `"*"` wildcard (alongside specific origins) — tighten for production
- No HTTPS enforcement (dev runs HTTP on localhost)
- No request rate limiting / brute-force protection on login
- File upload lacks content-type/size validation beyond multipart parsing
- `localStorage` token is vulnerable to XSS (standard SPA tradeoff; consider httpOnly cookies for production)
- No audit log of *who* changed what beyond `created_by` fields and `po_audit_log`

## Performance limitations

- `/api/bootstrap` returns the **entire dataset** — fine at demo scale, will not scale to years of transactions; needs pagination/cursor endpoints per module
- `next_code` scans all existing codes to find max — O(n) per code generation; fine now, needs a sequence/counter table at scale
- No DB indexes explicitly defined beyond PK/unique — add indexes on `branch_id`, `material_id`, `txn_date`, `status` for large data
- Analytics loads all history into pandas each run — fine for current volume
- No caching layer

## Database limitations

- `create_all` doesn't alter existing tables — column changes need manual migration
- Float columns for quantities/rates (Decimal used in logic but columns may be Float) — minor precision risk on money at scale; consider `Numeric`
- No DB-level check constraints on every business rule — enforced in Python (consistent but must ensure all write paths use `post_stock_movement`)

## Missing validations / business logic (worth noting)

- Over-receipt is clamped rather than hard-rejected in one path (excess recorded on GRN but `received_qty` clamps) — verify intended behavior
- Negative stock impossible at balance level, but concurrent edge cases rely on row locks — well handled
- Some entities use status="Inactive" instead of DELETE — intentional soft-delete, preserves history (good)

## Possible future enhancements (not gaps — roadmap)

- MRP / auto-requisition suggestions from production schedule + demand forecast
- Scheduled analytics (celery/APScheduler) + email/Slack alerts
- Real ML forecasting (prophet/statsmodels) on top of the demand history
- Redis caching for bootstrap snapshot
- Pagination + per-module endpoints for scale
- PDF/Excel report exports, scheduled reports
- Multi-warehouse bin-level picking optimization
- Barcode/QR scanning for GRN/issue/audit
- Offline-capable mobile app for floor transactions
- Supplier portal, customer portal
- Audit log viewer UI
- WebSocket real-time dashboard updates

## Bottom line

The core is **genuinely solid** — the stock engine, transaction safety, QC gating, budget lifecycle, and analytics rules are real, verified implementations, not mockups. The main work for production is **hardening** (auth secret, CORS, migrations, pagination, scheduled jobs) and **scale** (indexes, per-module fetching). Nothing fundamental is fake or stubbed.
