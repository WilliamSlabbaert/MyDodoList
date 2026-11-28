import { invalidateAll } from '$app/navigation';

export type Task = { id: number; title: string; due: string | null; done: boolean };
export type CalendarEvent = { id: number; title: string; date: string; time: string | null };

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
export const events = resource<CalendarEvent, { title: string; date: string; time: string | null }>('events');

export type ChatTurn = { role: 'user' | 'assistant'; content: string };

export const chat = (messages: ChatTurn[]) =>
	request<{ reply: string }>('chat', { method: 'POST', body: JSON.stringify({ messages }) });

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
