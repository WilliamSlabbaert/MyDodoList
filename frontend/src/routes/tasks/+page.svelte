<script lang="ts">
	import { act, tasks, type Task } from '#lib/api.js';
	import { dmy, inRange, ymd } from '#lib/dates.js';
	import DateInput from '#lib/DateInput.svelte';
	import DateRangeFilter from '#lib/DateRangeFilter.svelte';
	import Icon from '#lib/Icon.svelte';
	import Modal from '#lib/Modal.svelte';
	import TaskDetails from '#lib/TaskDetails.svelte';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	let title = $state('');
	let due = $state('');
	let toggleError = $state(''); // a failed checkbox toggle in the lists
	let adding = $state(false); // the "New task" popup
	let addError = $state('');
	let selected = $state<Task | null>(null); // the task shown in the details popup
	const today = ymd(new Date());

	const openTasks = $derived(data.tasks.filter((t) => !t.done));
	const doneTasks = $derived(data.tasks.filter((t) => t.done));
	const overdueCount = $derived(openTasks.filter((t) => t.due && t.due < today).length);
	const pct = $derived(data.tasks.length ? Math.round((doneTasks.length / data.tasks.length) * 100) : 0);

	// Date-range filter (by due date) applies to the lists only; the stats above stay an overview of everything.
	let from = $state('');
	let to = $state('');
	const filtering = $derived(!!(from || to));
	const openShown = $derived(openTasks.filter((t) => inRange(t.due, from, to)));
	const doneShown = $derived(doneTasks.filter((t) => inRange(t.due, from, to)));

	function openAdd() {
		title = due = addError = '';
		adding = true;
	}

	async function add(e: SubmitEvent) {
		e.preventDefault();
		if (!title.trim()) return;
		addError = await act(tasks.create({ title: title.trim(), due: due || null }));
		if (!addError) adding = false;
	}

	// The checkbox stays in the row for a quick toggle; everything else is edited in the details popup.
	const toggleDone = async (t: Task) => (toggleError = await act(tasks.update(t.id, { done: !t.done })));
</script>

{#snippet row(t: Task)}
	{@const overdue = !t.done && !!t.due && t.due < today}
	<li class="sys-row gap-2 py-0 pr-2 pl-0" class:sys-row--done={t.done} class:sys-row--overdue={overdue}>
		<!-- The label stretches the checkbox's hit area to the row height for touch. -->
		<label class="flex cursor-pointer items-center self-stretch pr-1 pl-4">
			<input type="checkbox" class="sys-checkbox" checked={t.done}
				onchange={() => toggleDone(t)} aria-label="Mark “{t.title}” done" />
		</label>
		<button type="button" class="flex min-w-0 flex-1 cursor-pointer items-center gap-2 py-2.5 text-left"
			aria-haspopup="dialog" aria-label="Show details for “{t.title}”" onclick={() => (selected = t)}>
			<span class="sys-row__text min-w-0 flex-1 truncate">{t.title}</span>
			{#if overdue}<span class="sys-badge sys-badge--alert">Overdue</span>{/if}
			<span class="sys-mono shrink-0 text-sm" class:text-error={overdue} class:sys-muted={!t.due}>
				{t.due ? dmy(t.due) : 'No date'}
			</span>
			<Icon name="chevron-right" class="sys-muted size-4 shrink-0" />
		</button>
	</li>
{/snippet}

{#snippet stat(label: string, value: number, cls = '')}
	<div>
		<p class="sys-label">{label}</p>
		<p class="sys-mono text-2xl {cls}">{value}</p>
	</div>
{/snippet}

<div class="mx-auto max-w-5xl space-y-6 p-4 lg:p-8">
	<header class="flex flex-wrap items-end justify-between gap-3">
		<div>
			<h1 class="sys-page-title">Tasks</h1>
			<p class="sys-page-sub">
				{openTasks.length} open{#if overdueCount}, {overdueCount} overdue{/if} · {doneTasks.length} done
			</p>
		</div>
		<button type="button" class="sys-btn sys-btn--primary" onclick={openAdd}>
			<Icon name="plus" class="size-4" />New task
		</button>
	</header>

	<section class="sys-window sys-window--plain flex flex-wrap items-center gap-x-8 gap-y-3" aria-label="Task progress">
		{@render stat('Open', openTasks.length)}
		{@render stat('Overdue', overdueCount, overdueCount ? 'text-error' : '')}
		{@render stat('Done', doneTasks.length, 'text-success')}
		<div class="min-w-48 flex-1">
			<div class="flex items-baseline justify-between">
				<span class="sys-label">Completion</span>
				<span class="sys-mono text-sm">{pct}%</span>
			</div>
			<div class="sys-progress mt-1" style:--value="{pct}%" role="progressbar" aria-label="Completion"
				aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}><span></span></div>
		</div>
	</section>

	<Modal bind:open={adding} title="New task">
		<form class="flex flex-col gap-4" onsubmit={add}>
			<label class="flex flex-col gap-1">
				<span class="sys-label">Title</span>
				<input class="sys-input" bind:value={title} placeholder="What needs doing?" required maxlength="500" />
			</label>
			<div class="flex flex-col gap-1">
				<span class="sys-label">Due date (optional)</span>
				<DateInput bind:value={due} label="Due date (optional)" class="w-44" />
			</div>
			{#if addError}<p class="text-sm text-error" role="alert">{addError}</p>{/if}
			<div class="flex justify-end gap-2">
				<button type="button" class="sys-btn sys-btn--ghost" onclick={() => (adding = false)}>Cancel</button>
				<button class="sys-btn sys-btn--primary">Add task</button>
			</div>
		</form>
	</Modal>

	<TaskDetails bind:task={selected} />

	{#if toggleError}
		<div role="alert" class="sys-alert sys-alert--error"><strong class="sys-label text-error">Error</strong>{toggleError}</div>
	{/if}

	{#if data.tasks.length === 0}
		<section class="sys-window sys-window--plain py-10 text-center">
			<p class="font-medium">No tasks yet.</p>
			<p class="sys-muted">Use <strong>New task</strong> above, or ask Dodo.</p>
		</section>
	{:else}
		<DateRangeFilter bind:from bind:to />

		<section class="sys-window sys-window--plain p-0">
			<h2 class="sys-title m-0 px-4 pt-3">Open <span class="sys-mono sys-muted font-normal">{openShown.length}</span></h2>
			{#if openShown.length}
				<ul>{#each openShown as t (t.id)}{@render row(t)}{/each}</ul>
			{:else}
				<p class="sys-muted px-4 py-6 text-center">{filtering ? 'No open tasks due in this date range.' : 'All caught up.'}</p>
			{/if}
		</section>

		{#if doneShown.length}
			<section class="sys-window sys-window--plain sys-tone-success p-0">
				<h2 class="sys-title m-0 px-4 pt-3">Completed <span class="sys-mono sys-muted font-normal">{doneShown.length}</span></h2>
				<ul>{#each doneShown as t (t.id)}{@render row(t)}{/each}</ul>
			</section>
		{/if}
	{/if}
</div>
