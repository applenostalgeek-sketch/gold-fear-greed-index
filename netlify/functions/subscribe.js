// Netlify Function: sign up for the alert emails, with a confirmation step.
//
// History: until Dec 2026 a sign-up added the contact and sent a welcome email at
// once, with nothing proving that the address belonged to the person typing it.
// From Sat 12 Dec ~18:00 UTC a bot posted this form ~130 times from rotating
// hosting IPs (103 real third-party addresses added and emailed); sign-ups were
// paused on 14 Dec and the 103 contacts unsubscribed (clean_bot_contacts.py).
//
// Now:
//   GET  -> a form ticket ("<unix seconds>.<HMAC>"). The site's script fetches it
//           when the form is opened. A bot that posts straight to this URL has none.
//   POST -> needs a ticket between 2 seconds and 3 hours old, and an empty hidden
//           field "website" (a trap: people never see it, form-filling bots fill
//           it; a filled trap gets a fake success and nothing happens).
//           The contact is stored UNSUBSCRIBED with last_name "pending:<unix s>",
//           so send_alerts.py skips it, and gets ONE email with a link to
//           confirm.js. Nothing else is sent until that link's button is pressed.
// Limits that protect third parties and the 100-a-day Resend quota:
//   - an address already pending in the last 24 h gets no second email;
//   - at most DAILY_CAP confirmation emails in 24 h for the whole site;
//   - an address already subscribed is left untouched and gets nothing.
// The answer is the same in all of these cases, so the form cannot be used to
// find out who is subscribed.
const crypto = require('crypto');

const DAILY_CAP = 20;                 // confirmations per 24 h (organic sign-ups: 0-2 a day)
const MIN_AGE_S = 2, MAX_AGE_S = 3 * 3600;
const DAY_S = 24 * 3600;
const delay = (ms) => new Promise((r) => setTimeout(r, ms));
const SAME_ANSWER = { success: true, message: "Almost done: check your inbox. If this address isn't subscribed yet, we've sent it a link to confirm." };
const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

function sign(ts, key) {
  return crypto.createHmac('sha256', key).update(`signup-form:${ts}`).digest('base64url').slice(0, 32);
}

function ticketAge(ticket, key, now) {
  const [ts, mac] = String(ticket || '').split('.');
  if (!/^\d{9,11}$/.test(ts || '') || !mac) return null;
  const good = sign(ts, key);
  if (mac.length !== good.length || !crypto.timingSafeEqual(Buffer.from(mac), Buffer.from(good))) return null;
  return now - Number(ts);
}

function pendingSince(contact) {
  const m = /^pending:(\d+)$/.exec(contact.last_name || '');
  return m ? Number(m[1]) : null;
}

