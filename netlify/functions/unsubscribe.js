// Netlify Function: unsubscribe request from the site.
//
// Typing an address on the site never unsubscribes it directly: anyone could
// remove anyone. If the address is on the list, it receives an email with the
// same one-click link as every alert email (unsub.js, which still asks for a
// button press so mail scanners cannot unsubscribe anyone). The answer to the
// site is the same whether the address is on the list or not, so the form
// cannot be used to find out who is subscribed.
const SAME_ANSWER = { success: true, message: "If this address is subscribed, we've sent it an email to confirm." };

exports.handler = async (event) => {
  const headers = {
    'Access-Control-Allow-Origin': 'https://onoff.markets',
    'Access-Control-Allow-Headers': 'Content-Type',
    'Access-Control-Allow-Methods': 'POST, OPTIONS',
    'Content-Type': 'application/json',
  };

  if (event.httpMethod === 'OPTIONS') {
    return { statusCode: 204, headers };
  }
  if (event.httpMethod !== 'POST') {
    return { statusCode: 405, headers, body: JSON.stringify({ error: 'Method not allowed' }) };
  }

  try {
    const { email } = JSON.parse(event.body || '{}');
    if (!email || !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) {
      return { statusCode: 400, headers, body: JSON.stringify({ error: 'Please enter a valid email address.' }) };
    }

    const RESEND_API_KEY = process.env.RESEND_API_KEY;
    const AUDIENCE_ID = process.env.RESEND_AUDIENCE_ID;
    if (!RESEND_API_KEY || !AUDIENCE_ID) {
      return { statusCode: 500, headers, body: JSON.stringify({ error: 'Something went wrong. Please try again later.' }) };
    }

    const res = await fetch(`https://api.resend.com/audiences/${AUDIENCE_ID}/contacts`, {
      headers: { 'Authorization': `Bearer ${RESEND_API_KEY}` },
    });
    if (!res.ok) {
      return { statusCode: 502, headers, body: JSON.stringify({ error: 'Something went wrong. Please try again later.' }) };
    }
    const contacts = await res.json();
    const emailNorm = email.toLowerCase().trim();
    const contact = (contacts.data || []).find(c => (c.email || '').toLowerCase() === emailNorm);

    // Not on the list, or already unsubscribed: nothing to send, same answer.
    if (!contact || contact.unsubscribed) {
      return { statusCode: 200, headers, body: JSON.stringify(SAME_ANSWER) };
    }

    const link = `https://onoff.markets/.netlify/functions/unsub?c=${contact.id}`;
    const sent = await fetch('https://api.resend.com/emails', {
      method: 'POST',
      headers: { 'Authorization': `Bearer ${RESEND_API_KEY}`, 'Content-Type': 'application/json' },
      body: JSON.stringify({
        from: 'OnOff.Markets <newsletter@onoff.markets>',
        to: contact.email,
        subject: 'Confirm: stop OnOff.Markets alerts?',
        headers: {
          'List-Unsubscribe': `<${link}>`,
          'List-Unsubscribe-Post': 'List-Unsubscribe=One-Click',
        },
        html: `<div style="font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;max-width:480px;margin:0 auto;padding:32px;">
  <h2 style="color:#111;font-size:1.2rem;margin-bottom:16px;">Stop the alert emails?</h2>
  <p style="line-height:1.6;font-size:0.95rem;color:#333;">Someone asked on onoff.markets to stop the alerts sent to this address.</p>
  <p style="margin:24px 0;"><a href="${link}" style="background:#111;color:#fff;text-decoration:none;border-radius:8px;padding:12px 20px;font-size:0.95rem;font-weight:600;display:inline-block;">Yes, unsubscribe me</a></p>
  <p style="line-height:1.6;font-size:0.85rem;color:#666;">If it wasn't you, ignore this email: you will keep receiving your alerts.</p>
  <p style="margin-top:24px;font-size:0.85rem;color:#999;">&mdash; <a href="https://onoff.markets" style="color:#666;text-decoration:none;">OnOff.Markets</a></p>
</div>`,
      }),
    });
    if (!sent.ok) {
      return { statusCode: 502, headers, body: JSON.stringify({ error: 'Something went wrong. Please try again later.' }) };
    }

    return { statusCode: 200, headers, body: JSON.stringify(SAME_ANSWER) };
  } catch (err) {
    return { statusCode: 500, headers, body: JSON.stringify({ error: 'Something went wrong. Please try again later.' }) };
  }
};
