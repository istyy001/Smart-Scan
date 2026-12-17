/**
 * Smart Scan Chrome Extension - Content Script
 * Runs on the AutoBiz ERP page and fills the Sales Memo form.
 * 
 * AutoBiz ERP form fields (from the screenshot):
 * - Date
 * - Reference (challan/gate pass number)
 * - Customer
 * - Remarks
 * - Transportation (truck fare × quantity)
 * - Transportation Payable A/C
 * - Loading & Un-Loading
 * - Sales Commission
 * - Sales Commission Payable A/C
 * - Sales Rep
 * - Product Code (brick type mapped to product code)
 * - Quantity
 * - Unit Price
 * - Discount
 * - Sales / Return radio
 */

// Helper: Detect if a document contains the AutoBiz ERP Sales Memo form
function hasSalesForm(doc) {
    if (!doc || !doc.body) return false;
    if (doc.querySelector('#fm\\:memoref, [id$=":memoref"], #fm\\:custname, [id$=":custname"]')) {
        return true;
    }
    const text = (doc.body.innerText || doc.body.textContent || '').toLowerCase();
    if (text.includes('sales memo') || text.includes('invoice summary') || text.includes('gross sales')) {
        return true;
    }
    if (doc.querySelector('textarea') && doc.querySelector('input[type="text"], input:not([type])')) {
        return true;
    }
    if (doc.querySelector('#txtDate, #txtReference, #txtCustomer, #txtRemarks, #txtQuantity, #txtUnitPrice, .input-ref')) {
        return true;
    }
    return false;
}

// Listen for messages from the popup
chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
    if (message.action === 'FILL_FORM') {
        try {
            console.log('[Smart Scan] Received FILL_FORM message in frame:', window.location.href);

            // 1. Check if THIS frame's document has the sales form
            if (hasSalesForm(document)) {
                console.log('[Smart Scan] Active sales form detected in frame:', window.location.href);
                const count = fillAutoBizForm(message.data, document);
                if (count > 0) {
                    console.log(`[Smart Scan] Successfully filled ${count} fields in direct document`);
                    sendResponse({ success: true, frame: 'direct', count });
                    return true;
                }
            }

            // 2. Check if any same-origin child frames have the sales form
            const frames = document.querySelectorAll('iframe, frame');
            for (const frame of frames) {
                try {
                    const frameDoc = frame.contentDocument || frame.contentWindow?.document;
                    if (frameDoc && hasSalesForm(frameDoc)) {
                        console.log('[Smart Scan] Active sales form detected in child frame:', frame.src || frame.name);
                        const count = fillAutoBizForm(message.data, frameDoc);
                        if (count > 0) {
                            console.log(`[Smart Scan] Successfully filled ${count} fields in child frame`);
                            sendResponse({ success: true, frame: 'child_frame', count });
                            return true;
                        }
                    }
                } catch (e) {}
            }

            // CRITICAL: If THIS frame does not contain the sales form,
            // DO NOT call sendResponse!
            // Another frame in this tab (e.g. mainFrame / invoice.jsp) contains the form
            // and must be allowed to respond without being blocked by this empty frame.
            console.log('[Smart Scan] No sales form in this frame, yielding:', window.location.href);
        } catch (e) {
            console.error('[Smart Scan] Fill error in frame:', e);
        }
    }
    return false;
});

/**
 * AutoBiz ERP Official Product Code Mapping:
 * - picket: 146001
 * - 1st class: 146002
 * - 2nd class: 146003
 * - bolder: 146004
 * - siptin: 146005
 * - Macadam: 146006
 * - adhla: 146007
 * - Rabish: 146008
 */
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

// Helper: Normalize text for matching (replaces non-breaking spaces and punctuation)
function normalizeLabel(text) {
    return (text || '')
        .replace(/\u00a0/g, ' ')       // replace non-breaking spaces (\u00a0)
        .replace(/[*:\r\n\t]/g, ' ')   // strip asterisks, colons, newlines
        .replace(/\s+/g, ' ')          // collapse multiple spaces
        .trim()
        .toLowerCase();
}

