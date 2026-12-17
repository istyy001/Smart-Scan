/**
 * Smart Scan Upload Page - JavaScript

 * Handles image upload, OCR processing, inline table editing, and commit flow.
 */

let currentBatchId = null;
let entriesData = [];
let selectedFile = null;

// ==================== Upload Zone ====================

const uploadZone = document.getElementById('uploadZone');
const fileInput = document.getElementById('fileInput');

// Drag and drop
uploadZone.addEventListener('dragover', (e) => {
    e.preventDefault();
    uploadZone.classList.add('dragover');
});

uploadZone.addEventListener('dragleave', () => {
    uploadZone.classList.remove('dragover');
});

uploadZone.addEventListener('drop', (e) => {
    e.preventDefault();
    uploadZone.classList.remove('dragover');
    const files = e.dataTransfer.files;
    if (files.length > 0) handleFileSelect(files[0]);
});

// File input change
fileInput.addEventListener('change', (e) => {
    if (e.target.files.length > 0) handleFileSelect(e.target.files[0]);
});

let currentRotation = 0; // 0, 90, 180, 270 degrees
let currentSourceImage = null;

function handleFileSelect(file) {
    // Validate
    const validTypes = ['image/jpeg', 'image/png', 'image/webp'];
    if (!validTypes.includes(file.type)) {
        showToast('Please select a JPG, PNG, or WebP image');
        return;
    }
    if (file.size > 10 * 1024 * 1024) {
        showToast('File is too large. Maximum 10MB.');
        return;
    }

    selectedFile = file;
    currentRotation = 0;

    // Show preview using HTML5 Canvas for true proportional scaling and centering
    const reader = new FileReader();
    reader.onload = (e) => {
        currentSourceImage = new Image();
        currentSourceImage.onload = () => {
            document.getElementById('imagePreview').classList.remove('hidden');
            uploadZone.classList.add('hidden');

            renderRotatedPreview();
            updateRotationUI();

            const nameEl = document.getElementById('previewFileName');
            if (nameEl) nameEl.textContent = file.name;

            if (window.lucide) window.lucide.createIcons();
        };
        currentSourceImage.src = e.target.result;
    };
    reader.readAsDataURL(file);
}

function rotatePreview(degrees) {
    currentRotation = (currentRotation + degrees) % 360;
    if (currentRotation < 0) currentRotation += 360;
    renderRotatedPreview();
    updateRotationUI();
}

function resetRotation() {
    currentRotation = 0;
    renderRotatedPreview();
    updateRotationUI();
}

function renderRotatedPreview() {
    if (!currentSourceImage) return;
    const canvas = document.getElementById('previewCanvas');
    if (!canvas) return;

    const isSideways = currentRotation === 90 || currentRotation === 270;
    const srcW = currentSourceImage.naturalWidth;
    const srcH = currentSourceImage.naturalHeight;

    const targetW = isSideways ? srcH : srcW;
    const targetH = isSideways ? srcW : srcH;

    canvas.width = targetW;
    canvas.height = targetH;

    const ctx = canvas.getContext('2d');
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = 'high';
    ctx.clearRect(0, 0, targetW, targetH);

    ctx.save();
    ctx.translate(targetW / 2, targetH / 2);
    ctx.rotate((currentRotation * Math.PI) / 180);
    ctx.drawImage(currentSourceImage, -srcW / 2, -srcH / 2);
    ctx.restore();

    // Update metadata badge
    const dimsEl = document.getElementById('previewDimensions');
    if (dimsEl) {
        dimsEl.textContent = `${targetW} × ${targetH} px`;
    }
}

function updateRotationUI() {
    const badge = document.getElementById('rotationBadge');
    if (badge) {
        const isUpright = currentRotation === 0;
        const orientationLabel = isUpright ? '0° Upright' : (currentRotation === 180 ? '180° Inverted' : `${currentRotation}° Landscape`);
        badge.innerText = orientationLabel;
        badge.className = isUpright ? 'badge badge-success' : 'badge badge-blue';
    }
    const resetBtn = document.getElementById('resetRotateBtn');
    if (resetBtn) {
        resetBtn.style.display = currentRotation === 0 ? 'none' : 'inline-flex';
    }
}

