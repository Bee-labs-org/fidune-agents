# Accessibility in a hosted bundle (games, tools, houses)

Native experiences get Fidune's accessible screens for free. A hosted bundle draws itself, so it must do the same
work. Review checks these; `preview --device se|pro-max` shows the two iPhone sizes (SE 375x667, Pro Max 440x956).

- **Touch targets** at least 44 x 44 points (`min-height: 44px; min-width: 44px` on every button and control), with
  space between them. Never rely on hover, double tap or a long press alone.
- **Safe areas**: `<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">` and
  padding with `env(safe-area-inset-top|right|bottom|left)`, so nothing hides under the notch, the Dynamic Island or
  the home indicator. `Fidune.ready()` also returns `safeArea`.
- **VoiceOver**: real `<button>`s and `<label>`ed inputs, not clickable `<div>`s; `alt` on every meaningful image
  (`alt=""` on decoration); `aria-label` on icon-only buttons; `aria-live="polite"` on the line that announces a
  result or a score; `lang` on `<html>`; a logical reading order.
- **Dynamic Type**: sizes in `rem`/`em` from `font: -apple-system-body` on `:root` (WKWebView scales it with the
  person's text size; `Fidune.ready()` returns `textScale`). Layouts that wrap, never text clipped at the largest
  size.
- **Reduce motion**: honour `@media (prefers-reduced-motion: reduce)` (and `reduceMotion` from `ready()`): no
  parallax, flashing or auto-moving content; never flash more than three times a second.
- **Colour**: text contrast at least 4.5:1 (3:1 for large text); support dark mode with
  `color-scheme: light dark`; never use colour alone to say right or wrong (add text or a shape).
- **Time**: no answer that must come within a few seconds unless it is the game itself (a reaction game); always a
  way to pause (the host's `pause` event) and to play again.
- **Sound**: off until the person turns it on; captions or text for anything spoken.
