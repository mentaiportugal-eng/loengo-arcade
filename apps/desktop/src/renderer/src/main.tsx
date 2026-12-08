import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { App } from "./App";
import "@loengo/ui/baga.css";
import "@loengo/ui/portal.css";
import "./index.css";

const root = document.getElementById("root");
if (!root) throw new Error("#root not found");

createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
