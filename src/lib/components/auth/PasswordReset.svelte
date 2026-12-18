<script lang="ts">
	import { getContext, onDestroy, onMount, tick } from 'svelte';

	import { config } from '$lib/stores';
	import { requestPasswordReset, verifyPasswordReset, confirmPasswordReset } from '$lib/apis/auths';

	import CodeInput from '$lib/components/common/CodeInput.svelte';
	import SensitiveInput from '$lib/components/common/SensitiveInput.svelte';
	import Spinner from '$lib/components/common/Spinner.svelte';

	// 아이디·비밀번호 찾기. 로그인 화면 자리에 단계별로 나온다(모양은 업스트림의 MfaChallenge 를 따른다).
	//   1) 사원번호(또는 이메일) 입력 → 2) 메일로 받은 임시 비밀번호 6자리 → 3) 로그인 아이디 확인 + 새 비밀번호
	const i18n = getContext('i18n');

	// 로그인 폼에 적어 둔 주소 (이메일로 입력받는 방식일 때 그대로 쓴다)
	export let email = '';
	// 로그인 화면으로 돌아간다. 아이디를 알아냈으면 함께 넘긴다
	export let onCancel: (email?: string) => void = () => {};
	// 비밀번호를 바꾼 뒤 호출 — 로그인 폼이 아이디를 채운다
	export let onDone: (email: string) => void = () => {};

	// 서버가 정한 입력 방식: 사원번호(아이디를 잊은 사람도 쓸 수 있다) 또는 이메일
	$: byEmployeeNo = $config?.features?.password_reset_identifier === 'employee_no';

	// 안내 문구에 넣는 메일 이름. 사내 메일 시스템의 이름은 서버 설정(PASSWORD_RESET_MAIL_NAME)으로만 받는다
	$: mailName = ($config?.features?.password_reset_mail_name || '').trim() || $i18n.t('work email');
	// 한글 이름 뒤에 붙는 조사: 받침이 없거나 ㄹ 받침이면 '로', 그 밖의 받침이면 '으로'
	const withDirectionParticle = (word: string) => {
		const code = word.charCodeAt(word.length - 1);
		// 한글로 끝나지 않으면 받침을 알 수 없다
		if (code < 0xac00 || code > 0xd7a3) return `${word}(으)로`;
		const final = (code - 0xac00) % 28;
		return `${word}${final === 0 || final === 8 ? '로' : '으로'}`;
	};
	$: mailTo = withDirectionParticle(mailName);

	let step: 'request' | 'code' | 'password' = 'request';
	let identifier = '';
	let code = '';
	let newPassword = '';
	let confirmPassword = '';
	let busy = false;
	let error = '';
	let notice = '';
	// 임시 비밀번호가 맞았을 때 서버가 알려 준 로그인 아이디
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

	onMount(async () => {
		identifier = byEmployeeNo ? '' : email;
		await tick();
		document.getElementById('password-reset-id')?.focus();
	});
	onDestroy(stopTimer);

	const who = () =>
		byEmployeeNo ? { employee_no: identifier.trim() } : { email: identifier.trim() };

	const focusCode = async () => {
		await tick();
		document.getElementById('password-reset-code-0')?.focus();
	};

	const sendCode = async (resend = false) => {
		const target = identifier.trim();
		if (busy || !target) return;
		// 재발송 간격 안에 같은 값으로 다시 요청하면 서버는 새로 만들지 않는다(이미 보낸 것이 유효).
		// 그때는 남은 시간을 처음으로 되돌리지 않는다.
		refreshTimes();
		const sameCode = codeFor === target.toLowerCase() && resendLeft > 0 && codeLeft > 0;
		busy = true;
		error = '';
		notice = '';
		try {
			const res = await requestPasswordReset(who());
			if (!sameCode) {
				codeTtl = res?.expires_in ?? 600;
				resendWait = res?.resend_after ?? 60;
				codeIssuedAt = resendFrom = elapsedNow();
				codeFor = target.toLowerCase();
			}
			startTimer();
			step = 'code';
			code = '';
			if (resend) {
				notice = $i18n.t('A temporary password has been sent again.');
			}
		} catch (e) {
			error = `${e}`;
		} finally {
			busy = false;
		}
		// 칸은 처리 중(busy)에 잠겨 있으므로 잠금이 풀린 뒤에 포커스를 준다
		if (step === 'code') {
			await focusCode();
		}
	};

	// 6자리가 차면 바로 확인한다. 맞으면 아이디와 새 비밀번호 입력란을 보여 준다
	const verifyCode = async () => {
		if (busy || code.trim().length < 6) return;
		busy = true;
		error = '';
		notice = '';
		try {
			const res = await verifyPasswordReset({ ...who(), code: code.trim() });
			accountEmail = res?.email ?? '';
			if (typeof res?.expires_in === 'number') {
				// 서버가 알려 준 실제 남은 시간으로 맞춘다
				codeTtl = res.expires_in;
				codeIssuedAt = elapsedNow();
				startTimer();
			}
			step = 'password';
		} catch (e) {
			error = `${e}`;
			code = '';
		} finally {
			busy = false;
		}
		if (step === 'password') {
			await tick();
			document.getElementById('password-reset-new')?.focus();
		} else {
			await focusCode();
		}
	};

	const changePassword = async () => {
		if (busy) return;
		error = '';
		if (newPassword !== confirmPassword) {
			error = $i18n.t('Passwords do not match.');
			return;
		}
		busy = true;
		try {
			const res = await confirmPasswordReset({ ...who(), code: code.trim(), newPassword });
			stopTimer();
			onDone(res?.email ?? accountEmail);
		} catch (e) {
			error = `${e}`;
		} finally {
			busy = false;
		}
	};

	// 아래 클래스는 로그인 화면·MfaChallenge 의 것을 그대로 쓴다
	const labelClass =
		'block text-[0.8125rem] leading-5 font-normal text-left text-base-600 dark:text-base-400';
	const inputClass =
		'my-0.5 w-full text-[0.8125rem] leading-5 outline-hidden bg-transparent placeholder:text-base-300 dark:placeholder:text-base-600';
	const buttonClass =
		'bg-base-700/5 hover:bg-base-700/10 dark:bg-base-100/5 dark:hover:bg-base-100/10 dark:text-base-300 dark:hover:text-base-200 transition w-full rounded-full font-normal text-[0.8125rem] leading-5 py-2.5 disabled:opacity-50 flex items-center justify-center gap-1.5';
	const linkClass =
		'transition-colors hover:text-base-700 disabled:hover:text-base-500 dark:hover:text-base-200 dark:disabled:hover:text-base-400';
