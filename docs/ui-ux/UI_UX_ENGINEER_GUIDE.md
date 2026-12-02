# UI/UX Engineer Operating Guide — Governed Agent Runtime (PS1)

This guide defines the UI/UX engineering principles applied across all `web/src/` routes and components, complementing [`DESIGN_SYSTEM.md`](DESIGN_SYSTEM.md) and [`UI_UX_SPEC.md`](UI_UX_SPEC.md).

## 1. Core UI/UX Engineering Principles

1. **Human-First Nomenclature, Audit-ID Secondary:** Never expose raw backend enum names (`HIGH_CRITICAL`, `WAITING_FOR_APPROVAL`, `MISSING_TOKEN_USAGE`), snake_case table/profile keys (`expense_assistant@v1`, `tenant_demo`), or literal markdown backticks as primary UI copy. Render clean human labels first (e.g., `Expense Assistant (v1)`, `High / Critical`, `Waiting for approval`), and tuck exact IDs into quiet monospace metadata when needed for operator auditability.
2. **100%-Zoom Viewport Budget (Above-the-Fold Discipline):** At `1440×900` (`100%` Chrome zoom), the persistent sidebar must fit completely without vertical scrolling, and primary page content (header, KPI summary, primary action/table) must be immediately visible without inflated padding or oversized headings.
3. **Compact, Self-Evident Controls:** Use a compact Sun/Moon SVG icon toggle for Light/Dark theme switching rather than oversized text buttons; keep the top toolbar focused on persona/role context and quick theme switching without repetitive "demo/tenant_demo" clutter.
4. **Honest State Semantics Without Code Jargon:** Preserve strict truth (`null` unmeasured/unpriced values never become `$0.00` or `0%`; `OUTCOME_UNKNOWN` never offers blind retry; pending approval never implies execution) using clear, plain-English operational phrasing paired with icons and semantic status tones.
5. **Tactile Micro-Interactions & Depth:** Use restrained 3D bevels, layered elevation shadows, smooth `160ms` hover lift (`-1.5px`), active press feedback (`+1px`), and a radial water-ripple click wave on buttons—automatically disabled under `prefers-reduced-motion: reduce` and `[data-motion="reduced"]`.
6. **Responsive & Accessible by Construction:** Every screen must pass `axe-core` WCAG AA contrast in Light and Dark themes and render with zero horizontal overflow or clipped controls across `1440`, `1050`, `760`, `480`, `375`, and `320` px.
