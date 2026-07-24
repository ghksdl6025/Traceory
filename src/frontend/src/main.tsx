import React from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import { getAppLocale, setAppLocale } from "./locale";
import "./styles.css";

setAppLocale(getAppLocale());

createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
