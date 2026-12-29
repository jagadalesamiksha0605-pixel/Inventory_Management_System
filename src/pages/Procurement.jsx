import { useEffect, useRef, useState } from "react";
import { Check, X, ArrowRightCircle, Lock } from "lucide-react";
import TabbedPage from "../components/TabbedPage";
import CrudPanel from "../components/CrudPanel";
import Modal from "../components/Modal";
import { useStore } from "../data/store";
import { apiGet, apiPost, apiPut } from "../data/api";
import { F, DEPTS, inr } from "../data/inventoryData";
import { statusTip } from "../components/statusTips";

const mats = (d) => (d.materials || []).map((m) => m.code);

function AgreedRateModal({ ctx, onClose, onSave }) {
  const [rate, setRate] = useState(ctx?.prevRate != null ? String(ctx.prevRate) : "");
  const [err, setErr] = useState("");
  if (!ctx) return null;
  const save = () => {
    const v = Number(rate);
    if (!rate || isNaN(v) || v <= 0) { setErr("Enter a positive agreed rate"); return; }
    onSave(v);
  };
  return (
    <Modal title={ctx.prevRate != null ? "Edit Agreed Rate" : "Set Agreed Rate"} onClose={onClose}
      footer={<><button className="btn" onClick={onClose}>Cancel</button><button className="btn primary" onClick={save}>Save</button></>}>
      <div className="fgrid">
        <label><span>Supplier</span><input className="inp" value={ctx.supplier} disabled /></label>
        <label><span>Material</span><input className="inp" value={`${ctx.material} — ${ctx.materialName || ""}`} disabled /></label>
        <label><span>Latest Quoted Rate</span><input className="inp" value={ctx.quotedRate != null ? `${Number(ctx.quotedRate).toLocaleString("en-IN")}/${ctx.uom}` : "—"} disabled /></label>
        <label><span>Previous Agreed Rate</span><input className="inp" value={ctx.prevRate != null ? `${Number(ctx.prevRate).toLocaleString("en-IN")}/${ctx.uom}` : "None"} disabled /></label>
        <label className="full"><span>New Agreed Rate (₹ per {ctx.uom}) *</span>
          <input className="inp" type="number" min="0" step="0.01" value={rate} onChange={(e) => { setRate(e.target.value); setErr(""); }} />
          {err && <em style={{ color: "#ff8a80", fontSize: 11 }}>{err}</em>}
        </label>
      </div>
      <p style={{ color: "#9fb2d3", fontSize: 11, marginTop: 8 }}>Agreed rate is the negotiated price — separate from the supplier's quoted rate and never changes existing POs.</p>
    </Modal>
  );
}

function QuotationEditModal({ row, onClose, onSaved }) {
  const [f, setF] = useState({ quoted_rate: row?.rate ?? "", min_order_qty: row?.min_order_qty ?? "", lead_time_days: row?.lead_time_days ?? "" });
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  if (!row) return null;
  const save = async () => {
    const rate = Number(f.quoted_rate), moq = Number(f.min_order_qty), lt = Number(f.lead_time_days);
    if (!rate || rate <= 0 || !moq || moq <= 0 || !lt || lt <= 0) { setErr("Rate, MOQ and lead time must be positive numbers"); return; }
    setBusy(true);
    try {
      await apiPut(`/api/quotations/${encodeURIComponent(row.id)}`, { quoted_rate: rate, min_order_qty: moq, lead_time_days: lt });
      onSaved(); onClose();
    } catch (e) { setErr(e.message || "Save failed"); }
    setBusy(false);
  };
  return (
    <Modal title={`Edit Quoted Rate — ${row.supplier}`} onClose={onClose}
      footer={<><button className="btn" onClick={onClose}>Cancel</button><button className="btn primary" disabled={busy} onClick={save}>Save Revision</button></>}>
      <div className="fgrid">
        <label><span>Supplier</span><input className="inp" value={row.supplier} disabled /></label>
        <label><span>Material</span><input className="inp" value={`${row.material} — ${row.material_name || ""}`} disabled /></label>
        <label><span>Current Quoted Rate</span><input className="inp" value={`${Number(row.rate).toLocaleString("en-IN")}/unit`} disabled /></label>
        <label><span>Previous Quoted Rate</span><input className="inp" value={row.prev_rate != null ? Number(row.prev_rate).toLocaleString("en-IN") : "None"} disabled /></label>
        <label><span>New Quoted Rate (₹) *</span><input className="inp" type="number" min="0" step="0.01" value={f.quoted_rate} onChange={(e) => setF({ ...f, quoted_rate: e.target.value })} /></label>
        <label><span>MOQ *</span><input className="inp" type="number" min="0" step="0.001" value={f.min_order_qty} onChange={(e) => setF({ ...f, min_order_qty: e.target.value })} /></label>
        <label><span>Lead Time (days) *</span><input className="inp" type="number" min="1" value={f.lead_time_days} onChange={(e) => setF({ ...f, lead_time_days: e.target.value })} /></label>
      </div>
      {err && <p style={{ color: "#ff8a80", fontSize: 11, marginTop: 8 }}>{err}</p>}
      <p style={{ color: "#9fb2d3", fontSize: 11, marginTop: 8 }}>Previous values are preserved in revision history. For a genuinely new offer, create a separate quotation instead.</p>
    </Modal>
  );
}

