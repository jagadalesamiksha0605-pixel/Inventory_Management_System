import { Check, X, PauseCircle } from "lucide-react";
import TabbedPage from "../components/TabbedPage";
import CrudPanel from "../components/CrudPanel";
import { Cards } from "../components/DataTable";
import { useStore } from "../data/store";
import { apiPost } from "../data/api";
import { F, uomField } from "../data/inventoryData";

const fields = [
  F("id", "Inspection No."), F("grn", "Reference"), F("material", "Material"), { ...F("qty", "Inspected Qty", "number"), uomFrom: "material", ...uomField() },
  F("accepted_qty", "Accepted", "number"), F("rejected_qty", "Rejected", "number"), F("quarantined_qty", "Quarantined", "number"),
  F("inspector", "Inspector"), F("criteria", "Criteria"), F("measurements", "Measurements"),
  F("rejection_reason", "Rejection Reason"), F("status", "Status"), F("remarks", "Remarks", "textarea"),
];

const acts = [
  {
    label: "Accept full lot into usable stock",
    icon: Check,
    when: (r) => r.status === "Pending" || r.status === "On Hold",
    run: (r) => apiPost(`/api/inspections/${encodeURIComponent(r.id)}/decide`, {
      accepted_qty: r.qty, rejected_qty: 0, quarantined_qty: 0, inspector: "P. More", remarks: "Accepted into usable inventory",
    }),
    msg: (r) => `${r.id} accepted — usable stock updated`,
  },
  {
    label: "Quarantine / Hold lot",
    icon: PauseCircle,
    when: (r) => r.status === "Pending",
    run: (r) => apiPost(`/api/inspections/${encodeURIComponent(r.id)}/decide`, {
      accepted_qty: 0, rejected_qty: 0, quarantined_qty: r.qty, inspector: "P. More", remarks: "Placed on QC Hold / Quarantine",
    }),
    msg: (r) => `${r.id} placed On Hold`,
  },
  {
    label: "Reject lot (move to Rejected zone)",
    icon: X,
    when: (r) => r.status === "Pending" || r.status === "On Hold",
    run: (r) => apiPost(`/api/inspections/${encodeURIComponent(r.id)}/decide`, {
      accepted_qty: 0, rejected_qty: r.qty, quarantined_qty: 0, inspector: "P. More", rejection_reason: "Failed incoming tolerance", remarks: "Moved to Rejected Material Area",
    }),
    msg: (r) => `${r.id} rejected`,
  },
];

const panel = (st) => <CrudPanel coll="inspections" prefix="QC-" itemName="Inspection" fields={fields} where={(r) => r.status === st} readOnly rowActions={acts} />;

export default function QualityControl() {
  const { data } = useStore();
  const list = data.inspections || [];
  const n = (s) => list.filter((r) => r.status === s).length;
  const done = n("Approved") + n("Rejected");
  return (
    <TabbedPage title="Quality Control" sub="Inspect, accept, quarantine or reject received & returned materials" tabs={[
      { id: "pending", label: "Pending Inspections", node: panel("Pending") },
      { id: "hold", label: "On Hold / Quarantined", node: panel("On Hold") },
      { id: "approved", label: "Approved Materials", node: panel("Approved") },
      { id: "rejected", label: "Rejected Materials", node: panel("Rejected") },
      { id: "details", label: "All Inspections", node: <CrudPanel coll="inspections" itemName="Inspection" fields={fields} filterKey="status" readOnly rowActions={acts} /> },
      { id: "status", label: "Quality Status", node: <Cards items={[["Pending", n("Pending"), "#f59a1f"], ["On Hold", n("On Hold"), "#3b8bff"], ["Approved", n("Approved"), "#22c55e"], ["Pass rate", done ? Math.round((n("Approved") / done) * 100) + "%" : "—", "#3b8bff"]]} /> },
    ]} />
  );
}
