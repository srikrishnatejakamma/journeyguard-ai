// Browser-only demo backend for GitHub Pages.
// It answers the same API routes as the Python backend, using a JavaScript port of the
// same logic, and keeps its data in localStorage. Nothing leaves the browser.
import MODEL from "./model.json";

const KEY = "jg-demo-db";
const now = () => Date.now() / 1000;
const empty = () => ({ events: [], sessions: {}, interventions: [], notifications: [], log: [], ids: { e: 0, i: 0, n: 0, l: 0 } });
let db = (() => { try { return JSON.parse(localStorage.getItem(KEY)) || empty(); } catch { return empty(); } })();
const save = () => localStorage.setItem(KEY, JSON.stringify(db));

const PRODUCTS = [
  { id: "P1", name: "Trail Running Shoes", price: 3499, shipping: 199, delivery_days: "3-5", emoji: "👟" },
  { id: "P2", name: "Noise-Cancelling Headphones", price: 7999, shipping: 0, delivery_days: "2-4", emoji: "🎧" },
  { id: "P3", name: "Stainless Water Bottle", price: 699, shipping: 149, delivery_days: "4-6", emoji: "🧴" },
  { id: "P4", name: "Laptop Backpack", price: 2199, shipping: 149, delivery_days: "3-5", emoji: "🎒" },
  { id: "P5", name: "Smart Fitness Band", price: 2999, shipping: 99, delivery_days: "5-7", emoji: "⌚" },
  { id: "P6", name: "Ceramic Coffee Mug Set", price: 899, shipping: 179, delivery_days: "6-8", emoji: "☕" },
];
const OWNERS = { payment: "Operations", delivery: "Operations", price: "Marketing", product: "Product", support: "Customer service" };
const HIGH = 0.7, MEDIUM = 0.3, INTERVENE = 0.3;
let failureRate = 0.2;

// ---- Module 2: anonymization and snapshots ----
function anonymize(id) {
  let h = 0x811c9dc5;
  for (const ch of "journeyguard-demo-salt" + id) { h ^= ch.charCodeAt(0); h = Math.imul(h, 0x01000193) >>> 0; }
  return "CUS-" + h.toString(16).toUpperCase().padStart(8, "0").slice(0, 6);
}
const newSession = (sid, token, source, ts) => ({
  session_id: sid, customer_token: token, source, started: ts, updated: ts, product_views: 0, cart_items: 0, cart_removals: 0,
  shipping_viewed: 0, removed_after_shipping: 0, payment_attempts: 0, payment_failures: 0, delivery_checks: 0, idle_minutes: 0,
  negative_feedback: 0, feedback_text: null, feedback_theme: null, purchased: 0, recovered: 0, dirty: 0, risk: null,
  risk_level: null, primary_friction: null, frictions: [], response_checked: 0,
});

function apply(s, type, p) {
  if (type !== "idle") s.idle_minutes = 0;
  if (type === "view_product") s.product_views++;
  else if (type === "add_to_cart") s.cart_items++;
  else if (type === "remove_from_cart") { s.cart_items = Math.max(0, s.cart_items - 1); s.cart_removals++; if (s.shipping_viewed) s.removed_after_shipping++; }
  else if (type === "view_cart") s.shipping_viewed = 1;
  else if (type === "delivery_check") s.delivery_checks++;
  else if (type === "payment_attempt") { s.payment_attempts++; if (p.status !== "success") s.payment_failures++; }
  else if (type === "purchase") { s.purchased = 1; s.cart_items = 0; }
  else if (type === "idle") s.idle_minutes += Number(p.minutes || 0);
  else if (type === "feedback") {
    const r = feedbackTheme({ text: String(p.text || ""), rating: Number(p.rating ?? 3) });
    s.feedback_text = String(p.text || "").slice(0, 500); s.feedback_theme = r.theme;
    if (r.sentiment === "negative") s.negative_feedback = 1;
  }
}

function processNewEvents() {
  for (const ev of db.events) {
    if (ev.processed) continue;
    const s = db.sessions[ev.session_id] ||= newSession(ev.session_id, ev.customer_token, ev.payload._source || "live", ev.ts);
    apply(s, ev.type, ev.payload);
    if (ev.type === "purchase" && db.interventions.some((i) => i.session_id === s.session_id)) s.recovered = 1;
    s.updated = ev.ts; s.dirty = 1; ev.processed = 1;
  }
}