// Helper: Validate if an element is a visible, valid input/select/textarea
function isValidTextInput(el) {
    if (!el) return false;
    const tag = el.tagName.toUpperCase();
    if (tag === 'TEXTAREA' || tag === 'SELECT') return true;
    if (tag === 'INPUT') {
        const type = (el.type || 'text').toLowerCase();
        // Disallow hidden, radio, checkbox, buttons
        return !['hidden', 'radio', 'checkbox', 'button', 'submit', 'reset', 'image', 'file'].includes(type);
    }
    return false;
}

/**
 * Finds a visible text/select/textarea input associated with a nearby label text.
 * CRITICAL: Never grabs row.querySelector('input') because multi-column tables
 * in ERP cross-contaminate fields in the same row!
 */
function findFieldByLabel(targetLabel, targetDoc = document) {
    const cleanTarget = normalizeLabel(targetLabel);
    if (!cleanTarget) return null;

    // Search candidate label elements
    const candidates = targetDoc.querySelectorAll('td, th, label, span, div, b, strong, font, p');
    
    let bestMatch = null;
    let bestScore = -1;

    for (const el of candidates) {
        // Skip large layout container elements
        if (el.children.length > 5) continue;
        const rawText = el.textContent || '';
        if (rawText.length > 90) continue;

        const normText = normalizeLabel(rawText);
        if (!normText || !normText.includes(cleanTarget)) continue;

        // Specific exclusions to prevent cross-matching
        if (cleanTarget === 'transportation' && normText.includes('payable')) continue;
        if (cleanTarget === 'sales commission' && normText.includes('payable')) continue;

        let score = 0;
        if (normText === cleanTarget) {
            score = 100;
        } else if (normText.startsWith(cleanTarget)) {
            score = 80;
        } else {
            score = 50 - (normText.length - cleanTarget.length);
        }

        if (score > bestScore) {
            bestScore = score;
            bestMatch = el;
        }
    }

    if (!bestMatch) return null;

    // 1. Standard <label for="id">
    if (bestMatch.tagName === 'LABEL' && bestMatch.htmlFor) {
        const byId = targetDoc.getElementById(bestMatch.htmlFor);
        if (isValidTextInput(byId)) return byId;
    }

    // 2. Look inside the same cell / form group
    const cell = bestMatch.closest('td, th, .form-row, .form-group, .input-group') || bestMatch.parentElement;
    if (cell) {
        // Check within same cell (excluding the label element itself)
        const inSameCell = cell.querySelectorAll('input, select, textarea');
        for (const inp of inSameCell) {
            if (inp !== bestMatch && isValidTextInput(inp)) {
                return inp;
            }
        }

        // Check next sibling cells in same row (up to 3 cells ahead)
        let nextCell = cell.nextElementSibling;
        let cellsChecked = 0;
        while (nextCell && cellsChecked < 3) {
            const inNextCell = nextCell.querySelectorAll('input, select, textarea');
            for (const inp of inNextCell) {
                if (isValidTextInput(inp)) {
                    return inp;
                }
            }
            cellsChecked++;
            nextCell = nextCell.nextElementSibling;
        }
    }

    // 3. Look at DOM siblings immediately following the label
    let sib = bestMatch.nextElementSibling;
    let sibsChecked = 0;
    while (sib && sibsChecked < 5) {
        if (isValidTextInput(sib)) return sib;
        const inSib = sib.querySelectorAll ? sib.querySelectorAll('input, select, textarea') : [];
        for (const inp of inSib) {
            if (isValidTextInput(inp)) return inp;
        }
        sibsChecked++;
        sib = sib.nextElementSibling;
    }

    return null;
}

