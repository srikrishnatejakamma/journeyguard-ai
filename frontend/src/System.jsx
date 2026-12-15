import React from "react";
import { get } from "./api.js";
import { usePoll } from "./SessionPanel.jsx";

const FLOW = [
  ["Shopper action", "Module 1", "store"], ["API gateway /api/events", "Module 2", "gw"], ["Event stream (events table + worker)", "Module 2", "gw"],
  ["Rules + /mock-ml/predict", "Modules 3, 4", "ml"], ["/mock-llm/reason", "Module 4", "llm"], ["Recovery engine", "Module 4", "rec"],
  ["/mock-notify + dashboard", "Modules 4, 5", "rec"],
];

const ago = (ts) => (ts ? `${Math.max(0, Math.round(Date.now() / 1000 - ts))}s ago` : "-");

export default function System() {
  const health = usePoll(() => get("/api/health"), 2000);
  const events = usePoll(() => get("/api/events/recent?limit=15"), 2000);
  return (
    <div>
      <div className="panel">
        <h2>Mock cloud flow</h2>
        <p className="muted">No real cloud is used. Each cloud service is a local mock inside one FastAPI app, and services call each other over HTTP like cloud services would.</p>
        <div className="flow">
          {FLOW.map(([name, mod, c], i) => (
            <React.Fragment key={name}>
              <div className={`flow-box fb-${c}`}><b>{name}</b><small>{mod}</small></div>
              {i < FLOW.length - 1 && <span className="flow-arrow">→</span>}
            </React.Fragment>
          ))}
        </div>
      </div>
      <div className="grid-2">
        <div className="panel">
          <h3>Service health ({health?.window})</h3>
          <table className="wide">
            <thead><tr><th>Service</th><th>Status</th><th>Calls</th><th>Avg ms</th><th>Errors</th><th>Last call</th></tr></thead>
            <tbody>
              {(health?.services || []).map((s) => (
                <tr key={s.service}>
                  <td>{s.service}</td>
                  <td><span className={`dot ${s.status}`} /> {s.status}{s.backlog != null ? ` · backlog ${s.backlog}` : ""}</td>
                  <td>{s.calls ?? "-"}</td><td>{s.avg_ms ?? "-"}</td><td>{s.errors}</td><td>{ago(s.last)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="panel">
          <h3>Recent service calls</h3>
          <ul className="calls">
            {(health?.recent || []).map((r) => (
              <li key={r.id}><code>{r.method}</code> {r.path} <span className={r.status >= 400 ? "c1" : "muted"}>{r.status}</span> <span className="muted">{r.ms.toFixed(0)} ms</span></li>
            ))}
          </ul>
        </div>
      </div>
      <div className="panel">
        <h3>Event stream (latest events)</h3>
        <table className="wide">
          <thead><tr><th>#</th><th>Session</th><th>Customer token</th><th>Event</th><th>Payload</th><th>Processed</th></tr></thead>
          <tbody>
            {(events?.events || []).map((e) => {
              const { _source, ...p } = e.payload || {};
              return (
                <tr key={e.id}><td>{e.id}</td><td><code>{e.session_id}</code></td><td><code>{e.customer_token}</code></td>
                  <td>{e.type}</td><td className="small">{JSON.stringify(p)}</td><td>{e.processed ? "✓" : "queued"}</td></tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
