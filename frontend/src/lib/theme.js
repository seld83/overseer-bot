// Each theme swaps the pastel accents; neutrals (text, borders) stay the same so everything stays readable.
const BASE = { accent: "#B19CD9", accentDark: "#8B6FC6", accentDeep: "#5D4A8A", pink: "#FFD1DC", tint: "#EFE9FB", tint2: "#F4F1FC", bg: "#F9F8FF", line: "#DCD2F2", mauve: "#C8A2C8", hover: "#A08BC7" };
const SOURCE = { accent: ["#B19CD9"], accentDark: ["#8B6FC6"], accentDeep: ["#5D4A8A"], pink: ["#FFD1DC", "#FFB5CC"], tint: ["#EFE9FB", "#F7F5FF"], tint2: ["#F4F1FC"], bg: ["#F9F8FF"], line: ["#DCD2F2"], mauve: ["#C8A2C8"], hover: ["#A08BC7"] };

export const THEMES = [
  ["taffy", "Taffy pink", BASE],
  ["ocean", "Ocean", { accent: "#7FB3E6", accentDark: "#3A74AE", accentDeep: "#2F5F8F", pink: "#CDE7FF", tint: "#E6F2FD", tint2: "#EEF6FE", bg: "#F6FAFF", line: "#C9DDF2", mauve: "#9EC3E6", hover: "#6AA2D9" }],
  ["mint", "Mint", { accent: "#6CC4A1", accentDark: "#2C7D5E", accentDeep: "#276B52", pink: "#CDEFD9", tint: "#E3F5EC", tint2: "#EDF8F2", bg: "#F6FCF9", line: "#C6E6D5", mauve: "#9ED6BC", hover: "#57B08D" }],
  ["peach", "Peach", { accent: "#F0A07A", accentDark: "#B5582F", accentDeep: "#9A4E2C", pink: "#FFD9C4", tint: "#FDEDE4", tint2: "#FEF3EC", bg: "#FFF9F5", line: "#F3D5C4", mauve: "#F2B89C", hover: "#E38C63" }],
  ["lemon", "Lemon", { accent: "#E2B93B", accentDark: "#7F6208", accentDeep: "#7A5E0A", pink: "#FFF1C2", tint: "#FDF6DD", tint2: "#FEF9E8", bg: "#FFFDF5", line: "#F0E2B0", mauve: "#EBCF77", hover: "#D3A92B" }],
  ["berry", "Berry", { accent: "#D46A9E", accentDark: "#B14A7E", accentDeep: "#7A2F56", pink: "#FFD1E6", tint: "#FBE6F0", tint2: "#FDEEF5", bg: "#FFF7FB", line: "#F0CDE0", mauve: "#E7A3C6", hover: "#C45A8E" }],
];

const esc = (h) => h.replace("#", "\\#");
const PREFIXES = [["bg", "background-color"], ["text", "color"], ["border", "border-color"], ["from", "--tw-gradient-from"], ["ring", "--tw-ring-color"]];

function css(p) {
  const out = [];
  for (const [k, hexes] of Object.entries(SOURCE)) for (const h of hexes) for (const [pre, prop] of PREFIXES) {
    const c = `${pre}-\\[${esc(h)}\\]`;
    out.push(`.${c}{${prop}:${p[k]} !important}`, `.hover\\:${c}:hover{${prop}:${p[k]} !important}`);
  }
  out.push(`.btn-primary{background:${p.accentDark}!important;color:#fff!important}.btn-primary:hover{background:${p.accentDeep}!important}.btn-pink{background:${p.pink}!important}body{background:${p.bg}!important}`);
  return out.join("\n");
}

export function applyTheme(key) {
  const t = THEMES.find((x) => x[0] === key) || THEMES[0];
  let el = document.getElementById("overseer-theme");
  if (!el) { el = document.createElement("style"); el.id = "overseer-theme"; document.head.appendChild(el); }
  el.textContent = t[0] === "taffy" ? "" : css(t[2]);
  document.documentElement.setAttribute("data-theme", t[0]);
  localStorage.setItem("overseer_theme", t[0]);
}

applyTheme(localStorage.getItem("overseer_theme") || "taffy");