// ==================== Process Image ====================

async function processImage() {
    if (!selectedFile) return;

    // Show processing overlay
    document.getElementById('processingOverlay').classList.add('active');

    try {
        // Send original photo with requested rotation to backend for high-quality lossless Pillow rotation
        const formData = new FormData();
        formData.append('file', selectedFile);
        formData.append('rotation', currentRotation);

        const response = await fetch('/upload/process', {
            method: 'POST',
            body: formData,
        });

        const data = await response.json();

        if (!response.ok) {
            if (response.status === 402 || data.insufficient_credits) {
                if (confirm('Insufficient Credits (0 remaining)!\n\nEach memo extraction costs 1 credit. Would you like to recharge your credits now via bKash (+8801517835859)?')) {
                    window.location.href = '/settings#recharge';
                }
                return;
            }
            throw new Error(data.error || 'Processing failed');
        }

        // Dynamically update header credit badge if provided
        if (data.remaining_credits !== undefined) {
            const countEl = document.getElementById('headerCreditsCount');
            if (countEl) countEl.innerText = data.remaining_credits;
            const badgeEl = document.getElementById('headerCreditsBadge');
            if (badgeEl && data.remaining_credits <= 0) {
                badgeEl.classList.remove('badge-success');
                badgeEl.classList.add('badge-error');
            }
        }

        currentBatchId = data.batch_id;
        entriesData = data.entries || [];

        // Set date in dd/mm/yy format
        const formattedDate = formatToDDMMYY(data.date || data.date_iso);
        const isoDate = data.date_iso || parseToISODate(data.date);
        const memoDateDisplay = document.getElementById('memoDateDisplay');
        const memoDateInput = document.getElementById('memoDate');
        if (memoDateDisplay) memoDateDisplay.value = formattedDate;
        if (memoDateInput) memoDateInput.value = isoDate;

        // Render the editable table
        renderEntriesTable();

        // Show Step 2
        document.getElementById('step-upload').classList.add('hidden');
        document.getElementById('step-review').classList.remove('hidden');
        updateTotals();

    } catch (error) {
        alert('Error: ' + error.message);
    } finally {
        document.getElementById('processingOverlay').classList.remove('active');
    }
}

// ==================== Render Editable Table ====================

const BRICK_TYPES = ['1st Class', 'Picket', '2nd Class', 'Adhla', 'Macadam', 'Siptin', 'Rabish'];
const UNITS = ['PIS', 'CFT'];
const PAYMENT_TYPES = ['CASH', 'ADVANCE', 'DUE', 'CHEQUE'];

function renderEntriesTable() {
    const tbody = document.getElementById('entriesBody');
    tbody.innerHTML = '';

    entriesData.forEach((entry, index) => {
        // Normalize any legacy K1/K-1 payment type to DUE
        if (entry.payment_type === 'K1' || entry.payment_type === 'K-1') {
            entry.payment_type = 'DUE';
        }
        const tr = createEntryRow(entry, index);
        tbody.appendChild(tr);
    });

    document.getElementById('entryCount').textContent = `${entriesData.length} entries`;
    if (window.lucide && typeof window.lucide.createIcons === 'function') {
        window.lucide.createIcons();
    }
}

