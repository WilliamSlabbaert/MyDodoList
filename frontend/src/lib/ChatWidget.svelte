<script lang="ts">
	import { tick } from 'svelte';

	type Message = { id: number; from: 'user' | 'bot'; text: string };

	let open = $state(false);
	let draft = $state('');
	let typing = $state(false);
	let messages = $state<Message[]>([
		{ id: 0, from: 'bot', text: "Hi! I'm Dodo, your assistant. Ask me about your tasks and events." }
	]);
	let nextId = 1;
	let scroller: HTMLDivElement | undefined = $state();
	let input: HTMLInputElement | undefined = $state();

	// ponytail: canned placeholder; swap this one function for the real API call when the backend has one
	async function reply(_text: string): Promise<string> {
		await new Promise((r) => setTimeout(r, 700));
		return "I'm not connected yet — AI support is coming soon.";
	}

	async function scrollDown() {
		await tick();
		scroller?.scrollTo({ top: scroller.scrollHeight, behavior: 'smooth' });
	}

	async function send(e: SubmitEvent) {
		e.preventDefault();
		const text = draft.trim();
		if (!text || typing) return;
		messages.push({ id: nextId++, from: 'user', text });
		draft = '';
		typing = true;
		scrollDown();
		const answer = await reply(text);
		typing = false;
		messages.push({ id: nextId++, from: 'bot', text: answer });
		scrollDown();
	}

	async function toggle() {
		open = !open;
		if (open) {
			await tick();
			input?.focus();
			scrollDown();
		}
	}
</script>

<svelte:window onkeydown={(e) => e.key === 'Escape' && open && (open = false)} />

{#snippet icon(d: string, cls = 'size-5')}
	<svg class={cls} viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
		stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path {d} /></svg>
{/snippet}

<div class="fixed right-4 bottom-4 z-30 flex flex-col items-end gap-3">
	{#if open}
		<section id="chat-panel" aria-label="Chat with Dodo"
			class="card flex h-[min(32rem,calc(100dvh-7rem))] w-[min(24rem,calc(100vw-2rem))] flex-col overflow-hidden border border-base-300 bg-base-100 shadow-xl">
			<header class="flex items-center gap-3 bg-primary px-4 py-3 text-primary-content">
				<div class="avatar avatar-placeholder">
					<div class="w-9 rounded-full bg-primary-content/20">
						{@render icon('M12 8V4H8M4 12a8 8 0 0 1 16 0v4a2 2 0 0 1-2 2h-1M7 18H6a2 2 0 0 1-2-2v-4M9 13h.01M15 13h.01')}
					</div>
				</div>
				<div class="flex-1">
					<h2 class="font-semibold leading-tight">Dodo</h2>
					<p class="text-xs opacity-80">Assistant · preview</p>
				</div>
				<button class="btn btn-ghost btn-sm btn-square text-primary-content" aria-label="Close chat" onclick={toggle}>
					{@render icon('M18 6L6 18M6 6l12 12')}
				</button>
			</header>

			<div bind:this={scroller} class="flex-1 space-y-1 overflow-y-auto p-3" aria-live="polite">
				{#each messages as m (m.id)}
					<div class="chat {m.from === 'user' ? 'chat-end' : 'chat-start'}">
						<div class="chat-bubble text-sm {m.from === 'user' ? 'chat-bubble-primary' : ''}">{m.text}</div>
					</div>
				{/each}
				{#if typing}
					<div class="chat chat-start">
						<div class="chat-bubble"><span class="loading loading-dots loading-sm" aria-label="Dodo is typing"></span></div>
					</div>
				{/if}
			</div>

			<form class="flex gap-2 border-t border-base-300 p-3" onsubmit={send}>
				<input bind:this={input} bind:value={draft} class="input input-sm flex-1" placeholder="Type a message…"
					aria-label="Message" maxlength="2000" autocomplete="off" />
				<button class="btn btn-primary btn-sm btn-square" aria-label="Send" disabled={!draft.trim() || typing}>
					{@render icon('M22 2L11 13M22 2l-7 20-4-9-9-4 20-7z', 'size-4')}
				</button>
			</form>
		</section>
	{/if}

	<button class="btn btn-primary btn-circle btn-lg shadow-lg" onclick={toggle}
		aria-label={open ? 'Close chat' : 'Open chat'} aria-expanded={open} aria-controls="chat-panel">
		{#if open}
			{@render icon('M6 9l6 6 6-6', 'size-6')}
		{:else}
			{@render icon('M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z', 'size-6')}
		{/if}
	</button>
</div>
