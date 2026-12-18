// 아이디·비밀번호 찾기 화면(로그인 화면 안의 단계) 검사.
//   MODE=employee : 사원번호 방식(메일 API, APILOG 에서 코드 확인)   MODE=email : 이메일 방식(SMTP, SINK 에서 코드 확인)
const { chromium } = require('playwright');
const fs = require('fs');
const { BASE, MODE, APILOG, SINK, OUT } = process.env;
const API = process.env.API || BASE;
const EMP = MODE === 'employee';
const ID = EMP ? '1000002' : 'hong@example.com', EMAIL = 'hong@example.com';
const OLD = 'Vk7!pQz92m', NEW = 'Nw8#rTy41b';
const LINK = EMP ? '아이디·비밀번호를 잊으셨나요?' : '비밀번호를 잊으셨나요?';
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const results = [];
const check = (name, ok, detail = '') => { results.push(!!ok); console.log(`${ok ? 'PASS' : 'FAIL'}  ${name} ${detail}`); };
const lines = (f) => !f || !fs.existsSync(f) ? [] : fs.readFileSync(f, 'utf8').split('\n').filter(Boolean).map((l) => JSON.parse(l));
const codesFor = (id) => EMP
	? lines(APILOG).filter((m) => m.params && m.params.to === id).map((m) => (m.params.body.match(/>(\d{6})</) || [])[1])
	: lines(SINK).filter((m) => m.data && String(m.to).includes(id)).map((m) => (Buffer.from(m.data.split(/\r?\n\r?\n/).slice(1).join('\n').replace(/\s+/g, ''), 'base64').toString('utf8').match(/임시 비밀번호: (\d{6})/) || [])[1]);
const waitCode = async (id, n) => { for (let i = 0; i < 40; i++) { const c = codesFor(id); if (c.length >= n) return c[n - 1]; await sleep(300); } return null; };
const body = (id) => (EMP ? { employee_no: id } : { email: id });