function createEntryRow(entry, index) {
    const tr = document.createElement('tr');
    tr.dataset.index = index;

    tr.innerHTML = `
        <td class="text-muted text-sm" style="text-align: center;">${index + 1}</td>
        <td><input class="cell-input" data-field="customer_name" list="customerDatalist" value="${esc(entry.customer_name || '')}" style="min-width: 100px;" placeholder="Party Name"></td>
        <td><input class="cell-input" data-field="address" value="${esc(entry.address || '')}" style="min-width: 80px;"></td>

        <td><input class="cell-input" data-field="ledger_page" value="${esc(entry.ledger_page || '')}" style="width:40px; text-align: center;"></td>
        <td><input class="cell-input" data-field="vehicle_no" value="${esc(entry.vehicle_no || '')}" style="width:65px;"></td>
        <td><input class="cell-input" data-field="challan_no" value="${esc(entry.challan_no || '')}" style="width:60px;"></td>
        <td>
            <select class="cell-select" data-field="brick_type" style="width:86px;">
                ${BRICK_TYPES.map(bt => `<option value="${bt}" ${entry.brick_type === bt ? 'selected' : ''}>${bt}</option>`).join('')}
            </select>
        </td>
        <td><input class="cell-input" type="number" data-field="quantity" value="${entry.quantity || 0}" style="width:60px; text-align: right;" oninput="recalcRow(this)"></td>
        <td>
            <select class="cell-select" data-field="unit" style="width:48px;">
                ${UNITS.map(u => `<option value="${u}" ${entry.unit === u ? 'selected' : ''}>${u}</option>`).join('')}
            </select>
        </td>
        <td><input class="cell-input" type="number" step="0.01" data-field="rate_with_fare" value="${entry.rate_with_fare || 0}" style="width:52px; text-align: right;" oninput="recalcRow(this)"></td>
        <td><input class="cell-input" type="number" step="0.01" data-field="rate_without_fare" value="${entry.rate_without_fare || 0}" style="width:52px; text-align: right;" oninput="recalcRow(this)"></td>
        <td><input class="cell-input" type="number" step="0.01" data-field="truck_fare" value="${entry.truck_fare || 0}" style="width:46px; text-align: right;" oninput="recalcRow(this)"></td>
        <td><input class="cell-input" type="number" step="0.01" data-field="loading_unloading" value="${entry.loading_unloading || 0}" style="width:46px; text-align: right;" oninput="recalcRow(this)"></td>
        <td><input class="cell-input" type="number" step="0.01" data-field="sales_commission" value="${entry.sales_commission || 0}" style="width:46px; text-align: right;" oninput="recalcRow(this)"></td>
        <td><input class="cell-input" type="number" data-field="total_amount" value="${entry.total_amount || 0}" style="width:76px; text-align: right; font-weight:600;"></td>
        <td>
            <select class="cell-select" data-field="payment_type" style="width:72px;">
                ${PAYMENT_TYPES.map(pt => `<option value="${pt}" ${entry.payment_type === pt ? 'selected' : ''}>${pt}</option>`).join('')}
            </select>
        </td>
        <td style="text-align: center;">
            <button class="btn btn-ghost btn-sm" onclick="removeRow(${index})" title="Remove row" style="color: var(--danger); padding: 2px;">
                <svg style="width:14px;height:14px;stroke-width:2;stroke:currentColor;fill:none;" viewBox="0 0 24 24"><path d="M3 6h18M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/></svg>
            </button>
        </td>
    `;

    const DITTO_MARKS = ['||', '"', '”', '“', "''", ',,', '//', '--'];

    // Update data on input change and resolve ditto marks
    tr.querySelectorAll('.cell-input, .cell-select').forEach(input => {
        if (input.classList.contains('cell-input')) {
            input.addEventListener('input', () => {
                const trimmed = input.value.trim();
                if (DITTO_MARKS.includes(trimmed) && index > 0) {
                    const field = input.dataset.field;
                    const prevVal = entriesData[index - 1][field];
                    if (prevVal !== undefined && prevVal !== null && prevVal !== '') {
                        input.value = prevVal;
                        entriesData[index][field] = input.type === 'number' ? (parseFloat(prevVal) || 0) : prevVal;
                        if (input.hasAttribute('oninput')) {
                            recalcRow(input);
                        }
                        updateTotals();
                        showToast(`Copied "${prevVal}" from upper cell`);
                    }
                }
            });
        }

        input.addEventListener('change', () => {
            const field = input.dataset.field;
            let value = input.value;
            if (input.type === 'number') value = parseFloat(value) || 0;
            entriesData[index][field] = value;
            updateTotals();
        });
    });

    return tr;
}

