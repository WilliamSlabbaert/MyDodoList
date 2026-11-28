import { invalidateAll } from '$app/navigation';
import { userTimezone } from '#lib/dates.js';

export type Task = { id: number; title: string; due: string | null; done: boolean };
/** As the API sends it: `starts_at` is a UTC instant ("...Z"); all-day events are 00:00Z of their date. */
export type CalendarEvent = { id: number; title: string; starts_at: string; all_day: boolean };
export type EventInput = { title: string; starts_at: string; all_day: boolean };

type Fetch = typeof fetch;

async function request<T>(path: string, init: RequestInit = {}, f: Fetch = fetch): Promise<T> {
	const r = await f(`/api/${path}`, { ...init, headers: { 'Content-Type': 'application/json' } });
	if (!r.ok) {
		const d = (await r.json().catch(() => ({}))).detail;
		throw new Error(Array.isArray(d) ? d.map((x: { msg: string }) => x.msg).join('; ') : d || r.statusText);
	}
	return (r.status === 204 ? undefined : await r.json()) as T;
}

function resource<T extends { id: number }, Create>(name: string) {
	return {
		list: (f?: Fetch) => request<T[]>(name, {}, f),
		create: (data: Create) => request<T>(name, { method: 'POST', body: JSON.stringify(data) }),
		update: (id: number, data: Partial<Omit<T, 'id'>>) =>
			request<T>(`${name}/${id}`, { method: 'PATCH', body: JSON.stringify(data) }),
		remove: (id: number) => request<void>(`${name}/${id}`, { method: 'DELETE' })
	};
}

export const tasks = resource<Task, { title: string; due: string | null }>('tasks');
export const events = resource<CalendarEvent, EventInput>('events');

export type ChatTurn = { role: 'user' | 'assistant'; content: string };
/** A change Dodo made while answering. `date` is YYYY-MM-DD; `time` is local HH:MM (null for tasks/all-day). */
export type ChatAction = { type: 'task_created' | 'event_created'; title: string; date: string | null; time: string | null };

// The browser's timezone decides what "today" means for Dodo and how it reads event times.
export const chat = (messages: ChatTurn[]) =>
	request<{ reply: string; actions: ChatAction[] }>('chat', {
		method: 'POST',
		body: JSON.stringify({ messages, timezone: userTimezone() })
	});

/** Run a mutation, then reload page data. Returns an error message ('' on success). */
export async function act(p: Promise<unknown>): Promise<string> {
	try {
		await p;
		await invalidateAll();
		return '';
	} catch (e) {
		return e instanceof Error ? e.message : String(e);
	}
}
