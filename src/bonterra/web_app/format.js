// Pure functions, tested with Node in tests/web/format.test.js.

const dollars = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });
export const money = (cents) => dollars.format(cents / 100);

/** "$1,200.50" to 120050. Works on the digits, never on a float. Null if it is not a positive dollar amount. */
export function toCents(text) {
  const match = /^\$?\s*(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d{1,2}))?$/.exec(text.trim());
  if (!match) return null;
  const cents = Number(match[1].replaceAll(",", "") + (match[2] ?? "").padEnd(2, "0"));
  return cents > 0 && Number.isSafeInteger(cents) ? cents : null;
}

/** SQLite stores UTC as "2026-12-20 03:47:03". */
export const toDate = (utc) => new Date(`${utc.replace(" ", "T")}Z`);
export const when = (utc) => toDate(utc).toLocaleString("en-US", { dateStyle: "medium", timeStyle: "short" });

/** A spreadsheet file. A leading = + - @ is neutralised, because spreadsheets would run it as a formula. */
export function toCsv(rows) {
  const cell = (value) => {
    const text = String(value ?? "");
    const safe = /^[=+\-@\t\r]/.test(text) ? `'${text}` : text;
    return /[",\r\n]/.test(safe) ? `"${safe.replaceAll('"', '""')}"` : safe;
  };
  return rows.map((row) => row.map(cell).join(",")).join("\r\n");
}
