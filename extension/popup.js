/**
 * SetuSync Chrome Extension - Popup Logic (v1.3.0)
 * Handles client settings, live credit tracking, voucher fetching, and AutoBiz ERP form filling.
 */

let filterMode = 'pending'; // 'pending' | 'all'

// AutoBiz ERP Official Product Code Mapping
const PRODUCT_CODES = {
    'picket': '146001',
    '1st class': '146002',
    '1st': '146002',
    'first class': '146002',
    '2nd class': '146003',
    '2nd': '146003',
    'second class': '146003',
    'bolder': '146004',
    'boulder': '146004',
    'siptin': '146005',
    'macadam': '146006',
    'adhla': '146007',
    'rabish': '146008',
    'rubbish': '146008',
};

function getProductCode(brickType) {
    if (!brickType) return '';
    const cleaned = String(brickType).trim().toLowerCase();
    if (PRODUCT_CODES[cleaned]) {
        return PRODUCT_CODES[cleaned];
    }
    for (const [key, code] of Object.entries(PRODUCT_CODES)) {
        if (cleaned.includes(key) || key.includes(cleaned)) {
            return code;
        }
    }
    return brickType;
}

/**
 * AutoBiz ERP Transportation Payable A/C Mapping:
 * - 'M' / 'm' / Mannan -> 'Abdul Mannan- Truck Fare Payable'
 * - 'R' / 'r' / Rajib -> 'Md. Rajib-Truck Fare'
 * - 'own' / 'won' / 'uom' / blank -> '' (leave empty, do not fill)
 */
function getTransportPayableAccount(ledgerPage) {
    if (!ledgerPage) return '';
    const cleaned = String(ledgerPage).trim().toLowerCase();
    if (['own', 'won', 'uom', 'nij', 'নিজ', 'self', 'none'].includes(cleaned)) {
        return '';
    }
    if (cleaned === 'm' || cleaned === 'এম' || cleaned.startsWith('mannan') || cleaned.includes('abdul mannan')) {
        return 'Abdul Mannan- Truck Fare Payable';
    }
    if (cleaned === 'r' || cleaned === 'আর' || cleaned.startsWith('rajib') || cleaned.includes('md. rajib')) {
        return 'Md. Rajib-Truck Fare';
    }
    if (cleaned.startsWith('m')) {
        return 'Abdul Mannan- Truck Fare Payable';
    }
    if (cleaned.startsWith('r')) {
        return 'Md. Rajib-Truck Fare';
    }
    return '';
}

