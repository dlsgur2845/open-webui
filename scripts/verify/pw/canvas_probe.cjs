// 0.14.1 신규: 캔버스 편집 화면과 노트 편집 화면에서 타이머가 맨 위에 하나 보이는지 (큰 화면·모바일)
const { chromium } = require('playwright');
const UI = process.env.UI, OUT = process.env.OUT, PASS = 'Vk7!pQz92m';
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const probe = (page) => page.evaluate(() => {
	const onTop = (e) => { const r = e.getBoundingClientRect(); if (!r.width || !r.height) return false; const h = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); return !!h && e.contains(h); };
	const els = [...document.querySelectorAll('.session-timer')].filter(onTop);
	if (!els.length) return { count: 0, total: document.querySelectorAll('.session-timer').length };
	const r = els[0].getBoundingClientRect();
	return { count: els.length, text: els[0].innerText.replace(/\s+/g, ' ').trim(), inViewport: r.left >= 0 && r.right <= innerWidth && r.top >= 0, path: location.pathname };
});
(async () => {
	const browser = await chromium.launch(); let bad = 0;
	for (const [name, w, h] of [['desk', 1280, 800], ['mobile', 390, 780]]) {
		const ctx = await browser.newContext({ viewport: { width: w, height: h }, locale: 'ko-KR' });
		await ctx.addInitScript(() => { localStorage.setItem('locale', 'ko-KR'); localStorage.setItem('agreedToTerms', 'true'); });
		const page = await ctx.newPage();
		await page.goto(UI + '/auth'); await page.locator('input[type=password]').first().waitFor({ timeout: 90000 });
		await page.locator('#email').fill('adm@example.com'); await page.locator('input[type=password]').first().fill(PASS);
		await page.locator('button[type=submit]').first().click();
		await page.waitForURL((u) => !u.pathname.startsWith('/auth'), { timeout: 60000 }); await sleep(5000);
		const token = await page.evaluate(() => sessionStorage.getItem('token'));
		const H = { Authorization: 'Bearer ' + token };
		const canvas = await (await ctx.request.post(UI + '/api/v1/canvases/create', { headers: H, data: { title: '검사용 캔버스', data: {} } })).json();
		const note = await (await ctx.request.post(UI + '/api/v1/notes/create', { headers: H, data: { title: '검사용 노트', data: { content: { json: null, html: '<p>본문</p>', md: '본문' } }, meta: null, access_grants: [] } })).json();
		for (const [label, path] of [['canvas-editor', '/canvases/' + canvas.id], ['note-editor', '/notes/' + note.id]]) {
			await page.goto(UI + path); await sleep(4500);
			const info = await probe(page);
			const ok = info.count === 1 && info.inViewport && info.path === path;
			if (!ok) bad++;
			console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}/${label}  ${JSON.stringify(info)}`);
			await page.screenshot({ path: `${OUT}/p141-${name}-${label}.png` });
		}
		await ctx.close();
	}
	await browser.close(); console.log(`RESULT bad=${bad}`);
})().catch((e) => { console.error('ERR', String(e).slice(0, 400)); process.exit(1); });
