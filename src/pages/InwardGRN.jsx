import { useState } from "react";
import TabbedPage from "../components/TabbedPage";
import CrudPanel from "../components/CrudPanel";
import GRNForm from "../components/GRNForm";
import { useStore } from "../data/store";
import { apiPost } from "../data/api";
import { F, uomField } from "../data/inventoryData";

const grnFields = [
  F("id", "GRN No.", "text", { auto: 1 }),
  F("po", "PO No.", "select", { options: (d) => (d.pos || []).filter((p) => ["Open", "Partially Received"].includes(p.status)).map((p) => p.id), req: 1 }),
  F("material", "Material", "select", { options: (d) => (d.materials || []).map((m) => m.code), req: 1 }),
  { ...F("invoice_qty", "Invoice Qty", "number", { req: 1 }), ...uomField() },
  { ...F("received", "Received Quantity", "number", { req: 1 }), ...uomField() },
  F("invoice_no", "Invoice No.", "text"),
  F("challan", "Challan No.", "text", { req: 1 }),
  F("vehicle", "Vehicle No.", "text"),
  F("batch_no", "Batch No. (optional)", "text"),
  F("date", "Received Date", "date", { req: 1 }),
];

const grnCols = [
  F("id", "GRN No."), F("po", "PO"), F("supplier", "Supplier"), F("material", "Material"),
  { ...F("invoice_qty", "Invoice Qty", "number"), uomFrom: "material" }, { ...F("received", "Received", "number"), uomFrom: "material" },
  { ...F("shortage", "Shortage", "number"), uomFrom: "material" }, { ...F("excess", "Excess", "number"), uomFrom: "material" },
  F("challan", "Challan"), F("date", "Date"), F("status", "Status"),
];

export default function InwardGRN() {
  const { data } = useStore();
  const [grnFormOpen, setGrnFormOpen] = useState(false);
  const bySupplier = Object.values((data.grns || []).reduce((m, g) => {
    const x = m[g.supplier] || (m[g.supplier] = { key: g.supplier, supplier: g.supplier, deliveries: 0, qty: 0, last: "" });
    x.deliveries++;
    x.qty += Number(g.received);
    if (g.date > x.last) x.last = g.date;
    return m;
  }, {}));

  const received = (data.pos || []).map((p) => ({
    id: p.id,
    material: p.material,
    ordered: p.qty,
    received: p.received_qty ?? 0,
    pending: p.pending_qty ?? Math.max(0, p.qty - (p.received_qty ?? 0)),
    status: p.status,
  }));

  return (
    <>
      <TabbedPage title="Inward & GRN" sub="Gate entries, goods receipt notes (posted to QC Hold) and PO receipt reconciliation" tabs={[
      {
        id: "entries",
        label: "Inward Entries & GRN",
        node: (
          <CrudPanel
            coll="grns"
            prefix="GRN-"
            itemName="GRN"
            addLabel="Create GRN"
            filterKey="status"
            noEdit
            noDelete
            fields={grnFields}
            cols={grnCols}
            onAdd={() => setGrnFormOpen(true)}
          />
        ),
      },
      {
        id: "gate",
        label: "Gate Entries",
        node: (
          <CrudPanel
            coll="gateEntries"
            prefix="GE-"
            itemName="Gate Entry"
            addLabel="Record Gate Entry"
            noEdit
            noDelete
            fields={[
              F("id", "Entry No.", "text", { auto: 1 }),
              F("po", "PO No.", "select", { options: (d) => (d.pos || []).map((p) => p.id), req: 1 }),
              F("vehicle", "Vehicle No.", "text", { req: 1 }),
              F("driver_name", "Driver Name", "text"),
              F("challan", "Challan No.", "text", { req: 1 }),
              F("challan_date", "Challan Date", "date", { req: 1 }),
            ]}
            cols={[F("id", "Entry"), F("po", "PO"), F("vehicle", "Vehicle"), F("driver", "Driver"), F("challan", "Challan"), F("date", "Date")]}
            onSave={(_, row) => apiPost("/api/gate-entries", row)}
          />
        ),
      },
      { id: "grn", label: "GRN History", node: <CrudPanel coll="grns" itemName="GRN" fields={grnFields} cols={grnCols} readOnly where={(r) => r.status !== "Pending QC"} filterKey="status" /> },
      {
        id: "delivery",
        label: "Supplier Delivery Details",
        node: <CrudPanel idKey="key" itemName="Supplier" rows={bySupplier} exportable cols={[F("supplier", "Supplier"), F("deliveries", "Deliveries", "number"), F("qty", "Total Qty Received", "number"), F("last", "Last Delivery", "date")]} />,
      },
      {
        id: "received",
        label: "PO Receipt Reconciliation",
        node: <CrudPanel rows={received} itemName="PO receipt" filterKey="status" exportable cols={[F("id", "PO No."), F("material", "Material"), { ...F("ordered", "Ordered"), uomFrom: "material" }, { ...F("received", "Received"), uomFrom: "material" }, { ...F("pending", "Pending"), uomFrom: "material" }, F("status", "Status")]} />,
      },
    ]} />
      {grnFormOpen && <GRNForm onClose={() => setGrnFormOpen(false)} />}
    </>
  );
}
