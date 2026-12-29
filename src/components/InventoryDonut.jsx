import { useStore } from "../data/store";

// Donut drawn as plain SVG so the ring, hole and % labels match the reference exactly.
const CX = 94, CY = 112, RO = 71, RI = 39, RL = 55.2;
const pt = (r, a) => [CX + r * Math.sin(a), CY - r * Math.cos(a)];
function seg(a0, a1) {
  const [x0, y0] = pt(RO, a0), [x1, y1] = pt(RO, a1), [x2, y2] = pt(RI, a1), [x3, y3] = pt(RI, a0);
  const big = a1 - a0 > Math.PI ? 1 : 0;
  return `M${x0} ${y0} A${RO} ${RO} 0 ${big} 1 ${x1} ${y1} L${x2} ${y2} A${RI} ${RI} 0 ${big} 0 ${x3} ${y3}Z`;
}

export default function InventoryDonut({ onSelect }) {
  const { data } = useStore();
  const donut = data.dashboard?.donut || [
    { name: "Raw Materials", value: 34, amt: "₹ 0", pct: "(0%)", color: "#2f7bff" },
    { name: "Spare Parts", value: 33, amt: "₹ 0", pct: "(0%)", color: "#22b14c" },
    { name: "Finished Goods", value: 33, amt: "₹ 0", pct: "(0%)", color: "#f59a1f" },
  ];
  const totalLabel = data.dashboard?.total_value_label || "₹ 0";

  let acc = 0;
  const total = donut.reduce((s, d) => s + Math.max(1, d.value), 0);
  const parts = donut.map((d) => {
    const val = Math.max(1, d.value);
    const a0 = (acc / total) * Math.PI * 2;
    acc += val;
    const a1 = (acc / total) * Math.PI * 2;
    return { d, a0, a1, mid: (a0 + a1) / 2 };
  });

  return (
    <section className="panel donut-panel zoom-panel">
      <h3>Inventory by Category</h3>
      <div className="donut-body">
        <svg className="donut-svg" width="360" height="191" viewBox="0 0 360 191">
          {parts.map(({ d, a0, a1 }) => (
            <path key={d.name} d={seg(a0, a1)} fill={d.color} stroke="#0a1c30" strokeWidth=".8" style={{ cursor: "pointer" }} onClick={() => onSelect(d.name)} />
          ))}
          <circle cx={CX} cy={CY} r={RI - 0.4} fill="#081326" />
          <text x={CX} y={CY - 1} textAnchor="middle" fill="#fff" fontSize="12.5" fontWeight="700">{totalLabel}</text>
          <text x={CX} y={CY + 15} textAnchor="middle" fill="#dbe5f6" fontSize="10.5">Total</text>
          {parts.map(({ d, mid }) => {
            const [x, y] = pt(RL, mid);
            return <text key={d.name} x={x} y={y + 4} textAnchor="middle" fill="#fff" fontSize="11" fontWeight="600" style={{ pointerEvents: "none" }}>{d.value}%</text>;
          })}
        </svg>
        <ul className="legend">
          {donut.map((d) => (
            <li key={d.name} className="clickable" onClick={() => onSelect(d.name)}>
              <s style={{ background: d.color }} /><span>{d.name}</span><b>{d.amt}</b><em>{d.pct}</em>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}
