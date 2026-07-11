// ---------------------------------------------------------------------------
// Agentic Process Analyst — mock data
// Structured to mirror backend API responses so it can be swapped for real data.
// Example log: a Purchase-to-Pay (P2P) event log.
// ---------------------------------------------------------------------------

export type NodeKind = "activity" | "endpoint"

/** Mirrors backend ProcessMapNode (+ layout & display helpers) */
export type ProcessMapNode = {
  id: string
  label: string
  count: number // event count
  case_count: number
  is_start: boolean
  is_end: boolean
  /** median processing (self) time in seconds */
  median_seconds: number
  bottleneck?: boolean
  /** layout coordinates within the 800 x 1180 vertical viewBox */
  x: number
  y: number
}

/** Mirrors backend ProcessMapEdge (+ display helpers) */
export type ProcessMapEdge = {
  source: string
  target: string
  count: number
  case_count: number
  avg_waiting_seconds?: number
  median_waiting_seconds?: number
  /** rework / loop-back transition */
  rework?: boolean
  /** route as an arc to bypass intermediate rows */
  curve?: "over"
}

export const LOG_NAME = "purchase_to_pay_2024.csv"

export const nodes: ProcessMapNode[] = [
  { id: "req", label: "Create Requisition", count: 1240, case_count: 1240, is_start: true, is_end: false, median_seconds: 600, x: 400, y: 70 },
  { id: "reqapp", label: "Approve Requisition", count: 1240, case_count: 1240, is_start: false, is_end: false, median_seconds: 14400, x: 400, y: 210 },
  { id: "po", label: "Create Purchase Order", count: 1420, case_count: 1240, is_start: false, is_end: false, median_seconds: 1800, x: 400, y: 350 },
  { id: "send", label: "Send PO to Vendor", count: 1420, case_count: 1240, is_start: false, is_end: false, median_seconds: 300, x: 400, y: 490 },
  { id: "goods", label: "Receive Goods", count: 1200, case_count: 1200, is_start: false, is_end: false, median_seconds: 600, x: 250, y: 650 },
  { id: "inv", label: "Receive Invoice", count: 1240, case_count: 1240, is_start: false, is_end: false, median_seconds: 600, x: 560, y: 650 },
  { id: "match", label: "Match Invoice", count: 1560, case_count: 1240, is_start: false, is_end: false, median_seconds: 7200, bottleneck: true, x: 400, y: 800 },
  { id: "appinv", label: "Approve Invoice", count: 1380, case_count: 1240, is_start: false, is_end: false, median_seconds: 3600, x: 400, y: 940 },
  { id: "pay", label: "Pay Invoice", count: 1240, case_count: 1240, is_start: false, is_end: true, median_seconds: 1200, x: 400, y: 1080 },
]

export const edges: ProcessMapEdge[] = [
  { source: "req", target: "reqapp", count: 1240, case_count: 1240, median_waiting_seconds: 14400, avg_waiting_seconds: 21600 },
  { source: "reqapp", target: "po", count: 1240, case_count: 1240, median_waiting_seconds: 7200, avg_waiting_seconds: 10800 },
  { source: "po", target: "send", count: 1420, case_count: 1240, median_waiting_seconds: 3600, avg_waiting_seconds: 5400 },
  { source: "send", target: "goods", count: 1200, case_count: 1200, median_waiting_seconds: 432000, avg_waiting_seconds: 518400 },
  { source: "send", target: "inv", count: 1240, case_count: 1240, median_waiting_seconds: 259200, avg_waiting_seconds: 302400 },
  { source: "goods", target: "match", count: 1200, case_count: 1200, median_waiting_seconds: 86400, avg_waiting_seconds: 100800 },
  { source: "inv", target: "match", count: 1240, case_count: 1240, median_waiting_seconds: 43200, avg_waiting_seconds: 61200 },
  { source: "match", target: "appinv", count: 1180, case_count: 1180, median_waiting_seconds: 172800, avg_waiting_seconds: 226800 },
  { source: "match", target: "po", count: 180, case_count: 180, median_waiting_seconds: 345600, avg_waiting_seconds: 388800, rework: true },
  { source: "appinv", target: "pay", count: 1240, case_count: 1240, median_waiting_seconds: 259200, avg_waiting_seconds: 313200 },
  { source: "appinv", target: "match", count: 140, case_count: 140, median_waiting_seconds: 129600, avg_waiting_seconds: 151200, rework: true },
]

