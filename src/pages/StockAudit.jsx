import { Check, RefreshCw } from "lucide-react";
import TabbedPage from "../components/TabbedPage";
import CrudPanel from "../components/CrudPanel";
import { useStore } from "../data/store";
import { apiPost } from "../data/api";
import { F, uomField } from "../data/inventoryData";

const auditFields = [
  F("id", "Audit No.", "text", { auto: 1 }),
  F("name", "Audit Name", "text", { req: 1 }),
  F("warehouse", "Warehouse", "select", { options: (d) => (d.warehouses || []).map((w) => w.name), req: 1 }),
  F("date", "Audit Date", "date", { req: 1 }),
  F("status", "Status", "select", { options: ["Draft", "In Progress", "Completed"] }),
];

export default function StockAudit() {
  const { data } = useStore();
  const lines = data.auditLines || [];
  const cols = [
    F("id", "Line"), F("audit", "Audit"), F("material", "Material"),
    F("system", "System Stock", "number"), F("physical", "Physical Stock", "number"),
    F("variance", "Variance", "number"), F("varPct", "Var %"), F("value", "Value (₹)", "number"), F("status", "Result"),
  ];

  const adjust = {
    label: "Post authorized ledger adjustment",
    icon: RefreshCw,
    when: (r) => r.variance !== 0 && r.status === "Variance",
    run: (r) => apiPost(`/api/audit-lines/${encodeURIComponent(r.id)}/adjust`, {}),
    msg: (r) => `${r.material} ledger adjusted to ${r.physical}`,
  };

  return (
    <TabbedPage title="Stock Audit" sub="Physical verification, comparison and ledger-backed variance adjustments" tabs={[
      {
        id: "new",
        label: "Start New Audit",
        node: (
          <CrudPanel
            coll="audits"
            prefix="AUD-"
            itemName="Audit"
            addLabel="Start New Audit"
            filterKey="status"
            defaults={{ status: "In Progress" }}
            noEdit
            noDelete
            fields={auditFields}
            rowActions={[
              {
                label: "Complete audit",
                icon: Check,
                when: (r) => r.status !== "Completed",
                run: (r) => apiPost(`/api/audits/${encodeURIComponent(r.id)}/complete`, {}),
                msg: (r) => `${r.id} completed`,
              },
            ]}
            onSave={(_, row) => apiPost("/api/audits", row)}
          />
        ),
      },
      {
        id: "entry",
        label: "Physical Stock Entry",
        node: (
          <CrudPanel
            coll="auditLines"
            prefix="AL-"
            itemName="Count entry"
            addLabel="Add Physical Count"
            filterKey="audit"
            noEdit
            noDelete
            fields={[
              F("id", "Entry No.", "text", { auto: 1 }),
              F("audit", "Audit", "select", { options: (d) => (d.audits || []).filter((a) => a.status !== "Completed").map((a) => a.id), req: 1 }),
              F("material", "Material", "select", { options: (d) => (d.materials || []).map((m) => m.code), req: 1 }),
              { ...F("physical", "Physical Quantity", "number", { req: 1 }), ...uomField() },
            ]}
            cols={[F("id", "Line"), F("audit", "Audit"), F("material", "Material"), { ...F("system", "System", "number"), uomFrom: "material" }, { ...F("physical", "Physical", "number"), uomFrom: "material" }, { ...F("variance", "Variance", "number"), uomFrom: "material" }, F("status", "Status")]}
            onSave={(_, row) => apiPost("/api/audit-lines", row)}
          />
        ),
      },
      { id: "compare", label: "System Stock Comparison", node: <CrudPanel rows={lines} cols={cols} itemName="Audit line" filterKey="audit" exportable /> },
      { id: "variance", label: "Stock Variance", node: <CrudPanel rows={lines} cols={cols} itemName="Variance" where={(r) => r.variance !== 0} rowActions={[adjust]} exportable /> },
      { id: "history", label: "Audit History", node: <CrudPanel coll="audits" itemName="Audit" fields={auditFields} readOnly where={(r) => r.status === "Completed"} /> },
    ]} />
  );
}
