<script lang="ts">
	import '../app.css';
	import logo from '#lib/assets/dodo-logo.png';
	import { page } from '$app/state';
	import ChatWidget from '#lib/ChatWidget.svelte';
	import type { LayoutProps } from './$types';

	let { children }: LayoutProps = $props();
	let open = $state(false); // mobile drawer

	const links = [
		{ href: '/tasks', label: 'Tasks', icon: 'M9 11l3 3L22 4M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11' },
		{ href: '/events', label: 'Events', icon: 'M8 2v4M16 2v4M3 10h18M5 4h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2z' }
	];
</script>

<svelte:head>
	<link rel="icon" type="image/png" href={logo} />
	<title>MyDodoList</title>
</svelte:head>

<!-- The drawer's checkbox/overlay aren't keyboard-reachable, so Escape closes the mobile menu. -->
<svelte:window onkeydown={(e) => e.key === 'Escape' && open && (open = false)} />

{#snippet icon(d: string, cls = 'size-5')}
	<svg class={cls} viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
		stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path {d} /></svg>
{/snippet}

{#snippet brand()}
	<img src={logo} alt="" class="size-9 object-contain" />
	<span class="font-display text-lg font-semibold tracking-tight">MyDodoList</span>
{/snippet}

<div class="drawer lg:drawer-open">
	<input id="nav-drawer" type="checkbox" class="drawer-toggle" bind:checked={open} tabindex="-1" aria-hidden="true" />

	<div class="drawer-content flex min-h-screen flex-col">
		<header class="navbar sticky top-0 z-10 gap-2 bg-(--sys-panel) backdrop-blur lg:hidden">
			<button class="sys-btn sys-btn--ghost sys-btn--square" aria-label="Open menu" aria-expanded={open}
				aria-controls="side-nav" onclick={() => (open = true)}>
				{@render icon('M4 6h16M4 12h16M4 18h16', 'size-6')}
			</button>
			<a href="/tasks" class="flex items-center gap-3">{@render brand()}</a>
		</header>
		<!-- pb-24: keeps the last row clear of the floating chat button -->
		<main class="min-w-0 flex-1 pb-24">{@render children()}</main>
	</div>

	<div class="drawer-side z-20">
		<label for="nav-drawer" class="drawer-overlay" aria-label="Close menu"></label>
		<aside id="side-nav" class="flex min-h-full w-64 flex-col p-4">
			<a href="/tasks" class="mb-8 flex items-center gap-3 px-1" onclick={() => (open = false)}>{@render brand()}</a>
			<p class="sys-label mb-2 px-3">Menu</p>
			<ul class="menu w-full gap-1 p-0 font-medium">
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
			<p class="sys-muted mt-auto flex items-center gap-2 px-3 text-xs">
				<span class="size-1.5 rounded-full bg-success" aria-hidden="true"></span>Online
			</p>
		</aside>
	</div>
</div>

<ChatWidget />
