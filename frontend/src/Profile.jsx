import React, { useEffect, useState } from 'react';

// const API = 'http://127.0.0.1:8000';
const API = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000';

export default function Profile(
         {
           token, base = API, onReorder, onLogout 
         }) 
  {
  const [user, setUser] = useState(null);
  const [addresses, setAddresses] = useState([]);
  const [favorites, setFavorites] = useState([]);
  const [orders, setOrders] = useState([]);

  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [busy, setBusy] = useState(false);

  const [details, setDetails] = useState({
    name: '',
    phone: ''
  });

  const [preferences, setPreferences] = useState({
    diet: 'veg',
    allergens: '',
    budget: 500
  });

  const [form, setForm] = useState({
    label: 'Home',
    line1: '',
    city: 'Bengaluru',
    lat: '',
    lng: ''
  });

  async function api(path, method = 'GET', body) {
    const response = await fetch(base + path, {
      method,
      headers: {
        Authorization: 'Bearer ' + token,
        'Content-Type': 'application/json'
      },
      body: body === undefined ? undefined : JSON.stringify(body)
    });

    const data = await response.json();

    if (!response.ok) {
      throw new Error(
        typeof data.detail === 'string'
          ? data.detail
          : JSON.stringify(data.detail || 'Request failed')
      );
    }

    return data;
  }

  async function load(updateForms = false) {
    const [u, a, f, o] = await Promise.all([
      api('/api/profile'),
      api('/api/addresses'),
      api('/api/favorites'),
      api('/api/orders')
    ]);

    setUser(u);
    setAddresses(a);
    setFavorites(f);
    setOrders(o);

    if (updateForms) {
      setDetails({
        name: u.name || '',
        phone: u.phone || ''
      });

      setPreferences({
        diet: u.diet || 'veg',
        allergens: (u.allergens || []).join(', '),
        budget: u.budget ?? 500
      });

      setForm(v => ({
        ...v,
        city: u.city || 'Bengaluru'
      }));
    }
  }

  useEffect(() => {
    load(true).catch(e => setError(e.message));
  }, [token, base]);

  async function action(fn, message) {
    if (busy) return;

    setBusy(true);
    setError('');
    setSuccess('');

    try {
      await fn();
      await load();
      setSuccess(message);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  function sameAddress(a, b) {
    return (
      a.line1.trim().toLowerCase() === b.line1.trim().toLowerCase() &&
      a.city.trim().toLowerCase() === b.city.trim().toLowerCase() &&
      Number(a.lat) === Number(b.lat) &&
      Number(a.lng) === Number(b.lng)
    );
  }

  async function addAddress(e) {
    e.preventDefault();

    const address = {
      ...form,
      label: form.label.trim(),
      line1: form.line1.trim(),
      city: form.city.trim(),
      lat: Number(form.lat),
      lng: Number(form.lng)
    };

    if (
      !form.lat.trim() ||
      !form.lng.trim() ||
      !Number.isFinite(address.lat) ||
      !Number.isFinite(address.lng) ||
      address.lat < -90 ||
      address.lat > 90 ||
      address.lng < -180 ||
      address.lng > 180
    ) {
      setError('Enter valid latitude and longitude.');
      return;
    }

    await action(async () => {
      const existing = await api('/api/addresses');

      if (existing.some(a => sameAddress(a, address))) {
        throw new Error('This address is already saved.');
      }

      await api('/api/addresses', 'POST', address);

      setForm(v => ({
        ...v,
        label: 'Home',
        line1: '',
        lat: '',
        lng: ''
      }));
    }, 'Address saved successfully!');
  }

  if (!user) {
    return <section>Loading profile... {error}</section>;
  }

  return (
    <main className="profile-page">
      <h2>👤 My Profile</h2>
      {success && (
        <p className="success-message" role="status">
          ✅ {success}
        </p>
      )}

      {error && (
        <p className="error" role="alert">
          ❌ {error}
        </p>
      )}

      <section>
        <h3>Personal Details</h3>

        <label>
          Name
          <input
            value={details.name}
            onChange={e =>
              setDetails({
                ...details,
                name: e.target.value
              })
            }
          />
        </label>

        <label>
          Phone
          <input
            value={details.phone}
            onChange={e =>
              setDetails({
                ...details,
                phone: e.target.value
              })
            }
          />
        </label>

        <button
          disabled={busy}
          onClick={() =>
            action(
              () => api('/api/profile/details', 'PATCH', details),
              'Personal details saved successfully!'
            )
          }
        >
          Save Details
        </button>
      </section>

      <section>
        <h3>🥗 Preferences</h3>

        <label>
          Diet
          <select
            value={preferences.diet}
            onChange={e =>
              setPreferences({
                ...preferences,
                diet: e.target.value
              })
            }
          >
            <option value="veg">Vegetarian</option>
            <option value="nonveg">Non-Vegetarian</option>
            <option value="jain">Jain</option>
            <option value="eggetarian">Eggetarian</option>
          </select>
        </label>

        <label>
          Allergens
          <input
            value={preferences.allergens}
            onChange={e =>
              setPreferences({
                ...preferences,
                allergens: e.target.value
              })
            }
            placeholder="Peanuts, Milk, Eggs"
          />
        </label>

        <label>
          Budget (₹)
          <input
            type="number"
            min="1"
            max="100000"
            value={preferences.budget}
            onChange={e =>
              setPreferences({
                ...preferences,
                budget: e.target.value
              })
            }
          />
        </label>

        <button
          disabled={busy}
          onClick={() =>
            action(
              () => api('/api/profile/preferences', 'PATCH', {
                diet: preferences.diet,
                allergens: preferences.allergens
                  .split(',')
                  .map(x => x.trim())
                  .filter(Boolean),
                budget: Number(preferences.budget)
              }),
              'Preferences saved successfully!'
            )
          }
        >
          Save Preferences
        </button>
      </section>

      <section>
        <h3>📍 Saved Addresses</h3>

        {addresses.length === 0 && (
          <p>No saved addresses yet.</p>
        )}

        {addresses.map(a => (
          <div key={a.id} className="address-item">
            <strong>{a.label}</strong>
            <p>{a.line1}, {a.city}</p>

            <button
              disabled={busy}
              onClick={() =>
                action(
                  () => api(
                    '/api/addresses/' + a.id + '/default',
                    'PUT'
                  ),
                  'Delivery address selected successfully!'
                )
              }
            >
              Use
            </button>

            <button
              disabled={busy}
              onClick={() => {
                if (!window.confirm('Delete this address?')) return;

                action(
                  () => api(
                    '/api/addresses/' + a.id,
                    'DELETE'
                  ),
                  'Address deleted successfully!'
                );
              }}
            >
              Delete
            </button>
          </div>
        ))}

        <h4>Add New Address</h4>

        <form onSubmit={addAddress}>
          {['label', 'line1', 'city', 'lat', 'lng'].map(k => (
            <label key={k}>
              {k}
              <input
                required
                value={form[k]}
                onChange={e =>
                  setForm(v => ({
                    ...v,
                    [k]: e.target.value
                  }))
                }
              />
            </label>
          ))}

          <button disabled={busy} type="submit">
            {busy ? 'Please wait...' : 'Add Address'}
          </button>
        </form>
      </section>

      <section>
        <h3>❤️ Favorites</h3>

        {favorites.length === 0 && (
          <p>No favorites saved.</p>
        )}

        {favorites.map(f => (
          <div key={f.dish_id}>
            {f.name}

            <button
              disabled={busy}
              onClick={() =>
                action(
                  () => api(
                    '/api/favorites/' + f.dish_id,
                    'DELETE'
                  ),
                  'Favorite removed successfully!'
                )
              }
            >
              Remove
            </button>
          </div>
        ))}
      </section>

      <section>
        <h3>📦 Order History</h3>

        {orders.length === 0 && (
          <p>No previous orders.</p>
        )}

      {orders.map(o => (
        <div key={o.id} className="order-item">

          {/* Order ID */}
          <p>
            <strong>Order:</strong> {o.id}
          </p>

          {/* Food Items */}
          <h4>🍽️ Food Items</h4>

          {o.cart?.items?.length > 0 ? (
            <ul>
              {o.cart.items.map((item, index) => (
                <li key={item.dish_id || index}>
                  <strong>{item.name || 'Food item'}</strong>
                  {' '} × {item.quantity}
                  {' '} - ₹{item.line_total ?? 'N/A'}
                </li>
              ))}
            </ul>
          ) : (
            <p>No food items available for this order.</p>
          )}

          {/* Order Status */}
          <p>
            <strong>Status:</strong> {o.status}
          </p>

          {/* Order Total */}
          <p>
            <strong>Total:</strong> ₹{o.cart?.total ?? 0}
          </p>

          {/* Reorder Button */}
              <button
                type="button"
                disabled={busy}
                onClick={() =>
                  action(
                    async () => {
                      await api(
                        '/api/orders/' + o.id + '/reorder',
                        'POST'
                      );

                      if (onReorder) {
                        await onReorder(o);
                      }
                    },
                    'Reorder ready!'
                  )
                }
              >
                🔄 Reorder
              </button>
          </div>
        ))}
        <button
        type="button"
        className="subtle"
        onClick={() => {
          if (onLogout) {
            onLogout();
          }
        }}
      >
        🚪 Log out
      </button>
      </section>
    </main>
  );
}
