/** Tolerant JSON helpers for the AI workflow (paste JSON from a chat: fences / surrounding text are fine). */
export function parseJsonLoose(text) {
  const raw = String(text ?? '').trim()
  if (!raw) throw new Error('nothing to import, the text is empty')
  const candidates = [raw]
  const fence = raw.match(/```(?:json)?\s*([\s\S]*?)```/i)
  if (fence) candidates.push(fence[1].trim())
  const a = raw.indexOf('{'), b = raw.lastIndexOf('}')
  if (a !== -1 && b > a) candidates.push(raw.slice(a, b + 1))
  let first = null
  for (const c of candidates) { try { return JSON.parse(c) } catch (e) { first ||= e } }
  throw first
}

/** Model JSON wraps values as {_note, _value}; strip that and the _instructions keys. */
export function unwrapModelJson(obj) {
  if (Array.isArray(obj)) return obj.map(unwrapModelJson)
  if (obj && typeof obj === 'object') {
    if ('_value' in obj) return unwrapModelJson(obj._value)
    const out = {}
    for (const [k, v] of Object.entries(obj)) {
      if (['_note', '_instructions', '_ai_prompt_suggestions'].includes(k)) continue
      out[k] = unwrapModelJson(v)
    }
    return out
  }
  return obj
}

/** Keep only keys the editor knows (taken from a fresh default document), merging nested objects. */
export function mergeOntoDefaults(defaults, incoming) {
  const out = JSON.parse(JSON.stringify(defaults))
  for (const k of Object.keys(out)) {
    if (!(k in incoming) || incoming[k] === null) continue
    if (out[k] && typeof out[k] === 'object' && !Array.isArray(out[k])) out[k] = { ...out[k], ...Object(incoming[k]) }
    else out[k] = incoming[k]
  }
  if (incoming.service_date && !incoming.service_date_start) out.service_date_start = incoming.service_date
  if (!Array.isArray(out.items)) out.items = []
  return out
}

const n = (note, value) => ({ _note: note, _value: value })
export function buildModelJson(d) {
  const today = new Date().toISOString().slice(0, 10)
  return {
    _instructions: [
      'This is a reference model for DocEditor. Fill the _value fields and import into the editor.',
      'Fields marked _note are for understanding only — remove them before importing.',
      "All fields are optional except 'type'. Unknown keys are ignored on import.",
      'To import: editor → Import JSON (file) or Paste JSON (text).',
    ],
    type: n('INVOICE | QUOTE | PROFORMA | CREDIT NOTE | DELIVERY NOTE', d.type || 'INVOICE'),
    number: n('Reference number. Suggested format: INV-YYYYMMDD-N.', ''),
    date: n('Document date, ISO format YYYY-MM-DD.', today),
    due_date: n('Payment due date. Leave empty if not applicable.', ''),
    service_date_start: n('First day of the service period, YYYY-MM-DD.', ''),
    service_date_end: n('Last day of the service period. Leave empty for a single-day service.', ''),
    po_number: n("Customer purchase order number. Optional.", ''),
    quote_ref: n('Related quote number.', ''),
    tracking: n('Shipment tracking number.', ''),
    currency: n('ISO code: EUR | USD | GBP | CHF or any other.', 'EUR'),
    currency_symbol: n('Symbol next to amounts.', '€'),
    issuer: { _note: 'Your company details — shown in the document header.', ...d.issuer, logo_base64: undefined },
    customer: { _note: 'The client / bill-to details.', name: '', address: '', city: '', contact: '', phone: '', vat: '' },
    items: n("Line items. is_free=true marks a complimentary item (shown as 'offert', excluded from subtotal).", [
      { name: 'HPLC-UV Analysis', description: '3 concentrations, triplicate', reference: 'S1200-03-NA', unit_price: 300, qty: 2, is_free: false },
      { name: 'Complimentary Consultation', description: 'Protocol review', reference: '', unit_price: 150, qty: 1, is_free: true },
    ]),
    vat_rate: n('VAT % on subtotal. 0 for tax-exempt / export.', 0),
    vat_mention: n('Italic line below totals, e.g. VAT exemption reason.', ''),
    show_amount_paid: n('true = show the Amount Paid row and the balance.', false),
    amount_paid: n('Amount already received.', 0),
    balance_label: n('Grand total row label.', 'TOTAL DUE'),
    notes: n('Free-text block below the VAT mention.', ''),
    terms: n('Terms & conditions.', 'PAYMENT IMMEDIATE UPON RECEIPT, by credit card or wire transfer.'),
    bank: { _note: 'Bank details.', ...d.bank },
    footer_thanks: n('Centred thank-you line in the footer.', 'Thank you for your business!'),
    footer_contact: n('Small contact line(s).', ''),
    _ai_prompt_suggestions: [
      'Fill this model for customer [NAME] with the following services: ...',
      'Change the type to QUOTE and remove the bank details section.',
      'Mark as partially paid: amount_paid = 500, show_amount_paid = true.',
    ],
  }
}
