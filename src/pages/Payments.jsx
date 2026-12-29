import { useEffect, useMemo, useState } from "react";
import { X, Wallet, AlertTriangle, Undo2 } from "lucide-react";
import TabbedPage from "../components/TabbedPage";
import CrudPanel from "../components/CrudPanel";
import Modal from "../components/Modal";
import { useStore } from "../data/store";
import { apiGet, apiPost } from "../data/api";
import { F, inr, uomMap, uomOfCode, qtyU } from "../data/inventoryData";
import { statusTip, statusTipCtx, invoiceStatusLabel, paymentStatusLabel } from "../components/statusTips";

const inr2 = (v) => `₹ ${Number(v || 0).toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;

const pillCls = (s) =>
  s === "Paid" || s === "Active" || s === "Recorded" || s === "Fully Paid" || s === "Completed" ? "g" :
  s === "Pending" || s === "Partially Paid" || s === "Partially Received" || s === "Converted" || s === "Advance Paid" ? "o" : "r";

const Pill = ({ s, cls, tip }) => <span className={`pill ${cls ?? pillCls(s)}`} data-tip={tip ?? statusTip(s)}>{s}</span>;

function MiniCard({ label, value, accent, sub }) {
  return (
    <div className="panel" style={{ padding: "10px 14px", display: "flex", flexDirection: "column", gap: 3, borderTop: `3px solid ${accent}` }}>
      <span style={{ fontSize: 11, color: "#9fb2d3" }}>{label}</span>
      <span style={{ fontSize: 17, fontWeight: 700, color: "#fff", whiteSpace: "nowrap" }}>{inr2(value)}</span>
      {sub && <span style={{ fontSize: 10.5, color: "#9fb2d3" }}>{sub}</span>}
    </div>
  );
}

function AlertsPanel() {
  const { data } = useStore();
  const alerts = data.financeSummary?.alerts || [];
  if (!alerts.length) return null;
  const sevColor = { HIGH: "#ff6a5c", MEDIUM: "#f5a21f", LOW: "#3b8bff" };
  return (
    <div className="panel" style={{ padding: "10px 14px", marginBottom: 10, borderLeft: "3px solid #ef4444" }}>
      <div style={{ display: "flex", alignItems: "center", gap: 6, marginBottom: 6 }}>
        <AlertTriangle size={14} color="#ef4444" />
        <b style={{ fontSize: 12.5 }}>Payment &amp; Budget Alerts</b>
      </div>
      <ul style={{ margin: 0, paddingLeft: 18 }}>
        {alerts.map((a, i) => (
          <li key={i} style={{ fontSize: 11.5, marginBottom: 3, color: sevColor[a.severity] || "#dbe5f6" }}>
            <b>{a.type.replace(/_/g, " ")}</b> — {a.message}
          </li>
        ))}
      </ul>
    </div>
  );
}

function Table({ head, children, empty }) {
  return (
    <div className="tw">
      <table className="dt">
        <thead><tr>{head.map((h) => <th key={h}>{h}</th>)}</tr></thead>
        <tbody>
          {children.length === 0 && <tr><td className="empty" colSpan={head.length}>{empty || "No records"}</td></tr>}
          {children}
        </tbody>
      </table>
    </div>
  );
}

/* ---------- Tab 1: Budget Overview ---------- */
function OverviewTab() {
  const { data } = useStore();
  const s = data.financeSummary || {};
  const reservations = data.budgetReservations || [];
  const budgets = data.budgets || [];
  const billable = Object.entries(s.billable || {}).filter(([, b]) => (b.pending_qty || 0) > 0 || (b.invoiced_amount || 0) > 0);
  const um = uomMap(data);
  const active = budgets.find((b) => b.status === "Active");
  const cards = [
    ["Total Procurement Budget", s.budget_total, "#2d68d6", active ? `Period: ${active.period}` : "No active budget"],
    ["Total Committed", s.budget_committed, "#c98616", `PR ${inr2(s.pr_commitment)} + PO ${inr2(s.po_commitment)}`],
    ["Total Paid", s.total_paid, "#1fb35a", "incl. advances — informational"],
    ["Pending Payment", s.pending_payment, "#8ea2c6", "committed − paid"],
    ["Available Budget", s.budget_available, s.budget_available < 0 ? "#b3343b" : "#1fb35a", "budget − committed"],
    ["Supplier Outstanding", s.supplier_outstanding, "#b3343b", `Advances: ${inr2(s.supplier_advances)}`],
  ];
  const breakdown = [
    ["Approved PR Reservations", s.pr_commitment],
    ["PO Commitments", s.po_commitment],
    ["Total Committed", s.budget_committed],
    ["Total Paid (of committed)", s.total_paid],
    ["Pending Payment", s.pending_payment],
    ["Available Procurement Budget", s.budget_available],
  ];
  return (
    <>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(6, 1fr)", gap: 10, marginBottom: 10 }}>
        {cards.map(([l, v, c, sub]) => <MiniCard key={l} label={l} value={v} accent={c} sub={sub} />)}
      </div>
      <div className="panel" style={{ padding: "12px 14px", marginBottom: 10 }}>
        {(() => {
          const tot = Number(s.budget_total) || 0, com = Number(s.budget_committed) || 0;
          const pct = tot > 0 ? Math.min(100, Math.round((com / tot) * 100)) : 0;
          const col = pct >= 90 ? "#ff6a5c" : pct >= 70 ? "#f5a21f" : "#31d067";
          return (
            <>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", marginBottom: 6 }}>
                <h3 style={{ margin: 0, fontSize: 13 }}>Budget Utilization</h3>
                <span style={{ fontSize: 12, fontWeight: 700, color: col }}>{pct}% utilized</span>
              </div>
              <div className="pbar" style={{ width: "100%", height: 8 }}><i style={{ width: `${pct}%`, background: `linear-gradient(90deg, ${col}88, ${col})` }} /></div>
              <div style={{ display: "flex", justifyContent: "space-between", marginTop: 5, fontSize: 10.5, color: "#9fb2d3" }}>
                <span>Committed {inr2(com)}</span><span>Available {inr2(s.budget_available)}</span><span>Total {inr2(tot)}</span>
              </div>
            </>
          );
        })()}
      </div>
      <AlertsPanel />
      <div className="panel" style={{ padding: "12px 14px", marginBottom: 10 }}>
        <h3 style={{ margin: "0 0 8px", fontSize: 13 }}>Budget Utilization Breakdown</h3>
        <Table head={["Particulars", "Amount"]} empty="No budget data">
          {breakdown.map(([k, v]) => (
            <tr key={k}><td>{k}</td><td style={{ fontWeight: 600 }}>{inr2(v)}</td></tr>
          ))}
        </Table>
      </div>
      <div className="panel" style={{ padding: "12px 14px", marginBottom: 10 }}>
        <h3 style={{ margin: "0 0 8px", fontSize: 13 }}>Billable Against Received Material</h3>
        <p style={{ margin: "0 0 8px", fontSize: 11, color: "#9fb2d3" }}>Payment eligibility is limited to quantity actually received via GRN.</p>
        <Table head={["PO", "Received Qty", "Received Value", "Invoiced Qty", "Invoiced Amt", "Pending Qty", "Suggested Amt"]} empty="No received-but-unbilled quantities">
          {billable.map(([po, b]) => (
            <tr key={po}>
              <td><b>{po}</b></td><td>{qtyU(um, b.received_qty, b.material)}</td><td>{inr2(b.received_value)}</td>
              <td>{qtyU(um, b.invoiced_qty, b.material)}</td><td>{inr2(b.invoiced_amount)}</td>
              <td>{qtyU(um, b.pending_qty, b.material)}</td><td>{inr2(b.suggested_amount)}</td>
            </tr>
          ))}
        </Table>
      </div>
      <div className="panel" style={{ padding: "12px 14px" }}>
        <h3 style={{ margin: "0 0 8px", fontSize: 13 }}>Budget Reservations</h3>
        <Table head={["Reservation", "PR", "PO", "Estimated", "Committed", "Status"]} empty="No reservations">
          {reservations.map((r) => (
            <tr key={r.id}>
              <td>{r.id}</td><td>{r.pr_no}</td><td>{r.po_no || "—"}</td>
              <td>{inr2(r.estimated)}</td><td>{inr2(r.committed)}</td>
              <td><Pill s={r.status} /></td>
            </tr>
          ))}
        </Table>
      </div>
    </>
  );
}

/* ---------- Tab 2: Procurement Expenditure Breakdown ---------- */
function BreakdownTab() {
  const { ui } = useStore();
  const [exp, setExp] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => {
    const branch = ui.plant ? `?branch=${encodeURIComponent(ui.plant)}` : "";
    apiGet(`/api/finance/expenditure${branch}`).then(setExp).catch((e) => setErr(e.message));
  }, [ui.plant]);
  if (err) return <div className="panel" style={{ padding: 14, color: "#ff8a80" }}>{err}</div>;
  if (!exp) return <div className="panel" style={{ padding: 14, color: "#9fb2d3" }}>Loading expenditure…</div>;
  const um = {};
  return (
    <>
      <div className="panel" style={{ padding: "12px 14px", marginBottom: 10 }}>
        <h3 style={{ margin: "0 0 8px", fontSize: 13 }}>PO-Wise Expenditure</h3>
        <Table head={["PO", "Supplier", "PO Status", "PO Amount", "Received", "Invoiced", "Uninvoiced", "Paid", "Pending Payable", "Payment Status"]} empty="No purchase orders">
          {exp.pos.map((p) => (
            <tr key={p.po}>
              <td><b>{p.po}</b></td><td>{p.supplier}</td>
              <td><Pill s={p.status} /></td>
              <td>{inr2(p.amount)}</td><td>{inr2(p.received)}</td><td>{inr2(p.invoiced)}</td><td>{inr2(p.uninvoiced)}</td><td>{inr2(p.paid)}</td><td>{inr2(p.pending)}</td>
              <td><Pill s={p.payment_status} /></td>
            </tr>
          ))}
        </Table>
      </div>
      <div className="panel" style={{ padding: "12px 14px", marginBottom: 10 }}>
        <h3 style={{ margin: "0 0 8px", fontSize: 13 }}>Material-Wise Expenditure</h3>
        <Table head={["Material", "SKU", "Received Value", "Invoiced", "Uninvoiced", "Paid", "Pending Payable"]} empty="No material expenditure">
          {exp.materials.map((m) => (
            <tr key={m.sku}>
              <td>{m.material}</td><td>{m.sku}</td>
              <td>{inr2(m.received)}</td><td>{inr2(m.invoiced)}</td><td>{inr2(m.uninvoiced)}</td><td>{inr2(m.paid)}</td><td>{inr2(m.pending)}</td>
            </tr>
          ))}
        </Table>
      </div>
      <div className="panel" style={{ padding: "12px 14px" }}>
        <h3 style={{ margin: "0 0 8px", fontSize: 13 }}>Supplier-Wise Expenditure</h3>
        <Table head={["Supplier", "Received Value", "Invoiced", "Uninvoiced", "Paid", "Pending Payable"]} empty="No supplier expenditure">
          {exp.suppliers.map((s) => (
            <tr key={s.supplier}>
              <td>{s.supplier}</td><td>{inr2(s.received)}</td><td>{inr2(s.invoiced)}</td><td>{inr2(s.uninvoiced)}</td><td>{inr2(s.paid)}</td><td>{inr2(s.pending)}</td>
            </tr>
          ))}
        </Table>
      </div>
    </>
  );
}

function PaymentModal({ form, setForm, onClose, onSave, unpaidInvoices, openPOs, supplierNames }) {
  const [busy, setBusy] = useState(false);
  const isAdvance = form?.payment_type === "Advance";

  // Filter invoices by selected supplier
  const supplierInvoices = useMemo(
    () => (form ? unpaidInvoices.filter((i) => i.supplier === form.supplier) : []),
    [unpaidInvoices, form]
  );

  // Filter POs by selected supplier
  const supplierPOs = useMemo(
    () => (form ? openPOs.filter((p) => p.supplier === form.supplier) : []),
    [openPOs, form]
  );

  // Handle supplier change - reset order selection
  const handleSupplierChange = (supplier) => {
    setForm({
      ...form,
      supplier,
      invoice_no: "",
      po_no: "",
      amount: ""
    });
  };

  // Handle invoice selection - auto-populate payment details
  const handleInvoiceChange = (invoiceId) => {
    const inv = supplierInvoices.find((i) => i.id === invoiceId);
    setForm({
      ...form,
      invoice_no: invoiceId,
      amount: inv?.outstanding || ""
    });
  };

  // Handle PO selection (for advances) - auto-populate payment details
  const handlePOChange = (poId) => {
    const po = supplierPOs.find((p) => p.id === poId);
    setForm({
      ...form,
      po_no: poId,
      amount: po?.total || ""
    });
  };

  // Get selected order details for display
  const selectedOrder = useMemo(() => {
    if (!form) return null;
    if (!isAdvance && form.invoice_no) {
      return supplierInvoices.find((i) => i.id === form.invoice_no);
    }
    if (isAdvance && form.po_no) {
      return supplierPOs.find((p) => p.id === form.po_no);
    }
    return null;
  }, [form, isAdvance, supplierInvoices, supplierPOs]);

  if (!form) return null;
  const set = (k, v) => setForm({ ...form, [k]: v });

  const submit = async () => {
    if (busy) return;
    // Validate payment amount doesn't exceed outstanding
    if (!isAdvance && selectedOrder && Number(form.amount) > Number(selectedOrder.outstanding)) {
      alert(`Payment amount ₹${Number(form.amount).toLocaleString("en-IN")} exceeds outstanding balance ₹${Number(selectedOrder.outstanding).toLocaleString("en-IN")}`);
      return;
    }
    setBusy(true);
    try { await onSave(); } finally { setBusy(false); }
  };
  return (
    <Modal
      title="Record Supplier Payment (manual entry)"
      onClose={onClose}
      footer={<><button className="btn" onClick={onClose}>Cancel</button><button className="btn primary" disabled={busy} onClick={submit}>{busy ? "Processing…" : "Confirm Payment"}</button></>}
    >
      <div className="fgrid">
        <label><span>Supplier *</span>
          <select className="inp" value={form.supplier} onChange={(e) => handleSupplierChange(e.target.value)}>
            <option value="">Select…</option>{supplierNames.map((s) => <option key={s}>{s}</option>)}
          </select>
        </label>
        <label><span>Payment Type *</span>
          <select className="inp" value={form.payment_type} onChange={(e) => setForm({ ...form, payment_type: e.target.value, invoice_no: "", po_no: "", amount: "" })}>
            <option>Regular</option><option>Advance</option>
          </select>
        </label>
        {!isAdvance ? (
          <label className="full"><span>Supplier Invoice *</span>
            <select className="inp" value={form.invoice_no} onChange={(e) => handleInvoiceChange(e.target.value)} disabled={!form.supplier}>
              <option value="">{form.supplier ? "Select unpaid invoice…" : "Select supplier first"}</option>
              {supplierInvoices.length === 0 && form.supplier && <option disabled>No outstanding orders found for this supplier</option>}
              {supplierInvoices.map((i) => (
                <option key={i.id} value={i.id}>
                  {i.id} | {i.po} | {i.invoice_date} | Total: {inr2(i.total)} | Paid: {inr2(i.paid)} | Outstanding: {inr2(i.outstanding)} | {i.status}
                </option>
              ))}
            </select>
          </label>
        ) : (
          <label className="full"><span>Purchase Order (advance against) *</span>
            <select className="inp" value={form.po_no} onChange={(e) => handlePOChange(e.target.value)} disabled={!form.supplier}>
              <option value="">{form.supplier ? "Select PO…" : "Select supplier first"}</option>
              {supplierPOs.length === 0 && form.supplier && <option disabled>No open orders found for this supplier</option>}
              {supplierPOs.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.id} | {p.order_date} | Total: {inr2(p.total)} | Status: {p.status}
                </option>
              ))}
            </select>
          </label>
        )}
        {selectedOrder && (
          <p style={{ color: "#9fb2d3", fontSize: 11, margin: "8px 0", padding: "8px", background: "#1e293b", borderRadius: "4px" }}>
            <b>Selected Order:</b> {selectedOrder.id} | Total: {inr2(selectedOrder.total)} | Paid: {inr2(selectedOrder.paid || 0)} | <b style={{ color: "#ef4444" }}>Outstanding: {inr2(selectedOrder.outstanding || selectedOrder.total)}</b>
          </p>
        )}
        <label><span>Amount ₹ *{!isAdvance && selectedOrder ? ` (max ${inr2(selectedOrder.outstanding)})` : ""}</span><input className="inp" type="number" min="0" step="0.01" max={!isAdvance && selectedOrder ? selectedOrder.outstanding : undefined} value={form.amount} onChange={(e) => set("amount", e.target.value)} /></label>
        <label><span>Payment Date *</span><input className="inp" type="date" value={form.payment_date} onChange={(e) => set("payment_date", e.target.value)} /></label>
        <label><span>Mode *</span>
          <select className="inp" value={form.mode} onChange={(e) => set("mode", e.target.value)}>
            <option>Cash</option><option>Bank Transfer</option><option>UPI</option><option>Cheque</option>
          </select>
        </label>
        <label><span>Reference No.</span><input className="inp" value={form.reference_no} onChange={(e) => set("reference_no", e.target.value)} placeholder="Cheque/UTR/UPI ref" /></label>
        <label className="full"><span>Remarks</span><input className="inp" value={form.remarks} onChange={(e) => set("remarks", e.target.value)} /></label>
      </div>
      <p style={{ color: "#9fb2d3", fontSize: 11, marginTop: 8 }}>
        Advances count toward Total Paid but are not additional expenditure. The system never transfers money automatically.
      </p>
    </Modal>
  );
}

/* ---------- Tab 3: Payment Tracking ---------- */
function InvoiceCols() {
  return [
    F("id", "Invoice"), F("supplier", "Supplier"), F("po", "PO"), F("grn", "GRN"),
    F("invoice_date", "Inv. Date"), F("due_date", "Due Date"), { ...F("qty", "Qty", "number"), uomFrom: "material" },
    { key: "total", label: "Total", render: (r) => inr(r.total) },
    { key: "paid", label: "Paid", render: (r) => inr(r.paid) },
    { key: "outstanding", label: "Outstanding", render: (r) => {
      const tot = Number(r.total) || 0, out = Number(r.outstanding) || 0;
      const pct = tot > 0 ? Math.min(100, Math.round(((tot - out) / tot) * 100)) : 0;
      const col = pct >= 100 ? "#31d067" : pct > 0 ? "#f5a21f" : "#3a76d8";
      return <span style={{ display: "inline-flex", flexDirection: "column" }}><span>{inr(out)}</span><span className="pbar"><i style={{ width: `${pct}%`, background: col }} /></span></span>;
    } },
    { key: "status", label: "Status", render: (r) => <Pill s={invoiceStatusLabel(r.status)} tip={statusTipCtx(r.status, "invoice")} /> },
  ];
}

function PaymentCols() {
  return [
    F("id", "Payment No."), F("supplier", "Supplier"), F("invoice", "Invoice No."), F("po", "PO No."),
    F("payment_type", "Payment Type"),
    { key: "amount", label: "Amount Paid", render: (r) => inr(r.amount) },
    { key: "remaining_pending", label: "Remaining Pending", render: (r) => inr(r.remaining_pending ?? 0) },
    F("payment_date", "Payment Date"), F("mode", "Payment Method"), F("reference", "Transaction Reference"),
    { key: "settlement_status", label: "Status", render: (r) => <Pill s={r.settlement_status || paymentStatusLabel(r.status)} tip={statusTipCtx(r.settlement_status || r.status, "payment")} /> },
  ];
}

function ReversePaymentModal({ payment, onClose, onDone }) {
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  if (!payment) return null;
  const submit = async () => {
    if (!reason.trim()) { alert("Please enter a reversal reason"); return; }
    if (!window.confirm(`Reverse payment ${payment.id} of ${inr2(payment.amount)} for ${payment.supplier}?\n\nThis will undo its effect on invoice balances and advance applications. The record is kept for audit.`)) return;
    setBusy(true);
    try {
      await apiPost(`/api/finance/supplier-payments/${encodeURIComponent(payment.id)}/reverse`, { reason: reason.trim() });
      await onDone();
      onClose();
    } catch (e) {
      alert(e.message || "Reversal failed");
    } finally {
      setBusy(false);
    }
  };
  return (
    <Modal
      title={`Reverse Payment ${payment.id}`}
      onClose={onClose}
      footer={<><button className="btn" onClick={onClose}>Cancel</button><button className="btn danger" disabled={busy} onClick={submit}>{busy ? "Reversing…" : "Confirm Reversal"}</button></>}
    >
      <div className="fgrid">
        <label><span>Supplier</span><input className="inp" value={payment.supplier} disabled /></label>
        <label><span>Amount</span><input className="inp" value={inr2(payment.amount)} disabled /></label>
        <label><span>Type</span><input className="inp" value={payment.payment_type} disabled /></label>
        <label className="full"><span>Reversal Reason *</span><input className="inp" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. Duplicate entry / wrong amount / paid to wrong supplier" /></label>
      </div>
      <p style={{ color: "#9fb2d3", fontSize: 11, marginTop: 8 }}>
        The payment is never deleted — it is marked <b>Reversed</b> and its effect on invoices and advance balances is undone.
      </p>
    </Modal>
  );
}

function PaymentTrackingTab({ payForm, setPayForm, unpaidInvoices, openPOs, supplierNames, doPay }) {
  const { ui, refresh } = useStore();
  const [revTarget, setRevTarget] = useState(null);
  const startPayment = () =>
    setPayForm({ payment_type: "Regular", payment_date: new Date().toISOString().slice(0, 10), mode: "Bank Transfer", amount: "", supplier: "", invoice_no: "", po_no: "", reference_no: "", remarks: "" });
  return (
    <>
      <div className="panel" style={{ padding: "12px 14px", marginBottom: 10 }}>
        <h3 style={{ margin: "0 0 8px", fontSize: 13 }}>Supplier Invoices</h3>
        <CrudPanel
          coll="supplierInvoices"
          prefix="PINV-"
          itemName="Supplier invoice"
          addLabel="Record Supplier Invoice"
          filterKey="status"
          noEdit
          rowActions={[
            {
              label: "Cancel",
              icon: X,
              when: (r) => r.status === "Recorded" && Number(r.paid) === 0,
              run: (r) => apiPost(`/api/finance/supplier-invoices/${encodeURIComponent(r.id)}/cancel`, {}),
              msg: (r) => `${r.id} cancelled`,
            },
          ]}
          fields={[
            F("supplier", "Supplier", "select", { options: supplierNames, req: 1 }),
            F("po", "Purchase Order", "select", { options: (d) => (d.pos || []).filter((p) => !["Cancelled", "Draft"].includes(p.status)).map((p) => p.id), req: 1 }),
            F("grn", "GRN (optional)", "select", { options: (d) => (d.grns || []).map((g) => g.id) }),
            F("invoice_date", "Invoice Date", "date", { req: 1 }),
            F("due_date", "Due Date (auto)", "date"),
            { ...F("qty", "Billed Qty (blank = all pending)", "number"), uomOf: (f, d) => { const po = (d.pos || []).find((p) => p.id === f.po); return po ? uomOfCode(uomMap(d), po.material) : ""; } },
            F("amount", "Amount ₹ (blank = auto)", "number"),
            F("tax", "Tax ₹", "number"),
            F("remarks", "Remarks", "textarea"),
          ]}
          cols={InvoiceCols()}
          onSave={(_, row) =>
            apiPost("/api/finance/supplier-invoices", {
              supplier: row.supplier,
              po_no: row.po,
              grn_no: row.grn || null,
              invoice_date: row.invoice_date,
              due_date: row.due_date || null,
              qty: row.qty === "" || row.qty === undefined ? null : Number(row.qty),
              amount: row.amount === "" || row.amount === undefined ? null : Number(row.amount),
              tax_amount: Number(row.tax || 0),
              remarks: row.remarks || null,
              branch_code: ui.plant,
            })
          }
        />
      </div>
      <div className="panel" style={{ padding: "12px 14px" }}>
        <div className="toolbar" style={{ marginBottom: 8 }}>
          <span className="count">Payments are recorded manually — advances count toward Total Paid but are not extra expenditure. The system never transfers money.</span>
          <div className="sp" />
          <button className="btn primary" onClick={startPayment}><Wallet size={14} />Record Payment</button>
        </div>
        <CrudPanel
          coll="supplierPayments"
          prefix="PAY-"
          itemName="Supplier payment"
          addLabel="Record Payment"
          filterKey="payment_type"
          noEdit
          readOnly
          rowActions={[
            {
              label: "Reverse Payment",
              icon: Undo2,
              when: (r) => r.status === "Recorded",
              run: (r) => { setRevTarget(r); return false; },
            },
          ]}
          fields={[
            F("id", "Payment No."), F("supplier", "Supplier"), F("invoice", "Invoice"), F("po", "PO"),
            F("payment_type", "Type"), F("amount", "Amount", "number"), F("payment_date", "Date"),
            F("mode", "Mode"), F("reference", "Reference"),
            { ...F("status", "Status"), viewLabel: (r) => r.settlement_status || paymentStatusLabel(r.status), viewTip: (r) => statusTipCtx(r.settlement_status || r.status, "payment") },
            F("remaining_pending", "Remaining Pending", "number"),
          ]}
          cols={PaymentCols()}
        />
      </div>
      <PaymentModal form={payForm} setForm={setPayForm} onClose={() => setPayForm(null)} onSave={doPay} unpaidInvoices={unpaidInvoices} openPOs={openPOs} supplierNames={supplierNames} />
      <ReversePaymentModal payment={revTarget} onClose={() => setRevTarget(null)} onDone={refresh} />
    </>
  );
}

/* ---------- Tab 4: Budget Adjustment ---------- */
function HistoryTab({ canManage }) {
  const { data, ui, refresh } = useStore();
  const [amt, setAmt] = useState("");
  const [remarks, setRemarks] = useState("");
  const [busy, setBusy] = useState(false);
  const budgets = data.budgets || [];
  const active = budgets.find((b) => b.status === "Active");

  const increase = async () => {
    const a = Number(amt);
    if (!a || a <= 0) { alert("Enter a valid additional amount"); return; }
    const prev = active ? Number(active.total) : 0;
    if (!window.confirm(`Increase procurement budget?\n\nPrevious: ${inr2(prev)}\nAdditional: ${inr2(a)}\nRevised Total: ${inr2(prev + a)}`)) return;
    setBusy(true);
    try {
      await apiPost("/api/finance/budgets/increase", { branch_code: ui.plant, amount: a, remarks: remarks || null });
      setAmt(""); setRemarks("");
      await refresh();
    } catch (e) { alert(e.message || "Budget increase failed"); }
    setBusy(false);
  };

  return (
    <>
      {canManage && (
        <div className="panel" style={{ padding: "14px 16px", marginBottom: 10 }}>
          <h3 style={{ margin: "0 0 10px", fontSize: 13 }}>Increase Procurement Budget <span style={{ color: "#9fb2d3", fontWeight: 400 }}>(Manager only)</span></h3>
          <div className="fgrid" style={{ gridTemplateColumns: "1fr 2fr auto" }}>
            <label><span>Additional Amount ₹ *</span><input className="inp" type="number" min="0" step="0.01" value={amt} onChange={(e) => setAmt(e.target.value)} placeholder="e.g. 2000000" /></label>
            <label><span>Remarks</span><input className="inp" value={remarks} onChange={(e) => setRemarks(e.target.value)} placeholder="Reason for increase" /></label>
            <button className="btn primary" style={{ alignSelf: "end" }} disabled={busy} onClick={increase}>Review &amp; Increase</button>
          </div>
          {active && <p style={{ margin: "8px 0 0", fontSize: 11, color: "#9fb2d3" }}>Current authorized budget: <b style={{ color: "#fff" }}>{inr2(active.total)}</b> ({active.period})</p>}
        </div>
      )}
    </>
  );
}

/* ---------- Main page ---------- */
export default function Payments() {
  const { data, ui, refresh } = useStore();
  const [payForm, setPayForm] = useState(null);
  const [perms, setPerms] = useState([]);

  useEffect(() => {
    apiGet("/api/auth/me").then((u) => setPerms(u.permissions || [])).catch(() => {});
  }, []);
  const canManage = perms.includes("*") || perms.includes("budget.manage");

  const unpaidInvoices = useMemo(
    () => (data.supplierInvoices || []).filter((i) => ["Recorded", "Partially Paid"].includes(i.status) && Number(i.outstanding) > 0),
    [data.supplierInvoices]
  );
  const openPOs = useMemo(
    () => (data.pos || []).filter((p) => !["Cancelled", "Draft"].includes(p.status)),
    [data.pos]
  );
  const supplierNames = (data.suppliers || []).map((s) => s.name);

  const doPay = async () => {
    try {
      await apiPost("/api/finance/supplier-payments", {
        supplier: payForm.supplier,
        invoice_no: payForm.payment_type === "Regular" ? payForm.invoice_no || null : null,
        po_no: payForm.po_no || null,
        payment_type: payForm.payment_type,
        amount: Number(payForm.amount),
        payment_date: payForm.payment_date,
        mode: payForm.mode,
        reference_no: payForm.reference_no || null,
        remarks: payForm.remarks || null,
        branch_code: ui.plant,
      });
      await refresh();
      setPayForm(null);
    } catch (e) {
      alert(e.message || "Payment failed");
    }
  };

  return (
    <>
      <TabbedPage
        title="Procurement Budget & Expenditure"
        sub="Budget control, commitments, supplier payments and expenditure tracking."
        tabs={[
          { id: "overview", label: "Budget Overview", node: <OverviewTab /> },
          { id: "breakdown", label: "Procurement Breakdown", node: <BreakdownTab /> },
          { id: "payments", label: "Payment Tracking", node: <PaymentTrackingTab payForm={payForm} setPayForm={setPayForm} unpaidInvoices={unpaidInvoices} openPOs={openPOs} supplierNames={supplierNames} doPay={doPay} /> },
          { id: "history", label: "Budget Adjustment", node: <HistoryTab canManage={canManage} /> },
        ]}
      />
    </>
  );
}
