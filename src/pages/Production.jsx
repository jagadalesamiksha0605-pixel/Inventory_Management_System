import TabbedPage from "../components/TabbedPage";
import CrudPanel from "../components/CrudPanel";
import { Cards } from "../components/DataTable";
import { useStore } from "../data/store";
import { apiPost } from "../data/api";
import { F, uomField, uomMap, uomOfCode } from "../data/inventoryData";

export default function Production() {
  const { data, ui } = useStore();
  const ord = data.prodOrders || [];
  const required = ord.map((o) => {
    const st = (data.materials || []).find((m) => m.code === o.material)?.stock ?? 0;
    return { id: o.id, material: o.material, reqQty: o.reqQty, stock: st, shortage: Math.max(0, o.reqQty - st), status: st >= o.reqQty ? "OK" : "Shortage" };
  });
  const cons = ord.map((o) => ({
    id: o.id,
    material: o.material,
    reqQty: o.reqQty,
    issuedQty: o.issuedQty ?? 0,
    consumed: o.consumed,
    returned: o.returned ?? 0,
    wastage: o.wastage ?? 0,
    variance: o.reqQty ? Math.round(((o.consumed - o.reqQty) / o.reqQty) * 1000) / 10 + "%" : "—",
    status: o.status,
  }));
  const n = (s) => ord.filter((o) => o.status === s).length;

  return (
    <TabbedPage title="Production & Maintenance" sub="Production orders, material consumption/wastage and machine maintenance" tabs={[
      {
        id: "orders",
        label: "Production Orders",
        node: (
          <CrudPanel
            coll="prodOrders"
            prefix="WO-"
            itemName="Production order"
            addLabel="Create Production Order"
            filterKey="status"
            defaults={{ status: "Planned", consumed: 0 }}
            noEdit
            noDelete
            fields={[
              F("id", "Order No.", "text", { auto: 1 }),
              F("product", "Product", "select", { options: (d) => (d.finished || []).map((f) => f.name), req: 1 }),
              { ...F("qty", "Planned Output Qty", "number", { req: 1 }), uomOf: (f, d) => { const p = (d.finished || []).find((x) => x.name === f.product || x.code === f.product); return p?.uom || ""; } },
              F("start", "Start Date", "date", { req: 1 }),
              F("end", "End Date", "date", { req: 1 }),
              F("material", "Required Material", "select", { options: (d) => (d.materials || []).map((m) => m.code), req: 1 }),
              { ...F("reqQty", "Required Material Qty", "number", { req: 1 }), ...uomField() },
              F("status", "Status", "select", { options: ["Planned", "In Progress", "Completed", "On Hold"] }),
            ]}
            cols={[F("id", "Order"), F("product", "Product"), F("qty", "Planned Out", "number"), F("actual_output", "Actual Out", "number"), F("material", "Material"), { ...F("reqQty", "Req Qty", "number"), uomFrom: "material" }, { ...F("consumed", "Consumed", "number"), uomFrom: "material" }, { ...F("wastage", "Wastage", "number"), uomFrom: "material" }, F("status", "Status")]}
            validate={(f) => (f.end && f.start && f.end < f.start ? { end: "End must be after start" } : {})}
            onSave={(_, row) => apiPost("/api/production-orders", { ...row, branch_code: ui.plant })}
          />
        ),
      },
      {
        id: "required",
        label: "Required Materials",
        node: <CrudPanel rows={required} itemName="Requirement" filterKey="status" cols={[F("id", "Order"), F("material", "Material"), F("reqQty", "Required", "number"), F("stock", "Available", "number"), F("shortage", "Shortage", "number"), F("status", "Availability")]} />,
      },
      {
        id: "consumption",
        label: "Consumption & Wastage",
        node: (
          <CrudPanel
            rows={cons}
            itemName="Consumption"
            exportable
            cols={[F("id", "Order"), F("material", "Material"), { ...F("reqQty", "Planned", "number"), uomFrom: "material" }, { ...F("issuedQty", "Issued", "number"), uomFrom: "material" }, { ...F("consumed", "Consumed", "number"), uomFrom: "material" }, { ...F("returned", "Returned", "number"), uomFrom: "material" }, { ...F("wastage", "Wastage", "number"), uomFrom: "material" }, F("variance", "Variance"), F("status", "Status")]}
          />
        ),
      },
      {
        id: "maintenance",
        label: "Maintenance Work Orders",
        node: (
          <CrudPanel
            coll="maintenanceOrders"
            prefix="MWO-"
            itemName="Maintenance Order"
            addLabel="Create Maintenance Order"
            filterKey="status"
            noEdit
            noDelete
            fields={[
              F("id", "MWO No.", "text", { auto: 1 }),
              F("machine_code", "Machine", "select", { options: (d) => (d.machines || []).map((m) => m.id), req: 1 }),
              F("maintenance_type", "Type", "select", { options: ["Preventive", "Breakdown", "Calibration"], req: 1 }),
              F("priority", "Priority", "select", { options: ["Low", "Medium", "High", "Critical"], req: 1 }),
              F("scheduled_date", "Scheduled Date", "date", { req: 1 }),
              F("description", "Work Description", "textarea", { req: 1 }),
            ]}
            cols={[F("id", "MWO"), F("machine", "Machine"), F("type", "Type"), F("priority", "Priority"), F("date", "Date"), F("status", "Status")]}
            onSave={(_, row) => apiPost("/api/maintenance-orders", { ...row, branch_code: ui.plant })}
          />
        ),
      },
      {
        id: "machines",
        label: "Machines & Equipment",
        node: (
          <CrudPanel
            coll="machines"
            prefix="MCH-"
            itemName="Machine"
            addLabel="Add Machine"
            noEdit
            noDelete
            fields={[
              F("id", "Machine Code", "text", { auto: 1 }),
              F("name", "Machine Name", "text", { req: 1 }),
              F("location", "Location / Bay", "text"),
              F("criticality", "Criticality", "select", { options: ["Low", "Medium", "High"] }),
              F("status", "Status", "text"),
            ]}
            onSave={(_, row) => apiPost("/api/machines", { ...row, branch_code: ui.plant })}
          />
        ),
      },
      {
        id: "status",
        label: "Production Status",
        node: <Cards items={[["Planned", n("Planned"), "#f59a1f"], ["In Progress", n("In Progress"), "#3b8bff"], ["Completed", n("Completed"), "#22c55e"], ["On Hold", n("On Hold"), "#ff5a5a"]]} />,
      },
    ]} />
  );
}
