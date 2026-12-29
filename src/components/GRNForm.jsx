import { useEffect, useMemo, useState } from "react";
import { apiGet, apiPost } from "../data/api";
import { useStore } from "../data/store";
import Modal from "./Modal";

/* PO-based GRN creation: select a PO, review per-item pending quantities,
   enter only receipt details + receiving-now quantities. */
export default function GRNForm({ onClose, onSaved }) {
  const { data, notify, refresh } = useStore();
  const [poNo, setPoNo] = useState("");
  const [ctx, setCtx] = useState(null);
  const [loadingCtx, setLoadingCtx] = useState(false);
  const [ctxErr, setCtxErr] = useState("");
  const [qty, setQty] = useState({}); // po_item_id -> receiving now
  const [batch, setBatch] = useState({}); // po_item_id -> {batch_no, expiry_date}
  const [form, setForm] = useState({
    challan: "",
    challan_date: "",
    vehicle: "",
    invoice_no: "",
    received_date: new Date().toISOString().slice(0, 10),
    warehouse_id: "",
    remarks: "",
  });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState({});

  const receivablePos = useMemo(
    () => (data.pos || []).filter((p) => ["Open", "Partially Received"].includes(p.status)),
    [data.pos]
  );

  const warehouses = useMemo(() => {
    if (!ctx) return [];
    return (data.warehouses || []).filter((w) => !ctx.branch_code || w.branch_code === ctx.branch_code);
  }, [data.warehouses, ctx]);

  useEffect(() => {
    if (!poNo) {
      setCtx(null);
      setQty({});
      setBatch({});
      setCtxErr("");
      return;
    }
    let alive = true;
    setLoadingCtx(true);
    setCtxErr("");
    apiGet(`/api/pos/${encodeURIComponent(poNo)}/receipt-items`)
      .then((res) => {
        if (!alive) return;
        setCtx(res);
        setQty({});
        setBatch({});
        setForm((f) => ({ ...f, warehouse_id: res.warehouse_id ? String(res.warehouse_id) : "" }));
      })
      .catch((e) => {
        if (!alive) return;
        setCtx(null);
        setCtxErr(e.message || "Failed to load PO items");
      })
      .finally(() => alive && setLoadingCtx(false));
    return () => {
      alive = false;
    };
  }, [poNo]);

  const lines = ctx?.items || [];
  const activeLines = lines.filter((l) => Number(qty[l.po_item_id] || 0) > 0);

  const validate = () => {
    const e = {};
    if (!poNo) e.po = "Select a Purchase Order";
    if (!form.challan.trim()) e.challan = "Challan No. is required";
    if (!form.received_date) e.received_date = "Received date is required";
    let any = false;
    for (const l of lines) {
      const v = Number(qty[l.po_item_id] || 0);
      if (v < 0) {
        e[`q${l.po_item_id}`] = "Cannot be negative";
      } else if (v > 0) {
        any = true;
        if (v > l.pending_qty + 1e-6) {
          e[`q${l.po_item_id}`] = `Exceeds pending ${l.pending_qty}`;
        }
      }
    }
    if (lines.length && !any) e.items = "Enter a receiving quantity for at least one item";
    setErr(e);
    return Object.keys(e).length === 0;
  };

  const submit = async () => {
    if (!validate()) {
      notify("Please correct the highlighted fields", "error");
      return;
    }
    setBusy(true);
    try {
      const payload = {
        po: poNo,
        challan: form.challan.trim(),
        challan_date: form.challan_date || null,
        vehicle: form.vehicle.trim() || null,
        invoice_no: form.invoice_no.trim() || null,
        received_date: form.received_date,
        warehouse_id: form.warehouse_id ? Number(form.warehouse_id) : null,
        remarks: form.remarks.trim() || null,
        items: activeLines.map((l) => ({
          po_item_id: l.po_item_id,
          received_qty: Number(qty[l.po_item_id]),
          invoice_qty: null,
          batch_no: batch[l.po_item_id]?.batch_no?.trim() || null,
          expiry_date: batch[l.po_item_id]?.expiry_date || null,
        })),
      };
      const res = await apiPost("/api/grns/from-po", payload);
      await refresh();
      notify(`GRN ${res.id} created against ${res.po}`);
      onSaved?.(res);
      onClose();
    } catch (ex) {
      notify(ex.message || "GRN creation failed", "error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal
      title="Create GRN — Goods Receipt"
      wide
      onClose={onClose}
      footer={
        <>
          <button className="btn" onClick={onClose} disabled={busy}>Cancel</button>
          <button className="btn primary" onClick={submit} disabled={busy || !ctx}>
            {busy ? "Posting…" : "Create GRN"}
          </button>
        </>
      }
    >
      <div className="fgrid" style={{ marginBottom: 14 }}>
        <label className="full">
          <span>Purchase Order *</span>
          <select className={"inp" + (err.po ? " bad" : "")} value={poNo} onChange={(e) => setPoNo(e.target.value)} disabled={busy}>
            <option value="">Select PO…</option>
            {receivablePos.map((p) => (
              <option key={p.id} value={p.id}>
                {p.id} — {p.supplier} ({p.status})
              </option>
            ))}
          </select>
          {err.po && <em>{err.po}</em>}
        </label>
      </div>

      {loadingCtx && <p style={{ color: "#9fb2d3", fontSize: 12 }}>Loading PO items…</p>}
      {ctxErr && <div className="login-error" style={{ marginBottom: 12 }}>{ctxErr}</div>}

      {ctx && (
        <>
          <div className="grn-po-info">
            <span><b>Supplier:</b> {ctx.supplier}</span>
            <span><b>Branch:</b> {ctx.branch_code}</span>
            <span><b>Order Date:</b> {ctx.order_date}</span>
            <span><b>Expected:</b> {ctx.expected_delivery_date}</span>
            <span><b>Status:</b> {ctx.status}</span>
          </div>

          <div className="tw" style={{ marginBottom: 14, maxHeight: 260, overflowY: "auto" }}>
            <table className="dt">
              <thead>
                <tr>
                  <th>Material</th>
                  <th>UOM</th>
                  <th style={{ textAlign: "right" }}>Ordered</th>
                  <th style={{ textAlign: "right" }}>Received</th>
                  <th style={{ textAlign: "right" }}>Pending</th>
                  <th style={{ textAlign: "right" }}>Receiving Now</th>
                  <th>Batch No.</th>
                  <th>Expiry</th>
                </tr>
              </thead>
              <tbody>
                {lines.map((l) => (
                  <tr key={l.po_item_id}>
                    <td>
                      <b>{l.material}</b>
                      <div style={{ fontSize: 10.5, color: "#9fb2d3" }}>{l.material_name}</div>
                    </td>
                    <td>{l.uom}</td>
                    <td style={{ textAlign: "right" }}>{l.ordered_qty}</td>
                    <td style={{ textAlign: "right" }}>{l.received_qty}</td>
                    <td style={{ textAlign: "right" }}>
                      <b style={{ color: l.pending_qty > 0 ? "#f5a21f" : "#31d067" }}>{l.pending_qty}</b>
                    </td>
                    <td style={{ textAlign: "right" }}>
                      <input
                        className={"inp" + (err[`q${l.po_item_id}`] ? " bad" : "")}
                        type="number"
                        min="0"
                        step="any"
                        style={{ width: 110, height: 28, textAlign: "right" }}
                        value={qty[l.po_item_id] ?? ""}
                        placeholder={l.pending_qty > 0 ? `max ${l.pending_qty}` : "Fully received"}
                        disabled={busy || l.pending_qty <= 0}
                        onChange={(e) => setQty({ ...qty, [l.po_item_id]: e.target.value })}
                      />
                      {err[`q${l.po_item_id}`] && <div style={{ fontSize: 10, color: "#ff6a5c" }}>{err[`q${l.po_item_id}`]}</div>}
                    </td>
                    <td>
                      <input
                        className="inp"
                        style={{ width: 110, height: 28 }}
                        placeholder="Optional"
                        value={batch[l.po_item_id]?.batch_no ?? ""}
                        disabled={busy}
                        onChange={(e) => setBatch({ ...batch, [l.po_item_id]: { ...(batch[l.po_item_id] || {}), batch_no: e.target.value } })}
                      />
                    </td>
                    <td>
                      <input
                        className="inp"
                        type="date"
                        style={{ width: 130, height: 28 }}
                        value={batch[l.po_item_id]?.expiry_date ?? ""}
                        disabled={busy}
                        onChange={(e) => setBatch({ ...batch, [l.po_item_id]: { ...(batch[l.po_item_id] || {}), expiry_date: e.target.value } })}
                      />
                    </td>
                  </tr>
                ))}
                {lines.length === 0 && (
                  <tr><td colSpan="8" className="empty">This PO has no items</td></tr>
                )}
              </tbody>
            </table>
          </div>
          {err.items && <em style={{ color: "#ff6a5c", fontSize: 11 }}>{err.items}</em>}

          <div className="fgrid">
            <label>
              <span>Challan No. *</span>
              <input className={"inp" + (err.challan ? " bad" : "")} value={form.challan} onChange={(e) => setForm({ ...form, challan: e.target.value })} disabled={busy} />
              {err.challan && <em>{err.challan}</em>}
            </label>
            <label>
              <span>Challan Date</span>
              <input className="inp" type="date" value={form.challan_date} onChange={(e) => setForm({ ...form, challan_date: e.target.value })} disabled={busy} />
            </label>
            <label>
              <span>Vehicle No.</span>
              <input className="inp" value={form.vehicle} onChange={(e) => setForm({ ...form, vehicle: e.target.value })} disabled={busy} />
            </label>
            <label>
              <span>Supplier Invoice No.</span>
              <input className="inp" value={form.invoice_no} onChange={(e) => setForm({ ...form, invoice_no: e.target.value })} disabled={busy} />
            </label>
            <label>
              <span>Actual Receipt Date *</span>
              <input className={"inp" + (err.received_date ? " bad" : "")} type="date" value={form.received_date} onChange={(e) => setForm({ ...form, received_date: e.target.value })} disabled={busy} />
              {err.received_date && <em>{err.received_date}</em>}
            </label>
            <label>
              <span>Warehouse</span>
              <select className="inp" value={form.warehouse_id} onChange={(e) => setForm({ ...form, warehouse_id: e.target.value })} disabled={busy}>
                <option value="">Default warehouse</option>
                {warehouses.map((w) => (
                  <option key={w.db_id} value={w.db_id}>{w.name}</option>
                ))}
              </select>
            </label>
            <label className="full">
              <span>Remarks</span>
              <textarea className="inp" rows={2} value={form.remarks} onChange={(e) => setForm({ ...form, remarks: e.target.value })} disabled={busy} />
            </label>
          </div>
        </>
      )}
    </Modal>
  );
}
