<script lang="ts">
	import type { CalendarEvent } from '#lib/api.js';
	import { addDays, fmt, hhmm, startOfWeek, ymd } from '#lib/dates.js';

	type Props = {
		events: CalendarEvent[];
		mode: 'month' | 'week';
		cursor: Date;
		onpick: (date: string) => void;
		ondelete: (ev: CalendarEvent) => void;
	};
	let { events, mode, cursor, onpick, ondelete }: Props = $props();

	const today = ymd(new Date());
	const start = $derived(startOfWeek(mode === 'month' ? new Date(cursor.getFullYear(), cursor.getMonth(), 1) : cursor));
	// ponytail: month view is always 6 weeks; trim to the needed rows if the blank trailing week bothers anyone
	const days = $derived(Array.from({ length: mode === 'month' ? 42 : 7 }, (_, i) => addDays(start, i)));
	const byDate = $derived.by(() => {
		const m: Record<string, CalendarEvent[]> = {};
		for (const ev of events) (m[ev.date] ??= []).push(ev); // events arrive sorted by date, time
		return m;
	});
	const label = (ev: CalendarEvent) => (ev.time ? hhmm(ev.time) + ' ' : '') + ev.title;
	// Below sm, month chips collapse to dots so the grid stays readable.
	const dot = $derived(mode === 'month' ? 'max-sm:size-2 max-sm:p-0 max-sm:border-0 max-sm:rounded-full max-sm:bg-primary max-sm:hover:bg-error' : '');
</script>

<div class="sys-window sys-window--plain overflow-hidden p-0">
	<div class="sys-cal-grid border-0">
		{#each days.slice(0, 7) as d (d.getDay())}
			<div class="sys-cal-head">{fmt(d, mode === 'week' ? { weekday: 'short', day: 'numeric' } : { weekday: 'short' })}</div>
		{/each}
		{#each days as d (ymd(d))}
			{@const key = ymd(d)}
			<div class="sys-cal-cell {mode === 'week' ? 'min-h-64 sm:min-h-96' : 'min-h-20 sm:min-h-28'}"
				class:sys-cal-cell--today={key === today}
				class:sys-cal-cell--other={mode === 'month' && d.getMonth() !== cursor.getMonth()}>
				<button class="sys-cal-day self-start px-1 hover:text-primary" title="Add event on {key}"
					aria-label="Add event on {key}" onclick={() => onpick(key)}>{d.getDate()}</button>
				<div class="flex min-w-0 flex-col gap-0.5 {mode === 'month' ? 'max-sm:flex-row max-sm:flex-wrap max-sm:justify-center max-sm:gap-1' : ''}">
					{#each byDate[key] ?? [] as ev (ev.id)}
						<button class="sys-cal-event text-left transition-colors hover:border-error hover:text-error {dot}"
							title="{label(ev)} — click to delete" aria-label="{label(ev)} — delete" onclick={() => ondelete(ev)}>
							<span class={mode === 'month' ? 'max-sm:sr-only' : ''}>
								{#if ev.time}<span class="sys-mono">{hhmm(ev.time)}</span>{/if}
								{ev.title}
							</span>
						</button>
					{/each}
				</div>
			</div>
		{/each}
	</div>
</div>
