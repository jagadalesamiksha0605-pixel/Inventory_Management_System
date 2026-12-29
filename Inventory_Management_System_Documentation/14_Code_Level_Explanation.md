# 14 — Code-Level Explanation (key implementations, line by line)

Teaching how the important code actually works. Java comparisons where useful.

---

## 1. `post_stock_movement` — the stock engine heart
**File:** `backend/app/core/transactions.py:101-197`

```python
def post_stock_movement(db, *, branch_id, warehouse_id, zone_id, material_id,
                        qty_delta, txn_type, stock_bucket="USABLE",
                        reference_type, reference_id, ...):
    delta = Decimal(str(round(float(qty_delta), 3)))   # money-safe precision
    if delta == 0: raise HTTPException(400, "...cannot be zero")

    bal = db.scalar(select(StockBalance).where(...).with_for_update())
```
- `*` makes args keyword-only → callers MUST name them → no positional mix-ups
- `Decimal(str(...))` — converts float→string→Decimal to avoid binary float error (300.1 stored exactly)
- `.with_for_update()` → SQL `SELECT ... FOR UPDATE` → **row lock**: second concurrent transaction waits → no lost update

```python
    if bal is None:
        if delta < 0: raise "Insufficient stock (0 available)"
        bal = StockBalance(on_hand_qty=delta, ...)   # first-ever movement creates the balance row
        db.add(bal)
    else:
        new_on_hand = current + delta
        if new_on_hand < 0: raise "Insufficient stock"
        if delta < 0 and stock_bucket == "USABLE" and not ignore_reserved:
            unreserved = on_hand - reserved
            if -delta > unreserved: raise "Insufficient unreserved stock"
        bal.on_hand_qty = new_on_hand
```
- Three guards: can't go negative, can't create negative from nothing, can't issue reserved stock
- Only USABLE bucket checks reservation — QC_HOLD/REJECTED aren't issuable anyway

```python
    txn_no = next_code(db, StockLedger, StockLedger.txn_no, "TXN-", 6)
    ledger = StockLedger(txn_no=txn_no, qty_delta=float(delta),
        reference_type=reference_type, reference_id=reference_id, ...)
    db.add(ledger); db.flush(); return ledger
```
- Every movement writes an immutable ledger row — audit trail
- `db.flush()` pushes to DB within transaction but doesn't commit — caller commits
- **If you removed this function:** no stock would ever change and no audit trail — the entire inventory correctness collapses. Every router calls it for stock changes.

---

## 2. `get_current_user` + `require_permission` — auth & RBAC
**File:** `backend/app/core/security.py`

```python
def get_current_user(creds = Depends(bearer_scheme), db = Depends(get_db)) -> User:
    if creds and creds.credentials:
        payload = jwt.decode(creds.credentials, settings.jwt_secret, algorithms=[...])
        user = db.get(User, int(payload["sub"]))
        if not user or user.status != "Active": raise 401
        return user
    # dev fallback: first Active user when no token
```
- `Depends(bearer_scheme)` extracts `Authorization: Bearer X`
- JWT decode → `sub` = user_id → load user → verify active
- **Fallback:** no token → first Active user (dev convenience — flag for production hardening)

```python
def require_permission(perm_code):
    def checker(user = Depends(get_current_user)) -> User:
        perms = user_permissions(user)
        if "*" in perms or perm_code in perms: return user
        raise HTTPException(403, f"Missing permission: {perm_code}")
    return checker
```
- **Dependency factory** — returns a dependency function; `"*"` = admin wildcard
- Used as `user = Depends(require_permission("issue.write"))` → 403 if lacking

---

## 3. `runApi` — the universal frontend mutation wrapper
**File:** `src/data/store.jsx:116-129`

```jsx
const runApi = useCallback(async (fn, successMsg) => {
  try {
    const res = await fn();        // e.g. apiPost("/api/prs", body)
    await refresh();               // re-fetch entire bootstrap
    if (successMsg) notify(...);   // success toast
    return res;
  } catch (err) {
    notify(err.message, "error");  // error toast with backend detail
    throw err;
  }
}, [refresh, notify]);
```
- **Every** create/update/delete in the app wraps its API call in this → guarantees UI always reflects committed DB state
- No optimistic updates — simple, always consistent
- `useCallback` memoizes so the function identity is stable across renders

---

## 4. `api.js request()` — HTTP client
**File:** `src/data/api.js`

```js
async function request(path, opts = {}) {
  const token = getToken();                          // localStorage
  const headers = { ...(opts.headers || {}) };
  if (!(opts.body instanceof FormData) && !headers["Content-Type"])
    headers["Content-Type"] = "application/json";    // JSON unless file upload
  if (token) headers.Authorization = `Bearer ${token}`;
  const res = await fetch(path, { ...opts, headers });
  const json = await res.json().catch(() => ({detail: text}));
  if (!res.ok) throw new Error(json?.detail || `Request failed (${res.status})`);
  return json;
}
```
- Attaches JWT to every call; throws `Error` with backend's `detail` → `runApi` catches → toast
- `FormData` bodies skip Content-Type (browser sets multipart boundary for uploads)

