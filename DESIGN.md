---
name: Traceory
description: A bright evidence workbench for understanding spreadsheet-based operations.
colors:
  workbench-ground: "#eef1f4"
  paper: "#ffffff"
  paper-soft: "#f8fafc"
  border: "#d7dde6"
  border-soft: "#e5e9ef"
  ink: "#202733"
  ink-muted: "#697386"
  trace-blue: "#1554a8"
  trace-blue-soft: "#dfeeff"
  success: "#166534"
  warning: "#92400e"
  danger: "#991b1b"
typography:
  headline:
    fontFamily: "Inter, ui-sans-serif, system-ui, sans-serif"
    fontSize: "clamp(1.75rem, 2.5vw, 2.5rem)"
    fontWeight: 700
    lineHeight: 1.15
  title:
    fontFamily: "Inter, ui-sans-serif, system-ui, sans-serif"
    fontSize: "1.25rem"
    fontWeight: 700
    lineHeight: 1.3
  body:
    fontFamily: "Inter, ui-sans-serif, system-ui, sans-serif"
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.5
  label:
    fontFamily: "Inter, ui-sans-serif, system-ui, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 700
    lineHeight: 1.25
rounded:
  sm: "6px"
  md: "10px"
  lg: "12px"
spacing:
  xs: "6px"
  sm: "10px"
  md: "14px"
  lg: "18px"
components:
  button-primary:
    backgroundColor: "{colors.trace-blue}"
    textColor: "{colors.paper}"
    rounded: "{rounded.sm}"
    padding: "10px 14px"
    height: "44px"
  button-secondary:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    rounded: "{rounded.sm}"
    padding: "10px 14px"
    height: "44px"
  input:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    rounded: "{rounded.sm}"
    padding: "9px 10px"
  work-ticket:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    rounded: "{rounded.lg}"
    padding: "24px"
---

# Design System: Traceory

## Overview

**Creative North Star: "The Evidence Work Ticket"**

Traceory feels like a bright, calm workbench where each analysis is a tangible ticket that moves from file to problem, evidence, and next action. The interface is friendly to older, nontechnical operators: large controls, plain labels, generous separation, and a cool daylight palette take priority over dense dashboard conventions.

Brand character comes from the real Traceory mark, pale blue navigation, crisp white working surfaces, and restrained blue ticket accents. Evidence, interpretation, and action stay visually distinct without becoming three competing visual systems.

**Key Characteristics:**

- Bright cool-blue shell with white evidence surfaces.
- Work-ticket framing for the current problem and next action.
- Large readable controls and a 44px interaction floor.
- Progressive disclosure for process detail and technical evidence.
- Lucide outline icons with consistent stroke weight.

## Colors

The palette uses cool paper neutrals and one dependable blue voice, with semantic green, amber, and red reserved for state.

### Primary

- **Trace Blue:** Primary actions, active navigation, focus, and the ticket spine.
- **Trace Blue Soft:** Selected rows and quiet emphasis behind blue text.

### Neutral

- **Workbench Ground:** The page ground separating the rail and working surfaces.
- **Paper / Paper Soft:** Main cards, forms, and recessed evidence areas.
- **Ink / Muted Ink:** Primary reading text and supporting explanations.
- **Border / Soft Border:** Structure without heavy elevation.

### Named Rules

**The One Blue Voice Rule.** Blue identifies navigation, action, or selected evidence; it is not decorative filler.

**The State Needs Words Rule.** Success, warning, and danger always include a readable label or icon and never rely on color alone.

## Typography

**Display Font:** Inter with the operating-system sans-serif stack
**Body Font:** Inter with the operating-system sans-serif stack

**Character:** Direct and highly legible. Weight and spacing establish hierarchy; ornamental type is intentionally absent from the operating interface.

### Hierarchy

- **Headline:** Bold, compact business problem or page title; allow wrapping.
- **Title:** Card and section headings that support scanning.
- **Body:** Regular reading copy with a comfortable line height and restrained measure.
- **Label:** Bold control, metadata, and status labels; avoid body copy below 14px.

**The Business Question First Rule.** The strongest type belongs to the problem or next action, not an internal product category.

## Layout

The supported baseline is a Windows desktop at 1366×768 or larger. A pale navigation rail anchors the left edge while the header and one scrollable main region occupy the remaining space. Home uses a broad problem ticket with a narrower file summary column; Process uses the finding and action as the primary column and affected items as supporting evidence. Settings collapses to one column when the post-rail workspace becomes constrained.

Spacing follows the extracted 6/10/14/18px rhythm, expanding to 24–32px between major sections. Layouts must remain operable at 125–150% display scaling and browser zoom without horizontal page scrolling.

## Elevation & Depth

The system is flat by default. Borders and subtle tonal changes separate working layers; low ambient shadows are reserved for primary tickets, menus, and modal surfaces.

**The Evidence Above Decoration Rule.** A border or shadow must clarify containment, selection, or focus. It never substitutes for content.

## Shapes

Controls use gently rounded 6px corners. Cards and tickets use 10–12px corners. Pills are reserved for compact status and metadata, not ordinary buttons or containers.

## Components

### Buttons

- **Primary:** Trace Blue surface, white label, 44px minimum height.
- **Secondary:** White surface, visible border, dark label.
- **Focus:** A visible blue outline outside the component bounds.

### Inputs / Fields

- **Style:** White surface, quiet border, persistent label, 6px corners.
- **Focus:** Blue outline with no layout shift.
- **Error / Disabled:** Semantic label and state; disabled controls remain readable.

### Navigation

- **Style:** Pale-blue rail, icon plus text, white active ticket, and a persistent primary-navigation landmark.
- **Adaptive behavior:** Header labels may collapse to accessible icon controls, but primary destinations remain reachable.

### Evidence Work Ticket

The current problem leads with one decisive title, one observed fact, and one next action. Supporting calculations, affected items, and source rows unfold below or alongside it.

## Do's and Don'ts

### Do:

- **Do** use the real Traceory logo and Lucide icons.
- **Do** keep primary workflow language understandable without analytics knowledge.
- **Do** keep observed facts, inference, and recommended action visibly distinct.
- **Do** preserve 44px controls, visible focus, text wrapping, and zoom-safe layouts.

### Don't:

- **Don't** expose internal terms such as case, event log, or raw boolean field values in the primary workflow.
- **Don't** replace the main business problem with a generic KPI dashboard.
- **Don't** use warm paper textures, dark rails, gradients, emoji icons, or decorative charts.
- **Don't** add a new visual pattern when the ticket, surface, or disclosure patterns already cover the need.
