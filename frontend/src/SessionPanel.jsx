import React, { useEffect, useState } from "react";
import { get, pct } from "./api.js";

export function usePoll(fn, ms, deps = []) {
  const [data, setData] = useState(null);
  useEffect(() => {
    let alive = true;
    const tick = () => fn().then((d) => alive && setData(d)).catch(() => {});
    tick();
    const id = setInterval(tick, ms);
    return () => { alive = false; clearInterval(id); };
  }, deps);
  return data;
}

export function RiskBadge({ level, risk }) {
  if (!level) return <span className="badge muted">not scored yet</span>;
  return <span className={`badge risk-${level}`}>{level === "purchased" ? "Purchased" : `${level} risk ${pct(risk)}`}</span>;
}

export function RiskGauge({ risk, level }) {
  const v = level === "purchased" ? 0 : risk || 0;
  return (
    <div className="gauge">
      <div className="gauge-track">
        <div className={`gauge-fill risk-${level || "none"}`} style={{ width: `${Math.round(v * 100)}%` }} />
        <div className="gauge-mark" style={{ left: "30%" }} />
        <div className="gauge-mark" style={{ left: "70%" }} />
      </div>
      <div className="gauge-labels"><span>Low</span><span>Medium</span><span>High</span></div>
    </div>
  );
}

const FIELDS = [
  ["product_views", "Product views"], ["cart_items", "Cart items"], ["removed_after_shipping", "Removed after shipping"],
  ["payment_failures", "Payment failures"], ["delivery_checks", "Delivery checks"], ["idle_minutes", "Idle minutes"],
  ["negative_feedback", "Negative feedback"],
];

export default function SessionPanel({ sessionId }) {
  const data = usePoll(() => get(`/api/sessions/${sessionId}`), 1500, [sessionId]);
  const s = data?.session;
  const ints = data?.interventions || [];
  const inbox = (data?.notifications || []).filter((n) => n.channel === "in-app");
  return (
    <div className="panel session-panel">
      <div className="panel-head">
        <h3>Live session</h3>
        <code>{sessionId}</code>
      </div>
      {!s ? (
        <p className="muted">Waiting for the first event to reach the event stream…</p>
      ) : (
        <>
          <div className="row between">
            <span className="muted small">Customer token (anonymized): <b>{s.customer_token}</b></span>
            <RiskBadge level={s.risk_level} risk={s.risk} />
          </div>
          <RiskGauge risk={s.risk} level={s.risk_level} />
          <div className="snapshot">
            {FIELDS.map(([k, label]) => (
              <div key={k} className={s[k] ? "hot" : ""}>
                <b>{typeof s[k] === "number" ? Math.round(s[k] * 10) / 10 : s[k]}</b>
                <span>{label}</span>
              </div>
            ))}
          </div>
          <h4>Detected friction</h4>
          {s.frictions?.length ? (
            <ul className="frictions">
              {s.frictions.map((f) => (
                <li key={f.type}><span className={`tag f-${f.type}`}>{f.type}</span> {f.evidence.join("; ")}</li>
              ))}
            </ul>
          ) : <p className="muted small">None yet.</p>}
        </>
      )}
      {ints.map((i) => (
        <div key={i.id} className="llm">
          <div className="llm-head">Mock LLM reasoning <span className="tag">{i.owner_team}</span></div>
          <p><b>Cause:</b> {i.cause}</p>
          <p><b>Evidence:</b> {i.evidence.join("; ")}</p>
          <p><b>Action:</b> {i.action}</p>
          {i.assisted_reply && <p><b>Assisted reply (agent draft):</b> {i.assisted_reply}</p>}
        </div>
      ))}
      {inbox.length > 0 && (
        <div className="inbox">
          <h4>Customer inbox (mock notification)</h4>
          {inbox.map((n) => <div key={n.id} className="toast">💬 {n.message}</div>)}
        </div>
      )}
    </div>
  );
}
