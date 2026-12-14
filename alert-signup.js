/* alert-signup.js — Shared newsletter signup popup */

(function () {
    // Inject HTML
    const html = `
    <div class="alert-overlay" id="alertOverlay">
        <div class="alert-popup">
            <button class="close-btn" id="alertClose">&times;</button>
            <div id="alertFormView">
                <h3>Get Market Alerts</h3>
                <p class="subtitle">Get an email when sentiment swings sharply or hits a new 6-month high or low.</p>
                <input type="email" id="alertEmail" placeholder="your@email.com" autocomplete="email">
                <input type="text" id="alertWebsite" name="website" tabindex="-1" autocomplete="off" aria-hidden="true" style="position:absolute;left:-9999px;width:1px;height:1px;opacity:0;">
                <div class="alert-checkboxes">
                    <label><input type="checkbox" name="sentiment" checked> Sentiment</label>
                    <label><input type="checkbox" name="gold" checked> Gold</label>
                    <label><input type="checkbox" name="stocks" checked> Stocks</label>
                    <label><input type="checkbox" name="bonds" checked> Bonds</label>
                    <label><input type="checkbox" name="crypto" checked> Crypto</label>
                </div>
                <button class="alert-submit" id="alertSubmit">Subscribe</button>
                <p class="alert-message" id="alertMsg"></p>
                <div class="alert-unsubscribe">
                    <a id="alertUnsubLink">Unsubscribe</a>
                </div>
            </div>
            <div id="alertUnsubView" style="display:none;">
                <h3>Unsubscribe</h3>
                <p class="subtitle">Enter your email: we'll send you a link to confirm. Every alert email also has a one-click unsubscribe link.</p>
                <input type="email" id="alertUnsubEmail" placeholder="your@email.com" autocomplete="email">
                <button class="alert-submit" id="alertUnsubSubmit">Unsubscribe</button>
                <p class="alert-message" id="alertUnsubMsg"></p>
                <div class="alert-unsubscribe">
                    <a id="alertBackLink">Back to subscribe</a>
                </div>
            </div>
        </div>
    </div>`;

    document.body.insertAdjacentHTML('beforeend', html);

    // Form ticket (subscribe.js GET): fetched when a form is opened, and at least
    // 2 seconds old when sent. A bot posting straight to the function has none.
    var ticket = { v: null, at: 0 };
    function fetchTicket() {
        return fetch('/.netlify/functions/subscribe', { cache: 'no-store' })
            .then(function (r) { return r.json(); })
            .then(function (d) { if (d && d.token) ticket = { v: d.token, at: Date.now() }; })
            .catch(function () {});
    }
    window.prefetchSignupTicket = function () {
        if (!ticket.v || Date.now() - ticket.at > 150 * 60 * 1000) fetchTicket();
    };
    window.getSignupTicket = async function () {
        if (!ticket.v || Date.now() - ticket.at > 150 * 60 * 1000) await fetchTicket();
        var wait = 2100 - (Date.now() - ticket.at);
        if (wait > 0) await new Promise(function (r) { setTimeout(r, wait); });
        return ticket.v;
    };

    // Elements
    const overlay = document.getElementById('alertOverlay');
    const closeBtn = document.getElementById('alertClose');
    const formView = document.getElementById('alertFormView');
    const unsubView = document.getElementById('alertUnsubView');
    const emailInput = document.getElementById('alertEmail');
    const submitBtn = document.getElementById('alertSubmit');
    const msg = document.getElementById('alertMsg');
    const unsubLink = document.getElementById('alertUnsubLink');
    const backLink = document.getElementById('alertBackLink');
    const unsubEmail = document.getElementById('alertUnsubEmail');
    const unsubSubmit = document.getElementById('alertUnsubSubmit');
    const unsubMsg = document.getElementById('alertUnsubMsg');

    // Open popup
    function openPopup() {
        overlay.classList.add('active');
        window.prefetchSignupTicket();
        formView.style.display = '';
        unsubView.style.display = 'none';
        msg.textContent = '';
        msg.className = 'alert-message';
        // Context-aware pre-check: on an asset page, window.ALERT_CONTEXT = ['gold']
        // pre-checks only that asset. Undefined (homepage) leaves all checked.
        var ctx = window.ALERT_CONTEXT;
        if (Array.isArray(ctx)) {
            formView.querySelectorAll('input[type="checkbox"]').forEach(function (cb) {
                cb.checked = ctx.indexOf(cb.name) !== -1;
            });
        }
    }

    // Expose so inline CTAs (cta-asset.js) can open the same modal
    window.openAlertPopup = openPopup;

    // Close popup
    function closePopup() {
        overlay.classList.remove('active');
    }

    // Bind open buttons (any element with class alert-btn)
    document.querySelectorAll('.alert-btn').forEach(function (btn) {
        btn.addEventListener('click', openPopup);
    });

    closeBtn.addEventListener('click', closePopup);
    overlay.addEventListener('click', function (e) {
        if (e.target === overlay) closePopup();
    });

    // Toggle subscribe/unsubscribe views
    unsubLink.addEventListener('click', function () {
        formView.style.display = 'none';
        unsubView.style.display = '';
        unsubMsg.textContent = '';
        unsubMsg.className = 'alert-message';
    });

    backLink.addEventListener('click', function () {
        formView.style.display = '';
        unsubView.style.display = 'none';
    });

    // Subscribe
    submitBtn.addEventListener('click', async function () {
        var email = emailInput.value.trim();
        if (!email || !email.includes('@')) {
            msg.textContent = 'Please enter a valid email.';
            msg.className = 'alert-message error';
            return;
        }

        var checkboxes = formView.querySelectorAll('input[type="checkbox"]');
        var prefs = {};
        checkboxes.forEach(function (cb) {
            prefs[cb.name] = cb.checked;
        });

        submitBtn.disabled = true;
        submitBtn.textContent = 'Subscribing...';
        msg.textContent = '';

        try {
            var token = await window.getSignupTicket();
            var res = await fetch('/.netlify/functions/subscribe', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(Object.assign({ email: email, website: document.getElementById('alertWebsite').value, token: token }, prefs)),
            });
            var data = await res.json();

            if (res.ok) {
                msg.textContent = data.message || 'Almost done: check your inbox to confirm.';
                msg.className = 'alert-message success';
                emailInput.value = '';
                if (typeof gtag === 'function') {
                    var selected = Object.keys(prefs).filter(function (k) { return prefs[k]; });
                    gtag('event', 'alert_subscribe', { event_category: 'alerts', event_label: selected.join(',') || 'none', signup_location: 'modal' });
                }
            } else {
                msg.textContent = data.error || 'Something went wrong. Please try again.';
                msg.className = 'alert-message error';
            }
        } catch (err) {
            msg.textContent = 'Network error. Please try again.';
            msg.className = 'alert-message error';
        }

        submitBtn.disabled = false;
        submitBtn.textContent = 'Subscribe';
    });

    // Unsubscribe
    unsubSubmit.addEventListener('click', async function () {
        var email = unsubEmail.value.trim();
        if (!email || !email.includes('@')) {
            unsubMsg.textContent = 'Please enter a valid email.';
            unsubMsg.className = 'alert-message error';
            return;
        }

        unsubSubmit.disabled = true;
        unsubSubmit.textContent = 'Processing...';
        unsubMsg.textContent = '';

        try {
            var res = await fetch('/.netlify/functions/unsubscribe', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ email: email }),
            });
            var data = await res.json();

            if (res.ok) {
                unsubMsg.textContent = data.message || 'If this address is subscribed, we\'ve sent it an email to confirm.';
                unsubMsg.className = 'alert-message success';
                unsubEmail.value = '';
            } else {
                unsubMsg.textContent = data.error || 'Something went wrong.';
                unsubMsg.className = 'alert-message error';
            }
        } catch (err) {
            unsubMsg.textContent = 'Network error. Please try again.';
            unsubMsg.className = 'alert-message error';
        }

        unsubSubmit.disabled = false;
        unsubSubmit.textContent = 'Unsubscribe';
    });

    // ESC key to close
    document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape' && overlay.classList.contains('active')) {
            closePopup();
        }
    });
})();
