import { useEffect, useState } from "react";
import TabbedPage from "../components/TabbedPage";
import CrudPanel from "../components/CrudPanel";
import { useStore } from "../data/store";
import { apiGet, apiPost, apiPut } from "../data/api";
import { F, inr } from "../data/inventoryData";
import { statusTip } from "../components/statusTips";

function Settings() {
  const { ui, runApi, notify } = useStore();
  const [f, setF] = useState(ui.settings);
  const save = async () => {
    if (!f.company.trim()) return notify("Company name is required", "error");
    if (isNaN(f.lowStockPct) || Number(f.lowStockPct) < 0) return notify("Low stock threshold must be ≥ 0", "error");
    await runApi(() => apiPut("/api/admin/settings", { ...f, lowStockPct: Number(f.lowStockPct) }), "Settings saved to database");
  };
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  return (
    <div className="panel set">
      <div className="fgrid">
        <label><span>Company name</span><input className="inp" value={f.company} onChange={set("company")} /></label>
        <label><span>Currency</span><select className="inp" value={f.currency} onChange={set("currency")}>{["INR (₹)", "USD ($)", "EUR (€)"].map((o) => <option key={o}>{o}</option>)}</select></label>
        <label><span>Low stock threshold (% of minimum)</span><input className="inp" type="number" min="0" value={f.lowStockPct} onChange={set("lowStockPct")} /></label>
        <label><span>Date format</span><select className="inp" value={f.dateFormat} onChange={set("dateFormat")}>{["DD MMM YYYY", "MM/DD/YYYY", "YYYY-MM-DD"].map((o) => <option key={o}>{o}</option>)}</select></label>
      </div>
      <div className="set-b">
        <button className="btn primary" onClick={save}>Save</button>
        <button className="btn" onClick={() => setF(ui.settings)}>Cancel</button>
      </div>
    </div>
  );
}

export default function Administration() {
  return (
    <TabbedPage title="Administration" sub="Users, roles, branches/plants and system settings" tabs={[
      {
        id: "users",
        label: "User Management",
        node: (
          <CrudPanel
            coll="users"
            prefix="USR-"
            itemName="User"
            addLabel="Add User"
            filterKey="role"
            defaults={{ status: "Active" }}
            noDelete
            fields={[
              F("id", "User ID", "text", { auto: 1 }),
              F("name", "Name", "text", { req: 1 }),
              F("email", "Email", "email", { req: 1 }),
              F("role", "Role", "select", { options: (d) => (d.roles || []).map((r) => r.name), req: 1 }),
              F("plant", "Branch / Plant", "select", { options: (d) => (d.plants || []).map((p) => p.name), req: 1 }),
              F("status", "Status", "select", { options: ["Active", "Inactive"] }),
            ]}
            validate={(f) => (f.email && !/^\S+@\S+\.\S+$/.test(f.email) ? { email: "Invalid email" } : {})}
            onSave={(mode, row) =>
              mode === "add" ? apiPost("/api/admin/users", row) : apiPut(`/api/admin/users/${encodeURIComponent(row.id)}`, row)
            }
          />
        ),
      },
      {
        id: "roles",
        label: "Role Management",
        node: (
          <CrudPanel
            coll="roles"
            prefix="ROLE-"
            itemName="Role"
            addLabel="Add Role"
            noEdit
            noDelete
            fields={[
              F("id", "Role ID", "text", { auto: 1 }),
              F("name", "Role Name", "text", { req: 1 }),
              F("permissions", "Permissions", "text"),
              F("description", "Description", "textarea"),
            ]}
            onSave={(_, row) => apiPost("/api/admin/roles", row)}
          />
        ),
      },
      {
        id: "plants",
        label: "Branch & Plant Management",
        node: (
          <CrudPanel
            coll="plants"
            prefix="PLT-"
            itemName="Branch"
            addLabel="Add Branch / Plant"
            defaults={{ status: "Active" }}
            noDelete
            fields={[
              F("id", "Branch ID", "text", { auto: 1 }),
              F("name", "Branch / Plant Name", "text", { req: 1 }),
              F("location", "City / Location", "text", { req: 1 }),
              F("address", "Address", "text"),
              F("manager", "Branch Manager", "text"),
              F("status", "Status", "select", { options: ["Active", "Inactive"] }),
            ]}
            cols={[F("id", "Branch ID"), F("name", "Branch Name"), F("location", "City"), F("manager", "Manager"), F("status", "Status")]}
            onSave={(mode, row) =>
              mode === "add"
                ? apiPost("/api/branches", { branch_code: row.id, name: row.name, location: row.location, address: row.address, manager_name: row.manager, status: row.status })
                : apiPut(`/api/branches/${encodeURIComponent(row.id)}`, { branch_code: row.id, name: row.name, location: row.location, address: row.address, manager_name: row.manager, status: row.status })
            }
          />
        ),
      },
      { id: "podelegation", label: "PO Delegation", node: <PoDelegation /> },
      { id: "settings", label: "System Settings", node: <Settings /> },
    ]} />
  );
}

