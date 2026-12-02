const mxn = new Intl.NumberFormat('es-MX', { style: 'currency', currency: 'MXN' })
export const money = (cents: number) => mxn.format(cents / 100)

/** Parse "1,234.50" into cents without floating point. Returns null when invalid. */
export function parseCents(text: string): number | null {
  const match = /^(\d{1,7})(?:\.(\d{1,2}))?$/.exec(text.trim().replace(/,(?=\d{3}(\D|$))/g, ''))
  if (!match) return null
  const cents = Number(match[1]) * 100 + Number((match[2] ?? '').padEnd(2, '0'))
  return cents > 0 && cents <= 100_000_000 ? cents : null
}

export const statusLabel: Record<string, string> = {
  pending: 'Por cobrar', partial: 'Pago parcial', paid: 'Pagada', overpaid: 'Pagada de más', canceled: 'Cancelada',
}
