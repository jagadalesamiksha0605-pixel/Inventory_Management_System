import { useEffect, useRef, useState } from "react";
import Icon from "./Icon";
import { useStore } from "../data/store";

const fmtD = (s) => new Date(s + "T00:00:00Z").toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" });
const iso = (d) => d.toISOString().slice(0, 10);
export default function DateRange() {
  const { ui, setUi, notify } = useStore();
  const [open, setOpen] = useState(false);
  const [f, setF] = useState(ui.range);
  const ref = useRef();
  useEffect(() => {
    const h = (e) => { if (!ref.current?.contains(e.target)) setOpen(false); };
    document.addEventListener("mousedown", h);
    return () => document.removeEventListener("mousedown", h);
  }, []);
  const apply = (r) => {
    if (!r.from || !r.to) return notify("Select both dates", "error");
    if (r.from > r.to) return notify("Start date must be on or before end date", "error");
    setUi("range", r); setF(r); setOpen(false); notify("Date range updated");
  };
  const preset = (days) => { const t = new Date(); const s = new Date(Date.now() - (days - 1) * 864e5); apply({ from: iso(s), to: iso(t) }); };
  return (
    <div ref={ref} style={{ display: "contents" }}>
      <div className="date" onClick={() => { setF(ui.range); setOpen(!open); }}>
        <Icon name="Calendar" size={16} /><span>{fmtD(ui.range.from)} – {fmtD(ui.range.to)}</span><Icon name="ChevronDown" size={14} />
      </div>
      {open && (
        <div className="dd dd-date" style={{ right: 0, top: 42, width: 292, zIndex: 60 }}>
          <div className="dr-row"><label>From<input className="inp" type="date" value={f.from} onChange={(e) => setF({ ...f, from: e.target.value })} /></label>
            <label>To<input className="inp" type="date" value={f.to} onChange={(e) => setF({ ...f, to: e.target.value })} /></label></div>
          <div className="dr-row"><button className="btn" onClick={() => preset(7)}>Last 7 days</button><button className="btn" onClick={() => preset(30)}>Last 30 days</button></div>
          <div className="dr-row end"><button className="btn" onClick={() => setOpen(false)}>Cancel</button><button className="btn primary" onClick={() => apply(f)}>Apply</button></div>
        </div>
      )}
    </div>
  );
}
