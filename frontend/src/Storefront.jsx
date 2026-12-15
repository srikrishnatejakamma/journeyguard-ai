import React, { useEffect, useState } from "react";
import { get, newSessionId, post, rupees, sendEvent } from "./api.js";
import SessionPanel from "./SessionPanel.jsx";

const SHOPPERS = ["asha@example.com", "rahul@example.com", "meera@example.com", "dev@example.com"];

export default function Storefront() {
  const [catalog, setCatalog] = useState({ products: [], free_shipping_threshold: 0 });
  const [sessionId, setSessionId] = useState(newSessionId());
  const [shopper, setShopper] = useState(SHOPPERS[0]);
  const [view, setView] = useState("grid");
  const [current, setCurrent] = useState(null);
  const [cart, setCart] = useState([]);
  const [method, setMethod] = useState("card");
  const [force, setForce] = useState("");
  const [status, setStatus] = useState("");
  const [fb, setFb] = useState({ rating: 2, text: "" });

  useEffect(() => { get("/api/products").then(setCatalog); }, []);
  const ev = (type, payload) => sendEvent(sessionId, shopper, type, payload);

  const open = (p) => { setCurrent(p); setView("product"); ev("view_product", { product_id: p.id }); };
  const add = (p) => { setCart((c) => [...c, p]); ev("add_to_cart", { product_id: p.id }); setStatus(`Added ${p.name} to cart`); };
  const remove = (idx) => { const p = cart[idx]; setCart((c) => c.filter((_, i) => i !== idx)); ev("remove_from_cart", { product_id: p.id }); };
  const openCart = () => { setView("cart"); ev("view_cart"); };
  const delivery = (p) => { ev("delivery_check", { product_id: p.id }); setStatus(`Estimated delivery for ${p.name}: ${p.delivery_days} days`); };
  const idle = () => { ev("idle", { minutes: 10 }); setStatus("Simulated 10 minutes of inactivity"); };

  const subtotal = cart.reduce((s, p) => s + p.price, 0);
  const shipping = subtotal >= catalog.free_shipping_threshold || cart.length === 0 ? 0 : cart.reduce((s, p) => s + p.shipping, 0);

  async function pay() {
    const res = await post("/mock-pay/charge", { session_id: sessionId, amount: subtotal + shipping, method, force: force || null });
    await ev("payment_attempt", { status: res.status, method, reason: res.reason });
    if (res.status === "success") {
      await ev("purchase", { amount: subtotal + shipping });
      setCart([]); setView("done");
      setStatus(`Payment successful (${res.transaction_id}, mock)`);
    } else {
      setStatus(`Payment failed: ${res.reason} (mock gateway)`);
    }
  }
  async function sendFeedback() {
    if (!fb.text.trim()) return;
    await ev("feedback", fb);
    setFb({ rating: 2, text: "" });
    setStatus("Feedback sent");
  }
  function newShopper() {
    setSessionId(newSessionId()); setCart([]); setView("grid"); setStatus("New session started");
  }

  return (
    <div className="grid-2">
      <div>
        <div className="panel">
          <div className="row between">
            <h2>ShopSim storefront</h2>
            <div className="row gap">
              <select value={shopper} onChange={(e) => setShopper(e.target.value)}>
                {SHOPPERS.map((s) => <option key={s}>{s}</option>)}
              </select>
              <button className="ghost" onClick={newShopper}>New session</button>
              <button onClick={openCart}>🛒 Cart ({cart.length})</button>
            </div>
          </div>
          <p className="muted small">The raw email is sent once and replaced by an anonymized token in the backend. Every click below becomes an event.</p>
          {status && <div className="status">{status}</div>}

          {view === "grid" && (
            <div className="products">
              {catalog.products.map((p) => (
                <div key={p.id} className="product" onClick={() => open(p)}>
                  <div className="emoji">{p.emoji}</div>
                  <b>{p.name}</b>
                  <span>{rupees(p.price)}</span>
                </div>
              ))}
            </div>
          )}

          {view === "product" && current && (
            <div className="detail">
              <div className="emoji big">{current.emoji}</div>
              <div>
                <h3>{current.name}</h3>
                <p className="price">{rupees(current.price)}</p>
                <p className="muted">Shipping {current.shipping ? rupees(current.shipping) : "free"} · free above {rupees(catalog.free_shipping_threshold)}</p>
                <div className="row gap">
                  <button onClick={() => add(current)}>Add to cart</button>
                  <button className="ghost" onClick={() => delivery(current)}>Check delivery date</button>
                  <button className="ghost" onClick={() => setView("grid")}>Back</button>
                </div>
              </div>
            </div>
          )}

          {view === "cart" && (
            <div>
              <h3>Your cart</h3>
              {cart.length === 0 ? <p className="muted">Cart is empty.</p> : (
                <table>
                  <tbody>
                    {cart.map((p, i) => (
                      <tr key={i}><td>{p.emoji} {p.name}</td><td>{rupees(p.price)}</td>
                        <td><button className="link" onClick={() => remove(i)}>Remove</button></td></tr>
                    ))}
                    <tr><td>Shipping</td><td colSpan="2"><b>{shipping ? rupees(shipping) : "Free"}</b></td></tr>
                    <tr><td><b>Total</b></td><td colSpan="2"><b>{rupees(subtotal + shipping)}</b></td></tr>
                  </tbody>
                </table>
              )}
              {cart.length > 0 && (
                <div className="checkout">
                  <select value={method} onChange={(e) => setMethod(e.target.value)}>
                    <option value="card">Card</option><option value="upi">UPI</option><option value="netbanking">Net banking</option><option value="cod">Cash on delivery</option>
                  </select>
                  <select value={force} onChange={(e) => setForce(e.target.value)}>
                    <option value="">Gateway decides (failure rate)</option>
                    <option value="fail">Force: payment fails</option>
                    <option value="success">Force: payment succeeds</option>
                  </select>
                  <button onClick={pay}>Pay {rupees(subtotal + shipping)}</button>
                  <button className="ghost" onClick={() => cart[0] && delivery(cart[0])}>Check delivery date</button>
                </div>
              )}
              <button className="ghost" onClick={() => setView("grid")}>Continue shopping</button>
            </div>
          )}

          {view === "done" && <p>🎉 Order placed. <button className="link" onClick={() => setView("grid")}>Shop again</button></p>}

          <div className="row gap top">
            <button className="ghost" onClick={idle}>⏱ Simulate 10 minutes idle</button>
          </div>
        </div>
        <div className="panel">
          <h3>Leave feedback</h3>
          <div className="row gap">
            <select value={fb.rating} onChange={(e) => setFb({ ...fb, rating: Number(e.target.value) })}>
              {[1, 2, 3, 4, 5].map((r) => <option key={r} value={r}>{"★".repeat(r)}</option>)}
            </select>
            <input placeholder="e.g. Delivery was late and support never replied" value={fb.text}
              onChange={(e) => setFb({ ...fb, text: e.target.value })} />
            <button onClick={sendFeedback}>Send</button>
          </div>
        </div>
      </div>
      <div><SessionPanel sessionId={sessionId} /></div>
    </div>
  );
}
