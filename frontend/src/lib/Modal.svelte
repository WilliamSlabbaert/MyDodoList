<script lang="ts">
	// Popup built on the native <dialog>: focus stays inside while open, Esc closes, the page behind is inert.
	import { tick, type Snippet } from 'svelte';
	import Icon from '#lib/Icon.svelte';

	let { open = $bindable(false), title, children }: { open?: boolean; title: string; children: Snippet } = $props();
	let dialog: HTMLDialogElement | undefined = $state();

	$effect(() => {
		if (!dialog) return;
		if (open && !dialog.open) {
			dialog.showModal();
			// Start in the first field rather than on the close button.
			tick().then(() => dialog?.querySelector<HTMLElement>('input:not([type=hidden]):not([tabindex="-1"])')?.focus());
		} else if (!open && dialog.open) {
			dialog.close();
		}
	});
</script>

<!-- Clicking the dimmed backdrop (the dialog element itself, outside the content box) closes it. -->
<dialog bind:this={dialog} aria-label={title} onclose={() => (open = false)}
	onclick={(e) => e.target === dialog && (open = false)}
	class="sys-window m-auto w-[min(32rem,calc(100vw-2rem))] p-0 backdrop:bg-black/60">
	<header class="flex items-center justify-between gap-3 border-b border-(--sys-line) px-5 py-3">
		<h2 class="text-base font-semibold">{title}</h2>
		<button type="button" class="sys-btn sys-btn--ghost sys-btn--sm sys-btn--square" aria-label="Close"
			onclick={() => (open = false)}>
			<Icon name="close" class="size-4" />
		</button>
	</header>
	<div class="p-5">{@render children()}</div>
</dialog>
