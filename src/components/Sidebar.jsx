import { useLocation, useNavigate } from "react-router-dom";
import Icon from "./Icon";
import Factory from "./Factory";
import { menu } from "../data/dashboardData";
import { useStore } from "../data/store";

const ROUTES = {
  "Dashboard": "/",
  "Material Master": "/materials",
  "Procurement": "/procurement",
  "Inward & GRN": "/inward",
  "Quality Control": "/quality",
  "Warehouse": "/warehouse",
  "Material Issue": "/issue",
  "Production": "/production",
  "Finished Goods": "/finished-goods",
  "Dispatch": "/dispatch",
  "Stock Audit": "/audit",
  "Reports & Analytics": "/reports",
  "Payment & Budget": "/payments",
  "AI Intelligence": "/ai",
  "Administration": "/admin",
};

// Sidebar module -> required read permission (Dashboard is always visible)
const MODULE_PERM = {
  "Material Master": "material.read",
  "Procurement": "procurement.read",
  "Inward & GRN": "inward.read",
  "Quality Control": "qc.read",
  "Warehouse": "warehouse.read",
  "Material Issue": "issue.read",
  "Production": "production.read",
  "Finished Goods": "finished.read",
  "Dispatch": "dispatch.read",
  "Stock Audit": "audit.read",
  "Reports & Analytics": "reports.read",
  "Payment & Budget": ["payment.read", "budget.read"],
  "AI Intelligence": "ai.read",
  "Administration": "admin.read",
};

export default function Sidebar() {
  const nav = useNavigate();
  const { pathname } = useLocation();
  const { can } = useStore();
  const active = Object.entries(ROUTES).find(([, path]) => path === pathname)?.[0] || "Dashboard";

  const visible = (label) => {
    const req = MODULE_PERM[label];
    if (!req) return true; // Dashboard and unmapped items
    return Array.isArray(req) ? req.some(can) : can(req);
  };

  const onPick = (key) => {
    const to = ROUTES[key] || "/";
    nav(to);
  };

  const item = (key, ic, label, chev, extra = "", two = false) => (
    <div
      key={key}
      role="button"
      tabIndex={0}
      className={"nav-item" + extra + (active === key ? " active" : "")}
      onClick={() => onPick(key)}
      onKeyDown={(e) => e.key === "Enter" && onPick(key)}
    >
      <Icon name={ic} size={17} />
      <span className={two ? "two-line" : undefined}>{two ? <>AI<br />Intelligence</> : label}</span>
      {chev && <Icon name="ChevronDown" size={13} className="chev" />}
    </div>
  );

  return (
    <aside className="sidebar">
      <div className="logo" onClick={() => nav("/")} role="button" tabIndex={0} onKeyDown={(e) => e.key === "Enter" && nav("/")} title="Go to Dashboard">
        <img src="/inventory-system-logo.svg" alt="Inventory Management System" className="logo-img" />
      </div>
      <div className="module">
        <Icon name="Box" size={17} color="#f59a1f" fill="#f59a1f" fillOpacity=".25" />
        <span className="two-line">Inventory<br />Management</span>
      </div>
      <nav className="nav">
        {menu.filter(([ic, label]) => visible(label)).map(([ic, label, chev]) => item(label, ic, label, chev))}
        {visible("AI Intelligence") && item("AI Intelligence", "Network", "AI Intelligence", false, " gap", true)}
        {visible("Administration") && item("Administration", "Settings", "Administration", true)}
      </nav>
      <Factory className="side-factory" variant="side" />
    </aside>
  );
}
