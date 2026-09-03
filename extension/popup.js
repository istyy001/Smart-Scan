/**
 * SetuSync Chrome Extension — Popup Logic (Client Edition v1.2)
 * Handles client settings, live credit tracking, voucher fetching, and AutoBiz ERP form filling.
 */

// ==================== Initialization ====================
document.addEventListener('DOMContentLoaded', async () => {
    // Default to today's date
    const today = new Date().toISOString().split('T')[0];
    document.getElementById('entryDate').value = today;

    // Load saved client settings
    const settings = await getSettings();
    if (settings.serverUrl) document.getElementById('serverUrl').value = settings.serverUrl;
    if (settings.apiKey) document.getElementById('apiKey').value = settings.apiKey;

    // Setup shortcuts
    setupShortcuts();

    // Check connection & load balance
    if (settings.serverUrl && settings.apiKey) {
        checkConnection(settings);
    } else {
        setStatus('Configure settings to connect', 'error');
        document.getElementById('settingsPanel').classList.remove('hidden');
    }

    // Event listeners
    document.getElementById('settingsToggle').addEventListener('click', toggleSettings);
    document.getElementById('saveSettings').addEventListener('click', saveSettings);
    document.getElementById('loadBtn').addEventListener('click', loadEntries);
    document.getElementById('refreshBtn').addEventListener('click', loadEntries);
});

// ==================== Navigation Shortcuts ====================

function setupShortcuts() {
    // Open Web Dashboard in browser
    const openDashBtn = document.getElementById('openDashboardBtn');
    if (openDashBtn) {
        openDashBtn.addEventListener('click', async () => {
            const s = await getSettings();
            const url = s.serverUrl || 'http://127.0.0.1:8000';
            chrome.tabs.create({ url });
        });
    }

    // Recharge Credits in browser
    const rechargeLink = document.getElementById('rechargeLink');
    if (rechargeLink) {
        rechargeLink.addEventListener('click', async (e) => {
            e.preventDefault();
            const s = await getSettings();
            const base = s.serverUrl || 'http://127.0.0.1:8000';
            chrome.tabs.create({ url: `${base}/settings#recharge` });
        });
    }
}

// ==================== Settings ====================

function toggleSettings() {
    document.getElementById('settingsPanel').classList.toggle('hidden');
}

async function getSettings() {
    return new Promise((resolve) => {
        chrome.storage.local.get(['serverUrl', 'apiKey'], (data) => {
            resolve(data || {});
        });
    });
}

async function saveSettings() {
    const serverUrl = document.getElementById('serverUrl').value.trim().replace(/\/$/, '');
    const apiKey = document.getElementById('apiKey').value.trim();

    if (!serverUrl || !apiKey) {
        showMsg('settingsMsg', 'Please fill both fields', 'error');
        return;
    }

    await chrome.storage.local.set({ serverUrl, apiKey });
    showMsg('settingsMsg', 'Settings saved successfully!', 'success');
    checkConnection({ serverUrl, apiKey });

    setTimeout(() => {
        document.getElementById('settingsPanel').classList.add('hidden');
    }, 1000);
}

// ==================== Connection & Credit Sync ====================

async function checkConnection(settings) {
    try {
        const response = await fetch(`${settings.serverUrl}/api/ext/entries?date=${getTodayISO()}`, {
            headers: { 'X-API-Key': settings.apiKey }
        });
        if (response.ok) {
            const data = await response.json();
            setStatus('Connected to SetuSync', 'connected');
            updateCreditDisplay(data.user);
            renderEntries(data.entries || []);
        } else {
            setStatus('Authentication failed (Check API Key)', 'error');
            resetCreditDisplay();
        }
    } catch (e) {
        setStatus('Cannot reach server', 'error');
        resetCreditDisplay();
    }
}

function setStatus(text, state) {
    document.getElementById('statusText').textContent = text;
    const dot = document.getElementById('statusDot');
    dot.className = 'status-dot';
    if (state) dot.classList.add(state);
}

function updateCreditDisplay(user) {
    const bar = document.getElementById('creditBar');
    const balText = document.getElementById('creditBalanceText');
    if (!balText || !user) return;

    const credits = typeof user.credits === 'number' ? user.credits : user.credits;
    if (credits === 0) {
        bar.className = 'credit-bar zero';
        balText.innerHTML = `Balance: <strong>0 Credits (Empty)</strong>`;
    } else {
        bar.className = 'credit-bar';
        balText.innerHTML = `Balance: <strong>${credits} Credits</strong>`;
    }
}