exports.handler = async (event) => {
  const headers = {
    'Access-Control-Allow-Origin': 'https://onoff.markets',
    'Access-Control-Allow-Headers': 'Content-Type',
    'Access-Control-Allow-Methods': 'GET, POST, OPTIONS',
    'Content-Type': 'application/json',
    'Cache-Control': 'no-store',
  };
  const reply = (statusCode, body) => ({ statusCode, headers, body: JSON.stringify(body) });

  if (event.httpMethod === 'OPTIONS') return { statusCode: 204, headers };

  const RESEND_API_KEY = process.env.RESEND_API_KEY;
  const AUDIENCE_ID = process.env.RESEND_AUDIENCE_ID;
  if (!RESEND_API_KEY || !AUDIENCE_ID) return reply(500, { error: 'Server configuration error' });
  const now = Math.floor(Date.now() / 1000);

  if (event.httpMethod === 'GET') {
    return reply(200, { token: `${now}.${sign(now, RESEND_API_KEY)}` });
  }
  if (event.httpMethod !== 'POST') return reply(405, { error: 'Method not allowed' });

  try {
    const body = JSON.parse(event.body || '{}');
    const { email, gold, stocks, bonds, crypto: cryptoPref, sentiment, website, token } = body;

    if (website) return reply(200, SAME_ANSWER);          // trap filled: pretend, do nothing

    if (!email || !EMAIL_RE.test(String(email).trim())) {
      return reply(400, { error: 'Please enter a valid email address.' });
    }
    const age = ticketAge(token, RESEND_API_KEY, now);
    if (age === null || age < MIN_AGE_S || age > MAX_AGE_S) {
      return reply(400, { error: 'Please reload the page and try again.' });
    }

    const emailNorm = String(email).toLowerCase().trim();
    const auth = { 'Authorization': `Bearer ${RESEND_API_KEY}`, 'Content-Type': 'application/json' };
    const base = `https://api.resend.com/audiences/${AUDIENCE_ID}/contacts`;

    // Whole audience (a few hundred contacts at most), following pages.
    const contacts = [];
    let url = base;
    for (let i = 0; i < 20; i++) {
      const res = await fetch(url, { headers: auth });
      if (!res.ok) return reply(502, { error: 'Something went wrong. Please try again later.' });
      const page = await res.json();
      const data = page.data || [];
      contacts.push(...data);
      if (!page.has_more || !data.length) break;
      url = `${base}?limit=100&after=${data[data.length - 1].id}`;
      await delay(600);
    }

    const existing = contacts.find((c) => (c.email || '').toLowerCase() === emailNorm);
    if (existing && !existing.unsubscribed) return reply(200, SAME_ANSWER);       // already in: untouched
    const since = existing && pendingSince(existing);
    if (since && now - since < DAY_S) return reply(200, SAME_ANSWER);            // asked < 24 h ago
    const sentToday = contacts.filter((c) => { const t = pendingSince(c); return t && now - t < DAY_S; }).length;
    if (sentToday >= DAILY_CAP) {
      return reply(503, { error: 'Too many sign-ups right now. Please try again tomorrow.' });
    }

    const selected = [
      gold !== false && 'gold', stocks !== false && 'stocks', bonds !== false && 'bonds',
      cryptoPref !== false && 'crypto', sentiment !== false && 'sentiment',
    ].filter(Boolean);
    const labels = { gold: 'Gold', stocks: 'Stocks', bonds: 'Bonds', crypto: 'Crypto', sentiment: 'Market Sentiment' };
    const fields = { first_name: selected.join(','), last_name: `pending:${now}`, unsubscribed: true };

    let id;
    await delay(600);
    if (existing) {
      const res = await fetch(`${base}/${existing.id}`, { method: 'PATCH', headers: auth, body: JSON.stringify(fields) });
      if (!res.ok) return reply(502, { error: 'Something went wrong. Please try again later.' });
      id = existing.id;
    } else {
      const res = await fetch(base, { method: 'POST', headers: auth, body: JSON.stringify({ email: emailNorm, ...fields }) });
      const out = await res.json();
      if (!res.ok || !out.id) return reply(502, { error: 'Something went wrong. Please try again later.' });
      id = out.id;
    }

    const link = `https://onoff.markets/.netlify/functions/confirm?c=${id}`;
    await delay(600);
    const sent = await fetch('https://api.resend.com/emails', {
      method: 'POST',
      headers: auth,
      body: JSON.stringify({
        from: 'OnOff.Markets <newsletter@onoff.markets>',
        to: emailNorm,
        subject: 'Confirm your OnOff.Markets alerts',
        html: `<div style="font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;max-width:480px;margin:0 auto;padding:32px;">
  <h2 style="color:#111;font-size:1.2rem;margin-bottom:16px;">One click to confirm</h2>
  <p style="line-height:1.6;font-size:0.95rem;color:#333;">Someone asked on onoff.markets to send sentiment alerts to this address for: <strong>${selected.map((k) => labels[k]).join(', ') || 'no market'}</strong>.</p>
  <p style="margin:24px 0;"><a href="${link}" style="background:#111;color:#fff;text-decoration:none;border-radius:8px;padding:12px 20px;font-size:0.95rem;font-weight:600;display:inline-block;">Confirm my alerts</a></p>
  <p style="line-height:1.6;font-size:0.85rem;color:#666;">If it wasn't you, ignore this email: without a click, this address receives nothing more from us.</p>
  <p style="margin-top:24px;font-size:0.85rem;color:#999;">&mdash; <a href="https://onoff.markets" style="color:#666;text-decoration:none;">OnOff.Markets</a></p>
</div>`,
      }),
    });
    if (!sent.ok) return reply(502, { error: 'Something went wrong. Please try again later.' });

    return reply(200, SAME_ANSWER);
  } catch (err) {
    return reply(500, { error: 'Something went wrong. Please try again later.' });
  }
};
