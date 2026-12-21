/** @type {import('tailwindcss').Config} */
// Colours are CSS variables (see static/src/input.css) so light and dark mode
// switch instantly by toggling the "dark" class on <html>.
const v = (name) => `rgb(var(--c-${name}) / <alpha-value>)`;

module.exports = {
  darkMode: "class",
  content: [
    "./templates/**/*.html",
    "./apps/**/templates/**/*.html",
    "./apps/**/forms.py",
    "./static/js/**/*.js",
  ],
  theme: {
    extend: {
      colors: {
        cream: v("cream"),     // surface / page background
        forest: v("forest"),   // main text
        moss: v("moss"),       // primary green
        sage: v("sage"),       // muted olive accent
        lime: v("lime"),       // bright highlight
        shade: v("shade"),     // neumorphic dark shadow
        glow: v("glow"),       // neumorphic light shadow
        danger: v("danger"),
        warning: v("warning"),
        ink: v("ink"),         // text on primary buttons
      },
      fontFamily: {
        sans: ["StockTaka", "Inter", "Segoe UI", "system-ui", "-apple-system", "Roboto", "Helvetica Neue", "Arial", "sans-serif"],
        display: ["StockTaka", "Poppins", "Inter", "Segoe UI", "system-ui", "sans-serif"],
      },
      boxShadow: {
        "neu": "8px 8px 18px rgb(var(--c-shade) / .9), -8px -8px 18px rgb(var(--c-glow) / .9)",
        "neu-sm": "4px 4px 9px rgb(var(--c-shade) / .9), -4px -4px 9px rgb(var(--c-glow) / .9)",
        "neu-lg": "16px 16px 34px rgb(var(--c-shade) / .95), -14px -14px 30px rgb(var(--c-glow) / .95)",
        "neu-inset": "inset 5px 5px 11px rgb(var(--c-shade) / .9), inset -5px -5px 11px rgb(var(--c-glow) / .9)",
        "neu-inset-sm": "inset 3px 3px 6px rgb(var(--c-shade) / .9), inset -3px -3px 6px rgb(var(--c-glow) / .9)",
        "glow": "0 0 0 1px rgb(var(--c-moss) / .25), 0 10px 30px -8px rgb(var(--c-moss) / .55)",
      },
      borderRadius: { neu: "1.25rem" },
      keyframes: {
        "fade-up": { "0%": { opacity: 0, transform: "translateY(14px)" }, "100%": { opacity: 1, transform: "none" } },
        "float": { "0%,100%": { transform: "translateY(0)" }, "50%": { transform: "translateY(-10px)" } },
        "float-rot": { "0%,100%": { transform: "translateY(0) rotate(0)" }, "50%": { transform: "translateY(-14px) rotate(6deg)" } },
        "spin-slow": { to: { transform: "rotate(360deg)" } },
        "shine": { "0%": { transform: "translateX(-120%) skewX(-20deg)" }, "100%": { transform: "translateX(220%) skewX(-20deg)" } },
        "blob": {
          "0%,100%": { transform: "translate(0,0) scale(1)" },
          "33%": { transform: "translate(30px,-40px) scale(1.08)" },
          "66%": { transform: "translate(-25px,20px) scale(.94)" },
        },
        "pop": { "0%": { transform: "scale(.6)", opacity: 0 }, "70%": { transform: "scale(1.08)" }, "100%": { transform: "scale(1)", opacity: 1 } },
        "gradient-x": { "0%,100%": { backgroundPosition: "0% 50%" }, "50%": { backgroundPosition: "100% 50%" } },
      },
      animation: {
        "fade-up": "fade-up .55s cubic-bezier(.2,.7,.2,1) both",
        "float": "float 5s ease-in-out infinite",
        "float-rot": "float-rot 7s ease-in-out infinite",
        "spin-slow": "spin-slow 12s linear infinite",
        "shine": "shine 1.1s ease-out",
        "blob": "blob 18s ease-in-out infinite",
        "pop": "pop .45s cubic-bezier(.2,.9,.3,1.3) both",
        "gradient-x": "gradient-x 6s ease infinite",
      },
    },
  },
  plugins: [],
};
