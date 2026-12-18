// 이미 로그인된 탭에서 SSO 로 다시 들어오는 경우를 새 화면 코드로 검사한다.
// 개발 서버(5173)가 화면, 컨테이너(8080)가 서버다. SSO 요청은 브라우저의 쿠키 저장소로 직접 보내고(리다이렉트는 따라가지 않음)
// 이어서 개발 서버의 /auth 를 연다 — 쿠키는 포트가 달라도 같은 호스트면 공유된다.
const { chromium } = require('playwright');
const UI = process.env.UI, API = process.env.API, OUT = process.env.OUT;
const PASS = 'Vk7!pQz92m';
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const results = []; const check = (n, ok, d = '') => { results.push(!!ok); console.log(`${ok ? 'PASS' : 'FAIL'}  ${n} ${d}`); };
const who = (page) => page.evaluate(async (API) => { const t = sessionStorage.getItem('token'); if (!t) return null; const r = await fetch(API + '/api/v1/auths/', { headers: { Authorization: 'Bearer ' + t } }); return r.ok ? (await r.json()).email : 'status ' + r.status; }, API);
const toasts = async (page) => (await page.locator('[data-sonner-toast]').allInnerTexts()).join(' | ');
(async () => {
	const browser = await chromium.launch();
	const init = () => { localStorage.setItem('locale', 'ko-KR'); localStorage.setItem('agreedToTerms', 'true'); };
	const sso = async (ctx, empno, k) => { const r = await ctx.request.get(`${API}/login?empno=${empno}&k=${k}`, { maxRedirects: 0, headers: { 'X-Forwarded-For': '10.20.30.40' } }); return r.status(); };
	const land = async (page) => { await page.goto(UI + '/auth'); await page.waitForURL((u) => u.pathname === '/', { timeout: 30000 }).catch(() => {}); await sleep(2500); };
	const login = async (page, email) => { await page.goto(UI + '/auth'); await page.locator('input[type="password"]').first().waitFor({ timeout: 60000 }); await page.locator('#email').fill(email); await page.locator('input[type="password"]').first().fill(PASS); await page.locator('button[type="submit"]').first().click(); await page.waitForURL((u) => !u.pathname.startsWith('/auth'), { timeout: 30000 }); await sleep(2000); };

	// 1) 처음 들어온 브라우저
	const c1 = await browser.newContext({ viewport: { width: 1280, height: 860 }, locale: 'ko-KR' }); await c1.addInitScript(init);
	const p1 = await c1.newPage();
	check('SSO 요청은 302', (await sso(c1, '1000002', 'K-HONG-OK')) === 302);
	await land(p1);
	check('처음 들어온 브라우저: 메인에 로그인된 채 도착', new URL(p1.url()).pathname === '/' && (await who(p1)) === 'hong@example.com', `(${new URL(p1.url()).pathname} / ${await who(p1)})`);

	// 2) 같은 계정으로 로그인된 탭에서 다시 SSO (예전 토큰이 탭에 남아 있는 상태)
	const oldToken = await p1.evaluate(() => sessionStorage.getItem('token'));
	await sso(c1, '1000002', 'K-HONG-OK');
	await land(p1);
	const t2 = await toasts(p1);
	check('이미 로그인된 탭에서 다시 들어와도 로그인이 유지된다', new URL(p1.url()).pathname === '/' && (await who(p1)) === 'hong@example.com', `(${new URL(p1.url()).pathname} / ${await who(p1)})`);
	check('…새 토큰으로 바뀌었고 "세션 만료" 안내가 뜨지 않는다', (await p1.evaluate(() => sessionStorage.getItem('token'))) !== oldToken && !t2.includes('만료'), `(${t2})`);

	// 3) 다른 계정으로 로그인된 탭에서 SSO → SSO 로 확인된 사람으로 바뀐다
	await sso(c1, '1000001', 'K-ADMIN-OK');
	await land(p1);
	check('다른 사번으로 들어오면 그 사람으로 바뀐다', new URL(p1.url()).pathname === '/' && (await who(p1)) === 'adm@example.com', `(${await who(p1)})`);
	await c1.close();

	// 4) 비밀번호로 로그인한 탭(쿠키는 HttpOnly) 에서 SSO
	const c2 = await browser.newContext({ viewport: { width: 1280, height: 860 }, locale: 'ko-KR' }); await c2.addInitScript(init);
	const p2 = await c2.newPage(); await login(p2, 'hong@example.com');
	check('비밀번호 로그인 직후', (await who(p2)) === 'hong@example.com');
	await sso(c2, '1000002', 'K-HONG-OK'); await land(p2);
	check('비밀번호로 로그인한 탭에서 SSO 로 다시 들어와도 유지', new URL(p2.url()).pathname === '/' && (await who(p2)) === 'hong@example.com' && !(await toasts(p2)).includes('만료'), `(${await who(p2)} / ${await toasts(p2)})`);

	// 5) 로그아웃하면 남은 쿠키로 다시 로그인되지 않는다
	await p2.locator('button[aria-label="사용자 메뉴"]').first().click(); await sleep(600);
	await p2.locator('[role="menu"] >> text=/^로그아웃$/').first().click();
	await p2.locator('input[type="password"]').first().waitFor({ timeout: 20000 }); await sleep(1500);
	check('로그아웃하면 로그인 화면에 머문다(쿠키로 다시 들어가지 않음)', new URL(p2.url()).pathname === '/auth' && (await who(p2)) === null);
	await p2.goto(UI + '/'); await sleep(3000);
	check('…다시 열어도 로그인 화면', new URL(p2.url()).pathname === '/auth');

	// 6) SSO 실패: 로그인된 탭은 그대로, 안내만 뜬다
	await login(p2, 'hong@example.com');
	const st = await sso(c2, '1000002', 'WRONG');
	await p2.goto(UI + '/auth?error=' + encodeURIComponent('SSO 인증에 실패했습니다.')); await sleep(2500);
	check('SSO 가 실패해도 기존 로그인은 끊기지 않는다', st === 302 && (await who(p2)) === 'hong@example.com' && (await toasts(p2)).includes('SSO 인증에 실패했습니다.'), `(${await who(p2)} / ${await toasts(p2)})`);
	await c2.close();

	// 7) 예전 토큰만 있고 쿠키가 없는 탭(토큰 만료 등)은 이전처럼 로그인 화면으로
	const c3 = await browser.newContext({ viewport: { width: 1280, height: 860 }, locale: 'ko-KR' }); await c3.addInitScript(init);
	const p3 = await c3.newPage(); await login(p3, 'hong@example.com');
	const stale = await p3.evaluate(() => sessionStorage.getItem('token'));
	// 다른 브라우저에서 같은 계정으로 로그인 → 이 탭의 토큰은 무효가 된다
	const c4 = await browser.newContext(); const r = await c4.request.post(API + '/api/v1/auths/signin', { data: { email: 'hong@example.com', password: PASS } }); await c4.close();
	await p3.goto(UI + '/'); await p3.locator('input[type="password"]').first().waitFor({ timeout: 30000 }).catch(() => {}); await sleep(1500);
	check('무효가 된 토큰만 있는 탭은 로그인 화면으로 간다(이전과 같음)', r.ok() && new URL(p3.url()).pathname === '/auth' && (await p3.evaluate(() => sessionStorage.getItem('token'))) !== stale);
	await c3.close();

	await browser.close();
	const fail = results.filter((r) => !r).length; console.log(`\nRESULT pass=${results.length - fail} fail=${fail}`); process.exit(fail ? 1 : 0);
})().catch((e) => { console.error('ERR', String(e).slice(0, 500)); process.exit(1); });
