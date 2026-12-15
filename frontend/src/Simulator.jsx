import React, { useState } from "react";
import { newSessionId, post, sendEvent, sleep } from "./api.js";
import SessionPanel from "./SessionPanel.jsx";

// A step is [label, eventType, payload] or ["pay", label, "fail" | "success"] which goes through /mock-pay first.
const SCENARIOS = [
  {
    id: "payment", name: "Payment trouble", icon: "💳", expect: "Payment friction → Operations",
    steps: [["Views headphones", "view_product", { product_id: "P2" }], ["Adds to cart", "add_to_cart", { product_id: "P2" }],
      ["Opens cart (sees shipping)", "view_cart"], ["pay", "Pays by card: declined", "fail"], ["pay", "Retries: declined again", "fail"],
      ["Waits 20 minutes", "idle", { minutes: 20 }]],
  },
  {
    id: "delivery", name: "Delivery worrier", icon: "🚚", expect: "Delivery friction → Operations",
    steps: [["Views fitness band", "view_product", { product_id: "P5" }], ["Adds to cart", "add_to_cart", { product_id: "P5" }],
      ["Opens cart", "view_cart"], ["Checks delivery date", "delivery_check"], ["Checks again", "delivery_check"],
      ["And again", "delivery_check"], ["Waits 15 minutes", "idle", { minutes: 15 }]],
  },
  {
    id: "price", name: "Shipping shock", icon: "🏷️", expect: "Price friction → Marketing",
    steps: [["Views water bottle", "view_product", { product_id: "P3" }], ["Adds bottle", "add_to_cart", { product_id: "P3" }],
      ["Adds mug set", "add_to_cart", { product_id: "P6" }], ["Opens cart, sees ₹328 shipping", "view_cart"],
      ["Removes mug set", "remove_from_cart", { product_id: "P6" }], ["Removes bottle", "remove_from_cart", { product_id: "P3" }],
      ["Waits 10 minutes", "idle", { minutes: 10 }]],
  },
  {
    id: "unhappy", name: "Unhappy customer", icon: "😠", expect: "Support friction → Customer service + agent draft",
    steps: [["Views shoes", "view_product", { product_id: "P1" }], ["Adds to cart", "add_to_cart", { product_id: "P1" }],
      ["Leaves 1-star feedback", "feedback", { rating: 1, text: "Delivery was late last time and support never replied. Very disappointed." }],
      ["Waits 10 minutes", "idle", { minutes: 10 }]],
  },
  {
    id: "recovered", name: "Recovered sale", icon: "✅", expect: "Payment friction, then buys after the nudge",
    steps: [["Views backpack", "view_product", { product_id: "P4" }], ["Adds to cart", "add_to_cart", { product_id: "P4" }],
      ["Opens cart", "view_cart"], ["pay", "Pays by card: declined", "fail"], ["Waits 15 minutes", "idle", { minutes: 15 }],
      ["wait", "Recovery message arrives…"], ["pay", "Retries with UPI: success", "success", "upi"], ["Order placed", "purchase"]],
  },
  {
    id: "happy", name: "Happy buyer", icon: "🛍️", expect: "No friction, no intervention",
    steps: [["Views headphones", "view_product", { product_id: "P2" }], ["Adds to cart", "add_to_cart", { product_id: "P2" }],
      ["Opens cart", "view_cart"], ["pay", "Pays by card: success", "success"], ["Order placed", "purchase"]],
  },
];

export default function Simulator() {
  const [sessionId, setSessionId] = useState(null);
  const [log, setLog] = useState([]);
  const [running, setRunning] = useState(null);
  const [msg, setMsg] = useState("");
  const [rate, setRate] = useState(20);

  async function run(sc) {
    const sid = newSessionId();
    const customer = `sim-${sc.id}-${Math.floor(Math.random() * 1e5)}@example.com`;
    setSessionId(sid); setLog([]); setRunning(sc.id);
    const add = (t) => setLog((l) => [...l, t]);
    try {
      for (const step of sc.steps) {
        if (step[0] === "wait") {
          add("⏳ " + step[1]);
          await sleep(4500);
          continue;
        }
        if (step[0] === "pay") {
          const [, label, force, method = "card"] = step;
          const res = await post("/mock-pay/charge", { session_id: sid, amount: 2199, method, force });
          await sendEvent(sid, customer, "payment_attempt", { status: res.status, method, reason: res.reason });
          add(`${res.status === "success" ? "✅" : "❌"} ${label} (mock gateway: ${res.status}${res.reason ? ", " + res.reason : ""})`);
        } else {
          const [label, type, payload] = step;
          await sendEvent(sid, customer, type, payload || {});
          add("➡️ " + label);
        }
        await sleep(450);
      }
      add("🏁 Journey finished. Watch the session panel update.");
    } catch (e) {
      add("⚠️ " + e.message);
    }
    setRunning(null);
  }

  async function seed() {
    setMsg("Adding 30 background shoppers…");
    await post("/api/demo/seed?count=30");
    setMsg("Added 30 background shoppers. Open the dashboard in a few seconds.");
  }
  async function reset() {
    await post("/api/demo/reset");
    setSessionId(null); setLog([]);
    setMsg("Demo data cleared.");
  }
  async function setFailure(v) {
    setRate(v);
    await post("/mock-pay/config", { failure_rate: v / 100 });
  }

  return (
    <div className="grid-2">
      <div>
        <div className="panel">
          <h2>Scenario simulator</h2>
          <p className="muted">Each scenario plays a scripted shopper through the storefront's event API. The event stream worker, risk model, mock LLM and recovery engine react in real time.</p>
          <div className="scenarios">
            {SCENARIOS.map((sc) => (
              <button key={sc.id} className="scenario" disabled={!!running} onClick={() => run(sc)}>
                <span className="icon">{sc.icon}</span>
                <b>{sc.name}</b>
                <small>{sc.expect}</small>
                {running === sc.id && <span className="spinner">running…</span>}
              </button>
            ))}
          </div>
        </div>
        <div className="panel">
          <h3>Journey log</h3>
          {log.length === 0 ? <p className="muted">Pick a scenario to start.</p> :
            <ol className="log">{log.map((l, i) => <li key={i}>{l}</li>)}</ol>}
        </div>
        <div className="panel">
          <h3>Demo controls</h3>
          <div className="row gap">
            <button onClick={seed}>Add 30 background shoppers</button>
            <button className="ghost" onClick={reset}>Reset demo data</button>
          </div>
          <label className="slider">
            Mock payment gateway failure rate (for storefront payments without a forced result): <b>{rate}%</b>
            <input type="range" min="0" max="100" value={rate} onChange={(e) => setFailure(Number(e.target.value))} />
          </label>
          {msg && <p className="muted small">{msg}</p>}
        </div>
      </div>
      <div>{sessionId ? <SessionPanel sessionId={sessionId} /> :
        <div className="panel"><h3>Live session</h3><p className="muted">The session's snapshot, risk score, friction tags, mock LLM reasoning and customer inbox appear here.</p></div>}</div>
    </div>
  );
}
