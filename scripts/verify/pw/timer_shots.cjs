// 로그아웃 타이머가 화면별·폭별로 어디에 놓이는지 캡처하고, 다른 요소와 겹치는지 잰다.
const { chromium } = require('playwright');
const UI = process.env.UI, API = process.env.API, OUT = process.env.OUT, TAG = process.env.TAG || 'new';
const PASS = 'Vk7!pQz92m';
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function login(page, email) {
	await page.goto(UI + '/auth'); await page.locator('input[type=password]').first().waitFor({ timeout: 90000 });
	await page.locator('#email').fill(email); await page.locator('input[type=password]').first().fill(PASS);
	await page.locator('button[type=submit]').first().click();
	await page.waitForURL((u) => !u.pathname.startsWith('/auth'), { timeout: 60000 }); await sleep(6000); // 로그인 토스트가 사라질 때까지
}
// 타이머 상자와 겹치는 다른 클릭 대상(버튼·링크·탭)을 찾는다
const probe = (page) => page.evaluate(() => {
	// 0.14.0: 설정 창·모바일 탭 서랍이 상단 바를 덮으므로, 맨 위에 실제로 보이는 타이머만 센다
	const onTop = (e) => { const r = e.getBoundingClientRect(); if (!r.width || !r.height) return false; const h = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); return !!h && e.contains(h); };
	const els = [...document.querySelectorAll('.session-timer')].filter(onTop);
	if (els.length === 0) return { count: 0 };
	const t = els[0], r = t.getBoundingClientRect();
	const hits = [];
	for (const el of document.querySelectorAll('button, a, [role=tab], input, h1')) {
		if (t.contains(el) || el.contains(t) || !onTop(el)) continue;
		const b = el.getBoundingClientRect();
		if (b.width === 0 || b.height === 0) continue;
		const cs = getComputedStyle(el); if (cs.visibility === 'hidden' || cs.display === 'none') continue;
		if (b.left < r.right - 0.5 && b.right > r.left + 0.5 && b.top < r.bottom - 0.5 && b.bottom > r.top + 0.5) hits.push((el.getAttribute('aria-label') || el.textContent || el.tagName).trim().slice(0, 30));
	}
	return { count: els.length, text: t.innerText.replace(/\s+/g, ' ').trim(), box: [Math.round(r.left), Math.round(r.top), Math.round(r.width), Math.round(r.height)], inViewport: r.left >= 0 && r.right <= innerWidth && r.top >= 0, overlaps: hits };
});
(async () => {
	const browser = await chromium.launch();
	let bad = 0;
	for (const [name, w, h, dark] of [['desk', 1280, 800, false], ['dark', 1280, 800, true], ['narrow', 820, 700, false], ['mobile', 390, 780, false]]) {
		const ctx = await browser.newContext({ viewport: { width: w, height: h }, locale: 'ko-KR', colorScheme: dark ? 'dark' : 'light' });
		await ctx.addInitScript((d) => { localStorage.setItem('locale', 'ko-KR'); localStorage.setItem('agreedToTerms', 'true'); localStorage.setItem('theme', d ? 'dark' : 'light'); }, dark);
		const page = await ctx.newPage();
		await login(page, 'adm@example.com');
		const token = await page.evaluate(() => sessionStorage.getItem('token'));
		const res = await ctx.request.post(API + '/api/v1/chats/new', { headers: { Authorization: 'Bearer ' + token }, data: { chat: { title: '분기 보고서 초안을 검토하고 문장을 다듬어 달라는 긴 제목의 대화', models: [], history: { messages: {}, currentId: null }, messages: [] } } });
		const chatId = (await res.json()).id;
		const pages = [['home', '/'], ['chat', '/c/' + chatId]];
		if (!dark) pages.push(['workspace', '/workspace'], ['notes', '/notes'], ['admin', '/admin'], ['playground', '/playground'],
			// 0.14.1 신규 화면
			['library', '/library'], ['canvases', '/library/canvases'], ['artifacts', '/library/artifacts']);
		for (const [label, path] of pages) {
			if (path !== '/') { await page.goto(UI + path); await sleep(3500); }
			const info = await probe(page);
			const ok = info.count === 1 && info.inViewport && info.overlaps.length === 0;
			if (!ok) bad++;
			console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}/${label}  ${JSON.stringify(info)}`);
			await page.screenshot({ path: `${OUT}/${TAG}-${name}-${label}.png`, clip: { x: 0, y: 0, width: w, height: Math.min(h, 300) } });
		}
		await ctx.close();
	}
	await browser.close();
	console.log(`\nRESULT bad=${bad}`);
})().catch((e) => { console.error('ERR', String(e).slice(0, 400)); process.exit(1); });