// ==================== Initialization ====================
document.addEventListener('DOMContentLoaded', async () => {
    // Default to today's date
    const today = new Date().toISOString().split('T')[0];
    document.getElementById('entryDate').value = today;

    // Load saved client settings & reference number
    const settings = await getSettings();
    if (settings.serverUrl) document.getElementById('serverUrl').value = settings.serverUrl;
    if (settings.apiKey) document.getElementById('apiKey').value = settings.apiKey;
    if (settings.commonReference) document.getElementById('commonReference').value = settings.commonReference;

    // Common reference input listeners
    const refInput = document.getElementById('commonReference');
    if (refInput) {
        refInput.addEventListener('input', async (e) => {
            const commonReference = e.target.value.trim();
            await chrome.storage.local.set({ commonReference });
        });
    }
    const clearRefBtn = document.getElementById('clearReferenceBtn');
    if (clearRefBtn) {
        clearRefBtn.addEventListener('click', async () => {
            if (refInput) refInput.value = '';
            await chrome.storage.local.set({ commonReference: '' });
        });
    }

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
        chrome.storage.local.get(['serverUrl', 'apiKey', 'commonReference'], (data) => {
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

        const prodCode = entry.product_code || getProductCode(entry.brick_type);
        const transAccount = entry.transport_payable || getTransportPayableAccount(entry.ledger_page);
        const extraSub = [];
        if (prodCode) extraSub.push(`Code: <strong>${escHtml(prodCode)}</strong>`);
        if (transAccount) {
            const shortName = transAccount.includes('Mannan') ? 'Mannan' : (transAccount.includes('Rajib') ? 'Rajib' : transAccount);
            extraSub.push(`Truck A/C: <strong>${escHtml(shortName)}</strong>`);
        } else if (entry.ledger_page && ['own', 'won', 'uom', 'nij'].includes(String(entry.ledger_page).toLowerCase())) {
            extraSub.push(`Truck: <em>Own</em>`);
        }
        const effectiveRate = entry.unit_price || entry.rate_with_fare || (entry.total_amount && entry.quantity ? (entry.total_amount / entry.quantity) : entry.rate_without_fare);
        if (effectiveRate) extraSub.push(`Rate: ৳${Number(effectiveRate).toFixed(2)}`);
        if (entry.loading_unloading > 0) extraSub.push(`Load: ৳${entry.loading_unloading}`);
        if (entry.sales_commission > 0) extraSub.push(`Comm: ৳${entry.sales_commission}`);
        const remarksSummary = [entry.customer_name, entry.address, entry.challan_no].filter(Boolean).join('-');
        if (remarksSummary) extraSub.push(`Remarks: ${escHtml(remarksSummary)}`);
        const subHtml = extraSub.length > 0 ? `<div style="font-size: 10.5px; color: var(--text-muted); margin-top: 2px;">${extraSub.join(' &bull; ')}</div>` : '';

        card.innerHTML = `
            <div class="entry-header">
                <span class="entry-name" title="${escHtml(entry.customer_name)}">${escHtml(entry.customer_name)}</span>
                <div class="badge-group">
                    <span class="badge badge-blue" title="ERP Product Code: ${escHtml(prodCode)}">${escHtml(entry.brick_type)}</span>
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
                <button class="btn ${isSynced ? 'btn-outline' : 'btn-primary'} btn-sm fill-btn" data-entry-id="${entry.id}">
                    ${
                        isSynced
                            ? `<svg viewBox="0 0 24 24" fill="none" stroke="#059669" stroke-width="2.5" style="width:12px;height:12px;"><polyline points="20 6 9 17 4 12"></polyline></svg>
                               <span style="color: #059669; font-weight: 600;">Re-fill</span>`
                            : `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="width:12px;height:12px;"><polygon points="5 3 19 12 5 21 5 3"></polygon></svg>
                               <span>Autofill Form</span>`
                    }
                </button>
            </div>
        `;

        const fillBtn = card.querySelector('.fill-btn');
        if (fillBtn) {
            fillBtn.addEventListener('click', () => fillForm(entry.id));
        }

        list.appendChild(card);
    });

    // Store entries locally for content script access
    await chrome.storage.local.set({ currentEntries: entries });
}

// ==================== Autofill Form on AutoBiz ERP ====================

async function fillForm(entryId) {
    const { currentEntries, commonReference } = await chrome.storage.local.get(['currentEntries', 'commonReference']);
    const entry = (currentEntries || []).find(e => e.id === entryId);
    if (!entry) {
        alert('Entry not found. Please click Refresh in the extension.');
        return;
    }

    const refInput = document.getElementById('commonReference');
    const activeRef = refInput ? refInput.value.trim() : (commonReference || '');

    const payload = {
        ...entry,
        common_reference: activeRef
    };

    // Visual button feedback
    const btn = document.querySelector(`[data-entry-id="${entryId}"]`);
    const originalHtml = btn ? btn.innerHTML : '';
    if (btn) {
        btn.innerHTML = '<span>Filling...</span>';
        btn.style.pointerEvents = 'none';
    }

    // Send message to content script on active tab
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (!tab) {
        if (btn) { btn.innerHTML = originalHtml; btn.style.pointerEvents = 'auto'; }
        alert('No active browser tab found. Please switch to the AutoBiz ERP tab.');
        return;
    }

    // Ensure content script is fresh and active in the top frame of the tab
    if (chrome.scripting) {
        try {
            await chrome.scripting.executeScript({
                target: { tabId: tab.id, allFrames: false },
                files: ['content.js']
            });
        } catch (e) {
            // Ignore if already active or restricted
        }
    }

    let responded = false;
    const timeoutId = setTimeout(() => {
        if (!responded) {
            responded = true;
            if (btn) { btn.innerHTML = originalHtml; btn.style.pointerEvents = 'auto'; }
            alert('SetuSync Autofill Notice: Could not locate the AutoBiz ERP Sales Memo form.\n\nPlease verify:\n1. You are viewing the AutoBiz ERP Sales Memo (Invoice) page.\n2. Refresh (F5) the AutoBiz ERP tab and click Autofill again.');
        }
    }, 3500);

    chrome.tabs.sendMessage(tab.id, {
        action: 'FILL_FORM',
        data: payload
    }, (response) => {
        if (responded) return;
        clearTimeout(timeoutId);
        responded = true;

        if (btn) {
            btn.style.pointerEvents = 'auto';
        }

        if (chrome.runtime.lastError) {
            if (btn) btn.innerHTML = originalHtml;
            alert('Could not connect to the AutoBiz ERP page.\n\nPlease refresh (F5) the AutoBiz ERP tab and try again.');
            return;
        }

        if (response && response.success) {
            markAsSynced(entryId);
            if (btn) {
                btn.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="#059669" stroke-width="2.5" style="width:12px;height:12px;"><polyline points="20 6 9 17 4 12"></polyline></svg><span style="color: #059669; font-weight: 600;">Autofilled</span>';
                btn.className = 'btn btn-sm btn-outline fill-btn';
            }
        } else {
            if (btn) btn.innerHTML = originalHtml;
            const msg = response ? (response.error || response.reason || 'Sales form not found') : 'No response from page';
            alert(`SetuSync Autofill Notice: ${msg}\n\nPlease verify that the AutoBiz ERP Sales Memo page is open and refreshed (F5).`);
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
