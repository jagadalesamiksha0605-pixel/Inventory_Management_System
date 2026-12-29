import Icon from "./Icon";
import CountUp from "./CountUp";
import { usePopup } from "./Popup";
import { useTilt } from "./useTilt";

const COLORS = { blue: "#7db2ff", blue2: "#3b8bff", green: "#3dff8a", orange: "#f5a21f", red: "#ff5a4d" };
const NOTE = {
  "Total Inventory Value": "Combined value of raw materials, spare parts and finished goods.",
  "Raw Materials": "Share of total inventory held as raw material.",
  "Spare Parts": "Share of total inventory held as spare parts.",
  "Finished Goods": "Share of total inventory held as finished goods.",
  "Low Stock Items": "Items at or below their reorder level.",
};
export default function KpiCard({ cls, icon, label, value, sub, subCls, arrow }) {
  const { show, node } = usePopup();
  const tilt = useTilt(6);
  const open = (e) => show(e.currentTarget, { title: label, icon, color: COLORS[cls], lines: [["Value", value], ["Detail", sub]], note: NOTE[label] });
  return (
    <div className={`kpi ${cls} tilt`} role="button" tabIndex={0} ref={tilt.ref} {...tilt.bind} onClick={open} onKeyDown={(e) => e.key === "Enter" && open({ currentTarget: e.currentTarget })}>
      <div className="kpi-ic"><Icon name={icon} size={30} /></div>
      <div className="kpi-body">
        <span className="kpi-label">{label}</span>
        <b className="kpi-value"><CountUp value={value} /></b>
        <span className={`kpi-sub ${subCls || ""}`}>{arrow && <Icon name="ChevronUp" size={13} strokeWidth={2.4} />}{sub}</span>
      </div>
      {node}
    </div>
  );
}
