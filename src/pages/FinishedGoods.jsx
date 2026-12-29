import TabbedPage from "../components/TabbedPage";
import CrudPanel from "../components/CrudPanel";
import { useStore } from "../data/store";
import { apiPost } from "../data/api";
import { F, inr } from "../data/inventoryData";
import { today } from "../data/analytics";

const st = (r) => (r.qty <= 0 ? "Out of Stock" : r.qty < r.minQty ? "Low" : "In Stock");

export default function FinishedGoods() {
  const { data } = useStore();
  const rows = (data.finished || []).map((r) => ({ ...r, stockStatus: st(r), value: inr(r.qty * r.price) }));

  return (
    <TabbedPage title="Finished Goods" sub="Finished product stock, production receipts (with QC) and availability" tabs={[
      {
        id: "list",
        label: "Finished Goods List",
        node: (
          <CrudPanel
            rows={data.finished || []}
            idKey="code"
            itemName="Product"
            filterKey="warehouse"
            readOnly
            cols={[F("code", "Code"), F("name", "Product"), F("qty", "Available Qty", "number"), F("uom", "UoM"), F("price", "Unit Price"), F("warehouse", "Warehouse")]}
          />
        ),
      },
      {
        id: "receipt",
        label: "FG Production Receipt (QC)",
        node: (
          <CrudPanel
            rows={[]}
            itemName="FG Receipt"
            addLabel="Record FG Production Receipt"
            readOnly={false}
            noEdit
            noDelete
            defaults={{ receipt_date: today(), rejected_qty: 0 }}
            fields={[
              F("production_order_no", "Production Order", "select", { options: (d) => (d.prodOrders || []).map((p) => p.id), req: 1 }),
              F("produced_qty", "Produced Qty", "number", { req: 1 }),
              F("accepted_qty", "QC Accepted Qty", "number", { req: 1 }),
              F("rejected_qty", "QC Rejected Qty", "number"),
              F("receipt_date", "Receipt Date", "date", { req: 1 }),
            ]}
            validate={(f) => (Number(f.accepted_qty || 0) + Number(f.rejected_qty || 0) !== Number(f.produced_qty || 0) ? { accepted_qty: "Accepted + Rejected must equal Produced" } : {})}
            onSave={(_, row) => apiPost("/api/finished-goods/receipts", row)}
          />
        ),
      },
      {
        id: "qty",
        label: "Available Quantity",
        node: <CrudPanel idKey="code" rows={rows} itemName="Product" exportable cols={[F("code", "Code"), F("name", "Product"), F("qty", "Available", "number"), F("uom", "UoM"), F("value", "Stock Value")]} />,
      },
      {
        id: "status",
        label: "Stock Status",
        node: <CrudPanel idKey="code" rows={rows} itemName="Product" filterKey="stockStatus" cols={[F("code", "Code"), F("name", "Product"), F("qty", "Qty", "number"), F("minQty", "Min Qty", "number"), F("stockStatus", "Stock Status")]} />,
      },
    ]} />
  );
}