// Helper: set value and trigger events
function setField(elOrSelector, value, targetDoc = document) {
    const el = typeof elOrSelector === 'string' ? targetDoc.querySelector(elOrSelector) : elOrSelector;
    if (!el) return false;

    const valStr = (value !== undefined && value !== null) ? String(value) : '';

    if (el.tagName === 'SELECT') {
        let matched = false;
        const targetClean = valStr.trim().toLowerCase();
        for (let i = 0; i < el.options.length; i++) {
            const opt = el.options[i];
            if (opt.value.trim().toLowerCase() === targetClean || opt.text.trim().toLowerCase() === targetClean) {
                el.selectedIndex = i;
                matched = true;
                break;
            }
        }
        if (!matched && valStr) {
            for (let i = 0; i < el.options.length; i++) {
                const opt = el.options[i];
                if (opt.text.toLowerCase().includes(targetClean) || targetClean.includes(opt.text.toLowerCase())) {
                    el.selectedIndex = i;
                    matched = true;
                    break;
                }
            }
        }
    } else {
        // Use native prototype setter for maximum reactivity/framework compatibility
        try {
            const proto = el.tagName === 'TEXTAREA' ? window.HTMLTextAreaElement.prototype : window.HTMLInputElement.prototype;
            const nativeSetter = Object.getOwnPropertyDescriptor(proto, 'value')?.set;
            if (nativeSetter) {
                nativeSetter.call(el, valStr);
            } else {
                el.value = valStr;
            }
        } catch (e) {
            el.value = valStr;
        }
    }

    // Trigger standard input/change events so AutoBiz ERP calculates totals and triggers validators
    el.dispatchEvent(new Event('focus', { bubbles: true }));
    el.dispatchEvent(new Event('input', { bubbles: true }));
    el.dispatchEvent(new Event('change', { bubbles: true }));
    el.dispatchEvent(new KeyboardEvent('keyup', { bubbles: true }));
    el.dispatchEvent(new Event('blur', { bubbles: true }));

    // Legacy DOM 0 event handler support for RichFaces/JSF
    try {
        if (typeof el.onchange === 'function') el.onchange();
    } catch (e) {}
    try {
        if (typeof el.onblur === 'function') el.onblur();
    } catch (e) {}

    // Visual flash highlight
    try {
        el.classList.remove('smart-scanner-highlight');
        void el.offsetWidth;
        el.classList.add('smart-scanner-highlight');
    } catch (e) {}

    return true;
}

/**
 * Fill the AutoBiz ERP Sales Memo form with entry data.
 * Returns the count of successfully filled fields.
 */
