<script lang="ts">
	// Details popup for one event: view and edit title / date / time, or delete it.
	// Open it by setting `event`; it sets `event = null` when it closes. Times are in the browser's timezone.
	import { act, events, type EventInput } from '#lib/api.js';
	import { dmy, fmt, fromLocal, parseYmd, tzLabel, userTimezone, type LocalEvent } from '#lib/dates.js';
	import DateInput from '#lib/DateInput.svelte';
	import Modal from '#lib/Modal.svelte';

	let { event = $bindable(null) }: { event: LocalEvent | null } = $props();

	let title = $state('');
	let date = $state('');
	let time = $state('');
	let error = $state('');
	let confirmingDelete = $state(false);
	const timezone = `${userTimezone()} (${tzLabel()})`;

	// Load the clicked event into the form each time the popup opens.
	$effect(() => {
		if (!event) return;
		title = event.title;
		date = event.date;
		time = event.time ?? '';
		error = '';
		confirmingDelete = false;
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
