export function marketMoveTone(value: string): 'positive' | 'negative' | '' {
  const label = value.trim();
  if (label.includes('▲')) return 'positive';
  if (label.includes('▼')) return 'negative';
  const number = Number.parseFloat(label.replace(/,/g, '').replace(/^−/, '-'));
  return number > 0 ? 'positive' : number < 0 ? 'negative' : '';
}
