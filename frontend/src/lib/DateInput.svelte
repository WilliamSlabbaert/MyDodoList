<script lang="ts">
	// Date field that always reads/writes DD/MM/YYYY (native date inputs follow the browser's locale instead).
	// `value` is 'YYYY-MM-DD' or ''. Use bind:value in forms, or `onchange` for edit-in-place rows.
	import { untrack } from 'svelte';
	import { dmy, parseDmy } from '#lib/dates.js';
	import Icon from '#lib/Icon.svelte';

	type Props = {
		value?: string;
		label: string;
		/** Called with the new 'YYYY-MM-DD' (or '' when cleared) once a change is committed (blur, Enter, picker). */
		onchange?: (value: string) => void;
		required?: boolean;
		ghost?: boolean; // borderless inline-edit look
		compact?: boolean; // row height for lists and toolbars
		min?: string;
		max?: string;
		class?: string;
		inputClass?: string;
	};
	let {
		value = $bindable(''), label, onchange, required = false, ghost = false, compact = false,
		min, max, class: cls = '', inputClass = ''
	}: Props = $props();

	let text = $state(untrack(() => (value ? dmy(value) : '')));
	let invalid = $state(false);
	let committed = untrack(() => value);
	let field: HTMLInputElement | undefined = $state();
	let picker: HTMLInputElement | undefined = $state();

	// Follow changes from outside (form reset, a day picked in the calendar, reloaded data).
	$effect(() => {
		const v = value;
		untrack(() => {
			if ((parseDmy(text) ?? '') !== v) text = v ? dmy(v) : '';
			committed = v;
			invalid = false;
			field?.setCustomValidity('');
		});
	});

	function commit(v: string) {
		value = v;
		if (v !== committed) {
			committed = v;
			onchange?.(v);
		}
	}

	function handleInput() {
		const t = text.trim();
		const parsed = t ? parseDmy(t) : '';
		invalid = false;
		field?.setCustomValidity(parsed === null ? 'Enter a real date as DD/MM/YYYY' : '');
		if (parsed !== null && !onchange) value = parsed; // forms see valid input live
	}

	function handleChange() {
		const t = text.trim();
		const parsed = t ? parseDmy(t) : '';
		if (parsed === null || (required && !parsed)) {
			if (onchange) text = committed ? dmy(committed) : ''; // edit-in-place: put the saved value back
			else invalid = parsed === null;
			return;
		}
		text = parsed ? dmy(parsed) : '';
		commit(parsed);
	}

	function handlePick(e: Event & { currentTarget: HTMLInputElement }) {
		const v = e.currentTarget.value;
		text = v ? dmy(v) : '';
		invalid = false;
		field?.setCustomValidity('');
		commit(v);
	}
</script>

<span class="relative inline-flex items-center {cls}">
	<input bind:this={field} bind:value={text} type="text" inputmode="numeric" autocomplete="off" maxlength="10"
		placeholder="DD/MM/YYYY" aria-label="{label} (DD/MM/YYYY)" aria-invalid={invalid} {required}
		class="sys-input sys-mono w-full pr-9 {ghost ? 'sys-input--ghost' : ''} {compact ? 'min-h-9' : ''} {inputClass}"
		class:text-error={invalid} oninput={handleInput} onchange={handleChange}
		onkeydown={(e) => e.key === 'Enter' && onchange && field?.blur()} />
	<button type="button" class="sys-btn sys-btn--ghost sys-btn--sm sys-btn--square absolute right-1"
		aria-label="Pick {label} from a calendar" onclick={() => picker?.showPicker()}>
		<Icon name="events" class="size-4" />
	</button>
	<!-- Native picker, only used for its calendar popup. -->
	<input bind:this={picker} type="date" tabindex="-1" aria-hidden="true" value={value} {min} {max}
		class="pointer-events-none absolute right-0 bottom-0 size-0 opacity-0" onchange={handlePick} />
</span>
