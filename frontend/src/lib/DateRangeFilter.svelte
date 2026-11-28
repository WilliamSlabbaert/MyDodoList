<script lang="ts">
	// From/To date filter. Both empty = no filter. Bind `from` and `to` (YYYY-MM-DD strings).
	let { from = $bindable(''), to = $bindable('') }: { from?: string; to?: string } = $props();
</script>

<div class="flex flex-wrap items-center gap-2" role="group" aria-label="Filter by date range">
	<span class="sys-label">Date range</span>
	<input type="date" class="sys-input sys-mono min-h-9 w-40" bind:value={from} max={to || undefined} aria-label="From date" />
	<span class="sys-muted" aria-hidden="true">–</span>
	<input type="date" class="sys-input sys-mono min-h-9 w-40" bind:value={to} min={from || undefined} aria-label="To date" />
	{#if from || to}
		<button type="button" class="sys-btn sys-btn--ghost sys-btn--sm" onclick={() => (from = to = '')}>Clear</button>
	{/if}
</div>
