<script lang="ts">
	import { getContext, onDestroy, tick } from 'svelte';
	import { toast } from 'svelte-sonner';

	import { config } from '$lib/stores';
	import { requestPasswordReset, confirmPasswordReset } from '$lib/apis/auths';

	import Modal from './common/Modal.svelte';
	import CodeInput from './common/CodeInput.svelte';
	import Spinner from './common/Spinner.svelte';
	import SensitiveInput from './common/SensitiveInput.svelte';
	import XMark from './icons/XMark.svelte';

	const i18n = getContext('i18n');

	export let show = false;
	// 로그인 폼에 적어 둔 주소 (이메일로 입력받는 방식일 때 그대로 쓴다)
	export let email = '';
	// 변경이 끝나면 호출 — 로그인 폼이 아이디(이메일)를 채우는 데 쓴다
	export let onDone: (email: string) => void = () => {};

	// 서버가 정한 입력 방식: 사원번호(아이디를 잊은 사람도 쓸 수 있다) 또는 이메일
	$: byEmployeeNo = $config?.features?.password_reset_identifier === 'employee_no';

	let step: 'request' | 'confirm' | 'done' = 'request';
	let identifier = '';
	let code = '';
	let newPassword = '';
	let confirmPassword = '';
	let submitting = false;
	// 변경이 끝난 뒤 서버가 알려 준 로그인 아이디
	let accountEmail = '';

	// 남은 시간 표시는 안내용이다. 만료·재발송 판정은 서버가 한다.
	// 브라우저 시계(Date)가 아니라 페이지가 열린 뒤 흐른 시간(performance.now)으로 센다 —
	// 시계가 어긋나 있거나 도중에 바뀌어도 영향이 없고, 탭이 뒤로 가서 타이머가 느려져도 값이 밀리지 않는다.
	const elapsedNow = () => performance.now() / 1000;
	let codeTtl = 600;
	let codeIssuedAt = 0;
	let codeLeft = 0;
	let resendWait = 60;
	let resendFrom = 0;
	let resendLeft = 0;
	let codeFor = '';
	let timer: ReturnType<typeof setInterval> | null = null;

	const stopTimer = () => {
		if (timer) {
			clearInterval(timer);
			timer = null;
		}
	};

	const refreshTimes = () => {
		const now = elapsedNow();
		codeLeft = Math.max(0, Math.ceil(codeTtl - (now - codeIssuedAt)));
		resendLeft = Math.max(0, Math.ceil(resendWait - (now - resendFrom)));
		if (codeLeft === 0 && resendLeft === 0) {
			stopTimer();
		}
	};

	const startTimer = () => {
		stopTimer();
		refreshTimes();
		timer = setInterval(refreshTimes, 500);
	};

	const clock = (seconds: number) =>
		`${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`;

	let opened = false;
	$: if (show && !opened) {
		opened = true;
		step = 'request';
		identifier = byEmployeeNo ? '' : email;
		code = '';
		newPassword = '';
		confirmPassword = '';
		accountEmail = '';
		submitting = false;
		stopTimer();
		// 발급 시각(codeIssuedAt 등)은 지우지 않는다 — 닫았다 다시 열어 같은 값으로 요청해도 남은 시간이 이어진다
		codeLeft = 0;
		resendLeft = 0;
	} else if (!show && opened) {
		opened = false;
		stopTimer();
	}

	onDestroy(stopTimer);

	const who = () =>
		byEmployeeNo ? { employee_no: identifier.trim() } : { email: identifier.trim() };

	const sendCode = async (resend = false) => {
		const target = identifier.trim();
		if (submitting || !target) return;
		// 재발송 간격 안에 같은 값으로 다시 요청하면 서버는 새로 만들지 않는다(이미 보낸 것이 유효).
		// 그때는 남은 시간을 처음으로 되돌리지 않는다.
		refreshTimes();
		const sameCode = codeFor === target.toLowerCase() && resendLeft > 0 && codeLeft > 0;
		submitting = true;
		try {
			const res = await requestPasswordReset(who());
			if (!sameCode) {
				codeTtl = res?.expires_in ?? 600;
				resendWait = res?.resend_after ?? 60;
				codeIssuedAt = resendFrom = elapsedNow();
				codeFor = target.toLowerCase();
			}
			startTimer();
			step = 'confirm';
			// 칸을 비우고 첫 칸에서 바로 입력하게 한다
			code = '';
			await tick();
			document.getElementById('password-reset-code-0')?.focus();
			if (resend) {
				toast.success($i18n.t('A temporary password has been sent again.'));
			}
		} catch (error) {
			toast.error(`${error}`);
		} finally {
			submitting = false;
		}
	};

	const changePassword = async () => {
		if (submitting) return;
		if (newPassword !== confirmPassword) {
			toast.error($i18n.t('Passwords do not match.'));
			return;
		}
		submitting = true;
		try {
			const res = await confirmPasswordReset({ ...who(), code: code.trim(), newPassword });
			accountEmail = res?.email ?? (byEmployeeNo ? '' : identifier.trim());
			stopTimer();
			step = 'done';
		} catch (error) {
			toast.error(`${error}`);
		} finally {
			submitting = false;
		}
	};

	const finish = () => {
		onDone(accountEmail);
		show = false;
	};

	// 모양은 업스트림 모달(AddConnectionModal 등)의 관례를 그대로 따른다
	const labelClass = 'mb-0.5 block text-xs text-base-500';
	const inputClass =
		'w-full bg-transparent text-sm outline-hidden placeholder:text-base-300 dark:placeholder:text-base-700';
	const primaryButtonClass =
		'flex h-7 shrink-0 items-center justify-center gap-1.5 rounded-lg bg-base-900 px-2.5 text-xs font-normal text-base-0 transition hover:bg-base-1000 disabled:opacity-60 dark:bg-base-100 dark:text-base-900 dark:hover:bg-base-0';
	const textButtonClass =
		'text-xs text-base-500 transition hover:text-base-900 disabled:hover:text-base-500 dark:hover:text-base-100';
