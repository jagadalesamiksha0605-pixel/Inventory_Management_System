import { usePopup } from "./Popup";
import { useStore } from "../data/store";

const MAXLEN = { Stainless: 128, Aluminium: 84, Lubricants: 70, Industrial: 70, Copper: 70, Mild: 100 };

export default function Consumption() {
  const { data } = useStore();
  const { show, node } = usePopup();
  const consumption = data.dashboard?.consumption || [];

  return (
    <section className="panel cons zoom-panel">
      <h3>Material Consumption vs Plan</h3>
      <div className="mv-legend left"><span><s style={{ background: "#5b6b85" }} />Planned Consumption</span><span><s style={{ background: "#f59a1f" }} />Actual Consumption</span></div>
      <div className="cons-grid" aria-hidden>{[0, 1, 2, 3].map((i) => <i key={i} />)}</div>
      {consumption.map((c, i) => {
        const max = Math.max(1, c.planned, c.actual);
        const L = MAXLEN[c.name] || 110;
        return (
          <div
            className="cons-row"
            key={c.name}
            role="button"
            tabIndex={0}
            style={{ top: [62, 101, 138][i] ?? 62 + i * 38 }}
            onClick={(e) => show(e.currentTarget, { title: `${c.name} consumption`, icon: "BarChart3", color: c.cls === "pos" ? "#ff5a4d" : "#31d067", lines: [["Planned", c.pl], ["Actual", c.al], ["Variance", c.delta]], note: c.cls === "pos" ? "Actual consumption is above plan." : "Actual consumption is below plan." })}
          >
            <span className="cn">{c.name}</span>
            <div className="bars">
              <div className="bar plan" style={{ width: (c.planned / max) * L }}><em>{c.pl}</em></div>
              <div className="bar act" style={{ width: (c.actual / max) * L }}><em>{c.al}</em></div>
            </div>
            <b className={c.cls}>{c.delta}</b>
          </div>
        );
      })}
      {node}
    </section>
  );
}
