const d = (n) => new Date(Date.now() + n * 864e5).toISOString().slice(0, 10);
export const F = (key, label, type = "text", x = {}) => ({ key, label, type, ...x });
export const fmt = (v) => (typeof v === "number" ? v.toLocaleString("en-US") : v);
export const inr = (v) => "₹ " + Number(v || 0).toLocaleString("en-IN");
// UOM helpers: unit always comes from the material's own record; missing UOM -> no suffix (never guessed)
export const uomMap = (data) => { const m = {}; (data?.materials || []).forEach((x) => { if (x.unit) m[x.code] = x.unit; }); return m; };
export const uomOfCode = (map, code) => map?.[code] || "";
export const qtyU = (map, qty, code) => { const u = uomOfCode(map, code); const q = fmt(qty); return u ? `${q} ${u}` : q; };
// Field-def helper: shows the selected material's UOM as a suffix inside quantity inputs. uomOf(form, data).
export const uomField = (key = "material") => ({ uomOf: (f, d) => uomOfCode(uomMap(d), f[key]) });
export const uomFieldFn = (fn) => ({ uomOf: fn });
export const nextId = (rows, key, prefix) => {
  const nums = rows.map((r) => String(r[key]).replace(/\D/g, ""));
  const w = Math.max(2, ...nums.map((n) => n.length));
  return prefix + String(Math.max(0, ...nums.map(Number)) + 1).padStart(w, "0");
};
export const CATS = ["Raw Material", "Spare Part", "Finished Good", "Consumable"];
export const UNITS = ["KG", "NOS", "LTR", "MTR"];
export const DEPTS = ["Production", "Maintenance", "Quality", "Stores"];
export const DEFAULT_SETTINGS = { company: "Apex Industrial Works", currency: "INR (₹)", lowStockPct: 100, dateFormat: "DD MMM YYYY" };
const P1 = "Manufacturing Plant 01";

