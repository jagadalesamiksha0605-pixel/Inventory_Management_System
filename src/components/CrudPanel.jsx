import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Plus, Eye, Pencil, Trash2, Search, Download } from "lucide-react";
import { useStore } from "../data/store";
import { nextId, fmt, uomMap } from "../data/inventoryData";
import DataTable from "./DataTable";
import Modal from "./Modal";

/* Generic list + add/edit/delete/view panel. Supports both local collections and async FastAPI handlers. */
export default function CrudPanel(p) {
  const {
    coll, rows: rowsProp, idKey = "id", prefix = "", filterKey, readOnly = !coll && !p.onSave,
    noDelete = !p.onDelete && !coll, noEdit = false, where, defaults = {}, addLabel = "Add",
    itemName = "Record", rowActions = [], validate, beforeSave, afterAdd, summary, exportName, emptyText,
    onSave, onDelete,
  } = p;
  const ctx = useStore();
  const { data, setColl, notify, refresh } = ctx;
  const fields = p.fields || p.cols;
  const cols = p.cols || fields.filter((f) => f.type !== "textarea");
  const all = rowsProp || data[coll] || [];
  const base = where ? all.filter(where) : all;
  const [sp, setSp] = useSearchParams();
  const [q, setQ] = useState("");
  const [flt, setFlt] = useState(sp.get("f") || "");
  const [modal, setModal] = useState(null);
  const [form, setForm] = useState({});
  const [err, setErr] = useState({});
  const [busy, setBusy] = useState(false);
  const [flashId, setFlashId] = useState(null);
  const open = sp.get("open");

  const flash = (row) => {
    const id = row.id ?? row.code ?? row[idKey];
    setFlashId(id);
    setTimeout(() => setFlashId((c) => (c === id ? null : c)), 1500);
  };

  useEffect(() => {
    if (!open) return;
    const r = all.find((x) => String(x[idKey]) === open);
    if (r) setModal({ mode: "view", row: r });
  }, [open, all.length]); // eslint-disable-line

  const close = () => {
    setModal(null);
    if (sp.get("open")) {
      const n = new URLSearchParams(sp);
      n.delete("open");
      setSp(n, { replace: true });
    }
  };

  const opts = filterKey ? [...new Set(base.map((r) => r[filterKey]))].filter(Boolean) : [];
  const t = q.toLowerCase();
  const rows = base.filter(
    (r) => (!flt || r[filterKey] === flt) && (!t || Object.values(r).some((v) => String(v).toLowerCase().includes(t)))
  );

  const openAdd = () => {
    const f = { ...defaults };
    fields.forEach((x) => {
      if (x.auto) f[x.key] = nextId(all, idKey, prefix);
    });
    setForm(f);
    setErr({});
    setModal({ mode: "add" });
  };

  const openEdit = (r) => {
    setForm({ ...r });
    setErr({});
    setModal({ mode: "edit", row: r });
  };

  const save = async () => {
    const e = { ...(validate?.(form, data) || {}) };
    fields.forEach((f) => {
      const v = form[f.key];
      if (f.req && (v === undefined || String(v).trim() === "")) e[f.key] = "Required";
      else if (f.type === "number" && v !== "" && v !== undefined && (isNaN(v) || Number(v) < 0)) e[f.key] = "Enter a number ≥ 0";
    });
    if (modal.mode === "add" && !e[idKey] && all.some((r) => String(r[idKey]) === String(form[idKey]))) {
      e[idKey] = "Already exists";
    }
    if (Object.keys(e).length) {
      setErr(e);
      notify("Please correct the highlighted fields", "error");
      return;
    }
    const msg = beforeSave?.(form, data, modal.mode);
    if (msg) {
      notify(msg, "error");
      return;
    }
    const row = { ...form };
    fields.forEach((f) => {
      if (f.type === "number" && row[f.key] !== "" && row[f.key] !== undefined) row[f.key] = Number(row[f.key]);
    });

    if (onSave) {
      try {
        setBusy(true);
        await onSave(modal.mode, row, ctx);
        await refresh();
        flash(row);
        notify(`${itemName} ${row[idKey] || ""} ${modal.mode === "add" ? "created" : "updated"}`.trim());
        close();
      } catch (ex) {
        notify(ex.message || "Save failed", "error");
      } finally {
        setBusy(false);
      }
      return;
    }

    if (modal.mode === "add") {
      setColl(coll, (r) => [...r, row]);
      afterAdd?.(row, ctx);
      notify(`${itemName} ${row[idKey]} created`);
    } else {
      setColl(coll, (r) => r.map((x) => (x[idKey] === modal.row[idKey] ? { ...x, ...row } : x)));
      notify(`${itemName} ${row[idKey]} updated`);
    }
    flash(row);
    close();
  };

  const remove = async () => {
    if (onDelete) {
      try {
        setBusy(true);
        await onDelete(modal.row, ctx);
        await refresh();
        notify(`${itemName} ${modal.row[idKey]} deleted`);
        close();
      } catch (ex) {
        notify(ex.message || "Cannot delete record", "error");
      } finally {
        setBusy(false);
      }
      return;
    }
    setColl(coll, (r) => r.filter((x) => x[idKey] !== modal.row[idKey]));
    notify(`${itemName} ${modal.row[idKey]} deleted`);
    close();
  };

  const run = async (a, r) => {
    if (a.run) {
      try {
        const res = await a.run(r, ctx);
        if (res === false) return;
        await refresh();
        flash(r);
        if (a.msg) notify(a.msg(r));
      } catch (ex) {
        notify(ex.message || "Action failed", "error");
      }
      return;
    }
    if (a.patch && coll) setColl(coll, (rs) => rs.map((x) => (x[idKey] === r[idKey] ? { ...x, ...a.patch(r) } : x)));
    a.effect?.(r, ctx);
    notify(a.msg(r));
  };

  const exportCsv = () => {
    const line = (l) => l.map((v) => `"${String(v ?? "").replace(/"/g, '""')}"`).join(",");
    const csv = [line(cols.map((c) => c.label)), ...rows.map((r) => line(cols.map((c) => r[c.key])))].join("\n");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    a.download = `${exportName || coll || "report"}.csv`;
    a.click();
    notify("CSV exported");
  };

  const optsOf = (f) => (typeof f.options === "function" ? f.options(data) : f.options || []);

  const actions = (r) => (
    <>
      <button className="ia" title="View details" onClick={() => setModal({ mode: "view", row: r })}><Eye size={14} /></button>
      {!readOnly && !noEdit && <button className="ia" title="Edit" onClick={() => openEdit(r)}><Pencil size={14} /></button>}
      {!readOnly && !noDelete && <button className="ia del" title="Delete" onClick={() => setModal({ mode: "del", row: r })}><Trash2 size={14} /></button>}
      {rowActions.filter((a) => !a.when || a.when(r)).map((a) => {
        const I = a.icon;
        return <button key={a.label} className="ia" title={a.label} onClick={() => run(a, r)}><I size={14} /></button>;
      })}
    </>
  );

  return (
    <>
      <div className="toolbar">
        <div className="tsearch"><Search size={14} /><input placeholder="Search…" value={q} onChange={(e) => setQ(e.target.value)} /></div>
        {filterKey && (
          <select className="inp fsel" value={flt} onChange={(e) => setFlt(e.target.value)}>
            <option value="">All {filterKey}</option>{opts.map((o) => <option key={o}>{o}</option>)}
          </select>
        )}
        <span className="count">{rows.length} record{rows.length === 1 ? "" : "s"}{summary ? ` · ${summary}` : ""}</span>
        <div className="sp" />
        {p.extraToolbar}
        {p.exportable && <button className="btn" onClick={exportCsv}><Download size={14} />Export CSV</button>}
        {!readOnly && <button className="btn primary" onClick={p.onAdd || openAdd}><Plus size={14} />{addLabel}</button>}
      </div>
      <DataTable cols={cols} rows={rows} onRow={(r) => setModal({ mode: "view", row: r })} actions={actions} emptyText={emptyText} uomOf={(c) => uomMap(data)[c]} flashId={flashId} />

      {modal && (modal.mode === "add" || modal.mode === "edit") && (
        <Modal
          title={`${modal.mode === "add" ? addLabel : "Edit " + itemName}`}
          onClose={close}
          footer={<><button className="btn" onClick={close}>Cancel</button><button className="btn primary" disabled={busy} onClick={save}>{busy ? "Saving…" : "Save"}</button></>}
        >
          <div className="fgrid">
            {fields.map((f) => (
              <label key={f.key} className={f.type === "textarea" ? "full" : ""}>
                <span>{f.label}{f.req ? " *" : ""}</span>
                {f.type === "select" ? (
                  <select className={"inp" + (err[f.key] ? " bad" : "")} value={form[f.key] ?? ""} onChange={(e) => setForm({ ...form, [f.key]: e.target.value })}>
                    <option value="">Select…</option>{optsOf(f).map((o) => <option key={o}>{o}</option>)}
                  </select>
                ) : f.type === "textarea" ? (
                  <textarea className="inp" value={form[f.key] ?? ""} onChange={(e) => setForm({ ...form, [f.key]: e.target.value })} />
                ) : f.uomOf ? (
                  <div className="inp-uom">
                    <input
                      className={"inp" + (err[f.key] ? " bad" : "")}
                      type={f.type}
                      min={f.type === "number" ? 0 : undefined}
                      value={form[f.key] ?? ""}
                      disabled={f.auto || (modal.mode === "edit" && f.key === idKey)}
                      onChange={(e) => setForm({ ...form, [f.key]: e.target.value })}
                    />
                    <span className="uom-tag">{f.uomOf(form, data)}</span>
                  </div>
                ) : (
                  <input
                    className={"inp" + (err[f.key] ? " bad" : "")}
                    type={f.type}
                    min={f.type === "number" ? 0 : undefined}
                    value={(form[f.key] === "" || form[f.key] == null) && f.displayValue ? (f.displayValue(form) ?? "") : (form[f.key] ?? "")}
                    disabled={f.auto || (modal.mode === "edit" && f.key === idKey)}
                    onChange={(e) => setForm({ ...form, [f.key]: e.target.value })}
                  />
                )}
                {f.hint && <em className="hint" style={{ color: typeof f.hintColor === "function" ? f.hintColor(form) : (f.hintColor || "#9fc1ff"), fontStyle: "normal", fontSize: 10.5 }}>{f.hint(form)}</em>}
                {err[f.key] && <em>{err[f.key]}</em>}
              </label>
            ))}
          </div>
        </Modal>
      )}
      {modal?.mode === "view" && (
        <Modal
          title={`${itemName} details`}
          onClose={close}
          footer={<>{!readOnly && !noEdit && <button className="btn" onClick={() => openEdit(modal.row)}>Edit</button>}<button className="btn primary" onClick={close}>Close</button></>}
        >
          <dl className="dl">
            {fields.map((f) => {
              const u = f.uomOf ? f.uomOf(modal.row, data) : "";
              return <div key={f.key} className={f.type === "textarea" ? "full" : ""}><dt>{f.label}</dt><dd {...(f.viewTip ? { "data-tip": f.viewTip(modal.row) } : {})}>{(f.viewLabel ? f.viewLabel(modal.row) : fmt(modal.row[f.key])) || "—"}{u ? ` ${u}` : ""}</dd></div>;
            })}
          </dl>
        </Modal>
      )}
      {modal?.mode === "del" && (
        <Modal
          title="Delete record"
          onClose={close}
          footer={<><button className="btn" onClick={close}>Cancel</button><button className="btn danger" disabled={busy} onClick={remove}>Delete</button></>}
        >
          <p>Delete <b>{modal.row[idKey]}</b>? This cannot be undone.</p>
        </Modal>
      )}
    </>
  );
}
