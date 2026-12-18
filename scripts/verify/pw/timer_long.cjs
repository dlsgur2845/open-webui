// 토큰 수명을 바꿔 가며(8시간·60분·3일) 타이머 표기와 자리를 확인한다. 끝나면 3분으로 되돌린다.
const { chromium } = require('playwright');
const UI = process.env.UI, API = process.env.API, OUT = process.env.OUT;
const PASS = 'Vk7!pQz92m';
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const results = []; const check = (n, ok, d = '') => { results.push(!!ok); console.log(`${ok ? 'PASS' : 'FAIL'}  ${n} ${d}`); };
async function setExpiry(request, value) {
	const r = await request.post(API + '/api/v1/auths/signin', { data: { email: 'adm@example.com', password: PASS } });
	const token = (await r.json()).token, h = { Authorization: 'Bearer ' + token };
	const cfg = await (await request.get(API + '/api/v1/auths/admin/config', { headers: h })).json();
	cfg.JWT_EXPIRES_IN = value;
	const res = await request.post(API + '/api/v1/auths/admin/config', { headers: h, data: cfg });
	return (await res.json()).JWT_EXPIRES_IN;
}
const state = (page) => page.evaluate(() => {
	const onTop = (e) => { const r = e.getBoundingClientRect(); if (!r.width || !r.height) return false; const h = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); return !!h && e.contains(h); };
	const all = [...document.querySelectorAll('.session-timer')].filter(onTop); const t = all[0]; if (!t) return { count: 0 };
	const r = t.getBoundingClientRect(); const hits = [];
	for (const el of document.querySelectorAll('button, a, [role=tab], input, h1')) {
		if (t.contains(el) || el.contains(t) || !onTop(el)) continue; const b = el.getBoundingClientRect(); if (!b.width || !b.height) continue;
		const cs = getComputedStyle(el); if (cs.visibility === 'hidden' || cs.display === 'none') continue;
		if (b.left < r.right - 0.5 && b.right > r.left + 0.5 && b.top < r.bottom - 0.5 && b.bottom > r.top + 0.5) hits.push((el.getAttribute('aria-label') || el.textContent || el.tagName).trim().slice(0, 24));
	}
	return { count: all.length, text: t.innerText.replace(/\s+/g, ' ').trim(), red: t.className.includes('text-red-600'), width: Math.round(r.width), inside: r.left >= 0 && r.right <= innerWidth, overlaps: hits, label: t.getAttribute('aria-label') };
});
(async () => {
	const browser = await chromium.launch();
	try {
		for (const [value, re, labelRe] of [['8h', /^7:59:\d{2} 연장$/, /7시간 59분 남음/], ['60m', /^59:\d{2} 연장$/, /59분 \d+초 남음/], ['3d', /^2일 23시간 연장$/, /2일 23시간 남음/]]) {
			const api = await browser.newContext(); const applied = await setExpiry(api.request, value); await api.close();
			for (const [vp, w] of [['큰 화면', 1280], ['모바일', 390]]) {
				const ctx = await browser.newContext({ viewport: { width: w, height: 800 }, locale: 'ko-KR' });
				await ctx.addInitScript(() => { localStorage.setItem('locale', 'ko-KR'); localStorage.setItem('agreedToTerms', 'true'); });
				const page = await ctx.newPage();
				await page.goto(UI + '/auth'); await page.locator('input[type=password]').first().waitFor({ timeout: 90000 });
				await page.locator('#email').fill('usera@example.com'); await page.locator('input[type=password]').first().fill(PASS);
				await page.locator('button[type=submit]').first().click();
				await page.waitForURL((u) => !u.pathname.startsWith('/auth'), { timeout: 60000 });
				await page.locator('.session-timer').first().waitFor({ timeout: 15000 }); await sleep(5500);
				const s = await state(page);
				check(`수명 ${applied} · ${vp}: 표기와 자리`, re.test(s.text) && labelRe.test(s.label || '') && s.count === 1 && s.inside && s.overlaps.length === 0 && !s.red, JSON.stringify(s));
				if (OUT) await page.screenshot({ path: `${OUT}/timer-${value}-${w}.png`, clip: { x: 0, y: 0, width: w, height: 60 } });
				await ctx.close();
			}
		}
	} finally {
		const api = await browser.newContext(); console.log('되돌림 →', await setExpiry(api.request, '3m')); await api.close();
		await browser.close();
	}
	const fail = results.filter((r) => !r).length; console.log(`\nRESULT pass=${results.length - fail} fail=${fail}`); process.exit(fail ? 1 : 0);
})().catch((e) => { console.error('ERR', String(e).slice(0, 500)); process.exit(1); });
