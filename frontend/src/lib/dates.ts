// Date helpers. Internally dates are 'YYYY-MM-DD' (what <input type="date"> and the API use);
// everything shown to the user is DD/MM/YYYY, and times are 24-hour HH:MM in the browser's timezone.
import type { CalendarEvent } from '#lib/api.js';

const pad = (n: number) => String(n).padStart(2, '0');

export const DATE_RE = /^\d{4}-\d{2}-\d{2}$/;
export const ymd = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
export const parseYmd = (s: string) => {
	const [y, m, d] = s.split('-').map(Number);
	return new Date(y, m - 1, d);
};
export const addDays = (d: Date, n: number) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);
export const startOfWeek = (d: Date) => addDays(d, -((d.getDay() + 6) % 7)); // Monday
/** Locale text for non-date parts only (weekday / month names). Dates themselves use dmy/fmtDate. */
export const fmt = (d: Date, o: Intl.DateTimeFormatOptions) => d.toLocaleDateString(undefined, o);

/** 'YYYY-MM-DD' -> 'DD/MM/YYYY'. */
export const dmy = (s: string) => `${s.slice(8, 10)}/${s.slice(5, 7)}/${s.slice(0, 4)}`;
/** Date -> 'DD/MM/YYYY'. */
export const fmtDate = (d: Date) => dmy(ymd(d));
/** 'DD/MM/YYYY' (D/M/YYYY also accepted) -> 'YYYY-MM-DD', or null if it isn't a real date (e.g. 31/02/2026). */
export function parseDmy(s: string): string | null {
	const m = /^\s*(\d{1,2})\/(\d{1,2})\/(\d{4})\s*$/.exec(s);
	if (!m) return null;
	const [d, mo, y] = [Number(m[1]), Number(m[2]), Number(m[3])];
	const date = new Date(y, mo - 1, d);
	return date.getFullYear() === y && date.getMonth() === mo - 1 && date.getDate() === d ? ymd(date) : null;
}

/** Is `date` within [from, to]? Empty bounds are open; no range at all matches everything, including undated items. */
export const inRange = (date: string | null, from: string, to: string) =>
	(!from && !to) || (!!date && (!from || date >= from) && (!to || date <= to));

/** The browser's IANA timezone, e.g. "Europe/Brussels". */
export const userTimezone = () => Intl.DateTimeFormat().resolvedOptions().timeZone;
/** Short timezone name for display, e.g. "CET" or "GMT+7". */
export const tzLabel = (at = new Date()) =>
	new Intl.DateTimeFormat('en-GB', { timeZoneName: 'short' }).formatToParts(at).find((p) => p.type === 'timeZoneName')
		?.value ?? userTimezone();

// Events: the API speaks UTC instants; the UI works with the viewer's local date + 24h time.
export type LocalEvent = CalendarEvent & { date: string; time: string | null };

export function toLocal(ev: CalendarEvent): LocalEvent {
	if (ev.all_day) return { ...ev, date: ev.starts_at.slice(0, 10), time: null }; // a calendar date, never shifted
	const d = new Date(ev.starts_at);
	return { ...ev, date: ymd(d), time: `${pad(d.getHours())}:${pad(d.getMinutes())}` };
}

/** Local date + optional 'HH:MM' -> API fields: the UTC instant, or 00:00Z of the date for all-day events. */
export function fromLocal(date: string, time: string | null): { starts_at: string; all_day: boolean } {
	if (!time) return { starts_at: `${date}T00:00:00Z`, all_day: true };
	const [y, m, d] = date.split('-').map(Number);
	const [h, mi] = time.split(':').map(Number);
	return { starts_at: new Date(y, m - 1, d, h, mi).toISOString(), all_day: false };
}