export const nodeById = new Map(nodes.map((n) => [n.id, n]))
export function edgeKey(e: { source: string; target: string }) {
  return `${e.source}->${e.target}`
}
export const edgeByKey = new Map(edges.map((e) => [edgeKey(e), e]))

// ---------------------------------------------------------------------------
// Log profile / statistics
// ---------------------------------------------------------------------------

export type LogProfile = {
  case_count: number
  event_count: number
  activity_count: number
  time_range: { start: string; end: string }
  avg_case_duration_days: number
  median_case_duration_days: number
  top_activities: Array<{ activity: string; count: number }>
  top_variants: Array<{ variant: string; count: number; share: number }>
  simple_bottleneck_candidates: Array<{ label: string; median_seconds: number; affected: number }>
  validation_issues: Array<{ severity: "info" | "warning" | "error"; message: string }>
}

export const logProfile: LogProfile = {
  case_count: 1240,
  event_count: 11720,
  activity_count: 9,
  time_range: { start: "2024-01-08", end: "2024-06-28" },
  avg_case_duration_days: 18.4,
  median_case_duration_days: 14.2,
  top_activities: [
    { activity: "Match Invoice", count: 1560 },
    { activity: "Create Purchase Order", count: 1420 },
    { activity: "Send PO to Vendor", count: 1420 },
    { activity: "Approve Invoice", count: 1380 },
    { activity: "Create Requisition", count: 1240 },
  ],
  top_variants: [
    { variant: "Standard 3-way match", count: 720, share: 58.1 },
    { variant: "Invoice before goods", count: 210, share: 16.9 },
    { variant: "PO amended (mismatch)", count: 180, share: 14.5 },
    { variant: "Manager re-review", count: 90, share: 7.3 },
    { variant: "Goods receipt skipped", count: 40, share: 3.2 },
  ],
  simple_bottleneck_candidates: [
    { label: "Match Invoice → Approve Invoice", median_seconds: 172800, affected: 1180 },
    { label: "Send PO → Receive Goods", median_seconds: 432000, affected: 1200 },
    { label: "Match Invoice (processing)", median_seconds: 7200, affected: 1560 },
    { label: "Approve Invoice → Pay Invoice", median_seconds: 259200, affected: 1240 },
  ],
  validation_issues: [
    { severity: "info", message: "1,240 cases and 11,720 events parsed across 9 activities." },
    { severity: "warning", message: "Resource attribute missing on 6.2% of Receive Goods events." },
    { severity: "warning", message: "40 cases have no Receive Goods event (possible maverick buying)." },
    { severity: "error", message: "12 events have timestamps out of chronological order within their case." },
  ],
}

// ---------------------------------------------------------------------------
// Variants
// ---------------------------------------------------------------------------

export type Variant = {
  id: string
  label: string
  path: string[]
  count: number
  share: number
  median_days: number
  conformant: boolean
  note?: string
}

export const variants: Variant[] = [
  {
    id: "v1",
    label: "Standard 3-way match",
    path: ["Create Requisition", "Approve Requisition", "Create PO", "Send PO", "Receive Goods", "Receive Invoice", "Match Invoice", "Approve Invoice", "Pay Invoice"],
    count: 720,
    share: 58.1,
    median_days: 12.6,
    conformant: true,
  },
  {
    id: "v2",
    label: "Invoice before goods",
    path: ["Create Requisition", "Approve Requisition", "Create PO", "Send PO", "Receive Invoice", "Receive Goods", "Match Invoice", "Approve Invoice", "Pay Invoice"],
    count: 210,
    share: 16.9,
    median_days: 15.1,
    conformant: true,
  },
  {
    id: "v3",
    label: "PO amended (mismatch)",
    path: ["Create Requisition", "Approve Requisition", "Create PO", "Send PO", "Receive Goods", "Receive Invoice", "Match Invoice", "Create PO", "Send PO", "Match Invoice", "Approve Invoice", "Pay Invoice"],
    count: 180,
    share: 14.5,
    median_days: 26.8,
    conformant: false,
    note: "Price/quantity mismatch triggers a PO amendment loop.",
  },
  {
    id: "v4",
    label: "Manager re-review",
    path: ["Create Requisition", "Approve Requisition", "Create PO", "Send PO", "Receive Goods", "Receive Invoice", "Match Invoice", "Approve Invoice", "Match Invoice", "Approve Invoice", "Pay Invoice"],
    count: 90,
    share: 7.3,
    median_days: 22.4,
    conformant: false,
    note: "Approver returns the invoice to matching for a second review.",
  },
  {
    id: "v5",
    label: "Goods receipt skipped",
    path: ["Create Requisition", "Approve Requisition", "Create PO", "Send PO", "Receive Invoice", "Match Invoice", "Approve Invoice", "Pay Invoice"],
    count: 40,
    share: 3.2,
    median_days: 9.8,
    conformant: false,
    note: "No goods-receipt event — 2-way match only.",
  },
]