---

## 5. `decide_inspection` — QC stock split
**File:** `backend/app/routers/inward.py:330-443`

```python
# per line:
post_stock_movement(..., stock_bucket="QC_HOLD", qty_delta=-received_qty)  # out of QC
post_stock_movement(..., stock_bucket="USABLE", qty_delta=+accepted_qty)   # accepted → usable
post_stock_movement(..., stock_bucket="REJECTED", qty_delta=+rejected_qty) # rejected → quarantine
qc.status = "Accepted" if accepted>0 else ("Rejected" if all rejected else "On Hold")
grn.status = "Accepted" if accepted>0 else ...
```
- One transaction moves stock through buckets — partial acceptance handled
- This is why uninspected stock never becomes issuable

---

## 6. `create_grn` — receiving validation
**File:** `backend/app/routers/inward.py:178-300`

Key guards (all verified):
```python
if po.status in ("Cancelled","Closed","Draft"): raise 400
if challan already exists for po: raise "Duplicate GRN"
if mat not on PO: raise "Material X is not on PO"
if PO item fully received: raise "already fully received"
# then: GoodsReceipt(status="Pending QC") + post_stock_movement(QC_HOLD, +qty)
# update PO received_qty → "Partially Received" or "Closed"
```

---

## 7. `compute_window_metrics` — the demand math
**File:** `backend/app/analytics/demand.py:25-74`

```python
cur_start = as_of - Timedelta(days=14)   # last 15 days inclusive
prev_start = cur_start - Timedelta(days=15)  # the 15 before that
# groupby (branch, material):
cur_qty = sum(qty in current window);  prev_qty = sum(qty in prior window)
daily = max(cur_qty/15, last_30d/30)    # conservative daily demand
days active = distinct dates with qty>0 in current window
```
- Compares **equivalent periods** (15d vs prior 15d) — apples-to-apples, not "this week vs last week" which varies by weekday mix
- `baseline_30d_avg = d90_qty/3` — quarterly average normalized to 30 days

---

## 8. `detect_sustained_trends` — the 30% rule
**File:** `backend/app/analytics/trends.py`

```python
growth_pct = (cur_qty - prev_qty) / prev_qty
is_sustained = (growth_pct >= 0.30              # ≥30% growth
    and active_days_current >= 3                # spread over ≥3 days (not one spike)
    and not (bulk_isolated and cur_qty <= prev*1.30))  # not explained by bulk order
```
- Three conditions prevent false positives: magnitude, consistency, outlier-exclusion

---

## 9. `upsert_alerts` — dedup & auto-resolve
**File:** `backend/app/analytics/alert_manager.py`

```python
by_dedup = {a.dedup_key: a for a in existing_all}
for c in candidates:
    if existing: update fields, reopen if Resolved
    else: create ALT-xxxx alert
for alert in existing_all:
    if alert.status=="Open" and alert.dedup_key not in seen_keys:
        alert.status = "Resolved"     # condition cleared → auto-resolve
```
- Re-running analysis updates in place (no duplicates), closes stale alerts

---

## 10. `reserve_for_pr` → `convert_reservation` → budget lifecycle
**File:** `backend/app/core/payments.py:285-321`

```python
def reserve_for_pr(db, pr, user_id):      # PR approved → earmark funds
    # check budget headroom → create BudgetReservation
def convert_reservation(db, pr, po):     # PO created → reservation becomes commitment
def release_reservation(db, pr_id):      # PR cancelled → free funds
def release_for_po_cancel(db, po):       # PO cancelled → release
```
- This is what makes the green/red budget indicator in the PR modal truthful — real reservation math, not decoration.

---

## 11. `direct_po_authority` — delegation check
**File:** `backend/app/core/delegation.py`

```python
if is_plant_manager(user): return {"allowed":True,"mode":"primary"}
d = db.scalar(select(PoDelegation).where(
    delegate_user_id==user.id, active==True,
    valid_from<=today, valid_to>=today).order_by(id.desc()))
return {"allowed": bool(d), "mode":"delegated" if d else None, ...}
```
- Direct PO = Plant Manager OR currently-valid delegate — enforced server-side in `POST /api/pos`.

---

## 12. `StoreProvider.refresh` — the data pump
**File:** `src/data/store.jsx:85-101`

```jsx
const snap = await apiGet(`/api/bootstrap${qs}`);
setData({ ...EMPTY_DATA, ...snap });   // merge over empty defaults → no undefined crashes
```
- One call hydrates all 35 collections; spreading over EMPTY_DATA guarantees every key exists even if backend omits one.

---

## 13. Dashboard replay mechanism
**File:** `src/pages/Dashboard.jsx` + `src/components/Sidebar.jsx`

```jsx
const loc = useLocation();
<div className="dash-wrap" key={loc.key} style={...}>   // key changes per navigation → remount → CSS animations replay
```
- Logo `nav("/")` pushes new history entry → new `location.key` → wrapper remounts → all entrance animations replay. No reload, no refetch (data already in context).
