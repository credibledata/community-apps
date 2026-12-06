// The app's build: TypeScript and Preact in app/, bundled into public/ (what Publisher serves). app/static holds the
// fonts, licences and map files copied as they are.
import { defineConfig } from "vite";

export default defineConfig({
  root: "app",
  base: "./",
  publicDir: "static",
  esbuild: { jsx: "automatic", jsxImportSource: "preact" },
  resolve: { alias: { react: "preact/compat", "react-dom": "preact/compat" } },
  build: {
    outDir: "../public",
    emptyOutDir: true,
    target: "es2020",
    assetsDir: "assets",
    chunkSizeWarningLimit: 400,
    rollupOptions: { output: { manualChunks: (id) => (id.includes("node_modules/d3") || id.includes("topojson") ? "d3" : undefined) } },
  },
});
