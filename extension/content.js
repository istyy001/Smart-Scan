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
    function setField(elOrSelector, value) {
        const el = typeof elOrSelector === 'string' ? document.querySelector(elOrSelector) : elOrSelector;
        if (!el) return false;
        
        // Set value
        el.value = value;
        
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
                const el = document.querySelector(sel);
                if (el) return el;
            } catch (e) {}
        }
        return findFieldByLabel(labelText);
    }

    // Helper: find input by nearby label text
    function findFieldByLabel(labelText) {
        const labels = document.querySelectorAll('td, label, span');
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

    // 2. Reference (challan number)
    const refField = findField(['#txtReference', 'input[name*="Reference" i]', 'input[id*="Reference" i]', '.input-ref'], 'Reference');
    if (refField && entry.challan_no) {
        setField(refField, entry.challan_no);
    }

    // 3. Customer
    const customerField = findField(['#txtCustomer', 'input[name*="Customer" i]', 'select[name*="Customer" i]', 'input[id*="Customer" i]'], 'Customer');
    if (customerField && entry.customer_name) {
        setField(customerField, entry.customer_name);
    }

    // 4. Remarks
    const remarksField = findField(['#txtRemarks', 'textarea[name*="Remark" i]', 'textarea[id*="Remark" i]', 'textarea'], 'Remarks');
    if (remarksField) {
        const parts = [entry.brick_type];
        if (entry.address) parts.push(entry.address);
        if (entry.vehicle_no) parts.push(`Vehicle: ${entry.vehicle_no}`);
        if (entry.remarks) parts.push(`Note: ${entry.remarks}`);
        setField(remarksField, parts.join(' - '));
    }

    // 5. Transportation
    const transportField = findField(['#txtTransportation', 'input[name*="Transport" i]', 'input[id*="Transport" i]'], 'Transportation');
    if (transportField) {
        const totalTransport = entry.truck_fare ? Math.round(entry.truck_fare * entry.quantity) : 0;
        setField(transportField, totalTransport);
    }

    // 6. Loading & Un-Loading
    const loadingField = findField(['#txtLoading', 'input[name*="Loading" i]', 'input[id*="Loading" i]'], 'Loading & Un-Loading');
    if (loadingField) {
        setField(loadingField, entry.loading_unloading !== undefined ? entry.loading_unloading : 0);
    }

    // 7. Sales Commission
    const commissionField = findField(['#txtSalesCommission', 'input[name*="SalesCommission" i]', 'input[id*="SalesCommission" i]', 'input[id*="Commission" i]'], 'Sales Commission');
    if (commissionField) {
        setField(commissionField, entry.sales_commission !== undefined ? entry.sales_commission : 0);
    }

    // 8. Quantity
    const qtyField = findField(['#txtQuantity', 'input[name*="Quantity" i]', 'input[id*="Quantity" i]'], 'Quantity');
    if (qtyField && entry.quantity) {
        setField(qtyField, entry.quantity);
    }

    // 7. Unit Price
    const priceField = findField(['#txtUnitPrice', 'input[name*="UnitPrice" i]', 'input[name*="Price" i]', 'input[id*="UnitPrice" i]'], 'Unit Price');
    if (priceField && entry.rate_without_fare) {
        setField(priceField, entry.rate_without_fare);
    }

    // 8. Product Code
    const productField = findField(['#txtProductCode', 'input[name*="Product" i]', 'input[id*="Product" i]'], 'Product Code');
    if (productField && entry.brick_type) {
        setField(productField, entry.brick_type);
    }

    // 9. Discount
    const discountField = findField(['#txtDiscount', 'input[name*="Discount" i]', 'input[id*="Discount" i]'], 'Discount');
    if (discountField) {
        setField(discountField, 0);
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

