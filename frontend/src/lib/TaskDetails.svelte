<script lang="ts">
	// Details popup for one task: view and edit title / due date / status, or delete it.
	// Open it by setting `task`; it sets `task = null` when it closes.
	import { act, tasks, type Task } from '#lib/api.js';
	import { dmy, ymd } from '#lib/dates.js';
	import DateInput from '#lib/DateInput.svelte';
	import Modal from '#lib/Modal.svelte';

	let { task = $bindable(null) }: { task: Task | null } = $props();

	let title = $state('');
	let due = $state('');
	let done = $state(false);
	let error = $state('');
	let confirmingDelete = $state(false);
	const today = ymd(new Date());
	const overdue = $derived(!done && !!due && due < today);

	// Load the clicked task into the form each time the popup opens.
	$effect(() => {
		if (!task) return;
		title = task.title;
		due = task.due ?? '';
		done = task.done;
		error = '';
		confirmingDelete = false;
	});

	async function save(e: SubmitEvent) {
		e.preventDefault();
		if (!task || !title.trim()) return;
		const changes: Partial<Omit<Task, 'id'>> = {};
		if (title.trim() !== task.title) changes.title = title.trim();
		if ((due || null) !== task.due) changes.due = due || null;
		if (done !== task.done) changes.done = done;
		if (Object.keys(changes).length) {
			error = await act(tasks.update(task.id, changes));
			if (error) return;
		}
		task = null;
	}

	async function remove() {
		if (!task) return;
		if (!confirmingDelete) {
			confirmingDelete = true; // second click confirms
			return;
		}
		error = await act(tasks.remove(task.id));
		if (!error) task = null;
	}
</script>

<Modal bind:open={() => task !== null, (v) => { if (!v) task = null; }} title="Task details">
	<form class="flex flex-col gap-4" onsubmit={save}>
		<label class="flex flex-col gap-1">
			<span class="sys-label">Title</span>
			<input class="sys-input" bind:value={title} required maxlength="500" />
		</label>
		<div class="flex flex-col gap-1">
			<span class="sys-label">Due date (optional)</span>
			<DateInput bind:value={due} label="Due date (optional)" class="w-44" />
			{#if overdue}<span class="text-xs text-error">Overdue since {dmy(due)}</span>{/if}
		</div>
		<label class="flex items-center gap-2">
			<input type="checkbox" class="sys-checkbox" bind:checked={done} />
			<span>Completed</span>
		</label>
		{#if error}<p class="text-sm text-error" role="alert">{error}</p>{/if}
		<div class="flex flex-wrap items-center justify-between gap-2">
			<button type="button" class="sys-btn sys-btn--ghost sys-btn--danger" onclick={remove}>
				{confirmingDelete ? 'Click again to delete' : 'Delete'}
			</button>
			<div class="flex gap-2">
				<button type="button" class="sys-btn sys-btn--ghost" onclick={() => (task = null)}>Cancel</button>
				<button class="sys-btn sys-btn--primary">Save</button>
			</div>
		</div>
	</form>
</Modal>