export const SEED = {
  plants: [
    { id: "PLT-01", name: P1, location: "Vadodara", status: "Active" },
    { id: "PLT-02", name: "Manufacturing Plant 02", location: "Indore", status: "Active" },
    { id: "PLT-03", name: "Manufacturing Plant 03", location: "Nashik", status: "Active" },
  ],
  materials: [
    { code: "RM-001", name: "Stainless Steel Sheets", category: "Raw Material", unit: "KG", min: 20000, max: 150000, stock: 125000, rate: 200, description: "ASTM 304 stainless steel sheets, 2 mm" },
    { code: "RM-002", name: "Aluminium Ingots", category: "Raw Material", unit: "KG", min: 10000, max: 60000, stock: 48000, rate: 300, description: "Primary aluminium ingots, 99.7% purity" },
    { code: "RM-003", name: "Industrial Lubricants", category: "Raw Material", unit: "LTR", min: 100, max: 1500, stock: 80, rate: 420, description: "Hydraulic and gear oils, ISO VG 68" },
    { code: "RM-004", name: "Copper Rods", category: "Raw Material", unit: "KG", min: 500, max: 5000, stock: 300, rate: 750, description: "Electrolytic copper rods, 8 mm" },
    { code: "RM-005", name: "Mild Steel Plates", category: "Raw Material", unit: "KG", min: 8000, max: 45000, stock: 22000, rate: 58, description: "IS 2062 mild steel plates, 6 mm" },
    { code: "SP-101", name: "Industrial Bearing", category: "Spare Part", unit: "NOS", min: 200, max: 2000, stock: 1150, rate: 419, description: "Deep groove ball bearing" },
    { code: "SP-102", name: "Gear Box (SP-102)", category: "Spare Part", unit: "NOS", min: 100, max: 600, stock: 420, rate: 13500, description: "Helical gear box" },
    { code: "SP-103", name: "Hydraulic Seal", category: "Spare Part", unit: "NOS", min: 60, max: 500, stock: 40, rate: 350, description: "Hydraulic cylinder seal kit" },
    { code: "FG-001", name: "Finished Product-A", category: "Finished Good", unit: "NOS", min: 500, max: 5000, stock: 3200, rate: 1453, description: "Assembled unit A" },
  ],
  suppliers: [
    { id: "SUP-001", name: "Northstar Metals Supply", contact: "Ravi Desai", phone: "9822001100", city: "Vadodara", status: "Active" },
    { id: "SUP-002", name: "Meridian Alloy Supply", contact: "Neel Shah", phone: "9820022200", city: "Nashik", status: "Active" },
    { id: "SUP-003", name: "Precision Motion Supply", contact: "Amit Verma", phone: "9890033300", city: "Vadodara", status: "Active" },
  ],
  prs: [
    { id: "PR-1001", material: "RM-001", qty: 20000, dept: "Production", required: d(7), status: "Pending" },
    { id: "PR-1002", material: "SP-103", qty: 100, dept: "Maintenance", required: d(5), status: "Pending" },
    { id: "PR-1003", material: "RM-004", qty: 1000, dept: "Production", required: d(10), status: "Approved" },
  ],
  pos: [
    { id: "PO-4586", supplier: "Precision Motion Supply", material: "SP-101", qty: 500, rate: 420, due: d(-9), status: "Closed" },
    { id: "PO-4587", supplier: "Northstar Metals Supply", material: "RM-001", qty: 25000, rate: 200, due: d(-2), status: "Open" },
    { id: "PO-4588", supplier: "Meridian Alloy Supply", material: "RM-002", qty: 10000, rate: 300, due: d(6), status: "Open" },
  ],
  grns: [
    { id: "GRN-2001", po: "PO-4586", supplier: "Precision Motion Supply", material: "SP-101", received: 500, challan: "CH-8841", vehicle: "MH12AB4501", date: d(-8), status: "Accepted" },
    { id: "GRN-2002", po: "PO-4588", supplier: "Meridian Alloy Supply", material: "RM-002", received: 4000, challan: "CH-9012", vehicle: "MH14CD7788", date: d(-1), status: "Pending QC" },
    { id: "GRN-2003", po: "PO-4587", supplier: "Northstar Metals Supply", material: "RM-001", received: 10000, challan: "CH-7733", vehicle: "MH12EF1020", date: d(0), status: "Pending QC" },
  ],
  inspections: [
    { id: "QC-3001", grn: "GRN-2001", material: "SP-101", qty: 480, inspector: "P. More", status: "Approved", remarks: "All within tolerance" },
    { id: "QC-3002", grn: "GRN-2002", material: "RM-002", qty: 4000, inspector: "Unassigned", status: "Pending", remarks: "" },
    { id: "QC-3003", grn: "GRN-2003", material: "RM-001", qty: 10000, inspector: "P. More", status: "Pending", remarks: "" },
    { id: "QC-3004", grn: "GRN-2001", material: "SP-101", qty: 20, inspector: "R. Jadhav", status: "Rejected", remarks: "Surface defects" },
  ],
  warehouses: [
    { id: "WH-01", name: "Main Raw Material Store", plant: P1, manager: "Ravi Desai", capacity: 200000, status: "Active" },
    { id: "WH-02", name: "Spare Parts Store", plant: P1, manager: "Neel Shah", capacity: 5000, status: "Active" },
    { id: "WH-03", name: "Finished Goods Yard", plant: P1, manager: "Amit Verma", capacity: 8000, status: "Active" },
  ],
  locations: [
    { id: "LOC-001", warehouse: "Main Raw Material Store", rack: "A-01", type: "Rack", status: "Occupied" },
    { id: "LOC-002", warehouse: "Main Raw Material Store", rack: "A-02", type: "Floor", status: "Available" },
    { id: "LOC-003", warehouse: "Spare Parts Store", rack: "B-04", type: "Bin", status: "Occupied" },
    { id: "LOC-004", warehouse: "Finished Goods Yard", rack: "C-01", type: "Floor", status: "Occupied" },
  ],
  whstock: [
    { id: "WS-001", warehouse: "Main Raw Material Store", material: "RM-001", qty: 125000 },
    { id: "WS-002", warehouse: "Main Raw Material Store", material: "RM-002", qty: 48000 },
    { id: "WS-003", warehouse: "Spare Parts Store", material: "SP-102", qty: 420 },
    { id: "WS-004", warehouse: "Spare Parts Store", material: "SP-101", qty: 1150 },
    { id: "WS-005", warehouse: "Finished Goods Yard", material: "FG-001", qty: 3200 },
  ],
  issues: [
    { id: "ISS-5001", material: "RM-001", qty: 5000, dept: "Production", ref: "WO-784", date: d(-6), issuedBy: "Dev Patel" },
    { id: "ISS-5002", material: "RM-002", qty: 1050, dept: "Production", ref: "WO-785", date: d(-3), issuedBy: "Dev Patel" },
    { id: "ISS-5003", material: "SP-102", qty: 10, dept: "Maintenance", ref: "Line 2 repair", date: d(-2), issuedBy: "Dev Patel" },
  ],
  finished: [
    { code: "FG-001", name: "Finished Product-A", uom: "NOS", qty: 3200, minQty: 500, price: 1453, warehouse: "Finished Goods Yard" },
    { code: "FG-002", name: "Finished Product-B", uom: "NOS", qty: 380, minQty: 400, price: 2210, warehouse: "Finished Goods Yard" },
    { code: "FG-003", name: "Finished Product-C", uom: "NOS", qty: 0, minQty: 100, price: 3150, warehouse: "Finished Goods Yard" },
  ],
  prodOrders: [
    { id: "WO-784", product: "Finished Product-A", qty: 920, start: d(-9), end: d(-3), material: "RM-001", reqQty: 5000, consumed: 4850, status: "Completed" },
    { id: "WO-785", product: "Finished Product-B", qty: 500, start: d(-4), end: d(3), material: "RM-002", reqQty: 1000, consumed: 1050, status: "In Progress" },
    { id: "WO-786", product: "Finished Product-A", qty: 800, start: d(2), end: d(9), material: "RM-001", reqQty: 8000, consumed: 0, status: "Planned" },
    { id: "WO-787", product: "Finished Product-C", qty: 300, start: d(4), end: d(11), material: "RM-004", reqQty: 600, consumed: 0, status: "Planned" },
  ],
  dispatches: [
    { id: "DSP-7001", customer: "Northstar Engineering Works", product: "Finished Product-A", qty: 300, vehicle: "MH12GH2201", date: d(-5), status: "Delivered" },
    { id: "DSP-7002", customer: "Meridian Mobility Works", product: "Finished Product-B", qty: 120, vehicle: "MH14JK9087", date: d(-1), status: "In Transit" },
    { id: "DSP-7003", customer: "Summit Industrial Systems", product: "Finished Product-A", qty: 200, vehicle: "MH12LM5543", date: d(0), status: "Planned" },
  ],
  audits: [
    { id: "AUD-001", name: "Q4 Raw Material Audit", warehouse: "Main Raw Material Store", date: d(-20), status: "Completed" },
    { id: "AUD-002", name: "Spare Parts Cycle Count", warehouse: "Spare Parts Store", date: d(-1), status: "In Progress" },
  ],
  auditLines: [
    { id: "AL-001", audit: "AUD-002", material: "SP-102", physical: 415 },
    { id: "AL-002", audit: "AUD-002", material: "SP-101", physical: 1150 },
    { id: "AL-003", audit: "AUD-002", material: "SP-103", physical: 38 },
  ],
  users: [
    { id: "USR-001", name: "Samiksha Jagdale", email: "samiksha.jagdale@inventory.example", role: "Plant Manager", plant: P1, status: "Active" },
    { id: "USR-002", name: "Dev Patel", email: "dev.patel@inventory.example", role: "Store Keeper", plant: P1, status: "Active" },
    { id: "USR-003", name: "Mira Nair", email: "mira.nair@inventory.example", role: "QC Inspector", plant: P1, status: "Active" },
  ],
  roles: [
    { id: "ROLE-01", name: "Plant Manager", permissions: "All modules, approvals, reports", description: "Full plant access" },
    { id: "ROLE-02", name: "Store Keeper", permissions: "Inward, GRN, Material Issue, Warehouse", description: "Store operations" },
    { id: "ROLE-03", name: "QC Inspector", permissions: "Quality Control", description: "Inspection and approval" },
  ],
};

