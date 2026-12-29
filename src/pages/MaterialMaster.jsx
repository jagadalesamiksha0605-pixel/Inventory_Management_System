import TabbedPage from "../components/TabbedPage";
import CrudPanel from "../components/CrudPanel";
import { useStore } from "../data/store";
import { apiDelete, apiPost, apiPut } from "../data/api";
import { F, CATS, UNITS, fmt } from "../data/inventoryData";

const fields = [
  F("code", "Material Code (SKU)", "text", { req: 1 }),
  F("name", "Material Name", "text", { req: 1 }),
  F("category", "Category", "select", { options: (d) => (d.categories?.length ? d.categories.map((c) => c.name) : CATS), req: 1 }),
  F("subcategory", "Subcategory", "text"),
  F("unit", "Unit", "select", { options: UNITS, req: 1 }),
  F("hsn_code", "HSN Code", "text"),
  F("min", "Minimum Stock Level", "number", { req: 1 }),
  F("max", "Maximum Stock Level", "number", { req: 1 }),
  F("reorder_point", "Reorder Level", "number"),
  F("safety_stock", "Safety Stock", "number"),
  F("stock", "Opening Stock (new only)", "number"),
  { ...F("rate", "Standard / Fallback Rate (₹)", "number"), hint: (f) => `Per ${f.unit || "unit"} — fallback only; supplier prices live in Quotations` },
  F("preferred_supplier", "Preferred Supplier", "select", { options: (d) => (d.suppliers || []).map((s) => s.name) }),
  F("status", "Status", "select", { options: ["Active", "Inactive"] }),
  F("description", "Description", "textarea"),
];

const cols = [
  F("code", "SKU"),
  F("name", "Material Name"),
  F("category", "Category"),
  F("unit", "Unit"),
  F("min", "Min", "number"),
  F("max", "Max", "number"),
  { key: "stock", label: "Usable", render: (r) => <span style={{ color: r.stock < r.min ? "#ff6a5c" : undefined }}>{fmt(r.stock)}</span> },
  F("reserved_stock", "Reserved", "number"),
  F("qc_hold_stock", "QC Hold", "number"),
  F("status", "Status"),
];

const catFields = [
  F("code", "Category Code", "text", { auto: 1 }),
  F("name", "Category Name", "text", { req: 1 }),
  F("category_type", "Classification", "select", { options: ["Raw Material", "Spare Part", "Finished Good", "Consumable", "Other"], req: 1 }),
  F("description", "Description", "textarea"),
];

export default function MaterialMaster() {
  const { ui } = useStore();
  return (
    <TabbedPage title="Material Master & Categories" sub="Manage SKUs, stock thresholds, suppliers and inventory categories" tabs={[
      {
        id: "list",
        label: "Materials & Products",
        node: (
          <CrudPanel
            coll="materials"
            idKey="code"
            itemName="Material"
            addLabel="Add Material"
            filterKey="category"
            defaults={{ status: "Active", safety_stock: 0, stock: 0 }}
            fields={fields}
            cols={cols}
            noDelete
            exportable
            validate={(f) => (Number(f.max) < Number(f.min) ? { max: "Must be ≥ minimum" } : {})}
            onSave={(mode, row) =>
              mode === "add"
                ? apiPost(`/api/materials?branch=${encodeURIComponent(ui.plant || "")}`, row)
                : apiPut(`/api/materials/${encodeURIComponent(row.code)}`, row)
            }
          />
        ),
      },
      {
        id: "categories",
        label: "Category Management",
        node: (
          <CrudPanel
            coll="categories"
            idKey="code"
            prefix="CAT-"
            itemName="Category"
            addLabel="Add Category"
            defaults={{ category_type: "Raw Material", is_active: true }}
            fields={catFields}
            cols={[F("code", "Code"), F("name", "Category"), F("category_type", "Type"), F("material_count", "Materials", "number")]}
            onSave={(mode, row) =>
              mode === "add" ? apiPost("/api/categories", row) : apiPut(`/api/categories/${encodeURIComponent(row.code)}`, row)
            }
            onDelete={(row) => apiDelete(`/api/categories/${encodeURIComponent(row.code)}`)}
          />
        ),
      },
    ]} />
  );
}
