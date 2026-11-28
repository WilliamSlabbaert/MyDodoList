<script lang="ts">
	// From/To date filter. Both empty = no filter. Bind `from` and `to` (YYYY-MM-DD strings).
	import DateInput from '#lib/DateInput.svelte';

	let { from = $bindable(''), to = $bindable('') }: { from?: string; to?: string } = $props();
</script>

<div class="flex flex-wrap items-center gap-2" role="group" aria-label="Filter by date range">
	<!-- Phone: label on its own line, then From – To sharing the row. -->
	<span class="sys-label basis-full sm:basis-auto">Date range</span>
	<DateInput bind:value={from} label="From date" max={to || undefined} compact class="min-w-0 flex-1 sm:w-40 sm:flex-none" />
	<span class="sys-muted" aria-hidden="true">–</span>
	<DateInput bind:value={to} label="To date" min={from || undefined} compact class="min-w-0 flex-1 sm:w-40 sm:flex-none" />
	{#if from || to}
		<button type="button" class="sys-btn sys-btn--ghost sys-btn--sm" onclick={() => (from = to = '')}>Clear</button>
	{/if}
</div>
