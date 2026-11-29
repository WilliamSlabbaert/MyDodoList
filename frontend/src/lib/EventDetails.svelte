<script lang="ts">
	// Details popup for one event: view and edit title / date / time / location, manage its files, or delete it.
	// Open it by setting `event`; it sets `event = null` when it closes. Times are in the browser's timezone.
	import {
		act, attachments, events, MAX_EVENT_FILE_BYTES, MAX_EVENT_FILES, type Attachment, type EventInput
	} from '#lib/api.js';
	import { dmy, fmt, fromLocal, parseYmd, tzLabel, userTimezone, type LocalEvent } from '#lib/dates.js';
	import DateInput from '#lib/DateInput.svelte';
	import { fileSize } from '#lib/files.js';
	import Icon from '#lib/Icon.svelte';
	import Modal from '#lib/Modal.svelte';

	let { event = $bindable(null) }: { event: LocalEvent | null } = $props();

	let title = $state('');
	let date = $state('');
	let time = $state('');
	let location = $state('');
	let error = $state('');
	let confirmingDelete = $state(false);
	const timezone = `${userTimezone()} (${tzLabel()})`;

	// Load the clicked event into the form each time the popup opens.
	$effect(() => {
		if (!event) return;
		title = event.title;
		date = event.date;
		time = event.time ?? '';
		location = event.location ?? '';
		error = '';
		confirmingDelete = false;
		loadFiles(event.id);
	});

	const when = $derived(
		event
			? `${fmt(parseYmd(event.date), { weekday: 'long' })} ${dmy(event.date)}` +
					(event.time ? ` at ${event.time}` : ', all day')
			: ''
	);

	async function save(e: SubmitEvent) {
		e.preventDefault();
		if (!event || !title.trim() || !date) return;
		const changes: Partial<EventInput> = {};
		if (title.trim() !== event.title) changes.title = title.trim();
		if (date !== event.date || (time || null) !== event.time) Object.assign(changes, fromLocal(date, time || null));
		if ((location.trim() || null) !== event.location) changes.location = location.trim() || null;
		if (Object.keys(changes).length) {
			error = await act(events.update(event.id, changes));
			if (error) return;
		}
		event = null;
	}

	async function remove() {
		if (!event) return;
		if (!confirmingDelete) {
			confirmingDelete = true; // second click confirms
			return;
		}
		error = await act(events.remove(event.id));
		if (!error) event = null;
	}

	// ---- Files: uploaded and deleted right away (not on Save), since they are stored separately from the event.
	let files = $state<Attachment[]>([]);
	// Search status of files uploaded in this popup (by id), e.g. "Searchable · 3 chunks" or why not.
	let searchNotes = $state<Record<number, string>>({});
	// The event `files` belong to. Kept separately because `event` becomes null while the popup is closing,
	// and the file links are still on screen at that moment.
	let filesEventId = $state(0);
	let fileError = $state('');
	let uploading = $state(false);
	let filePicker: HTMLInputElement | undefined = $state();

	async function loadFiles(eventId: number) {
		filesEventId = eventId;
		files = [];
		searchNotes = {};
		fileError = '';
		try {
			files = await attachments.list(eventId);
		} catch (e) {
			fileError = e instanceof Error ? e.message : String(e);
		}
	}

	async function upload(list: FileList | null) {
		if (!list?.length) return;
		const eventId = filesEventId;
		fileError = '';
		uploading = true;
		for (const file of list) {
			if (files.length >= MAX_EVENT_FILES) {
				fileError = `An event can have at most ${MAX_EVENT_FILES} files.`;
				break;
			}
			if (file.size > MAX_EVENT_FILE_BYTES) {
				fileError = `“${file.name}” is larger than ${fileSize(MAX_EVENT_FILE_BYTES)}.`;
				continue;
			}
			try {
				const uploaded = await attachments.upload(eventId, file);
				files.push(uploaded);
				searchNotes[uploaded.id] = uploaded.search_warning ?? `Searchable · ${uploaded.search_chunks} chunk${uploaded.search_chunks === 1 ? '' : 's'}`;
			} catch (e) {
				fileError = e instanceof Error ? e.message : String(e);
			}
		}
		uploading = false;
		if (filePicker) filePicker.value = ''; // so picking the same file again still fires `change`
	}

	async function removeFile(file: Attachment) {
		try {
			await attachments.remove(filesEventId, file.id);
			files = files.filter((f) => f.id !== file.id);
		} catch (e) {
			fileError = e instanceof Error ? e.message : String(e);
		}
	}
