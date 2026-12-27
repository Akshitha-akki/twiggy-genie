import React, { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import './style.css';
import Profile from './Profile.jsx';

// const API = 'http://127.0.0.1:8000';
const API = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000';


const CITY_COORDS = {
  Bengaluru: { line1: 'MG Road, Indiranagar', lat: 12.9716, lng: 77.5946 },
  Mumbai: { line1: 'Linking Road, Bandra West', lat: 19.076, lng: 72.8777 },
  Delhi: { line1: 'Connaught Place, Block B', lat: 28.7041, lng: 77.1025 },
  Hyderabad: { line1: 'Banjara Hills, Road No. 12', lat: 17.385, lng: 78.4867 },
  Chennai: { line1: 'Anna Nagar, 2nd Avenue', lat: 13.0827, lng: 80.2707 },
  Pune: { line1: 'Koregaon Park, Lane 5', lat: 18.5204, lng: 73.8567 },
};

const TOOL_LABELS = {
  set_delivery_address: "Setting delivery address",
  search_restaurants: "Searching local restaurants",
  get_menu: "Reading restaurant menu",
  add_to_cart: "Updating cart",
  view_cart: "Viewing cart",
  preview_order: "Calculating total & preview",
  place_order: "Placing confirmed order",
  track_order: "Checking live order status",
  cancel_order: "Canceling order",
  get_my_orders: "Checking past orders & favorites",
  get_usual_order: "Checking your usual favorites",
  get_weather_and_time_context: "Checking local weather & mealtime",
  clear_cart: "Clearing cart",
};

function App() {
  const [token, setToken] = useState(sessionStorage.getItem('token') || '');
  const [mode, setMode] = useState('signup');

  // NEW: Control Home and Profile pages
  const [page, setPage] = useState('home');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [city, setCity] = useState('Bengaluru');
  const [diet, setDiet] = useState('veg');
  const [budget, setBudget] = useState(500);
  const [allergens, setAllergens] = useState('');
  const [address, setAddress] = useState('');
  const [lat, setLat] = useState('');
  const [lng, setLng] = useState('');

  const [messages, setMessages] = useState([]);
  const [trace, setTrace] = useState([]);
  const [text, setText] = useState('');
  const [cart, setCart] = useState(null);
  const [preview, setPreview] = useState(null);
  const [orders, setOrders] = useState([]);
  const [trackingMessage, setTrackingMessage] = useState('');
  const [trackingError, setTrackingError] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [refreshing, setRefreshing] = useState(false);
  const [success, setSuccess] = useState('');
  const [listening, setListening] = useState(false);
  const [voiceOut, setVoiceOut] = useState(true);


  function formatMessage(text) {
  if (!text) return null;
  return text.split('\n').map((line, idx) => {
    const clean = line.replace(/^[•*-]\s*\*\*(.+?)\*\*:?/, '$1').trim();
    const isHeading =
      (/^\*\*.+\*\*:?$/.test(line.trim()) || /^[A-Z][A-Z\s&]{3,}:?$/.test(clean)) &&
      clean.length < 45;

    if (isHeading) {
      return (
        <div key={idx} style={{ fontWeight: '700', marginTop: idx === 0 ? 0 : '8px' }}>
          {clean.replace(/\*\*/g, '')}
        </div>
      );
    }

    const parts = line.split(/\*\*(.+?)\*\*/g);
    return (
      <div key={idx}>
        {parts.map((part, i) => (i % 2 === 1 ? <strong key={i}>{part}</strong> : part))}
      </div>
    );
  });
}
// For voice 
  function speakText(replyText) {
    if (!voiceOut || !('speechSynthesis' in window) || !replyText) return;
    window.speechSynthesis.cancel();
    const clean = replyText.replace(/[*#_`•]/g, '').replace(/₹/g, 'rupees ');
    const utterance = new SpeechSynthesisUtterance(clean);
    utterance.lang = 'en-IN';
    utterance.rate = 1.02;
    window.speechSynthesis.speak(utterance);
  }

  function startVoiceInput() {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
      setError('Voice recognition is not supported in this browser. Try Chrome or Edge.');
      return;
    }
    const rec = new SpeechRecognition();
    rec.lang = 'en-IN';
    rec.interimResults = false;
    rec.maxAlternatives = 1;
    setListening(true);
    setError('');
    rec.onresult = (e) => {
      const transcript = e.results[0][0].transcript;
      setText('');
      sendPrompt(transcript);
    };
    rec.onerror = (e) => {
      setError(`Voice error: ${e.error}`);
      setListening(false);
    };
    rec.onend = () => setListening(false);
    rec.start();
  }

  async function api(path, method = 'GET', body = null) {
    const r = await fetch(API + path, {
      method,
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: 'Bearer ' + token } : {}),
      },
      body: body ? JSON.stringify(body) : undefined,
    });
    const x = await r.json();
    if (!r.ok) throw Error(typeof x.detail === 'string' ? x.detail : JSON.stringify(x));
    return x;
  }
  async function addFavorite(dishId) {
        try {
          setError('');
          setNotice('');

          await api(
            '/api/favorites/' + dishId,
            'POST'
          );

          setNotice('❤️ Added to Favorites!');
        } catch (e) {
          setError(e.message);
        }
      }

  async function refresh() {
  if (!token) return;
  setRefreshing(true);
  setError('');
  try {
    const [c, o] = await Promise.all([api('/api/cart'), api('/api/orders')]);
    setCart(c);
    setOrders(o);
  } catch (e) {
    setError(e.message);
  } finally {
    setRefreshing(false);
  }
}


  useEffect(() => {
    refresh();
  }, [token]);



  // True SSE (EventSource) live order tracking pushed directly into chat
  useEffect(() => {
    if (!token) return;

    const es = new EventSource(`${API}/api/orders/stream?token=${encodeURIComponent(token)}`);

    es.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        if (data.type === 'order_update' && Array.isArray(data.updates)) {
          const stages = {
            PLACED: '✅ Your order has been placed!',
            ACCEPTED: '👨‍🍳 Restaurant accepted your order!',
            PREPARING: '🍳 Your food is being prepared!',
            OUT_FOR_DELIVERY: '🛵 Your food is out for delivery!',
            DELIVERED: '🎉 Your food has been delivered!',
            CANCELLED: 'Your order has been cancelled.',
          };

          for (const upd of data.updates) {
            const msg = stages[upd.status] || `Order status: ${upd.status}`;
            setTrackingMessage(msg);
            setMessages((m) => [
              ...m,
              {
                who: 'Genie',
                text: `📦 Live Update — Order #${upd.id}\n${msg}`,
              },
            ]);
          }
          refresh();
        }
      } catch (e) {
        setTrackingError('Error parsing live order update.');
      }
    };

    es.onerror = () => {
      // Browser EventSource automatically reconnects if connection drops
    };

    return () => {
      es.close();
    };
  }, [token]);


  function autoFillSignupCoords() {
    const preset = CITY_COORDS[city] || CITY_COORDS.Bengaluru;
    if (!address.trim()) setAddress(preset.line1);
    setLat(String(preset.lat));
    setLng(String(preset.lng));
  }

  async function sign(e) {
    e.preventDefault();
    setError('');
    try {
      const preset = CITY_COORDS[city] || CITY_COORDS.Bengaluru;
      const body =
        mode === 'signup'
          ? {
              email,
              password,
              city,
              diet,
              budget: Number(budget),
              allergens: allergens.split(',').map((x) => x.trim()).filter(Boolean),
              address: {
                line1: address.trim() || preset.line1,
                lat: lat !== '' ? Number(lat) : preset.lat,
                lng: lng !== '' ? Number(lng) : preset.lng,
              },
            }
          : { email, password };
      const x = await api('/api/auth/' + mode, 'POST', body);
      sessionStorage.setItem('token', x.token);
      setToken(x.token);
    } catch (e) {
      setError(e.message);
    }
  }

  async function sendPrompt(customMessage) {
    const question = (customMessage ?? text).trim();
    if (!question || busy) return;
    if (!customMessage) setText('');
    setBusy(true);
    setMessages((m) => [...m, { who: 'You', text: question }, { who: 'Genie', text: '' }]);
    setTrace([]);
    setError('');
    try {
      const r = await fetch(API + '/api/chat/stream', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: 'Bearer ' + token,
        },
        body: JSON.stringify({ message: question }),
      });
      if (!r.ok) throw Error(await r.text());
      const reader = r.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        let pos;
        while ((pos = buffer.indexOf('\n\n')) >= 0) {
          const raw = buffer.slice(0, pos);
          buffer = buffer.slice(pos + 2);
          for (const line of raw.split('\n')) {
            if (line.startsWith('data: ')) {
              const event = JSON.parse(line.slice(6));
              if (event.type === 'text') {
                setMessages((m) =>
                  m.map((x, i) => (i === m.length - 1 ? { ...x, text: x.text + event.text } : x))
                );
              } else if (event.type === 'error') {
                setError(event.message);
              } else if (event.type === 'tool_call' || event.type === 'tool_result') {
                setTrace((t) => [...t, event]);
              }
            }
          }
        }
      }
      // Voice
       setMessages((m) => {
        const last = m[m.length - 1];
        if (last && last.who === 'Genie') speakText(last.text);
        return m;
      });
      await refresh();
      
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function send(e) {
    e.preventDefault();
    await sendPrompt();
  }

  async function doPreview() {
    try {
      setError('');
      const p = await api('/api/orders/preview', 'POST');
      setPreview(p);
      return p;
    } catch (e) {
      setError(e.message);
      return null;
    }
  }

  async function confirm(activePreview = preview) {
    const target = activePreview || (await doPreview());
    if (!target) return;
    try {
      const result = await api('/api/orders/place', 'POST', {
        confirmation_id: target.confirmation_id,
        user_approved: true,
        extra_approved: target.requires_extra_confirmation
          ? window.confirm('Extra confirmation: total above INR 2,000. Place order?')
          : false,
      });
      setPreview(null);
      setMessages((m) => [
        ...m,
        {
          who: 'Genie',
          text: `Awesome—your order ${result.id} is confirmed and heading to the kitchen! 🍲\nNeed anything else? You can cancel this order anytime below, explore more dishes, or ask for help.`,
        },
      ]);
      await refresh();
    } catch (e) {
      setError(e.message);
    }
  }

  async function handleCancelOrder(orderId) {
  try {
    setError('');
    await api(`/api/orders/${orderId}/cancel`, 'POST');
    setMessages((m) => [
      ...m,
      {
        who: 'Genie',
        text: `Done! Order #${orderId} has been cancelled. Want to browse other dishes from the menu?`,
      },
    ]);
    setNotice(`Order #${orderId} cancelled successfully.`);
    await refresh();
  } catch (e) {
    const msg = e.message.includes("can't be canceled") || e.message.includes('Cannot cancel')
      ? `❌ Sorry, Order #${orderId} can't be canceled because the kitchen has already started preparing it.`
      : e.message;

    setError(msg);
    setMessages((m) => [
      ...m,
      {
        who: 'Genie',
        text: msg,
      },
    ]);
    await refresh();
  }
}


  // function handleAutoFillChatAddress() {
  //   const preset = CITY_COORDS[city] || CITY_COORDS.Bengaluru;
  //   sendPrompt(
  //     `Set my delivery address to ${preset.line1}, ${city} with lat ${preset.lat} and lng ${preset.lng}`
  //   );
  // }

  const activeOrder = orders.find((o) => o.status === 'PLACED' || o.status === 'ACCEPTED');

  if (!token) {
    return (
      <main className="login">
        <h1>🍲 Twiggy Genie</h1>
        <p>Safe AI-powered food ordering</p>
        <form onSubmit={sign}>
          <h2>{mode === 'signup' ? 'Create account' : 'Sign in'}</h2>
          <label>
            Email
            <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
          </label>
          <label>
            Password
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              minLength="8"
            />
          </label>
          {mode === 'signup' && (
            <>
              <label>
                City
                <select value={city} onChange={(e) => setCity(e.target.value)}>
                  {['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune'].map((x) => (
                    <option key={x}>{x}</option>
                  ))}
                </select>
              </label>
              <label>
                Diet
                <select value={diet} onChange={(e) => setDiet(e.target.value)}>
                  {['veg', 'jain', 'eggetarian', 'nonveg'].map((x) => (
                    <option key={x}>{x}</option>
                  ))}
                </select>
              </label>
              <label>
                Allergens (comma-separated)
                <input value={allergens} onChange={(e) => setAllergens(e.target.value)} />
              </label>
              <label>
                Budget (₹)
                <input
                  type="number"
                  min="1"
                  value={budget}
                  onChange={(e) => setBudget(e.target.value)}
                />
              </label>
              <label>
                Delivery address
                <input
                  value={address}
                  onChange={(e) => setAddress(e.target.value)}
                  placeholder="Street address"
                />
              </label>
              <button type="button" className="subtle" onClick={autoFillSignupCoords}>
                📍 Auto-fill {city} coordinates
              </button>
              <label>
                Latitude
                <input
                  type="number"
                  step="any"
                  value={lat}
                  onChange={(e) => setLat(e.target.value)}
                />
              </label>
              <label>
                Longitude
                <input
                  type="number"
                  step="any"
                  value={lng}
                  onChange={(e) => setLng(e.target.value)}
                />
              </label>
            </>
          )}
          <button>{mode === 'signup' ? 'Sign up' : 'Log in'}</button>
          <button
            type="button"
            className="subtle"
            onClick={() => setMode(mode === 'signup' ? 'login' : 'signup')}
          >
            Switch to {mode === 'signup' ? 'login' : 'signup'}
          </button>
        </form>
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
      </main>
    );
  }
    // NEW: Display Profile page
    if (page === 'profile') {
      return (
        <div className="layout">
          <main>
            <button
              type="button"
              onClick={() => setPage('home')}
            >
              ← Back to Home
            </button>

            <Profile
              token={token}
              onReorder={async (order) => {
                setPage('home');
                const itemsList = order.cart?.items?.length
                ? order.cart.items.map((item) => `• ${item.name} × ${item.quantity} (₹${item.line_total})`).join('\n')
                : 'Your previous items';

                setMessages(m => [
                  ...m,
                  {
                    who: 'Genie',
                    text:
                       `🔄 Reorder prepared from #${order.id}!\n\n` +
                        `${itemsList}\n\n` +
                        `Total: ₹${order.cart?.total ?? 0} (includes delivery)\n` +
                        `Tap Confirm Order below when you're ready!`,
                  }
                ]);

                await refresh();
                setPreview(null);
              }}
              onLogout={() => {
                sessionStorage.removeItem('token');
                setToken('');
                setPage('home');
                setMessages([]);
                setTrace([]);
              }}
            />
          </main>
        </div>
      );
    }

    return (
      <div className="layout">
        <header>
            <h1>🍲 Twiggy Genie</h1>

            {/* NEW: Profile button */}
            <button
                type="button"
                onClick={() => setPage('profile')}
            >
                👤 My Profile
            </button>
            </header>

      <section className="chat">
        <h2>Ask Genie</h2>
        <div className="messages" aria-live="polite">
          {messages.length === 0 && (
            <p>Hey! Try asking: "Find spicy vegetarian food under ₹300 without peanuts."</p>
          )}
          

          {messages.map((m, i) => {
  const isLatestMessage = i === messages.length - 1;

  return (
    <article key={i} style={{ whiteSpace: 'pre-line', marginBottom: '12px' }}>
      <div>
        <strong>{m.who}:</strong>
        <div>{formatMessage(m.text)}</div>
      </div>

      {m.who !== 'You' && !busy && (
        <div
          className="quick-actions"
          style={{ display: 'flex', flexWrap: 'wrap', gap: '6px', marginTop: '8px' }}
        >
          {/* Show Confirm Order ONLY on the latest message when the cart has items */}
          {isLatestMessage && cart?.items?.length > 0 && (
            <button type="button" onClick={() => confirm()}>
              ✅ Confirm Order
            </button>
          )}

          {isLatestMessage && activeOrder && (
            <button
              type="button"
              className="subtle"
              onClick={() => handleCancelOrder(activeOrder.id)}
            >
              ❌ Cancel Order (#{activeOrder.id})
            </button>
          )}

          <button
            type="button"
            className="subtle"
            onClick={() => sendPrompt('Show me more dishes from the menu')}
          >
            🍽️ Menu
          </button>

          <button
            type="button"
            className="subtle"
            onClick={() =>
              sendPrompt('Help: What options do I have for my cart, address, or order?')
            }
          >
            💬 Help
          </button>
        </div>
      )}
    </article>
  );
})}
{/* Voice */}
        </div>
        <form onSubmit={send} className="send">
          <input
            aria-label="Your message"
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="Ask in English or Hinglish, or tap 🎤 Speak..."
          />
          <button type="button" className="subtle" onClick={startVoiceInput} disabled={busy || listening}>
            {listening ? '🎙️ Listening...' : '🎤 Speak'}
          </button>
          <button
            type="button"
            className="subtle"
            onClick={() => {
              if (voiceOut && 'speechSynthesis' in window) window.speechSynthesis.cancel();
              setVoiceOut((v) => !v);
            }}
          >
            {voiceOut ? '🔊 Voice On' : '🔇 Voice Off'}
          </button>
          <button disabled={busy}>{busy ? 'Working…' : 'Send'}</button>
        </form>


        {/* A cancelled order can still have a CANCELLED status */}
        {notice && (
          <p role="status" className="success-message">
            ✅ {notice}
          </p>
        )}

        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
      </section>

           <aside>
        {trace.length > 0 && (
          <div className="trace" style={{ marginBottom: '12px' }}>
            <h2>Genie Tool Trace</h2>
            {trace
              .filter((t) => t.type === 'tool_call')
              .map((t, idx) => {
                const rawName = t.name || t.tool || 'tool';
                return (
                  <div key={idx} className="item">
                    🔧 {TOOL_LABELS[rawName] || rawName}
                  </div>
                );
              })}
          </div>
        )}

        <h2>Live Cart</h2>
        <button
          type="button"
          className="subtle"
          onClick={() => {
            setMessages([]);
            setTrace([]);
            setError('');
            setNotice('');
          }}
        >
          🗑️ Clear Chat
        </button>

              {cart?.items?.length ? (
                cart.items.map((i) => (
                  <div key={i.dish_id} className="item">
                    {i.name} × {i.quantity}
              <button
                type="button"
                onClick={() => addFavorite(i.dish_id)}>
                ❤️ Favorite
              </button>
              <br />₹{i.line_total}
              <button
                onClick={async () => {
                  try {
                    await api('/api/cart', 'POST', { dish_id: i.dish_id, quantity: 0 });
                    await refresh();
                    setPreview(null);
                  } catch (e) {
                    setError(e.message);
                  }
                }}
              >
                Remove
              </button>
            </div>
          ))
        ) : (
          <p>Cart empty</p>
        )}
        <p>
          <strong>Total: ₹{cart?.total ?? 0}</strong> (includes ₹{cart?.delivery_fee ?? 0} delivery)
        </p>
        <p>ETA: {cart?.eta_minutes == null ? 'Unknown (set geocoded address)' : cart.eta_minutes + ' minutes'}</p>
        <button disabled={!cart?.items?.length} onClick={doPreview}>
          Preview order
        </button>

        {preview && (
          <div className="preview">
            <h3>Confirm order</h3>
            <p>
              Total ₹{preview.total}, ETA {preview.eta_minutes ?? 'unknown'} min
            </p>
            <p>Address: {preview.address?.line1}</p>
            <p>Confirm within 5 minutes. Do not proceed if allergies or cross-contact are uncertain.</p>
            <button onClick={() => confirm(preview)}>Yes, place order</button>
            <button className="subtle" onClick={() => setPreview(null)}>
              No, cancel preview
            </button>
          </div>
        )}

        <h2>📦 Live Order Tracking</h2>

        {trackingMessage && (
        <p className="success-message" role="status">
            {trackingMessage}
        </p>
        )}

        {trackingError && (
        <p className="error" role="alert">
            {trackingError}
        </p>
        )}

        {orders
            .filter(o =>
              [
                'PLACED',
                'ACCEPTED',
                'PREPARING',
                'OUT_FOR_DELIVERY'
              ].includes(o.status)
            )
            .slice(0, 1)
            .map((o) => {
                const stages = [
                    'PLACED',
                    'ACCEPTED',
                    'PREPARING',
                    'OUT_FOR_DELIVERY',
                    'DELIVERED'
                ];

        const currentIndex = stages.indexOf(o.status);
        const cancelled = o.status === 'CANCELLED';

        const progress = cancelled
            ? 0
            : currentIndex >= 0
            ? ((currentIndex + 1) / stages.length) * 100
            : 0;
          const dishSummary = o.cart?.items?.length
                        ? o.cart.items.map((item) => `${item.name} × ${item.quantity}`).join(', ')
                        : 'Order items';
    return (
            <div className="item" key={o.id}>
            <h3>{dishSummary}</h3>
                
                  <small>
                    Order #{o.id} • ₹{o.cart?.total ?? 0}
                  </small>
                <p style={{ marginTop: '0' }}>
            
                Status: <strong>{o.status}</strong>
            </p>

            {cancelled ? (
                <p className="error">Order cancelled</p>
            ) : (
                <>
                <div
                    className="tracking-progress"
                    role="progressbar"
                    aria-label="Order progress"
                    aria-valuenow={progress}
                    aria-valuemin={0}
                    aria-valuemax={100}
                >
                    <div
                    className="tracking-progress-fill"
                    style={{ width: `${progress}%` }}
                    />
                </div>

                <div className="tracking-stages">
                    {stages.map((stage, index) => (
                    <div
                        key={stage}
                        className={
                        index <= currentIndex
                            ? 'tracking-stage completed'
                            : 'tracking-stage'
                        }
                    >
                        {index <= currentIndex ? '✅' : '○'}
                        {' '}
                        {stage.replaceAll('_', ' ')}
                    </div>
                    ))}
                </div>

                <p>
                    ⏱️ Estimated delivery:{' '}
                    {o.cart?.eta_minutes != null
                    ? `${o.cart.eta_minutes} minutes`
                    : 'Not available'}
                </p>
                </>
            )}
            <button
                onClick={async () => {
                    try {
                    setError('');
                    let x;
                    try {
                        x = await api('/api/orders/' + o.id);
                    } catch {
                        x = await api('/api/orders/' + o.id + '/track');
                    }
                    setOrders((v) => v.map((y) => (y.id === x.id ? x : y)));
                    setMessages((m) => [
                        ...m,
                      {
                          who: 'Genie',
                          text: `📦 ${dishSummary} (Order #${x.id}) status: ${x.status}${
                            x.cart?.eta_minutes ? ` (ETA ~${x.cart.eta_minutes} min)` : ''
                          }`,
                        },
                    ]);
                    } catch (e) {
                    setError(e.message);
                    }
                }}
                >
                Track
                </button>
            {(o.status === 'PLACED' || o.status === 'ACCEPTED') && (
              <button className="subtle" onClick={() => handleCancelOrder(o.id)}>
                Cancel
              </button>
            )}
              </div>
        );
        })}
      </aside>
    </div>
  );
}

createRoot(document.getElementById('root')).render(<App />);
