import react from "@vitejs/plugin-react";
import { defineConfig } from "electron-vite";

// Entradas por convenção: src/main/index.ts, src/preload/index.ts, src/renderer/index.html.
// O package não é "type": "module", por isso main e preload saem em CommonJS
// (obrigatório para um preload com sandbox: true).
export default defineConfig({
  main: {},
  preload: {},
  renderer: {
    plugins: [react()],
  },
});
