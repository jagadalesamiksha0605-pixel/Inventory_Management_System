import { Check, ArrowRightCircle } from "lucide-react";
import TabbedPage from "../components/TabbedPage";
import CrudPanel from "../components/CrudPanel";
import { useStore } from "../data/store";
import { apiPost } from "../data/api";
import { F, DEPTS, uomField, uomMap, uomOfCode } from "../data/inventoryData";
import { today } from "../data/analytics";

export default function MaterialIssue() {
  const { data, ui } = useStore();
  const group = (keyFn, mk) =>
    Object.values(
      (data.issues || []).reduce((m, i) => {
        const k = keyFn(i);
        const x = m[k] || (m[k] = { key: k, ...mk(i), qty: 0, count: 0 });
        x.qty += Number(i.qty);
        x.count++;
        return m;
      }, {})
    );
  const byMat = group((i) => i.material, (i) => ({ material: i.material, name: data.materials.find((m) => m.code === i.material)?.name }));
  const byDept = group((i) => i.dept + "|" + i.ref, (i) => ({ dept: i.dept, ref: i.ref }));

  const reqActions = [
    {
      label: "Approve Request",
      icon: Check,
      when: (r) => r.status === "Requested",
      run: (r) => apiPost(`/api/issue-requests/${encodeURIComponent(r.id)}/approve`, {}),
      msg: (r) => `${r.id} approved`,
    },
    {
      label: "Issue Approved Material",
      icon: ArrowRightCircle,
      when: (r) => r.status === "Approved",
      run: (r) => apiPost("/api/issues", {
        request_no: r.id,
        material: r.material,
        qty: r.qty - (r.issued_qty || 0),
        dept: r.dept,
        ref: r.ref,
        date: today(),
        issuedBy: "Dev Patel",
        branch_code: ui.plant,
      }),
      msg: (r) => `Issued material for ${r.id}`,
    },
  ];

  return (
    <TabbedPage title="Material Issue & Returns" sub="Material issue requests, ledger-backed issues and post-issue returns" tabs={[
      {
        id: "history",
        label: "Issue Material & History",
        node: (
          <CrudPanel
            coll="issues"
            prefix="ISS-"
            itemName="Material issue"
            addLabel="Issue Material"
            filterKey="dept"
            noEdit
            noDelete
            fields={[
              F("id", "Issue No.", "text", { auto: 1 }),
              F("material", "Material", "select", { options: (d) => (d.materials || []).map((m) => m.code), req: 1 }),
              { ...F("qty", "Issued Quantity", "number", { req: 1 }), ...uomField() },
              F("dept", "Department", "select", { options: DEPTS, req: 1 }),
              F("ref", "Production / Maintenance Order", "text", { req: 1 }),
              F("date", "Issue Date", "date", { req: 1 }),
              F("issuedBy", "Issued By", "text", { req: 1 }),
            ]}
            onSave={(_, row) => apiPost("/api/issues", { ...row, branch_code: ui.plant })}
          />
        ),
      },
      {
        id: "requests",
        label: "Issue Requests",
        node: (
          <CrudPanel
            coll="issueRequests"
            prefix="MIR-"
            itemName="Issue request"
            addLabel="Raise Issue Request"
            filterKey="status"
            noEdit
            noDelete
            rowActions={reqActions}
            fields={[
              F("id", "Request No.", "text", { auto: 1 }),
              F("material", "Material", "select", { options: (d) => (d.materials || []).map((m) => m.code), req: 1 }),
              { ...F("qty", "Requested Qty", "number", { req: 1 }), ...uomField() },
              F("dept", "Department", "select", { options: DEPTS, req: 1 }),
              F("work_order_type", "Order Type", "select", { options: ["PRODUCTION", "MAINTENANCE", "GENERAL"] }),
              F("ref", "Work Order Ref", "text", { req: 1 }),
              F("status", "Status", "text"),
            ]}
            onSave={(_, row) => apiPost("/api/issue-requests", { ...row, branch_code: ui.plant })}
          />
        ),
      },
      {
        id: "returns",
        label: "Material Returns",
        node: (
          <CrudPanel
            coll="returns"
            prefix="RET-"
            itemName="Material return"
            addLabel="Return Material"
            filterKey="status"
            noEdit
            noDelete
            fields={[
              F("id", "Return No.", "text", { auto: 1 }),
              F("original_issue_no", "Original Issue No.", "select", { options: (d) => (d.issues || []).map((i) => i.id), req: 1 }),
              { ...F("qty", "Return Quantity", "number", { req: 1 }), uomOf: (f, d) => { const i = (d.issues || []).find((x) => x.id === f.original_issue_no); return i ? uomOfCode(uomMap(d), i.material) : ""; } },
              F("return_condition", "Condition", "select", { options: ["Unused", "Reusable", "Damaged", "Rejected"], req: 1 }),
              F("reason", "Remarks", "textarea"),
            ]}
            cols={[F("id", "Return No."), F("original_issue", "Original Issue"), F("material", "Material"), { ...F("qty", "Qty", "number"), uomFrom: "material" }, F("condition", "Condition"), F("date", "Date"), F("status", "Status")]}
            onSave={(_, row) => apiPost("/api/returns", row)}
          />
        ),
      },
      { id: "qty", label: "Issued Quantity", node: <CrudPanel idKey="key" rows={byMat} itemName="Material" exportable cols={[F("material", "Code"), F("name", "Material"), { ...F("qty", "Total Issued", "number"), uomFrom: "material" }, F("count", "Issues", "number")]} /> },
      { id: "dept", label: "Department / Work Order", node: <CrudPanel idKey="key" rows={byDept} itemName="Issue group" filterKey="dept" cols={[F("dept", "Department"), F("ref", "Work Order"), F("qty", "Total Issued", "number"), F("count", "Issues", "number")]} /> },
    ]} />
  );
}
