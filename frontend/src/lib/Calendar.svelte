<script lang="ts">
	import { addDays, dmy, fmt, startOfWeek, ymd, type LocalEvent } from '#lib/dates.js';

	type Props = {
		events: LocalEvent[]; // already in the viewer's local date/time, sorted by date then time
		mode: 'day' | 'week' | 'month';
		cursor: Date;
		onpick: (date: string) => void; // day number clicked
		onselect: (ev: LocalEvent) => void; // event chip clicked
	};
	let { events, mode, cursor, onpick, onselect }: Props = $props();

	const today = ymd(new Date());
	const start = $derived(
		mode === 'day'
			? new Date(cursor.getFullYear(), cursor.getMonth(), cursor.getDate())
			: startOfWeek(mode === 'month' ? new Date(cursor.getFullYear(), cursor.getMonth(), 1) : cursor)
	);
	// ponytail: month view is always 6 weeks; trim to the needed rows if the blank trailing week bothers anyone
	const days = $derived(Array.from({ length: mode === 'month' ? 42 : mode === 'week' ? 7 : 1 }, (_, i) => addDays(start, i)));
	const byDate = $derived.by(() => {
		const m: Record<string, LocalEvent[]> = {};
		for (const ev of events) (m[ev.date] ??= []).push(ev);
		return m;
	});
	const label = (ev: LocalEvent) => (ev.time ? ev.time + ' ' : '') + ev.title;
	const head = (d: Date) =>
		mode === 'day' ? fmt(d, { weekday: 'long' })
		: mode === 'week' ? `${fmt(d, { weekday: 'short' })} ${dmy(ymd(d)).slice(0, 5)}`
		: fmt(d, { weekday: 'short' });
	const height = $derived(mode === 'month' ? 'min-h-20 sm:min-h-28' : mode === 'week' ? 'min-h-14 sm:min-h-96' : 'min-h-64');
	// Below sm, month chips collapse to dots so the grid stays readable (a 16px tap target around a 7px dot),
	// and the week stacks its days as rows (weekday shown in the cell instead of the header).
	const dot = $derived(mode === 'month' ? 'max-sm:size-4 max-sm:p-0 max-sm:border-0 max-sm:rounded-full max-sm:bg-transparent max-sm:bg-[radial-gradient(circle,var(--color-primary)_3.5px,transparent_4px)] max-sm:hover:bg-[radial-gradient(circle,var(--color-error)_3.5px,transparent_4px)]' : '');
	const stacked = $derived(mode === 'week');
</script>

<div class="sys-window sys-window--plain overflow-hidden p-0">
	<div class="sys-cal-grid border-0" class:grid-cols-1={mode === 'day'} class:max-sm:grid-cols-1={stacked}>
		{#each days.slice(0, mode === 'day' ? 1 : 7) as d (d.getDay())}
			<div class="sys-cal-head" class:max-sm:hidden={stacked}>{head(d)}</div>
		{/each}
		{#each days as d (ymd(d))}
			{@const key = ymd(d)}
			{@const items = byDate[key] ?? []}
			<div class="sys-cal-cell {height}"
				class:sys-cal-cell--today={key === today}
				class:sys-cal-cell--other={mode === 'month' && d.getMonth() !== cursor.getMonth()}>
				<button class="sys-cal-day self-start px-1 min-h-8 min-w-8 hover:text-primary" title="Add event on {dmy(key)}"
					aria-label="Add event on {dmy(key)}" onclick={() => onpick(key)}>
					{#if stacked}<span class="sm:hidden">{fmt(d, { weekday: 'short' })}&nbsp;</span>{/if}{d.getDate()}</button>
				<div class="flex min-w-0 flex-col gap-0.5 {mode === 'month' ? 'max-sm:flex-row max-sm:flex-wrap max-sm:justify-center max-sm:gap-0.5' : ''}">
					{#each items as ev (ev.id)}
						<button class="sys-cal-event cursor-pointer text-left transition-colors hover:border-primary hover:text-primary {dot}"
							class:py-1={mode === 'day'} class:max-sm:py-1={stacked} class:whitespace-normal={mode !== 'month'} class:text-sm={mode === 'day'} aria-haspopup="dialog"
							title="{label(ev)} — show details" aria-label="{label(ev)} — show details" onclick={() => onselect(ev)}>
							<span class={mode === 'month' ? 'max-sm:sr-only' : ''}>
								{#if ev.time}<span class="sys-mono">{ev.time}</span>{:else if mode === 'day'}<span class="sys-muted">All day</span>{/if}
								{ev.title}
							</span>
						</button>
					{/each}
					{#if mode === 'day' && !items.length}<p class="sys-muted px-1 py-2 text-sm">No events on this day.</p>{/if}
				</div>
			</div>
		{/each}
	</div>
</div>
