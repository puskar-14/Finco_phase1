/**
 * Parse a backend ISO timestamp string safely as UTC when timezone offset is omitted.
 */
export function parseUtcDate(value) {
  if (!value) return null;
  if (value instanceof Date) return Number.isNaN(value.getTime()) ? null : value;
  const s = String(value).trim();
  if (!s) return null;
  // Treat bare ISO timestamps without Z or +-HH:MM offset as UTC
  const normalized = /^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2}(\.\d+)?)?$/.test(s)
    ? `${s.replace(' ', 'T')}Z`
    : s;
  const dt = new Date(normalized);
  return Number.isNaN(dt.getTime()) ? null : dt;
}
