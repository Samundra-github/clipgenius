import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        bg: "#09090b",
        panel: "#111118",
        panelHover: "#181822",
        borderSubtle: "#27273a",
        accentPurple: "#7c3aed",
        accentBlue: "#3b82f6",
      },
    },
  },
  plugins: [],
};
export default config;
