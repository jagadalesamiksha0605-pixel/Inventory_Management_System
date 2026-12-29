import { usePopup } from "./Popup";
import { useStore } from "../data/store";

export default function TopMaterials() {
  const { data } = useStore();
  const { show, node } = usePopup();
  const topMaterials = data.dashboard?.topMaterials || [];

  return (
    <section className="panel top5 zoom-panel">
      <h3>Top 5 Materials by Inventory Value</h3>
      <table>
        <thead><tr><th>#</th><th>Material</th><th>Category</th><th>Stock Qty</th><th>Value (₹)</th></tr></thead>
        <tbody>
          {topMaterials.length === 0 && (
            <tr><td colSpan={5} style={{ textAlign: "center", color: "#9fb2d3" }}>No material balances found</td></tr>
          )}
          {topMaterials.map((r) => (
            <tr key={r[0]} tabIndex={0} onClick={(e) => show(e.currentTarget, { title: r[1], icon: "Package", color: "#f59a1f", lines: [["Code", r[5]], ["Category", r[2]], ["Stock Qty", r[3]], ["Value (₹)", r[4]]] })}>
              <td>{r[0]}</td><td>{r[1]}</td><td>{r[2]}</td><td>{r[3]}</td><td className="v">{r[4]}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {node}
    </section>
  );
}
