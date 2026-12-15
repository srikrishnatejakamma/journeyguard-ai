import React from "react";
import { createRoot } from "react-dom/client";
import App from "./App.jsx";
import "./styles.css";

const render = () => createRoot(document.getElementById("root")).render(<App />);

// GitHub Pages build (VITE_DEMO=1): the backend runs inside the browser, no server needed.
if (import.meta.env.VITE_DEMO === "1") {
  import("./demo/mockServer.js").then((m) => { m.installMockServer(); render(); });
} else {
  render();
}
