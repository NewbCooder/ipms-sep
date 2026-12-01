/**
 * AUMOVIO palette: the ONE place brand colours are defined.
 * Rule (PROJECT.md): orange is an accent only — primary buttons, active
 * filters, highlights. Content areas stay white/neutral. The gradient is
 * used on the header only.
 *
 * Source: #FF4208 and #333333 from public brand listings (not the official
 * design manual). The gradient's purple end is a PLACEHOLDER: replace it
 * with the official value from the AUMOVIO brand manual.
 *
 * Tailwind v3 on purpose: v4's native scanner is blocked by Windows
 * Application Control on the development PC; v3 is pure JavaScript.
 *
 * @type {import('tailwindcss').Config}
 */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        brand: {
          DEFAULT: "#ff4208",
          dark: "#d93500", // hover / pressed
          soft: "#fff1ec", // subtle highlight background
          tint: "#ffb7a1",
          purple: "#6b2fa0", // PLACEHOLDER — gradient end
        },
        ink: "#333333", // body text
      },
    },
  },
  plugins: [],
};
