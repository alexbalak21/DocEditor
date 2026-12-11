import { describe, it, expect } from 'vitest'
import { totalsWithVat, calculate } from '../src/utils/calculators'
import { fmt, money } from '../src/utils/money'
import { displayToIso, isoToDisplay, presetRange } from '../src/utils/dates'
import { parseJsonLoose, unwrapModelJson, mergeOntoDefaults, buildModelJson } from '../src/utils/json'

describe('calculators (same fixture as backend test_totals_and_render)', () => {
  const doc = { vat_rate: 20, items: [{ unit_price: 300, qty: 2 }, { unit_price: 150, qty: 1, is_free: true }] }
  it('totals with VAT', () => {
    const t = totalsWithVat(doc)
    expect([t.subtotal, t.vatAmount, t.total, t.balance]).toEqual([600, 120, 720, 720])
  })
  it('amount paid reduces balance', () => expect(totalsWithVat({ ...doc, amount_paid: 100 }).balance).toBe(620))
  it('garbage numbers count as 0', () => expect(totalsWithVat({ items: [{ unit_price: 'x', qty: 2 }], vat_rate: '' }).total).toBe(0))
  it('none calculator and unknown name', () => {
    expect(calculate('none', doc).total).toBe(0)
    expect(calculate('???', doc).total).toBe(720)
  })
})
describe('money', () => {
  it('formats like the backend', () => {
    expect(fmt(1234567.891)).toBe('1 234 567.89')
    expect(fmt(0)).toBe('0.00')
    expect(fmt(1.005)).toBe('1.01')
    expect(money(600, '€')).toBe('€ 600.00')
  })
})
describe('dates', () => {
  it('dd/mm/yyyy <-> ISO', () => {
    expect(displayToIso('05/03/2026')).toBe('2026-03-05')
    expect(displayToIso('5.3.26')).toBe('2026-03-05')
    expect(displayToIso('31/02/2026')).toBe('')
    expect(displayToIso('')).toBe('')
    expect(isoToDisplay('2026-03-05')).toBe('05/03/2026')
  })
  it('presets', () => {
    const d = new Date(2026, 10, 15)
    expect(presetRange('month', d)).toEqual(['2026-11-01', '2026-11-30'])
    expect(presetRange('last-month', d)).toEqual(['2026-10-01', '2026-10-31'])
    expect(presetRange('quarter', d)).toEqual(['2026-10-01', '2026-12-31'])
    expect(presetRange('all', d)).toEqual(['', ''])
  })
})
describe('json helpers', () => {
  it('parses fenced / surrounded JSON from an AI chat', () => {
    expect(parseJsonLoose('Sure!\n```json\n{"a":1}\n```\nEnjoy')).toEqual({ a: 1 })
    expect(parseJsonLoose('here: {"a":2} thanks')).toEqual({ a: 2 })
    expect(() => parseJsonLoose('')).toThrow()
    expect(() => parseJsonLoose('nope')).toThrow()
  })
  it('unwraps the Model JSON', () => {
    const m = buildModelJson({ type: 'QUOTE', issuer: { name: 'X' }, bank: {} })
    const u = unwrapModelJson(m)
    expect(u.type).toBe('QUOTE'); expect(u.items).toHaveLength(2); expect(u._instructions).toBeUndefined(); expect(u.issuer._note).toBeUndefined()
  })
  it('merges only known keys and maps legacy service_date', () => {
    const base = { type: 'INVOICE', number: '', customer: { name: '', city: '' }, items: [], service_date_start: '' }
    const r = mergeOntoDefaults(base, { number: 'N1', customer: { name: 'Acme' }, junk: 1, service_date: '2025-01-01' })
    expect(r).toEqual({ type: 'INVOICE', number: 'N1', customer: { name: 'Acme', city: '' }, items: [], service_date_start: '2025-01-01' })
  })
})