export const ALERTS = [
  { c: "#ef4444", i: "AlertTriangle", t: "Stainless Steel Sheets (RM-001) below reorder level (1,200 KG remaining)", time: "10 min ago", to: "/materials?open=RM-001" },
  { c: "#f59a1f", i: "Clock", t: "PO #PO-4587 is overdue by 2 days", time: "35 min ago", to: "/procurement?tab=po&open=PO-4587" },
  { c: "#3b8bff", i: "Info", t: "3 GRNs are pending for quality inspection", time: "1 hr ago", to: "/quality?tab=pending" },
  { c: "#22c55e", i: "CheckCircle2", t: "Production Order #WO-784 completed (920 NOS)", time: "2 hr ago", to: "/production?tab=orders&open=WO-784" },
  { c: "#ef4444", i: "AlertTriangle", t: "Hydraulic Seal (SP-103) is below minimum stock", time: "3 hr ago", to: "/materials?open=SP-103" },
  { c: "#ef4444", i: "AlertTriangle", t: "Copper Rods (RM-004) is below minimum stock", time: "5 hr ago", to: "/materials?open=RM-004" },
  { c: "#3b8bff", i: "Info", t: "Audit AUD-002 is in progress at Spare Parts Store", time: "Yesterday", to: "/audit?tab=new&open=AUD-002" },
  { c: "#f59a1f", i: "Clock", t: "Dispatch DSP-7003 is planned for today", time: "Yesterday", to: "/dispatch?tab=orders&open=DSP-7003" },
];

