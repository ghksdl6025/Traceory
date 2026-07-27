# Small Shop Multi-File Demo

This fixture represents a small online shop that manages work with separate
Excel files instead of an ERP system.

The owner does not know process-mining terminology. They only know that some
orders are late, customers complain, and information is spread across files.

## Files

| File | What the owner calls it | Main reference |
| --- | --- | --- |
| `01_orders.xlsx` | Order list | `Order No` |
| `02_payments.xlsx` | Payment history | `Order Reference` |
| `03_warehouse.xlsx` | Packing sheet | `Sales Order` |
| `04_shipments.xlsx` | Courier export | `Customer Order` |
| `05_customer_service.xlsx` | Customer inquiries | `Related Order` |

The reference columns deliberately have different names. The app should
suggest that they describe the same order, then ask the user to confirm.

## Novice User Scenario

**User:** Mina runs a small online shop. She exports spreadsheets from her
store, payment provider, packing sheet, courier portal, and support mailbox.
She has never used BPM or process mining software.

1. Mina drops all five files into Traceory.
2. Traceory describes each file in plain language.
3. Traceory asks: "Should one order be treated as one journey?"
4. Traceory suggests the five order-reference columns above and shows match
   quality, unmatched rows, duplicate references, and one-to-many matches.
5. Mina confirms the suggestion without writing a query or formula.
6. Traceory builds an order journey and explains missing or ambiguous links.
7. Mina asks ordinary questions:
   - Why do paid orders ship late?
   - Which orders needed packing work twice?
   - Are late deliveries causing more customer inquiries?
   - Where do orders stop before delivery?

## Different Valid Process Views

The same source files can answer different questions:

| View | Case meaning | Files used | Expected focus |
| --- | --- | --- | --- |
| Order journey | One customer order | All files | Order to payment, packing, delivery, and inquiry |
| Payment collection | One order | Orders + payments | Failed attempts and time to successful payment |
| Fulfilment | One order | Orders + warehouse + shipments | Repacking, split shipments, and delivery delay |
| Customer issue | One support ticket | Customer service + orders + shipments | Complaint handling after late or failed delivery |

The app must not silently choose `Customer ID` as the case identifier. One
customer can place several orders, so that choice merges unrelated journeys.

## Deliberate Data Problems

- Payment history contains failed attempts before success.
- Some orders have no successful payment.
- Some orders are packed more than once.
- One order is split across two shipments.
- Some shipments are late or have no delivery timestamp.
- Some customer inquiries have no matching order.
- One order reference contains a typo.
- One customer appears in several orders.

These are test conditions, not data-generation mistakes.

## Acceptance Checks

The application should:

- explain files before asking for process-mining fields;
- suggest joins with evidence instead of joining only by similar column names;
- show unmatched and one-to-many relationships before confirmation;
- let the user choose the business question and case meaning;
- keep source rows traceable after joining;
- avoid requiring SQL, PQL, BPMN, or process-mining vocabulary.

Developer ground truth is stored in `expected_relationships.json`.
