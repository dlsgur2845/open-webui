// 외부 모델 서버가 HTTP 200 응답 "안에서" 준 오류(스트림 도중의 error 청크, finish_reason == 'error', data: 접두 없는 JSON 줄,
// 비스트리밍 200 본문의 error)의 원문이 화면·웹소켓·DB 어디에도 나가지 않는지 본다. 실제 화면으로 대화를 보낸다.
//   UI: 서버 주소   CONTAINER: 그 서버의 컨테이너 이름(로그 확인용)
// 서버는 새 DB 에 OPENAI_API_BASE_URL=가짜 모델 서버(fake_llm.py)로 떠 있어야 한다. 가짜 서버는 오류에 'SECRET-LEAK …' 문자열을 싣는다.
const { chromium } = require('playwright');
const { execFileSync } = require('child_process');
const UI = process.env.UI, CONTAINER = process.env.CONTAINER, OUT = process.env.OUT;
const PASS = 'Vk7!pQz92m';
const FIXED_KO = '문제가 발생했습니다. 관리자에게 문의하세요.';
const FIXED_EN = 'An error occurred. Please contact the administrator.';
const SECRET = 'SECRET-LEAK';
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const results = [];
const check = (name, ok, detail = '') => { results.push(!!ok); console.log(`${ok ? 'PASS' : 'FAIL'}  ${name} ${detail}`); };

(async () => {
	const browser = await chromium.launch();
	const ctx = await browser.newContext({ viewport: { width: 1280, height: 860 }, locale: 'ko-KR' });
	await ctx.addInitScript(() => { localStorage.setItem('locale', 'ko-KR'); localStorage.setItem('agreedToTerms', 'true'); });
	const page = await ctx.newPage();
	let frames = [];
	page.on('websocket', (ws) => ws.on('framereceived', (f) => { if (typeof f.payload === 'string') frames.push(f.payload); }));

	// 첫 가입자가 관리자다. 관리자는 등록하지 않은 모델도 쓸 수 있다
	await ctx.request.post(UI + '/api/v1/auths/signup', { data: { name: 'Admin', email: 'adm@example.com', password: PASS } });
	await page.goto(UI + '/auth'); await page.locator('input[type=password]').first().waitFor({ timeout: 90000 });
	await page.locator('#email').fill('adm@example.com'); await page.locator('input[type=password]').first().fill(PASS);
	await page.locator('button[type=submit]').first().click();
	await page.waitForURL((u) => !u.pathname.startsWith('/auth'), { timeout: 60000 }); await sleep(4000);
	const token = await page.evaluate(() => sessionStorage.getItem('token'));
	const H = { Authorization: 'Bearer ' + token };
	await ctx.request.get(UI + '/api/models', { headers: H });
	// 비스트리밍으로 보내는 모델 두 개를 만든다(모델 매개변수 stream_response=false)
	for (const m of [{ id: 'err-200json-ns', base: 'err-200json' }, { id: 'err-finish-ns', base: 'err-finish' }]) {
		const r = await ctx.request.post(UI + '/api/v1/models/create', { headers: H, data: { id: m.id, name: m.id, base_model_id: m.base, meta: {}, params: { stream_response: false }, is_active: true, access_grants: [] } });
		if (!r.ok()) console.log('모델 등록 실패', m.id, r.status(), (await r.text()).slice(0, 120));
	}

	const cases = [
		['err-midstream', '스트림 도중 error 청크'],
		['err-finish', "스트림의 finish_reason == 'error'"],
		['err-rawline', 'data: 접두 없는 JSON 오류 줄'],
		['err-200json-ns', '비스트리밍 200 본문의 error'],
		['err-finish-ns', "비스트리밍 finish_reason == 'error'"]
	];
	for (const [model, label] of cases) {
		frames = [];
		const toasts = new Set();
		await page.goto(UI + '/?models=' + encodeURIComponent(model)); await sleep(3500);
		const input = page.locator('#chat-input').first();
		await input.waitFor({ timeout: 30000 }); await input.click();
		await page.keyboard.type('안녕'); await page.keyboard.press('Enter');
		let bubble = false;
		for (let i = 0; i < 40 && !bubble; i++) {
			await sleep(500);
			for (const t of await page.locator('[data-sonner-toast]').allInnerTexts().catch(() => [])) toasts.add(t.replace(/\s+/g, ' ').trim());
			bubble = (await page.getByText(FIXED_KO).count()) > 0;
		}
		await sleep(1500);
		for (const t of await page.locator('[data-sonner-toast]').allInnerTexts().catch(() => [])) toasts.add(t.replace(/\s+/g, ' ').trim());
		const bodyText = await page.evaluate(() => document.body.innerText);
		const chatId = (new URL(page.url()).pathname.match(/^\/c\/([^/]+)/) || [])[1];
		const saved = chatId ? await (await ctx.request.get(UI + '/api/v1/chats/' + chatId, { headers: H })).text() : '';
		const all = frames.join('\n');
		if (OUT) await page.screenshot({ path: `${OUT}/stream-error-${model}.png` });
		check(`[${label}] 화면에 고정 문구가 나온다`, bubble, `(${model})`);
		check(`[${label}] 화면·토스트에 원문이 없다`, !bodyText.includes(SECRET) && ![...toasts].some((t) => t.includes(SECRET)), `(토스트: ${JSON.stringify([...toasts]).slice(0, 160)})`);
		check(`[${label}] 토스트가 떴다면 번역된 고정 문구다`, [...toasts].filter((t) => t).every((t) => t.includes(FIXED_KO) || !/error|오류|SECRET/i.test(t)), `(${JSON.stringify([...toasts]).slice(0, 160)})`);
		check(`[${label}] 웹소켓 프레임에 원문이 없고 고정 문구가 실려 온다`, !all.includes(SECRET) && all.includes(FIXED_EN), `(프레임 ${frames.length}개)`);
		check(`[${label}] 저장된 대화에 원문이 없고 고정 문구가 남는다`, !!chatId && !saved.includes(SECRET) && saved.includes(FIXED_EN), `(chat ${chatId ? chatId.slice(0, 8) : '없음'}, ${saved.length}자)`);
	}
	await browser.close();

	if (CONTAINER) {
		let log = '';
		try { log = execFileSync('docker', ['logs', '--since', '10m', CONTAINER], { encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'], maxBuffer: 64 * 1024 * 1024 }); } catch (e) { log = String(e.stdout || '') + String(e.stderr || ''); }
		try { log += execFileSync('sh', ['-c', `docker logs --since 10m ${CONTAINER} 2>&1 >/dev/null`], { encoding: 'utf8', maxBuffer: 64 * 1024 * 1024 }); } catch (e) { /* 무시 */ }
		const lines = log.split('\n').filter((l) => l.includes('Provider returned error') && l.includes(SECRET));
		check('서버 로그에는 원문이 남는다(Provider returned error …)', lines.length >= cases.length, `(${lines.length}줄)`);
	}
	const fail = results.filter((r) => !r).length;
	console.log(`\nRESULT pass=${results.length - fail} fail=${fail}`);
	process.exit(fail ? 1 : 0);
})().catch((e) => { console.error('ERR', String(e).slice(0, 500)); process.exit(1); });
