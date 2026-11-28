<script lang="ts">
	import { page } from '$app/state';
	import { act, attachments, events, MAX_EVENT_FILE_BYTES, MAX_EVENT_FILES } from '#lib/api.js';
	import Calendar from '#lib/Calendar.svelte';
	import DateInput from '#lib/DateInput.svelte';
	import DateRangeFilter from '#lib/DateRangeFilter.svelte';
	import Icon from '#lib/Icon.svelte';
	import EventDetails from '#lib/EventDetails.svelte';
	import { fileSize } from '#lib/files.js';
	import Modal from '#lib/Modal.svelte';
	import {
		addDays, DATE_RE, dmy, fmt, fmtDate, fromLocal, inRange, parseYmd, startOfWeek, toLocal, tzLabel,
		userTimezone, ymd, type LocalEvent
	} from '#lib/dates.js';
	import type { PageProps } from './$types';

	type View = 'list' | 'day' | 'week' | 'month';
	const VIEWS: { id: View; label: string }[] = [
		{ id: 'list', label: 'List' },
		{ id: 'day', label: 'Today' },
		{ id: 'week', label: 'Week' },
		{ id: 'month', label: 'Month' }
	];

	let { data }: PageProps = $props();

	// View + focused date live in the URL (?view=week&d=2026-11-30): shareable, back button works.
	const view = $derived.by((): View => {
		const v = page.url.searchParams.get('view');
		return VIEWS.some((x) => x.id === v) ? (v as View) : 'list';
	});
	const cursor = $derived.by(() => {
		const d = page.url.searchParams.get('d') ?? '';
		return DATE_RE.test(d) ? parseYmd(d) : new Date();
	});
	const step = (n: number) =>
		view === 'month'
			? new Date(cursor.getFullYear(), cursor.getMonth() + n, 1)
			: addDays(cursor, view === 'week' ? 7 * n : n);
	const href = (v: View, d?: Date) => `?view=${v}` + (d ? `&d=${ymd(d)}` : '');
	const calTitle = $derived.by(() => {
		if (view === 'month') return fmt(cursor, { month: 'long', year: 'numeric' });
		if (view === 'day') return `${fmt(cursor, { weekday: 'long' })} ${fmtDate(cursor)}`;
		const s = startOfWeek(cursor);
		return `${fmtDate(s)} – ${fmtDate(addDays(s, 6))}`;
	});

	// The API sends UTC instants; everything below works in this browser's local date and time.
	const localEvents = $derived(
		data.events.map(toLocal).sort((a, b) => (a.date + (a.time ?? '')).localeCompare(b.date + (b.time ?? '')))
	);
	const timezone = `${userTimezone()} (${tzLabel()})`;
	const today = ymd(new Date());
	// Same rule as the backend's count_events (so the page and Dodo agree): a timed event is upcoming until it
	// starts; an all-day event until its day is over.
	const isUpcoming = (ev: LocalEvent) => (ev.all_day ? ev.date >= today : new Date(ev.starts_at) > new Date());
	const upcomingCount = $derived(localEvents.filter(isUpcoming).length);

	// Date-range filter for the list view; the calendar views keep their own day/week/month navigation.
	let from = $state('');
	let to = $state('');
	const filtering = $derived(!!(from || to));

	// `localEvents` is sorted by date, time, so consecutive grouping is enough.
	const groups = $derived.by(() => {
		const g: { date: string; items: LocalEvent[] }[] = [];
		for (const ev of localEvents.filter((e) => inRange(e.date, from, to))) {
			if (g.at(-1)?.date !== ev.date) g.push({ date: ev.date, items: [] });
			g.at(-1)!.items.push(ev);
		}
		return g;
	});

	// Clicking an event (list row or calendar chip) opens its details popup.
	let selected = $state<LocalEvent | null>(null);

	// The "New event" popup. Clicking a day number in the calendar opens it with that date filled in.
	let adding = $state(false);
	let title = $state('');
	let date = $state('');
	let time = $state('');
	let location = $state('');
	let files = $state<File[]>([]);
	let addError = $state('');
	// Shown on the page when the event was created but a file couldn't be uploaded (the popup is already closed,
	// so clicking "Add event" again can't create a duplicate).
	let uploadNotice = $state('');

	function openAdd(day = '') {
		title = time = location = addError = '';
		files = [];
		date = day;
		adding = true;
	}

	function pickFiles(list: FileList | null) {
		const picked = [...(list ?? [])];
		addError = '';
		if (picked.length > MAX_EVENT_FILES) addError = `An event can have at most ${MAX_EVENT_FILES} files.`;
		const tooBig = picked.find((f) => f.size > MAX_EVENT_FILE_BYTES);
		if (tooBig) addError = `“${tooBig.name}” is larger than ${fileSize(MAX_EVENT_FILE_BYTES)}.`;
		files = addError ? [] : picked;
	}

	// Create the event first (files need its id), then upload its files one by one.
	async function add(e: SubmitEvent) {
		e.preventDefault();
		if (!title.trim() || !date) return;
		const input = { title: title.trim(), location: location.trim() || null, ...fromLocal(date, time || null) };
		const failed: string[] = [];
		addError = await act(
			(async () => {
				const created = await events.create(input);
				for (const file of files) {
					await attachments.upload(created.id, file).catch((err: Error) => failed.push(err.message));
				}
			})()
		);
		if (addError) return;
		adding = false;
		uploadNotice = failed.length
			? `“${input.title}” was added, but some files weren't: ${failed.join('; ')}. Open the event to try again.`
			: '';
	}
