import type { Config } from "tailwindcss";

/*
 * T-FE-1 token config. Colors map to the CSS variables declared in
 * styles/tokens.css so Tailwind utilities and raw CSS stay in sync.
 * Gold has no utility alias beyond `gold` by design — its use is audited
 * at CHECKPOINT-8 (primary action / mic ring only).
 */
const config: Config = {
  content: [
    "./app/**/*.{ts,tsx}",
    "./components/**/*.{ts,tsx}",
    "./lib/**/*.{ts,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        // Load-bearing palette
        cobalt: "var(--color-cobalt)",
        navy: "var(--color-navy)",
        "pale-blue": "var(--color-pale-blue)",
        gold: "var(--color-gold)",
        white: "var(--color-white)",
        error: "var(--color-error)",
        success: "var(--color-success)",
        // Semantic (light-theme) surfaces + ink
        surface: "var(--surface)",
        "surface-subtle": "var(--surface-subtle)",
        "surface-muted": "var(--surface-muted)",
        "surface-brand": "var(--surface-brand)",
        "surface-brand-deep": "var(--surface-brand-deep)",
        "surface-accent": "var(--surface-accent)",
        "ink-strong": "var(--ink-strong)",
        ink: "var(--ink)",
        "ink-muted": "var(--ink-muted)",
        "on-brand": "var(--on-brand)",
        "on-accent": "var(--on-accent)",
        line: "var(--border)",
        "line-strong": "var(--border-strong)",
      },
      fontFamily: {
        display: ["var(--font-display)", "system-ui", "sans-serif"],
        text: ["var(--font-text)", "system-ui", "sans-serif"],
      },
      borderRadius: {
        DEFAULT: "var(--radius)",
        none: "0",
        full: "9999px",
      },
    },
  },
  plugins: [],
};

export default config;
