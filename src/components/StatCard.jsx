import Icon from "./Icon";
import CountUp from "./CountUp";
import { usePopup } from "./Popup";
import { useTilt } from "./useTilt";

// Bright neon-green icons (with glow) for the three highlighted cards.
const NEON = { "Inward / GRNs": "#4dff95", "QC Pending": "#3df2b0", "Production Orders": "#4dff95" };
const NOTE = {
  "Pending PRs": "Purchase requisitions waiting for approval.",
  "Pending POs": "Purchase orders awaiting supplier delivery.",
  "Inward / GRNs": "Goods receipt notes posted for incoming material.",
  "QC Pending": "Received lots waiting for quality inspection.",
  "Production Orders": "Work orders currently running or scheduled.",
  "Dispatch (Today)": "Deliveries planned to leave the plant today.",
};
export default function StatCard({ icon, label, value }) {
  const { show, node } = usePopup();
  const tilt = useTilt(6);
  const neon = NEON[label];
  const open = (e) => show(e.currentTarget, { title: label, icon, color: neon || "#4aa3ff", lines: [["Count", String(value)]], note: NOTE[label] });
  return (
    <div className="stat tilt" role="button" tabIndex={0} ref={tilt.ref} {...tilt.bind} onClick={open} onKeyDown={(e) => e.key === "Enter" && open({ currentTarget: e.currentTarget })}>
      <span className={neon ? "stat-ic neon" + (label === "Production Orders" ? " tile" : "") : "stat-ic"} style={neon ? { color: neon } : { color: "#4aa3ff" }}>
        <Icon name={icon} size={26} color={neon || "#4aa3ff"} />
      </span>
      <div><span>{label}</span><b><CountUp value={value} /></b></div>
      {node}
    </div>
  );
}
