import { Truck, PackageCheck, X } from "lucide-react";
import TabbedPage from "../components/TabbedPage";
import CrudPanel from "../components/CrudPanel";
import { Cards } from "../components/DataTable";
import { useStore } from "../data/store";
import { apiPost } from "../data/api";
import { F, uomField } from "../data/inventoryData";

const fields = [
  F("id", "Dispatch No.", "text", { auto: 1 }),
  F("customer", "Customer", "text", { req: 1 }),
  F("product", "Product", "select", { options: (d) => (d.finished || []).map((f) => f.name), req: 1 }),
  { ...F("qty", "Quantity", "number", { req: 1 }), uomOf: (f, d) => { const p = (d.finished || []).find((x) => x.name === f.product || x.code === f.product); return p?.uom || ""; } },
  F("vehicle", "Vehicle No.", "text", { req: 1 }),
  F("date", "Dispatch Date", "date", { req: 1 }),
  F("status", "Delivery Status", "select", { options: ["Planned", "In Transit", "Delivered", "Cancelled"] }),
];

const acts = [
  {
    label: "Mark In Transit",
    icon: Truck,
    when: (r) => r.status === "Planned",
    run: (r) => apiPost(`/api/dispatches/${encodeURIComponent(r.id)}/action?action=transit`, {}),
    msg: (r) => `${r.id} is in transit`,
  },
  {
    label: "Mark Delivered",
    icon: PackageCheck,
    when: (r) => r.status === "In Transit" || r.status === "Planned",
    run: (r) => apiPost(`/api/dispatches/${encodeURIComponent(r.id)}/action?action=deliver`, {}),
    msg: (r) => `${r.id} delivered`,
  },
  {
    label: "Cancel Dispatch (restore stock)",
    icon: X,
    when: (r) => r.status === "Planned" || r.status === "In Transit",
    run: (r) => apiPost(`/api/dispatches/${encodeURIComponent(r.id)}/action?action=cancel`, {}),
    msg: (r) => `${r.id} cancelled & stock restored`,
  },
];

export default function Dispatch() {
  const { data, ui } = useStore();
  const list = data.dispatches || [];
  const n = (s) => list.filter((r) => r.status === s).length;

  return (
    <TabbedPage title="Dispatch & Billing" sub="Outbound dispatches, customer invoices and demand billing history" tabs={[
      {
        id: "orders",
        label: "Dispatch Orders",
        node: (
          <CrudPanel
            coll="dispatches"
            prefix="DSP-"
            itemName="Dispatch"
            addLabel="Create Dispatch"
            filterKey="status"
            defaults={{ status: "Planned" }}
            noEdit
            noDelete
            fields={fields}
            rowActions={acts}
            where={(r) => r.status === "Planned" || r.status === "In Transit"}
            onSave={(_, row) => apiPost("/api/dispatches", { ...row, branch_code: ui.plant })}
          />
        ),
      },
      {
        id: "history",
        label: "Dispatch History",
        node: <CrudPanel coll="dispatches" itemName="Dispatch" fields={fields} readOnly filterKey="status" exportable where={(r) => r.status === "Delivered" || r.status === "Cancelled"} />,
      },
      {
        id: "billing",
        label: "Billing & Sales Invoices",
        node: (
          <CrudPanel
            coll="invoices"
            prefix="INV-"
            itemName="Invoice"
            addLabel="Create Sales Invoice"
            filterKey="status"
            noEdit
            noDelete
            exportable
            rowActions={[
              {
                label: "Cancel Invoice (exclude from demand)",
                icon: X,
                when: (r) => r.status === "Posted",
                run: (r) => apiPost(`/api/billing/invoices/${encodeURIComponent(r.id)}/cancel`, {}),
                msg: (r) => `${r.id} cancelled`,
              },
            ]}
            fields={[
              F("invoice_no", "Invoice No.", "text", { auto: 1 }),
              F("customer", "Customer", "select", { options: (d) => (d.customers || []).map((c) => c.name), req: 1 }),
              F("material", "Product / Material", "select", { options: (d) => (d.materials || []).map((m) => m.code), req: 1 }),
              { ...F("qty", "Quantity", "number", { req: 1 }), ...uomField() },
              F("unit_price", "Unit Price (₹)", "number"),
              F("invoice_date", "Invoice Date", "date", { req: 1 }),
            ]}
            cols={[F("id", "Invoice No."), F("branch", "Branch"), F("customer", "Customer"), F("material", "SKU"), { ...F("qty", "Qty", "number"), uomFrom: "material" }, F("total", "Total (₹)", "number"), F("date", "Date"), F("status", "Status"), F("source_system", "Source")]}
            onSave={(_, row) => apiPost("/api/billing/invoices", { ...row, branch_code: ui.plant })}
          />
        ),
      },
      {
        id: "status",
        label: "Delivery Status",
        node: <Cards items={[["Planned", n("Planned"), "#f59a1f"], ["In Transit", n("In Transit"), "#3b8bff"], ["Delivered", n("Delivered"), "#22c55e"], ["Cancelled", n("Cancelled"), "#ff5a5a"]]} />,
      },
    ]} />
  );
}