const S = (coll, to, id, text) => ({ coll, to, id, text });
export const SEARCH = [
  { label: "Material", ...S("materials", "/materials?tab=list", "code", (r) => `${r.code} ${r.name}`) },
  { label: "PR", ...S("prs", "/procurement?tab=pr", "id", (r) => `${r.id} ${r.material} ${r.dept}`) },
  { label: "PO", ...S("pos", "/procurement?tab=po", "id", (r) => `${r.id} ${r.supplier} ${r.material}`) },
  { label: "Supplier", ...S("suppliers", "/procurement?tab=sup", "id", (r) => `${r.id} ${r.name}`) },
  { label: "GRN", ...S("grns", "/inward?tab=entries", "id", (r) => `${r.id} ${r.supplier} ${r.material}`) },
  { label: "Inspection", ...S("inspections", "/quality?tab=details", "id", (r) => `${r.id} ${r.grn} ${r.material}`) },
  { label: "Warehouse", ...S("warehouses", "/warehouse?tab=list", "id", (r) => `${r.id} ${r.name}`) },
  { label: "Issue", ...S("issues", "/issue?tab=history", "id", (r) => `${r.id} ${r.material} ${r.ref}`) },
  { label: "Production", ...S("prodOrders", "/production?tab=orders", "id", (r) => `${r.id} ${r.product}`) },
  { label: "Finished Good", ...S("finished", "/finished-goods?tab=list", "code", (r) => `${r.code} ${r.name}`) },
  { label: "Dispatch", ...S("dispatches", "/dispatch?tab=orders", "id", (r) => `${r.id} ${r.customer}`) },
  { label: "Audit", ...S("audits", "/audit?tab=new", "id", (r) => `${r.id} ${r.name}`) },
  { label: "User", ...S("users", "/admin?tab=users", "id", (r) => `${r.id} ${r.name}`) },
];
