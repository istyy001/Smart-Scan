/**
 * SetuSync Chrome Extension — Popup Logic
 * Handles settings, fetching entries from API, and sending fill commands.
 */

// ==================== Init ====================
document.addEventListener('DOMContentLoaded', async () => {
    // Set today's date
    const today = new Date().toISOString().split('T')[0];
    document.getElementById('entryDate').value = today;

    // Load saved settings
    const settings = await getSettings();
    if (settings.serverUrl) document.getElementById('serverUrl').value = settings.serverUrl;
    if (settings.apiKey) document.getElementById('apiKey').value = settings.apiKey;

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
    showMsg('settingsMsg', 'Settings saved!', 'success');
    checkConnection({ serverUrl, apiKey });

    setTimeout(() => {
        document.getElementById('settingsPanel').classList.add('hidden');
    }, 1000);
}

// ==================== Connection ====================

async function checkConnection(settings) {
    try {
        const response = await fetch(`${settings.serverUrl}/api/ext/entries?date=${getTodayISO()}`, {
            headers: { 'X-API-Key': settings.apiKey }
        });
        if (response.ok) {
            setStatus('Connected to SetuSync', 'connected');
            // Auto-load entries
            loadEntries();
        } else {
            setStatus('Authentication failed', 'error');
        }
    } catch (e) {
        setStatus('Cannot reach server', 'error');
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
    list.innerHTML = '<div class="empty-msg">Loading...</div>';

    try {
        const response = await fetch(`${settings.serverUrl}/api/ext/entries?date=${date}`, {
            headers: { 'X-API-Key': settings.apiKey }
        });

        if (!response.ok) throw new Error('Failed to fetch');

        const data = await response.json();
        const entries = data.entries || [];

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

        // Store entries for the content script
        await chrome.storage.local.set({ currentEntries: entries });

    } catch (e) {
        list.innerHTML = `<div class="empty-msg" style="color: #DC2626;">Error: ${e.message}</div>`;
    }
}

// ==================== Fill Form ====================

async function fillForm(entryId) {
    // Get the entry data from storage
    const { currentEntries } = await chrome.storage.local.get('currentEntries');
    const entry = (currentEntries || []).find(e => e.id === entryId);
    if (!entry) {
        alert('Entry not found');
        return;
    }

    // Send message to the content script on the active tab
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (!tab) {
        alert('No active tab found');
        return;
    }

    chrome.tabs.sendMessage(tab.id, {
        action: 'FILL_FORM',
        data: entry
    }, (response) => {
        if (chrome.runtime.lastError) {
            alert('Could not fill the form. Make sure you are on the AutoBiz ERP page.');
            return;
        }
        if (response && response.success) {
            // Mark as synced
            markAsSynced(entryId);
            // Update button UI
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
        console.error('Failed to mark as synced:', e);
    }
}

// ==================== Helpers ====================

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
