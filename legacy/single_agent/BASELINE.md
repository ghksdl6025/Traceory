# Process Agent Baseline

This file defines the expected behavior of the current process investigation agent.

The goal is not to make the agent perfect yet.  
The goal is to define a baseline before refactoring and orchestration.

---

## Available Evidence Sources

### Event Log Evidence

The agent can use:

- activity frequencies
- case durations
- average waiting times between directly-following activities
- transition discovery by keyword
- per-case waiting times for a selected transition

### Process Documentation Evidence

The agent can use:

- SLA descriptions
- policy statements
- possible delay causes
- recommended investigation guidelines

---

## Expected Tool Behavior

| User Question | Required Event Log Evidence | Required Documentation Evidence | Expected Behavior |
|---|---|---|---|
| Which transition seems to be the biggest bottleneck? | Yes | Optional | Use average waiting times and identify the transition with the highest average delay. |
| Is the approval step taking too long? | Yes | Yes | Identify approval-related transition candidates, compute per-case waiting times, retrieve approval SLA documentation, and compare observed waiting times against the documented SLA. |
| What should I check next? | Yes | Yes | Use previous context if available, retrieve documentation, and recommend next checks grounded in both event-log evidence and policy/SOP guidance. |
| What does the policy say about shipment delays? | No | Yes | Retrieve shipment-related documentation and answer based on the documentation only. |
| Is invoice sending delayed? | Yes | Yes | Identify invoice-related transition, compute waiting time, retrieve invoice policy/SLA, and compare observed values against documentation. |
| Which cases are slow? | Yes | Optional | Use case duration tool and identify cases with long throughput time. |
| Where is the process spending most time? | Yes | Optional | Use average waiting times between activities and identify the largest delay transition. |

---

## Expected Clarification Behavior

The agent should ask a clarification question when multiple interpretations are plausible.

Example:

User:
> Is the approval step taking too long?

If both of the following are found:

1. Create Order -> Approve Order
2. Approve Order -> Ship Goods

Then the agent may ask:

> Do you mean the time to obtain approval, or the time after approval before shipment?

However, if one transition is clearly the intended interpretation, the agent may proceed and state its assumption.

Example:

> I interpret "approval step" as Create Order -> Approve Order.

---

## Expected Documentation Behavior

Documentation retrieval is mandatory for questions involving:

- too long
- delayed
- slow
- SLA
- policy
- compliant
- violation
- what should I check next
- why

The agent should not say:

> I can retrieve documentation if you want.

Instead, it should retrieve documentation before answering when documentation is required.

---

## Expected Evidence Format

Every answer should include explicit evidence items.

Event-log evidence should use:

```text
[event_log | source name] metric: value