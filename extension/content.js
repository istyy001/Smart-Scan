/**
 * SetuSync Chrome Extension - Content Script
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

// Listen for messages from the popup
chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
    if (message.action === 'FILL_FORM') {
        try {
            // Check if this frame has any AutoBiz ERP sales memo inputs
            const hasForm = document.querySelector('#txtDate, #txtReference, input[name*="Reference" i], #txtCustomer, #txtRemarks, #txtQuantity, #txtUnitPrice, #txtProductCode');
            if (hasForm) {
                fillAutoBizForm(message.data, document);
                sendResponse({ success: true, frame: 'direct' });
            } else {
                // If not in top frame, search inside any same-origin child frames
                let filled = false;
                const frames = document.querySelectorAll('iframe, frame');
                for (const frame of frames) {
                    try {
                        const frameDoc = frame.contentDocument || frame.contentWindow?.document;
                        if (frameDoc && frameDoc.querySelector('#txtDate, #txtReference, #txtCustomer, #txtRemarks')) {
                            fillAutoBizForm(message.data, frameDoc);
                            filled = true;
                            break;
                        }
                    } catch (e) {}
                }
                if (filled) {
                    sendResponse({ success: true, frame: 'child_frame' });
                } else {
                    sendResponse({ success: false, reason: 'form_not_found_in_frame' });
                }
            }
        } catch (e) {
            console.error('SetuSync fill error:', e);
            sendResponse({ success: false, error: e.message });
        }
    }
    return true; // Keep message channel open for async response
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

/**
 * Fill the AutoBiz ERP Sales Memo form with entry data.
 */