(async () => {
	const browser = await chromium.launch();
	const ctx = await browser.newContext({ viewport: { width: 1280, height: 860 }, locale: 'ko-KR' });
	await ctx.addInitScript(() => { localStorage.setItem('locale', 'ko-KR'); localStorage.setItem('agreedToTerms', 'true'); });
	const page = await ctx.newPage();
	const posts = []; page.on('request', (r) => { if (r.method() === 'POST' && r.url().includes('/password/reset/')) posts.push(r.url().split('/reset/')[1]); });
	const count = (name) => posts.filter((p) => p === name).length;
	const boxes = () => page.evaluate(() => [...document.querySelectorAll('[id^="password-reset-code-"]')].map((e) => e.value).join('|'));
	const focused = () => page.evaluate(() => document.activeElement?.id || '');
	const box = (i) => page.locator(`#password-reset-code-${i}`);
	const stepOf = () => page.locator('#password-reset').getAttribute('data-step').catch(() => null);
	const heading = () => page.locator('#password-reset h2').innerText();
	const desc = async () => (await page.locator('#password-reset p').first().innerText()).replace(/\s+/g, ' ').trim();
	const alertText = async () => (await page.locator('#password-reset [role="alert"]').allInnerTexts()).join(' ').trim();
	const statusText = async () => (await page.locator('#password-reset [role="status"]').allInnerTexts()).join(' ').trim();
	const timeLeft = async () => { const t = await page.locator('#password-reset-time').first().innerText(); const m = t.match(/(\d+):(\d{2})/); return m ? Number(m[1]) * 60 + Number(m[2]) : null; };
	const paste = (i, text) => page.evaluate(({ i, text }) => { const el = document.getElementById(`password-reset-code-${i}`); el.focus(); const dt = new DataTransfer(); dt.setData('text', text); el.dispatchEvent(new ClipboardEvent('paste', { clipboardData: dt, bubbles: true, cancelable: true })); }, { i, text });
	const clearAll = async () => { await box(5).focus(); for (let i = 0; i < 12; i++) await page.keyboard.press('Backspace'); };
	const openReset = async () => { await page.goto(BASE + '/auth'); await page.locator('input[type="password"]').first().waitFor({ timeout: 90000 }); await page.getByRole('button', { name: LINK }).click(); await page.locator('#password-reset-id').waitFor({ timeout: 10000 }); };

	// ---------- 1단계
	await page.goto(BASE + '/auth'); await page.locator('input[type="password"]').first().waitFor({ timeout: 90000 });
	await page.locator('#email').fill(EMAIL);
	check('로그인 화면에 링크', await page.getByRole('button', { name: LINK }).isVisible());
	await page.getByRole('button', { name: LINK }).click(); await page.locator('#password-reset-id').waitFor({ timeout: 10000 }); await sleep(300);
	check('로그인 폼 자리에 찾기 화면이 나온다(팝업 아님)', (await page.locator('#email').count()) === 0 && (await page.locator('[role="dialog"], .modal').count()) === 0 && (await stepOf()) === 'request', `(${await heading()})`);
	check(EMP ? '사원번호 입력란은 비어 있고 포커스가 가 있다' : '로그인 폼의 이메일이 채워져 있다', (await page.locator('#password-reset-id').inputValue()) === (EMP ? '' : EMAIL) && (EMP ? (await focused()) === 'password-reset-id' : true));
	await page.screenshot({ path: `${OUT}/panel-${MODE}-1-request.png` });
	const before = codesFor(ID).length;
	await page.locator('#password-reset-id').fill(ID); await page.locator('#password-reset-id').press('Enter');
	await box(0).waitFor({ timeout: 10000 }); await sleep(400);
	const code1 = await waitCode(ID, before + 1);
	check('요청 1건에 메일 1통', count('request') === 1 && codesFor(ID).length === before + 1, `(요청 ${count('request')}건, 메일 ${codesFor(ID).length - before}통)`);

	// ---------- 2단계: 칸 동작
	const knownDesc = await desc();
	check('2단계 안내와 큰 칸 6개, 첫 칸 포커스', (await stepOf()) === 'code' && (await page.locator('[id^="password-reset-code-"]').count()) === 6 && (await focused()) === 'password-reset-code-0' && /임시 비밀번호를 보냈습니다/.test(knownDesc), `(${knownDesc})`);
	const size = await box(0).evaluate((e) => { const r = e.getBoundingClientRect(); return { w: Math.round(r.width), h: Math.round(r.height) }; });
	const span = await page.evaluate(() => { const f = document.querySelector('#password-reset').getBoundingClientRect(); const a = document.querySelector('#password-reset-code-0').getBoundingClientRect(); const b = document.querySelector('#password-reset-code-5').getBoundingClientRect(); return [Math.round(a.left - f.left), Math.round(f.right - b.right)]; });
	check('칸이 크고 가로 전체를 쓴다', size.h >= 52 && size.w >= 56 && span[0] <= 1 && span[1] <= 1, `(${size.w}x${size.h}, 여백 ${span})`);
	const t1 = await timeLeft();
	check('남은 시간 표시', t1 !== null && t1 <= 600 && t1 >= 592, `(${t1}초)`);
	await page.screenshot({ path: `${OUT}/panel-${MODE}-2-code.png` });
	await page.keyboard.type('12');
	check('숫자를 치면 한 칸에 하나씩, 다음 칸으로', (await boxes()) === '1|2||||' && (await focused()) === 'password-reset-code-2', `(${await boxes()})`);
	await page.keyboard.type('a-');
	check('숫자가 아닌 글자는 무시', (await boxes()) === '1|2||||');
	await page.keyboard.press('Backspace');
	check('빈 칸에서 지우면 앞 칸을 지우고 이동', (await boxes()) === '1|||||' && (await focused()) === 'password-reset-code-1', `(${await boxes()})`);
	await page.keyboard.press('ArrowLeft'); await page.keyboard.type('9');
	check('채워진 칸에 치면 새 숫자로 교체', (await boxes()) === '9|||||' && (await focused()) === 'password-reset-code-1');
	await paste(1, '34'); await sleep(200);
	check('일부만 붙여넣으면 그 칸부터 채우고, 아직 확인하지 않는다', (await boxes()) === '9|3|4|||' && count('verify') === 0, `(${await boxes()}, 확인 요청 ${count('verify')}건)`);
	const submitDisabled = await page.locator('#password-reset button[type="submit"]').isDisabled();
	check('6자리가 차기 전에는 계속 버튼이 꺼져 있다', submitDisabled);

	// 틀린 번호 6자리 → 바로 확인 → 오류, 칸 비움
	const wrong = String((Number(code1) + 1) % 1000000).padStart(6, '0');
	await clearAll(); await paste(3, ` ${wrong.slice(0, 3)}-${wrong.slice(3)} `);
	for (let i = 0; i < 30 && !(await alertText()); i++) await sleep(200);
	check('6자리를 붙여넣으면 바로 확인한다(버튼을 누르지 않아도)', count('verify') === 1);
	check('틀리면 화면 안에 오류, 칸은 비우고 첫 칸으로', /올바르지 않거나 만료/.test(await alertText()) && (await boxes()) === '|||||' && (await focused()) === 'password-reset-code-0' && (await stepOf()) === 'code', `(${await alertText()})`);
	check('틀렸을 때는 아이디가 보이지 않는다', (await page.locator('#password-reset-account').count()) === 0 && !(await page.locator('#password-reset').innerText()).includes(EMAIL.split('@')[1] + 'x'));
	await page.screenshot({ path: `${OUT}/panel-${MODE}-3-wrong.png` });

	// 다시 받기
	const resend = page.getByRole('button', { name: /다시 받기/ });
	check('다시 받기는 대기 시간 동안 꺼져 있다', await resend.isDisabled(), `(${await resend.innerText()})`);
	for (let i = 0; i < 60 && (await resend.isDisabled()); i++) await sleep(300);
	await resend.click(); const code2 = await waitCode(ID, before + 2); await sleep(500);
	check('다시 받으면 새 메일, 안내 표시, 남은 시간 처음으로', !!code2 && /다시 보냈습니다/.test(await statusText()) && (await timeLeft()) >= 592 && (await boxes()) === '|||||', `(${await statusText()} / ${await timeLeft()}초)`);

	// ---------- 맞는 번호 → 3단계
	await page.keyboard.type(code2);
	await page.locator('#password-reset-account').waitFor({ timeout: 15000 }); await sleep(300);
	check('맞으면 새 비밀번호 화면으로 넘어가고 로그인 아이디를 보여 준다', (await stepOf()) === 'password' && (await page.locator('#password-reset-account').innerText()).trim() === EMAIL && (await heading()) === '새 비밀번호 설정', `(${(await page.locator('#password-reset-account').innerText()).trim()})`);
	check('새 비밀번호 칸에 포커스, 남은 시간 계속 표시', (await focused()) === 'password-reset-new' && (await timeLeft()) > 500, `(${await timeLeft()}초)`);
	await page.screenshot({ path: `${OUT}/panel-${MODE}-4-password.png` });
	await page.locator('#password-reset-new').fill(NEW); await page.locator('#password-reset-confirm').fill(NEW + 'x'); await page.locator('#password-reset-confirm').press('Enter'); await sleep(500);
	check('비밀번호 불일치는 화면 안에 표시', /일치하지 않습니다/.test(await alertText()) && count('confirm') === 0, `(${await alertText()})`);
	await page.locator('#password-reset-new').fill('short1!'); await page.locator('#password-reset-confirm').fill('short1!'); await page.locator('#password-reset-confirm').press('Enter');
	for (let i = 0; i < 20 && !/8자/.test(await alertText()); i++) await sleep(200);
	check('비밀번호 정책 오류도 화면 안에 표시되고 단계가 유지된다', /최소 8자/.test(await alertText()) && (await stepOf()) === 'password', `(${await alertText()})`);
	await page.locator('#password-reset-new').fill(NEW); await page.locator('#password-reset-confirm').fill(NEW); await page.locator('#password-reset-confirm').press('Enter');
	await page.locator('#email').waitFor({ timeout: 15000 }); await sleep(500);
	const toast = (await page.locator('[data-sonner-toast]').allInnerTexts()).join(' | ');
	check('변경되면 로그인 화면으로 돌아오고 아이디가 채워져 있다', (await page.locator('#email').inputValue()) === EMAIL && /비밀번호가 변경되었습니다/.test(toast) && (await page.locator('#password-reset').count()) === 0, `(${toast.slice(0, 40)})`);
	await page.locator('input[type="password"]').first().fill(OLD); await page.locator('button[type="submit"]').first().click(); await sleep(1500);
	check('이전 비밀번호로는 로그인되지 않는다', new URL(page.url()).pathname.startsWith('/auth'));
	const sts = await page.evaluate(async ({ API, b }) => { const out = []; for (let i = 0; i < 4; i++) out.push((await fetch(API + '/api/v1/auths/password/reset/request', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b) })).status); return out; }, { API, b: body(ID) });
	check('변경 성공 뒤 요청 횟수 초기화(다시 3번, 4번째 429)', JSON.stringify(sts) === '[200,200,200,429]', `(${JSON.stringify(sts)})`);
	await page.locator('input[type="password"]').first().fill(NEW); await page.locator('button[type="submit"]').first().click();
	await page.waitForURL((u) => !u.pathname.startsWith('/auth'), { timeout: 20000 }).catch(() => {});
	check('알려 준 아이디 + 새 비밀번호로 로그인', !new URL(page.url()).pathname.startsWith('/auth'));
	await ctx.close();

	if (EMP) {
		// ---------- 없는 사원번호: 화면이 글자까지 같다
		const c2 = await browser.newContext({ viewport: { width: 1280, height: 860 }, locale: 'ko-KR' }); await c2.addInitScript(() => localStorage.setItem('locale', 'ko-KR'));
		const p2 = await c2.newPage(); const calls0 = lines(APILOG).length;
		await p2.goto(BASE + '/auth'); await p2.locator('input[type="password"]').first().waitFor({ timeout: 90000 });
		await p2.getByRole('button', { name: LINK }).click(); await p2.locator('#password-reset-id').fill('9999999'); await p2.locator('#password-reset-id').press('Enter');
		await p2.locator('#password-reset-code-0').waitFor({ timeout: 10000 }); await sleep(1500);
		const unknownDesc = (await p2.locator('#password-reset p').first().innerText()).replace(/\s+/g, ' ').trim();
		check('없는 사원번호: 안내가 있는 사원번호와 글자까지 같고 메일은 안 나간다', unknownDesc === knownDesc && lines(APILOG).length === calls0, `(${unknownDesc})`);
		await p2.keyboard.type('123456');
		for (let i = 0; i < 30 && !(await p2.locator('#password-reset [role="alert"]').count()); i++) await sleep(200);
		const a2 = (await p2.locator('#password-reset [role="alert"]').allInnerTexts()).join(' ');
		check('없는 사원번호: 확인 단계 응답도 같은 문구, 아이디 없음', /올바르지 않거나 만료/.test(a2) && (await p2.locator('#password-reset-account').count()) === 0, `(${a2})`);
		// ---------- 아이디만 찾고 돌아가기 (비밀번호는 그대로)
		await p2.goto(BASE + '/auth'); await p2.locator('input[type="password"]').first().waitFor({ timeout: 90000 });
		await p2.getByRole('button', { name: LINK }).click(); const n0 = codesFor('1000001').length;
		await p2.locator('#password-reset-id').fill('1000001'); await p2.locator('#password-reset-id').press('Enter'); await p2.locator('#password-reset-code-0').waitFor({ timeout: 10000 });
		const c = await waitCode('1000001', n0 + 1); await p2.keyboard.type(c); await p2.locator('#password-reset-account').waitFor({ timeout: 15000 });
		await p2.getByRole('button', { name: '로그인으로 돌아가기' }).click(); await p2.locator('#email').waitFor({ timeout: 10000 });
		check('아이디만 확인하고 돌아가면 로그인 폼에 아이디가 채워진다', (await p2.locator('#email').inputValue()) === 'adm@example.com');
		await p2.locator('input[type="password"]').first().fill(OLD); await p2.locator('button[type="submit"]').first().click();
		await p2.waitForURL((u) => !u.pathname.startsWith('/auth'), { timeout: 20000 }).catch(() => {});
		check('…비밀번호는 바뀌지 않아 기존 비밀번호로 로그인된다', !new URL(p2.url()).pathname.startsWith('/auth'));
		await c2.close();
	}

	// ---------- 좁은 화면·어두운 화면 모양
	const c3 = await browser.newContext({ viewport: { width: 390, height: 780 }, colorScheme: 'dark', locale: 'ko-KR' }); await c3.addInitScript(() => localStorage.setItem('locale', 'ko-KR'));
	const p3 = await c3.newPage(); await p3.goto(BASE + '/auth'); await p3.locator('input[type="password"]').first().waitFor({ timeout: 90000 });
	await p3.getByRole('button', { name: LINK }).click(); await p3.locator('#password-reset-id').fill(EMP ? '7777777' : 'nobody@example.com'); await p3.locator('#password-reset-id').press('Enter');
	await p3.locator('#password-reset-code-0').waitFor({ timeout: 10000 }); await p3.keyboard.type('123'); await sleep(300);
	await p3.screenshot({ path: `${OUT}/panel-${MODE}-5-mobile-dark.png` });
	const overflow = await p3.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
	check('좁은 화면에서 가로로 넘치지 않는다', !overflow);
	await browser.close();
	const fail = results.filter((r) => !r).length; console.log(`\nRESULT pass=${results.length - fail} fail=${fail}`); process.exit(fail ? 1 : 0);
})().catch((e) => { console.error('ERR', String(e).slice(0, 600)); process.exit(1); });
