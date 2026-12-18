// 0.14.0: 화면 전체를 덮는 설정 창·모바일 탭 서랍에서도 타이머가 보이고 동작하는지. 서버 토큰 수명 3분.
const { chromium } = require('playwright');
const UI = process.env.UI, OUT = process.env.OUT;
const PASS = 'Vk7!pQz92m';
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const results = []; const check = (n, ok, d = '') => { results.push(!!ok); console.log(`${ok ? 'PASS' : 'FAIL'}  ${n} ${d}`); };
// 맨 위에 실제로 보이는 타이머들
const visible = (page) => page.evaluate(() => {
	const onTop = (e) => { const r = e.getBoundingClientRect(); if (!r.width || !r.height) return false; const h = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); return !!h && e.contains(h); };
	const all = [...document.querySelectorAll('.session-timer')];
	return { dom: all.length, top: all.filter(onTop).map((t) => { const r = t.getBoundingClientRect(); return { remaining: Number(t.dataset.remaining), text: t.innerText.replace(/\s+/g, ' ').trim(), x: Math.round(r.left), y: Math.round(r.top), inside: r.left >= 0 && r.right <= innerWidth, inModal: !!t.closest('.modal'), red: t.className.includes('text-red-600') }; }) };
});
async function login(page, email) {
	await page.goto(UI + '/auth'); await page.locator('input[type=password]').first().waitFor({ timeout: 180000 });
	await page.locator('#email').fill(email); await page.locator('input[type=password]').first().fill(PASS);
	await page.locator('button[type=submit]').first().click();
	await page.waitForURL((u) => !u.pathname.startsWith('/auth'), { timeout: 60000 });
	await page.locator('.session-timer').first().waitFor({ timeout: 20000 });
}
(async () => {
	const browser = await chromium.launch();

	// ---------- 큰 화면: 관리 설정 창
	{
		const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 }, locale: 'ko-KR' });
		await ctx.addInitScript(() => { localStorage.setItem('locale', 'ko-KR'); localStorage.setItem('agreedToTerms', 'true'); });
		const page = await ctx.newPage();
		const refresh = []; page.on('response', (r) => { if (r.url().includes('/auths/refresh')) refresh.push(r.status()); });
		const errors = []; page.on('pageerror', (e) => errors.push(String(e).slice(0, 120)));
		await login(page, 'adm@example.com'); const t0 = Date.now();
		await page.goto(UI + '/admin'); await sleep(4000);
		let v = await visible(page);
		check('큰 화면·관리 설정 창: 맨 위에 보이는 타이머가 하나, 창 안의 머리줄 오른쪽', v.top.length === 1 && v.top[0].inModal && v.top[0].inside && v.top[0].x > 1000 && v.top[0].y < 40, JSON.stringify(v));
		check('표기는 mm:ss 연장', /^\d{2}:\d{2} 연장$/.test(v.top[0]?.text || ''), `(${v.top[0]?.text})`);
		// 다른 설정 항목으로 옮겨도 그대로
		await page.locator('#settings-tabs-container [role="tab"]').nth(3).click().catch(() => {}); await sleep(1200);
		v = await visible(page);
		check('설정 항목을 바꿔도 타이머는 그대로 하나', v.top.length === 1 && v.top[0].inModal, JSON.stringify(v.top));
		// 설정 창의 연장 버튼
		await sleep(Math.max(0, 12000 - (Date.now() - t0)));
		const before = (await visible(page)).top[0]?.remaining;
		await page.locator('.modal .session-timer button').click(); await sleep(1500);
		const after = (await visible(page)).top[0]?.remaining;
		check('설정 창 안의 연장 버튼: 갱신 200, 남은 시간이 돌아간다', refresh.length === 1 && refresh[0] === 200 && before <= 170 && after >= 177, `(${before} → ${after}, ${JSON.stringify(refresh)})`);
		const tExt = Date.now();
		if (OUT) await page.screenshot({ path: OUT + '/settings-desk.png', clip: { x: 0, y: 0, width: 1280, height: 140 } });
		// 설정 창을 연 채로 만료가 다가오면 경고 창이 설정 창 위에 뜬다
		await sleep(Math.max(0, 122500 - (Date.now() - tExt)));
		const modalTitle = page.getByText('세션 만료 경고');
		const warnOnTop = await page.evaluate(() => { const el = [...document.querySelectorAll('*')].find((e) => e.childElementCount === 0 && e.textContent.trim() === '세션 만료 경고'); if (!el) return 'none'; const r = el.getBoundingClientRect(); const h = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); return !!h && (el === h || el.contains(h) || h.contains(el)); });
		check('설정 창을 연 채 1분 이하: 경고 창이 설정 창 위에 보인다', (await modalTitle.isVisible().catch(() => false)) && warnOnTop === true, `(${warnOnTop})`);
		if (OUT) await page.screenshot({ path: OUT + '/settings-warning.png', clip: { x: 0, y: 0, width: 1280, height: 520 } });
		await page.getByRole('button', { name: '연장하기' }).click(); await sleep(1500);
		v = await visible(page);
		check('경고 창에서 연장: 설정 창은 그대로 열려 있고 타이머가 돌아간다', v.top.length === 1 && v.top[0].inModal && v.top[0].remaining >= 176 && !v.top[0].red, JSON.stringify(v.top));
		// 설정 창을 닫으면 탭 줄의 타이머가 다시 보인다
		await page.locator('#settings-tabs-container button', { hasText: '뒤로' }).first().click(); await sleep(1500);
		v = await visible(page);
		check('설정 창을 닫으면 탭 줄의 타이머가 하나 보인다', v.top.length === 1 && !v.top[0].inModal && v.top[0].x > 1000, JSON.stringify(v));
		check('화면 오류 없음', errors.length === 0, `(${errors.join(' | ')})`);
		await ctx.close();
	}

	// ---------- 모바일: 탭 서랍(워크스페이스), 설정 창, 서랍을 닫은 뒤
	{
		const ctx = await browser.newContext({ viewport: { width: 390, height: 780 }, locale: 'ko-KR' });
		await ctx.addInitScript(() => { localStorage.setItem('locale', 'ko-KR'); localStorage.setItem('agreedToTerms', 'true'); });
		const page = await ctx.newPage();
		const refresh = []; page.on('response', (r) => { if (r.url().includes('/auths/refresh')) refresh.push(r.status()); });
		// 워크스페이스를 열 수 있는 계정이어야 탭 서랍이 뜬다(일반 사용자는 권한이 없으면 채팅으로 돌아간다)
		await login(page, 'adm@example.com'); const t0 = Date.now();
		await sleep(6000); // 로그인 토스트가 상단을 가리는 동안은 건너뛴다
		let v = await visible(page);
		check('모바일·채팅: 상단 바의 타이머 하나', v.top.length === 1 && v.top[0].inside && v.top[0].y < 20, JSON.stringify(v));
		await page.goto(UI + '/workspace'); await sleep(3500);
		v = await visible(page);
		check('모바일·탭 서랍(워크스페이스): 서랍의 탭 줄에 타이머 하나', v.top.length === 1 && v.top[0].inside && v.top[0].y < 20, JSON.stringify(v));
		if (OUT) await page.screenshot({ path: OUT + '/drawer-mobile.png', clip: { x: 0, y: 0, width: 390, height: 120 } });
		await sleep(Math.max(0, 12000 - (Date.now() - t0)));
		const before = (await visible(page)).top[0]?.remaining;
		await page.evaluate(() => { const onTop = (e) => { const r = e.getBoundingClientRect(); if (!r.width) return false; const h = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); return !!h && e.contains(h); }; [...document.querySelectorAll('.session-timer')].find(onTop)?.querySelector('button')?.click(); });
		await sleep(1500);
		const after = (await visible(page)).top[0]?.remaining;
		check('서랍의 연장 버튼: 갱신 200, 남은 시간이 돌아간다', refresh.length === 1 && refresh[0] === 200 && before <= 170 && after >= 177, `(${before} → ${after})`);
		// 서랍 닫기
		{ const btns = page.locator('button[aria-label="탭 숨기기"], button[aria-label="Hide tabs"]'); const n = await btns.count(); for (let i = 0; i < n; i++) { if (await btns.nth(i).isVisible()) { await btns.nth(i).click({ timeout: 5000 }); break; } } }
		await sleep(1500);
		v = await visible(page);
		check('서랍을 닫으면 채팅 상단 바의 타이머 하나', v.top.length === 1 && v.top[0].inside && v.top[0].remaining >= 170, JSON.stringify(v));
		// 모바일 설정 창
		await page.goto(UI + '/admin'); await sleep(3500);
		v = await visible(page);
		check('모바일·설정 창: 머리줄에 타이머 하나', v.top.length === 1 && v.top[0].inModal && v.top[0].inside, JSON.stringify(v));
		if (OUT) await page.screenshot({ path: OUT + '/settings-mobile.png', clip: { x: 0, y: 0, width: 390, height: 140 } });
		await ctx.close();
	}
	await browser.close();
	const fail = results.filter((r) => !r).length; console.log(`\nRESULT pass=${results.length - fail} fail=${fail}`); process.exit(fail ? 1 : 0);
})().catch((e) => { console.error('ERR', String(e).slice(0, 600)); process.exit(1); });
