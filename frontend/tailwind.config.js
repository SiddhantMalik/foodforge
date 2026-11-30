/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        coal: { 950: "#0f0e0c", 900: "#161410", 850: "#1c1a15", 800: "#23201a", 700: "#2e2a22", 600: "#3d382e", 500: "#57503f" },
        cream: { 50: "#fbf8f2", 100: "#f4efe6", 200: "#e9e1d2", 300: "#d6cbb5", 400: "#b8aa8f" },
        forest: { 300: "#8fbf9f", 400: "#5f9c76", 500: "#3f7d5a", 600: "#2f6448", 700: "#234c37", 800: "#183527" },
        saffron: { 300: "#f0cf7a", 400: "#e6b84f", 500: "#d99a2b", 600: "#b37c1d" },
        ember: { 300: "#e8a283", 400: "#dc8160", 500: "#c8643b", 600: "#a24d2b" },
        plum: { 400: "#a48ab8", 500: "#8a6fa0" },
        tealish: { 400: "#5fb3ad", 500: "#3f938d" },
      },
      fontFamily: {
        serif: ['"Fraunces"', "Georgia", "serif"],
        sans: ['"Inter"', "system-ui", "sans-serif"],
        mono: ['"JetBrains Mono"', "ui-monospace", "monospace"],
      },
      keyframes: {
        rise: { "0%": { opacity: 0, transform: "translateY(10px)" }, "100%": { opacity: 1, transform: "none" } },
        dash: { to: { strokeDashoffset: "0" } },
      },
      animation: { rise: "rise .6s cubic-bezier(.2,.7,.2,1) both", dash: "dash 2.4s ease forwards" },
    },
  },
  plugins: [],
};