</script>

<Modal bind:show size="sm" ariaLabel={$i18n.t('Reset Password')}>
	<div>
		<div class="flex justify-between px-4 pt-3 pb-1.5 dark:text-base-100">
			<h1 class="self-center text-sm font-medium">{$i18n.t('Reset Password')}</h1>
			<button
				class="self-center"
				type="button"
				aria-label={$i18n.t('Close modal')}
				on:click={() => {
					show = false;
				}}
			>
				<XMark className={'size-4'} />
			</button>
		</div>

		<div class="px-4 pb-4 dark:text-base-200">
			{#if step === 'request'}
				<form class="flex flex-col" on:submit|preventDefault={() => sendCode()}>
					<div class="mb-3 break-keep text-xs text-base-500">
						{byEmployeeNo
							? $i18n.t(
									'Enter your employee number and a temporary password will be sent to your work email.'
								)
							: $i18n.t('Enter your account email and a temporary password will be sent to it.')}
					</div>

					<label for="password-reset-id" class={labelClass}
						>{byEmployeeNo ? $i18n.t('Employee number') : $i18n.t('Email')}</label
					>
					<input
						id="password-reset-id"
						bind:value={identifier}
						type="text"
						inputmode={byEmployeeNo ? 'text' : 'email'}
						autocomplete={byEmployeeNo ? 'off' : 'email'}
						class={inputClass}
						placeholder={byEmployeeNo
							? $i18n.t('Enter your employee number')
							: $i18n.t('Enter Your Email')}
						required
					/>

					<div class="mt-4 flex justify-end">
						<button type="submit" class={primaryButtonClass} disabled={submitting}>
							{$i18n.t('Send temporary password')}
							{#if submitting}
								<span class="shrink-0"><Spinner className="size-3" /></span>
							{/if}
						</button>
					</div>
				</form>
			{:else if step === 'confirm'}
				<form class="flex flex-col" on:submit|preventDefault={changePassword}>
					<div class="mb-3 break-keep text-xs text-base-500">
						{byEmployeeNo
							? $i18n.t(
									'A temporary password has been sent to your work email. Enter it within {{minutes}} minutes.',
									{ minutes: Math.max(1, Math.round(codeTtl / 60)) }
								)
							: $i18n.t(
									'A temporary password has been sent by email. Enter it within {{minutes}} minutes.',
									{ minutes: Math.max(1, Math.round(codeTtl / 60)) }
								)}
					</div>

					<div class="mb-1 flex items-baseline justify-between">
						<label for="password-reset-code-0" class="text-xs text-base-500"
							>{$i18n.t('Temporary password')}</label
						>
						<span
							id="password-reset-time"
							class="text-xs tabular-nums {codeLeft === 0
								? 'text-red-500'
								: codeLeft <= 60
									? 'text-base-800 dark:text-base-200'
									: 'text-base-500'}"
						>
							{codeLeft === 0
								? $i18n.t('Expired. Request a new one.')
								: $i18n.t('Time left {{time}}', { time: clock(codeLeft) })}
						</span>
					</div>
					<CodeInput
						bind:value={code}
						id="password-reset-code"
						ariaLabel={$i18n.t('Temporary password')}
						required
						onComplete={() => document.getElementById('password-reset-new')?.focus()}
					/>

					<label for="password-reset-new" class="{labelClass} mt-3.5"
						>{$i18n.t('New Password')}</label
					>
					<SensitiveInput
						id="password-reset-new"
						bind:value={newPassword}
						type="password"
						class={inputClass}
						placeholder={$i18n.t('Enter a new password')}
						autocomplete="new-password"
						screenReader={false}
						required
					/>

					<label for="password-reset-confirm" class="{labelClass} mt-3"
						>{$i18n.t('Confirm Password')}</label
					>
					<SensitiveInput
						id="password-reset-confirm"
						bind:value={confirmPassword}
						type="password"
						class={inputClass}
						placeholder={$i18n.t('Enter the new password again')}
						autocomplete="new-password"
						screenReader={false}
						required
					/>

					<div class="mt-4 flex items-center justify-between gap-3">
						<button
							type="button"
							class="{textButtonClass} tabular-nums"
							disabled={resendLeft > 0 || submitting}
							on:click={() => sendCode(true)}
						>
							{resendLeft > 0
								? $i18n.t('Resend ({{seconds}}s)', { seconds: resendLeft })
								: $i18n.t('Resend')}
						</button>
						<button type="submit" class={primaryButtonClass} disabled={submitting}>
							{$i18n.t('Change Password')}
							{#if submitting}
								<span class="shrink-0"><Spinner className="size-3" /></span>
							{/if}
						</button>
					</div>
				</form>
			{:else}
				<div class="flex flex-col">
					<div class="mb-3 text-xs text-base-500">
						{$i18n.t('Your password has been changed.')}
					</div>

					{#if accountEmail}
						<div class={labelClass}>{$i18n.t('Sign-in ID')}</div>
						<div id="password-reset-account" class="text-sm break-all select-all">
							{accountEmail}
						</div>
					{/if}

					<div class="mt-4 flex justify-end">
						<button
							id="password-reset-finish"
							type="button"
							class={primaryButtonClass}
							on:click={finish}
						>
							{$i18n.t('Sign in')}
						</button>
					</div>
				</div>
			{/if}
		</div>
	</div>
</Modal>
