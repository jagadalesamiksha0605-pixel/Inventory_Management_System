import { useMemo, useState } from "react";
import { fmt } from "../data/inventoryData";
import { statusTip } from "./statusTips";

const good = /^(Active|Approved|Accepted|Completed|Delivered|Closed|In Stock|Available|Match|OK|Rising)$/;
const bad = /^(Rejected|Cancelled|Inactive|On Hold|Low|Below Min|Out of Stock|Shortage|Blocked|Variance|Falling|Excess|At Risk)$/;
export const pill = (v) => {
  const tip = statusTip(v);
  return <span className={"pill " + (good.test(v) ? "g" : bad.test(v) ? "r" : "o")} data-tip={tip}>{v}</span>;
};
const isStatus = (k) => k === "status" || k === "stockStatus" || k === "trend";

export function Cards({ items }) {
  return <div className="cards">{items.map(([l, v, c]) => <div className="sc" key={l}><span>{l}</span><b style={{ color: c }}>{v}</b></div>)}</div>;
}

export default function DataTable({ cols, rows, onRow, actions, emptyText, uomOf, flashId }) {
  const [s, setS] = useState({ k: null, d: 1 });
  const sorted = useMemo(() => !s.k ? rows : [...rows].sort((a, b) => {
    const x = a[s.k], y = b[s.k];
    return (typeof x === "number" && typeof y === "number" ? x - y : String(x ?? "").localeCompare(String(y ?? ""), undefined, { numeric: true })) * s.d;
  }), [rows, s]);
  return (
    <div className="tw">
      <table className="dt">
        <thead><tr>
          {cols.map((c) => <th key={c.key} onClick={() => setS({ k: c.key, d: s.k === c.key ? -s.d : 1 })}>{c.label}{s.k === c.key ? (s.d > 0 ? " ▲" : " ▼") : ""}</th>)}
          {actions && <th className="act">Actions</th>}
        </tr></thead>
        <tbody>
          {sorted.length === 0 && <tr><td className="empty" colSpan={cols.length + 1}>{emptyText || "No records found"}</td></tr>}
          {sorted.map((r, i) => {
            const rk = r.id ?? r.code ?? r.key ?? i;
            return (
            <tr key={rk} onClick={() => onRow?.(r)} className={(onRow ? "clickable" : "") + (flashId != null && String(rk) === String(flashId) ? " flash" : "")}>
              {cols.map((c) => <td key={c.key}>{c.render ? c.render(r) : isStatus(c.key) && r[c.key] ? pill(r[c.key]) : c.uomFrom ? `${fmt(r[c.key])}${uomOf?.(r[c.uomFrom]) ? " " + uomOf(r[c.uomFrom]) : ""}` : fmt(r[c.key])}</td>)}
              {actions && <td className="act" onClick={(e) => e.stopPropagation()}>{actions(r)}</td>}
            </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