</script>

<Modal bind:open={() => event !== null, (v) => { if (!v) event = null; }} title="Event details">
	<form class="flex flex-col gap-4" onsubmit={save}>
		<p class="sys-muted -mt-1 text-sm">{when}</p>
		<label class="flex flex-col gap-1">
			<span class="sys-label">Title</span>
			<input class="sys-input" bind:value={title} required maxlength="500" />
		</label>
		<div class="flex flex-wrap gap-4">
			<div class="flex flex-col gap-1">
				<span class="sys-label">Date</span>
				<DateInput bind:value={date} label="Date" required class="w-44" />
			</div>
			<label class="flex flex-col gap-1">
				<span class="sys-label">Time (optional)</span>
				<input type="time" class="sys-input sys-mono w-36" bind:value={time} title="Time in {timezone}" />
			</label>
		</div>
		<p class="sys-muted -mt-2 text-xs">Leave the time empty for an all-day event. Times are in {timezone}.</p>
		<label class="flex flex-col gap-1">
			<span class="sys-label">Location (optional)</span>
			<input class="sys-input" bind:value={location} maxlength="200" placeholder="Address or place" />
		</label>

		<section class="flex flex-col gap-2" aria-label="Files">
			<div class="flex items-center justify-between gap-2">
				<span class="sys-label">Files ({files.length}/{MAX_EVENT_FILES})</span>
				<button type="button" class="sys-btn sys-btn--sm" disabled={uploading || files.length >= MAX_EVENT_FILES}
					onclick={() => filePicker?.click()}>
					<Icon name="paperclip" class="size-3.5" />{uploading ? 'Uploading…' : 'Add files'}
				</button>
				<input bind:this={filePicker} type="file" multiple hidden onchange={(e) => upload(e.currentTarget.files)} />
			</div>
			{#if files.length}
				<ul class="flex flex-col gap-1">
					{#each files as f (f.id)}
						<li class="flex items-center gap-2 text-sm">
							<Icon name="file" class="sys-muted size-4 shrink-0" />
							<a class="min-w-0 flex-1 truncate underline-offset-2 hover:underline"
								href={attachments.downloadUrl(filesEventId, f.id)} download={f.filename}>{f.filename}</a>
							{#if searchNotes[f.id]}
								<span class="sys-muted max-w-40 shrink truncate text-xs" title={searchNotes[f.id]}>{searchNotes[f.id]}</span>
							{/if}
							<span class="sys-muted sys-mono shrink-0 text-xs">{fileSize(f.size)}</span>
							<button type="button" class="sys-btn sys-btn--ghost sys-btn--danger sys-btn--sm sys-btn--square"
								aria-label="Remove {f.filename}" title="Remove" onclick={() => removeFile(f)}>
								<Icon name="close" class="size-3" />
							</button>
						</li>
					{/each}
				</ul>
			{:else}
				<p class="sys-muted text-xs">No files. Up to {MAX_EVENT_FILES}, {fileSize(MAX_EVENT_FILE_BYTES)} each.</p>
			{/if}
			{#if fileError}<p class="text-sm text-error" role="alert">{fileError}</p>{/if}
		</section>

		{#if error}<p class="text-sm text-error" role="alert">{error}</p>{/if}
		<div class="flex flex-wrap items-center justify-between gap-2">
			<button type="button" class="sys-btn sys-btn--ghost sys-btn--danger" onclick={remove}>
				{confirmingDelete ? 'Click again to delete' : 'Delete'}
			</button>
			<div class="flex gap-2">
				<button type="button" class="sys-btn sys-btn--ghost" onclick={() => (event = null)}>Cancel</button>
				<button class="sys-btn sys-btn--primary">Save</button>
			</div>
		</div>
	</form>
</Modal>
