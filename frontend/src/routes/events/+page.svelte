<script lang="ts">
	import { page } from '$app/state';
	import { act, events, type EventInput } from '#lib/api.js';
	import Calendar from '#lib/Calendar.svelte';
	import DateInput from '#lib/DateInput.svelte';
	import DateRangeFilter from '#lib/DateRangeFilter.svelte';
	import Icon from '#lib/Icon.svelte';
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
	const local = $derived(
		data.events.map(toLocal).sort((a, b) => (a.date + (a.time ?? '')).localeCompare(b.date + (b.time ?? '')))
	);
	const timezone = `${userTimezone()} (${tzLabel()})`;

	let title = $state('');
	let date = $state('');
	let time = $state('');
	let error = $state('');
	let adding = $state(false); // the "New event" popup
	let addError = $state('');
	const today = ymd(new Date());

	const upcoming = $derived(local.filter((ev) => ev.date >= today).length);

	// Date-range filter for the list view; the calendar views keep their own day/week/month navigation.
	let from = $state('');
	let to = $state('');
	const filtering = $derived(!!(from || to));

	// `local` is sorted by date, time, so consecutive grouping is enough.
	const groups = $derived.by(() => {
		const g: { date: string; items: LocalEvent[] }[] = [];
		for (const ev of local.filter((e) => inRange(e.date, from, to))) {
			if (g.at(-1)?.date !== ev.date) g.push({ date: ev.date, items: [] });
			g.at(-1)!.items.push(ev);
		}
		return g;
	});

	function openAdd(day = '') {
		title = time = addError = '';
		date = day;
		adding = true;
	}

	async function add(e: SubmitEvent) {
		e.preventDefault();
		if (!title.trim() || !date) return;
		addError = await act(events.create({ title: title.trim(), ...fromLocal(date, time || null) }));
		if (!addError) adding = false;
	}

	const patch = async (ev: LocalEvent, changes: Partial<EventInput>) => (error = await act(events.update(ev.id, changes)));
	const remove = async (ev: LocalEvent) => (error = await act(events.remove(ev.id)));

	// Title is required: revert on empty instead of sending a request that will 422.
	function editTitle(ev: LocalEvent, el: HTMLInputElement) {
		const v = el.value.trim();
		if (!v) el.value = ev.title;
		else if (v !== ev.title) patch(ev, { title: v });
	}

	// Clicking a day number in the calendar opens the popup with that date filled in.
	const pickDay = (d: string) => openAdd(d);
</script>

<div class="mx-auto max-w-5xl space-y-6 p-4 lg:p-8">
	<header class="flex flex-wrap items-end justify-between gap-3">
		<div>
			<h1 class="sys-page-title">Events</h1>
			<p class="sys-page-sub">
				<span class="sys-mono">{data.events.length}</span> {data.events.length === 1 ? 'event' : 'events'} ·
				<span class="sys-mono">{upcoming}</span> upcoming · times in {timezone}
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
			{#if addError}<p class="text-sm text-error" role="alert">{addError}</p>{/if}
			<div class="flex justify-end gap-2">
				<button type="button" class="sys-btn sys-btn--ghost" onclick={() => (adding = false)}>Cancel</button>
				<button class="sys-btn sys-btn--primary">Add event</button>
			</div>
		</form>
	</Modal>

	{#if error}
		<div role="alert" class="sys-alert sys-alert--error"><strong class="sys-label text-error">Error</strong>{error}</div>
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
			<div class="sm:ml-auto"><DateRangeFilter bind:from bind:to /></div>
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
							<li class="sys-row flex-wrap gap-1 px-2 py-1 sm:flex-nowrap">
								<DateInput value={ev.date} label="Date" required ghost compact class="w-40"
									onchange={(v) => patch(ev, fromLocal(v, ev.time))} />
								<input type="time" class="sys-input sys-input--ghost sys-mono min-h-9 w-36" value={ev.time ?? ''}
									aria-label="Time" title="Time in {timezone}"
									onchange={(e) => patch(ev, fromLocal(ev.date, e.currentTarget.value || null))} />
								{#if !ev.time}<span class="sys-badge sys-badge--d shrink-0">All day</span>{/if}
								<input class="sys-input sys-input--ghost min-h-9 min-w-40 flex-1" value={ev.title} maxlength="500"
									aria-label="Title" onchange={(e) => editTitle(ev, e.currentTarget)} />
								<button class="sys-btn sys-btn--ghost sys-btn--danger sys-btn--sm sys-btn--square"
									aria-label="Delete {ev.title}" title="Delete" onclick={() => remove(ev)}>
									<Icon name="trash" class="size-4" />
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
		<Calendar events={local} mode={view} {cursor} onpick={pickDay}
			ondelete={(ev) => confirm(`Delete "${ev.title}"?`) && remove(ev)} />
	{/if}
</div>
