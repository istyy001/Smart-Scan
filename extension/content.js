/**
 * SetuSync Chrome Extension — Content Script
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
            fillAutoBizForm(message.data);
            sendResponse({ success: true });
        } catch (e) {
            console.error('SetuSync fill error:', e);
            sendResponse({ success: false, error: e.message });
        }
    }
    return true; // Keep message channel open for async response
});

/**
 * Fill the AutoBiz ERP Sales Memo form with entry data.
 */
function fillAutoBizForm(entry) {
    console.log('[SetuSync] Filling form with:', entry);

    // Helper: set value and trigger events
    function setField(selector, value) {
        const el = typeof selector === 'string' ? document.querySelector(selector) : selector;
        if (!el) {
            console.warn(`[SetuSync] Field not found: ${selector}`);
            return false;
        }
        
        // Set value
        el.value = value;
        
        // Trigger input events so the ERP system registers the change
        el.dispatchEvent(new Event('input', { bubbles: true }));
        el.dispatchEvent(new Event('change', { bubbles: true }));
        el.dispatchEvent(new Event('blur', { bubbles: true }));
        
        // For older systems, also try keyup
        el.dispatchEvent(new KeyboardEvent('keyup', { bubbles: true }));
        
        return true;
    }

    // Helper: find input by nearby label text
    function findFieldByLabel(labelText) {
        const labels = document.querySelectorAll('td, label, span');
        for (const label of labels) {
            if (label.textContent.trim().includes(labelText)) {
                // Look for input in same row or next sibling
                const row = label.closest('tr');
                if (row) {
                    const input = row.querySelector('input, select, textarea');
                    if (input) return input;
                }
                // Try next element sibling
                let sibling = label.nextElementSibling;
                while (sibling) {
                    const input = sibling.querySelector ? sibling.querySelector('input, select, textarea') : null;
                    if (input) return input;
                    if (sibling.tagName === 'INPUT' || sibling.tagName === 'SELECT') return sibling;
                    sibling = sibling.nextElementSibling;
                }
            }
        }
        return null;
    }

    // Try to fill fields based on the AutoBiz ERP layout

    // 1. Date
    const dateField = findFieldByLabel('Date');
    if (dateField && entry.date) {
        // Format date for the ERP (it uses "Sep 1, 2026" format)
        const d = new Date(entry.date);
        const months = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
        const formatted = `${months[d.getMonth()]} ${d.getDate()}, ${d.getFullYear()}`;
        setField(dateField, formatted);
    }

    // 2. Reference (challan number)
    const refField = findFieldByLabel('Reference');
    if (refField && entry.challan_no) {
        setField(refField, entry.challan_no);
    }

    // 3. Customer
    const customerField = findFieldByLabel('Customer');
    if (customerField && entry.customer_name) {
        setField(customerField, entry.customer_name);
    }

    // 4. Remarks
    const remarksField = findFieldByLabel('Remarks');
    if (remarksField) {
        const remark = `${entry.brick_type} - ${entry.address || ''} - Vehicle: ${entry.vehicle_no || ''}`;
        setField(remarksField, remark);
    }

    // 5. Transportation (truck fare × quantity)
    const transportField = findFieldByLabel('Transportation');
    if (transportField && entry.truck_fare) {
        const totalTransport = Math.round(entry.truck_fare * entry.quantity);
        setField(transportField, totalTransport);
    }

    // 6. Quantity
    const qtyField = findFieldByLabel('Quantity');
    if (qtyField && entry.quantity) {
        setField(qtyField, entry.quantity);
    }

    // 7. Unit Price
    const priceField = findFieldByLabel('Unit Price');
    if (priceField && entry.rate_without_fare) {
        setField(priceField, entry.rate_without_fare);
    }

    // 8. Product Code (try to fill with brick type)
    const productField = findFieldByLabel('Product Code');
    if (productField && entry.brick_type) {
        setField(productField, entry.brick_type);
    }

    // 9. Discount
    const discountField = findFieldByLabel('Discount');
    if (discountField) {
        setField(discountField, 0);
    }

    // Show a success notification on the page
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
            <strong>✅ SetuSync Filled!</strong><br>
            ${entry.customer_name} — ${entry.brick_type} × ${entry.quantity}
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

console.log('[SetuSync] Content script loaded — ready to fill AutoBiz ERP forms');