</script>

<div class="mx-auto max-w-5xl space-y-6 2xl:max-w-7xl p-4 lg:p-8">
	<header class="flex flex-wrap items-end justify-between gap-3">
		<div>
			<h1 class="sys-page-title">Events</h1>
			<p class="sys-page-sub">
				<span class="sys-mono">{data.events.length}</span> {data.events.length === 1 ? 'event' : 'events'} ·
				<span class="sys-mono">{upcomingCount}</span> upcoming · times in {timezone}
			</p>
		</div>
		<button type="button" class="sys-btn sys-btn--primary" onclick={() => openAdd()}>
			<Icon name="plus" class="size-4" />New event
		</button>
	</header>

	<Modal bind:open={adding} title="New event">
		<form class="flex flex-col gap-4" onsubmit={add}>
			<label class="flex flex-col gap-1">
				<span class="sys-label">Title</span>
				<input bind:value={title} class="sys-input" placeholder="What's happening?" required maxlength="500" />
			</label>
			<div class="flex flex-wrap gap-4">
				<div class="flex flex-col gap-1">
					<span class="sys-label">Date</span>
					<DateInput bind:value={date} label="Date" required class="w-44" />
				</div>
				<label class="flex flex-col gap-1">
					<span class="sys-label">Time (optional)</span>
					<input type="time" bind:value={time} class="sys-input sys-mono w-36" title="Time in {timezone}" />
				</label>
			</div>
			<p class="sys-muted -mt-2 text-xs">Leave the time empty for an all-day event. Times are in {timezone}.</p>
			<label class="flex flex-col gap-1">
				<span class="sys-label">Location (optional)</span>
				<input bind:value={location} class="sys-input" maxlength="200" placeholder="Address or place" />
			</label>
			<label class="flex flex-col gap-1">
				<span class="sys-label">Files (optional)</span>
				<input type="file" multiple class="file-input file-input-sm w-full" onchange={(e) => pickFiles(e.currentTarget.files)} />
				<span class="sys-muted text-xs">
					{files.length
						? files.map((f) => `${f.name} (${fileSize(f.size)})`).join(', ')
						: `Up to ${MAX_EVENT_FILES} files, ${fileSize(MAX_EVENT_FILE_BYTES)} each.`}
				</span>
			</label>
			{#if addError}<p class="text-sm text-error" role="alert">{addError}</p>{/if}
			<div class="flex justify-end gap-2">
				<button type="button" class="sys-btn sys-btn--ghost" onclick={() => (adding = false)}>Cancel</button>
				<button class="sys-btn sys-btn--primary">Add event</button>
			</div>
		</form>
	</Modal>

	<EventDetails bind:event={selected} />

	{#if uploadNotice}
		<div class="sys-window sys-window--plain flex items-start gap-3 px-4 py-3 text-sm" role="alert">
			<p class="flex-1 text-error">{uploadNotice}</p>
			<button type="button" class="sys-btn sys-btn--ghost sys-btn--sm sys-btn--square" aria-label="Dismiss"
				onclick={() => (uploadNotice = '')}><Icon name="close" class="size-3" /></button>
		</div>
	{/if}

	<div class="flex flex-wrap items-center gap-3" data-sveltekit-noscroll data-sveltekit-keepfocus>
		<nav class="sys-tabs" aria-label="Event views">
			{#each VIEWS as v (v.id)}
				<a class="sys-tab" class:sys-tab--active={view === v.id} aria-current={view === v.id ? 'page' : undefined}
					href={href(v.id, v.id === 'list' ? undefined : v.id === 'day' ? new Date() : cursor)}>{v.label}</a>
			{/each}
		</nav>
		{#if view !== 'list'}
			<h2 class="order-last w-full text-lg sm:order-none sm:w-auto sm:flex-1 sm:text-center">{calTitle}</h2>
			<div class="ml-auto flex gap-1 sm:ml-0">
				<a class="sys-btn sys-btn--sm sys-btn--square" href={href(view, step(-1))} aria-label="Previous">
					<Icon name="chevron-left" class="size-4" />
				</a>
				<a class="sys-btn sys-btn--sm" href={href(view)}>Today</a>
				<a class="sys-btn sys-btn--sm sys-btn--square" href={href(view, step(1))} aria-label="Next">
					<Icon name="chevron-right" class="size-4" />
				</a>
			</div>
		{:else}
			<div class="w-full sm:ml-auto sm:w-auto"><DateRangeFilter bind:from bind:to /></div>
		{/if}
	</div>

	{#if view === 'list'}
		<div class="sys-window sys-window--plain p-0">
			{#each groups as g (g.date)}
				<section class:opacity-50={g.date < today}>
					<h3 class="sys-label flex items-center gap-2 border-b border-(--sys-line) px-4 py-2">
						{fmt(parseYmd(g.date), { weekday: 'long' })} {dmy(g.date)}
						{#if g.date === today}<span class="sys-badge sys-badge--c">Today</span>{/if}
					</h3>
					<ul>
						{#each g.items as ev (ev.id)}
							<li class="sys-row p-0">
								<button type="button" class="flex w-full min-w-0 cursor-pointer items-center gap-3 px-4 py-2.5 text-left"
									aria-haspopup="dialog" aria-label="Show details for “{ev.title}”" onclick={() => (selected = ev)}>
									{#if ev.time}
										<span class="sys-mono w-16 shrink-0 text-sm">{ev.time}</span>
									{:else}
										<span class="sys-badge sys-badge--d w-16 shrink-0 justify-center">All day</span>
									{/if}
									<span class="min-w-0 flex-1 truncate">
										{ev.title}
										{#if ev.location}
											<span class="sys-muted ml-2 inline-flex items-center gap-1 text-xs">
												<Icon name="map-pin" class="size-3" />{ev.location}
											</span>
										{/if}
									</span>
									<Icon name="chevron-right" class="sys-muted size-4 shrink-0" />
								</button>
							</li>
						{/each}
					</ul>
				</section>
			{:else}
				<div class="px-4 py-12 text-center">
					{#if filtering}
						<p>No events in this date range.</p>
						<p class="sys-muted">Change the dates or clear the filter.</p>
					{:else}
						<p>No events yet.</p>
						<p class="sys-muted">Use <strong>New event</strong> above, or ask Dodo.</p>
					{/if}
				</div>
			{/each}
		</div>
	{:else}
		<Calendar events={localEvents} mode={view} {cursor} onpick={openAdd} onselect={(ev) => (selected = ev)} />
	{/if}
</div>
