# Phase 8 Prompt — Accessibility, Responsive, and Visual Tests

Use this after Playwright workflow tests pass. Validate that essential work remains usable across assistive technology, keyboard, zoom, and specified viewport sizes.

## Read and inspect

Read **docs/ui-ux/DESIGN_SYSTEM.md** responsive, motion, and accessibility sections; **docs/ui-ux/UI_UX_SPEC.md** acceptance checks; shared components and all implemented routes.

## Verify

- Test at 1440, 1050, 760, 480, 375, and 320 CSS pixels. Capture screenshots for the principal run, approval, and operator screens.
- Check no horizontal page overflow and no clipped controls or focus indicators.
- Verify keyboard-only navigation, visible focus, logical reading order, mobile drawer open/close/escape behavior, and focus return.
- Verify visible/programmatic labels, error descriptions, accessible button names, table semantics, status text, and alert/status announcements.
- Test reduced-motion preference and 200% zoom/reflow. Essential actions remain available.
- Use axe-core with Playwright or an equivalent automated checker as a supplement; manually review contrast and task completion by keyboard.
- Confirm state meaning is conveyed in text/icon as well as color.
- Check that long model-generated strings, IDs, unknown error text, and small-screen tables cannot break layout or execute markup.
- Keep design tokens from **DESIGN_SYSTEM.md** unchanged. Report any needed design-token exception rather than making a local override.

Visual screenshots are review evidence, not proof of full accessibility. Keep seeded test data stable so meaningful visual changes can be distinguished from timestamps and identifiers.

## Method and references

Follow the user-selected design system's explicit breakpoints and component contracts. Use the security plan for safe-content handling. Do not cite research papers as substitutes for accessibility checks; the design system and actual assistive/browser testing are the relevant acceptance basis.

## Acceptance gate

- All six widths are reviewed for each critical screen.
- No unresolved critical keyboard, labeling, focus, reflow, or state-announcement issue remains.
- Automated checks and manual checks are both reported.
- Screenshots contain only synthetic data and no credentials.