function PoDelegation() {
  const { data, refresh, notify } = useStore();
  const [me, setMe] = useState(null);
  const [form, setForm] = useState({ delegate_email: "", valid_from: "", valid_to: "" });
  const [busy, setBusy] = useState(false);
  useEffect(() => { apiGet("/api/auth/me").then(setMe).catch(() => {}); }, []);
  const canManage = me && (me.role === "Plant Manager" || (me.permissions || []).includes("*"));
  const rows = data.poDelegations || [];
  const activeUsers = (data.users || []).filter((u) => u.status === "Active" && u.role !== "Plant Manager");

  const save = async () => {
    if (!form.delegate_email || !form.valid_from || !form.valid_to) return notify("Select delegate and validity dates", "error");
    setBusy(true);
    try {
      await apiPost("/api/admin/po-delegation", form);
      setForm({ delegate_email: "", valid_from: "", valid_to: "" });
      await refresh();
      notify("Delegation saved", "success");
    } catch (e) { notify(e.message || "Failed", "error"); }
    setBusy(false);
  };
  const revoke = async () => {
    if (!window.confirm("Revoke all active Direct PO delegations?")) return;
    try { await apiPost("/api/admin/po-delegation/revoke", {}); await refresh(); notify("Delegation revoked", "success"); }
    catch (e) { notify(e.message || "Failed", "error"); }
  };

  return (
    <>
      {!canManage ? (
        <div className="panel" style={{ padding: 14, color: "#9fb2d3", fontSize: 12 }}>Only the Plant Manager can manage Direct PO delegation.</div>
      ) : (
        <div className="panel" style={{ padding: "14px 16px", marginBottom: 10 }}>
          <h3 style={{ margin: "0 0 4px", fontSize: 13 }}>Direct PO Delegated Authorization</h3>
          <p style={{ margin: "0 0 10px", fontSize: 11, color: "#9fb2d3" }}>Designate one employee who may generate Direct POs (without a PR) in your absence. Only one active delegation at a time.</p>
          <div className="fgrid" style={{ gridTemplateColumns: "2fr 1fr 1fr auto" }}>
            <label><span>Delegate (active employee) *</span>
              <select className="inp" value={form.delegate_email} onChange={(e) => setForm({ ...form, delegate_email: e.target.value })}>
                <option value="">Select…</option>
                {activeUsers.map((u) => <option key={u.id} value={u.email}>{u.name} — {u.role}</option>)}
              </select>
            </label>
            <label><span>Valid From *</span><input className="inp" type="date" value={form.valid_from} onChange={(e) => setForm({ ...form, valid_from: e.target.value })} /></label>
            <label><span>Valid To *</span><input className="inp" type="date" value={form.valid_to} onChange={(e) => setForm({ ...form, valid_to: e.target.value })} /></label>
            <button className="btn primary" style={{ alignSelf: "end" }} disabled={busy} onClick={save}>Assign</button>
          </div>
          {rows.some((r) => r.active) && (
            <button className="btn" style={{ marginTop: 10 }} onClick={revoke}>Revoke Active Delegation</button>
          )}
        </div>
      )}
      <div className="panel" style={{ padding: "12px 14px" }}>
        <h3 style={{ margin: "0 0 8px", fontSize: 13 }}>Delegation History</h3>
        <div className="tw"><table className="dt">
          <thead><tr><th>Manager</th><th>Delegate</th><th>Valid From</th><th>Valid To</th><th>Status</th></tr></thead>
          <tbody>
            {rows.length === 0 && <tr><td className="empty" colSpan={5}>No delegations</td></tr>}
            {rows.map((r) => (
              <tr key={r.id}>
                <td>{r.manager}</td><td>{r.delegate}</td><td>{r.valid_from}</td><td>{r.valid_to}</td>
                <td><span className={`pill ${r.active ? "g" : "r"}`} data-tip={statusTip(r.active ? "Active" : "Revoked/Expired")}>{r.active ? "Active" : "Revoked/Expired"}</span></td>
              </tr>
            ))}
          </tbody>
        </table></div>
      </div>
    </>
  );
}
