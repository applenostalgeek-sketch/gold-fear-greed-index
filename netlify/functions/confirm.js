// Netlify Function: confirm an alert sign-up from the link in the confirmation email.
//
// The link carries the Resend contact id (a random UUID, only ever sent to that
// address). GET only shows a button: mail scanners and link previews open links
// on their own and must not confirm anyone. The button POSTs back here, which
// subscribes the contact if it is still pending (subscribe.js sets last_name to
// "pending:<unix seconds>") and the request is less than 7 days old.
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const MAX_AGE_S = 7 * 24 * 3600;
const LABELS = { gold: 'Gold', stocks: 'Stocks', bonds: 'Bonds', crypto: 'Crypto', sentiment: 'Market Sentiment' };

const page = (title, body) => ({
  statusCode: 200,
  headers: { 'Content-Type': 'text/html; charset=utf-8', 'X-Robots-Tag': 'noindex', 'Cache-Control': 'no-store' },
  body: `<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex">
<title>${title} - OnOff.Markets</title></head>
<body style="margin:0;background:#0a0a0a;color:#e4e4e7;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;">
<div style="max-width:420px;margin:0 auto;padding:72px 20px;text-align:center;">
<div style="font-size:18px;font-weight:800;margin-bottom:36px;">On <span style="color:#d4a017;">&#9679;&#9679;</span> Off<span style="color:#71717a;">.Markets</span></div>
${body}
</div></body></html>`,
});

const OOPS = page('Confirm', `<p style="line-height:1.6;color:#a1a1aa;">Something went wrong on our side. Please try the link again in a few minutes.</p>`);
const EXPIRED = page('Confirm', `<h1 style="font-size:22px;margin:0 0 12px;">This link has expired</h1>
  <p style="line-height:1.6;color:#a1a1aa;">Sign up again on <a href="https://onoff.markets/" style="color:#e4e4e7;">onoff.markets</a> &rarr; Alerts, and use the new link within 7 days.</p>`);

exports.handler = async (event) => {
  const id = (event.queryStringParameters || {}).c || '';
  if (!UUID.test(id)) return EXPIRED;

  if (event.httpMethod === 'GET') {
    return page('Confirm', `<h1 style="font-size:22px;margin:0 0 12px;">Confirm your alerts?</h1>
      <p style="line-height:1.6;color:#a1a1aa;margin:0 0 28px;">You'll get an email when sentiment swings sharply or hits a new 6-month high or low. Never more than a few a month.</p>
      <form method="POST" action="/.netlify/functions/confirm?c=${id}">
        <button type="submit" style="background:#e4e4e7;color:#0a0a0a;border:0;border-radius:8px;padding:12px 22px;font-size:15px;font-weight:600;cursor:pointer;">Confirm my alerts</button>
      </form>`);
  }
  if (event.httpMethod !== 'POST') return { statusCode: 405, body: 'Method not allowed' };

  const RESEND_API_KEY = process.env.RESEND_API_KEY;
  const AUDIENCE_ID = process.env.RESEND_AUDIENCE_ID;
  if (!RESEND_API_KEY || !AUDIENCE_ID) return OOPS;
  const auth = { 'Authorization': `Bearer ${RESEND_API_KEY}`, 'Content-Type': 'application/json' };
  const url = `https://api.resend.com/audiences/${AUDIENCE_ID}/contacts/${id}`;

  try {
    const res = await fetch(url, { headers: auth });
    if (res.status === 404) return EXPIRED;
    if (!res.ok) return OOPS;
    const contact = await res.json();
    const prefs = (contact.first_name || '').split(',').map((s) => s.trim()).filter((k) => LABELS[k]);
    const done = page('Confirmed', `<h1 style="font-size:22px;margin:0 0 12px;">You're in</h1>
      <p style="line-height:1.6;color:#a1a1aa;">Alerts for: <strong style="color:#e4e4e7;">${prefs.map((k) => LABELS[k]).join(', ') || 'no market'}</strong>.
      Every alert email has a one-click unsubscribe link.</p>
      <p style="margin-top:28px;"><a href="https://onoff.markets/" style="color:#e4e4e7;">Back to onoff.markets</a></p>`);

    if (!contact.unsubscribed) return done;                       // already confirmed (second click)
    const m = /^pending:(\d+)$/.exec(contact.last_name || '');
    if (!m || Math.floor(Date.now() / 1000) - Number(m[1]) > MAX_AGE_S) return EXPIRED;

    const upd = await fetch(url, {
      method: 'PATCH',
      headers: auth,
      body: JSON.stringify({ unsubscribed: false, last_name: `confirmed:${Math.floor(Date.now() / 1000)}` }),
    });
    if (!upd.ok) return OOPS;
    return done;
  } catch (err) {
    return OOPS;
  }
};
