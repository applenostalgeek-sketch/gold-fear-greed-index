// Netlify Function: subscribe a contact to the alert list
// Preferences stored in first_name as comma-separated list (Resend properties API doesn't work)
const delay = (ms) => new Promise((r) => setTimeout(r, ms));

exports.handler = async (event) => {
  const headers = {
    'Access-Control-Allow-Origin': 'https://onoff.markets',
    'Access-Control-Allow-Headers': 'Content-Type',
    'Access-Control-Allow-Methods': 'POST, OPTIONS',
    'Content-Type': 'application/json',
  };

  // Handle CORS preflight
  if (event.httpMethod === 'OPTIONS') {
    return { statusCode: 204, headers };
  }

  if (event.httpMethod !== 'POST') {
    return { statusCode: 405, headers, body: JSON.stringify({ error: 'Method not allowed' }) };
  }

  // PAUSED 2026-12-14: from Sat 12 Dec ~18:00 UTC a bot posted ~130 sign-ups in two
  // days from rotating datacenter IPs and browser user agents. Each one added a contact
  // and sent a welcome email to an address nobody confirmed, and filled 80 % of the
  // daily Resend quota. Sign-ups stay closed until a confirmation step (double opt-in)
  // is in place: nothing below runs while this returns.
  return {
    statusCode: 503,
    headers,
    body: JSON.stringify({ error: 'Sign-ups are paused for a few days for maintenance. Please come back soon.' }),
  };

  try {
    const { email, gold, stocks, bonds, crypto, sentiment } = JSON.parse(event.body);

    if (!email || !email.includes('@')) {
      return { statusCode: 400, headers, body: JSON.stringify({ error: 'Valid email required' }) };
    }

    const RESEND_API_KEY = process.env.RESEND_API_KEY;
    const AUDIENCE_ID = process.env.RESEND_AUDIENCE_ID;

    if (!RESEND_API_KEY || !AUDIENCE_ID) {
      return { statusCode: 500, headers, body: JSON.stringify({ error: 'Server configuration error' }) };
    }

    const emailNorm = email.toLowerCase().trim();
    const authHeader = { 'Authorization': `Bearer ${RESEND_API_KEY}`, 'Content-Type': 'application/json' };

    // Build preferences string
    const selected = [
      gold !== false && 'gold',
      stocks !== false && 'stocks',
      bonds !== false && 'bonds',
      crypto !== false && 'crypto',
      sentiment !== false && 'sentiment',
    ].filter(Boolean);

    const selectedLabels = [
      gold !== false && 'Gold',
      stocks !== false && 'Stocks',
      bonds !== false && 'Bonds',
      crypto !== false && 'Crypto',
      sentiment !== false && 'Market Sentiment',
    ].filter(Boolean);

    // Step 1: Create contact
    const response = await fetch(`https://api.resend.com/audiences/${AUDIENCE_ID}/contacts`, {
      method: 'POST',
      headers: authHeader,
      body: JSON.stringify({ email: emailNorm, first_name: selected.join(','), unsubscribed: false }),
    });

    const result = await response.json();

    if (!response.ok) {
      return { statusCode: response.status, headers, body: JSON.stringify({ error: result.message || 'Subscription failed' }) };
    }

    // Step 2: Update preferences (wait for rate limit: max 2 req/s)
    await delay(600);
    await fetch(`https://api.resend.com/audiences/${AUDIENCE_ID}/contacts/${result.id}`, {
      method: 'PATCH',
      headers: authHeader,
      body: JSON.stringify({ first_name: selected.join(','), unsubscribed: false }),
    });

    // Step 3: Send welcome email
    await delay(600);
    await fetch('https://api.resend.com/emails', {
      method: 'POST',
      headers: authHeader,
      body: JSON.stringify({
        from: 'OnOff.Markets <newsletter@onoff.markets>',
        to: emailNorm,
        subject: "You're subscribed to OnOff.Markets alerts",
        // One-click unsubscribe from the mail client itself (RFC 8058), as on alert emails.
        headers: {
          'List-Unsubscribe': `<https://onoff.markets/.netlify/functions/unsub?c=${result.id}>`,
          'List-Unsubscribe-Post': 'List-Unsubscribe=One-Click',
        },
        html: `<div style="font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;max-width:480px;margin:0 auto;padding:32px;">
  <h2 style="color:#111;font-size:1.2rem;margin-bottom:16px;">You're in.</h2>
  <p style="line-height:1.6;font-size:0.95rem;color:#333;">You'll get an email when sentiment swings sharply or hits a new 6-month high or low on: <strong>${selectedLabels.join(', ')}</strong>.</p>
  <p style="line-height:1.6;font-size:0.95rem;color:#333;margin-top:12px;">Never more than a few a month.</p>
  <p style="margin-top:24px;font-size:0.85rem;color:#999;">&mdash; <a href="https://onoff.markets" style="color:#666;text-decoration:none;">OnOff.Markets</a></p>
  <p style="margin-top:24px;font-size:0.75rem;color:#999;">Changed your mind? <a href="https://onoff.markets/.netlify/functions/unsub?c=${result.id}" style="color:#999;">Unsubscribe</a> &mdash; every alert email has the same link.</p>
</div>`,
      }),
    });

    return { statusCode: 200, headers, body: JSON.stringify({ success: true, id: result.id }) };

  } catch (err) {
    return { statusCode: 500, headers, body: JSON.stringify({ error: 'Server error' }) };
  }
};
