<script lang="ts">
	import { page } from '$app/state';
	import { act, events, type CalendarEvent } from '#lib/api.js';
	import Calendar from '#lib/Calendar.svelte';
	import DateRangeFilter from '#lib/DateRangeFilter.svelte';
	import Icon from '#lib/Icon.svelte';
	import { addDays, DATE_RE, fmt, inRange, parseYmd, startOfWeek, ymd } from '#lib/dates.js';
	import type { PageProps } from './$types';

	type View = 'list' | 'month' | 'week';
	const VIEWS: View[] = ['list', 'month', 'week'];

	let { data }: PageProps = $props();

	// View + focused date live in the URL (?view=month&d=2026-11-01): shareable, back button works.
	const view = $derived((VIEWS as string[]).includes(page.url.searchParams.get('view') ?? '')
		? (page.url.searchParams.get('view') as View) : 'list');
	const cursor = $derived.by(() => {
		const d = page.url.searchParams.get('d') ?? '';
		return DATE_RE.test(d) ? parseYmd(d) : new Date();
	});
	const step = (n: number) =>
		view === 'month' ? new Date(cursor.getFullYear(), cursor.getMonth() + n, 1) : addDays(cursor, 7 * n);
	const href = (v: View, d?: Date) => `?view=${v}` + (d ? `&d=${ymd(d)}` : '');
	const calTitle = $derived.by(() => {
		if (view === 'month') return fmt(cursor, { month: 'long', year: 'numeric' });
		const s = startOfWeek(cursor);
		return `${fmt(s, { month: 'short', day: 'numeric' })} – ${fmt(addDays(s, 6), { month: 'short', day: 'numeric', year: 'numeric' })}`;
	});

	let title = $state('');
	let date = $state('');
	let time = $state('');
	let error = $state('');
	let titleInput: HTMLInputElement | undefined = $state();
	const today = ymd(new Date());

	const upcoming = $derived(data.events.filter((ev) => ev.date >= today).length);

	// Date-range filter for the list view; the calendar views keep their own month/week navigation.
	let from = $state('');
	let to = $state('');
	const filtering = $derived(!!(from || to));

	// Events arrive sorted by date, time, so consecutive grouping is enough.
	const groups = $derived.by(() => {
		const g: { date: string; items: CalendarEvent[] }[] = [];
		for (const ev of data.events.filter((e) => inRange(e.date, from, to))) {
			if (g.at(-1)?.date !== ev.date) g.push({ date: ev.date, items: [] });
			g.at(-1)!.items.push(ev);
		}
		return g;
	});

	async function add(e: SubmitEvent) {
		e.preventDefault();
		if (!title.trim() || !date) return;
		error = await act(events.create({ title: title.trim(), date, time: time || null }));
		if (!error) title = date = time = '';
	}

	const patch = async (ev: CalendarEvent, changes: Partial<Omit<CalendarEvent, 'id'>>) =>
		(error = await act(events.update(ev.id, changes)));
	const remove = async (ev: CalendarEvent) => (error = await act(events.remove(ev.id)));

	// Required fields: revert on empty instead of sending a request that will 422.
	function editRequired(ev: CalendarEvent, key: 'title' | 'date', el: HTMLInputElement) {
		const v = el.value.trim();
		if (!v) el.value = ev[key];
		else if (v !== ev[key]) patch(ev, { [key]: v });
	}

	function pickDay(d: string) {
		date = d;
		titleInput?.focus();
	}
</script>

<div class="mx-auto max-w-5xl space-y-6 p-4 lg:p-8">
	<header>
		<h1 class="sys-page-title">Events</h1>
		<p class="sys-page-sub">
			<span class="sys-mono">{data.events.length}</span> {data.events.length === 1 ? 'event' : 'events'} ·
			<span class="sys-mono">{upcoming}</span> upcoming
		</p>
	</header>

	<form class="sys-window" onsubmit={add}>
		<h2 class="sys-title">New event</h2>
		<div class="flex flex-wrap gap-3">
			<input bind:this={titleInput} bind:value={title} class="sys-input min-w-48 flex-1" placeholder="New event…"
				aria-label="Event title" required maxlength="500" />
			<input type="date" bind:value={date} class="sys-input sys-mono w-44" aria-label="Date" required />
			<input type="time" bind:value={time} class="sys-input sys-mono w-36" aria-label="Time (optional, blank = all day)"
				title="Time (optional — blank = all day)" />
			<button class="sys-btn sys-btn--primary">Add event</button>
		</div>
	</form>

	{#if error}
		<div role="alert" class="sys-alert sys-alert--error"><strong class="sys-label text-error">Error</strong>{error}</div>
	{/if}

	<div class="flex flex-wrap items-center gap-3" data-sveltekit-noscroll data-sveltekit-keepfocus>
		<nav class="sys-tabs" aria-label="Event views">
			{#each VIEWS as v (v)}
				<a class="sys-tab" class:sys-tab--active={view === v} aria-current={view === v ? 'page' : undefined}
					href={href(v, v === 'list' ? undefined : cursor)}>{v[0].toUpperCase() + v.slice(1)}</a>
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
						{fmt(parseYmd(g.date), { weekday: 'long', month: 'long', day: 'numeric', year: 'numeric' })}
						{#if g.date === today}<span class="sys-badge sys-badge--c">Today</span>{/if}
					</h3>
					<ul>
						{#each g.items as ev (ev.id)}
							<li class="sys-row flex-wrap gap-1 px-2 py-1 sm:flex-nowrap">
								<input type="date" class="sys-input sys-input--ghost sys-mono min-h-9 w-40" value={ev.date}
									aria-label="Date" onchange={(e) => editRequired(ev, 'date', e.currentTarget)} />
								<input type="time" class="sys-input sys-input--ghost sys-mono min-h-9 w-36" value={ev.time?.slice(0, 5) ?? ''}
									aria-label="Time" onchange={(e) => patch(ev, { time: e.currentTarget.value || null })} />
								{#if !ev.time}<span class="sys-badge sys-badge--d shrink-0">All day</span>{/if}
								<input class="sys-input sys-input--ghost min-h-9 min-w-40 flex-1" value={ev.title} maxlength="500"
									aria-label="Title" onchange={(e) => editRequired(ev, 'title', e.currentTarget)} />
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
						<p class="sys-muted">Add one above.</p>
					{/if}
				</div>
			{/each}
		</div>
	{:else}
		<Calendar events={data.events} mode={view} {cursor} onpick={pickDay}
			ondelete={(ev) => confirm(`Delete "${ev.title}"?`) && remove(ev)} />
	{/if}
</div>
