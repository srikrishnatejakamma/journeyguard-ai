const asJson = async (r) => {
  if (!r.ok) throw new Error(`${r.status} ${await r.text()}`);
  return r.json();
};

export const get = (path) => fetch(path).then(asJson);
export const post = (path, body) =>
  fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) }).then(asJson);

export const newSessionId = () => "S-" + Math.random().toString(36).slice(2, 10).toUpperCase();

// Module 1 -> Module 2: every shopper action becomes an event on the mock event stream.
export const sendEvent = (session_id, customer_id, type, payload = {}) =>
  post("/api/events", { session_id, customer_id, type, payload });

export const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

export const pct = (x) => (x == null ? "-" : `${Math.round(x * 100)}%`);
export const rupees = (x) => "₹" + Number(x).toLocaleString("en-IN");
