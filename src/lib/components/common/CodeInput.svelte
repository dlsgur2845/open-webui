<script lang="ts">
	import { tick } from 'svelte';

	// 한 칸에 숫자 하나씩 받는 인증코드 입력.
	// 입력하면 다음 칸으로 넘어가고, 붙여넣기·자동 채움으로 여러 자리가 한꺼번에 들어오면 칸에 나눠 담는다.
	export let value = '';
	export let length = 6;
	// 칸마다 `${id}-0`, `${id}-1` … 이 붙는다 (label 의 for 는 `${id}-0`)
	export let id = 'code-input';
	export let ariaLabel = '';
	export let disabled = false;
	export let required = false;
	// 방금 넣은 값이 틀렸음을 테두리 색으로 알린다
	export let invalid = false;
	// 마지막 칸까지 채워졌을 때 호출 — 다음 입력란으로 포커스를 넘기는 데 쓴다
	export let onComplete: (code: string) => void = () => {};

	let digits: string[] = Array(length).fill('');
	let inputs: HTMLInputElement[] = [];

	// 바깥에서 값을 비우거나 바꾸면 칸에 반영한다
	$: if (value !== digits.join('')) {
		const next = `${value ?? ''}`.replace(/\D/g, '').slice(0, length).split('');
		digits = Array.from({ length }, (_, i) => next[i] ?? '');
		value = digits.join('');
	}

	const isComplete = () => digits.every((d) => d !== '');

	const focusBox = (index: number) => {
		const el = inputs[Math.max(0, Math.min(length - 1, index))];
		el?.focus();
		el?.select();
	};

	// start 칸부터 숫자를 채우고, 다음에 입력받을 칸 번호를 돌려준다
	const fill = (start: number, text: string) => {
		const chars = text.replace(/\D/g, '').split('');
		// 코드 전체를 붙여넣으면 어느 칸에 있었든 첫 칸부터 채운다
		let index = chars.length >= length ? 0 : start;
		for (const char of chars) {
			if (index >= length) break;
			digits[index] = char;
			index += 1;
		}
		digits = digits;
		value = digits.join('');
		return index;
	};

	const moveOn = async (next: number) => {
		await tick();
		if (next >= length && isComplete()) {
			onComplete(value);
		} else {
			focusBox(next);
		}
	};

	const onInput = async (index: number, event: Event) => {
		const el = event.currentTarget as HTMLInputElement;
		const raw = el.value;
		const typed = raw.replace(/\D/g, '');

		if (typed === '') {
			// 지웠거나 숫자가 아닌 글자를 친 경우
			digits[index] = '';
			digits = digits;
			value = digits.join('');
			el.value = '';
			return;
		}
		if (raw !== typed && typed === digits[index]) {
			// 숫자가 있던 칸에 숫자가 아닌 글자를 덧붙인 경우 — 그대로 둔다
			el.value = digits[index];
			return;
		}

		// 이미 숫자가 있던 칸에 한 글자를 더 치면 새로 친 숫자로 바꾼다
		let text = typed;
		if (digits[index] && typed.length === 2 && typed.includes(digits[index])) {
			text = typed.replace(digits[index], '') || digits[index];
		}
		const next = fill(index, text);
		// 칸에는 한 글자만 남긴다 (여러 자리가 한 칸에 들어온 경우 화면 값 정리)
		el.value = digits[index];
		await moveOn(next);
	};

	const onPaste = async (index: number, event: ClipboardEvent) => {
		event.preventDefault();
		const text = event.clipboardData?.getData('text') ?? '';
		if (!/\d/.test(text)) return;
		await moveOn(fill(index, text));
	};

	const onKeydown = (index: number, event: KeyboardEvent) => {
		if (event.key === 'Backspace') {
			event.preventDefault();
			if (digits[index]) {
				digits[index] = '';
			} else if (index > 0) {
				// 빈 칸에서 지우면 앞 칸을 지우고 그리로 간다
				digits[index - 1] = '';
				focusBox(index - 1);
			}
			digits = digits;
			value = digits.join('');
		} else if (event.key === 'Delete') {
			event.preventDefault();
			digits[index] = '';
			digits = digits;
			value = digits.join('');
		} else if (event.key === 'ArrowLeft') {
			event.preventDefault();
			focusBox(index - 1);
		} else if (event.key === 'ArrowRight') {
			event.preventDefault();
			focusBox(index + 1);
		}
	};
</script>

<div
	class="grid gap-2"
	style="grid-template-columns: repeat({length}, minmax(0, 1fr));"
	role="group"
	aria-label={ariaLabel}
>
	{#each digits as digit, index}
		<input
			bind:this={inputs[index]}
			id="{id}-{index}"
			class="h-14 w-full min-w-0 rounded-2xl border bg-transparent text-center text-2xl font-normal text-base-900 tabular-nums outline-hidden transition-colors disabled:opacity-50 dark:text-base-0 {invalid
				? 'border-red-400 dark:border-red-500/70'
				: digit
					? 'border-base-400 dark:border-base-500'
					: 'border-base-200 dark:border-base-800'} focus:border-base-900 dark:focus:border-base-100"
			type="text"
			inputmode="numeric"
			pattern="[0-9]*"
			autocomplete={index === 0 ? 'one-time-code' : 'off'}
			aria-label="{ariaLabel} {index + 1}/{length}"
			aria-invalid={invalid}
			value={digit}
			{disabled}
			{required}
			on:input={(event) => onInput(index, event)}
			on:paste={(event) => onPaste(index, event)}
			on:keydown={(event) => onKeydown(index, event)}
			on:focus={(event) => event.currentTarget.select()}
		/>
	{/each}
</div>