// ---------------------------------------------------------------------------
// Cases
// ---------------------------------------------------------------------------

export type CaseEvent = {
  activity: string
  timestamp: string
  resource: string
  attributes: Record<string, string>
}

export type ProcessCase = {
  id: string
  variantId: string
  variantLabel: string
  events: number
  duration_days: number
  start: string
  end: string
  outlier: boolean
  timeline: CaseEvent[]
}

export const cases: ProcessCase[] = [
  {
    id: "PO-100482",
    variantId: "v3",
    variantLabel: "PO amended (mismatch)",
    events: 12,
    duration_days: 31.2,
    start: "2024-02-03",
    end: "2024-03-05",
    outlier: true,
    timeline: [
      { activity: "Create Requisition", timestamp: "2024-02-03 09:12", resource: "M. Alvarez", attributes: { amount: "$48,200", vendor: "Northwind Supplies", cost_center: "CC-4402" } },
      { activity: "Approve Requisition", timestamp: "2024-02-04 14:40", resource: "R. Chen", attributes: { decision: "approved" } },
      { activity: "Create Purchase Order", timestamp: "2024-02-05 10:05", resource: "System", attributes: { po_number: "PO-100482" } },
      { activity: "Send PO to Vendor", timestamp: "2024-02-05 10:06", resource: "System", attributes: { channel: "EDI" } },
      { activity: "Receive Goods", timestamp: "2024-02-19 11:30", resource: "Warehouse-3", attributes: { quantity: "480 / 500" } },
      { activity: "Receive Invoice", timestamp: "2024-02-21 08:15", resource: "AP-Inbox", attributes: { invoice: "INV-77123", amount: "$50,000" } },
      { activity: "Match Invoice", timestamp: "2024-02-24 16:20", resource: "AP-Bot", attributes: { result: "mismatch", reason: "price + quantity" } },
      { activity: "Create Purchase Order", timestamp: "2024-02-28 09:50", resource: "M. Alvarez", attributes: { po_number: "PO-100482-A", note: "amended" } },
      { activity: "Send PO to Vendor", timestamp: "2024-02-28 09:52", resource: "System", attributes: { channel: "EDI" } },
      { activity: "Match Invoice", timestamp: "2024-03-01 13:10", resource: "AP-Bot", attributes: { result: "matched" } },
      { activity: "Approve Invoice", timestamp: "2024-03-04 15:00", resource: "R. Chen", attributes: { decision: "approved" } },
      { activity: "Pay Invoice", timestamp: "2024-03-05 06:00", resource: "System", attributes: { method: "ACH" } },
    ],
  },
  {
    id: "PO-100731",
    variantId: "v1",
    variantLabel: "Standard 3-way match",
    events: 9,
    duration_days: 11.4,
    start: "2024-03-11",
    end: "2024-03-22",
    outlier: false,
    timeline: [
      { activity: "Create Requisition", timestamp: "2024-03-11 08:30", resource: "T. Okafor", attributes: { amount: "$3,120", vendor: "Contoso Parts", cost_center: "CC-1201" } },
      { activity: "Approve Requisition", timestamp: "2024-03-11 15:10", resource: "L. Park", attributes: { decision: "approved" } },
      { activity: "Create Purchase Order", timestamp: "2024-03-12 09:00", resource: "System", attributes: { po_number: "PO-100731" } },
      { activity: "Send PO to Vendor", timestamp: "2024-03-12 09:01", resource: "System", attributes: { channel: "Email" } },
      { activity: "Receive Goods", timestamp: "2024-03-18 10:45", resource: "Warehouse-1", attributes: { quantity: "60 / 60" } },
      { activity: "Receive Invoice", timestamp: "2024-03-19 09:20", resource: "AP-Inbox", attributes: { invoice: "INV-77450", amount: "$3,120" } },
      { activity: "Match Invoice", timestamp: "2024-03-20 11:00", resource: "AP-Bot", attributes: { result: "matched" } },
      { activity: "Approve Invoice", timestamp: "2024-03-21 14:25", resource: "L. Park", attributes: { decision: "approved" } },
      { activity: "Pay Invoice", timestamp: "2024-03-22 06:00", resource: "System", attributes: { method: "ACH" } },
    ],
  },
  {
    id: "PO-100905",
    variantId: "v4",
    variantLabel: "Manager re-review",
    events: 11,
    duration_days: 24.7,
    start: "2024-04-02",
    end: "2024-04-27",
    outlier: true,
    timeline: [
      { activity: "Create Requisition", timestamp: "2024-04-02 10:00", resource: "S. Nguyen", attributes: { amount: "$21,900", vendor: "Globex Materials", cost_center: "CC-3310" } },
      { activity: "Approve Requisition", timestamp: "2024-04-03 09:15", resource: "R. Chen", attributes: { decision: "approved" } },
      { activity: "Create Purchase Order", timestamp: "2024-04-03 12:00", resource: "System", attributes: { po_number: "PO-100905" } },
      { activity: "Send PO to Vendor", timestamp: "2024-04-03 12:01", resource: "System", attributes: { channel: "EDI" } },
      { activity: "Receive Goods", timestamp: "2024-04-15 08:40", resource: "Warehouse-2", attributes: { quantity: "200 / 200" } },
      { activity: "Receive Invoice", timestamp: "2024-04-16 07:55", resource: "AP-Inbox", attributes: { invoice: "INV-78002", amount: "$21,900" } },
      { activity: "Match Invoice", timestamp: "2024-04-18 10:30", resource: "AP-Bot", attributes: { result: "matched" } },
      { activity: "Approve Invoice", timestamp: "2024-04-22 16:10", resource: "L. Park", attributes: { decision: "returned", reason: "amount over threshold" } },
      { activity: "Match Invoice", timestamp: "2024-04-24 09:00", resource: "AP-Bot", attributes: { result: "matched" } },
      { activity: "Approve Invoice", timestamp: "2024-04-26 15:30", resource: "R. Chen", attributes: { decision: "approved" } },
      { activity: "Pay Invoice", timestamp: "2024-04-27 06:00", resource: "System", attributes: { method: "ACH" } },
    ],
  },
  {
    id: "PO-101044",
    variantId: "v2",
    variantLabel: "Invoice before goods",
    events: 9,
    duration_days: 16.3,
    start: "2024-05-06",
    end: "2024-05-22",
    outlier: false,
    timeline: [
      { activity: "Create Requisition", timestamp: "2024-05-06 09:40", resource: "T. Okafor", attributes: { amount: "$7,640", vendor: "Initech Supply", cost_center: "CC-1201" } },
      { activity: "Approve Requisition", timestamp: "2024-05-06 13:20", resource: "L. Park", attributes: { decision: "approved" } },
      { activity: "Create Purchase Order", timestamp: "2024-05-07 08:15", resource: "System", attributes: { po_number: "PO-101044" } },
      { activity: "Send PO to Vendor", timestamp: "2024-05-07 08:16", resource: "System", attributes: { channel: "EDI" } },
      { activity: "Receive Invoice", timestamp: "2024-05-13 10:05", resource: "AP-Inbox", attributes: { invoice: "INV-78310", amount: "$7,640" } },
      { activity: "Receive Goods", timestamp: "2024-05-18 09:30", resource: "Warehouse-1", attributes: { quantity: "120 / 120" } },
      { activity: "Match Invoice", timestamp: "2024-05-20 11:45", resource: "AP-Bot", attributes: { result: "matched" } },
      { activity: "Approve Invoice", timestamp: "2024-05-21 15:00", resource: "L. Park", attributes: { decision: "approved" } },
      { activity: "Pay Invoice", timestamp: "2024-05-22 06:00", resource: "System", attributes: { method: "ACH" } },
    ],
  },
  {
    id: "PO-101190",
    variantId: "v5",
    variantLabel: "Goods receipt skipped",
    events: 8,
    duration_days: 9.1,
    start: "2024-06-03",
    end: "2024-06-12",
    outlier: true,
    timeline: [
      { activity: "Create Requisition", timestamp: "2024-06-03 11:00", resource: "S. Nguyen", attributes: { amount: "$1,480", vendor: "Umbrella Services", cost_center: "CC-3310", type: "service" } },
      { activity: "Approve Requisition", timestamp: "2024-06-03 16:30", resource: "R. Chen", attributes: { decision: "approved" } },
      { activity: "Create Purchase Order", timestamp: "2024-06-04 09:10", resource: "System", attributes: { po_number: "PO-101190" } },
      { activity: "Send PO to Vendor", timestamp: "2024-06-04 09:11", resource: "System", attributes: { channel: "Email" } },
      { activity: "Receive Invoice", timestamp: "2024-06-09 08:00", resource: "AP-Inbox", attributes: { invoice: "INV-78744", amount: "$1,480" } },
      { activity: "Match Invoice", timestamp: "2024-06-10 10:20", resource: "AP-Bot", attributes: { result: "2-way match" } },
      { activity: "Approve Invoice", timestamp: "2024-06-11 14:00", resource: "L. Park", attributes: { decision: "approved" } },
      { activity: "Pay Invoice", timestamp: "2024-06-12 06:00", resource: "System", attributes: { method: "ACH" } },
    ],
  },
  {
    id: "PO-101322",
    variantId: "v1",
    variantLabel: "Standard 3-way match",
    events: 9,
    duration_days: 13.0,
    start: "2024-06-14",
    end: "2024-06-27",
    outlier: false,
    timeline: [
      { activity: "Create Requisition", timestamp: "2024-06-14 08:50", resource: "M. Alvarez", attributes: { amount: "$9,300", vendor: "Northwind Supplies", cost_center: "CC-4402" } },
      { activity: "Approve Requisition", timestamp: "2024-06-14 15:35", resource: "R. Chen", attributes: { decision: "approved" } },
      { activity: "Create Purchase Order", timestamp: "2024-06-15 09:00", resource: "System", attributes: { po_number: "PO-101322" } },
      { activity: "Send PO to Vendor", timestamp: "2024-06-15 09:01", resource: "System", attributes: { channel: "EDI" } },
      { activity: "Receive Goods", timestamp: "2024-06-23 10:15", resource: "Warehouse-3", attributes: { quantity: "150 / 150" } },
      { activity: "Receive Invoice", timestamp: "2024-06-24 09:45", resource: "AP-Inbox", attributes: { invoice: "INV-79015", amount: "$9,300" } },
      { activity: "Match Invoice", timestamp: "2024-06-25 11:30", resource: "AP-Bot", attributes: { result: "matched" } },
      { activity: "Approve Invoice", timestamp: "2024-06-26 14:10", resource: "L. Park", attributes: { decision: "approved" } },
      { activity: "Pay Invoice", timestamp: "2024-06-27 06:00", resource: "System", attributes: { method: "ACH" } },
    ],
  },
]

