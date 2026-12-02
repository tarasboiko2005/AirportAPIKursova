import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router";

import { App } from "./App";
import { KeyProvider } from "./auth/KeyContext";
import "./styles.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <KeyProvider>
        <App />
      </KeyProvider>
    </BrowserRouter>
  </StrictMode>,
);
