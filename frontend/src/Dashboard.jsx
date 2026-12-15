import React, { useState } from "react";
import { get, pct } from "./api.js";
import { usePoll, RiskBadge } from "./SessionPanel.jsx";

const TEAMS = ["All", "Operations", "Marketing", "Product", "Customer service"];

function Bars({ rows, labelKey, valueKey, colorClass }) {
  const max = Math.max(1, ...rows.map((r) => r[valueKey]));
  if (!rows.length) return <p className="muted small">No data yet. Run a scenario or add background shoppers.</p>;
  return (
    <div className="bars">
      {rows.map((r) => (
        <div key={r[labelKey]} className="bar-row">
          <span className="bar-label">{r[labelKey]}</span>
          <div className="bar-track"><div className={`bar ${colorClass ? colorClass(r[labelKey]) : ""}`} style={{ width: `${(r[valueKey] / max) * 100}%` }} /></div>
          <b>{r[valueKey]}</b>
        </div>
      ))}
    </div>
  );
}

export default function Dashboard() {
  const [team, setTeam] = useState("All");
  const sum = usePoll(() => get("/api/dashboard/summary"), 2500);
  const ints = usePoll(() => get(`/api/dashboard/interventions${team === "All" ? "" : `?team=${encodeURIComponent(team)}`}`), 2500, [team]);
  const metrics = usePoll(() => get("/mock-ml/metrics"), 30000);
  const tickets = usePoll(() => get("/api/inbox?channel=agent-ticket&limit=5"), 4000);

  const kpis = sum ? [
    [sum.sessions, "Sessions", ""], [sum.high_risk, "High-risk sessions", "c1"],
    [pct(sum.cart_abandonment_rate), "Cart abandonment", "c3"], [sum.intervened, "Sessions with intervention", "c4"],
    [sum.recovered, `Recovered (${pct(sum.recovery_rate)})`, "c2"],
  ] : [];

  return (
    <div>
      <div className="kpis">
        {kpis.map(([v, l, c]) => <div key={l} className="kpi"><b className={c}>{v}</b><span>{l}</span></div>)}
      </div>
      <p className="muted small">{sum?.note}</p>
      <div className="grid-3">
        <div className="panel">
          <h3>Interventions by friction type</h3>
          <Bars rows={sum?.frictions || []} labelKey="friction" valueKey="n" colorClass={(k) => `f-${k}`} />
        </div>
        <div className="panel">
          <h3>Interventions by owning team</h3>
          <Bars rows={sum?.teams || []} labelKey="owner_team" valueKey="n" />
        </div>
        <div className="panel">
          <h3>Risk model (synthetic data)</h3>
          {metrics && (
            <div className="metrics">
              {["precision", "recall", "f1", "roc_auc", "accuracy"].map((k) => <div key={k}><b>{metrics[k]}</b><span>{k.replace("_", "-").toUpperCase()}</span></div>)}
            </div>
          )}
          <p className="muted small">{metrics?.model} on {metrics?.rows} synthetic sessions. {metrics?.note}</p>
        </div>
      </div>
      <div className="panel">
        <div className="row between">
          <h3>Customers requiring intervention</h3>
          <div className="chips">{TEAMS.map((t) => <button key={t} className={team === t ? "chip active" : "chip"} onClick={() => setTeam(t)}>{t}</button>)}</div>
        </div>
        <table className="wide">
          <thead><tr><th>Customer</th><th>Risk at trigger</th><th>Now</th><th>Friction</th><th>Owner</th><th>Recommended action</th></tr></thead>
          <tbody>
            {(ints?.interventions || []).map((i) => (
              <tr key={i.id}>
                <td><code>{i.customer_token}</code></td>
                <td>{pct(i.risk)}</td>
                <td><RiskBadge level={i.purchased ? "purchased" : i.risk_level} risk={i.current_risk} /></td>
                <td><span className={`tag f-${i.friction}`}>{i.friction}</span></td>
                <td>{i.owner_team}</td>
                <td>{i.action}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="panel">
        <h3>Agent tickets with assisted replies</h3>
        {(tickets?.notifications || []).length === 0 ? <p className="muted small">None yet. Try the "Unhappy customer" scenario.</p> :
          tickets.notifications.map((n) => <div key={n.id} className="ticket"><code>{n.customer_token}</code> {n.message}</div>)}
      </div>
    </div>
  );
}
