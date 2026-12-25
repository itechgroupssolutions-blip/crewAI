import type { Config } from "tailwindcss";

/**
 * Design tokens — Decision Layer (Phase 1).
 *
 * The token system lives in globals.css as CSS custom properties; Tailwind
 * maps semantic names onto them so pages stay token-driven.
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
        ink: "var(--color-ink)",
        navy: "var(--color-navy)",
        petrol: "var(--color-petrol)",
        teal: "var(--color-teal)",
        gold: "var(--color-gold)",
        cream: "var(--color-cream)",
        mist: "var(--color-mist)",
        line: "var(--color-line)",
        danger: "var(--color-danger)",
        success: "var(--color-success)",
      },
      fontFamily: {
        sans: ["var(--font-sans)"],
        display: ["var(--font-display)"],
      },
      borderRadius: {
        card: "var(--radius-card)",
      },
      boxShadow: {
        card: "0 1px 2px rgb(10 22 40 / 0.06), 0 8px 24px rgb(10 22 40 / 0.06)",
        lift: "0 12px 32px rgb(10 22 40 / 0.14)",
      },
    },
  },
  plugins: [],
};

export default config;
