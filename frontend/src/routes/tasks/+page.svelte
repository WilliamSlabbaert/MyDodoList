<script lang="ts">
	import { act, tasks, type Task } from '#lib/api.js';
	import { ymd } from '#lib/dates.js';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	let title = $state('');
	let due = $state('');
	let error = $state('');
	const today = ymd(new Date());

	const open = $derived(data.tasks.filter((t) => !t.done));
	const done = $derived(data.tasks.filter((t) => t.done));
	const overdueCount = $derived(open.filter((t) => t.due && t.due < today).length);

	async function add(e: SubmitEvent) {
		e.preventDefault();
		if (!title.trim()) return;
		error = await act(tasks.create({ title: title.trim(), due: due || null }));
		if (!error) title = due = '';
	}

	const patch = async (t: Task, changes: Partial<Omit<Task, 'id'>>) => (error = await act(tasks.update(t.id, changes)));

	function editTitle(t: Task, el: HTMLInputElement) {
		const v = el.value.trim();
		if (!v) el.value = t.title; // title is required; revert instead of erroring
		else if (v !== t.title) patch(t, { title: v });
	}
</script>

{#snippet row(t: Task)}
	{@const overdue = !t.done && !!t.due && t.due < today}
	<li class="group flex items-center gap-2 px-4 py-2 transition-colors hover:bg-base-200/60">
		<input type="checkbox" class="checkbox checkbox-primary checkbox-sm" checked={t.done}
			onchange={() => patch(t, { done: !t.done })} aria-label="Mark “{t.title}” done" />
		<input class="input input-ghost input-sm min-w-0 flex-1 {t.done ? 'text-base-content/50 line-through' : ''}"
			value={t.title} maxlength="500" aria-label="Title" onchange={(e) => editTitle(t, e.currentTarget)} />
		{#if overdue}<span class="badge badge-error badge-sm badge-soft">Overdue</span>{/if}
		<input type="date" class="input input-ghost input-sm w-36 shrink-0" class:text-error={overdue}
			class:opacity-50={t.done} value={t.due ?? ''} aria-label="Due date"
			onchange={(e) => patch(t, { due: e.currentTarget.value || null })} />
		<button class="btn btn-ghost btn-sm btn-square opacity-60 group-hover:opacity-100 hover:text-error"
			aria-label="Delete “{t.title}”" onclick={async () => (error = await act(tasks.remove(t.id)))}>
			<svg class="size-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
				stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
				<path d="M3 6h18M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6" />
			</svg>
		</button>
	</li>
{/snippet}

<div class="mx-auto max-w-5xl space-y-6 p-4 lg:p-8">
	<header class="flex flex-wrap items-end justify-between gap-4">
		<div>
			<h1 class="text-2xl font-bold">Tasks</h1>
			<p class="text-base-content/60">Everything you need to get done.</p>
		</div>
		<div class="flex flex-wrap gap-2">
			<span class="badge badge-primary badge-soft">{open.length} open</span>
			{#if overdueCount}<span class="badge badge-error badge-soft">{overdueCount} overdue</span>{/if}
			<span class="badge badge-ghost">{done.length} done</span>
		</div>
	</header>

	<form class="card border border-base-300 bg-base-100 shadow-sm" onsubmit={add}>
		<div class="card-body flex-row flex-wrap items-center gap-3 p-4">
			<input class="input min-w-0 flex-1 basis-60" bind:value={title} placeholder="What needs doing?"
				required maxlength="500" aria-label="New task title" />
			<input type="date" class="input w-44" bind:value={due} aria-label="Due date (optional)" />
			<button class="btn btn-primary">Add task</button>
		</div>
	</form>

	{#if error}
		<div role="alert" class="alert alert-error"><span>{error}</span></div>
	{/if}

	{#if data.tasks.length === 0}
		<div class="card border border-base-300 bg-base-100 shadow-sm">
			<div class="card-body items-center py-12 text-center">
				<p class="text-lg font-semibold">No tasks yet</p>
				<p class="text-base-content/60">Add your first task above.</p>
			</div>
		</div>
	{:else}
		<section class="card border border-base-300 bg-base-100 shadow-sm">
			<h2 class="border-b border-base-300 px-4 py-3 text-sm font-semibold text-base-content/70">
				Open <span class="text-base-content/40">· {open.length}</span>
			</h2>
			{#if open.length}
				<ul class="divide-y divide-base-300">
					{#each open as t (t.id)}{@render row(t)}{/each}
				</ul>
			{:else}
				<p class="px-4 py-6 text-center text-base-content/60">All caught up.</p>
			{/if}
		</section>

		{#if done.length}
			<section class="card border border-base-300 bg-base-100 shadow-sm">
				<h2 class="border-b border-base-300 px-4 py-3 text-sm font-semibold text-base-content/70">
					Completed <span class="text-base-content/40">· {done.length}</span>
				</h2>
				<ul class="divide-y divide-base-300">
					{#each done as t (t.id)}{@render row(t)}{/each}
				</ul>
			</section>
		{/if}
	{/if}
</div>
