// Local-time date helpers. Dates travel as 'YYYY-MM-DD', times as 'HH:MM[:SS]'.
const pad = (n: number) => String(n).padStart(2, '0');

export const DATE_RE = /^\d{4}-\d{2}-\d{2}$/;
export const ymd = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
export const parseYmd = (s: string) => {
	const [y, m, d] = s.split('-').map(Number);
	return new Date(y, m - 1, d);
};
export const addDays = (d: Date, n: number) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);
export const startOfWeek = (d: Date) => addDays(d, -((d.getDay() + 6) % 7)); // Monday
export const fmt = (d: Date, o: Intl.DateTimeFormatOptions) => d.toLocaleDateString(undefined, o);
export const hhmm = (t: string | null) => (t ? t.slice(0, 5) : '');

/** Is `date` within [from, to]? Empty bounds are open; no range at all matches everything, including undated items. */
export const inRange = (date: string | null, from: string, to: string) =>
	(!from && !to) || (!!date && (!from || date >= from) && (!to || date <= to));
