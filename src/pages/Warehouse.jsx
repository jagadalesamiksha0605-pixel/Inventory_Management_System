import { Check } from "lucide-react";
import TabbedPage from "../components/TabbedPage";
import CrudPanel from "../components/CrudPanel";
import { useStore } from "../data/store";
import { apiPost } from "../data/api";
import { F, uomField } from "../data/inventoryData";
import { stockStatus } from "../data/analytics";

export default function Warehouse() {
  const { data } = useStore();
  const wh = (d) => (d.warehouses || []).map((w) => w.name);
  const avail = (data.materials || []).map((m) => ({
    code: m.code,
    name: m.name,
    unit: m.unit,
    physical: m.physical_stock ?? m.stock,
    reserved: m.reserved_stock ?? 0,
    stock: m.stock,
    qc_hold: m.qc_hold_stock ?? 0,
    rejected: m.rejected_stock ?? 0,
    min: m.min,
    status: stockStatus(m),
  }));

  return (
    <TabbedPage title="Warehouse & Stock Ledger" sub="Warehouses, storage zones, stock buckets, immutable ledger and branch transfers" tabs={[
      {
        id: "stock",
        label: "Available Stock",
        node: (
          <CrudPanel
            idKey="code"
            rows={avail}
            itemName="Stock"
            filterKey="status"
            exportable
            cols={[
              F("code", "Code"), F("name", "Material"), F("unit", "Unit"),
              F("physical", "Physical Usable", "number"), F("reserved", "Reserved", "number"),
              F("stock", "Unreserved", "number"), F("qc_hold", "QC Hold", "number"),
              F("rejected", "Rejected", "number"), F("min", "Min", "number"), F("status", "Status"),
            ]}
          />
        ),
      },
      {
        id: "whinv",
        label: "Zone & Warehouse Balances",
        node: (
          <CrudPanel
            coll="whstock"
            itemName="Balance"
            filterKey="bucket"
            readOnly
            exportable
            cols={[F("branch", "Branch"), F("warehouse", "Warehouse"), F("zone", "Zone"), F("material", "Material"), F("bucket", "Bucket"), { ...F("qty", "On Hand", "number"), uomFrom: "material" }, { ...F("reserved", "Reserved", "number"), uomFrom: "material" }, { ...F("available", "Available", "number"), uomFrom: "material" }]}
          />
        ),
      },
      {
        id: "ledger",
        label: "Stock Ledger",
        node: (
          <CrudPanel
            coll="ledger"
            itemName="Ledger Transaction"
            filterKey="txn_type"
            readOnly
            exportable
            cols={[F("id", "Txn No."), F("date", "Date"), F("branch", "Branch"), F("warehouse", "Warehouse"), F("material", "Material"), F("txn_type", "Type"), F("bucket", "Bucket"), F("qty_delta", "Qty Delta", "number"), F("ref", "Reference"), F("remarks", "Remarks")]}
          />
        ),
      },
      {
        id: "transfers",
        label: "Inter-Branch Transfers",
        node: (
          <CrudPanel
            coll="transfers"
            prefix="TRF-"
            itemName="Stock transfer"
            addLabel="Request Transfer"
            filterKey="status"
            noEdit
            noDelete
            rowActions={[
              {
                label: "Complete Transfer",
                icon: Check,
                when: (r) => r.status === "Requested" || r.status === "Approved",
                run: (r) => apiPost(`/api/stock/transfers/${encodeURIComponent(r.id)}/complete`, {}),
                msg: (r) => `${r.id} transferred and ledger updated`,
              },
            ]}
            fields={[
              F("id", "Transfer No.", "text", { auto: 1 }),
              F("from_branch", "From Branch", "select", { options: (d) => (d.plants || []).map((p) => p.name), req: 1 }),
              F("to_branch", "To Branch", "select", { options: (d) => (d.plants || []).map((p) => p.name), req: 1 }),
              F("material", "Material", "select", { options: (d) => (d.materials || []).map((m) => m.code), req: 1 }),
              { ...F("qty", "Quantity", "number", { req: 1 }), ...uomField() },
              F("reason", "Reason", "textarea"),
              F("status", "Status", "text"),
            ]}
            cols={[F("id", "Transfer"), F("from_branch", "From"), F("to_branch", "To"), F("material", "Material"), { ...F("qty", "Qty", "number"), uomFrom: "material" }, F("date", "Date"), F("status", "Status")]}
            onSave={(_, row) => apiPost("/api/stock/transfers", row)}
          />
        ),
      },
      {
        id: "list",
        label: "Warehouse List",
        node: (
          <CrudPanel
            coll="warehouses"
            prefix="WH-"
            itemName="Warehouse"
            addLabel="Add Warehouse"
            defaults={{ status: "Active" }}
            filterKey="status"
            noEdit
            noDelete
            fields={[
              F("id", "Warehouse ID", "text", { auto: 1 }),
              F("name", "Name", "text", { req: 1 }),
              F("plant", "Branch / Plant", "select", { options: (d) => (d.plants || []).map((p) => p.name), req: 1 }),
              F("manager", "Manager", "text", { req: 1 }),
              F("capacity", "Capacity", "number", { req: 1 }),
              F("status", "Status", "select", { options: ["Active", "Inactive"] }),
            ]}
            onSave={(_, row) => apiPost("/api/warehouses", row)}
          />
        ),
      },
      {
        id: "loc",
        label: "Storage Locations",
        node: (
          <CrudPanel
            coll="locations"
            prefix="LOC-"
            itemName="Location"
            addLabel="Add Location"
            filterKey="warehouse"
            defaults={{ status: "Available", zone_type: "RAW_MATERIAL" }}
            noEdit
            noDelete
            fields={[
              F("id", "Location ID", "text", { auto: 1 }),
              F("warehouse", "Warehouse", "select", { options: wh, req: 1 }),
              F("zone_type", "Zone Type", "select", { options: ["RAW_MATERIAL", "SPARE_PARTS", "FINISHED_GOODS", "QC_HOLD", "REJECTED", "DISPATCH"] }),
              F("rack", "Rack / Bin", "text", { req: 1 }),
              F("type", "Type", "select", { options: ["Rack", "Bin", "Floor", "Cold Store"] }),
              F("status", "Status", "select", { options: ["Available", "Occupied", "Blocked"] }),
            ]}
            onSave={(_, row) => apiPost("/api/locations", row)}
          />
        ),
      },
    ]} />
  );
}