// ---- Module 3: risk model and feedback themes ----
function predict(snap) {
  const z = MODEL.features.map((f, k) => ((Number(snap[f]) || 0) - MODEL.mean[k]) / MODEL.scale[k]);
  const contrib = z.map((v, k) => v * MODEL.coef[k]);
  const p = 1 / (1 + Math.exp(-(MODEL.intercept + contrib.reduce((a, b) => a + b, 0))));
  const drivers = MODEL.features.map((f, k) => ({ feature: MODEL.labels[f], impact: Math.round(contrib[k] * 100) / 100 }))
    .filter((d) => d.impact > 0.05).sort((a, b) => b.impact - a.impact).slice(0, 3);
  return { risk: Math.round(p * 1000) / 1000, level: p > HIGH ? "high" : p >= MEDIUM ? "medium" : "low", drivers, model: "logistic_regression", mock_endpoint: true };
}
const THEMES = {
  delivery: ["late", "delivery", "delay", "shipping time", "arrive", "courier", "not delivered"],
  price: ["expensive", "price", "costly", "shipping charge", "fee", "overpriced"],
  payment: ["payment", "card", "upi", "declined", "otp", "charged", "refund"],
  product: ["quality", "broken", "size", "description", "fake", "damaged"],
  support: ["support", "no response", "rude", "agent", "help"],
};
const NEG = ["bad", "worst", "late", "angry", "broken", "never", "not", "poor", "declined", "terrible", "disappointed", "expensive"];
function feedbackTheme({ text, rating = 3 }) {
  const t = text.toLowerCase();
  let theme = "other", best = 0;
  for (const [k, words] of Object.entries(THEMES)) { const sc = words.filter((w) => t.includes(w)).length; if (sc > best) { best = sc; theme = k; } }
  const neg = NEG.filter((w) => t.includes(w)).length;
  return { theme, sentiment: rating <= 2 || neg >= 2 ? "negative" : rating >= 4 ? "positive" : "neutral" };
}

// ---- Module 4: friction rules, mock LLM, notifications, recovery ----
function detectFrictions(s) {
  const out = [];
  if (s.payment_failures >= 1) {
    const ev = [`${s.payment_failures} failed payment attempt(s)`];
    if (s.idle_minutes >= 10) ev.push(`${Math.round(s.idle_minutes)} minutes idle at checkout after the failure`);
    out.push({ type: "payment", strength: 2 * s.payment_failures + (s.idle_minutes >= 10 ? 1 : 0), evidence: ev });
  }
  if (s.delivery_checks >= 2) out.push({ type: "delivery", strength: s.delivery_checks, evidence: [`checked delivery dates ${s.delivery_checks} times`] });
  if (s.removed_after_shipping >= 1) out.push({ type: "price", strength: 2 * s.removed_after_shipping, evidence: [`removed ${s.removed_after_shipping} item(s) after shipping charges were shown`] });
  if (s.negative_feedback) out.push({ type: "support", strength: 3, evidence: [`negative feedback about ${s.feedback_theme || "other"}: "${(s.feedback_text || "").slice(0, 80)}"`] });
  if (s.product_views >= 8 && s.cart_items === 0) out.push({ type: "product", strength: 1, evidence: [`viewed ${s.product_views} product pages without adding to cart`] });
  return out.sort((a, b) => b.strength - a.strength);
}
const TEMPLATES = {
  payment: ["Payment friction: the customer tried to pay but the payment did not go through.",
    "Offer an alternative payment method (UPI, net banking or cash on delivery), keep the cart saved and send a one-tap retry link.",
    "Your payment didn't go through, but your cart is saved. Would you like to try UPI or cash on delivery instead?"],
  delivery: ["Delivery uncertainty: the customer keeps checking delivery dates before committing.",
    "Show a clear delivery estimate on the cart page and offer express delivery where available.",
    "Good news: your items can reach you in 3 to 5 days, and express delivery is available at checkout."],
  price: ["Pricing friction: the customer removed items after seeing the shipping charges.",
    "Show how close the cart is to free shipping and offer an eligible shipping discount.",
    "You're close to free shipping! Add a little more to your cart and shipping is on us."],
  support: ["Customer dissatisfaction: the customer left negative feedback.",
    "Open a support ticket and send an agent-reviewed reply within the hour.",
    "We're sorry about your experience. A support specialist is looking into it and will reach out shortly."],
  product: ["Product information friction: the customer browsed many products without choosing one.",
    "Send an AI-generated comparison of the products the customer viewed most.",
    "Still deciding? Here's a quick side-by-side comparison of the products you looked at."],
};
function reason({ snapshot, frictions, risk }) {
  const primary = frictions[0];
  let [cause, action, message] = TEMPLATES[primary.type];
  const evidence = [...primary.evidence, ...(risk.drivers || []).map((d) => `risk model driver: ${d.feature}`)];
  const secondary = frictions[1]?.type || null;
  if (secondary === "delivery" && primary.type !== "delivery") { action += " Also show the delivery estimate."; message += " Your order is estimated to arrive in 3 to 5 days."; }
  const assisted = primary.type === "support" || snapshot.negative_feedback
    ? `Hi, thank you for telling us about the issue with ${snapshot.feedback_theme || "your order"}. I'm sorry it wasn't the experience you expected. I've checked your session and I'd like to make this right: [agent to add resolution]. (Draft for agent review, not sent automatically.)`
    : null;
  return { likely_cause: cause, secondary_cause: secondary, evidence, recommended_action: action, customer_message: message,
    owning_team: OWNERS[primary.type], assisted_reply: assisted, model: "mock-llm-v1", mock: true };
}
function notify(n) {
  db.notifications.push({ id: ++db.ids.n, ...n, ts: now() });
  return { notification_id: db.ids.n, delivered: true, mock: true };
}
function logCall(service, method, path, ms) { db.log.push({ id: ++db.ids.l, service, method, path, status: 200, ms, ts: now() }); if (db.log.length > 2000) db.log.splice(0, 500); }
// Internal service calls are logged like HTTP calls between cloud services.
function svc(service, path, fn) { const t = performance.now(); const r = fn(); logCall(service, "POST", path, performance.now() - t + 1); return r; }