function recalcRow(input) {
    const tr = input.closest('tr');
    const idx = parseInt(tr.dataset.index);
    const qty = parseFloat(tr.querySelector('[data-field="quantity"]').value) || 0;
    const rateWith = parseFloat(tr.querySelector('[data-field="rate_with_fare"]').value) || 0;
    const rateWithout = parseFloat(tr.querySelector('[data-field="rate_without_fare"]').value) || 0;
    const truck = parseFloat(tr.querySelector('[data-field="truck_fare"]')?.value) || 0;
    const load = parseFloat(tr.querySelector('[data-field="loading_unloading"]')?.value) || 0;
    const comm = parseFloat(tr.querySelector('[data-field="sales_commission"]')?.value) || 0;

    // Auto-calculate total if rate_with_fare is set
    let rate = rateWith;
    if (rate <= 0 && rateWithout > 0) {
        rate = rateWithout + truck + load + comm;
    }
    const total = Math.round(qty * (rate > 0 ? rate : rateWithout));
    tr.querySelector('[data-field="total_amount"]').value = total;
    entriesData[idx].quantity = qty;
    entriesData[idx].rate_with_fare = rateWith;
    entriesData[idx].rate_without_fare = rateWithout;
    entriesData[idx].truck_fare = truck;
    entriesData[idx].loading_unloading = load;
    entriesData[idx].sales_commission = comm;
    entriesData[idx].total_amount = total;
    updateTotals();
}

function addRow() {
    const newEntry = {
        serial_no: entriesData.length + 1,
        customer_name: '',
        address: '',
        ledger_page: '',
        vehicle_no: '',
        challan_no: '',
        brick_type: '1st Class',
        quantity: 0,
        unit: 'PIS',
        rate_with_fare: 0,
        rate_without_fare: 0,
        truck_fare: 0,
        loading_unloading: 0,
        sales_commission: 0,
        total_amount: 0,
        dispatch_point: document.getElementById('defaultDispatch').value,
        payment_type: 'CASH',
    };
    entriesData.push(newEntry);
    renderEntriesTable();
}

function removeRow(index) {
    entriesData.splice(index, 1);
    renderEntriesTable();
    updateTotals();
}

function updateTotals() {
    const totalQty = entriesData.reduce((sum, e) => sum + (parseFloat(e.quantity) || 0), 0);
    const totalAmt = entriesData.reduce((sum, e) => sum + (parseFloat(e.total_amount) || 0), 0);
    document.getElementById('totalQty').innerHTML = `<strong>${formatNumber(totalQty)}</strong>`;
    document.getElementById('totalAmount').innerHTML = `<strong>৳${formatNumber(totalAmt)}</strong>`;
    document.getElementById('entryCount').textContent = `${entriesData.length} entries`;
}

// ==================== Commit Entries ====================

async function commitEntries() {
    if (entriesData.length === 0) {
        showToast('No entries to save');
        return;
    }

    const memoDateDisplay = document.getElementById('memoDateDisplay');
    const memoDateInput = document.getElementById('memoDate');
    const memoDate = (memoDateDisplay && memoDateDisplay.value.trim()) ? memoDateDisplay.value.trim() : (memoDateInput ? memoDateInput.value : '');
    const dispatch = document.getElementById('defaultDispatch').value;

    // Apply dispatch point to all entries
    entriesData.forEach(e => {
        if (!e.dispatch_point) e.dispatch_point = dispatch;
    });

    // Collect latest values from the table
    const rows = document.querySelectorAll('#entriesBody tr');
    rows.forEach((tr, index) => {
        if (index < entriesData.length) {
            tr.querySelectorAll('.cell-input, .cell-select').forEach(input => {
                const field = input.dataset.field;
                let value = input.value;
                if (input.type === 'number') value = parseFloat(value) || 0;
                entriesData[index][field] = value;
            });
        }
    });

    const commitBtn = document.getElementById('commitBtn');
    commitBtn.disabled = true;
    commitBtn.textContent = 'Saving...';

    try {
        const response = await fetch('/upload/commit', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                batch_id: currentBatchId,
                date: memoDate,
                entries: entriesData,
            }),
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.error || 'Failed to save');
        }

        // Show success
        document.getElementById('step-review').classList.add('hidden');
        document.getElementById('step-success').classList.remove('hidden');
        document.getElementById('successMessage').textContent =
            `${data.count} entries have been saved to the database.`;

        commitBtn.innerHTML = '<span>Saving to Database...</span>';
    } catch (error) {
        alert('Error: ' + error.message);
        commitBtn.disabled = false;
        commitBtn.innerHTML = '<svg style="width:16px;height:16px;stroke-width:2;stroke:currentColor;fill:none;display:inline-block;vertical-align:middle;margin-right:6px;" viewBox="0 0 24 24"><polyline points="20 6 9 17 4 12"></polyline></svg><span>Commit to Database</span>';
    }
}

