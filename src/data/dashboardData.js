export const menu = [
  ["Home", "Dashboard"], ["Layers", "Material Master"], ["ShoppingCart", "Procurement", true],
  ["Truck", "Inward & GRN", true], ["ShieldCheck", "Quality Control"], ["Warehouse", "Warehouse"],
  ["ArrowLeftRight", "Material Issue", true], ["Factory", "Production"], ["Package", "Finished Goods"],
  ["Truck", "Dispatch"], ["ClipboardCheck", "Stock Audit"], ["BarChart3", "Reports & Analytics"],
  ["Wallet", "Payment & Budget"],
];

export const kpis = [
  { to: "/reports?tab=valuation", cls: "blue", icon: "Layers", label: "Total Inventory Value", value: "₹ 12.48 Cr", sub: "+3.6% vs last month", subCls: "up", arrow: "up" },
  { to: "/materials?f=Raw%20Material", cls: "blue2", icon: "Box", label: "Raw Materials", value: "₹ 6.72 Cr", sub: "(54%)" },
  { to: "/materials?f=Spare%20Part", cls: "green", icon: "Cog", label: "Spare Parts", value: "₹ 1.86 Cr", sub: "(15%)" },
  { to: "/finished-goods", cls: "orange", icon: "Package", label: "Finished Goods", value: "₹ 3.90 Cr", sub: "(31%)" },
  { to: "/ai?tab=lowstock", cls: "red", icon: "AlertTriangle", label: "Low Stock Items", value: "28", sub: "+6 from last week", subCls: "down", arrow: "up" },
];

export const stats = [
  ["ClipboardList", "Pending PRs", 12, "/procurement?tab=pr"], ["ShoppingCart", "Pending POs", 8, "/procurement?tab=po"],
  ["Truck", "Inward / GRNs", 5, "/inward?tab=entries"], ["ShieldCheck", "QC Pending", 4, "/quality?tab=pending"],
  ["Factory", "Production Orders", 6, "/production?tab=orders"], ["Truck", "Dispatch (Today)", 3, "/dispatch?tab=orders"],
];

export const donut = [
  { name: "Raw Materials", value: 54, amt: "₹ 6.72 Cr", pct: "(54%)", color: "#2f7bff" },
  { name: "Spare Parts", value: 15, amt: "₹ 1.86 Cr", pct: "(15%)", color: "#22b14c" },
  { name: "Finished Goods", value: 31, amt: "₹ 3.90 Cr", pct: "(31%)", color: "#f59a1f" },
];

// 23 points read from the reference chart (Jan 1 - Jan 30)
const inward = [527,574,553,689,574,633,731,697,770,680,808,638,697,748,876,842,804,859,1059,889,918,986,1088];
const issue  = [276,340,366,400,357,404,510,463,523,438,412,332,383,485,506,485,583,566,659,621,540,604,659];
export const movement = inward.map((v, i) => ({ d: i + 1, inward: v, issue: issue[i] }));

export const insights = [
  ["TrendingUp", "Stainless steel demand likely to increase by 18% in next 30 days.", "#f59a1f", "/ai?tab=demand"],
  ["Box", "6 items are at risk of stockout within 7 days.", "#22b14c", "/ai?tab=lowstock"],
  ["Layers", "₹ 42.5 Lakhs of inventory is slow-moving (> 90 days).", "#8ea2c6", "/ai?tab=excess"],
  ["Cog", "Consider increasing safety stock for critical spare parts (3 items).", "#22b14c", "/ai?tab=lowstock"],
];

export const topMaterials = [
  [1, "Stainless Steel Sheets", "Raw Material", "125,000 KG", "2.50 Cr", "RM-001"],
  [2, "Aluminium Ingots", "Raw Material", "48,000 KG", "1.44 Cr", "RM-002"],
  [3, "Gear Box (SP-102)", "Spare Part", "420 NOS", "56.7 L", "SP-102"],
  [4, "Industrial Bearing", "Spare Part", "1,150 NOS", "48.2 L", "SP-101"],
  [5, "Finished Product-A", "Finished Good", "3,200 NOS", "46.5 L", "FG-001"],
];

export const consumption = [
  { name: "Stainless", planned: 2000, actual: 1940, pl: "2,000 KG", al: "1,940 KG", delta: "-3.0%", cls: "neg" },
  { name: "Aluminium", planned: 1000, actual: 1050, pl: "1,000 KG", al: "1,050 KG", delta: "+5.0%", cls: "pos" },
  { name: "Lubricants", planned: 100, actual: 96, pl: "100 LTR", al: "96 LTR", delta: "-4.0%", cls: "neg" },
];

export const alerts = [
  ["AlertTriangle", "#ef4444", "Stainless Steel Sheets (RM-001) below reorder level (1,200 KG remaining)", "10 min ago", "/materials?open=RM-001"],
  ["Clock", "#f59a1f", "PO #PO-4587 is overdue by 2 days", "35 min ago", "/procurement?tab=po&open=PO-4587"],
  ["Info", "#3b8bff", "3 GRNs are pending for quality inspection", "1 hr ago", "/quality?tab=pending"],
  ["CheckCircle2", "#22c55e", "Production Order #WO-784 completed (920 NOS)", "2 hr ago", "/production?tab=orders&open=WO-784"],
];