const FEATS = MODEL.features;
function runRecovery() {
  for (const s of Object.values(db.sessions)) {
    if (!s.dirty) continue;
    s.dirty = 0;
    if (s.purchased) { s.risk = 0; s.risk_level = "purchased"; continue; }
    const risk = svc("Mock ML endpoint", "/mock-ml/predict", () => predict(s));
    const fr = detectFrictions(s);
    s.risk = risk.risk; s.risk_level = risk.level; s.frictions = fr; s.primary_friction = fr[0]?.type || null;
    if (!fr.length || risk.risk < INTERVENE || db.interventions.some((i) => i.session_id === s.session_id && i.friction === fr[0].type)) continue;
    const out = svc("Mock LLM service", "/mock-llm/reason", () => reason({ snapshot: s, frictions: fr, risk }));
    db.interventions.push({ id: ++db.ids.i, session_id: s.session_id, customer_token: s.customer_token, friction: fr[0].type,
      owner_team: out.owning_team, cause: out.likely_cause, evidence: out.evidence, action: out.recommended_action,
      customer_message: out.customer_message, assisted_reply: out.assisted_reply, risk: risk.risk, ts: now() });
    const base = { session_id: s.session_id, customer_token: s.customer_token };
    svc("Mock notification service", "/mock-notify/send", () => notify({ ...base, channel: "in-app", recipient: s.customer_token, message: out.customer_message }));
    svc("Mock notification service", "/mock-notify/send", () => notify({ ...base, channel: "team-queue", recipient: out.owning_team, message: `[${risk.level.toUpperCase()} ${Math.round(risk.risk * 100)}%] ${out.recommended_action}` }));
    if (out.assisted_reply) svc("Mock notification service", "/mock-notify/send", () => notify({ ...base, channel: "agent-ticket", recipient: "Customer service", message: out.assisted_reply }));
  }
}

