/**
 * Field registry for the dynamic form. Section labels / open state come from each template's manifest;
 * a field (or whole section) is shown only when its `feature` flag is on in the manifest's `features`.
 * To add a field for every template, add it here; to change what a template shows, edit its manifest.json.
 */
export const SECTIONS = [
  { id: 'header', fields: [
    { path: 'type', label: 'Document type', type: 'type' },
    { path: 'number', label: 'Number', type: 'number', generate: true, half: true },
    { path: 'date', label: 'Date', type: 'date', half: true },
    { path: 'due_date', label: 'Due date', type: 'date', feature: 'show_due_date', half: true },
    { path: 'tracking', label: 'Tracking #', type: 'text', feature: 'show_tracking', half: true },
    { path: 'service_date_start', label: 'Service date — start', type: 'date', feature: 'show_service_date', half: true },
    { path: 'service_date_end', label: 'Service date — end', type: 'date', feature: 'show_service_date', half: true },
    { path: 'quote_ref', label: 'Quote ref.', type: 'text', feature: 'show_quote_ref', half: true },
    { path: 'po_number', label: 'PO number (optional)', type: 'text', feature: 'show_po', half: true },
    { path: 'currency', label: 'Currency', type: 'select', options: ['EUR', 'USD', 'GBP', 'CHF'], half: true },
    { path: 'currency_symbol', label: 'Symbol', type: 'text', maxlength: 4, half: true },
  ] },
  { id: 'customer', picker: 'customer', fields: [
    { path: 'customer.name', label: 'Company / customer name', type: 'text' },
    { path: 'customer.address', label: 'Address', type: 'text' },
    { path: 'customer.city', label: 'City / country', type: 'text' },
    { path: 'customer.contact', label: 'Contact', type: 'text', half: true },
    { path: 'customer.phone', label: 'Phone', type: 'text', half: true },
    { path: 'customer.vat', label: 'VAT number', type: 'text' },
  ] },
  { id: 'delivery', label: 'Delivery details', feature: 'show_delivery', fields: [
    { path: 'delivery_address', label: 'Delivery address (if different)', type: 'textarea', rows: 3 },
    { path: 'carrier', label: 'Carrier / shipping method', type: 'text', half: true },
    { path: 'estimated_delivery', label: 'Estimated delivery', type: 'date', half: true },
    { path: 'received_by', label: 'Received by', type: 'text' },
  ] },
  { id: 'items', picker: 'item', fields: [{ path: 'items', type: 'items' }] },
  { id: 'totals', feature: 'show_totals', fields: [
    { path: 'vat_rate', label: 'VAT rate (%)', type: 'number', min: 0, max: 100, step: 0.1, feature: 'show_vat', half: true },
    { path: 'balance_label', label: 'Balance label', type: 'text', half: true },
    { path: 'show_amount_paid', label: 'Show “Amount Paid” row', type: 'checkbox' },
    { path: 'amount_paid', label: 'Amount paid', type: 'number', min: 0, step: 0.01 },
    { path: '__totals', type: 'totals' },
  ] },
  { id: 'text', fields: [
    { path: 'vat_mention', label: 'VAT mention', type: 'textarea', rows: 2, feature: 'show_vat' },
    { path: 'notes', label: 'Notes', type: 'textarea', rows: 3 },
    { path: 'terms', label: 'Terms & conditions', type: 'textarea', rows: 4 },
    { path: 'footer_thanks', label: 'Footer — thanks', type: 'text' },
    { path: 'footer_contact', label: 'Footer — contact', type: 'textarea', rows: 2 },
  ] },
  { id: 'bank', feature: 'show_bank', fields: [
    { path: 'bank.label', label: 'Section label', type: 'text' },
    { path: 'bank.beneficiary', label: 'Beneficiary', type: 'text' },
    { path: 'bank.bank_name', label: 'Bank name', type: 'text' },
    { path: 'bank.bank_address', label: 'Bank address', type: 'text' },
    { path: 'bank.iban', label: 'IBAN', type: 'text' },
    { path: 'bank.bic', label: 'BIC / SWIFT', type: 'text' },
  ] },
  { id: 'issuer', fields: [
    { path: 'issuer.name', label: 'Company name', type: 'text' },
    { path: 'issuer.address', label: 'Address', type: 'text' },
    { path: 'issuer.city', label: 'City / country', type: 'text' },
    { path: 'issuer.email', label: 'Email', type: 'text' },
    { path: 'issuer.legal', label: 'Legal info', type: 'textarea', rows: 3 },
  ] },
]

export const getPath = (o, p) => p.split('.').reduce((a, k) => (a == null ? a : a[k]), o)
export function setPath(o, p, v) {
  const ks = p.split('.'); const last = ks.pop()
  const t = ks.reduce((a, k) => (a[k] ??= {}), o)
  t[last] = v
}
export const visible = (item, features) => !item.feature || !!features[item.feature]
