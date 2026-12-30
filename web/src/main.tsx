import React from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import PitchPage from "./PitchPage";
import "./styles.css";
import "./pitch.css";

const normalizedPath = window.location.pathname.replace(/\/+$/, "") || "/";
const RootView = normalizedPath === "/pitch" ? PitchPage : App;

createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <RootView />
  </React.StrictMode>
);

if ("serviceWorker" in navigator && import.meta.env.PROD) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/sw.js").catch(() => undefined);
  });
}
