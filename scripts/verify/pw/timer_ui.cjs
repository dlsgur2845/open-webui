// 로그아웃 타이머(상단 바의 "시계 mm:ss [연장]") 동작 검사. 서버 토큰 수명 3분 기준.
const { chromium } = require('playwright');
const UI = process.env.UI, OUT = process.env.OUT;
const PASS = 'Vk7!pQz92m';
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const results = []; const check = (n, ok, d = '') => { results.push(!!ok); console.log(`${ok ? 'PASS' : 'FAIL'}  ${n} ${d}`); };
const timer = (page) => page.locator('.session-timer').first();
const remaining = async (page) => Number(await timer(page).getAttribute('data-remaining', { timeout: 5000 }).catch(() => NaN));
const text = async (page) => (await timer(page).innerText({ timeout: 5000 }).catch(() => '')).replace(/\s+/g, ' ').trim();
const state = (page) => page.evaluate(() => {
	const onTop = (e) => { const r = e.getBoundingClientRect(); if (!r.width || !r.height) return false; const h = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); return !!h && e.contains(h); };
	const all = [...document.querySelectorAll('.session-timer')].filter(onTop); const t = all[0]; if (!t) return { count: 0 };
	const r = t.getBoundingClientRect(); const hits = [];
	for (const el of document.querySelectorAll('button, a, [role=tab], input, h1')) {
		if (t.contains(el) || el.contains(t) || !onTop(el)) continue; const b = el.getBoundingClientRect(); if (!b.width || !b.height) continue;
		const cs = getComputedStyle(el); if (cs.visibility === 'hidden' || cs.display === 'none') continue;
		if (b.left < r.right - 0.5 && b.right > r.left + 0.5 && b.top < r.bottom - 0.5 && b.bottom > r.top + 0.5) hits.push((el.getAttribute('aria-label') || el.textContent || el.tagName).trim().slice(0, 24));
	}
	return { count: all.length, red: t.className.includes('text-red-600'), box: [Math.round(r.left), Math.round(r.top), Math.round(r.width)], inside: r.left >= 0 && r.right <= innerWidth, overlaps: hits, label: t.getAttribute('aria-label') };
});
(async () => {
	const browser = await chromium.launch();
	const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 }, locale: 'ko-KR' });
	await ctx.addInitScript(() => { localStorage.setItem('locale', 'ko-KR'); localStorage.setItem('agreedToTerms', 'true'); });
	const page = await ctx.newPage();
	const refresh = []; page.on('response', (r) => { if (r.url().includes('/auths/refresh')) refresh.push(r.status()); });
	const errors = []; page.on('pageerror', (e) => errors.push(String(e).slice(0, 120)));

	await page.goto(UI + '/auth'); await page.locator('input[type=password]').first().waitFor({ timeout: 90000 });
	await page.locator('#email').fill('usera@example.com'); await page.locator('input[type=password]').first().fill(PASS);
	await page.locator('button[type=submit]').first().click();
	await page.waitForURL((u) => !u.pathname.startsWith('/auth'), { timeout: 60000 });
	const t0 = Date.now();
	await timer(page).waitFor({ timeout: 15000 });

	// 1) 표기와 감소
	const a = await remaining(page), ta = await text(page); await sleep(3000); const b = await remaining(page), tb = await text(page);
	check('표기는 "mm:ss 연장" (예전 긴 문구 없음)', /^\d{2}:\d{2} 연장$/.test(ta) && !(await page.content()).includes('남음</'), `(${ta})`);
	check('1초에 1씩 줄어든다', a - b >= 2 && a - b <= 4 && a <= 180 && a >= 170, `(${a} → ${b}, ${ta} → ${tb})`);
	const s1 = await state(page);
	check('타이머는 하나만, 화면 안에, 다른 버튼과 겹치지 않는다', s1.count === 1 && s1.inside && s1.overlaps.length === 0, JSON.stringify(s1));
	check('낭독기용 문구가 말로 읽힌다', /자동 로그아웃까지 \d+분 \d+초 남음/.test(s1.label || ''), `(${s1.label})`);
	check('평소에는 강조(빨강)가 없다', s1.red === false);

	// 2) 연장 버튼
	const btn = timer(page).locator('button');
	const tokenBefore = await page.evaluate(() => sessionStorage.getItem('token'));
	await sleep(Math.max(0, 12000 - (Date.now() - t0)));
	const before = await remaining(page);
	await page.mouse.move(640, 600);
	await btn.click(); await sleep(1500);
	const after = await remaining(page), tokenAfter = await page.evaluate(() => sessionStorage.getItem('token'));
	check('"연장"을 누르면 서버에 갱신 요청(200) 1건, 남은 시간이 처음으로 돌아간다', refresh.length === 1 && refresh[0] === 200 && before <= 170 && after >= 177, `(${before} → ${after}, 요청 ${JSON.stringify(refresh)})`);
	check('토큰이 새 것으로 바뀐다', tokenBefore !== tokenAfter && !!tokenAfter);
	check('누른 직후에는 버튼이 잠긴다(연타 방지)', await btn.isDisabled());
	if (OUT) await page.screenshot({ path: OUT + '/timer-after-extend.png', clip: { x: 0, y: 0, width: 1280, height: 120 } });
	await sleep(10500);
	check('10초 뒤 다시 누를 수 있다', await btn.isEnabled());
	const tExt = Date.now();

	// 3) 화면 분할·사이드바를 열어도 한 번만, 겹치지 않게
	await page.locator('button[aria-label="화면 분할"], button[aria-label="Split screen"]').first().click().catch(() => {}); await sleep(1200);
	const s2 = await state(page);
	check('화면을 분할해도 타이머는 오른쪽 위에 하나', s2.count === 1 && s2.inside && s2.overlaps.length === 0 && s2.box[0] > 1000, JSON.stringify(s2));
	if (OUT) await page.screenshot({ path: OUT + '/timer-split.png', clip: { x: 0, y: 0, width: 1280, height: 200 } });
	await page.locator('button[aria-label="화면 분할"], button[aria-label="Split screen"]').first().click().catch(() => {}); await sleep(800);
	await page.setViewportSize({ width: 700, height: 800 }); await sleep(1500);
	const s3 = await state(page);
	check('창을 좁혀 상단 바가 바뀌어도 타이머는 하나, 겹치지 않는다', s3.count === 1 && s3.inside && s3.overlaps.length === 0, JSON.stringify(s3));
	await page.setViewportSize({ width: 1280, height: 800 }); await sleep(1500);
	const s4 = await state(page);
	check('다시 넓히면 탭 줄로 돌아온다', s4.count === 1 && s4.inside && s4.overlaps.length === 0 && s4.box[0] > 1000, JSON.stringify(s4));

	// 4) 1분 미만: 빨강 강조 + 경고 창, 경고 창에서 연장하면 평소 상태로
	await sleep(Math.max(0, 122500 - (Date.now() - tExt)));
	const r5 = await remaining(page), s5 = await state(page);
	const modal = page.getByText('세션 만료 경고');
	// 이 시점에는 경고 창이 화면을 덮으므로 '맨 위에 보이는 타이머'는 없다 — 강조 여부는 DOM 의 타이머에서 직접 읽는다
	const red5 = await page.evaluate(() => [...document.querySelectorAll('.session-timer')].filter((t) => t.getBoundingClientRect().width > 0).every((t) => t.className.includes('text-red-600')));
	check('1분 이하로 내려가면 빨강으로 강조된다', r5 <= 60 && r5 > 0 && red5 === true, `(남은 ${r5}초, ${await text(page)})`);
	check('같은 시점에 경고 창이 뜬다', await modal.isVisible().catch(() => false));
	if (OUT) await page.screenshot({ path: OUT + '/timer-soon.png', clip: { x: 0, y: 0, width: 1280, height: 420 } });
	await page.getByRole('button', { name: '연장하기' }).click(); await sleep(1500);
	const r6 = await remaining(page), s6 = await state(page);
	check('경고 창에서 연장하면 시간이 돌아가고 강조가 풀린다', r6 >= 176 && s6.red === false && !(await modal.isVisible().catch(() => false)), `(남은 ${r6}초)`);
	check('화면 오류 없음', errors.length === 0, `(${errors.join(' | ')})`);

	await browser.close();
	const fail = results.filter((r) => !r).length; console.log(`\nRESULT pass=${results.length - fail} fail=${fail}`); process.exit(fail ? 1 : 0);
})().catch((e) => { console.error('ERR', String(e).slice(0, 500)); process.exit(1); });