export const caseById = new Map(cases.map((c) => [c.id, c]))

// ---------------------------------------------------------------------------
// Detected columns (import screen)
// ---------------------------------------------------------------------------

export type DetectedColumn = {
  role: "Case ID" | "Activity" | "Timestamp" | "Resource" | "Attribute"
  column: string
  sample: string
  mapped: boolean
}

export const detectedColumns: DetectedColumn[] = [
  { role: "Case ID", column: "case_id", sample: "PO-100482", mapped: true },
  { role: "Activity", column: "activity", sample: "Match Invoice", mapped: true },
  { role: "Timestamp", column: "timestamp", sample: "2024-02-24 16:20", mapped: true },
  { role: "Resource", column: "resource", sample: "AP-Bot", mapped: true },
  { role: "Attribute", column: "amount", sample: "$50,000", mapped: false },
  { role: "Attribute", column: "vendor", sample: "Northwind Supplies", mapped: false },
]

// ---------------------------------------------------------------------------
// Agent action proposals
// ---------------------------------------------------------------------------

export type RiskLevel = "low" | "medium" | "high"
export type ActionStatus = "pending" | "approved" | "rejected" | "skipped"

export type ActionProposal = {
  action_id: string
  type: "Reminder simulation" | "Routing rule" | "Auto-approval candidate" | "Case review list" | "Data quality"
  title: string
  description: string
  reason: string
  evidence: string[]
  expected_impact: string
  risk_level: RiskLevel
  simulation_only: boolean
  status: ActionStatus
}

