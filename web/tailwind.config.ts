import type { Config } from "tailwindcss";

/**
 * Tailwind theme for YouTube Script Studio.
 *
 * The palette is driven by CSS variables declared in `app/globals.css` so the
 * warm, Anthropic-inspired light theme stays in one place. Colors are exposed
 * through `hsl(var(--token) / <alpha-value>)` so opacity utilities keep working.
 */
const config: Config = {
  darkMode: ["class"],
  content: [
    "./app/**/*.{ts,tsx}",
    "./components/**/*.{ts,tsx}",
    "./lib/**/*.{ts,tsx}",
  ],
  theme: {
    container: {
      center: true,
      padding: "2rem",
      screens: { "2xl": "1400px" },
    },
    extend: {
      colors: {
        // Warm surfaces
        cream: "hsl(var(--cream) / <alpha-value>)",
        background: "hsl(var(--background) / <alpha-value>)",
        surface: "hsl(var(--surface) / <alpha-value>)",
        "surface-muted": "hsl(var(--surface-muted) / <alpha-value>)",
        foreground: "hsl(var(--foreground) / <alpha-value>)",
        ink: "hsl(var(--ink) / <alpha-value>)",
        "ink-muted": "hsl(var(--ink-muted) / <alpha-value>)",
        border: "hsl(var(--border) / <alpha-value>)",
        input: "hsl(var(--input) / <alpha-value>)",
        ring: "hsl(var(--ring) / <alpha-value>)",
        // Clay / coral accent
        clay: {
          DEFAULT: "hsl(var(--clay) / <alpha-value>)",
          foreground: "hsl(var(--clay-foreground) / <alpha-value>)",
          soft: "hsl(var(--clay-soft) / <alpha-value>)",
        },
        // Amber 'value' highlight
        amber: {
          DEFAULT: "hsl(var(--amber) / <alpha-value>)",
          foreground: "hsl(var(--amber-foreground) / <alpha-value>)",
          soft: "hsl(var(--amber-soft) / <alpha-value>)",
        },
        primary: {
          DEFAULT: "hsl(var(--clay) / <alpha-value>)",
          foreground: "hsl(var(--clay-foreground) / <alpha-value>)",
        },
        muted: {
          DEFAULT: "hsl(var(--surface-muted) / <alpha-value>)",
          foreground: "hsl(var(--ink-muted) / <alpha-value>)",
        },
        card: {
          DEFAULT: "hsl(var(--surface) / <alpha-value>)",
          foreground: "hsl(var(--ink) / <alpha-value>)",
        },
        destructive: {
          DEFAULT: "hsl(var(--destructive) / <alpha-value>)",
          foreground: "hsl(var(--destructive-foreground) / <alpha-value>)",
        },
      },
      fontFamily: {
        sans: ["var(--font-sans)", "Inter", "system-ui", "sans-serif"],
        serif: ["var(--font-serif)", "Lora", "Georgia", "serif"],
        display: ["var(--font-serif)", "Lora", "Georgia", "serif"],
      },
      borderRadius: {
        lg: "var(--radius)",
        md: "calc(var(--radius) - 4px)",
        sm: "calc(var(--radius) - 8px)",
        "2xl": "1.25rem",
        "3xl": "1.75rem",
      },
      boxShadow: {
        soft: "0 1px 2px hsl(28 25% 20% / 0.04), 0 8px 24px hsl(28 25% 20% / 0.06)",
        "soft-lg":
          "0 2px 4px hsl(28 25% 20% / 0.05), 0 16px 40px hsl(28 25% 20% / 0.08)",
      },
      keyframes: {
        "fade-in": {
          from: { opacity: "0", transform: "translateY(4px)" },
          to: { opacity: "1", transform: "translateY(0)" },
        },
      },
      animation: {
        "fade-in": "fade-in 0.2s ease-out",
      },
    },
  },
  plugins: [],
};

export default config;
