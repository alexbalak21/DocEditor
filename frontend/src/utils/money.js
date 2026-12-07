/** "€ 1 234.50" — same format as the backend (thousands separator = space, 2 decimals, half-up). */
export function fmt(n) {
  const v = Math.round((Number(n) + Number.EPSILON) * 100) / 100
  const [i, d] = Math.abs(v).toFixed(2).split('.')
  return (v < 0 ? '-' : '') + i.replace(/\B(?=(\d{3})+(?!\d))/g, ' ') + '.' + d
}
export const money = (n, sym = '') => (sym ? `${sym} ${fmt(n)}` : fmt(n))