export const initialActions: ActionProposal[] = [
  {
    action_id: "act_reminder_match",
    type: "Reminder simulation",
    title: "Nudge approvers on invoices waiting > 2 days at Match",
    description: "Simulate a reminder to the assigned approver when an invoice has been waiting in Match Invoice for more than 48 hours.",
    reason: "Match Invoice → Approve Invoice has a 2-day median wait affecting 1,180 cases — the single largest delay in the flow.",
    evidence: ["Transition Match Invoice → Approve Invoice", "Median wait 2.0 days", "1,180 cases affected"],
    expected_impact: "Est. 1.5–2.0 days saved on ~1,180 cases per period.",
    risk_level: "low",
    simulation_only: true,
    status: "pending",
  },
  {
    action_id: "act_autoapprove",
    type: "Auto-approval candidate",
    title: "Auto-approve clean 3-way matches under $1,000",
    description: "Propose an auto-approval rule for invoices that pass a clean 3-way match and fall below a $1,000 threshold.",
    reason: "Low-value, fully matched invoices rarely fail approval and consume reviewer time that could focus on exceptions.",
    evidence: ["Variant: Standard 3-way match (58.1%)", "Approve Invoice median 1.0h", "No rejections observed under $1,000"],
    expected_impact: "Removes an approval step from ~22% of cases.",
    risk_level: "medium",
    simulation_only: true,
    status: "pending",
  },
  {
    action_id: "act_routing",
    type: "Routing rule",
    title: "Route high-value POs (> $50k) to senior approver",
    description: "Suggest a routing rule that sends requisitions above $50,000 directly to a senior approver to avoid a re-review loop.",
    reason: "The Manager re-review loop concentrates in higher-value cases returned at Approve Invoice.",
    evidence: ["Variant: Manager re-review (7.3%)", "appinv → match rework, 140 cases", "Return reason: amount over threshold"],
    expected_impact: "Could eliminate ~140 rework cases per period.",
    risk_level: "medium",
    simulation_only: true,
    status: "pending",
  },
  {
    action_id: "act_review",
    type: "Case review list",
    title: "Flag 40 cases with no goods receipt for review",
    description: "Compile a review list of cases that reached payment without a Receive Goods event (possible maverick buying).",
    reason: "These cases bypass the 3-way match control and may indicate off-process spending.",
    evidence: ["Variant: Goods receipt skipped (3.2%)", "40 cases missing Receive Goods", "Validation issue flagged"],
    expected_impact: "Surfaces 40 control exceptions for audit.",
    risk_level: "low",
    simulation_only: true,
    status: "pending",
  },
  {
    action_id: "act_dataquality",
    type: "Data quality",
    title: "Backfill missing Resource on Receive Goods events",
    description: "Propose a data-quality fix to recover the missing resource attribute on Receive Goods events from the warehouse system.",
    reason: "Missing resource data limits workload and handoff analysis at the goods-receipt step.",
    evidence: ["6.2% of Receive Goods events missing resource", "Validation warning", "Blocks resource-level analysis"],
    expected_impact: "Improves attribution on ~74 events.",
    risk_level: "low",
    simulation_only: true,
    status: "pending",
  },
]

