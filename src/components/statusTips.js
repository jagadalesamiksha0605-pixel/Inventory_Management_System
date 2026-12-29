/* Central dictionary of one-line explanations for every status/badge value used in Inventory Management System.
   statusTip(v) resolves a raw status string to its tooltip text (exact -> normalized -> keyword). */

export const STATUS_TIPS = {
  // ---- Procurement: PRs ----
  "Draft": "Draft — the requisition is being prepared and is not yet submitted for approval.",
  "Submitted": "Submitted — sent for approval; waiting for a manager to review it.",
  "Pending Approval": "Pending Approval — awaiting a manager's approve/reject decision.",
  "Pending": "Pending — waiting for the next action or review.",
  "Approved": "Approved — authorized; budget is reserved and it can proceed to the next step.",
  "Rejected": "Rejected — declined; no further action will be taken on this record.",
  "Cancelled": "Cancelled — voided; excluded from stock, finance and demand calculations.",
  "Converted to PO": "Converted to PO — this requisition has been turned into one or more purchase orders.",

  // ---- Procurement: POs ----
  "Pending Authorization": "Pending Authorization — the PO is created but awaiting authorization before it is sent to the supplier.",
  "Partially Received": "Partially Received — some ordered quantity has been received; balance is still outstanding.",
  "Closed": "Closed — all ordered quantity has been received; no more receipts expected.",

  // ---- Inward / GRN / QC ----
  "Pending QC": "Pending QC — goods received and held in QC; not yet usable until inspection.",
  "Partially Inspected": "Partially Inspected — only some received lines have been inspected so far.",
  "Partially Accepted": "Partially Accepted — part of the inspected quantity passed QC; the rest is pending or rejected.",
  "Accepted": "Accepted — passed quality inspection and moved to usable stock.",
  "On Hold": "On Hold — inspection paused; stock stays in QC hold until a decision is made.",
  "QC Hold": "QC Hold — received stock awaiting or under inspection; cannot be issued yet.",
  "Partially Rejected": "Partially Rejected — part of the quantity failed QC; the remainder was accepted or is pending.",

  // ---- Warehouse / stock buckets ----
  "USABLE": "Usable — stock that passed QC and is available for issue.",
  "REJECTED": "Rejected stock — failed QC and quarantined; not available for use.",

  // ---- Issues / returns / production ----
  "Requested": "Requested — a material issue has been raised and awaits approval.",
  "Issued": "Issued — material has been physically issued to production/maintenance.",
  "Partially Issued": "Partially Issued — only part of the requested quantity has been issued so far.",
  "Partially Returned": "Partially Returned — part of the issued material has come back to stock.",
  "Returned": "Returned — issued material was returned back into usable stock.",
  "Restocked": "Restocked — returned material has been put back into inventory.",
  "Planned": "Planned — scheduled but not yet started.",
  "In Progress": "In Progress — currently being worked on.",
  "Completed": "Completed — finished; no further action needed.",
  "Delivered": "Delivered — dispatched and received by the customer.",
  "In Transit": "In Transit — dispatched and on the way to the customer.",
  "Posted": "Posted — formally recorded in the books.",
  "Received": "Received — goods/material has been received.",
  "Occupied": "Occupied — the bin/slot is currently in use.",
  "Available": "Available — free to be used or allocated.",
  "Valid": "Valid — currently effective (e.g., a quotation within its validity period).",
  "Expired": "Expired — past its validity date; no longer usable for new transactions.",
  "Superseded": "Superseded — replaced by a newer version (e.g., a revised quotation).",
  "Adjusted": "Adjusted — stock count variance posted to the ledger.",

  // ---- Dispatch ----
  "Fulfilled": "Fulfilled — the dispatch order has been fully processed.",

  // ---- Finance: invoices / payments ----
  "Recorded": "Recorded — entry created and valid; payment/billing not yet settled.",
  "Partially Paid": "Partially Paid — some amount has been paid; balance still outstanding.",
  "Paid": "Paid — fully settled; nothing outstanding.",
  "Unpaid": "Unpaid — nothing has been paid against this yet.",
  "Advance Paid": "Advance Paid — only advance payments exist so far; the final bill is not settled.",
  "Fully Paid": "Fully Paid — the full amount has been paid.",
  "Advance": "Advance — money paid before the invoice/bill arrives; applied later.",
  "Regular": "Regular — a standard payment against a supplier invoice.",
  "Reversed": "Reversed — this payment was cancelled; its effect on invoices, advances and cash has been undone. The record is kept for audit.",

  // ---- Budgets / reservations ----
  "Active": "Active — currently in effect and usable for transactions.",
  "Inactive": "Inactive — retired/disabled; kept for history but not used in new transactions.",
  "Converted": "Converted — the reservation became a real PO commitment (counted once, via the PO).",
  "Released": "Released — the reservation was cancelled/freed; funds returned to available budget.",

  // ---- Alerts / AI ----
  "Open": "Open — active and in progress; the next step can proceed.",
  "Acknowledged": "Acknowledged — someone has seen the alert and is aware of it.",
  "Resolved": "Resolved — the underlying condition cleared or was fixed.",
  "Dismissed": "Dismissed — marked as not relevant; will not require action.",

  // ---- Risk levels ----
  "CRITICAL": "Critical risk — stock-out or major shortfall is imminent; act now.",
  "HIGH": "High risk — likely stock-out or significant shortage soon.",
  "MEDIUM": "Medium risk — watch closely; shortage possible if nothing changes.",
  "LOW": "Low risk — minor or informational; covered or non-urgent.",

  // ---- Stock status (computed) ----
  "In Stock": "In Stock — quantity is within the normal min–max range.",
  "Low": "Low Stock — quantity is below the minimum level; reorder soon.",
  "Excess": "Excess — quantity is above the maximum level; consider reducing purchases.",
  "At Maximum": "At Maximum — stock has reached its upper limit.",
  "Out of Stock": "Out of Stock — nothing available on hand.",
  "Below Min": "Below Min — available stock is under the minimum threshold.",
  "At Risk": "At Risk — stock may not cover upcoming demand/lead time.",

  // ---- Demand trend ----
  "Rising": "Rising — consumption is trending upward over recent periods.",
  "Falling": "Falling — consumption is trending downward.",
  "Stable": "Stable — consumption is steady with no strong trend.",

  // ---- Users / roles / admin ----
  "Revoked/Expired": "Revoked/Expired — access has been withdrawn or the delegation validity ended.",

  // ---- Misc ----
  "OK": "OK — check passed / within tolerance.",
  "Match": "Match — values agree (e.g., physical count vs system).",
  "Variance": "Variance — counted quantity differs from system stock; review needed.",
  "Blocked": "Blocked — cannot proceed until the blocker is resolved.",
  "Damaged": "Damaged — material is physically damaged and not usable.",
  "Scrapped": "Scrapped — material written off as unusable waste.",
  "Unused": "Unused — issued material returned without being consumed.",
  "Reusable": "Reusable — returned material still fit for use.",
  "Other": "Other — miscellaneous category.",
};

