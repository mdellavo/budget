export function formatCurrency(val: string): string {
  return new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" }).format(Number(val));
}

export function amountColor(val: string): string {
  return Number(val) < 0 ? "text-red-600" : "text-green-700";
}

/**
 * Parse a decimal amount string to a number snapped to cent precision.
 * Use this instead of bare parseFloat() when the value will be used in arithmetic.
 */
export function parseAmount(val: string): number {
  return Math.round(parseFloat(val) * 100) / 100;
}

/**
 * Format a UTC datetime string in the user's local timezone.
 * The backend sends naive UTC ISO strings (no timezone suffix); appending "Z"
 * forces correct UTC interpretation before converting to local time.
 */
export function formatDateTime(iso: string): string {
  const utc = iso.endsWith("Z") || iso.includes("+") || iso.includes("-", 10) ? iso : iso + "Z";
  return new Date(utc).toLocaleString();
}

/**
 * Format a UTC datetime string as a local date only (no time component).
 */
export function formatDate(iso: string): string {
  const utc = iso.endsWith("Z") || iso.includes("+") || iso.includes("-", 10) ? iso : iso + "Z";
  return new Date(utc).toLocaleDateString();
}
