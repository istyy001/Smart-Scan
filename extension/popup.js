/**
 * SetuSync Chrome Extension - Popup Logic (v1.3.0)
 * Handles client settings, live credit tracking, voucher fetching, and AutoBiz ERP form filling.
 */

let filterMode = 'pending'; // 'pending' | 'all'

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

    // Setup filter segments
    setupFilterSegments();

    // Check connection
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

    // Open AutoBiz Simulator in browser
    const openSimBtn = document.getElementById('openSimulatorBtn');
    if (openSimBtn) {
        openSimBtn.addEventListener('click', async () => {
            const s = await getSettings();
            const baseUrl = (s.serverUrl || 'http://127.0.0.1:8000').replace(/\/$/, '');
            chrome.tabs.create({ url: `${baseUrl}/test-autobiz` });
        });
    }
}

// ==================== Filter Segments ====================

function setupFilterSegments() {
    const pendingBtn = document.getElementById('filterPendingBtn');
    const allBtn = document.getElementById('filterAllBtn');

    if (pendingBtn && allBtn) {
        pendingBtn.addEventListener('click', () => {
            if (filterMode === 'pending') return;
            filterMode = 'pending';
            pendingBtn.classList.add('active');
            allBtn.classList.remove('active');
            loadEntries();
        });

        allBtn.addEventListener('click', () => {
            if (filterMode === 'all') return;
            filterMode = 'all';
            allBtn.classList.add('active');
            pendingBtn.classList.remove('active');
            loadEntries();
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

// ==================== Connection & User Balance ====================

async function checkConnection(settings) {
    try {
        const response = await fetch(`${settings.serverUrl}/api/ext/entries?date=${getTodayISO()}&include_synced=true`, {
            headers: { 'X-API-Key': settings.apiKey }
        });
        if (response.ok) {
            const data = await response.json();
            setStatus('Connected', 'connected');
            updateUserBadge(data.user);
            renderEntries(data.entries || []);
        } else {
            setStatus('Auth failed (Check API Key)', 'error');
        }
    } catch (e) {
        setStatus('Cannot reach server', 'error');
    }
}

function updateUserBadge(user) {
    const badge = document.getElementById('userCreditBadge');
    const text = document.getElementById('userCreditText');
    if (!badge || !user) return;

    badge.classList.remove('hidden');
    if (user.role === 'admin') {
        text.innerText = 'Admin';
        badge.className = 'badge badge-blue';
    } else {
        const credits = user.credits ?? 0;
        text.innerText = `${credits} Credits`;
        badge.className = credits > 0 ? 'badge badge-success' : 'badge badge-danger';
    }
}

function setStatus(text, state) {
    document.getElementById('statusText').textContent = text;
    const dot = document.getElementById('statusDot');
    dot.className = 'status-dot';
    if (state) dot.classList.add(state);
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
    list.innerHTML = '<div class="empty-msg">Fetching vouchers from SetuSync...</div>';

    const includeSynced = filterMode === 'all';

    try {
        const response = await fetch(`${settings.serverUrl}/api/ext/entries?date=${date}&include_synced=${includeSynced}`, {
            headers: { 'X-API-Key': settings.apiKey }
        });

        if (!response.ok) throw new Error('Failed to fetch vouchers');

        const data = await response.json();
        updateUserBadge(data.user);
        renderEntries(data.entries || []);

    } catch (e) {
        list.innerHTML = `<div class="empty-msg" style="color: #dc2626;">Error: ${e.message}</div>`;
    }
}

async function renderEntries(entries) {
    const list = document.getElementById('entriesList');
    const countEl = document.getElementById('entryCount');
    countEl.textContent = `${entries.length} ${filterMode === 'pending' ? 'pending' : 'total'} vouchers`;

    if (entries.length === 0) {
        list.innerHTML = `<div class="empty-msg">No ${filterMode === 'pending' ? 'pending' : ''} vouchers for this date</div>`;
        return;
    }

    list.innerHTML = '';
    entries.forEach(entry => {
        const isSynced = entry.synced_to_erp;
        const card = document.createElement('div');
        card.className = 'entry-card';

        // Payment badge color mapping
        let paymentBadgeClass = 'badge-cash';
        let paymentLabel = 'Cash';
        const pType = (entry.payment_type || '').toUpperCase();
        if (pType === 'ADVANCE') {
            paymentBadgeClass = 'badge-advance';
            paymentLabel = 'Advance';
        } else if (pType === 'CHEQUE' || pType === 'CHECK') {
            paymentBadgeClass = 'badge-blue';
            paymentLabel = 'Cheque';
        } else if (pType === 'DUE' || pType === 'K1' || pType === 'K-1') {
            paymentBadgeClass = 'badge-due';
            paymentLabel = 'Due';
        }

        const extraSub = [];
        if (entry.rate_without_fare) extraSub.push(`@ ৳${Number(entry.rate_without_fare).toFixed(2)}`);
        if (entry.loading_unloading > 0) extraSub.push(`Load: ৳${entry.loading_unloading}`);
        if (entry.sales_commission > 0) extraSub.push(`Comm: ৳${entry.sales_commission}`);
        if (entry.remarks) extraSub.push(escHtml(entry.remarks));
        const subHtml = extraSub.length > 0 ? `<div style="font-size: 10.5px; color: var(--text-muted); margin-top: 2px;">${extraSub.join(' &bull; ')}</div>` : '';

        card.innerHTML = `
            <div class="entry-header">
                <span class="entry-name" title="${escHtml(entry.customer_name)}">${escHtml(entry.customer_name)}</span>
                <div class="badge-group">
                    <span class="badge badge-blue">${escHtml(entry.brick_type)}</span>
                    <span class="badge ${paymentBadgeClass}">${paymentLabel}</span>
                </div>
            </div>
            <div class="entry-details" style="flex-direction: column; align-items: flex-start; gap: 2px;">
                <div style="display: flex; justify-content: space-between; width: 100%; align-items: baseline;">
                    <span>${formatNum(entry.quantity)} ${entry.unit || 'PIS'}</span>
                    <span class="price">৳${formatNum(entry.total_amount)}</span>
                </div>
                ${subHtml}
            </div>
            <div class="entry-actions">
                <span class="entry-meta">Challan: ${entry.challan_no || '-'}${entry.vehicle_no ? ' • ' + entry.vehicle_no : ''}</span>
                ${
                    isSynced
                        ? `<button class="btn btn-sm btn-outline" disabled style="opacity: 0.7; cursor: default;">
                            <svg viewBox="0 0 24 24" fill="none" stroke="#059669" stroke-width="2.5" style="width:12px;height:12px;"><polyline points="20 6 9 17 4 12"></polyline></svg>
                            <span style="color: #059669;">Autofilled</span>
                        </button>`
                        : `<button class="btn btn-primary btn-sm fill-btn" data-entry-id="${entry.id}">
                            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="width:12px;height:12px;"><polygon points="5 3 19 12 5 21 5 3"></polygon></svg>
                            <span>Autofill Form</span>
                        </button>`
                }
            </div>
        `;

        if (!isSynced) {
            const fillBtn = card.querySelector('.fill-btn');
            fillBtn.addEventListener('click', () => fillForm(entry.id));
        }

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
            alert('Could not fill the form. Please ensure you are currently on the AutoBiz ERP Sales Memo page or the AutoBiz Simulator.');
            return;
        }
        if (response && response.success) {
            // Mark entry as synced in SetuSync database
            markAsSynced(entryId);
            // Update button visual state
            const btn = document.querySelector(`[data-entry-id="${entryId}"]`);
            if (btn) {
                btn.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="#059669" stroke-width="2.5" style="width:12px;height:12px;"><polyline points="20 6 9 17 4 12"></polyline></svg><span style="color: #059669;">Autofilled</span>';
                btn.className = 'btn btn-sm btn-outline';
                btn.disabled = true;
                btn.style.opacity = '0.8';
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
