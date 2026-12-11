/** Port of backend app/services/rendering.py calculators. Keep them in sync (same fixtures in tests). */
const num = (v) => { const n = parseFloat(v); return Number.isFinite(n) ? n : 0 }

export function totalsWithVat(doc) {
  const subtotal = (doc.items || []).reduce((s, i) => (i.is_free ? s : s + num(i.unit_price) * num(i.qty)), 0)
  const vatRate = num(doc.vat_rate)
  const vatAmount = (subtotal * vatRate) / 100
  const total = subtotal + vatAmount
  const amountPaid = num(doc.amount_paid)
  return { subtotal, vatRate, vatAmount, total, amountPaid, balance: total - amountPaid }
}
export const none = () => ({ subtotal: 0, vatRate: 0, vatAmount: 0, total: 0, amountPaid: 0, balance: 0 })
export const CALCULATORS = { totals_with_vat: totalsWithVat, none }
export const calculate = (name, doc) => (CALCULATORS[name] || totalsWithVat)(doc)
