# Traceory Product Principles

This document is the product constitution. Detailed implementation direction
lives in `docs/master_plan/`, especially
`01_PRODUCT_AND_UX_CONTRACT.md`.

## Product promise

Traceory helps people who manage work in spreadsheets understand how their
process actually flows, where it struggles, and what evidence supports that
conclusion.

The product is designed for users without ERP, process-mining, programming,
or data-engineering expertise.

## Non-negotiable principles

1. **Process first.** Show the process and its story before technical metrics,
   tables, tools, or Agent internals.
2. **Plain language.** Use business language a spreadsheet user can
   understand without training.
3. **Evidence grounded.** Every observed finding must resolve to deterministic
   event-log evidence.
4. **Useful without AI.** Import, mapping, process discovery, cases, variants,
   and core findings must work without an API key.
5. **Agent in context.** The Agent explains selected process evidence; it does
   not replace the process experience.
6. **Facts are deterministic.** LLMs may label, explain, and propose. They do
   not calculate metrics, select affected cases, rank findings, or invent
   relationships and SLAs.
7. **Progressive disclosure.** Start simple, then reveal findings, cases,
   events, and source rows as the user asks for detail.
8. **Safety is visible.** Actions remain approval-gated and simulation-only.
   Generated analysis code remains read-only, validated, and sandboxed.
9. **Reuse before expansion.** Extend the existing Journey, runtime, cache,
   storage, and advanced Workbench rather than building parallel systems.

## Feature Admission Test

Before accepting a product, frontend, backend, Agent, or roadmap change, answer:

1. Does it help the target user understand or improve a real process?
2. Is it understandable without process-mining or programming knowledge?
3. Does it preserve deterministic evidence and source traceability?
4. Does the basic value remain available without AI?
5. Can it reuse an existing capability instead of adding another system?
6. Does it avoid exposing technical complexity as a primary workflow?
7. Does it preserve simulation-only and sandbox safety boundaries?

A change that fails any question is rejected or redesigned unless the owner
explicitly approves a product-direction change.

## Change control

Ordinary feature work must not amend these principles. A conflicting request
must be identified before implementation, with an aligned alternative offered
first.
