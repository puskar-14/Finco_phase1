export function formatMoney(value, currency = '$', showDecimals = false) {
  const num = Number(value || 0);
  const abs = Math.abs(num);
  const locale = currency === '₹' ? 'en-IN' : 'en-US';
  const formatted = abs.toLocaleString(locale, {
    minimumFractionDigits: showDecimals ? 2 : 0,
    maximumFractionDigits: showDecimals ? 2 : 0,
  });
  const sign = num < 0 ? '-' : '';
  return `${sign}${currency}${formatted}`;
}

export function getInitials(text = '') {
  const words = text.trim().split(/\s+/).filter(Boolean);
  if (words.length === 0) return 'TX';
  if (words.length === 1) return words[0].slice(0, 2).toUpperCase();
  return (words[0][0] + words[1][0]).toUpperCase();
}