function fillAutoBizForm(entry, targetDoc = document) {
    console.log('[SetuSync] Filling form with:', entry);

    // 0. Ensure Sales radio option is selected
    const salesRadio = targetDoc.querySelector('input[type="radio"][value="Sales" i], input[type="radio"][id*="Sales" i]');
    if (salesRadio && !salesRadio.checked) {
        salesRadio.checked = true;
        salesRadio.dispatchEvent(new Event('input', { bubbles: true }));
        salesRadio.dispatchEvent(new Event('change', { bubbles: true }));
        salesRadio.dispatchEvent(new Event('click', { bubbles: true }));
    }

    // Helper: set value and trigger events
    function setField(elOrSelector, value) {
        const el = typeof elOrSelector === 'string' ? targetDoc.querySelector(elOrSelector) : elOrSelector;
        if (!el) return false;
        
        if (el.tagName === 'SELECT') {
            let matched = false;
            for (let i = 0; i < el.options.length; i++) {
                const opt = el.options[i];
                if (opt.value === String(value) || opt.text.trim().toLowerCase() === String(value).trim().toLowerCase()) {
                    el.selectedIndex = i;
                    matched = true;
                    break;
                }
            }
            if (!matched && value) {
                const valLower = String(value).trim().toLowerCase();
                for (let i = 0; i < el.options.length; i++) {
                    const opt = el.options[i];
                    if (opt.text.toLowerCase().includes(valLower) || valLower.includes(opt.text.toLowerCase())) {
                        el.selectedIndex = i;
                        matched = true;
                        break;
                    }
                }
            }
        } else {
            // Set value
            el.value = (value !== undefined && value !== null) ? value : '';
        }
        
        // Trigger standard and keyboard events
        el.dispatchEvent(new Event('input', { bubbles: true }));
        el.dispatchEvent(new Event('change', { bubbles: true }));
        el.dispatchEvent(new Event('blur', { bubbles: true }));
        el.dispatchEvent(new KeyboardEvent('keyup', { bubbles: true }));

        // Visual flash highlight
        try {
            el.classList.remove('setusync-highlight');
            void el.offsetWidth; // trigger reflow
            el.classList.add('setusync-highlight');
        } catch (e) {}
        
        return true;
    }

    // Helper: find input by CSS selectors first, then fallback to label
    function findField(selectors, labelText) {
        for (const sel of selectors) {
            try {
                const el = targetDoc.querySelector(sel);
                if (el) return el;
            } catch (e) {}
        }
        return findFieldByLabel(labelText);
    }

    // Helper: find input by nearby label text
    function findFieldByLabel(labelText) {
        const labels = targetDoc.querySelectorAll('td, label, span');
        for (const label of labels) {
            if (label.textContent.trim().toLowerCase().includes(labelText.toLowerCase())) {
                const row = label.closest('tr');
                if (row) {
                    const input = row.querySelector('input, select, textarea');
                    if (input) return input;
                }
                let sibling = label.nextElementSibling;
                while (sibling) {
                    const input = sibling.querySelector ? sibling.querySelector('input, select, textarea') : null;
                    if (input) return input;
                    if (sibling.tagName === 'INPUT' || sibling.tagName === 'SELECT' || sibling.tagName === 'TEXTAREA') return sibling;
                    sibling = sibling.nextElementSibling;
                }
            }
        }
        return null;
    }

    // 1. Date
    const dateField = findField(['#txtDate', 'input[name*="Date" i]', 'input[id*="Date" i]'], 'Date');
    if (dateField && entry.date) {
        const d = new Date(entry.date);
        const months = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
        const formatted = `${months[d.getMonth()]} ${d.getDate()}, ${d.getFullYear()}`;
        setField(dateField, formatted);
    }

    // 2. Reference (Common Reference configured in extension, or fallback to challan number)
    const refField = findField(['#txtReference', 'input[name*="Reference" i]', 'input[id*="Reference" i]', '.input-ref'], 'Reference');
    const refValue = entry.common_reference || entry.reference_no || entry.challan_no;
    if (refField && refValue) {
        setField(refField, refValue);
    }

    // 3. Customer
    const customerField = findField(['#txtCustomer', 'input[name*="Customer" i]', 'select[name*="Customer" i]', 'input[id*="Customer" i]'], 'Customer');
    if (customerField && entry.customer_name) {
        setField(customerField, entry.customer_name);
    }

    // 4. Remarks: name-place-gatepass (e.g. Samsu-magura-30762)
    const remarksField = findField(['#txtRemarks', 'textarea[name*="Remark" i]', 'textarea[id*="Remark" i]', 'textarea'], 'Remarks');
    if (remarksField) {
        const name = (entry.customer_name || '').trim();
        const place = (entry.address || '').trim();
        const gatepass = (entry.challan_no || entry.gate_pass || entry.gatepass || '').toString().trim();
        const remarksText = [name, place, gatepass].filter(Boolean).join('-');
        setField(remarksField, remarksText);
    }

    // 5. Transportation (handles both total fare e.g. 7500 and per-brick fare e.g. 2.50)
    const transportField = findField(['#txtTransportation', 'input[name*="Transport" i]', 'input[id*="Transport" i]'], 'Transportation');
    if (transportField) {
        let totalTransport = 0;
        if (entry.truck_fare) {
            const fareNum = Number(entry.truck_fare);
            totalTransport = fareNum >= 500 ? Math.round(fareNum) : Math.round(fareNum * Number(entry.quantity || 0));
        }
        setField(transportField, totalTransport);
    }

    // 5b. Transportation Payable A/C* (M -> Abdul Mannan- Truck Fare Payable, R -> Md. Rajib-Truck Fare, own -> empty)
    const transPayableField = findField([
        '#txtTransPayable',
        'input[name*="TransPayable" i]',
        'input[id*="TransPayable" i]',
        'input[name*="TransportPayable" i]',
        'input[id*="TransportPayable" i]',
        'input[name*="Trans_Payable" i]',
        'select[name*="TransPayable" i]',
        'select[id*="TransPayable" i]'
    ], 'Transportation Payable');

    const transAccount = entry.transport_payable || getTransportPayableAccount(entry.ledger_page);
    if (transPayableField) {
        if (transAccount) {
            setField(transPayableField, transAccount);
        } else {
            // "own" or blank means nothing should be in the extension filler
            setField(transPayableField, '');
        }
    }

    // 6. Loading & Un-Loading ("if it exist then it should fill otherwise none")
    const loadingField = findField(['#txtLoading', 'input[name*="Loading" i]', 'input[id*="Loading" i]'], 'Loading & Un-Loading');
    if (loadingField) {
        const loadVal = parseFloat(entry.loading_unloading);
        if (!isNaN(loadVal) && loadVal > 0) {
            setField(loadingField, loadVal);
        } else {
            setField(loadingField, '');
        }
    }

    // 7. Sales Commission
    const commissionField = findField(['#txtSalesCommission', 'input[name*="SalesCommission" i]', 'input[id*="SalesCommission" i]', 'input[id*="Commission" i]'], 'Sales Commission');
    if (commissionField) {
        setField(commissionField, entry.sales_commission !== undefined ? entry.sales_commission : 0);
    }

    // 8. Product Code (Filled FIRST before Quantity/Price so ERP product lookup doesn't reset them)
    const productField = findField(['#txtProductCode', 'input[name*="Product" i]', 'input[id*="Product" i]'], 'Product Code');
    if (productField) {
        const prodCode = entry.product_code || getProductCode(entry.brick_type);
        if (prodCode) {
            setField(productField, prodCode);
        }
    }

    // 9. Quantity
    const qtyField = findField(['#txtQuantity', 'input[name*="Quantity" i]', 'input[id*="Quantity" i]'], 'Quantity');
    if (qtyField && entry.quantity) {
        setField(qtyField, entry.quantity);
    }

    // 10. Unit Price (ensures correct gross memo unit price is filled: rate_with_fare or total_amount/quantity)
    const priceField = findField([
        '#txtUnitPrice',
        '#txtRate',
        '#txtPrice',
        '#txtUnitRate',
        'input[name*="UnitPrice" i]',
        'input[id*="UnitPrice" i]',
        'input[name*="Unit_Price" i]',
        'input[id*="Unit_Price" i]',
        'input[name*="Rate" i]',
        'input[id*="Rate" i]',
        'input[name*="Price" i]',
        'input[id*="Price" i]'
    ], 'Unit Price');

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
        setField(priceField, formattedPrice);
    }

    // 11. Discount
    const discountField = findField(['#txtDiscount', 'input[name*="Discount" i]', 'input[id*="Discount" i]'], 'Discount');
    if (discountField) {
        setField(discountField, 0);
    }

    // Reliability guard: Re-apply Unit Price & Quantity after 200ms if ERP product lookup reset them
    if (formattedPrice || entry.quantity) {
        setTimeout(() => {
            if (priceField && formattedPrice && priceField.value !== formattedPrice) {
                setField(priceField, formattedPrice);
            }
            if (qtyField && entry.quantity && String(qtyField.value) !== String(entry.quantity)) {
                setField(qtyField, entry.quantity);
            }
        }, 200);
    }

    // Show a floating notification confirming the fill
    showFillNotification(entry);
}

/**
 * Show a floating notification confirming the fill.
 */
function showFillNotification(entry) {
    // Remove any existing notification
    const existing = document.getElementById('setusync-notify');
    if (existing) existing.remove();

    const div = document.createElement('div');
    div.id = 'setusync-notify';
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

console.log('[SetuSync] Content script loaded - ready to fill AutoBiz ERP forms');

