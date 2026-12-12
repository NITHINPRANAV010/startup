# Design System

Build a calm, premium consumer product rather than an admin dashboard or chat clone. Use Material 3 as the component foundation, with product-specific tokens and reusable Flutter widgets.

## Foundations

- **Color:** light surfaces `#F6F7F4`, white cards, ink `#18231D`, restrained forest accent `#34765A`; dark surfaces `#111713` and `#1B241E`. Add semantic success, warning, and error colors with accessible contrast.
- **Typography:** use Flutter’s platform sans-serif defaults; establish consistent display, title, body, label, and code styles. Preserve system text scaling.
- **Spacing:** 4-point base scale, favoring 8, 12, 16, 24, 32, and 48. Keep touch targets at least 44 logical pixels.
- **Shape and elevation:** 12–20 px corner radii, thin surface borders, and subtle elevation only where it clarifies hierarchy. Avoid decorative gradients and glow.
- **Motion:** short, purposeful transitions; honor reduced-motion preferences and avoid using animation to imply execution progress.

## Themes and shared components

Support light, dark, and system themes from one token set. Implement shared buttons, text fields, status labels, task/approval summaries, empty/error/loading states, and responsive page scaffolds before duplicating feature UI. Keep focus, hover, disabled, success, warning, and destructive states explicit.

## Responsive rules

- **Mobile:** below 600 px; one-column workspace and bottom navigation.
- **Tablet:** 600–1023 px; navigation rail, split task/conversation view where useful.
- **Desktop/Web:** 1024 px and wider; collapsible sidebar, central workspace, optional contextual task panel. Do not stretch a phone layout across the window.

Use `LayoutBuilder` and available width, not device labels, to select layouts. Check keyboard navigation, screen readers, contrast, dynamic text, and reduced motion on every supported client.