export type ToolProposal = {
  proposal_id: string
  title: string
  asked: string
  cannot_compute: string
  new_capability: string
}

export const toolProposal: ToolProposal = {
  proposal_id: "tool_sla_breach",
  title: "SLA-breach detector by vendor",
  asked: "Which vendors most often breach our payment terms?",
  cannot_compute: "Current tools compute waiting times per transition but do not join events to vendor payment-term SLAs.",
  new_capability: "A capability that groups cases by vendor, compares actual pay latency to each vendor's agreed terms, and ranks breach frequency and severity.",
}

// ---------------------------------------------------------------------------
// Agent analysis reports (structured, evidence-based — not a chat bubble)
// ---------------------------------------------------------------------------

export type AgentReport = {
  question: string
  finding: string
  evidence: string[]
  likely_cause: string
  impact: string
  recommendation: string
  automation_opportunity: string
  safety_note: string
  next_step: string
  linked_action_id?: string
  has_tool_proposal?: boolean
}

export type ReportIntent = "bottleneck" | "rework" | "improve" | "automate" | "review" | "capability" | "generic"

export function classifyQuestion(q: string): ReportIntent {
  const t = q.toLowerCase()
  if (t.includes("vendor") && (t.includes("breach") || t.includes("terms") || t.includes("sla"))) return "capability"
  if (t.includes("rework") || t.includes("loop") || t.includes("amend")) return "rework"
  if (t.includes("automat")) return "automate"
  if (t.includes("review") || t.includes("outlier") || t.includes("audit")) return "review"
  if (t.includes("improve") || t.includes("reduce") || t.includes("first")) return "improve"
  if (t.includes("bottleneck") || t.includes("slow") || t.includes("delay") || t.includes("wait")) return "bottleneck"
  return "generic"
}

