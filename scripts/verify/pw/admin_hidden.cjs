// DISABLE_ADMIN 서버에서 관리자 계정으로 들어갔을 때 화면이 일반 사용자와 같은지 비교한다.
//   USERWEB : DISABLE_ADMIN=true 서버   ADMINWEB : 같은 DB 를 보는 DISABLE_ADMIN=false 서버
const { chromium } = require('playwright');
const USERWEB = process.env.USERWEB, ADMINWEB = process.env.ADMINWEB, OUT = process.env.OUT;
const PASS = 'Vk7!pQz92m';
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const results = [];
const check = (name, ok, detail = '') => { results.push(!!ok); console.log(`${ok ? 'PASS' : 'FAIL'}  ${name} ${detail}`); };

async function survey(browser, base, email, label) {
	const ctx = await browser.newContext({ viewport: { width: 1440, height: 1000 }, locale: 'ko-KR' });
	await ctx.addInitScript(() => { localStorage.setItem('locale', 'ko-KR'); localStorage.setItem('agreedToTerms', 'true'); localStorage.setItem('dismissedUpdateToast', String(Date.now())); });
	const page = await ctx.newPage();
	const forbidden = [];
	page.on('response', (r) => { if (r.status() === 403 && r.url().includes('/api/')) forbidden.push(new URL(r.url()).pathname); });
	await page.goto(base + '/auth'); await page.locator('input[type="password"]').first().waitFor({ timeout: 60000 });
	await page.locator('#email').fill(email); await page.locator('input[type="password"]').first().fill(PASS);
	await page.locator('button[type="submit"]').first().click();
	await page.waitForURL((u) => !u.pathname.startsWith('/auth'), { timeout: 30000 }); await sleep(4000);
	const out = { label };
	out.role = await page.evaluate(async () => (await (await fetch('/api/v1/auths/', { headers: { Authorization: `Bearer ${sessionStorage.token}` } })).json()).role);
	// 화면 전체에서 버튼·링크·메뉴 항목의 글자를 모은다 (대화 목록처럼 계정마다 다른 것은 뺀다)
	const collect = async () => page.evaluate(() => [...new Set([...document.querySelectorAll('button, a, [role="menuitem"], [role="tab"]')]
		.map((e) => (e.getAttribute('aria-label') || e.innerText || '').replace(/\s+/g, ' ').trim()).filter((t) => t && t.length < 40))].sort());
	out.main = await collect();
	await page.screenshot({ path: `${OUT}/admin-${label}-main.png` });
	// 사용자 메뉴: 누르기 전후로 새로 생긴 항목만 모은다
	const diffOf = (x, y) => x.filter((t) => !y.includes(t));
	await page.locator('button[aria-label="사용자 메뉴"]').first().click(); await sleep(900);
	out.menu = diffOf(await collect(), out.main);
	await page.screenshot({ path: `${OUT}/admin-${label}-menu.png` });
	// 설정 창
	const settingsItem = page.locator('[role="menu"] >> text=/^설정$/').first();
	if (await settingsItem.count()) { await settingsItem.click(); } else { await page.getByText('설정', { exact: true }).first().click().catch(() => {}); }
	await sleep(1800);
	out.settings = diffOf(await collect(), [...out.main, ...out.menu]);
	await page.screenshot({ path: `${OUT}/admin-${label}-settings.png` });
	await page.keyboard.press('Escape'); await sleep(300);
	// 관리자 주소로 직접 가 본다
	await page.goto(base + '/admin'); await sleep(2500);
	out.adminPath = new URL(page.url()).pathname;
	await page.goto(base + '/workspace'); await sleep(2500);
	out.workspacePath = new URL(page.url()).pathname;
	out.workspace = await collect();
	out.forbidden = [...new Set(forbidden)];
	await ctx.close();
	return out;
}
const adminWords = /관리자|Admin Panel|Admin Settings|admin/i;
(async () => {
	const browser = await chromium.launch();
	const adminOnUser = await survey(browser, USERWEB, 'adm@example.com', 'adminOnUserWeb');
	const userOnUser = await survey(browser, USERWEB, 'usera@example.com', 'userOnUserWeb');
	const adminOnAdmin = await survey(browser, ADMINWEB, 'adm@example.com', 'adminOnAdminWeb');
	const diff = (a, b) => a.filter((x) => !b.includes(x) && !/이관 검사 대화/.test(x));
	console.log('사용자 웹·관리자 계정 메뉴:', JSON.stringify(adminOnUser.menu));
	console.log('사용자 웹·일반 계정 메뉴  :', JSON.stringify(userOnUser.menu));
	console.log('관리자 웹·관리자 계정 메뉴:', JSON.stringify(adminOnAdmin.menu));
	check('사용자 웹: 관리자 계정의 role 이 user 로 내려온다', adminOnUser.role === 'user', `(${adminOnUser.role})`);
	check('관리자 웹: 관리자 계정은 그대로 admin', adminOnAdmin.role === 'admin', `(${adminOnAdmin.role})`);
	const nameOnly = (t) => /^(Admin|User A)( \d+)?$/.test(t);
	const adminOnlyMenu = adminOnAdmin.menu.filter((t) => !adminOnUser.menu.includes(t) && !nameOnly(t));
	const adminOnlySettings = adminOnAdmin.settings.filter((t) => !adminOnUser.settings.includes(t));
	check('관리자 웹에는 관리 메뉴·설정 탭이 있다(비교 기준이 제대로 잡혔는지)', adminOnlyMenu.length > 0 && adminOnlySettings.length > 3, `(메뉴 ${adminOnlyMenu.length}개 ${JSON.stringify(adminOnlyMenu)}, 설정 탭 ${adminOnlySettings.length}개)`);
	check('사용자 웹에서도 메뉴·설정 창이 실제로 열렸다', adminOnUser.menu.length > 2 && userOnUser.menu.length > 2 && adminOnUser.settings.length > 3, `(메뉴 ${adminOnUser.menu.length}/${userOnUser.menu.length}개, 설정 ${adminOnUser.settings.length}/${userOnUser.settings.length}개)`);
	console.log('관리자 웹에만 있는 메뉴 항목:', JSON.stringify(adminOnAdmin.menu.filter((t) => !adminOnUser.menu.includes(t))));
	console.log('관리자 웹에만 있는 설정 항목:', JSON.stringify(adminOnAdmin.settings.filter((t) => !adminOnUser.settings.includes(t))).slice(0, 400));
	const menuA = adminOnUser.menu.filter((t) => !nameOnly(t)), menuU = userOnUser.menu.filter((t) => !nameOnly(t));
	check('사용자 웹: 관리자 계정의 사용자 메뉴가 일반 계정과 같다', JSON.stringify(menuA) === JSON.stringify(menuU), `(${JSON.stringify(diff(menuA, menuU))} / ${JSON.stringify(diff(menuU, menuA))})`);
	const extraMain = diff(adminOnUser.main, userOnUser.main).filter((t) => !/Admin$|User usera|^A$|^U$/.test(t));
	check('사용자 웹: 첫 화면의 버튼·링크가 일반 계정과 같다', extraMain.length === 0, `(관리자 계정에만 있는 것: ${JSON.stringify(extraMain).slice(0, 200)})`);
	const extraSettings = diff(adminOnUser.settings, userOnUser.settings);
	check('사용자 웹: 설정 창 항목이 일반 계정과 같다', extraSettings.length === 0, `(관리자 계정에만 있는 것: ${JSON.stringify(extraSettings).slice(0, 200)})`);
	const extraWs = diff(adminOnUser.workspace, userOnUser.workspace).filter((t) => !/Admin$|User usera|^A$|^U$/.test(t));
	check('사용자 웹: 워크스페이스 화면이 일반 계정과 같다', adminOnUser.workspacePath === userOnUser.workspacePath && extraWs.length === 0, `(${adminOnUser.workspacePath} / ${userOnUser.workspacePath}; ${JSON.stringify(extraWs).slice(0, 160)})`);
	check('사용자 웹: 화면 어디에도 "관리자" 글자가 든 버튼이 없다', ![...adminOnUser.main, ...adminOnUser.menu, ...adminOnUser.settings, ...adminOnUser.workspace].some((t) => /관리자/.test(t)), `(${[...adminOnUser.main, ...adminOnUser.menu, ...adminOnUser.settings].filter((t) => adminWords.test(t)).slice(0, 5)})`);
	check('사용자 웹: /admin 으로 직접 가도 들어가지 못한다', !adminOnUser.adminPath.startsWith('/admin'), `(${adminOnUser.adminPath})`);
	check('사용자 웹: 관리자 계정 화면이 막힌 API(403)를 부르지 않는다', adminOnUser.forbidden.length === 0, `(${JSON.stringify(adminOnUser.forbidden).slice(0, 200)})`);
	await browser.close();
	const fail = results.filter((r) => !r).length; console.log(`\nRESULT pass=${results.length - fail} fail=${fail}`); process.exit(fail ? 1 : 0);
})().catch((e) => { console.error('ERR', String(e).slice(0, 500)); process.exit(1); });