// ---- Module 5: dashboard, health, demo tools ----
const RESPONSE = { payment: 0.45, delivery: 0.4, price: 0.35, product: 0.25, support: 0.15 }; // made-up demo assumptions
function simulateResponses() {
  const cutoff = now() - 4;
  for (const s of Object.values(db.sessions)) {
    if (s.source !== "seed" || s.purchased || s.response_checked) continue;
    const i = db.interventions.find((x) => x.session_id === s.session_id && x.ts < cutoff);
    if (!i) continue;
    s.response_checked = 1;
    if (Math.random() < (RESPONSE[i.friction] ?? 0.2)) {
      queue(s.session_id, s.customer_token, "payment_attempt", { status: "success", method: "upi", _source: "seed" });
      queue(s.session_id, s.customer_token, "purchase", { _source: "seed" });
    }
  }
}
function queue(session_id, token, type, payload) {
  db.events.push({ id: ++db.ids.e, session_id, customer_token: token, type, payload, ts: now(), processed: 0 });
  if (db.events.length > 5000) db.events = db.events.filter((e) => !e.processed).concat(db.events.filter((e) => e.processed).slice(-3000));
}
const pick = (a) => a[Math.floor(Math.random() * a.length)];
const rint = (a, b) => a + Math.floor(Math.random() * (b - a + 1));
function journey() {
  const steps = Array.from({ length: rint(1, 9) }, () => ["view_product", { product_id: `P${rint(1, 6)}` }]);
  const r = Math.random() * 100;
  const kind = r < 35 ? "buyer" : r < 53 ? "payment" : r < 67 ? "delivery" : r < 81 ? "price" : r < 88 ? "unhappy" : "browser";
  if (kind === "browser") return [...steps, ["idle", { minutes: rint(5, 25) }]];
  for (let k = rint(1, 3); k > 0; k--) steps.push(["add_to_cart", { product_id: `P${rint(1, 6)}` }]);
  steps.push(["view_cart", {}]);
  const rep = (n, st) => Array.from({ length: n }, () => st);
  if (kind === "delivery") steps.push(...rep(rint(2, 4), ["delivery_check", {}]), ["idle", { minutes: rint(5, 20) }]);
  if (kind === "price") steps.push(...rep(rint(1, 2), ["remove_from_cart", {}]), ["idle", { minutes: rint(5, 20) }]);
  if (kind === "payment") steps.push(...rep(rint(1, 3), ["payment_attempt", { status: "failed" }]), ["idle", { minutes: rint(5, 25) }]);
  if (kind === "unhappy") steps.push(["feedback", { rating: 1, text: pick(["Delivery was late last time and support never replied", "Too expensive, shipping charge is a bad surprise", "Payment declined twice, terrible experience"]) }], ["idle", { minutes: 10 }]);
  if (kind === "buyer" || Math.random() < 0.25) steps.push(["payment_attempt", { status: "success" }], ["purchase", {}]);
  return steps;
}

function summary() {
  const S = Object.values(db.sessions);
  const withCart = S.filter((s) => s.cart_items > 0 || s.purchased || s.cart_removals > 0).length;
  const notBought = S.filter((s) => (s.cart_items > 0 || s.cart_removals > 0) && !s.purchased).length;
  const intervened = new Set(db.interventions.map((i) => i.session_id)).size;
  const recovered = S.filter((s) => s.recovered).length;
  const count = (key) => Object.entries(db.interventions.reduce((m, i) => ((m[i[key]] = (m[i[key]] || 0) + 1), m), {}))
    .map(([k, n]) => ({ [key]: k, n })).sort((a, b) => b.n - a.n);
  return { sessions: S.length, high_risk: S.filter((s) => s.risk_level === "high").length,
    cart_abandonment_rate: withCart ? Math.round((notBought / withCart) * 1000) / 1000 : 0, intervened, recovered,
    recovery_rate: intervened ? Math.round((recovered / intervened) * 1000) / 1000 : 0,
    frictions: count("friction").map(({ friction, n }) => ({ friction, n })), teams: count("owner_team").map(({ owner_team, n }) => ({ owner_team, n })),
    note: "Simulated data running in your browser, not real results." };
}
function health() {
  const since = now() - 600, names = ["API gateway: events", "Mock payment gateway", "Mock ML endpoint", "Mock LLM service", "Mock notification service"];
  const services = names.map((name) => {
    const L = db.log.filter((l) => l.service === name && l.ts > since);
    return { service: name, status: "up", calls: L.length, avg_ms: L.length ? Math.round((L.reduce((a, l) => a + l.ms, 0) / L.length) * 10) / 10 : 0,
      max_ms: L.length ? Math.round(Math.max(...L.map((l) => l.ms)) * 10) / 10 : 0, errors: 0, last: L.length ? L[L.length - 1].ts : null };
  });
  services.push({ service: "Event stream worker", status: "up", calls: null, avg_ms: null, max_ms: null, errors: 0, last: null, backlog: db.events.filter((e) => !e.processed).length });
  return { services, recent: db.log.slice(-25).reverse(), window: "last 10 minutes" };
}
const sessionView = (id) => {
  const s = db.sessions[id];
  return { session: s || null, interventions: s ? db.interventions.filter((i) => i.session_id === id) : [], notifications: s ? db.notifications.filter((n) => n.session_id === id) : [] };
};

