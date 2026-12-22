import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: "class",
  content: [
    "./app/**/*.{ts,tsx}",
    "./components/**/*.{ts,tsx}",
    "./lib/**/*.{ts,tsx}",
  ],
  theme: {
    extend: {
      // The AI orange as text is a darker one (AA on the light surfaces).
      textColor: { electrode: "rgb(var(--neon-electrode-ink-rgb) / <alpha-value>)" },
      colors: {
        bg: "rgb(var(--bg-rgb) / <alpha-value>)",
        surface: "rgb(var(--surface-rgb) / <alpha-value>)",
        "surface-2": "rgb(var(--surface-2-rgb) / <alpha-value>)",
        "surface-3": "rgb(var(--surface-3-rgb) / <alpha-value>)",
        fg: "rgb(var(--fg-rgb) / <alpha-value>)",
        "fg-muted": "rgb(var(--fg-muted-rgb) / <alpha-value>)",
        border: "rgb(var(--border-rgb) / <alpha-value>)",
        "border-strong": "rgb(var(--border-strong-rgb) / <alpha-value>)",
        primary: "rgb(var(--primary-rgb) / <alpha-value>)",
        "primary-active": "rgb(var(--primary-active-rgb) / <alpha-value>)",
        "primary-fg": "rgb(var(--primary-fg-rgb) / <alpha-value>)",
        success: "rgb(var(--success-rgb) / <alpha-value>)",
        warning: "rgb(var(--warning-rgb) / <alpha-value>)",
        danger: "rgb(var(--danger-rgb) / <alpha-value>)",
        "danger-solid": "rgb(var(--danger-solid-rgb) / <alpha-value>)",
        info: "rgb(var(--info-rgb) / <alpha-value>)",
        ring: "rgb(var(--ring-rgb) / <alpha-value>)",
        neon: "rgb(var(--neon-core-rgb) / <alpha-value>)",
        "neon-hover": "rgb(var(--neon-core-hover-rgb) / <alpha-value>)",
        lit: "rgb(var(--neon-lit-text-rgb) / <alpha-value>)",
        "unlit-text": "rgb(var(--neon-unlit-text-rgb) / <alpha-value>)",
        electrode: "rgb(var(--neon-electrode-rgb) / <alpha-value>)",
        glass: "rgb(var(--neon-glass-rgb) / <alpha-value>)",
        field: "rgb(var(--neon-field-rgb) / <alpha-value>)",
        "hover-glass": "rgb(var(--neon-hover-glass-rgb) / <alpha-value>)",
        focused: "rgb(var(--neon-focused-glass-rgb) / <alpha-value>)",
        "focused-glass": "rgb(var(--neon-focused-glass-rgb) / <alpha-value>)",
        "btn-simple": "var(--neon-button-simple)",
        "settings-surface": "rgb(var(--neon-settings-rgb) / <alpha-value>)",
        backdrop: "rgb(var(--neon-backdrop-rgb) / <alpha-value>)",
        "table-focused": "rgb(var(--neon-table-text-focused-rgb) / <alpha-value>)",
      },
      boxShadow: {
        sm: "var(--shadow-sm)",
        md: "var(--shadow-md)",
        lg: "var(--shadow-lg)",
        menu: "var(--menu-shadow)",
        panel:
          "inset 0 0 0 1px var(--neon-glass), inset 0 1px 0 0 var(--neon-glass-highlight)",
        glow: "var(--glow-primary)",
      },
      borderRadius: {
        sm: "4px",
        md: "8px",
        lg: "8px",
        control: "10px",
        xl: "12px",
        panel: "16px",
        "2xl": "16px",
        pill: "100px",
        full: "9999px",
      },
      fontFamily: {
        sans: ["var(--font-sans)", "ui-sans-serif", "system-ui", "sans-serif"],
        display: ["var(--font-display)", "sans-serif"],
        script: ["var(--font-script)", "cursive"],
        numeric: [
          "var(--font-sans)",
          "ui-sans-serif",
          "system-ui",
          "sans-serif",
        ],
      },
    },
  },
  plugins: [],
};

export default config;