// ==================== Helpers ====================

function resetUpload() {
    selectedFile = null;
    currentSourceImage = null;
    currentRotation = 0;
    updateRotationUI();
    currentBatchId = null;
    entriesData = [];
    fileInput.value = '';
    document.getElementById('imagePreview').classList.add('hidden');
    uploadZone.classList.remove('hidden');
    document.getElementById('step-upload').classList.remove('hidden');
    document.getElementById('step-review').classList.add('hidden');
    document.getElementById('step-success').classList.add('hidden');
}

function esc(str) {
    const div = document.createElement('div');
    div.textContent = str;
    return div.innerHTML.replace(/"/g, '&quot;');
}

function formatNumber(n) {
    return new Intl.NumberFormat('en-IN').format(Math.round(n));
}

function formatToDDMMYY(dateStr) {
    if (!dateStr) return '';
    const str = String(dateStr).trim();
    // Check if already in DD/MM/YY format (e.g. 20/08/26)
    const slashMatch = str.match(/^(\d{1,2})\/(\d{1,2})\/(\d{2,4})$/);
    if (slashMatch) {
        const d = slashMatch[1].padStart(2, '0');
        const m = slashMatch[2].padStart(2, '0');
        const y = slashMatch[3].slice(-2);
        return `${d}/${m}/${y}`;
    }
    // If in ISO YYYY-MM-DD
    const isoMatch = str.match(/^(\d{4})-(\d{1,2})-(\d{1,2})$/);
    if (isoMatch) {
        const y = isoMatch[1].slice(-2);
        const m = isoMatch[2].padStart(2, '0');
        const d = isoMatch[3].padStart(2, '0');
        return `${d}/${m}/${y}`;
    }
    return str;
}

function parseToISODate(ddmmyyStr) {
    if (!ddmmyyStr) return '';
    const str = String(ddmmyyStr).trim();
    if (/^\d{4}-\d{2}-\d{2}$/.test(str)) return str;
    const m = str.match(/^(\d{1,2})[\/\-\.](\d{1,2})[\/\-\.](\d{2,4})$/);
    if (m) {
        const d = m[1].padStart(2, '0');
        const mon = m[2].padStart(2, '0');
        let y = parseInt(m[3], 10);
        if (y < 100) y = 2000 + y;
        return `${y}-${mon}-${d}`;
    }
    return '';
}

function openMemoDatePicker() {
    const dateInput = document.getElementById('memoDate');
    if (!dateInput) return;
    if (typeof dateInput.showPicker === 'function') {
        dateInput.showPicker();
    } else {
        dateInput.focus();
        dateInput.click();
    }
}

// Wire up Memo Date synchronization between dd/mm/yy input and native picker
document.addEventListener('DOMContentLoaded', () => {
    const memoDateDisplay = document.getElementById('memoDateDisplay');
    const memoDateInput = document.getElementById('memoDate');
    if (memoDateInput) {
        memoDateInput.addEventListener('change', () => {
            if (memoDateDisplay) {
                memoDateDisplay.value = formatToDDMMYY(memoDateInput.value);
            }
        });
    }
    if (memoDateDisplay) {
        memoDateDisplay.addEventListener('blur', () => {
            const iso = parseToISODate(memoDateDisplay.value);
            if (iso && memoDateInput) {
                memoDateInput.value = iso;
                memoDateDisplay.value = formatToDDMMYY(iso);
            }
        });
    }
});