export function buildReport(question: string, evidenceLabel?: string): AgentReport {
  const intent = classifyQuestion(question)
  const ev = evidenceLabel ? `Selected evidence: ${evidenceLabel}` : "Scope: full process (all 1,240 cases)"

  const reports: Record<ReportIntent, Omit<AgentReport, "question">> = {
    bottleneck: {
      finding: "The dominant delay is the wait between Match Invoice and Approve Invoice, not any single processing step.",
      evidence: [ev, "Match Invoice → Approve Invoice: median wait 2.0 days, 1,180 cases", "Match Invoice processing: median 2.0h across 1,560 events", "This transition accounts for ~34% of end-to-end case time"],
      likely_cause: "Matched invoices queue for a manual approval that is only reviewed in periodic batches, so they idle even when the match is clean.",
      impact: "Roughly 1.5–2.0 days of avoidable cycle time on ~1,180 cases per period, delaying payments and early-payment discounts.",
      recommendation: "Introduce a reminder when a matched invoice waits over 48 hours, and pilot auto-approval for clean low-value matches.",
      automation_opportunity: "Clean 3-way matches under a value threshold can skip manual approval entirely.",
      safety_note: "Any reminder or auto-approval runs in simulation only until reviewed and approved; no ERP writes or emails are sent.",
      next_step: "Review the proposed reminder simulation in the Actions screen.",
      linked_action_id: "act_reminder_match",
    },
    rework: {
      finding: "Two rework loops inflate cycle time: PO amendments after a mismatch, and manager re-reviews after approval.",
      evidence: [ev, "Match Invoice → Create PO (rework): 180 cases, 4-day median", "Approve Invoice → Match Invoice (rework): 140 cases", "Variants 'PO amended' and 'Manager re-review' are non-conformant"],
      likely_cause: "Price/quantity mismatches force PO amendments, while high-value invoices are returned for a second approval after the fact.",
      impact: "Rework cases run 2–2.5x the median duration (up to 26.8 days vs 12.6 days on the happy path).",
      recommendation: "Tighten PO accuracy at creation and route high-value requisitions to a senior approver up front.",
      automation_opportunity: "A routing rule can pre-empt the manager re-review loop for high-value cases.",
      safety_note: "The routing rule is proposed as a simulation only and requires explicit approval before any change.",
      next_step: "Review the high-value routing rule in the Actions screen.",
      linked_action_id: "act_routing",
    },
    improve: {
      finding: "The highest-leverage improvement is the Match-to-Approve wait, followed by PO amendment rework.",
      evidence: [ev, "Match → Approve wait: 2.0 days on 1,180 cases", "PO amendment loop: 180 cases at 4-day median", "Approve → Pay wait: 3.0 days on 1,240 cases"],
      likely_cause: "Delays are concentrated in manual approval queues and downstream payment batching rather than in the work itself.",
      impact: "Addressing the top two items targets ~40% of avoidable end-to-end time.",
      recommendation: "Sequence the work: (1) reminders on stalled matches, (2) auto-approve clean low-value invoices, (3) senior routing for high-value POs.",
      automation_opportunity: "Reminders and low-value auto-approval are low-risk and can be piloted first.",
      safety_note: "All improvements are simulated and approval-gated; nothing executes against production systems.",
      next_step: "Open the Actions screen to approve the first simulation.",
      linked_action_id: "act_reminder_match",
    },
    automate: {
      finding: "Clean, low-value 3-way matches are strong candidates for safe automation.",
      evidence: [ev, "Standard 3-way match variant: 58.1% of cases", "No observed rejections under $1,000", "Approve Invoice adds a 1.0h step with little exception risk here"],
      likely_cause: "Reviewers spend time rubber-stamping invoices that already passed an automated match.",
      impact: "Auto-approval could remove a manual step from ~22% of cases without touching exceptions.",
      recommendation: "Pilot auto-approval for clean matches under $1,000 while keeping all mismatches and high-value cases manual.",
      automation_opportunity: "This is the clearest automation candidate; reminders are a lower-risk second option.",
      safety_note: "Auto-approval is simulation-only; it will not post payments or modify the ERP until explicitly approved.",
      next_step: "Review the auto-approval candidate in the Actions screen.",
      linked_action_id: "act_autoapprove",
    },
    review: {
      finding: "A small set of control-exception cases warrants human review.",
      evidence: [ev, "40 cases with no Receive Goods event", "140 cases with a manager re-review loop", "12 events with out-of-order timestamps"],
      likely_cause: "Skipped goods receipts suggest off-process (maverick) buying; re-review loops cluster in high-value cases.",
      impact: "These cases bypass or weaken the 3-way match control and carry the most audit risk.",
      recommendation: "Compile a review list of the 40 no-goods-receipt cases and inspect the re-review cluster separately.",
      automation_opportunity: "A recurring case-review list can be generated automatically each period.",
      safety_note: "The review list only surfaces cases for people; it takes no action on them.",
      next_step: "Review the case-review list proposal in the Actions screen.",
      linked_action_id: "act_review",
    },
    capability: {
      finding: "This question needs vendor-level SLA data the current tools do not compute.",
      evidence: [ev, "Waiting times are available per transition", "Vendor is present as an event attribute", "No join exists between cases and vendor payment-term SLAs"],
      likely_cause: "The current toolset measures transition timing but has no vendor-SLA comparison capability.",
      impact: "Vendor-level breach patterns cannot be quantified without a new analysis capability.",
      recommendation: "Approve a scoped new capability that ranks vendors by payment-term breach frequency and severity.",
      automation_opportunity: "Once built, breach detection can run each period and feed the reminder logic.",
      safety_note: "Implementation remains gated by validation and sandboxing before any use.",
      next_step: "Review the suggested new capability in the Actions screen.",
      has_tool_proposal: true,
    },
    generic: {
      finding: "The process is largely conformant, with delays concentrated in approval and payment waits.",
      evidence: [ev, "58.1% of cases follow the standard 3-way match", "Largest waits: Match→Approve (2d) and Approve→Pay (3d)", "Rework affects ~26% of cases"],
      likely_cause: "Most time is spent waiting in manual queues rather than in active work.",
      impact: "End-to-end median is 14.2 days; the top waits explain the bulk of it.",
      recommendation: "Focus first on the Match→Approve wait, then on rework reduction.",
      automation_opportunity: "Reminders and low-value auto-approval are the safest starting points.",
      safety_note: "All proposed actions are simulation-only and approval-gated.",
      next_step: "Ask a more specific question or select an activity, transition, or case for grounded analysis.",
    },
  }

  return { question, ...reports[intent] }
}

