/** "AED 310,000 and 9 days", or whichever of the two is recorded. Empty when neither is. */
export function changeFigures(money: (value: number) => string, amount: number | null, days: number | null) {
  const parts = amount === null ? [] : [money(amount)];
  if (days !== null) parts.push(days === 0 ? "no extra time" : days === 1 ? "1 day" : `${days} days`);
  return parts.join(" and ");
}
