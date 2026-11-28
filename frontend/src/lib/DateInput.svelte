<script lang="ts">
	// Date field that always reads/writes DD/MM/YYYY (native date inputs follow the browser's locale instead).
	// Bind `value`: 'YYYY-MM-DD' or ''.
	import { untrack } from 'svelte';
	import { dmy, parseDmy } from '#lib/dates.js';
	import Icon from '#lib/Icon.svelte';

	type Props = {
		value?: string;
		label: string;
		required?: boolean;
		compact?: boolean; // row height for toolbars
		min?: string;
		max?: string;
		class?: string;
	};
	let { value = $bindable(''), label, required = false, compact = false, min, max, class: cls = '' }: Props = $props();

	let text = $state(untrack(() => (value ? dmy(value) : '')));
	let invalid = $state(false);
	let field: HTMLInputElement | undefined = $state();
	let picker: HTMLInputElement | undefined = $state();

	// Follow changes from outside (form reset, a day picked in the calendar, a details popup opening).
	$effect(() => {
		const v = value;
		untrack(() => {
			if ((parseDmy(text) ?? '') !== v) text = v ? dmy(v) : '';
			invalid = false;
			field?.setCustomValidity('');
		});
	});

	function handleInput() {
		const t = text.trim();
		const parsed = t ? parseDmy(t) : '';
		invalid = false;
		field?.setCustomValidity(parsed === null ? 'Enter a real date as DD/MM/YYYY' : '');
		if (parsed !== null) value = parsed; // the form sees valid input live
	}

	function handleChange() {
		const parsed = text.trim() ? parseDmy(text.trim()) : '';
		if (parsed === null) invalid = true; // keep the text so it can be fixed; the form won't submit
		else text = parsed ? dmy(parsed) : ''; // normalise e.g. 1/2/2026 -> 01/02/2026
	}

	function handlePick(e: Event & { currentTarget: HTMLInputElement }) {
		value = e.currentTarget.value;
		text = value ? dmy(value) : '';
		invalid = false;
		field?.setCustomValidity('');
	}
</script>

<span class="relative inline-flex items-center {cls}">
	<input bind:this={field} bind:value={text} type="text" inputmode="numeric" autocomplete="off" maxlength="10"
		placeholder="DD/MM/YYYY" aria-label="{label} (DD/MM/YYYY)" aria-invalid={invalid} {required}
		class="sys-input sys-mono w-full pr-9 {compact ? 'min-h-9' : ''}"
		class:text-error={invalid} oninput={handleInput} onchange={handleChange} />
	<button type="button" class="sys-btn sys-btn--ghost sys-btn--sm sys-btn--square absolute right-1"
		aria-label="Pick {label} from a calendar" onclick={() => picker?.showPicker()}>
		<Icon name="events" class="size-4" />
	</button>
	<!-- Native picker, only used for its calendar popup. -->
	<input bind:this={picker} type="date" tabindex="-1" aria-hidden="true" value={value} {min} {max}
		class="pointer-events-none absolute right-0 bottom-0 size-0 opacity-0" onchange={handlePick} />
</span>
