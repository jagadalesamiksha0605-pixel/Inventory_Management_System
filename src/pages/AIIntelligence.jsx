import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Check, RefreshCw } from "lucide-react";
import Icon from "../components/Icon";
import TabbedPage from "../components/TabbedPage";
import CrudPanel from "../components/CrudPanel";
import { useStore } from "../data/store";
import { apiPost } from "../data/api";
import { F } from "../data/inventoryData";
import { statusTip } from "../components/statusTips";

const RISK_COLOR = { CRITICAL: "#ef4444", HIGH: "#f59a1f", MEDIUM: "#3b8bff", LOW: "#22b14c" };

export default function AIIntelligence() {
  const nav = useNavigate();
  const { data, runApi } = useStore();
  const [analyzing, setAnalyzing] = useState(false);

  const overview = data.aiOverview || { alerts: [], demand: [], lowstock: [], excess: [] };
  const alerts = overview.alerts || [];
  const demand = overview.demand || [];
  const lowRows = overview.lowstock || [];
  const exRows = overview.excess || [];
  const branchComp = data.reportsSummary?.branchComparison || [];
  const consRows = Object.values(
    (data.prodOrders || []).reduce((m, o) => {
      const x = m[o.material] || (m[o.material] = { code: o.material, planned: 0, actual: 0 });
      x.planned += Number(o.reqQty || 0);
      x.actual += Number(o.consumed || 0);
      return m;
    }, {})
  ).map((x) => ({
    ...x,
    name: (data.materials || []).find((m) => m.code === x.code)?.name || x.code,
    variance: x.planned ? Math.round(((x.actual - x.planned) / x.planned) * 1000) / 10 + "%" : "—",
  }));

  const runAnalysis = async () => {
    try {
      setAnalyzing(true);
      await runApi(() => apiPost("/api/ai/analyze", {}), (r) => `Demand trend engine ran: ${r.summary?.active_candidates ?? 0} active insights`);
    } finally {
      setAnalyzing(false);
    }
  };

  const alertActions = [
    {
      label: "Acknowledge Alert",
      icon: Check,
      when: (r) => r.status === "Open",
      run: (r) => apiPost(`/api/ai/alerts/${encodeURIComponent(r.id)}/status?status=Acknowledged`, {}),
      msg: (r) => `${r.id} acknowledged`,
    },
  ];

  return (
    <TabbedPage title="AI Intelligence & Demand Alerts" sub="Explainable Pandas demand-trend, bulk-isolation, lead-time, branch & waste-prevention engine" tabs={[
      {
        id: "insights",
        label: "Demand Trend Alerts",
        node: (
          <>
            <div className="toolbar" style={{ marginBottom: 12 }}>
              <span className="count">{alerts.length} explainable alert{alerts.length === 1 ? "" : "s"}</span>
              <div className="sp" />
              <button className="btn primary" disabled={analyzing} onClick={runAnalysis}>
                <RefreshCw size={14} />{analyzing ? "Analyzing…" : "Run Demand Analysis"}
              </button>
            </div>
            <div className="ins-grid" style={{ marginBottom: 14 }}>
              {alerts.slice(0, 6).map((a) => (
                <div key={a.id} className="ins" onClick={() => nav("/ai?tab=alerts")}>
                  <Icon name="AlertTriangle" size={20} color={RISK_COLOR[a.risk_level] || "#f59a1f"} />
                  <div>
                    <b>[{a.category}] {a.material_code} (<span data-tip={statusTip(a.risk_level)}>{a.risk_level}</span>)</b>
                    <span>{a.reason}</span>
                  </div>
                </div>
              ))}
            </div>
            <CrudPanel
              rows={alerts}
              itemName="AI Alert"
              filterKey="category"
              exportable
              exportName="ai-demand-alerts"
              rowActions={alertActions}
              cols={[
                F("id", "Alert ID"), F("material_code", "Material"), F("branch", "Branch"),
                F("category", "Scenario"), F("historical_demand", "Hist Demand", "number"),
                F("current_demand", "Curr Demand", "number"), F("available_stock", "Avail", "number"),
                F("incoming_stock", "Incoming", "number"), { key: "risk_level", label: "Risk", render: (r) => <span data-tip={statusTip(r.risk_level)}>{r.risk_level}</span> }, F("status", "Status"),
              ]}
              fields={[
                F("id", "Alert ID"), F("material_code", "Material"), F("material_name", "Name"),
                F("branch", "Branch"), F("category", "Alert Category"), F("risk_level", "Risk Level"),
                F("historical_demand", "Historical Demand"), F("current_demand", "Current Demand"),
                F("available_stock", "Available Stock"), F("reserved_stock", "Reserved Stock"),
                F("incoming_stock", "Incoming PO Stock"), F("expected_demand", "Expected Demand"),
                F("lead_time_days", "Supplier Lead Time (Days)"), F("status", "Status"),
                F("reason", "Triggering Reason", "textarea"), F("recommendation", "Recommendation", "textarea"),
              ]}
            />
          </>
        ),
      },
      { id: "demand", label: "Demand Trends", node: <CrudPanel idKey="code" rows={demand} itemName="Material" filterKey="trend" exportable cols={[F("code", "Code"), F("name", "Material"), F("total", "Total Demand", "number"), F("avg", "Avg / Txn", "number"), F("last", "Last Txn", "number"), F("forecast", "30-day Forecast", "number"), F("trend", "Trend")]} /> },
      { id: "lowstock", label: "Low Stock Predictions", node: <CrudPanel idKey="code" rows={lowRows} itemName="Material" filterKey="status" exportable cols={[F("code", "Code"), F("name", "Material"), F("stock", "Usable Stock", "number"), F("min", "Min", "number"), F("cover", "Days of Cover"), F("status", "Risk")]} /> },
      { id: "excess", label: "Excess & Waste Risk", node: <CrudPanel idKey="code" rows={exRows} itemName="Material" exportable emptyText="No excess stock found." cols={[F("code", "Code"), F("name", "Material"), F("stock", "Stock", "number"), F("max", "Max", "number"), F("excess", "Excess Qty (over max)", "number"), F("value", "Excess Value (₹)", "number"), F("status", "Status")]} /> },
      { id: "branches", label: "Branch Comparison", node: <CrudPanel idKey="key" rows={branchComp} itemName="Branch Demand" filterKey="branch" exportable cols={[F("branch", "Branch"), F("code", "SKU"), F("name", "Material"), F("stock", "Available Stock", "number"), F("demand", "Valid Demand", "number")]} /> },
      { id: "consumption", label: "Consumption Analysis", node: <CrudPanel idKey="code" rows={consRows} itemName="Material" exportable cols={[F("code", "Code"), F("name", "Material"), F("planned", "Planned", "number"), F("actual", "Actual", "number"), F("variance", "Variance")]} /> },
    ]} />
  );
}
