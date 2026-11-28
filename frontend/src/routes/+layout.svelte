<script lang="ts">
	import '../app.css';
	import favicon from '#lib/assets/favicon.svg';
	import { page } from '$app/state';
	import ChatWidget from '#lib/ChatWidget.svelte';
	import type { LayoutProps } from './$types';

	let { children }: LayoutProps = $props();
	let open = $state(false); // mobile drawer
	let dark = $state(false);

	const links = [
		{ href: '/tasks', label: 'Tasks', icon: 'M9 11l3 3L22 4M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11' },
		{ href: '/events', label: 'Events', icon: 'M8 2v4M16 2v4M3 10h18M5 4h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2z' }
	];

	// No saved choice -> daisyUI follows the OS (--prefersdark). app.html applies a saved theme before first paint.
	$effect(() => {
		let saved: string | null = null;
		try { saved = localStorage.getItem('theme'); } catch {}
		if (saved) document.documentElement.dataset.theme = saved;
		dark = saved ? saved === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches;
	});

	function toggleTheme() {
		dark = !dark;
		const t = dark ? 'dark' : 'light';
		document.documentElement.dataset.theme = t;
		try { localStorage.setItem('theme', t); } catch {}
	}
</script>

<svelte:head>
	<link rel="icon" href={favicon} />
	<title>MyDodoList</title>
</svelte:head>

{#snippet icon(d: string, cls = 'size-5')}
	<svg class={cls} viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
		stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path {d} /></svg>
{/snippet}

<div class="drawer lg:drawer-open">
	<input id="nav-drawer" type="checkbox" class="drawer-toggle" bind:checked={open} />

	<div class="drawer-content flex min-h-screen flex-col bg-base-200">
		<header class="navbar sticky top-0 z-10 border-b border-base-300 bg-base-100 lg:hidden">
			<label for="nav-drawer" class="btn btn-ghost btn-square" aria-label="Open menu">
				{@render icon('M4 6h16M4 12h16M4 18h16', 'size-6')}
			</label>
			<span class="ml-2 text-lg font-bold">MyDodoList</span>
		</header>
		<main class="min-w-0 flex-1">{@render children()}</main>
	</div>

	<div class="drawer-side z-20">
		<label for="nav-drawer" class="drawer-overlay" aria-label="Close menu"></label>
		<aside class="flex min-h-full w-64 flex-col border-r border-base-300 bg-base-100 p-4">
			<a href="/tasks" class="mb-6 flex items-center gap-3 px-2" onclick={() => (open = false)}>
				<span class="grid size-9 place-items-center rounded-lg bg-primary text-primary-content">
					{@render icon('M20 6L9 17l-5-5')}
				</span>
				<span class="text-lg font-bold">MyDodoList</span>
			</a>
			<ul class="menu w-full gap-1 p-0">
				{#each links as l (l.href)}
					{@const active = page.url.pathname.startsWith(l.href)}
					<li>
						<a href={l.href} class:menu-active={active} aria-current={active ? 'page' : undefined}
							onclick={() => (open = false)}>
							{@render icon(l.icon)}{l.label}
						</a>
					</li>
				{/each}
			</ul>
			<div class="mt-auto pt-4">
				<button class="btn btn-ghost btn-sm w-full justify-start gap-3" onclick={toggleTheme}
					aria-label={dark ? 'Switch to light theme' : 'Switch to dark theme'}>
					{#if dark}
						{@render icon('M12 3v1M12 20v1M4.2 4.2l.7.7M19.1 19.1l.7.7M3 12h1M20 12h1M4.2 19.8l.7-.7M19.1 4.9l.7-.7M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8z')}
						Light mode
					{:else}
						{@render icon('M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z')}
						Dark mode
					{/if}
				</button>
			</div>
		</aside>
	</div>
</div>

<ChatWidget />
