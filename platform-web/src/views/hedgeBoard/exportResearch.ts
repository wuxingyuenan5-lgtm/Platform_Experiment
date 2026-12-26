export type ExportField = string | number | null | undefined;
export function researchCsv(rows: ExportField[][]) {
  const cell = (value: ExportField) => {
    const raw = String(value ?? '');
    const protect =
      typeof value === 'string' && /^\s*[=+@-]/.test(raw) && !/^[+-]?\d+(?:\.\d+)?%?$/.test(raw);
    return '"' + (protect ? "'" : '') + raw.replace(/"/g, '""') + '"';
  };
  return '\uFEFF' + rows.map((row) => row.map(cell).join(',')).join('\r\n');
}
export function exportResearch(name: string, rows: ExportField[][]) {
  const url = URL.createObjectURL(
    new Blob([researchCsv(rows)], { type: 'text/csv;charset=utf-8' }),
  );
  const link = document.createElement('a');
  link.href = url;
  link.download = name + '.csv';
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
