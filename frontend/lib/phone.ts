/**
 * Phones, upright or on their side. They get a plain background and no 3D
 * logos: drawing them on every frame made the whole site slow (2026-12-22).
 * The same query is in app/globals.css, for the glow behind the page.
 */
export const PHONE_SCREEN = "(max-width: 639px), (pointer: coarse) and (max-height: 500px)";