function QuotationHistoryModal({ row, onClose }) {
  const [hist, setHist] = useState(null);
  useEffect(() => {
    if (row) apiGet(`/api/quotations/${encodeURIComponent(row.id)}/history`).then(setHist).catch(() => setHist([]));
  }, [row]);
  if (!row) return null;
  return (
    <Modal title={`Revision History — ${row.id}`} onClose={onClose} wide
      footer={<button className="btn" onClick={onClose}>Close</button>}>
      <div className="tw"><table className="dt">
        <thead><tr><th>Date</th><th>Rate (prev → new)</th><th>MOQ (prev → new)</th><th>Lead (prev → new)</th><th>By</th></tr></thead>
        <tbody>
          {(hist || []).map((h) => (
            <tr key={h.id}>
              <td>{h.created_at ? new Date(h.created_at).toLocaleString("en-IN") : "—"}</td>
              <td>{h.prev_rate ?? "—"} → <b>{h.new_rate}</b></td>
              <td>{h.prev_moq ?? "—"} → {h.new_moq ?? "—"}</td>
              <td>{h.prev_lead_time ?? "—"} → {h.new_lead_time ?? "—"}</td>
              <td>{h.edited_by}</td>
            </tr>
          ))}
          {hist && hist.length === 0 && <tr><td className="empty" colSpan={5}>No revisions yet</td></tr>}
          {!hist && <tr><td className="empty" colSpan={5}>Loading…</td></tr>}
        </tbody>
      </table></div>
    </Modal>
  );
}

