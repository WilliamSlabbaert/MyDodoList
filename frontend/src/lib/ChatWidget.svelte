<script lang="ts">
	import { tick } from 'svelte';
	import { fly } from 'svelte/transition';
	import logo from '#lib/assets/dodo-logo.png';
	import Icon from '#lib/Icon.svelte';
	import { invalidateAll } from '$app/navigation';
	import { chat, type ChatAction, type ChatFileResult, type ChatTurn } from '#lib/api.js';
	import { dmy } from '#lib/dates.js';
	import { fileSize } from '#lib/files.js';
	import { renderMarkdown } from '#lib/markdown.js';

	// `local`: greeting and error notes shown in the UI but never sent to the model.
	// `files`: files sent with a user message; Dodo reads them for that one reply only.
	// `fileResults`: per file, whether Dodo could read it (filled in when the reply arrives).
	// `actions`: tasks/events Dodo created while answering, listed under its reply.
	type Message = {
		id: number; from: 'user' | 'bot'; text: string; local?: boolean;
		files?: File[]; fileResults?: ChatFileResult[]; actions?: ChatAction[];
	};
	// Sent as the message text when the user attaches files without typing anything.
	const FILES_ONLY_TEXT = 'Please have a look at the attached file(s).';

	let open = $state(false);
	let draft = $state('');
	let typing = $state(false);
	let messages = $state<Message[]>([
		{ id: 0, from: 'bot', text: "Hi! I'm Dodo, your assistant. Ask me about your tasks and events.", local: true }
	]);
	let nextId = 1;
	let scroller: HTMLDivElement | undefined = $state();
	let input: HTMLInputElement | undefined = $state();

	// Shown in a fresh chat (only the greeting so far); clicking one sends it as your message.
	const SUGGESTIONS = [
		'What do I have today?',
		"What's on my calendar this week?",
		'How many tasks are still open?',
		'Add a task to buy groceries tomorrow'
	];
	const isFresh = $derived(messages.length === 1);

	const actionLabel = (a: ChatAction) =>
		`Added ${a.type === 'task_created' ? 'task' : 'event'} “${a.title}”` +
		(a.date ? ` · ${a.type === 'task_created' ? 'due ' : ''}${dmy(a.date)}` : '') +
		(a.type === 'event_created' ? (a.time ? ` ${a.time}` : ' (all day)') : '');

	// What the model gets for one message. Earlier messages only say which files they had: the server never keeps
	// file contents, so Dodo knows a file existed but must ask for it again to read it.
	function turnFor(m: Message, isLatest: boolean): ChatTurn {
		const text = m.text || FILES_ONLY_TEXT;
		const earlierFiles = !isLatest && m.files ? `\n\n(Attached earlier: ${m.files.map((f) => f.name).join(', ')})` : '';
		return { role: m.from === 'user' ? 'user' : 'assistant', content: text + earlierFiles };
	}

	// Sends the conversation so far (minus local-only notes) to the backend, with the latest message's files.
	// ponytail: whole history each time, capped at the API's 50-message limit; summarise older turns if chats get long
	async function askDodo(latest: Message): Promise<Message> {
		let history: ChatTurn[] = messages
			.filter((m) => !m.local)
			.map((m) => turnFor(m, m === latest))
			.slice(-50);
		if (history[0]?.role === 'assistant') history = history.slice(1); // conversations must start with the user
		try {
			const { reply, actions, files } = await chat(history, latest.files ?? []);
			latest.fileResults = files;
			if (actions.length) await invalidateAll(); // Dodo added something: refresh the page's lists
			return { id: nextId++, from: 'bot', text: reply, actions };
		} catch (e) {
			return { id: nextId++, from: 'bot', text: e instanceof Error ? e.message : String(e), local: true };
		}
	}

	async function scrollDown() {
		await tick();
		scroller?.scrollTo({ top: scroller.scrollHeight, behavior: 'smooth' });
	}

	function send(e: SubmitEvent) {
		e.preventDefault();
		sendDraft();
	}

	function sendSuggestion(text: string) {
		draft = text;
		sendDraft();
	}

	async function sendDraft() {
		const text = draft.trim();
		const files = pending;
		if ((!text && !files.length) || typing) return;
		messages.push({ id: nextId++, from: 'user', text, files: files.length ? files : undefined });
		const latest = messages[messages.length - 1]; // the reactive copy, so fileResults show up when set
		draft = '';
		pending = [];
		fileError = '';
		typing = true;
		scrollDown();
		const answer = await askDodo(latest);
		typing = false;
		messages.push(answer);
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

	// ---- Attachments: picked or dropped files wait in `pending` until the next message is sent.
	const MAX_FILES = 5;
	const MAX_FILE_MB = 10;
	let pending = $state<File[]>([]);
	let fileError = $state('');
	let filePicker: HTMLInputElement | undefined = $state();

	function addFiles(list: FileList | null | undefined) {
		fileError = '';
		for (const f of list ?? []) {
			if (pending.some((p) => p.name === f.name && p.size === f.size)) continue; // already attached
			if (f.size > MAX_FILE_MB * 1024 * 1024) {
				fileError = `“${f.name}” is larger than ${MAX_FILE_MB} MB.`;
				continue;
			}
			if (pending.length >= MAX_FILES) {
				fileError = `You can attach up to ${MAX_FILES} files per message.`;
				break;
			}
			pending.push(f);
		}
		if (filePicker) filePicker.value = ''; // so picking the same file again still fires `change`
	}

	function removeFile(f: File) {
		pending = pending.filter((p) => p !== f);
		fileError = '';
	}
</script>

<svelte:window onkeydown={(e) => e.key === 'Escape' && open && (open = false)} />

<div class="fixed right-4 bottom-4 z-30 flex flex-col items-end gap-3">
	{#if open}
		<section id="chat-panel" aria-label="Chat with Dodo" transition:fly={{ y: 8, duration: matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : 150 }}
			class="sys-window flex h-[calc(100dvh-7rem)] sm:h-[min(32rem,calc(100dvh-7rem))] w-[min(24rem,calc(100vw-2rem))] flex-col p-0"
			ondragover={(e) => e.preventDefault()}
			ondrop={(e) => { e.preventDefault(); addFiles(e.dataTransfer?.files); }}>
			<header class="flex items-center gap-3 border-b border-(--sys-line) px-3 py-2">
				<img src={logo} alt="" class="size-8 object-contain" />
				<div class="flex-1">
					<h2 class="text-base leading-tight font-semibold">Dodo</h2>
					<p class="sys-muted text-xs">Assistant · preview</p>
				</div>
				<button class="sys-btn sys-btn--ghost sys-btn--sm sys-btn--square max-sm:min-h-10 max-sm:min-w-10" aria-label="Close chat" onclick={toggle}>
					<Icon name="close" class="size-4" />
				</button>
			</header>

			<div bind:this={scroller} class="flex flex-1 flex-col gap-3 overflow-y-auto p-3" aria-live="polite">
				{#each messages as m (m.id)}
					{#if m.from === 'bot'}
						<div class="max-w-[85%] self-start">
							<p class="sys-muted mb-1 text-xs">Dodo</p>
							<!-- Safe: renderMarkdown escapes raw HTML (see lib/markdown.ts). User messages stay plain text. -->
							<div class="sys-chat-bubble sys-chat-bubble--bot sys-markdown max-w-none">{@html renderMarkdown(m.text)}</div>
							{#if m.actions?.length}
								<ul class="mt-1 flex flex-col gap-0.5" aria-label="Changes Dodo made">
									{#each m.actions as a, i (i)}
										<li class="flex items-start gap-1 text-xs text-success">
											<Icon name={a.type === 'task_created' ? 'tasks' : 'events'} class="mt-px size-3.5 shrink-0" />
											<span>{actionLabel(a)}</span>
										</li>
									{/each}
								</ul>
							{/if}
						</div>
					{:else}
						<div class="sys-chat-bubble sys-chat-bubble--user whitespace-normal">
							{#if m.text}<p class="whitespace-pre-wrap">{m.text}</p>{/if}
							{#if m.files}
								<ul class="flex flex-col gap-0.5 text-xs" class:mt-1={m.text} aria-label="Attached files">
									{#each m.files as f, i (f)}
										{@const result = m.fileResults?.[i]}
										<li class="flex min-w-0 flex-wrap items-center gap-1">
											<Icon name="file" class="size-3.5 shrink-0" />
											<span class="truncate">{f.name}</span>
											<span class="sys-muted shrink-0">{fileSize(f.size)}</span>
											{#if result}
												<span class="w-full text-[11px] {result.readable && !result.note ? 'sys-muted' : 'text-warning'}">
													{result.readable ? (result.note ? `Read partly: ${result.note}` : 'Read by Dodo') : `Not read: ${result.note}`}
												</span>
											{/if}
										</li>
									{/each}
								</ul>
							{/if}
						</div>
					{/if}
				{/each}
				{#if isFresh}
					<div class="flex flex-col items-start gap-1.5">
						<p class="sys-muted text-xs">Try asking:</p>
						{#each SUGGESTIONS as s (s)}
							<button type="button" class="sys-btn sys-btn--sm h-auto text-left max-sm:min-h-10 font-normal normal-case"
								onclick={() => sendSuggestion(s)}>{s}</button>
						{/each}
					</div>
				{/if}
				{#if typing}
					<div class="sys-chat-bubble sys-chat-bubble--bot">
						<span class="loading loading-dots loading-sm" aria-label="Dodo is typing"></span>
					</div>
				{/if}
			</div>

			{#if pending.length || fileError}
				<div class="flex flex-col gap-1 border-t border-(--sys-line) px-3 pt-2">
					{#if pending.length}
						<ul class="flex flex-wrap gap-1" aria-label="Files to attach">
							{#each pending as f (f)}
								<li class="flex max-w-full items-center gap-1 rounded border border-(--sys-line) bg-base-300 py-0.5 pr-0.5 pl-2 text-xs">
									<Icon name="file" class="size-3.5 shrink-0" />
									<span class="max-w-36 truncate" title={f.name}>{f.name}</span>
									<span class="sys-muted shrink-0">{fileSize(f.size)}</span>
									<button type="button" class="sys-btn sys-btn--ghost sys-btn--square min-h-5 min-w-5 p-0 max-sm:min-h-9 max-sm:min-w-9"
										aria-label="Remove {f.name}" onclick={() => removeFile(f)}>
										<Icon name="close" class="size-3" />
									</button>
								</li>
							{/each}
						</ul>
					{/if}
					{#if fileError}<p class="text-xs text-error" role="alert">{fileError}</p>{/if}
				</div>
			{/if}

			<form class="flex gap-2 border-t border-(--sys-line) p-3" class:border-t-0={pending.length || fileError} onsubmit={send}>
				<input bind:this={filePicker} type="file" multiple class="hidden" tabindex="-1" aria-hidden="true"
					onchange={(e) => addFiles(e.currentTarget.files)} />
				<button type="button" class="sys-btn sys-btn--ghost sys-btn--square min-h-9 min-w-9"
					aria-label="Attach files (up to {MAX_FILES}, {MAX_FILE_MB} MB each)" title="Attach files"
					disabled={pending.length >= MAX_FILES} onclick={() => filePicker?.click()}>
					<Icon name="paperclip" class="size-4" />
				</button>
				<input bind:this={input} bind:value={draft} class="sys-input min-h-9 flex-1" placeholder="Type a message…"
					aria-label="Message" maxlength="2000" autocomplete="off" />
				<button class="sys-btn sys-btn--primary sys-btn--square min-h-9 min-w-9" aria-label="Send"
					disabled={(!draft.trim() && !pending.length) || typing}>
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
