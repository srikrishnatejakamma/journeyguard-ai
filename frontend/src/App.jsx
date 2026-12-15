import React, { useEffect, useState } from "react";
import Storefront from "./Storefront.jsx";
import Simulator from "./Simulator.jsx";
import Dashboard from "./Dashboard.jsx";
import System from "./System.jsx";

const TABS = [
  { id: "sim", label: "Scenario simulator", module: "Demo", el: <Simulator /> },
  { id: "store", label: "Storefront", module: "Module 1", el: <Storefront /> },
  { id: "dash", label: "Business dashboard", module: "Module 5", el: <Dashboard /> },
  { id: "sys", label: "Mock cloud", module: "Modules 2 to 5", el: <System /> },
];

export default function App() {
  const [tab, setTab] = useState("sim");
  const [theme, setTheme] = useState(
    () => localStorage.getItem("jg-theme") || (window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light"));
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("jg-theme", theme);
  }, [theme]);
  return (
    <div className="app">
      <header>
        <div className="brand">
          <span className="logo">JG</span>
          <div>
            <div className="title">JourneyGuard AI</div>
            <div className="tagline">
              <b className="c1">Detect.</b> <b className="c3">Understand.</b> <b className="c2">Recover.</b>
            </div>
          </div>
        </div>
        <nav>
          {TABS.map((t) => (
            <button key={t.id} className={tab === t.id ? "active" : ""} onClick={() => setTab(t.id)}>
              {t.label}
              <small>{t.module}</small>
            </button>
          ))}
        </nav>
        <span className="mockbadge">{import.meta.env.VITE_DEMO === "1" ? "Browser demo · runs entirely in your browser" : "Local mock cloud · synthetic data"}</span>
        <button className="theme-toggle" onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
          aria-label="Switch between dark and light mode">
          {theme === "dark" ? "☀️ Light" : "🌙 Dark"}
        </button>
      </header>
      <main>{TABS.map((t) => <div key={t.id} hidden={tab !== t.id}>{t.el}</div>)}</main>
    </div>
  );
}