function SupplierPricing({ canManage }) {
  const { data, notify } = useStore();
  const u = (c) => (data.materials || []).find((x) => x.code === c)?.unit || "";
  const [qts, setQts] = useState(null);
  const [agreed, setAgreed] = useState([]);
  const [mat, setMat] = useState("");
  const [rateCtx, setRateCtx] = useState(null);
  const [qtnEdit, setQtnEdit] = useState(null);
  const [qtnHist, setQtnHist] = useState(null);
  const [agreedHist, setAgreedHist] = useState(false);
  const [addQ, setAddQ] = useState(false);
  const [flashId, setFlashId] = useState(null);
  const flash = (id) => { setFlashId(id); setTimeout(() => setFlashId((c) => (c === id ? null : c)), 1500); };
  const reload = () => { apiGet("/api/quotations").then(setQts).catch(() => {}); apiGet("/api/material-suppliers").then(setAgreed).catch(() => {}); };
  useEffect(reload, []);
  const materials = [...new Set((qts || []).map((q) => q.material))].sort();
  const sel = mat || materials[0] || "";
  const rows = (qts || []).filter((q) => q.material === sel);
  const bySup = {};
  for (const q of rows) {
    if (q.status !== "Active") continue;
    if (!bySup[q.supplier] || q.id > bySup[q.supplier].id) bySup[q.supplier] = q;
  }
  const supRows = Object.values(bySup).sort((a, b) => a.rate - b.rate);
  const agFor = (sup) => agreed.find((a) => a.supplier === sup && a.material === sel);
  const openRate = (sup) => {
    const ag = agFor(sup);
    const lq = supRows.find((q) => q.supplier === sup);
    const m = (data.materials || []).find((x) => x.code === sel);
    setRateCtx({ supplier: sup, material: sel, materialName: m?.name || "", quotedRate: lq?.rate ?? null, prevRate: ag ? Number(ag.agreed_rate) : null, uom: u(sel) || "unit" });
  };
  const saveRate = async (v) => {
    const cur = agFor(rateCtx.supplier);
    try {
      await apiPost("/api/material-suppliers", { supplier: rateCtx.supplier, material: rateCtx.material, agreed_rate: v, lead_time_days: cur?.lead_time_days || 7, is_preferred: cur?.is_preferred || false });
      setAgreed(await apiGet("/api/material-suppliers"));
      const lq = supRows.find((q) => q.supplier === rateCtx.supplier);
      if (lq) flash(lq.id);
      setRateCtx(null);
      notify("Agreed rate saved", "success");
    } catch (e) { notify(e.message || "Failed", "error"); }
  };
  if (qts === null) return <div className="panel" style={{ padding: 14, color: "#9fb2d3" }}>Loading…</div>;
  return (
    <>
      <div className="panel" style={{ padding: "12px 14px", marginBottom: 10 }}>
        <div className="toolbar" style={{ marginBottom: 8 }}>
          <label style={{ fontSize: 12, color: "#9fb2d3" }}>Material:</label>
          <select className="inp" style={{ width: 260 }} value={sel} onChange={(e) => setMat(e.target.value)}>
            {materials.map((m) => <option key={m} value={m}>{m} — {(data.materials || []).find((x) => x.code === m)?.name || ""}</option>)}
          </select>
          <div className="sp" />
          <button className="btn" style={{ fontSize: 11 }} onClick={() => setAgreedHist(true)}>Agreed Rate History</button>
          {canManage && <button className="btn primary" style={{ fontSize: 11 }} onClick={() => setAddQ(true)}>Add Quotation</button>}
          <span className="count">Quoted = supplier's offer · Agreed = negotiated price</span>
        </div>
        <div className="tw"><table className="dt">
          <thead><tr><th>Supplier</th><th>Quoted Rate</th><th>Previous Rate</th><th>Price Change</th><th>MOQ</th><th>Lead Time</th><th>Agreed Rate</th><th>Action</th></tr></thead>
          <tbody>
            {supRows.length === 0 && <tr><td className="empty" colSpan={8}>No active quotations for this material</td></tr>}
            {supRows.map((q) => {
              const ag = agFor(q.supplier);
              return (
                <tr key={q.id} className={flashId != null && String(q.id) === String(flashId) ? "flash" : ""}>
                  <td><b>{q.supplier}</b></td>
                  <td>{Number(q.rate).toLocaleString("en-IN")}/{u(sel)}</td>
                  <td>{q.prev_rate != null ? `${Number(q.prev_rate).toLocaleString("en-IN")}/${u(sel)}` : (q.is_new ? "New" : "—")}</td>
                  <td>{q.delta == null ? <span style={{ color: "#9fb2d3" }}>—</span> : q.delta > 0 ? <span style={{ color: "#ff6a5c" }}>↑ +₹{Number(q.delta).toLocaleString("en-IN")} ({q.delta_pct}%)</span> : q.delta < 0 ? <span style={{ color: "#31d067" }}>↓ ₹{Number(q.delta).toLocaleString("en-IN")} ({q.delta_pct}%)</span> : <span style={{ color: "#9fb2d3" }}>No change</span>}</td>
                  <td>{q.min_order_qty}</td><td>{q.lead_time_days}d</td>
                  <td>{ag ? `${Number(ag.agreed_rate).toLocaleString("en-IN")}/${u(sel)}` : "—"}</td>
                  <td style={{ whiteSpace: "nowrap" }}>
                    {canManage && q.status !== "Superseded" && <button className="btn" style={{ padding: "2px 8px", fontSize: 11, marginRight: 4 }} onClick={() => setQtnEdit(q)}>Edit Rate</button>}
                    {canManage && <button className="btn" style={{ padding: "2px 8px", fontSize: 11, marginRight: 4 }} onClick={() => openRate(q.supplier)}>{ag ? "Edit Agreed" : "Set Agreed"}</button>}
                    <button className="btn" style={{ padding: "2px 8px", fontSize: 11 }} onClick={() => setQtnHist(q)}>History</button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table></div>
      </div>
      <AgreedRateModal ctx={rateCtx} onClose={() => setRateCtx(null)} onSave={saveRate} />
      <QuotationEditModal row={qtnEdit} onClose={() => setQtnEdit(null)} onSaved={() => { if (qtnEdit) flash(qtnEdit.id); reload(); }} />
      <QuotationHistoryModal row={qtnHist} onClose={() => setQtnHist(null)} />
      {agreedHist && <AgreedHistoryModal material={sel} onClose={() => setAgreedHist(false)} />}
      {addQ && <AddQuotationModal material={sel} suppliers={(data.suppliers || []).map((s) => s.name)} uom={u(sel) || "unit"} onClose={() => setAddQ(false)} onSaved={() => { setAddQ(false); reload(); }} />}
    </>
  );
}

function AddQuotationModal({ material, suppliers, uom, onClose, onSaved }) {
  const [f, setF] = useState({ supplier: "", quoted_rate: "", min_order_qty: "", lead_time_days: "" });
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const save = async () => {
    const rate = Number(f.quoted_rate), moq = Number(f.min_order_qty), lt = Number(f.lead_time_days);
    if (!f.supplier) { setErr("Select a supplier"); return; }
    if (!rate || rate <= 0 || !moq || moq <= 0 || !lt || lt <= 0) { setErr("Rate, MOQ and lead time must be positive numbers"); return; }
    setBusy(true);
    try {
      await apiPost("/api/quotations", { supplier: f.supplier, material, quoted_rate: rate, min_order_qty: moq, lead_time_days: lt });
      onSaved();
    } catch (e) { setErr(e.message || "Save failed"); setBusy(false); }
  };
  return (
    <Modal title={`New Quotation — ${material}`} onClose={onClose}
      footer={<><button className="btn" onClick={onClose}>Cancel</button><button className="btn primary" disabled={busy} onClick={save}>{busy ? "Saving…" : "Save Quotation"}</button></>}>
      <div className="fgrid">
        <label className="full"><span>Supplier *</span>
          <select className="inp" value={f.supplier} onChange={(e) => setF({ ...f, supplier: e.target.value })}>
            <option value="">— Select supplier —</option>
            {suppliers.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
        </label>
        <label><span>Quoted Rate (₹ per {uom}) *</span><input className="inp" type="number" min="0" step="0.01" value={f.quoted_rate} onChange={(e) => setF({ ...f, quoted_rate: e.target.value })} /></label>
        <label><span>MOQ *</span><input className="inp" type="number" min="0" step="0.001" value={f.min_order_qty} onChange={(e) => setF({ ...f, min_order_qty: e.target.value })} /></label>
        <label><span>Lead Time (days) *</span><input className="inp" type="number" min="1" value={f.lead_time_days} onChange={(e) => setF({ ...f, lead_time_days: e.target.value })} /></label>
      </div>
      {err && <p style={{ color: "#ff8a80", fontSize: 11, marginTop: 8 }}>{err}</p>}
      <p style={{ color: "#9fb2d3", fontSize: 11, marginTop: 8 }}>Creates a new quotation record — existing quotations are never auto-superseded.</p>
    </Modal>
  );
}

function AgreedHistoryModal({ material, onClose }) {
  const [hist, setHist] = useState(null);
  useEffect(() => {
    apiGet("/api/agreed-rate-history").then((rows) => setHist((rows || []).filter((r) => r.material === material))).catch(() => setHist([]));
  }, [material]);
  return (
    <Modal title={`Agreed Rate History — ${material}`} onClose={onClose} wide
      footer={<button className="btn" onClick={onClose}>Close</button>}>
      <div className="tw"><table className="dt">
        <thead><tr><th>Date</th><th>Supplier</th><th>Previous</th><th>New Agreed</th><th>By</th></tr></thead>
        <tbody>
          {(hist || []).map((h) => (
            <tr key={h.id}>
              <td>{h.created_at ? new Date(h.created_at).toLocaleString("en-IN") : "—"}</td>
              <td>{h.supplier}</td>
              <td>{h.prev_rate != null ? `₹${Number(h.prev_rate).toLocaleString("en-IN")}` : "—"}</td>
              <td><b>₹{Number(h.new_rate).toLocaleString("en-IN")}</b></td>
              <td>{h.updated_by}</td>
            </tr>
          ))}
          {hist && hist.length === 0 && <tr><td className="empty" colSpan={5}>No agreed-rate changes for this material</td></tr>}
          {!hist && <tr><td className="empty" colSpan={5}>Loading…</td></tr>}
        </tbody>
      </table></div>
    </Modal>
  );
}

export default function Procurement() {
  const { ui, data, notify } = useStore();
  const [rates, setRates] = useState({});
  const [apr, setApr] = useState(null); // { r, est, busy, done }
  const [me, setMe] = useState(null);
  const aprDone = useRef(null);
  useEffect(() => {
    apiGet("/api/finance/rates").then(setRates).catch(() => {});
    apiGet("/api/auth/me").then(setMe).catch(() => {});
  }, []);
  const directPo = me?.direct_po || {};
  const perms = me?.permissions || [];
  const canManageSup = me && (me.role === "Plant Manager" || perms.includes("*") || perms.includes("supplier.manage"));
  const canManageQtn = me && (me.role === "Plant Manager" || perms.includes("*") || perms.includes("quotation.manage"));
  const fin = data.financeSummary || {};
  const budgetAvail = Number(fin.budget_available ?? 0);
  const budgetTotal = Number(fin.budget_total ?? 0);
  const unitOf = (code) => (data.materials || []).find((m) => m.code === code)?.unit || "";

  // Supplier-aware rate detection: latest Active quotation -> last PO for that supplier -> material master rate
  const poRateInfo = (supplier, sku) => {
    if (!supplier || !sku) return null;
    const q = (data.quotations || []).find((x) => x.supplier === supplier && x.material === sku && x.status === "Active" && (!x.valid_until || x.valid_until >= new Date().toISOString().slice(0, 10)));
    if (q) return { rate: Number(q.rate), source: "Quotation" };
    const po = (data.pos || []).find((p) => p.supplier === supplier && p.material === sku && p.status !== "Cancelled");
    if (po && po.rate != null) return { rate: Number(po.rate), source: "Last PO" };
    const m = (data.materials || []).find((x) => x.code === sku);
    if (m && Number(m.rate) > 0) return { rate: Number(m.rate), source: "Material Master" };
    return null;
  };
  const poRateHint = (form) => {
    const info = poRateInfo(form.supplier, form.material);
    const uom = unitOf(form.material);
    if (!form.supplier || !form.material) return "Select supplier and material to detect rate";
    if (!info) return `No rate on record — enter manually with a reason below`;
    return `Supplier rate ₹${info.rate.toLocaleString("en-IN")}/${uom} (${info.source}) — per unit, used to calculate total`;
  };
  const poRateColor = (form) => (poRateInfo(form.supplier, form.material) ? "#7ee2a8" : "#ffd27f");
  const poBudgetHint = (form) => {
    const qty = Number(form.qty) || 0;
    const info = poRateInfo(form.supplier, form.material);
    const uom = unitOf(form.material);
    if (!form.supplier || !form.material) return "Select supplier and material first";
    const detected = info ? info.rate : 0;
    const rate = detected;
    const total = Number(form.total) || (qty * detected);
    if (!qty || !total) {
      return info ? `Rate ₹${info.rate.toLocaleString("en-IN")}/${uom} — enter quantity to see total` : "Enter quantity to see total";
    }
    const after = budgetAvail - total;
    const over = after < 0;
    return [
      `Rate ₹${rate.toLocaleString("en-IN")}/${uom} (${info ? info.source : "manual"})`,
      `Total Amount ₹${total.toLocaleString("en-IN", { maximumFractionDigits: 2 })}`,
      `Available before ₹${budgetAvail.toLocaleString("en-IN", { maximumFractionDigits: 0 })}`,
      `New PO commitment ₹${total.toLocaleString("en-IN", { maximumFractionDigits: 0 })}`,
      `Available after ${over ? "⚠ " : ""}₹${after.toLocaleString("en-IN", { maximumFractionDigits: 0 })}`,
    ].join("  ·  ");
  };
  const poBudgetColor = (form) => {
    const qty = Number(form.qty) || 0;
    const info = poRateInfo(form.supplier, form.material);
    const total = Number(form.total) || (qty * (info ? info.rate : 0));
    return qty > 0 && total > 0 && budgetAvail - total < 0 ? "#ff8a80" : "#cfe0ff";
  };

  // Live hint for PR lines: latest rate x qty = estimated value + budget projection
  const prHint = (form) => {
    const sku = form.material;
    const qty = Number(form.qty) || 0;
    if (!sku) return "Select a material to see the latest rate";
    const r = rates[sku];
    if (!r || r.rate == null) return "No rate history for this material";
    const uom = r.uom || unitOf(sku);
    const est = qty * Number(r.rate);
    const rateTxt = `Rate ₹${Number(r.rate).toLocaleString("en-IN")}/${uom}`;
    const estTxt = qty > 0 ? `${rateTxt} · Est. ₹${est.toLocaleString("en-IN", { maximumFractionDigits: 0 })}` : rateTxt;
    const after = qty > 0 ? ` → budget after: ₹${(budgetAvail - est).toLocaleString("en-IN", { maximumFractionDigits: 0 })}` : "";
    return `${estTxt} (avail ₹${budgetAvail.toLocaleString("en-IN", { maximumFractionDigits: 0 })})${after}`;
  };
  const prActions = [
    {
      label: "Approve",
      icon: Check,
      when: (r) => ["Pending Approval", "Submitted", "Draft", "Pending"].includes(r.status),
      run: (r) => {
        // Open custom approval modal with live budget summary (never moves money itself)
        return new Promise((resolve) => {
          aprDone.current = resolve;
          apiGet(`/api/finance/pr-estimate?pr_no=${encodeURIComponent(r.id)}`)
            .then((est) => setApr({ r, est, busy: false }))
            .catch(() => { notify("Could not load budget summary", "error"); resolve(false); });
        });
      },
      msg: (r) => `${r.id} approved`,
    },
    {
      label: "Reject",
      icon: X,
      when: (r) => ["Pending Approval", "Submitted", "Draft", "Pending"].includes(r.status),
      run: (r) => apiPost(`/api/prs/${encodeURIComponent(r.id)}/action?action=reject`, {}),
      msg: (r) => `${r.id} rejected`,
    },
    {
      label: "Cancel",
      icon: X,
      when: (r) => r.status === "Approved",
      run: (r) => apiPost(`/api/prs/${encodeURIComponent(r.id)}/action?action=cancel`, {}),
      msg: (r) => `${r.id} cancelled — budget reservation released`,
    },
    {
      label: "Convert to PO",
      icon: ArrowRightCircle,
      when: (r) => r.status === "Approved",
      run: (r) => {
        const m = (data.materials || []).find((x) => x.code === r.material);
        const sup = m?.preferred_supplier || (data.suppliers?.[0]?.name ?? "Northstar Metals Supply");
        return apiPost("/api/pos", {
          pr_no: r.id,
          supplier: sup,
          due: r.required,
          branch_code: ui.plant,
        });
      },
      msg: (r) => `${r.id} converted to Purchase Order`,
    },
  ];

  const poActions = [
    {
      label: "Close PO",
      icon: Lock,
      when: (r) => ["Open", "Partially Received"].includes(r.status),
      run: async (r) => {
        const pending = Number(r.pending_qty || 0);
        const reason = window.prompt(`Close ${r.id}?${pending > 0 ? ` Pending qty: ${pending}. A closure reason is required.` : ""}\n\nReason:`);
        if (reason === null) return false;
        if (pending > 0 && !reason.trim()) { notify("Closure reason is required", "error"); return false; }
        return apiPost(`/api/pos/${encodeURIComponent(r.id)}/action?action=close&reason=${encodeURIComponent(reason.trim())}`, {});
      },
      msg: (r) => `${r.id} closed`,
    },
    {
      label: "Cancel PO",
      icon: X,
      when: (r) => ["Open", "Draft", "Pending Authorization"].includes(r.status) && Number(r.received_qty || 0) === 0,
      run: async (r) => {
        const reason = window.prompt(`Cancel ${r.id}? This cannot be undone.\n\nCancellation reason (required):`);
        if (reason === null) return false;
        if (!reason.trim()) { notify("Cancellation reason is required", "error"); return false; }
        return apiPost(`/api/pos/${encodeURIComponent(r.id)}/action?action=cancel&reason=${encodeURIComponent(reason.trim())}`, {});
      },
      msg: (r) => `${r.id} cancelled`,
    },
  ];

  return (
    <>
    <TabbedPage title="Procurement" sub="Purchase requisitions, purchase orders, quotations and supplier performance" tabs={[
      {
        id: "pr",
        label: "Purchase Requisitions",
        node: (
          <CrudPanel
            coll="prs"
            prefix="PR-"
            itemName="Purchase requisition"
            addLabel="Create Purchase Requisition"
            filterKey="status"
            defaults={{ status: "Pending Approval" }}
            noEdit
            noDelete
            rowActions={prActions}
            fields={[
              F("id", "PR No.", "text", { auto: 1 }),
              { ...F("material", "Material", "select", { options: mats, req: 1 }), hint: prHint },
              { ...F("qty", "Quantity", "number", { req: 1 }), hint: prHint, uomOf: (f) => unitOf(f.material) },
              F("dept", "Department", "select", { options: DEPTS, req: 1 }),
              F("required", "Required By", "date", { req: 1 }),
              F("purpose", "Purpose", "textarea"),
              F("status", "Status", "select", { options: ["Draft", "Submitted", "Pending Approval", "Approved", "Rejected", "Cancelled", "Converted to PO"] }),
            ]}
            cols={[
              F("id", "PR No."), F("material", "Material"), { ...F("qty", "Qty", "number"), uomFrom: "material" },
              { key: "estimated_amount", label: "Est. Amount", render: (r) => inr(r.estimated_amount) },
              F("dept", "Dept"), F("required", "Required By"), F("status", "Status"),
            ]}
            onSave={(_, row) => apiPost("/api/prs", { ...row, branch_code: ui.plant })}
          />
        ),
      },
      {
        id: "po",
        label: "Purchase Orders",
        node: (
          <>
          {directPo.mode === "delegated" && (
            <div className="panel" style={{ padding: "8px 14px", marginBottom: 10, borderLeft: "3px solid #f5a21f", fontSize: 12, color: "#dbe5f6" }}>
              Generating under delegated authority granted by <b>{directPo.manager_name}</b>
              {directPo.valid_to ? ` (valid until ${directPo.valid_to})` : ""}.
            </div>
          )}
          {directPo.allowed === false && (
            <div className="panel" style={{ padding: "8px 14px", marginBottom: 10, borderLeft: "3px solid #ff6a5c", fontSize: 12, color: "#ffb4ab" }}>
              You do not have Direct PO authority — only the Plant Manager or an authorized delegate can create POs without a PR.
            </div>
          )}
          <CrudPanel
            coll="pos"
            prefix="PO-"
            itemName="Purchase order"
            addLabel="Create Purchase Order"
            filterKey="status"
            defaults={{ status: "Open" }}
            noEdit
            noDelete
            rowActions={poActions}
            fields={[
              F("id", "PO No.", "text", { auto: 1 }),
              F("pr_no", "Approved PR (optional)", "select", { options: (d) => (d.prs || []).filter((p) => p.status === "Approved").map((p) => p.id) }),
              F("supplier", "Supplier", "select", { options: (d) => (d.suppliers || []).map((s) => s.name), req: 1 }),
              F("material", "Material", "select", { options: mats, req: 1 }),
              { ...F("qty", "Quantity", "number", { req: 1 }), hint: poBudgetHint, hintColor: poBudgetColor, uomOf: (f) => unitOf(f.material) },
              { ...F("total", "Total Amount (₹)", "number", { req: 1 }), hint: poRateHint, hintColor: poRateColor, displayValue: (f) => { const i = poRateInfo(f.supplier, f.material); const q = Number(f.qty) || 0; return i && q ? Math.round(q * i.rate * 100) / 100 : ""; } },
              F("rate_reason", "Manual Rate Reason (if overridden)", "text"),
              F("due", "Due Date", "date", { req: 1 }),
              F("payment_terms", "Payment Terms", "select", { options: ["Credit", "Prepaid"] }),
            ]}
            cols={[
              F("id", "PO No."),
              F("pr_no", "PR"),
              F("supplier", "Supplier"),
              F("material", "Material"),
              { ...F("qty", "Ordered", "number"), uomFrom: "material" },
              { key: "received_qty", label: "Received", render: (r) => {
                const ord = Number(r.qty) || 0, rec = Number(r.received_qty || 0);
                const pct = ord > 0 ? Math.min(100, Math.round((rec / ord) * 100)) : 0;
                const col = pct >= 100 ? "#31d067" : pct > 0 ? "#f5a21f" : "#3a76d8";
                return <span style={{ display: "inline-flex", flexDirection: "column" }}><span>{rec.toLocaleString("en-IN")} {unitOf(r.material)}</span><span className="pbar"><i style={{ width: `${pct}%`, background: col }} /></span></span>;
              } },
              { ...F("pending_qty", "Pending", "number"), uomFrom: "material" },
              { key: "rate", label: "Rate", render: (r) => `${Number(r.rate).toLocaleString("en-IN")}/${unitOf(r.material)}` },
              { key: "total", label: "Total", render: (r) => inr(r.total ?? r.qty * r.rate) },
              F("due", "Due Date"), F("payment_terms", "Terms"),
              { key: "status", label: "Status", render: (r) => <span className={`pill ${r.status === "Closed" ? "g" : r.status === "Cancelled" ? "r" : "o"}`} data-tip={statusTip(r.status)}>{r.status}</span> },
            ]}
            onSave={(_, row) => {
              const sup = (data.suppliers || []).find((s) => s.name === row.supplier);
              const terms = row.payment_terms || ((sup?.payment_terms || "").toLowerCase().includes("prepaid") ? "Prepaid" : "Credit");
              const info = poRateInfo(row.supplier, row.material);
              const total = row.total === "" || row.total == null ? (info && row.qty ? Number(row.qty) * info.rate : null) : Number(row.total);
              return apiPost("/api/pos", { ...row, total, payment_terms: terms, rate_reason: row.rate_reason || null, branch_code: ui.plant });
            }}
          />
          </>
        ),
      },
      {
        id: "sup",
        label: "Suppliers",
        node: (
          <CrudPanel
            coll="suppliers"
            prefix="SUP-"
            itemName="Supplier"
            addLabel="Add Supplier"
            readOnly={!canManageSup}
            filterKey="city"
            defaults={{ status: "Active", lead_time_days: 7 }}
            noDelete
            fields={[
              F("id", "Supplier ID", "text", { auto: 1 }),
              F("name", "Supplier Name", "text", { req: 1 }),
              F("contact", "Contact Person", "text", { req: 1 }),
              F("phone", "Phone", "text", { req: 1 }),
              F("city", "City", "text", { req: 1 }),
              F("gstin", "GSTIN", "text"),
              F("payment_terms", "Payment Terms", "text"),
              F("lead_time_days", "Lead Time (Days)", "number"),
              F("status", "Status", "select", { options: ["Active", "Inactive"] }),
            ]}
            cols={[
              F("id", "ID"), F("name", "Supplier"), F("contact", "Contact"), F("city", "City"),
              F("lead_time_days", "Lead Time (d)", "number"), F("po_count", "POs", "number"),
              F("on_time_pct", "On-Time %"), F("status", "Status"),
            ]}
            onSave={(mode, row) =>
              mode === "add" ? apiPost("/api/suppliers", row) : apiPut(`/api/suppliers/${encodeURIComponent(row.id)}`, row)
            }
          />
        ),
      },
      {
        id: "spricing",
        label: "Supplier Pricing",
        node: <SupplierPricing canManage={canManageQtn || canManageSup} />,
      },
    ]} />
      {apr && (
        <Modal
          title={`Approve ${apr.r.id}`}
          onClose={() => { setApr(null); aprDone.current?.(false); }}
          footer={
            <>
              <button className="btn" onClick={() => { setApr(null); aprDone.current?.(false); }}>Cancel</button>
              <button
                className="btn primary"
                disabled={apr.busy}
                onClick={async () => {
                  setApr({ ...apr, busy: true });
                  try {
                    await apiPost(`/api/prs/${encodeURIComponent(apr.r.id)}/action?action=approve`, {});
                    setApr(null);
                    aprDone.current?.(true);
                  } catch (e) {
                    setApr({ ...apr, busy: false });
                    notify(e.message || "Approval failed", "error");
                  }
                }}
              >
                {apr.busy ? "Approving…" : "Approve PR"}
              </button>
            </>
          }
        >
          {(() => {
            const e = apr.est || {};
            const enough = Number(e.budget_available ?? 0) >= Number(e.estimated_amount ?? 0);
            const row = (l, v) => (
              <div key={l} style={{ display: "flex", justifyContent: "space-between", padding: "5px 0", borderBottom: "1px solid #ffffff10", fontSize: 12.5 }}>
                <span style={{ color: "#9fb2d3" }}>{l}</span><b>{v}</b>
              </div>
            );
            return (
              <div>
                {row("PR Number", apr.r.id)}
                {row("Estimated PR Amount", inr(e.estimated_amount))}
                {row("Total Procurement Budget", inr(e.budget_total))}
                {row("Already Committed", inr(e.budget_committed))}
                {row("Available Budget", inr(e.budget_available))}
                {row("Projected Available", inr(e.projected_available))}
                <div
                  style={{
                    marginTop: 12, padding: "10px 12px", borderRadius: 8, fontSize: 12.5, lineHeight: 1.5,
                    background: enough ? "rgba(34,197,94,.10)" : "rgba(239,68,68,.10)",
                    border: `1px solid ${enough ? "#22c55e55" : "#ef444455"}`,
                    color: enough ? "#86efac" : "#fca5a5",
                  }}
                >
                  {enough
                    ? "Sufficient Budget – This purchase can be accommodated within the available budget."
                    : "Insufficient Budget – This purchase exceeds the available procurement budget."}
                </div>
              </div>
            );
          })()}
        </Modal>
      )}
    </>
  );
}
