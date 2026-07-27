# Design System Tokens

> Implementation binding: extend the existing
> `src/frontend/src/styles.css` first. Split token files only when the existing
> file becomes harder to maintain after Process Story is implemented; do not
> create a new styling framework.

## 1. Visual direction

Keywords:

- calm;
- legible;
- evidence-oriented;
- map-like;
- spacious;
- precise;
- non-technical;
- restrained personality.

Avoid:

- card inside card;
- default dashboard KPI grids;
- excessive gradients;
- glassmorphism;
- neon AI styling;
- thick shadows;
- every state using saturated color;
- tiny inspector tables;
- multiple nested scrollbars.

---

## 2. Typography

### Font stack

```css
--font-sans:
  "Inter",
  "Pretendard",
  "Noto Sans KR",
  ui-sans-serif,
  system-ui,
  -apple-system,
  BlinkMacSystemFont,
  "Segoe UI",
  sans-serif;

--font-mono:
  "JetBrains Mono",
  "SFMono-Regular",
  Consolas,
  "Liberation Mono",
  monospace;
```

Do not bundle or redistribute font files in the repository unless licensing and package policy are separately approved. Use web/package loading or system fallback.

### Type scale

| Token | Size / line-height | Weight | Use |
|---|---|---:|---|
| `display-sm` | 32 / 40 | 650 | Empty-state or first-result headline |
| `heading-xl` | 28 / 36 | 650 | Process title |
| `heading-lg` | 24 / 32 | 650 | Major section |
| `heading-md` | 20 / 28 | 620 | Drawer title, priority finding |
| `heading-sm` | 17 / 24 | 620 | Stage and finding title |
| `body-lg` | 16 / 26 | 400 | Main explanatory copy |
| `body-md` | 14 / 22 | 400 | Default UI copy |
| `body-sm` | 13 / 20 | 400 | Secondary information |
| `label-md` | 14 / 20 | 560 | Buttons, tabs, form labels |
| `label-sm` | 12 / 16 | 560 | Metadata, badges |
| `code-sm` | 12 / 18 | 450 | Field names, source data |

Rules:

- body text minimum: `14px` desktop, `14px` mobile;
- metadata minimum: `12px`;
- do not use all caps for navigation;
- numeric values use tabular figures;
- line length for explanatory text: `45–75` characters where possible.

---

## 3. Color tokens

### Neutral foundation

```css
:root {
  --color-canvas: #F5F7FA;
  --color-surface: #FFFFFF;
  --color-surface-raised: #FFFFFF;
  --color-surface-subtle: #F8FAFC;
  --color-surface-selected: #EEF4FF;

  --color-text-strong: #172033;
  --color-text: #344054;
  --color-text-muted: #667085;
  --color-text-faint: #98A2B3;
  --color-text-inverse: #FFFFFF;

  --color-border: #D9E1EA;
  --color-border-subtle: #E8EDF3;
  --color-border-strong: #AAB7C6;
}
```

### Traceory brand blue

```css
:root {
  --color-primary-50: #EEF5FF;
  --color-primary-100: #DCEAFF;
  --color-primary-200: #BBD5FF;
  --color-primary-300: #8CB8FF;
  --color-primary-400: #5B95F5;
  --color-primary-500: #3478E5;
  --color-primary-600: #255FC4;
  --color-primary-700: #204FA0;
  --color-primary-800: #1E447F;
  --color-primary-900: #1D3A68;

  --color-primary: var(--color-primary-600);
  --color-primary-hover: var(--color-primary-700);
  --color-primary-active: var(--color-primary-800);
  --color-primary-subtle: var(--color-primary-50);
}
```

### Semantic colors

```css
:root {
  --color-success: #16825D;
  --color-success-subtle: #EAF8F2;

  --color-warning: #C76612;
  --color-warning-subtle: #FFF4E8;

  --color-danger: #C83C32;
  --color-danger-subtle: #FDEDEC;

  --color-info: #3478E5;
  --color-info-subtle: #EEF5FF;

  --color-focus: #2F6FED;
}
```

### Process encoding

Color must never be the only signal.

| Meaning | Line/node color | Companion signal |
|---|---|---|
| Normal | `--color-primary-500` | neutral icon and label |
| Selected | `--color-primary-700` | 2px focus ring, stronger label |
| Delay | `--color-warning` | clock icon + “Long wait” |
| Incomplete / missing | `--color-danger` | broken-path icon + text |
| Rework | `#8B5CF6` | loop icon + “Repeated” |
| Uncertain | `--color-text-muted` | dashed border + confidence label |
| Muted context | `#B8C3CF` | 45–60% opacity |

Do not color an entire screen red or orange. Semantic color highlights the relevant stage, transition, badge, and evidence marker.

---

## 4. Spacing

Base unit: `4px`.

```css
--space-0: 0;
--space-1: 4px;
--space-2: 8px;
--space-3: 12px;
--space-4: 16px;
--space-5: 20px;
--space-6: 24px;
--space-8: 32px;
--space-10: 40px;
--space-12: 48px;
--space-16: 64px;
--space-20: 80px;
```

Typical usage:

- icon to label: `8px`;
- label to supporting copy: `4px`;
- component internal padding: `12–16px`;
- section gap: `24–32px`;
- major region gap: `40–48px`.

---

## 5. Radius

```css
--radius-sm: 6px;
--radius-md: 10px;
--radius-lg: 14px;
--radius-xl: 18px;
--radius-pill: 999px;
```

Usage:

- buttons and inputs: `10px`;
- stage nodes: `14px`;
- drawers/sheets: `18px` on exposed corners;
- small badges: pill;
- source cells: `6px`.

Avoid rounding every container. Large page regions may be unboxed.

---

## 6. Borders and elevation

```css
--shadow-xs: 0 1px 2px rgba(16, 24, 40, 0.06);
--shadow-sm: 0 4px 12px rgba(16, 24, 40, 0.08);
--shadow-md: 0 12px 30px rgba(16, 24, 40, 0.12);
```

Rules:

- default panels use a border, not a shadow;
- stage nodes use `shadow-xs`;
- floating menus use `shadow-sm`;
- modal/sheet uses `shadow-md`;
- no shadow on every card.

---

## 7. Iconography

- Default icon size: `18px`
- Navigation icon: `20px`
- Stage icon: `20px`
- Finding icon: `18px`
- Touch-target container: minimum `44 × 44px`
- Stroke width: visually consistent around `1.75–2px`

Use simple outlined icons. Do not mix multiple icon families.

Suggested semantic icons:

- stage: domain-specific simple icon;
- delay: clock;
- rework: rotate/loop;
- incomplete: broken link or alert triangle;
- evidence: document/search;
- case: item/list;
- source row: table;
- ask: sparkle plus message, used sparingly.

---

## 8. Control sizes

| Control | Height | Horizontal padding |
|---|---:|---:|
| Small button | 32 | 12 |
| Default button | 40 | 16 |
| Large primary | 48 | 20 |
| Input | 40 | 12 |
| Ask composer | min 48, max 144 | 14 |
| Segmented control | 36 | 4 outer / 12 item |
| Badge | 24 | 8 |
| Icon button | 40 × 40 | — |

Primary action per region: maximum one solid button.

---

## 9. CSS token implementation

Create a dedicated token layer, for example:

```text
src/frontend/src/styles/tokens.css
src/frontend/src/styles/base.css
src/frontend/src/styles/components.css
```

Existing `src/frontend/src/styles.css` may import these during migration.

Do not encode design values repeatedly in JSX or component-local inline styles.