// suggested prompts by context
export const globalPrompts = [
  "What are the main bottlenecks?",
  "Where does rework appear?",
  "Which steps should we improve first?",
  "What could be safely automated?",
  "Which cases should be reviewed?",
]

export const nodePrompts = (label: string) => [
  `Why is ${label} important?`,
  `Is ${label} a bottleneck?`,
  `What improvement actions are possible at ${label}?`,
  `Should ${label} be automated?`,
]

export const edgePrompts = (from: string, to: string) => [
  `Why is ${from} → ${to} slow?`,
  `What causes delay between ${from} and ${to}?`,
  `How can we reduce waiting time here?`,
]

export const casePrompts = [
  "Why is this case slow?",
  "Is this case an outlier?",
  "What happened before the delay?",
  "Should this case be reviewed?",
]

// ---------------------------------------------------------------------------
// Artifacts
// ---------------------------------------------------------------------------

export type Artifact = {
  name: string
  kind: "run" | "result" | "events" | "csv" | "image" | "continuation" | "approval"
  size: string
  updated: string
  description: string
}

export const artifacts: Artifact[] = [
  { name: "run.json", kind: "run", size: "2.4 KB", updated: "just now", description: "Agent run metadata: question, scope, tool calls, lifecycle status." },
  { name: "result.json", kind: "result", size: "6.1 KB", updated: "just now", description: "Structured analysis result with finding, evidence, and recommendation." },
  { name: "events.jsonl", kind: "events", size: "48.3 KB", updated: "1m ago", description: "Per-step agent event stream (evidence collected, checks run)." },
  { name: "process_map.csv", kind: "csv", size: "3.2 KB", updated: "12m ago", description: "Nodes and edges with counts and waiting times." },
  { name: "log_profile.csv", kind: "csv", size: "1.1 KB", updated: "12m ago", description: "Case, event, and activity summary statistics." },
  { name: "process_map.png", kind: "image", size: "184 KB", updated: "12m ago", description: "Rendered process map snapshot at time of analysis." },
  { name: "continuation.json", kind: "continuation", size: "0.8 KB", updated: "just now", description: "Follow-up actions proposed by the agent for approval." },
  { name: "approvals.json", kind: "approval", size: "1.5 KB", updated: "just now", description: "Audit trail of user approve / reject / skip decisions." },
]

// ---------------------------------------------------------------------------
// Formatting helpers
// ---------------------------------------------------------------------------

export function formatDuration(seconds: number): string {
  if (seconds <= 0) return "—"
  if (seconds < 60) return `${seconds}s`
  if (seconds < 3600) return `${Math.round(seconds / 60)}m`
  if (seconds < 86400) return `${(seconds / 3600).toFixed(seconds < 36000 ? 1 : 0)}h`
  return `${(seconds / 86400).toFixed(seconds < 864000 ? 1 : 0)}d`
}

export function formatCount(n: number): string {
  return n.toLocaleString()
}
