// 브라우저 시계를 어긋나게 한 세션 검사 (서버 토큰 수명 3분).
//   A) 시계 +180초, 비밀번호 로그인: 바로 로그아웃되지 않고, 가만히 두면 서버 시간 기준 만료 시점에 로그아웃
//   B) 시계 +180초, SSO 로그인: 수명 절반 뒤 클릭 → 자동 연장 → 원래 만료 시점을 넘겨도 유지
//   C) 시계 -180초, 비밀번호 로그인: 가만히 두면 서버 시간 기준 만료 시점에 로그아웃(늦게까지 버티지 않음)
const { chromium } = require('playwright');
const UI = process.env.UI, API = process.env.API;
const PASS = 'Vk7!pQz92m';
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const results = []; const check = (n, ok, d = '') => { results.push(!!ok); console.log(`${ok ? 'PASS' : 'FAIL'}  ${n} ${d}`); };

async function shifted(browser, shiftSec) {
	const ctx = await browser.newContext({ viewport: { width: 1280, height: 860 }, locale: 'ko-KR' });
	await ctx.addInitScript((shiftMs) => {
		localStorage.setItem('locale', 'ko-KR'); localStorage.setItem('agreedToTerms', 'true');
		const RealDate = Date;
		class ShiftedDate extends RealDate { constructor(...a) { if (a.length === 0) super(RealDate.now() + shiftMs); else super(...a); } static now() { return RealDate.now() + shiftMs; } }
		window.Date = ShiftedDate;
	}, shiftSec * 1000);
	const page = await ctx.newPage();
	const log = { refresh: [], signout: [] };
	page.on('response', (r) => { if (r.url().includes('/auths/refresh')) log.refresh.push(r.status()); if (r.url().includes('/auths/signout')) log.signout.push(r.status()); });
	return { ctx, page, log };
}
// 0.13.5-fix1.4 부터 남은 시간은 상단 바의 .session-timer[data-remaining](초)로 읽는다. 맨 위에 보이는 것만 센다.
const badge = async (page) => page.evaluate(() => {
	const onTop = (e) => { const r = e.getBoundingClientRect(); if (!r.width || !r.height) return false; const h = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); return !!h && e.contains(h); };
	const el = [...document.querySelectorAll('.session-timer')].find(onTop);
	return el ? Number(el.getAttribute('data-remaining')) : null;
}).catch(() => null);
const onApp = (page) => !new URL(page.url()).pathname.startsWith('/auth');
async function passwordLogin(page, email) {
	await page.goto(UI + '/auth'); await page.locator('input[type="password"]').first().waitFor({ timeout: 60000 });
	await page.locator('#email').fill(email); await page.locator('input[type="password"]').first().fill(PASS);
	const t0 = Date.now(); await page.locator('button[type="submit"]').first().click();
	await page.waitForURL((u) => !u.pathname.startsWith('/auth'), { timeout: 30000 }); return t0;
}
async function idleUntilLogout(page, t0, label) {
	await sleep(Math.max(0, 20000 - (Date.now() - t0)));
	const rem = await badge(page);
	check(`${label}: 로그인 20초 뒤에도 유지, 남은 시간은 서버 기준(≈160초)`, onApp(page) && rem !== null && Math.abs(rem - 160) <= 6, `(남은 ${rem}초)`);
	let at = null;
	for (let i = 0; i < 400; i++) { if (!onApp(page)) { at = (Date.now() - t0) / 1000; break; } await sleep(500); if ((Date.now() - t0) / 1000 > 215) break; }
	check(`${label}: 가만히 두면 서버 만료 시점(≈180초)에 로그아웃`, at !== null && at >= 176 && at <= 190, `(${at === null ? '로그아웃 안 됨' : at.toFixed(1) + '초'})`);
	check(`${label}: 로그아웃 뒤 토큰이 지워져 있다`, (await page.evaluate(() => sessionStorage.getItem('token'))) === null);
}
(async () => {
	const browser = await chromium.launch();
	const A = await shifted(browser, 180), Bx = await shifted(browser, 180), C = await shifted(browser, -180);
	const jobA = (async () => { const t0 = await passwordLogin(A.page, 'adm@example.com'); await idleUntilLogout(A.page, t0, 'A(+180초, 비밀번호)'); check('A: 가만히 있는 동안 자동 연장 없음', A.log.refresh.length === 0, `(${A.log.refresh.length}건)`); })();
	const jobC = (async () => { const t0 = await passwordLogin(C.page, 'usera@example.com'); await idleUntilLogout(C.page, t0, 'C(-180초, 비밀번호)'); })();
	const jobB = (async () => {
		const { ctx, page, log } = Bx;
		const r = await ctx.request.get(`${API}/login?empno=1000002&k=K-HONG-OK`, { maxRedirects: 0, headers: { 'X-Forwarded-For': '10.20.30.40' } });
		const t0 = Date.now(); await page.goto(UI + '/auth'); await page.waitForURL((u) => u.pathname === '/', { timeout: 30000 }).catch(() => {});
		await sleep(Math.max(0, 20000 - (Date.now() - t0)));
		const rem = await badge(page);
		check('B(+180초, SSO): 로그인 20초 뒤에도 유지, 남은 시간은 서버 기준', r.status() === 302 && onApp(page) && rem !== null && Math.abs(rem - 160) <= 8, `(남은 ${rem}초)`);
		await page.mouse.click(5, 400); await sleep(1500);
		check('B: 수명 절반 전의 클릭은 연장하지 않는다', log.refresh.length === 0);
		await sleep(Math.max(0, 100000 - (Date.now() - t0)));
		const before = await page.evaluate(() => sessionStorage.getItem('token'));
		await page.mouse.click(5, 400); await sleep(3000);
		const after = await page.evaluate(() => sessionStorage.getItem('token'));
		check('B: 절반이 지난 뒤 클릭 → 자동 연장(200), 토큰 교체', log.refresh.includes(200) && before !== after && (await badge(page)) > 165, `(연장 ${JSON.stringify(log.refresh)}, 남은 ${await badge(page)}초)`);
		await sleep(Math.max(0, 195000 - (Date.now() - t0)));
		check('B: 처음 만료 시점을 넘겨도 세션 유지', onApp(page) && (await page.evaluate(() => sessionStorage.getItem('token'))) === after);
	})();
	await Promise.all([jobA, jobB, jobC]);
	await browser.close();
	const fail = results.filter((r) => !r).length; console.log(`\nRESULT pass=${results.length - fail} fail=${fail}`); process.exit(fail ? 1 : 0);
})().catch((e) => { console.error('ERR', String(e).slice(0, 500)); process.exit(1); });
