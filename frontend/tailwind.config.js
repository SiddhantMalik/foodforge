/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        // Light theme. Token names are kept from the original dark theme so the components keep working:
        // "coal" are surfaces (page, cards, wells), "cream" are ink (text, borders).
        coal: { 950: "#f3f3f1", 900: "#f8f8f7", 850: "#ffffff", 800: "#f1f1ef", 700: "#e9e8e5", 600: "#d7d6d2", 500: "#a19f99" },
        cream: { 50: "#111110", 100: "#1b1b19", 200: "#373632", 300: "#4d4c47", 400: "#64625c", 500: "#706e67" },
        // Status colours: green = safe, red = unsafe, amber = check the label.
        forest: { 300: "#1d6b42", 400: "#23794c", 500: "#2e8a5a", 600: "#1d6b42", 700: "#d7ebdf", 800: "#ecf6f0" },
        saffron: { 200: "#7a4b00", 300: "#8a5600", 400: "#a86a00", 500: "#c98a1a", 600: "#8a5600" },
        ember: { 200: "#a3260f", 300: "#b42d14", 400: "#c2381c", 500: "#cf4a2c", 600: "#9a2410" },
        plum: { 400: "#6d4f8f", 500: "#5c3f7d" },
        tealish: { 400: "#0f6f69", 500: "#13827a" },
        accent: { 500: "#1f4fd1", 600: "#1a43b3" },
      },
      fontFamily: {
        serif: ['"Inter"', "system-ui", "sans-serif"],
        sans: ['"Inter"', "system-ui", "sans-serif"],
        mono: ['"JetBrains Mono"', "ui-monospace", "monospace"],
      },
      keyframes: {
        rise: { "0%": { opacity: 0, transform: "translateY(10px)" }, "100%": { opacity: 1, transform: "none" } },
        dash: { to: { strokeDashoffset: "0" } },
      },
      animation: { rise: "rise .35s ease-out both", dash: "dash 2.4s ease forwards" },
    },
  },
  plugins: [],
};
