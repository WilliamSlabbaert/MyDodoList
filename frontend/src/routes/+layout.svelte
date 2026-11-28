<script lang="ts">
	import '../app.css';
	import logo from '#lib/assets/dodo-logo.png';
	import { page } from '$app/state';
	import ChatWidget from '#lib/ChatWidget.svelte';
	import Icon, { type IconName } from '#lib/Icon.svelte';
	import type { LayoutProps } from './$types';

	let { children }: LayoutProps = $props();
	let open = $state(false); // mobile drawer

	const links: { href: string; label: string; icon: IconName }[] = [
		{ href: '/tasks', label: 'Tasks', icon: 'tasks' },
		{ href: '/events', label: 'Events', icon: 'events' }
	];
</script>

<svelte:head>
	<link rel="icon" type="image/png" href={logo} />
	<title>MyDodoList</title>
</svelte:head>

<!-- The drawer's checkbox/overlay aren't keyboard-reachable, so Escape closes the mobile menu. -->
<svelte:window onkeydown={(e) => e.key === 'Escape' && open && (open = false)} />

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
				<Icon name="menu" class="size-6" />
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
						<a href={l.href} class="py-2.5" class:menu-active={active} aria-current={active ? 'page' : undefined}
							onclick={() => (open = false)}>
							<Icon name={l.icon} />{l.label}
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
