import TabbedPage from "../components/TabbedPage";
import CrudPanel from "../components/CrudPanel";
import { useStore } from "../data/store";
import { F, inr } from "../data/inventoryData";
import { stockStatus } from "../data/analytics";

export default function Reports() {
  const { data } = useStore();
  const mats = data.materials || [];
  const name = (c) => mats.find((m) => m.code === c)?.name ?? c;
  const inv = mats.map((m) => ({ ...m, status: stockStatus(m) }));
  const movement = (data.ledger || []).map((l) => ({
    key: l.id,
    date: l.date,
    type: l.txn_type,
    ref: l.ref,
    material: l.material,
    qty: l.qty_delta,
    branch: l.branch,
  }));
  const cons = Object.values(
    (data.issues || []).reduce((m, i) => {
      const x = m[i.material] || (m[i.material] = { key: i.material, material: i.material, name: name(i.material), qty: 0, issues: 0 });
      x.qty += Number(i.qty);
      x.issues++;
      return m;
    }, {})
  );
  const po = (data.pos || []).map((p) => ({ ...p, total: p.total ?? p.qty * p.rate }));
  const val = mats.map((m) => ({ code: m.code, name: m.name, category: m.category, stock: m.stock, rate: m.rate, unit: m.unit, value: Math.round(m.stock * m.rate) }));
  const total = val.reduce((a, r) => a + r.value, 0);
  const wastage = data.reportsSummary?.wastage || [];
  const ageing = data.reportsSummary?.ageing || [];
  const branchComp = data.reportsSummary?.branchComparison || [];
  const adjustments = (data.ledger || []).filter((l) => l.txn_type === "AUDIT_ADJUSTMENT" || l.txn_type === "REVERSAL");

  return (
    <TabbedPage title="Reports & Analytics" sub="Stock valuation, ledger movement, wastage, ageing, supplier & branch reports" tabs={[
      {
        id: "inventory",
        label: "Inventory Reports",
        node: <CrudPanel idKey="code" rows={inv} itemName="Material" filterKey="category" exportable exportName="inventory-report"
          cols={[F("code", "Code"), F("name", "Material"), F("category", "Category"), F("unit", "Unit"), F("stock", "Usable", "number"), F("reserved_stock", "Reserved", "number"), F("min", "Min", "number"), F("status", "Status")]} />,
      },
      {
        id: "valuation",
        label: "Stock Valuation",
        node: <CrudPanel idKey="code" rows={val} itemName="Material" filterKey="category" exportable exportName="stock-valuation"
          summary={`Total ${inr(total)}`} cols={[F("code", "Code"), F("name", "Material"), F("category", "Category"), F("stock", "Stock", "number"), { key: "rate", label: "Rate", render: (r) => `${Number(r.rate ?? 0).toLocaleString("en-IN")}/${r.unit || "unit"}` }, F("value", "Value (₹)", "number")]} />,
      },
      {
        id: "movement",
        label: "Stock Movement & Adjustments",
        node: <CrudPanel idKey="key" rows={movement} itemName="Movement" filterKey="type" exportable exportName="stock-movement"
          cols={[F("date", "Date"), F("branch", "Branch"), F("type", "Type"), F("ref", "Reference"), F("material", "Material"), { ...F("qty", "Qty Delta", "number"), uomFrom: "material" }]} />,
      },
      {
        id: "consumption",
        label: "Consumption & Wastage",
        node: <CrudPanel idKey="id" rows={wastage.length ? wastage : cons} itemName="Wastage" exportable exportName="wastage-report"
          cols={wastage.length ? [F("id", "Order"), F("material", "Material"), { ...F("planned", "Planned", "number"), uomFrom: "material" }, { ...F("issued", "Issued", "number"), uomFrom: "material" }, { ...F("consumed", "Consumed", "number"), uomFrom: "material" }, { ...F("returned", "Returned", "number"), uomFrom: "material" }, { ...F("wastage", "Wastage", "number"), uomFrom: "material" }, F("status", "Status")] : [F("material", "Code"), F("name", "Material"), F("qty", "Total Consumed", "number"), F("issues", "Issues", "number")]} />,
      },
      {
        id: "procurement",
        label: "Procurement & Suppliers",
        node: <CrudPanel idKey="id" rows={po} itemName="Purchase order" filterKey="status" exportable exportName="procurement-report"
          summary={`Total ${inr(po.reduce((a, r) => a + r.total, 0))}`} cols={[F("id", "PO No."), F("supplier", "Supplier"), F("material", "Material"), { ...F("qty", "Ordered", "number"), uomFrom: "material" }, { ...F("received_qty", "Received", "number"), uomFrom: "material" }, F("total", "Total (₹)", "number"), F("due", "Due"), F("status", "Status")]} />,
      },
      {
        id: "ageing",
        label: "Ageing & Slow-Moving",
        node: <CrudPanel idKey="code" rows={ageing} itemName="Ageing" filterKey="status" exportable exportName="inventory-ageing"
          cols={[F("code", "Code"), F("name", "Material"), F("category", "Category"), F("stock", "Stock", "number"), F("value", "Value (₹)", "number"), F("idle_days", "Idle Days"), F("status", "Classification")]} />,
      },
      {
        id: "branches",
        label: "Branch Demand Comparison",
        node: <CrudPanel idKey="key" rows={branchComp} itemName="Branch Comparison" filterKey="branch" exportable exportName="branch-demand-comparison"
          cols={[F("branch", "Branch"), F("code", "SKU"), F("name", "Material"), F("stock", "Available Stock", "number"), F("demand", "Valid Billing Demand", "number")]} />,
      },
      {
        id: "adjustments",
        label: "Adjustments & Reversals",
        node: <CrudPanel idKey="id" rows={adjustments} itemName="Adjustment" filterKey="txn_type" exportable exportName="stock-adjustments"
          cols={[F("id", "Txn No."), F("date", "Date"), F("material", "Material"), F("txn_type", "Type"), F("qty_delta", "Qty Delta", "number"), F("ref", "Ref"), F("remarks", "Remarks")]} />,
      },
    ]} />
  );
}
