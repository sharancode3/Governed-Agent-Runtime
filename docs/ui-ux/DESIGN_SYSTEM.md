# PS1 Design System

**Status:** User-selected and adopted (updated for adaptive surfaces, dark/light/system themes, and user preferences)  
**Version:** 0.3  
**Reference:** User-provided `LearnNova/docs/12-ui-ux-design-system.md`  
**Applies to:** PS1 workspace UI (`web/`)

## 1. Visual intent

Use an open, near-white workspace with tightly set dark headings and electric-blue actions. Keep reading surfaces quiet, use pale shared fields and rounded white panels, and reserve dark passages for meaningful emphasis. Forms and operational task views prioritize reading and completion. The product should feel calm, useful, and structured.

No fabricated performance scores, endorsements, agent counts, savings, or reliability outcomes. Product diagrams explain real system behavior; they do not decorate empty states with implied capabilities.

## 2. Adoption boundary

The user selected the LearnNova design-system document as the visual reference for PS1. Adopt its visual tokens, typography, layout rhythm, component rules, responsive breakpoints, restrained motion, and accessibility contract. Adapt the persistent workspace navigation pattern to a PS1 operations console.

Do not import LearnNova-specific learning routes, curriculum/setup logic, study activities, progress semantics, feature owners, or student-data requirements. PS1 routes and labels are defined by [`UI_UX_SPEC.md`](UI_UX_SPEC.md).

## 3. Authoritative tokens

Define these once in the shared CSS foundation. Feature modules must not introduce arbitrary palette, typography, spacing, border, or motion values. Centrally derived semantic tokens may be added when needed; they may not replace or silently override the values below.

| Token | Value |
|---|---|
| `--dp-color-ground` | `#fcfcfd` |
| `--dp-color-ink` | `#16191f` |
| `--dp-color-ink-secondary` | `#454c58` |
| `--dp-color-ground-muted` | `#f3f4f6` |
| `--dp-color-rule` | `#dde0e6` |
| `--dp-color-accent` | `#074ce0` |
| `--dp-color-field` | `#16191f` |
| `--dp-color-on-field` | `#fcfcfd` |
| `--dp-color-on-field-secondary` | `#d0d4dd` |
| `--dp-color-panel` | `#ffffff` |
| `--dp-color-on-accent` | `#ffffff` |
| `--dp-typography-fallback` | `sans-serif` |
| `--dp-typography-body` | `16px` |
| `--dp-typography-interface` | `15px` |
| `--dp-typography-small` | `14px` |
| `--dp-typography-metadata` | `13px` |
| `--dp-typography-label` | `12px` |
| `--dp-typography-body-leading` | `1.6` |
| `--dp-spacing-grid-gap` | `24px` |
| `--dp-radius-panel` | `12px` |
| `--dp-border-hairline` | `1px` |
| `--dp-motion-interaction` | `160ms` |
| `--dp-motion-easing` | `ease-out` |

### 3.1 Derived elevation, dark theme & device-adaptive fluid tokens

To preserve crisp surface separation and high contrast across light/dark themes and screen sizes while honoring the baseline tokens above:

- **Surface elevation (light mode):** `--dp-color-canvas` (`#f4f6fa`) creates a subtle architectural canvas behind `--dp-color-panel` (`#ffffff`) panels, paired with layered elevation `--dp-shadow-card` and `--dp-shadow-toolbar`.
- **Dark theme (`[data-theme="dark"]`):** Deep neutral slate canvas (`--dp-color-canvas: #0b0e14`, `--dp-color-ground: #0e1118`, `--dp-color-panel: #151a24`, `--dp-color-ground-muted: #1c2230`, `--dp-color-rule: #283042`), accessible high-contrast ink (`--dp-color-ink: #f2f5fa`, `--dp-color-ink-secondary: #b6c0d2`), text-link accent `--dp-color-accent: #6894ff`, and solid primary button background `--dp-color-btn-primary-bg: #1e56e8` with `#ffffff` ink (ensuring >= 4.5:1 WCAG AA contrast across text, buttons, inputs, and status badges).
- **Device-adaptive fluid rhythm:** `--dp-gutter-fluid: clamp(16px, 3vw, 40px)`, `--dp-gap-fluid: clamp(14px, 2.2vw, 24px)`, and `--dp-panel-pad-fluid: clamp(14px, 2vw, 22px)` automatically stabilize spacing and gutter proportions across ultrawide, desktop, laptop, tablet, and compact phone viewports, alongside `env(safe-area-inset-*)` edge padding.
- **Density modes (`[data-density="comfortable" | "compact"]`):** Compact mode tightens panel padding, vertical gap, and table cell padding for high-volume triage while preserving `>= 44px` minimum interactive touch targets.

## 4. Typography and content width

