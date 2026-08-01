# Motion, Accessibility, and Responsive Behavior

> Implementation binding: accessibility requirements are release gates.
> Decorative motion and exact transitions are optional until the static,
> keyboard-accessible flow works. Current launch languages are English and
> German; Korean is a layout-tolerance target, not a launch requirement.

## 1. Motion principles

Motion explains state and spatial relationship. It must not decorate every interaction.

Durations:

```css
--motion-fast: 120ms;
--motion-base: 180ms;
--motion-slow: 260ms;
```

Easing:

```css
--ease-standard: cubic-bezier(0.2, 0, 0, 1);
--ease-enter: cubic-bezier(0, 0, 0, 1);
--ease-exit: cubic-bezier(0.4, 0, 1, 1);
```

---

## 2. Required animations

### Story reveal

- stages fade/translate by maximum `8px`;
- stagger maximum `35ms`;
- entire reveal under `450ms`;
- findings appear after stage layout stabilizes.

### Selection

- stage border/background transition: `120–180ms`;
- connected path emphasis: `180ms`;
- unrelated elements reduce opacity, not disappear.

### Drawer

- desktop: translate from right, `220–260ms`;
- mobile bottom sheet: translate from bottom, `240–300ms`;
- focus moves into panel after opening;
- focus returns to trigger after close.

### Loading

Use skeleton shimmer only if it respects reduced motion. Prefer subtle opacity pulse.

---

## 3. Reduced motion

For:

```css
@media (prefers-reduced-motion: reduce)
```

- disable stage stagger;
- remove translate animation;
- reduce drawer transition to simple opacity or instant state;
- no moving gradients;
- preserve state feedback through color/border/text.

---

## 4. Accessibility requirements

Target: WCAG 2.2 AA.

### Contrast

- body text: minimum 4.5:1;
- large text: 3:1;
- component boundaries/focus: 3:1 against adjacent colors;
- semantic color always paired with icon/text/pattern.

### Focus

- visible focus ring on every interactive element;
- no focus trap outside modal/sheet;
- opening panel moves focus to heading or first control;
- closing returns focus.

### Semantics

- process stages may use a list with buttons;
- process relationship description is available in text;
- canvas must have an alternative structured summary;
- findings use headings in logical order;
- status updates use polite live regions;
- errors use assertive only when blocking.

### Screen-reader process summary

Provide a text representation:

```text
Order received, then Payment, then Warehouse handling, then Shipment.
Five orders continued to Customer inquiry after shipment.
The longest typical wait occurs at Warehouse handling.
```

Do not require SVG exploration to understand the process.

---

## 5. Responsive breakpoints

```css
--breakpoint-sm: 640px;
--breakpoint-md: 768px;
--breakpoint-lg: 1024px;
--breakpoint-xl: 1280px;
--breakpoint-2xl: 1536px;
```

### ≥1280

- nav rail;
- process canvas;
- two-column findings + Ask;
- drawer overlays from right.

### 1024–1279

- Ask collapsible or below findings;
- drawer width 420;
- stage nodes remain full size.

### 768–1023

- stage nodes width 160;
- connected vertical route;
- findings single column;
- Ask below or sheet;
- compact nav.

### <768

- bottom nav;
- stage nodes use the available content width;
- process direction remains visible in a vertical route;
- full-screen progressive details;
- tables become lists;
- minimum touch target 44px;
- no hover-only behavior.

---

## 6. Zoom and browser scaling

The UI must remain functional at:

- browser zoom 200%;
- viewport width 320 CSS px;
- enlarged text.

Do not use fixed heights that clip headings or findings.

---

## 7. Localization

Layouts must tolerate:

- English;
- Korean;
- German.

Assume translated strings may be 30–50% longer.

Rules:

- buttons may grow horizontally;
- headings wrap;
- stage node title may use two lines;
- do not truncate essential finding text;
- use locale-aware date and duration formatting;
- raw source values remain unchanged.

---

## 8. Accessibility test checklist

- keyboard-only upload;
- keyboard-only stage selection;
- open/close drawer;
- navigate finding → case → source;
- ask a question;
- respond to an approval;
- screen-reader process summary;
- high-contrast and forced-colors sanity check;
- reduced-motion check;
- 200% zoom.
