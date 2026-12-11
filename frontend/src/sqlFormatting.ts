type SqlCell =
  | { text: string; numeric: boolean; title?: undefined }
  | { text: string; numeric: false; title: string }

const currency = new Intl.NumberFormat('vi-VN', { style: 'currency', currency: 'VND' })
const monetaryKeys = /amount|price|total|revenue|budget|spent|estimated_value/
const countKeys = /(?:^|_)(?:count|counts|qty|quantity|quantities|items|orders|customers|products|tickets|leads|rows|units|months|score)(?:_|$)/
const numberText = /^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?$/i
const isoText = /^(\d{4})-(\d{2})-(\d{2})(?:[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?)?$/

export function formatSqlCell(columnName: string, value: unknown): SqlCell {
  if (value == null) return { text: '—', numeric: false }
  if (typeof value === 'string') {
    const iso = isoText.exec(value)
    if (iso) {
      const [, year, month, day] = iso
      const calendarDate = new Date(`${year}-${month}-${day}T00:00:00Z`)
      if (Number.isFinite(Date.parse(value)) && calendarDate.toISOString().slice(0, 10) === value.slice(0, 10)) {
        return { text: `${day}/${month}/${year}`, numeric: false, title: value }
      }
    }
  }
  const numericValue = typeof value === 'number' ? value
    : typeof value === 'string' && numberText.test(value.trim()) ? Number(value) : NaN
  const key = columnName.replace(/([a-z0-9])([A-Z])/g, '$1_$2').toLowerCase().replace(/[^a-z0-9]+/g, '_')
  const numeric = Number.isFinite(numericValue)
  // A monetary qualifier takes precedence in aliases such as total_orders_amount.
  const explicitMoney = !/(?:^|_)counts?(?:_|$)/.test(key) && /amount|price|revenue|budget|spent|estimated_value/.test(key)
  if (numeric && monetaryKeys.test(key) && (explicitMoney || !countKeys.test(key))) {
    return { text: currency.format(numericValue), numeric: true }
  }
  return { text: String(value), numeric }
}