- **Host Grotesk:** headings, display copy, and large figures.
- **Instrument Sans:** paragraphs, form labels, controls, tables, and metadata.
- Self-host both fonts using pinned `@fontsource` packages; do not depend on runtime Google Fonts connectivity.
- Display copy is bold with tight tracking and compact line-height. Page headings may scale with `clamp`; form headings must not crowd controls.
- Content maximum width is 1200px. Use desktop gutters around 40px and mobile gutters around 20px.
- Keep introductory copy wider than card descriptions; do not put every paragraph inside a card.

## 5. Surfaces and layout

- Reading ground: `--dp-color-ground` with `--dp-color-ink`.
- Secondary fields: `--dp-color-ground-muted`; use the shared dark field token for high-contrast inputs and its paired foreground tokens.
- Panels: white with 1px rule, 12px radius, and a soft downward shadow.
- Use `--dp-spacing-grid-gap` as the default grid gap. Additional spacing/type tokens may be derived centrally.
- Restrict shadows and gradients to panels and product illustration. Do not apply dark backgrounds to every form or task view.
- Keep the persistent desktop sidebar distinct from page content; on mobile, use an accessible drawer with a clear open/close control and logical focus handling.

## 6. Shared component contract

Feature routes consume components from the shared foundation; they do not create competing primitives.

| Component | Contract |
|---|---|
| `Button` | Primary is electric blue with white label; secondary is pale/outlined; disabled state has a clear reason where needed. |
| `TextField` / `Select` | Shared field tokens, visible label, help/error association, keyboard operation, and inline validation. |
| `Panel` | White surface, 12px radius, fine border, restrained downward shadow. |
| `StatusNotice` | Text and consistent icon; status is never color alone. |
| `EmptyState` | Honest condition, concise purpose, and a useful next action. |
| `RunTimeline` | Ordered server events with timestamps and clear actor/action/outcome labels. |
| `ApprovalReview` | Exact target and material arguments; model summary is clearly secondary. |
| `DataTable` | Responsive behavior, readable state labels, keyboard-accessible row actions. |
| `NavigationSidebar` / `NavigationDrawer` | Persistent desktop workspace navigation with brand emblem and active rail indicator; accessible mobile drawer. |
| `Disclosure` | Use native `<details>` for simple explanatory content. |
| `MetricSummaryStrip` | Compact tabular-numeral summary tiles (`auto-fit`) showing only real counts returned by the active backend response; never fabricated aggregates. |
| `ThemeToggle` & `Settings` | Single-click toolbar theme cycler (`System` / `Light` / `Dark`) synced with `/settings`; client-local `localStorage` preferences only. |

Use a consistent stroke icon set (Lucide in the chosen frontend foundation). Decorative icons/diagram links are hidden from assistive technology; icon-only buttons have an accessible label.

## 7. Interaction and motion

- Primary actions use the shared accent token. Secondary actions use pale/outlined surfaces.
- Minimum touch target is 44px. Focus outlines are visible and not clipped by panels or drawers.
- Hover may change fill and lift by at most 1px; press returns to resting position.
- Use the 160ms `ease-out` interaction token for small state transitions only.
- Respect `prefers-reduced-motion` by removing transitions and transforms.
- No entrance sequence, spinning illustration, animated connection lines, or continuous motion.

## 8. Responsive contract

| Viewport | Behavior |
|---|---|
| 1440px | Full workspace with persistent left sidebar and broad content region. |
| 1050px | Tighten gaps while preserving meaningful columns. |
| 760px | Stack main content and paired prose; sidebar becomes an accessible drawer. |
| 480px | Lists and feature panels become one column; retain all actions. |
| 375px | Reflow tables/cards into readable compact layouts; prevent clipped controls. |
| 320px | No horizontal page overflow; all essential tasks remain reachable. |

Text remains selectable and zoomable. At 200% zoom/reflow, task content and navigation stay usable.

## 9. Accessibility and state semantics

- Use semantic links for navigation and buttons for actions.
- Every field has a visible label; error/help is associated programmatically.
- Keyboard focus is visible and follows logical reading order; no focus traps.
- Error summaries use `role="alert"`; non-urgent saved/loading changes use `role="status"`.
- Text and icon communicate state even when color is unavailable.
- Check contrast, reduced motion, zoom/reflow, keyboard-only operation, and assistive-technology names during UI verification.
- Do not show mastery, confidence, safety, or reliability as a fabricated scalar. Show measured evidence with source, sample count, and time window.

## 10. Verification and change control

Review real rendered widths at 1440, 1050, 760, 480, 375, and 320px. Verify focus, drawer behavior, overflow, loading/error/empty states, approval review, and backend-backed actions. Screenshots are review evidence, not proof of every accessibility requirement.

The user-selected design-system tokens are authoritative for PS1. Changes to the visual language or token values require user direction. PS1-specific routes and interactions may evolve with the official problem statement while preserving this shared design system.

