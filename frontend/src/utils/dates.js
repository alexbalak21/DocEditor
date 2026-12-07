/** ISO (yyyy-mm-dd) <-> display (dd/mm/yyyy). Everything stored/sent is ISO. */
export function isoToDisplay(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || '')
  return m ? `${m[3]}/${m[2]}/${m[1]}` : ''
}
/** Accepts dd/mm/yyyy (also d/m/yy, with . or -). Returns ISO or '' when invalid/empty. */
export function displayToIso(txt) {
  const m = /^\s*(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2}|\d{4})\s*$/.exec(txt || '')
  if (!m) return ''
  let [, d, mo, y] = m
  if (y.length === 2) y = '20' + y
  const dt = new Date(Date.UTC(+y, +mo - 1, +d))
  if (dt.getUTCFullYear() !== +y || dt.getUTCMonth() !== +mo - 1 || dt.getUTCDate() !== +d) return ''
  return `${y}-${String(mo).padStart(2, '0')}-${String(d).padStart(2, '0')}`
}
export const toIso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
export function presetRange(name, today = new Date()) {
  const y = today.getFullYear(), m = today.getMonth()
  switch (name) {
    case 'today': return [toIso(today), toIso(today)]
    case 'month': return [toIso(new Date(y, m, 1)), toIso(new Date(y, m + 1, 0))]
    case 'last-month': return [toIso(new Date(y, m - 1, 1)), toIso(new Date(y, m, 0))]
    case 'quarter': { const q = Math.floor(m / 3) * 3; return [toIso(new Date(y, q, 1)), toIso(new Date(y, q + 3, 0))] }
    case 'year': return [`${y}-01-01`, `${y}-12-31`]
    default: return ['', '']
  }
}
