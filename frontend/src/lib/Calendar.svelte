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
</script>

<div class="card overflow-hidden border border-base-300 bg-base-100 shadow-sm">
	<div class="grid grid-cols-7 gap-px bg-base-300">
		{#each days.slice(0, 7) as d (d.getDay())}
			<div class="bg-base-200 px-1 py-2 text-center text-xs font-semibold uppercase tracking-wide text-base-content/60">
				{fmt(d, { weekday: 'short' })}
			</div>
		{/each}
		{#each days as d (ymd(d))}
			{@const key = ymd(d)}
			{@const other = mode === 'month' && d.getMonth() !== cursor.getMonth()}
			<div class="flex min-w-0 flex-col gap-1 p-1 sm:p-1.5 {mode === 'week' ? 'min-h-64 sm:min-h-96' : 'min-h-20 sm:min-h-28'}
				{other ? 'bg-base-200/50' : 'bg-base-100'}">
				<button
					class="grid size-7 place-items-center self-center rounded-full text-sm transition-colors sm:self-start
						{key === today ? 'bg-primary font-semibold text-primary-content' : 'hover:bg-base-200'}
						{other ? 'text-base-content/40' : ''}"
					title="Add event on {key}" aria-label="Add event on {key}" onclick={() => onpick(key)}>
					{d.getDate()}
				</button>
				<!-- Below sm, month chips collapse to dots so the grid stays readable. -->
				<div class="flex flex-wrap justify-center gap-1 {mode === 'week' ? 'flex-col flex-nowrap' : 'sm:flex-col sm:flex-nowrap'}"
					class:opacity-60={other}>
					{#each byDate[key] ?? [] as ev (ev.id)}
						<button
							class="group flex min-w-0 items-center gap-1 rounded-md text-left text-xs transition-colors
								sm:bg-primary/15 sm:px-1.5 sm:py-0.5 sm:text-primary sm:hover:bg-error/15 sm:hover:text-error
								{mode === 'week' ? 'bg-primary/15 px-1 py-0.5 text-primary hover:bg-error/15 hover:text-error' : ''}"
							title="{label(ev)} — click to delete" aria-label="{label(ev)} — delete" onclick={() => ondelete(ev)}>
							<span class="size-2 shrink-0 rounded-full bg-primary group-hover:bg-error sm:size-1.5 {mode === 'week' ? 'hidden sm:block' : ''}"></span>
							<span class="min-w-0 truncate {mode === 'week' ? '' : 'hidden sm:block'}">
								{#if ev.time}<span class="font-semibold">{hhmm(ev.time)}</span>{/if}
								{ev.title}
							</span>
						</button>
					{/each}
				</div>
			</div>
		{/each}
	</div>
</div>
