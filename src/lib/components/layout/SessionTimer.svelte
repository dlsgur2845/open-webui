<script lang="ts">
	import { onDestroy, onMount } from 'svelte';

	import { sessionExtend, sessionTimer, sessionTimerHosts } from '$lib/stores';
	import { describeRemaining, formatRemaining } from '$lib/utils/sessionTimer';

	// 로그아웃까지 남은 시간과 연장 버튼.
	// 값은 (app) 레이아웃의 1초 타이머가 서버 시간 기준으로 계산해 스토어에 넣는다. 여기서는 그리기만 한다.

	// inline: 상단 바 안에 한 칸으로 들어간 경우. 들어가 있는 동안에는 레이아웃이 모서리에 따로 띄우지 않는다.
	export let inline = false;
	export let className = '';

	onMount(() => {
		if (inline) sessionTimerHosts.update((n) => n + 1);
	});
	onDestroy(() => {
		if (inline) sessionTimerHosts.update((n) => Math.max(0, n - 1));
	});

	$: remaining = $sessionTimer?.remaining ?? 0;
	$: soon = $sessionTimer?.expiringSoon ?? false;
	$: busy = $sessionTimer?.busy ?? false;
</script>

{#if $sessionTimer}
	<div
		class="session-timer flex h-7 shrink-0 select-none items-center gap-1.5 rounded-lg ps-2 pe-0.5 text-xs transition-colors duration-300 {soon
			? 'bg-red-500/10 font-medium text-red-600 dark:text-red-400'
			: 'text-base-500 dark:text-base-400'} {className}"
		role="group"
		aria-label="자동 로그아웃까지 {describeRemaining(remaining)} 남음"
		title="자동 로그아웃까지 남은 시간"
		data-remaining={remaining}
	>
		<svg
			class="size-3.5 shrink-0"
			viewBox="0 0 24 24"
			fill="none"
			stroke="currentColor"
			stroke-width="1.75"
			stroke-linecap="round"
			stroke-linejoin="round"
			aria-hidden="true"
		>
			<circle cx="12" cy="12" r="9" />
			<path d="M12 7v5l3 2" />
		</svg>

		<span class="tabular-nums" aria-hidden="true">{formatRemaining(remaining)}</span>

		<button
			type="button"
			class="h-6 rounded-md border px-2 transition-colors disabled:cursor-not-allowed disabled:opacity-40 {soon
				? 'border-red-600 bg-red-600 text-white hover:bg-red-700 dark:border-red-500 dark:bg-red-500 dark:hover:bg-red-600'
				: 'border-base-200 bg-base-0 text-base-700 hover:bg-base-50 dark:border-base-700 dark:bg-base-850 dark:text-base-200 dark:hover:bg-base-800'}"
			on:click={() => $sessionExtend?.()}
			disabled={busy || !$sessionExtend}
			title="로그인 시간 연장"
			aria-label="로그인 시간 연장"
		>
			연장
		</button>
	</div>
{/if}
