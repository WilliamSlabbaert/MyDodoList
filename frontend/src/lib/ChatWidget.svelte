<script lang="ts">
	import { tick } from 'svelte';
	import { fly } from 'svelte/transition';
	import logo from '#lib/assets/dodo-logo.png';
	import Icon from '#lib/Icon.svelte';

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

<div class="fixed right-4 bottom-4 z-30 flex flex-col items-end gap-3">
	{#if open}
		<section id="chat-panel" aria-label="Chat with Dodo" transition:fly={{ y: 8, duration: matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : 150 }}
			class="sys-window flex h-[min(32rem,calc(100dvh-7rem))] w-[min(24rem,calc(100vw-2rem))] flex-col p-0">
			<header class="flex items-center gap-3 border-b border-(--sys-line) px-3 py-2">
				<img src={logo} alt="" class="size-8 object-contain" />
				<div class="flex-1">
					<h2 class="text-base leading-tight font-semibold">Dodo</h2>
					<p class="sys-muted text-xs">Assistant · preview</p>
				</div>
				<button class="sys-btn sys-btn--ghost sys-btn--sm sys-btn--square" aria-label="Close chat" onclick={toggle}>
					<Icon name="close" class="size-4" />
				</button>
			</header>

			<div bind:this={scroller} class="flex flex-1 flex-col gap-3 overflow-y-auto p-3" aria-live="polite">
				{#each messages as m (m.id)}
					{#if m.from === 'bot'}
						<div class="max-w-[85%] self-start">
							<p class="sys-muted mb-1 text-xs">Dodo</p>
							<div class="sys-chat-bubble sys-chat-bubble--bot max-w-none">{m.text}</div>
						</div>
					{:else}
						<div class="sys-chat-bubble sys-chat-bubble--user">{m.text}</div>
					{/if}
				{/each}
				{#if typing}
					<div class="sys-chat-bubble sys-chat-bubble--bot">
						<span class="loading loading-dots loading-sm" aria-label="Dodo is typing"></span>
					</div>
				{/if}
			</div>

			<form class="flex gap-2 border-t border-(--sys-line) p-3" onsubmit={send}>
				<input bind:this={input} bind:value={draft} class="sys-input min-h-9 flex-1" placeholder="Type a message…"
					aria-label="Message" maxlength="2000" autocomplete="off" />
				<button class="sys-btn sys-btn--primary sys-btn--square min-h-9 min-w-9" aria-label="Send"
					disabled={!draft.trim() || typing}>
					<Icon name="send" class="size-4" />
				</button>
			</form>
		</section>
	{/if}

	<div class="sys-glow-wrap">
		<button class="sys-btn sys-btn--primary sys-btn--square size-14" onclick={toggle}
			aria-label={open ? 'Close chat' : 'Open chat'} aria-expanded={open} aria-controls="chat-panel">
			<Icon name={open ? 'chevron-down' : 'chat'} class="size-6" />
		</button>
	</div>
</div>
