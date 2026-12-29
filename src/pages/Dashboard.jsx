import { useState } from "react";
import { useLocation } from "react-router-dom";
import Icon from "../components/Icon";
import KpiCard from "../components/KpiCard";
import StatCard from "../components/StatCard";
import InventoryDonut from "../components/InventoryDonut";
import StockMovement from "../components/StockMovement";
import AIInsights from "../components/AIInsights";
import TopMaterials from "../components/TopMaterials";
import Consumption from "../components/Consumption";
import Alerts from "../components/Alerts";
import DateRange from "../components/DateRange";
import { statusTip } from "../components/statusTips";
import Modal from "../components/Modal";
import DataTable from "../components/DataTable";
import { useStore } from "../data/store";

const CAT = { "Raw Materials": "Raw Material", "Spare Parts": "Spare Part" };

const EMPTY_KPIS = [
  { to: "/reports?tab=valuation", cls: "blue", icon: "Layers", label: "Total Inventory Value", value: "₹ 0", sub: "Loading…" },
  { to: "/materials?f=Raw%20Material", cls: "blue2", icon: "Box", label: "Raw Materials", value: "₹ 0", sub: "(0%)" },
  { to: "/materials?f=Spare%20Part", cls: "green", icon: "Cog", label: "Spare Parts", value: "₹ 0", sub: "(0%)" },
  { to: "/finished-goods", cls: "orange", icon: "Package", label: "Finished Goods", value: "₹ 0", sub: "(0%)" },
  { to: "/ai?tab=lowstock", cls: "red", icon: "AlertTriangle", label: "Low Stock Items", value: "0", sub: "Loading…" },
];

const EMPTY_STATS = [
  ["ClipboardList", "Pending PRs", 0, "/procurement?tab=pr"],
  ["ShoppingCart", "Pending POs", 0, "/procurement?tab=po"],
  ["Truck", "Inward / GRNs", 0, "/inward?tab=entries"],
  ["ShieldCheck", "QC Pending", 0, "/quality?tab=pending"],
  ["Factory", "Production Orders", 0, "/production?tab=orders"],
  ["Truck", "Dispatch (Today)", 0, "/dispatch?tab=orders"],
];

export default function Dashboard() {
  const { key: animKey } = useLocation();
  const { data, loading, apiError, refresh } = useStore();
  const [modal, setModal] = useState(null);
  const dash = data.dashboard;
  const kpis = dash?.kpis || EMPTY_KPIS;
  const stats = dash?.stats || EMPTY_STATS;
  const allAlerts = data.aiOverview?.alerts || [];

  const cat = modal?.cat;
  const isFG = cat === "Finished Goods";
  const rows = !cat ? [] : isFG ? data.finished : data.materials.filter((m) => m.category === CAT[cat]);
  const cols = isFG
    ? [{ key: "code", label: "Code" }, { key: "name", label: "Name" }, { key: "qty", label: "Qty" }, { key: "uom", label: "UoM" }]
    : [{ key: "code", label: "Code" }, { key: "name", label: "Name" }, { key: "stock", label: "Stock" }, { key: "unit", label: "Unit" }];

  return (
    <div key={animKey} className="dash-wrap">
      <div className="page-head">
        <div>
          <h2>Dashboard</h2>
          <p>
            Real-time inventory, procurement, production and stock overview
            {loading ? " · Syncing…" : ""}
            {apiError ? (
              <>
                {" · "}
                <span style={{ color: "#ff6a5c", cursor: "pointer" }} onClick={() => refresh()}>
                  API offline ({apiError}) — Retry
                </span>
              </>
            ) : null}
          </p>
        </div>
        <DateRange />
      </div>
      <div className="kpi-row">{kpis.map((k) => <KpiCard key={k.label} {...k} />)}</div>
      <div className="stat-row">{stats.map(([i, l, v, to]) => <StatCard key={l} icon={i} label={l} value={v} to={to} />)}</div>
      <div className="row-charts"><InventoryDonut onSelect={(c) => setModal({ cat: c })} /><StockMovement /><AIInsights /></div>
      <div className="row-bottom"><TopMaterials /><Consumption /><Alerts onViewAll={() => setModal({ all: true })} /></div>

      {cat && (
        <Modal title={`${cat} – inventory`} onClose={() => setModal(null)} wide
          footer={<button className="btn primary" onClick={() => setModal(null)}>Close</button>}>
          <DataTable cols={cols} rows={rows} />
        </Modal>
      )}
      {modal?.all && (
        <Modal title="All alerts & notifications" onClose={() => setModal(null)} wide>
          <div className="alist">
            {allAlerts.length === 0 && <div className="dd-empty">No active alerts</div>}
            {allAlerts.map((a) => (
              <div key={a.id} className="dd-item">
                <Icon name="AlertTriangle" size={16} color={a.risk_level === "CRITICAL" ? "#ef4444" : "#f59a1f"} />
                <span style={{ flex: 1 }}><b>{a.material_code}</b> — {a.reason}</span>
                <small data-tip={statusTip(a.risk_level)}>{a.risk_level}</small>
              </div>
            ))}
          </div>
        </Modal>
      )}
    </div>
  );
}