</script>

<div
	id="password-reset"
	class="space-y-3 text-left text-xs text-base-700 dark:text-base-300"
	data-step={step}
>
	<div>
		<h2 class="text-base font-medium tracking-tight text-base-700 dark:text-base-300">
			{step === 'request'
				? byEmployeeNo
					? $i18n.t('Find your ID or reset your password')
					: $i18n.t('Reset Password')
				: step === 'code'
					? $i18n.t('Enter the temporary password')
					: $i18n.t('Set a new password')}
		</h2>
		<p class="mt-1 break-keep text-xs leading-5 text-base-500 dark:text-base-400">
			{#if step === 'request'}
				{byEmployeeNo
					? $i18n.t(
							'Enter your employee number and a temporary password will be sent to {{mail}}.',
							{
								mail: mailTo
							}
						)
					: $i18n.t('Enter your account email and a temporary password will be sent to it.')}
			{:else if step === 'code'}
				{byEmployeeNo
					? $i18n.t(
							'A temporary password has been sent to {{mail}}. Enter it within {{minutes}} minutes.',
							{ mail: mailTo, minutes: Math.max(1, Math.round(codeTtl / 60)) }
						)
					: $i18n.t(
							'A temporary password has been sent by email. Enter it within {{minutes}} minutes.',
							{ minutes: Math.max(1, Math.round(codeTtl / 60)) }
						)}
			{:else}
				{$i18n.t('Your identity is confirmed. Choose a new password.')}
			{/if}
		</p>
	</div>

	{#if step === 'request'}
		<form class="space-y-3" on:submit|preventDefault={() => sendCode()}>
			<label class={labelClass}>
				{byEmployeeNo ? $i18n.t('Employee number') : $i18n.t('Email')}
				<input
					id="password-reset-id"
					bind:value={identifier}
					class={inputClass}
					type="text"
					inputmode={byEmployeeNo ? 'text' : 'email'}
					autocomplete={byEmployeeNo ? 'off' : 'email'}
					spellcheck="false"
					autocapitalize="none"
					readonly={busy}
					placeholder={byEmployeeNo
						? $i18n.t('Enter your employee number')
						: $i18n.t('Enter Your Email')}
					required
				/>
			</label>
			{#if error}<p role="alert" class="text-xs leading-4 text-red-600 dark:text-red-400">
					{error}
				</p>{/if}
			<button
				type="submit"
				class={buttonClass}
				disabled={busy || !identifier.trim()}
				aria-busy={busy}
			>
				{$i18n.t('Send temporary password')}
				{#if busy}<Spinner />{/if}
			</button>
		</form>
		<div class="flex text-[0.6875rem] text-base-500 dark:text-base-400">
			<button type="button" class={linkClass} disabled={busy} on:click={() => onCancel()}
				>{$i18n.t('Back to sign in')}</button
			>
		</div>
	{:else if step === 'code'}
		<form class="space-y-3" on:submit|preventDefault={verifyCode}>
			<div>
				<div class="mb-1.5 flex items-baseline justify-between">
					<label for="password-reset-code-0" class={labelClass}
						>{$i18n.t('Temporary password')}</label
					>
					<span
						id="password-reset-time"
						class="text-[0.6875rem] tabular-nums {codeLeft === 0
							? 'text-red-600 dark:text-red-400'
							: 'text-base-500 dark:text-base-400'}"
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
					disabled={busy}
					invalid={!!error}
					onComplete={verifyCode}
				/>
			</div>
			{#if error}<p role="alert" class="text-xs leading-4 text-red-600 dark:text-red-400">
					{error}
				</p>{:else if notice}<p
					role="status"
					class="text-xs leading-4 text-base-500 dark:text-base-400"
				>
					{notice}
				</p>{/if}
			<button type="submit" class={buttonClass} disabled={busy || code.length < 6} aria-busy={busy}>
				{busy ? $i18n.t('Verifying…') : $i18n.t('Continue')}
				{#if busy}<Spinner />{/if}
			</button>
		</form>
		<div
			class="flex flex-wrap items-center justify-between gap-2 text-[0.6875rem] text-base-500 dark:text-base-400"
		>
			<button type="button" class={linkClass} disabled={busy} on:click={() => onCancel()}
				>{$i18n.t('Back to sign in')}</button
			>
			<button
				type="button"
				class="{linkClass} tabular-nums"
				disabled={busy || resendLeft > 0}
				on:click={() => sendCode(true)}
			>
				{resendLeft > 0
					? $i18n.t('Resend ({{seconds}}s)', { seconds: resendLeft })
					: $i18n.t('Resend')}
			</button>
		</div>
	{:else}
		<form class="space-y-3" on:submit|preventDefault={changePassword}>
			{#if accountEmail}
				<div class="rounded-xl bg-base-50 px-3 py-2.5 dark:bg-base-0/[0.03]">
					<div class="text-[0.6875rem] leading-4 text-base-500 dark:text-base-400">
						{$i18n.t('Sign-in ID')}
					</div>
					<div
						id="password-reset-account"
						class="mt-0.5 text-sm break-all text-base-900 select-all dark:text-base-0"
					>
						{accountEmail}
					</div>
				</div>
			{/if}
			<div>
				<label for="password-reset-new" class={labelClass}>{$i18n.t('New Password')}</label>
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
			</div>
			<div>
				<label for="password-reset-confirm" class={labelClass}>{$i18n.t('Confirm Password')}</label>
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
			</div>
			{#if error}<p role="alert" class="text-xs leading-4 text-red-600 dark:text-red-400">
					{error}
				</p>{/if}
			<button
				type="submit"
				class={buttonClass}
				disabled={busy || !newPassword || !confirmPassword}
				aria-busy={busy}
			>
				{$i18n.t('Change Password')}
				{#if busy}<Spinner />{/if}
			</button>
		</form>
		<div
			class="flex flex-wrap items-center justify-between gap-2 text-[0.6875rem] text-base-500 dark:text-base-400"
		>
			<button
				type="button"
				class={linkClass}
				disabled={busy}
				on:click={() => onCancel(accountEmail)}>{$i18n.t('Back to sign in')}</button
			>
			<span
				id="password-reset-time"
				class="tabular-nums {codeLeft === 0 ? 'text-red-600 dark:text-red-400' : ''}"
			>
				{codeLeft === 0
					? $i18n.t('Expired. Request a new one.')
					: $i18n.t('Time left {{time}}', { time: clock(codeLeft) })}
			</span>
		</div>
	{/if}
</div>