function fillAutoBizForm(entry, targetDoc = document) {
    console.log('[Smart Scan] Starting AutoBiz ERP form autofill with entry:', entry);
    let filledCount = 0;

    // 0. Ensure Sales radio option is selected (AutoBiz ERP uses value="S")
    const salesRadio = targetDoc.querySelector('input[type="radio"][value="S"], input[type="radio"][value="Sales" i], input[id*="transacti" i][value="S"]');
    if (salesRadio && !salesRadio.checked) {
        salesRadio.checked = true;
        salesRadio.dispatchEvent(new Event('input', { bubbles: true }));
        salesRadio.dispatchEvent(new Event('change', { bubbles: true }));
        salesRadio.dispatchEvent(new Event('click', { bubbles: true }));
        console.log('[Smart Scan] Checked Sales radio');
        filledCount++;
    }

    // Helper: find input by CSS selectors first, then fallback to label
    function findTarget(selectors, labelText) {
        for (const sel of selectors) {
            try {
                const el = targetDoc.querySelector(sel);
                if (isValidTextInput(el)) return el;
            } catch (e) {}
        }
        return findFieldByLabel(labelText, targetDoc);
    }

    // 2. Reference (AutoBiz ERP exact JSF ID: fm:memoref)
    // Left blank per business requirement
    const refField = findTarget([
        '#fm\\:memoref',
        '[id$=":memoref"]',
        '[name$=":memoref"]',
        '#txtReference',
        '.input-ref'
    ], 'Reference');
    if (refField) {
        setField(refField, '', targetDoc);
        console.log('[Smart Scan] Reference left blank per requirement');
    }

    // 1. Date (Row 1 in AutoBiz ERP: Sep 16, 2026, text input above Reference)
    const dateField = findTarget([
        '#txtDate',
        'input[name*="Date" i]',
        'input[id*="Date" i]'
    ], 'Date') || (refField ? refField.closest('tr')?.previousElementSibling?.querySelector('input[type="text"], input:not([type])') : null);
    if (dateField && entry.date) {
        let formatted = '';
        const parts = String(entry.date).split('T')[0].split('-');
        const months = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
        if (parts.length === 3) {
            const y = parseInt(parts[0], 10);
            const m = parseInt(parts[1], 10) - 1;
            const d = parseInt(parts[2], 10);
            formatted = `${months[m]} ${d}, ${y}`;
        } else {
            const dt = new Date(entry.date);
            formatted = `${months[dt.getMonth()]} ${dt.getDate()}, ${dt.getFullYear()}`;
        }
        if (formatted && setField(dateField, formatted, targetDoc)) filledCount++;
        console.log('[Smart Scan] Filled Date:', formatted, dateField);
    }

    // 3. Customer (AutoBiz ERP exact JSF ID: fm:custname)
    const customerField = findTarget([
        '#fm\\:custname',
        '[id$=":custname"]',
        '[name$=":custname"]',
        '#txtCustomer'
    ], 'Customer');
    const isCash = (entry.payment_type || '').toUpperCase() === 'CASH' ||
                   (entry.customer_name || '').toLowerCase().includes('cash sale');
    const customerNameToFill = isCash ? 'Cash Sale (Factory)' : (entry.customer_name || '');
    if (customerField && customerNameToFill) {
        if (setField(customerField, customerNameToFill, targetDoc)) filledCount++;
        console.log('[Smart Scan] Filled Customer:', customerNameToFill, customerField);
    } else {
        console.warn('[Smart Scan] Customer field or name not found. Field:', customerField, 'Name:', customerNameToFill);
    }

    // 4. Remarks (AutoBiz ERP exact JSF ID: fm:memonote)
    const remarksField = findTarget([
        '#fm\\:memonote',
        '[id$=":memonote"]',
        '[name$=":memonote"]',
        'textarea[name*="memonote" i]',
        '#txtRemarks',
        'textarea'
    ], 'Remarks');
    if (remarksField) {
        let remarksText = '';
        if (entry.remarks && String(entry.remarks).trim()) {
            remarksText = String(entry.remarks).trim();
        } else {
            const name = (entry.customer_name || '').trim();
            const place = (entry.address || '').trim();
            const gatepass = (entry.challan_no || entry.gate_pass || entry.gatepass || '').toString().trim();
            remarksText = [name, place, gatepass].filter(Boolean).join('-');
        }
        if (setField(remarksField, remarksText, targetDoc)) filledCount++;
        console.log('[Smart Scan] Filled Remarks:', remarksText, remarksField);
    }

    // 5b. Transportation Payable A/C* (AutoBiz ERP exact JSF ID: fm:transport_cost_ac)
    const transPayableField = findTarget([
        '#fm\\:transport_cost_ac',
        '[id$=":transport_cost_ac"]',
        '[name$=":transport_cost_ac"]',
        '#txtTransPayable'
    ], 'Transportation Payable');

    const transAccount = entry.transport_payable || getTransportPayableAccount(entry.ledger_page);
    if (transPayableField) {
        if (transAccount) {
            if (setField(transPayableField, transAccount, targetDoc)) filledCount++;
            console.log('[Smart Scan] Filled Transportation Payable A/C:', transAccount, transPayableField);
        } else {
            setField(transPayableField, '', targetDoc);
            console.log('[Smart Scan] Cleared Transportation Payable A/C (Own vehicle/empty)', transPayableField);
        }
    } else {
        console.warn('[Smart Scan] Transportation Payable field not found');
    }

    // 5. Transportation (fare amount) - In AutoBiz ERP: row directly preceding fm:transport_cost_ac
    let transportField = null;
    if (transPayableField) {
        const payRow = transPayableField.closest('tr');
        if (payRow && payRow.previousElementSibling) {
            transportField = payRow.previousElementSibling.querySelector('input[type="text"], input:not([type])');
        }
    }
    if (!transportField || transportField === transPayableField) {
        transportField = targetDoc.querySelector('#txtTransportation') || findFieldByLabel('Transportation', targetDoc);
    }
    if (transportField) {
        let totalTransport = 0;
        if (entry.truck_fare) {
            const fareNum = Number(entry.truck_fare);
            totalTransport = fareNum >= 500 ? Math.round(fareNum) : Math.round(fareNum * Number(entry.quantity || 0));
        }
        if (setField(transportField, totalTransport, targetDoc)) filledCount++;
        console.log('[Smart Scan] Filled Transportation:', totalTransport, transportField);
    }

    // 6. Loading & Un-Loading - In AutoBiz ERP: row directly following fm:transport_cost_ac
    let loadingField = null;
    if (transPayableField) {
        const payRow = transPayableField.closest('tr');
        if (payRow && payRow.nextElementSibling) {
            loadingField = payRow.nextElementSibling.querySelector('input[type="text"], input:not([type])');
        }
    }
    if (!loadingField) {
        loadingField = targetDoc.querySelector('#txtLoading') || findFieldByLabel('Loading', targetDoc);
    }
    if (loadingField) {
        const loadVal = parseFloat(entry.loading_unloading);
        if (!isNaN(loadVal) && loadVal > 0) {
            if (setField(loadingField, loadVal, targetDoc)) filledCount++;
            console.log('[Smart Scan] Filled Loading & Un-Loading:', loadVal, loadingField);
        } else {
            setField(loadingField, '', targetDoc);
        }
    }

    // 7b. Sales Commission Payable A/C* (AutoBiz ERP exact JSF ID: fm:reserve_commission_ac)
    const commPayableField = findTarget([
        '#fm\\:reserve_commission_ac',
        '[id$=":reserve_commission_ac"]',
        '[name$=":reserve_commission_ac"]',
        '#txtCommPayable'
    ], 'Sales Commission Payable');
    if (commPayableField && entry.sales_commission_payable) {
        if (setField(commPayableField, entry.sales_commission_payable, targetDoc)) filledCount++;
        console.log('[Smart Scan] Filled Sales Commission Payable A/C:', entry.sales_commission_payable, commPayableField);
    }

    // 7. Sales Commission - In AutoBiz ERP: row directly preceding fm:reserve_commission_ac
    let commissionField = null;
    if (commPayableField) {
        const commRow = commPayableField.closest('tr');
        if (commRow && commRow.previousElementSibling) {
            commissionField = commRow.previousElementSibling.querySelector('input[type="text"], input:not([type])');
        }
    }
    if (!commissionField || commissionField === commPayableField) {
        commissionField = targetDoc.querySelector('#txtSalesCommission') || findFieldByLabel('Sales Commission', targetDoc);
    }
    if (commissionField) {
        if (setField(commissionField, entry.sales_commission !== undefined ? entry.sales_commission : 0, targetDoc)) filledCount++;
        console.log('[Smart Scan] Filled Sales Commission:', entry.sales_commission, commissionField);
    }

    // 8. Product Code (AutoBiz ERP exact JSF ID: fm:productname)
    const productField = findTarget([
        '#fm\\:productname',
        '[id$=":productname"]',
        '[name$=":productname"]',
        'input[id*="productname" i]',
        'input[name*="productname" i]',
        '#txtProductCode'
    ], 'Product Code');
    const prodCode = entry.product_code || getProductCode(entry.brick_type);
    if (productField && prodCode) {
        if (setField(productField, prodCode, targetDoc)) filledCount++;
        console.log('[Smart Scan] Filled Product Code:', prodCode, productField);
    } else {
        console.warn('[Smart Scan] Product Code field or code not found. Field:', productField, 'Code:', prodCode);
    }

    // 9. Quantity (AutoBiz ERP exact JSF ID: fm:quantity)
    const qtyField = findTarget([
        '#fm\\:quantity',
        '[id$=":quantity"]',
        '[name$=":quantity"]',
        'input[id*="quantity" i]',
        '#txtQuantity'
    ], 'Quantity');
    if (qtyField && entry.quantity) {
        if (setField(qtyField, entry.quantity, targetDoc)) filledCount++;
        console.log('[Smart Scan] Filled Quantity:', entry.quantity, qtyField);
    }

    // 10. Unit Price (In AutoBiz ERP: text input immediately preceding Free? checkbox or label Unit Price)
    let priceField = null;
    const freeBox = targetDoc.querySelector('input[type="checkbox"]');
    if (freeBox) {
        const row = freeBox.closest('tr');
        if (row) {
            const inputs = Array.from(row.querySelectorAll('input[type="text"], input:not([type])'));
            if (inputs.length > 0) priceField = inputs[0];
        }
        if (!priceField) {
            const cell = freeBox.closest('td');
            if (cell && cell.previousElementSibling) {
                priceField = cell.previousElementSibling.querySelector('input[type="text"], input:not([type])');
            }
        }
    }
    if (!priceField) {
        priceField = findTarget([
            '#txtUnitPrice',
            '#txtUnitRate',
            '#txtRate',
            '#txtPrice'
        ], 'Unit Price');
    }

    let unitPrice = 0;
    if (entry.unit_price && Number(entry.unit_price) > 0) {
        unitPrice = Number(entry.unit_price);
    } else if (entry.rate_with_fare && Number(entry.rate_with_fare) > 0) {
        unitPrice = Number(entry.rate_with_fare);
    } else if (entry.total_amount && entry.quantity && Number(entry.quantity) > 0) {
        unitPrice = Math.round((Number(entry.total_amount) / Number(entry.quantity)) * 100) / 100;
    } else if (entry.rate_without_fare && Number(entry.rate_without_fare) > 0) {
        unitPrice = Number(entry.rate_without_fare);
    }

    let formattedPrice = '';
    if (priceField && unitPrice > 0) {
        formattedPrice = (unitPrice % 1 === 0) ? unitPrice.toString() : unitPrice.toFixed(2);
        if (setField(priceField, formattedPrice, targetDoc)) filledCount++;
        console.log('[Smart Scan] Filled Unit Price:', formattedPrice, priceField);
    } else {
        console.warn('[Smart Scan] Unit Price field or price not found. Field:', priceField, 'Price:', unitPrice);
    }

    // 11. Discount (Text input in row after Free? checkbox or label Discount)
    let discountField = null;
    if (freeBox) {
        const row = freeBox.closest('tr');
        const nextRow = row ? row.nextElementSibling : null;
        if (nextRow) {
            discountField = nextRow.querySelector('input[type="text"], input:not([type])');
        }
    }
    if (!discountField) {
        discountField = findTarget(['#txtDiscount'], 'Discount');
    }
    if (discountField) {
        if (setField(discountField, 0, targetDoc)) filledCount++;
    }

    // Re-apply guard: If ERP product code lookup or dynamic table reload resets Quantity or Unit Price, re-apply after 150ms and 500ms
    const reapply = () => {
        if (priceField && formattedPrice && priceField.value !== formattedPrice) {
            setField(priceField, formattedPrice, targetDoc);
            console.log('[Smart Scan] Re-applied Unit Price guard:', formattedPrice);
        }
        if (qtyField && entry.quantity && String(qtyField.value) !== String(entry.quantity)) {
            setField(qtyField, entry.quantity, targetDoc);
            console.log('[Smart Scan] Re-applied Quantity guard:', entry.quantity);
        }
    };
    setTimeout(reapply, 150);
    setTimeout(reapply, 500);

    // Show floating confirmation notification
    if (filledCount > 0) {
        showFillNotification(entry);
    }

    return filledCount;
}

