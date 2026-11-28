<script lang="ts">
	// From/To date filter. Both empty = no filter. Bind `from` and `to` (YYYY-MM-DD strings).
	import DateInput from '#lib/DateInput.svelte';

	let { from = $bindable(''), to = $bindable('') }: { from?: string; to?: string } = $props();
</script>

<div class="flex flex-wrap items-center gap-2" role="group" aria-label="Filter by date range">
	<span class="sys-label">Date range</span>
	<DateInput bind:value={from} label="From date" max={to || undefined} compact class="w-40" />
	<span class="sys-muted" aria-hidden="true">–</span>
	<DateInput bind:value={to} label="To date" min={from || undefined} compact class="w-40" />
	{#if from || to}
		<button type="button" class="sys-btn sys-btn--ghost sys-btn--sm" onclick={() => (from = to = '')}>Clear</button>
	{/if}
</div>
