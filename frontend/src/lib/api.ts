import { invalidateAll } from '$app/navigation';
import { userTimezone } from '#lib/dates.js';

export type Task = { id: number; title: string; due: string | null; done: boolean };
/** As the API sends it: `starts_at` is a UTC instant ("...Z"); all-day events are 00:00Z of their date. */
export type CalendarEvent = { id: number; title: string; starts_at: string; all_day: boolean; location: string | null };
export type EventInput = { title: string; starts_at: string; all_day: boolean; location: string | null };
export type Attachment = { id: number; filename: string; content_type: string; size: number };
/** Upload result: the file plus whether its text was made searchable (and why not, if it wasn't). */
export type UploadedAttachment = Attachment & { search_chunks: number; search_warning: string | null };

type Fetch = typeof fetch;

/** Calls /api/<path> and returns the JSON body (undefined for 204). Throws an Error with the API's message. */
async function request<T>(path: string, init: RequestInit = {}, fetchFn: Fetch = fetch): Promise<T> {
	const res = await fetchFn(`/api/${path}`, { ...init, headers: { 'Content-Type': 'application/json' } });
	if (!res.ok) throw new Error(await errorMessage(res));
	return (res.status === 204 ? undefined : await res.json()) as T;
}

// FastAPI sends `detail` as a string, or as a list of { msg } for validation errors (422).
async function errorMessage(res: Response): Promise<string> {
	const detail = (await res.json().catch(() => ({}))).detail;
	if (Array.isArray(detail)) return detail.map((d: { msg: string }) => d.msg).join('; ');
	return detail || res.statusText;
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

/** Files on an event. Same limits as the backend's AttachmentService (it has the final say). */
export const MAX_EVENT_FILES = 5;
export const MAX_EVENT_FILE_BYTES = 10 * 1024 * 1024;

export const attachments = {
	list: (eventId: number) => request<Attachment[]>(`events/${eventId}/attachments`),
	// Not `request`: a file upload is multipart form data, and the browser must set its own Content-Type.
	async upload(eventId: number, file: File): Promise<UploadedAttachment> {
		const body = new FormData();
		body.append('file', file);
		const res = await fetch(`/api/events/${eventId}/attachments`, { method: 'POST', body });
		if (!res.ok) throw new Error(`${file.name}: ${await errorMessage(res)}`);
		return res.json();
	},
	/** A plain link: the backend always serves it as a download. */
	downloadUrl: (eventId: number, attachmentId: number) => `/api/events/${eventId}/attachments/${attachmentId}`,
	remove: (eventId: number, attachmentId: number) =>
		request<void>(`events/${eventId}/attachments/${attachmentId}`, { method: 'DELETE' })
};

export type ChatTurn = { role: 'user' | 'assistant'; content: string };
/** A change Dodo made while answering. `date` is YYYY-MM-DD; `time` is local HH:MM (null for tasks/all-day). */
export type ChatAction = { type: 'task_created' | 'event_created'; title: string; date: string | null; time: string | null };

/** A file sent with a chat message: whether Dodo could read it, and why not (or that it was cut short). */
export type ChatFileResult = { filename: string; content_type: string; readable: boolean; note: string | null };
export type ChatReply = { reply: string; actions: ChatAction[]; files: ChatFileResult[] };

// The browser's timezone decides what "today" means for Dodo and how it reads event times.
// Files go with the latest message: Dodo reads them for that reply; the server keeps only their names and types.
export async function chat(messages: ChatTurn[], files: File[] = []): Promise<ChatReply> {
	const body = { messages, timezone: userTimezone() };
	if (!files.length) return request<ChatReply>('chat', { method: 'POST', body: JSON.stringify(body) });
	// Not `request`: files need multipart form data, and the browser must set its own Content-Type.
	const form = new FormData();
	form.append('payload', JSON.stringify(body));
	for (const file of files) form.append('files', file);
	const res = await fetch('/api/chat/with-files', { method: 'POST', body: form });
	if (!res.ok) throw new Error(await errorMessage(res));
	return res.json();
}

/** Run a mutation, then reload page data. Returns an error message ('' on success). */
export async function act(mutation: Promise<unknown>): Promise<string> {
	try {
		await mutation;
		await invalidateAll();
		return '';
	} catch (e) {
		return e instanceof Error ? e.message : String(e);
	}
}