function resetCreditDisplay() {
    const balText = document.getElementById('creditBalanceText');
    if (balText) {
        balText.innerHTML = `Balance: <strong>Offline</strong>`;
    }
}

// ==================== Load Entries ====================

async function loadEntries() {
    const settings = await getSettings();
    if (!settings.serverUrl || !settings.apiKey) {
        setStatus('Configure settings first', 'error');
        return;
    }

    const date = document.getElementById('entryDate').value;
    const list = document.getElementById('entriesList');
    list.innerHTML = '<div class="empty-msg">Loading vouchers...</div>';

    try {
        const response = await fetch(`${settings.serverUrl}/api/ext/entries?date=${date}`, {
            headers: { 'X-API-Key': settings.apiKey }
        });

        if (!response.ok) throw new Error('Failed to fetch vouchers');

        const data = await response.json();
        updateCreditDisplay(data.user);
        renderEntries(data.entries || []);

    } catch (e) {
        list.innerHTML = `<div class="empty-msg" style="color: #DC2626;">Error: ${e.message}</div>`;
    }
}

async function renderEntries(entries) {
    const list = document.getElementById('entriesList');
    document.getElementById('entryCount').textContent = `${entries.length} pending entries`;

    if (entries.length === 0) {
        list.innerHTML = '<div class="empty-msg">No pending entries for this date</div>';
        return;
    }

    list.innerHTML = '';
    entries.forEach(entry => {
        const card = document.createElement('div');
        card.className = 'entry-card';
        card.innerHTML = `
            <div class="entry-header">
                <span class="entry-name">${escHtml(entry.customer_name)}</span>
                <span class="badge badge-blue">${escHtml(entry.brick_type)}</span>
            </div>
            <div class="entry-details">
                <span>${formatNum(entry.quantity)} ${entry.unit}</span>
                <span>৳${formatNum(entry.total_amount)}</span>
                <span style="font-family: monospace;">Ref: ${entry.challan_no || '—'}</span>
            </div>
            <div class="entry-actions">
                <button class="btn btn-primary btn-sm fill-btn" data-entry-id="${entry.id}">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="width:12px;height:12px;"><polygon points="5 3 19 12 5 21 5 3"></polygon></svg>
                    <span>Autofill Form</span>
                </button>
            </div>
        `;
        const fillBtn = card.querySelector('.fill-btn');
        fillBtn.addEventListener('click', () => fillForm(entry.id));
        list.appendChild(card);
    });

    // Store entries locally for content script access
    await chrome.storage.local.set({ currentEntries: entries });
}

// ==================== Autofill Form on AutoBiz ERP ====================

async function fillForm(entryId) {
    const { currentEntries } = await chrome.storage.local.get('currentEntries');
    const entry = (currentEntries || []).find(e => e.id === entryId);
    if (!entry) {
        alert('Entry not found');
        return;
    }

    // Send message to content script on active tab
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (!tab) {
        alert('No active browser tab found.');
        return;
    }

    chrome.tabs.sendMessage(tab.id, {
        action: 'FILL_FORM',
        data: entry
    }, (response) => {
        if (chrome.runtime.lastError) {
            alert('Could not fill the form. Please make sure you are currently on the AutoBiz ERP Sales Memo page.');
            return;
        }
        if (response && response.success) {
            // Mark entry as synced in SetuSync database
            markAsSynced(entryId);
            // Update button visual state
            const btn = document.querySelector(`[data-entry-id="${entryId}"]`);
            if (btn) {
                btn.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" style="width:12px;height:12px;"><polyline points="20 6 9 17 4 12"></polyline></svg><span>Autofilled</span>';
                btn.className = 'btn btn-success btn-sm';
                btn.disabled = true;
            }
        }
    });
}

async function markAsSynced(entryId) {
    const settings = await getSettings();
    try {
        await fetch(`${settings.serverUrl}/api/ext/entries/${entryId}/synced`, {
            method: 'POST',
            headers: { 'X-API-Key': settings.apiKey }
        });
    } catch (e) {
        console.error('Failed to mark entry as synced:', e);
    }
}

// ==================== Utilities ====================

function getTodayISO() {
    return new Date().toISOString().split('T')[0];
}

function formatNum(n) {
    return new Intl.NumberFormat('en-IN').format(Math.round(n));
}

function escHtml(str) {
    const div = document.createElement('div');
    div.textContent = str || '';
    return div.innerHTML;
}

function showMsg(id, text, type) {
    const el = document.getElementById(id);
    el.textContent = text;
    el.className = `msg ${type}`;
    el.classList.remove('hidden');
    setTimeout(() => el.classList.add('hidden'), 3000);
}
