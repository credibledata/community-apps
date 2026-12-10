// The app's build: TypeScript and Preact in app/, bundled into public/ (what Publisher serves) as index.html and
// assets/. The fonts, licences and map files live in public/ as they are, so the build clears only assets/.
import { rmSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";

const assets = fileURLToPath(new URL("./public/assets", import.meta.url));

export default defineConfig({
  root: "app",
  base: "./",
  publicDir: false,
  esbuild: { jsx: "automatic", jsxImportSource: "preact" },
  resolve: { alias: { react: "preact/compat", "react-dom": "preact/compat" } },
  plugins: [{ name: "clear-assets", buildStart: () => rmSync(assets, { recursive: true, force: true }) }],
  build: {
    outDir: "../public",
    emptyOutDir: false,
    target: "es2020",
    assetsDir: "assets",
    chunkSizeWarningLimit: 400,
    rollupOptions: { output: { manualChunks: (id) => (id.includes("node_modules/d3") || id.includes("topojson") ? "d3" : undefined) } },
  },
});
