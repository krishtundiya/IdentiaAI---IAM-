/** @type {import('tailwindcss').Config} */

// Every palette the app uses reads from CSS variables (src/index.css), so one set of
// utility classes renders both the light and the dark theme. See docs/design-system.md.
const SHADES = [50, 100, 200, 300, 400, 500, 600, 700, 800, 900, 950];
const scale = (name) =>
  Object.fromEntries(SHADES.map((s) => [s, `rgb(var(--${name}-${s}) / <alpha-value>)`]));
const token = (name) => `rgb(var(--${name}) / <alpha-value>)`;

export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  darkMode: "class",
  theme: {
    extend: {
      colors: {
        slate: scale("slate"),
        // "sky" is the product accent (a blue that passes 4.5:1 on white).
        sky: scale("sky"),
        emerald: scale("emerald"),
        rose: scale("rose"),
        amber: scale("amber"),
        violet: scale("violet"),
        canvas: token("canvas"),
        surface: token("surface"),
        nav: {
          DEFAULT: token("nav"),
          fg: token("nav-fg"),
          muted: token("nav-muted"),
          active: token("nav-active"),
          border: token("nav-border"),
        },
      },
      fontFamily: {
        sans: ["Inter Variable", "Inter", "ui-sans-serif", "system-ui", "Segoe UI", "Roboto", "sans-serif"],
        mono: ["JetBrains Mono", "ui-monospace", "SFMono-Regular", "Consolas", "monospace"],
      },
      boxShadow: {
        overlay: "0 8px 24px rgb(15 23 42 / 0.14)",
      },
    },
  },
  plugins: [],
};