const norm = (s) => String(s ?? "").trim().toLowerCase().replace(/[\s_\-]+/g, " ");

// keyword fallbacks for values not explicitly listed
const KEYWORD_TIPS = [
  [/qc|quality|inspect/, "Quality control — pending or under inspection."],
  [/receiv/, "Goods receipt — material arrived and is being processed."],
  [/pay/, "Payment-related status."],
  [/stock/, "Stock availability status."],
  [/approv/, "Awaiting or granted approval."],
  [/reject|fail/, "Rejected or failed — will not proceed."],
  [/cancel/, "Cancelled — voided record."],
  [/pending/, "Pending — waiting for the next step."],
  [/complete|done|deliver/, "Completed/delivered — finished successfully."],
  [/active/, "Active — currently in effect."],
  [/inactive|revok|expir|supersed/, "Inactive/expired/superseded — no longer usable."],
  [/hold/, "On hold — paused pending a decision."],
  [/open/, "Open — active and in progress."],
  [/close/, "Closed — finished; nothing more expected."],
];

// Finance-specific display labels & tips — same underlying "Recorded" status,
// different meaning for supplier invoices vs supplier payments.
export const invoiceStatusLabel = (s) => (s === "Recorded" ? "Recorded – Payment Pending" : s);
export const paymentStatusLabel = (s) => (s === "Recorded" ? "Recorded – Payment Posted" : s);
export function statusTipCtx(v, ctx) {
  if (ctx === "invoice" && v === "Recorded")
    return "The supplier invoice has been recorded successfully, but payment is still pending.";
  if (ctx === "payment" && v === "Recorded")
    return "The payment has been recorded successfully and is included in financial calculations.";
  if (ctx === "payment" && v === "Reversed")
    return "This payment was reversed — its amount no longer counts toward paid totals, cash balance or invoice settlements.";
  if (ctx === "payment" && v === "Pending")
    return "Payment recorded successfully — the supplier still has outstanding balance remaining after this payment.";
  if (ctx === "payment" && v === "Completed")
    return "This payment settled the supplier's entire outstanding balance at the time it was recorded.";
  return statusTip(v);
}

export function statusTip(v) {
  if (v === undefined || v === null || v === "") return undefined;
  const s = String(v).trim();
  if (STATUS_TIPS[s]) return STATUS_TIPS[s];
  const n = norm(s);
  for (const k of Object.keys(STATUS_TIPS)) if (norm(k) === n) return STATUS_TIPS[k];
  for (const [re, tip] of KEYWORD_TIPS) if (re.test(n)) return tip;
  return undefined;
}
