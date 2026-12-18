// SSO 확인은 통과했지만 계정이 없는 사람: 로그인 화면 + "등록된 계정이 없습니다" 안내 + 가입 링크.
// 운영 빌드(화면과 서버가 같은 주소) 기준. BASE=http://localhost:3999
const { chromium } = require('playwright');
const BASE = process.env.BASE, OUT = process.env.OUT;
const NO_ACCOUNT = '등록된 계정이 없습니다. 회원가입 후 이용해 주세요.';
const FAILED = 'SSO 인증에 실패했습니다.';
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const results = []; const check = (n, ok, d = '') => { results.push(!!ok); console.log(`${ok ? 'PASS' : 'FAIL'}  ${n} ${d}`); };
const toasts = async (page) => (await page.locator('[data-sonner-toast]').allInnerTexts()).join(' | ');
(async () => {
	const browser = await chromium.launch();
	const ctx = await browser.newContext({ viewport: { width: 1280, height: 860 }, locale: 'ko-KR' });
	await ctx.addInitScript(() => { localStorage.setItem('locale', 'ko-KR'); localStorage.setItem('agreedToTerms', 'true'); });
	const page = await ctx.newPage();

	// 1) 스냅샷에는 있지만 계정이 없는 사번
	await page.goto(BASE + '/login?empno=1000004&k=K-NOACCOUNT-OK');
	await page.locator('input[type="password"]').first().waitFor({ timeout: 60000 });
	const t0 = Date.now(); await sleep(800);
	const first = await toasts(page);
	check('계정이 없으면 로그인 화면에 머문다', new URL(page.url()).pathname === '/auth' && (await page.evaluate(() => sessionStorage.getItem('token'))) === null, `(${new URL(page.url()).pathname})`);
	check('"등록된 계정이 없습니다. 회원가입 후 이용해 주세요." 안내가 뜬다', first.includes(NO_ACCOUNT) && !first.includes(FAILED), `(${first})`);
	check('주소창에 k 가 남지 않는다', !page.url().includes('k='));
	check('기존 로그인 화면 그대로: 이메일·비밀번호 입력과 로그인 버튼', (await page.locator('#email').count()) === 1 && (await page.locator('button[type="submit"]').first().isVisible()));
	const signup = page.getByRole('button', { name: '가입', exact: false }).first();
	check('가입 링크가 보인다', await signup.isVisible().catch(() => false), `(${await signup.textContent().catch(() => null)})`);
	if (OUT) await page.screenshot({ path: OUT + '/sso-noaccount.png' });
	await sleep(Math.max(0, 6500 - (Date.now() - t0)));
	check('안내는 6초 뒤에도 보인다(읽을 시간)', (await toasts(page)).includes(NO_ACCOUNT));
	await sleep(Math.max(0, 13000 - (Date.now() - t0)));
	check('13초 뒤에는 사라진다', !(await toasts(page)).includes(NO_ACCOUNT));
	await signup.click(); await sleep(600);
	check('가입 링크를 누르면 가입 양식(이름 입력)이 나온다', (await page.locator('#name').count()) === 1);
	if (OUT) await page.screenshot({ path: OUT + '/sso-noaccount-signup.png' });

	// 2) 스냅샷에 없는 사번도 같은 안내
	await page.goto(BASE + '/login?empno=5555555&k=K-NOSNAPSHOT-OK');
	await page.locator('input[type="password"]').first().waitFor({ timeout: 60000 }); await sleep(800);
	check('스냅샷에 없는 사번도 같은 안내', (await toasts(page)).includes(NO_ACCOUNT), `(${await toasts(page)})`);

	// 3) SSO 확인에 실패하면(계정이 없는 사번이라도) 일반 실패 문구
	const c2 = await browser.newContext({ viewport: { width: 1280, height: 860 }, locale: 'ko-KR' });
	await c2.addInitScript(() => { localStorage.setItem('locale', 'ko-KR'); localStorage.setItem('agreedToTerms', 'true'); });
	const p2 = await c2.newPage();
	await p2.goto(BASE + '/login?empno=1000004&k=WRONG');
	await p2.locator('input[type="password"]').first().waitFor({ timeout: 60000 }); await sleep(800);
	const t2 = await toasts(p2);
	check('SSO 확인에 실패하면 계정 유무를 알려 주지 않는다', t2.includes(FAILED) && !t2.includes(NO_ACCOUNT), `(${t2})`);

	await browser.close();
	const fail = results.filter((r) => !r).length; console.log(`\nRESULT pass=${results.length - fail} fail=${fail}`); process.exit(fail ? 1 : 0);
})().catch((e) => { console.error('ERR', String(e).slice(0, 500)); process.exit(1); });
