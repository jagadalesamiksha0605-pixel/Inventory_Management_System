import { useStore } from "../data/store";

const X0 = 51.3, X1 = 351.7, YB = 159, YT = 61;
const xs = (i, n) => X0 + ((X1 - X0) * i) / Math.max(1, n - 1);

function smooth(pts) {
  if (pts.length < 2) return "";
  const n = pts.length, dx = [], m = [], t = [];
  for (let i = 0; i < n - 1; i++) {
    dx[i] = pts[i + 1][0] - pts[i][0];
    m[i] = dx[i] ? (pts[i + 1][1] - pts[i][1]) / dx[i] : 0;
  }
  t[0] = m[0];
  t[n - 1] = m[n - 2];
  for (let i = 1; i < n - 1; i++) t[i] = m[i - 1] * m[i] <= 0 ? 0 : (m[i - 1] + m[i]) / 2;
  for (let i = 0; i < n - 1; i++) {
    if (m[i] === 0) { t[i] = 0; t[i + 1] = 0; continue; }
    const a = t[i] / m[i], b = t[i + 1] / m[i], h = Math.hypot(a, b);
    if (h > 3) { t[i] = (3 * a / h) * m[i]; t[i + 1] = (3 * b / h) * m[i]; }
  }
  let d = `M${pts[0][0]},${pts[0][1]}`;
  for (let i = 0; i < n - 1; i++) {
    const h = dx[i] / 3;
    d += ` C${pts[i][0] + h},${pts[i][1] + t[i] * h} ${pts[i + 1][0] - h},${pts[i + 1][1] - t[i + 1] * h} ${pts[i + 1][0]},${pts[i + 1][1]}`;
  }
  return d;
}

function Series({ movement, key_, color, dot, g, ys }) {
  const n = movement.length;
  const pts = movement.map((m, i) => [xs(i, n), ys(m[key_])]);
  const line = smooth(pts);
  const area = `${line} L${X1},${YB} L${X0},${YB} Z`;
  return (
    <g>
      <path d={area} fill={`url(#${g})`} />
      <path d={line} fill="none" stroke={color} strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" style={{ filter: `drop-shadow(0 0 2.5px ${color}99)` }} />
      {pts.map(([x, y], i) => (
        <circle key={i} cx={x} cy={y} r="2.6" fill={dot} stroke={color} strokeWidth="1.3">
          <title>{`${movement[i].label || `Day ${i + 1}`} · ${key_ === "inward" ? "Inward" : "Issue / Dispatch"}: ${Number(movement[i][key_]).toLocaleString("en-US")}`}</title>
        </circle>
      ))}
    </g>
  );
}

export default function StockMovement() {
  const { data } = useStore();
  const movement = data.dashboard?.movement?.length
    ? data.dashboard.movement
    : [{ d: 1, label: "—", inward: 0, issue: 0 }, { d: 2, label: "—", inward: 0, issue: 0 }];

  const rawMax = Math.max(100, ...movement.map((m) => Math.max(m.inward || 0, m.issue || 0)));
  const step = Math.ceil(rawMax / 5 / 50) * 50 || 250;
  const yMax = step * 5;
  const yTicks = [0, 1, 2, 3, 4, 5].map((i) => i * step);
  const ys = (v) => YB - (Math.min(yMax, v || 0) / yMax) * (YB - YT);

  const n = movement.length;
  const xIndices = n <= 8 ? movement.map((_, i) => i) : Array.from({ length: 8 }, (_, k) => Math.round((k * (n - 1)) / 7));
  const XT = xIndices.map((idx) => [movement[idx]?.label || `D${idx + 1}`, xs(idx, n)]);

  return (
    <section className="panel zoom-panel mv-panel">
      <h3>Stock Movement <small>(Last 30 Days)</small></h3>
      <svg className="mv-svg" width="371" height="191" viewBox="0 0 371 191">
        <defs>
          <linearGradient id="gi" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#1d6fe0" stopOpacity=".62" /><stop offset="1" stopColor="#123f86" stopOpacity=".22" /></linearGradient>
          <linearGradient id="go" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#f59a1f" stopOpacity=".50" /><stop offset="1" stopColor="#8a5a12" stopOpacity=".18" /></linearGradient>
        </defs>
        {yTicks.map((v) => (
          <g key={v}>
            <line x1={X0} x2={X1 + 8} y1={ys(v)} y2={ys(v)} stroke="#fff" strokeOpacity={v === 0 ? 0.28 : 0.13} />
            <text x="40" y={ys(v) + 3.5} textAnchor="end" fill="#c3d0e8" fontSize="10">{v.toLocaleString("en-US")}</text>
          </g>
        ))}
        {XT.map(([t, x]) => <line key={"v" + t + x} x1={x} x2={x} y1={YT - 4} y2={YB} stroke="#fff" strokeOpacity=".07" />)}
        {XT.map(([t, x]) => <line key={"k" + t + x} x1={x} x2={x} y1={YB} y2={YB + 5} stroke="#fff" strokeOpacity=".4" />)}
        <line x1={X0} x2={X0} y1={YT - 4} y2={YB + 5} stroke="#fff" strokeOpacity=".3" />
        <Series movement={movement} key_="inward" color="#3b9bff" dot="#d6e8ff" g="gi" ys={ys} />
        <Series movement={movement} key_="issue" color="#f5a21f" dot="#ffe2ab" g="go" ys={ys} />
        {XT.map(([t, x]) => <text key={t + x} x={x} y="178" textAnchor="middle" fill="#c3d0e8" fontSize="10">{t}</text>)}
        <circle cx="212" cy="45" r="4.2" fill="#2f8bff" /><text x="223" y="48.5" fill="#dbe5f6" fontSize="10">Inward</text>
        <circle cx="277" cy="45" r="4.2" fill="#f59a1f" /><text x="287" y="48.5" fill="#dbe5f6" fontSize="10">Issue / Dispatch</text>
      </svg>
    </section>
  );
}