/**
 * Show a floating notification confirming the fill.
 */
function showFillNotification(entry) {
    // Remove any existing notification
    const existing = document.getElementById('smart-scanner-notify');
    if (existing) existing.remove();

    const div = document.createElement('div');
    div.id = 'smart-scanner-notify';
    div.innerHTML = `
        <div style="
            position: fixed;
            bottom: 20px;
            right: 20px;
            background: #059669;
            color: white;
            padding: 12px 20px;
            border-radius: 8px;
            box-shadow: 0 4px 12px rgba(0,0,0,0.15);
            z-index: 99999;
            font-family: 'Segoe UI', sans-serif;
            font-size: 13px;
            animation: ssSlideUp 0.3s ease;
            max-width: 320px;
        ">
            <div style="display:flex;align-items:center;gap:6px;margin-bottom:4px;font-weight:600;">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" style="width:16px;height:16px;"><polyline points="20 6 9 17 4 12"></polyline></svg>
                <span>Form Autofilled</span>
            </div>
            <div style="font-size: 12px; opacity: 0.95;">
                ${entry.customer_name} &bull; ${entry.brick_type} &times; ${entry.quantity}
            </div>
        </div>
    `;
    document.body.appendChild(div);

    setTimeout(() => div.remove(), 4000);
}

// Add animation keyframe
const style = document.createElement('style');
style.textContent = `
    @keyframes ssSlideUp {
        from { transform: translateY(20px); opacity: 0; }
        to { transform: translateY(0); opacity: 1; }
    }
`;
document.head.appendChild(style);

console.log('[Smart Scan] Content script loaded - ready to fill AutoBiz ERP forms');

