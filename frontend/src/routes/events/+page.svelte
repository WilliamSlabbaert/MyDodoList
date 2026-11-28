<script lang="ts">
	import { page } from '$app/state';
	import { act, events, type CalendarEvent } from '#lib/api.js';
	import Calendar from '#lib/Calendar.svelte';
	import { addDays, DATE_RE, fmt, parseYmd, startOfWeek, ymd } from '#lib/dates.js';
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
	// Events arrive sorted by date, time, so consecutive grouping is enough.
	const groups = $derived.by(() => {
		const g: { date: string; items: CalendarEvent[] }[] = [];
		for (const ev of data.events) {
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
		<h1 class="text-2xl font-bold">Events</h1>
		<p class="text-base-content/60">
			{data.events.length} {data.events.length === 1 ? 'event' : 'events'} · {upcoming} upcoming
		</p>
	</header>

	<form class="card border border-base-300 bg-base-100 shadow-sm" onsubmit={add}>
		<div class="card-body flex-row flex-wrap items-center gap-2 p-4">
			<input bind:this={titleInput} bind:value={title} class="input min-w-48 flex-1" placeholder="New event…"
				aria-label="Event title" required maxlength="500" />
			<input type="date" bind:value={date} class="input w-auto" aria-label="Date" required />
			<input type="time" bind:value={time} class="input w-auto" aria-label="Time (optional, blank = all day)"
				title="Time (optional — blank = all day)" />
			<button class="btn btn-primary">
				<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
					class="size-4" aria-hidden="true"><path stroke-linecap="round" d="M12 5v14M5 12h14" /></svg>
				Add
			</button>
		</div>
	</form>

	{#if error}
		<div role="alert" class="alert alert-error"><span>{error}</span></div>
	{/if}

	<div class="flex flex-wrap items-center gap-3" data-sveltekit-noscroll data-sveltekit-keepfocus>
		<div role="tablist" class="tabs tabs-box tabs-sm">
			{#each VIEWS as v}
				<a role="tab" class="tab" class:tab-active={view === v} aria-selected={view === v}
					href={href(v, v === 'list' ? undefined : cursor)}>
					{v[0].toUpperCase() + v.slice(1)}
				</a>
			{/each}
		</div>
		{#if view !== 'list'}
			<h2 class="order-last w-full text-lg font-semibold sm:order-none sm:w-auto sm:flex-1 sm:text-center">{calTitle}</h2>
			<div class="join ml-auto sm:ml-0">
				<a class="btn join-item btn-sm" href={href(view, step(-1))} aria-label="Previous">
					<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
						class="size-4" aria-hidden="true"><path stroke-linecap="round" stroke-linejoin="round" d="m15 18-6-6 6-6" /></svg>
				</a>
				<a class="btn join-item btn-sm" href={href(view)}>Today</a>
				<a class="btn join-item btn-sm" href={href(view, step(1))} aria-label="Next">
					<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
						class="size-4" aria-hidden="true"><path stroke-linecap="round" stroke-linejoin="round" d="m9 18 6-6-6-6" /></svg>
				</a>
			</div>
		{/if}
	</div>

	{#if view === 'list'}
		<div class="card border border-base-300 bg-base-100 shadow-sm">
			{#each groups as g (g.date)}
				<section class:opacity-50={g.date < today}>
					<h3 class="flex items-center gap-2 border-b border-base-300 bg-base-200/60 px-4 py-2 text-sm font-semibold
						first:rounded-t-box">
						{fmt(parseYmd(g.date), { weekday: 'long', month: 'long', day: 'numeric', year: 'numeric' })}
						{#if g.date === today}<span class="badge badge-primary badge-sm">Today</span>{/if}
					</h3>
					<ul>
						{#each g.items as ev (ev.id)}
							<li class="flex flex-wrap items-center gap-1 border-b border-base-300 px-2 py-1 sm:flex-nowrap">
								<input type="date" class="input input-ghost input-sm w-36" value={ev.date} aria-label="Date"
									onchange={(e) => editRequired(ev, 'date', e.currentTarget)} />
								<input type="time" class="input input-ghost input-sm w-28" value={ev.time?.slice(0, 5) ?? ''}
									aria-label="Time" onchange={(e) => patch(ev, { time: e.currentTarget.value || null })} />
								{#if !ev.time}<span class="badge badge-soft badge-sm shrink-0">All day</span>{/if}
								<input class="input input-ghost input-sm min-w-40 flex-1" value={ev.title} maxlength="500"
									aria-label="Title" onchange={(e) => editRequired(ev, 'title', e.currentTarget)} />
								<button class="btn btn-ghost btn-sm btn-square text-base-content/60 hover:text-error"
									aria-label="Delete {ev.title}" title="Delete" onclick={() => remove(ev)}>
									<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor"
										stroke-width="2" class="size-4" aria-hidden="true"><path stroke-linecap="round" stroke-linejoin="round"
										d="M3 6h18M8 6V4h8v2m-9 0 1 14h8l1-14" /></svg>
								</button>
							</li>
						{/each}
					</ul>
				</section>
			{:else}
				<div class="card-body items-center py-12 text-center text-base-content/60">
					<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"
						class="size-10 opacity-50" aria-hidden="true"><rect x="3" y="5" width="18" height="16" rx="2" />
						<path stroke-linecap="round" d="M3 10h18M8 3v4m8-4v4" /></svg>
					<p>No events yet. Add one above.</p>
				</div>
			{/each}
		</div>
	{:else}
		<Calendar events={data.events} mode={view} {cursor} onpick={pickDay}
			ondelete={(ev) => confirm(`Delete "${ev.title}"?`) && remove(ev)} />
	{/if}
</div>