// ---- Router ----
function route(method, url, body) {
  const u = new URL(url, location.origin), p = u.pathname.replace(/^.*?(\/(api|mock-[a-z]+)\/)/, "$1"), q = u.searchParams;
  if (p === "/api/products") return { products: PRODUCTS, free_shipping_threshold: 4999 };
  if (p === "/api/events" && method === "POST") {
    const token = anonymize(body.customer_id);
    queue(body.session_id, token, body.type, { ...(body.payload || {}), _source: body.source || "live" });
    return { event_id: db.ids.e, customer_token: token, queued: true };
  }
  if (p.startsWith("/api/sessions/")) return sessionView(decodeURIComponent(p.split("/").pop()));
  if (p === "/api/events/recent") return { events: db.events.slice(-Number(q.get("limit") || 30)).reverse() };
  if (p === "/mock-pay/charge") {
    const ok = body.force === "fail" ? false : body.force === "success" ? true : Math.random() >= failureRate;
    return { transaction_id: "TXN-" + Math.random().toString(16).slice(2, 12).toUpperCase(), status: ok ? "success" : "failed",
      reason: ok ? null : pick(["Bank declined", "OTP timeout", "Gateway error"]), method: body.method, amount: body.amount, mock: true };
  }
  if (p === "/mock-pay/config") { failureRate = Math.max(0, Math.min(1, body.failure_rate)); return { failure_rate: failureRate }; }
  if (p === "/mock-ml/predict") return predict(body);
  if (p === "/mock-ml/metrics") return MODEL.metrics;
  if (p === "/mock-ml/feedback-theme") return feedbackTheme(body);
  if (p === "/mock-llm/reason") return reason(body);
  if (p === "/mock-notify/send") return notify(body);
  if (p === "/api/inbox") {
    let N = db.notifications;
    if (q.get("session_id")) N = N.filter((n) => n.session_id === q.get("session_id"));
    if (q.get("channel")) N = N.filter((n) => n.channel === q.get("channel"));
    return { notifications: N.slice(-Number(q.get("limit") || 50)).reverse() };
  }
  if (p === "/api/dashboard/summary") return summary();
  if (p === "/api/dashboard/interventions") {
    const team = q.get("team");
    return { interventions: db.interventions.filter((i) => !team || i.owner_team === team)
      .map((i) => ({ ...i, purchased: db.sessions[i.session_id]?.purchased || 0, current_risk: db.sessions[i.session_id]?.risk, risk_level: db.sessions[i.session_id]?.risk_level }))
      .sort((a, b) => b.risk - a.risk || b.id - a.id).slice(0, 100) };
  }
  if (p === "/api/dashboard/sessions") return { sessions: Object.values(db.sessions).sort((a, b) => b.updated - a.updated).slice(0, 100) };
  if (p === "/api/health") return health();
  if (p === "/api/demo/reset") { db = empty(); return { reset: true }; }
  if (p === "/api/demo/seed") {
    const n = Math.min(200, Number(q.get("count") || 30));
    for (let k = 0; k < n; k++) {
      const sid = "BG-" + Math.random().toString(16).slice(2, 10), token = anonymize(`bg-shopper-${rint(1, 10000)}@example.com`);
      for (const [t, pl] of journey()) queue(sid, token, t, { ...pl, _source: "seed" });
    }
    return { seeded: n };
  }
  if (p === "/api/whatif") {
    const snap = Object.fromEntries(FEATS.map((f) => [f, f === "idle_minutes" ? Number(body[f] || 0) : Math.trunc(body[f] || 0)]));
    const risk = predict(snap), fr = detectFrictions({ ...snap, feedback_text: "", feedback_theme: null });
    return { risk, frictions: fr, would_intervene: fr.length > 0 && risk.risk >= INTERVENE, owner: fr[0] ? OWNERS[fr[0].type] : null };
  }
  return null;
}

const SERVICE_OF = [["/api/events", "API gateway: events"], ["/mock-pay", "Mock payment gateway"], ["/mock-ml", "Mock ML endpoint"], ["/mock-llm", "Mock LLM service"], ["/mock-notify", "Mock notification service"]];

export function installMockServer() {
  const realFetch = window.fetch.bind(window);
  window.fetch = async (input, init = {}) => {
    const url = typeof input === "string" ? input : input.url;
    const method = (init.method || "GET").toUpperCase();
    const t = performance.now();
    const body = init.body ? JSON.parse(init.body) : {};
    const res = route(method, url, body);
    if (res === null) return realFetch(input, init);
    const path = new URL(url, location.origin).pathname;
    const svcName = SERVICE_OF.find(([pre]) => path.includes(pre))?.[1];
    if (svcName && method === "POST") logCall(svcName, method, path, performance.now() - t + 1);
    save();
    return new Response(JSON.stringify(res), { status: 200, headers: { "Content-Type": "application/json" } });
  };
  // Event stream worker + scheduler, same 1.5 s cadence as the Python backend.
  setInterval(() => { processNewEvents(); runRecovery(); simulateResponses(); save(); }, 1500);
}
