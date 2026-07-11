export type ScreenId = "import" | "map" | "statistics" | "cases" | "agent" | "actions" | "artifacts";
export type AgentPhase = "idle" | "queued" | "running" | "completed" | "failed";
export type ActionStatus = "pending" | "approved" | "rejected" | "skipped";

export const logName = "purchase_to_pay_2024.csv";

export const profile = {
  caseCount: 1240,
  eventCount: 11720,
  activityCount: 9,
  timeRange: "2024-01-08 to 2024-06-28",
  avgDurationDays: 18.4,
  medianDurationDays: 14.2,
};

export const validationIssues = [
  { severity: "info", message: "1,240 cases and 11,720 events parsed across 9 activities." },
  { severity: "warning", message: "Resource attribute missing on 6.2% of Receive Goods events." },
  { severity: "warning", message: "40 cases have no Receive Goods event." },
];

export const columns = [
  ["Case ID", "case_id", "PO-100482"],
  ["Activity", "activity", "Match Invoice"],
  ["Timestamp", "timestamp", "2024-02-24 16:20"],
  ["Resource", "resource", "AP-Bot"],
  ["Attribute", "vendor", "Northwind Supplies"],
];

export const nodes = [
  { id: "req", label: "Create Requisition", count: 1240, cases: 1240, x: 50, y: 8 },
  { id: "approve-req", label: "Approve Requisition", count: 1240, cases: 1240, x: 50, y: 20 },
  { id: "po", label: "Create Purchase Order", count: 1420, cases: 1240, x: 50, y: 32 },
  { id: "send", label: "Send PO to Vendor", count: 1420, cases: 1240, x: 50, y: 44 },
  { id: "goods", label: "Receive Goods", count: 1200, cases: 1200, x: 33, y: 58 },
  { id: "invoice", label: "Receive Invoice", count: 1240, cases: 1240, x: 67, y: 58 },
  { id: "match", label: "Match Invoice", count: 1560, cases: 1240, x: 50, y: 72, bottleneck: true },
  { id: "approve-inv", label: "Approve Invoice", count: 1380, cases: 1240, x: 50, y: 84 },
  { id: "pay", label: "Pay Invoice", count: 1240, cases: 1240, x: 50, y: 96 },
];

export const edges = [
  ["Create Requisition", "Approve Requisition", "1,240x", "6h avg"],
  ["Approve Requisition", "Create Purchase Order", "1,240x", "3h avg"],
  ["Create Purchase Order", "Send PO to Vendor", "1,420x", "1.5h avg"],
  ["Send PO to Vendor", "Receive Goods", "1,200x", "6d avg"],
  ["Send PO to Vendor", "Receive Invoice", "1,240x", "3.5d avg"],
  ["Match Invoice", "Approve Invoice", "1,180x", "2.6d avg"],
  ["Approve Invoice", "Pay Invoice", "1,240x", "3.6d avg"],
];

export const variants = [
  ["Standard 3-way match", "720", "58.1%", "12.6d"],
  ["Invoice before goods", "210", "16.9%", "15.1d"],
  ["PO amended mismatch", "180", "14.5%", "26.8d"],
  ["Manager re-review", "90", "7.3%", "22.4d"],
  ["Goods receipt skipped", "40", "3.2%", "9.8d"],
];

export const cases = [
  ["PO-100482", "PO amended mismatch", "12", "31.2d", "outlier"],
  ["PO-100731", "Standard 3-way match", "9", "11.4d", "normal"],
  ["PO-100905", "Manager re-review", "11", "24.7d", "outlier"],
  ["PO-101044", "Invoice before goods", "9", "16.3d", "normal"],
  ["PO-101190", "Goods receipt skipped", "8", "9.1d", "review"],
];

export const actions = [
  { id: "act_reminder", title: "Nudge approvers after 48h at Match Invoice", status: "pending" as ActionStatus },
  { id: "act_autoapprove", title: "Simulate auto-approval for clean low-value invoices", status: "pending" as ActionStatus },
  { id: "act_review", title: "Create review list for cases without goods receipt", status: "pending" as ActionStatus },
];

export const artifacts = [
  ["run.json", "Run metadata", "2.4 KB"],
  ["result.json", "Structured agent result", "6.1 KB"],
  ["events.jsonl", "Runtime event trace", "48.3 KB"],
  ["process_map.png", "Rendered process map snapshot", "184 KB"],
];

export function buildAnswer(question: string) {
  const lower = question.toLowerCase();
  if (lower.includes("rework") || lower.includes("loop")) {
    return "Two rework loops stand out: Match Invoice -> Create Purchase Order and Approve Invoice -> Match Invoice. The PO amendment loop has the highest cycle-time impact.";
  }
  if (lower.includes("review") || lower.includes("case")) {
    return "Review the goods-receipt-skipped cases first, then the manager re-review variant. These carry the clearest control and audit signal.";
  }
  return "The main bottleneck is the wait between Match Invoice and Approve Invoice. It affects 1,180 cases with roughly 2.6 days average waiting time.";
}
