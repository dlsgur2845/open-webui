// 이용 동의 모달과 기능 토글(웹페이지 첨부·화면 캡처·개인정보 입력)의 화면 검사.
//   BASE: 기본값 서버   OFF: ENABLE_WEBPAGE_ATTACHMENT=false, ENABLE_USER_PERSONAL_INFO=false, ENABLE_IMAGE_CAPTURE=false 로 띄운 새 서버
//   두 서버 모두 ENABLE_CHANNELS=true 로 띄운다(채널 입력창의 캡처 버튼을 보기 위해). 계정: adm@example.com(관리자), usera@example.com
const { chromium } = require('playwright');
const BASE = process.env.BASE, OFF = process.env.OFF, OUT = process.env.OUT;
const PASS = 'Vk7!pQz92m';
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const results = []; const check = (n, ok, d = '') => { results.push(!!ok); console.log(`${ok ? 'PASS' : 'FAIL'}  ${n} ${d}`); };
async function login(page, base, email) {
	await page.goto(base + '/auth'); await page.locator('input[type=password]').first().waitFor({ timeout: 120000 });
	await page.locator('#email').fill(email); await page.locator('input[type=password]').first().fill(PASS);
	await page.locator('button[type=submit]').first().click();
	await page.waitForURL((u) => !u.pathname.startsWith('/auth'), { timeout: 60000 }); await sleep(3000);
}
// 입력창의 "더보기" 메뉴 → "첨부 파일" 하위 메뉴의 항목 글자를 모은다
async function attachItems(page) {
	await page.goto(page.url().split('/').slice(0, 3).join('/') + '/'); await sleep(3500);
	await page.locator('#input-menu-button').first().click(); await sleep(700);
	await page.getByRole('menuitem', { name: /첨부 파일/ }).first().click(); await sleep(700);
	const items = await page.evaluate(() => [...document.querySelectorAll('[role="menuitem"]')].map((e) => e.innerText.replace(/\s+/g, ' ').trim()).filter(Boolean));
	await page.keyboard.press('Escape');
	return items;
}
async function profileText(page, base) {
	await page.goto(base + '/settings/profile'); await sleep(3500);
	return page.evaluate(() => document.body.innerText);
}
(async () => {
	// 통화 화면을 열어 보려면 마이크가 필요하다 → 가짜 장치를 쓴다
	const browser = await chromium.launch({ args: ['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream'] });

	// ---------- 이용 동의 모달 (동의 기록이 없는 브라우저)
	{
		const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 }, locale: 'ko-KR' });
		await ctx.addInitScript(() => { localStorage.setItem('locale', 'ko-KR'); });
		const page = await ctx.newPage();
		await login(page, BASE, 'adm@example.com');
		const agree = page.getByRole('button', { name: '동의하기' });
		check('동의 기록이 없으면 이용 동의 모달이 뜬다', await agree.isVisible().catch(() => false));
		if (OUT) await page.screenshot({ path: OUT + '/agreement.png' });
		await page.keyboard.press('Escape'); await sleep(400);
		await page.mouse.click(5, 5); await sleep(400);
		check('Escape·바깥 클릭으로는 닫히지 않는다', await agree.isVisible().catch(() => false));
		await agree.click(); await sleep(600);
		check('동의하기를 누르면 닫히고 기록이 남는다', !(await agree.isVisible().catch(() => false)) && !!(await page.evaluate(() => localStorage.getItem('agreedToTerms'))));
		await page.reload(); await sleep(4000);
		check('다시 열어도 모달이 뜨지 않는다', !(await agree.isVisible().catch(() => false)));
		// 설정 화면으로 바로 들어온 첫 방문: 설정 창(화면 전체)이 동의 창을 가리면 안 된다
		for (const path of ['/settings/general', '/admin']) {
			await page.evaluate(() => localStorage.removeItem('agreedToTerms'));
			await page.goto(BASE + path); await sleep(5000);
			const top = await page.evaluate(() => {
				const btn = [...document.querySelectorAll('button')].find((b) => /동의하기/.test(b.innerText));
				if (!btn) return { button: false };
				const r = btn.getBoundingClientRect(); const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
				return { button: true, topmost: !!hit && btn.contains(hit), title: (btn.closest('.modal')?.querySelector('h1')?.innerText || '').trim(), path: location.pathname, modals: document.querySelectorAll('.modal').length };
			});
			check(`설정 화면(${path})으로 바로 들어와도 동의 창이 맨 위에 보인다`, top.button && top.topmost, JSON.stringify(top));
			check(`동의 창 제목이 한글이다 (${path})`, top.title === '이용 동의', `(${top.title})`);
			if (OUT) await page.screenshot({ path: `${OUT}/agreement-over${path.replace(/\//g, '_')}.png` });
			await page.getByRole('button', { name: '동의하기' }).click().catch(() => {}); await sleep(800);
			check(`동의하면 닫히고 아래의 설정 화면이 그대로 남는다 (${path})`, !(await agree.isVisible().catch(() => false)) && new URL(page.url()).pathname.startsWith('/settings'), `(${new URL(page.url()).pathname})`);
		}
		// 로그인 직후 변경 내역 모달이 자동으로 뜨지 않는다
		check('변경 내역 모달이 자동으로 뜨지 않는다', !(await page.getByText("What's New", { exact: false }).first().isVisible().catch(() => false)) && !(await page.getByText('새로운 기능', { exact: false }).first().isVisible().catch(() => false)));
		await ctx.close();
	}

	// ---------- 기능 토글: 기본값 서버 vs 꺼 둔 서버
	for (const [label, base, expectOn] of [['기본값 서버', BASE, true], ['토글을 끈 서버', OFF, false]]) {
		if (!base) continue;
		const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 }, locale: 'ko-KR', permissions: ['microphone', 'camera'] });
		await ctx.addInitScript(() => { localStorage.setItem('locale', 'ko-KR'); localStorage.setItem('agreedToTerms', 'true'); });
		const page = await ctx.newPage();
		await login(page, base, 'adm@example.com');
		const items = await attachItems(page).catch((e) => ['ERR ' + String(e).slice(0, 120)]);
		const hasWeb = items.some((t) => /웹페이지 첨부/.test(t));
		check(`${label}: 첨부 메뉴가 열리고 "웹페이지 첨부"가 ${expectOn ? '있다' : '없다'}`, items.length >= 1 && !items[0].startsWith('ERR') && hasWeb === expectOn, JSON.stringify(items).slice(0, 200));
		const text = await profileText(page, base);
		const loaded = /프로필|이름|자기소개/.test(text);
		check(`${label}: 프로필 설정에 성별·생년월일이 ${expectOn ? '있다' : '없다'}`, loaded && /성별/.test(text) === expectOn && /생년월일/.test(text) === expectOn, `(화면 로드 ${loaded}, 성별 ${/성별/.test(text)}, 생년월일 ${/생년월일/.test(text)})`);
		if (OUT) await page.screenshot({ path: `${OUT}/profile-${expectOn ? 'on' : 'off'}.png` });

		// 웹페이지 첨부의 다른 입구: 입력창의 # · @ 명령에 주소를 쳤을 때 나오는 첨부 항목
		const URLTEXT = 'https://example.com/attach-test';
		for (const prefix of ['#', '@']) {
			await page.goto(base + '/'); await sleep(3500);
			// 입력창은 쓰던 글을 기억하므로 먼저 비운다(명령 글자는 글의 첫머리나 공백 뒤에서만 동작한다)
			await page.locator('#chat-input').first().click(); await page.keyboard.press('ControlOrMeta+A'); await page.keyboard.press('Backspace'); await sleep(300);
			await page.keyboard.type(prefix + URLTEXT); await sleep(1800);
			const offered = await page.evaluate((u) => [...document.querySelectorAll('button')].filter((b) => !b.closest('#chat-input') && b.innerText.includes(u)).length, URLTEXT);
			check(`${label}: 입력창의 "${prefix}주소" 명령에 웹 첨부 항목이 ${expectOn ? '나온다' : '나오지 않는다'}`, (offered > 0) === expectOn, `(항목 ${offered}개)`);
			if (OUT) await page.screenshot({ path: `${OUT}/command-${prefix === '#' ? 'hash' : 'at'}-${expectOn ? 'on' : 'off'}.png` });
			await page.keyboard.press('Escape'); await page.keyboard.press('ControlOrMeta+A'); await page.keyboard.press('Backspace'); await sleep(300);
		}
		// 주소창의 ?load-url= : 켜져 있으면 "링크 열기" 확인 창이 뜬다(확인은 누르지 않는다 — 바깥 주소를 읽으러 가지 않게)
		await page.goto(base + '/?load-url=' + encodeURIComponent(URLTEXT)); await sleep(4500);
		const asked = await page.getByText('링크 열기', { exact: false }).first().isVisible().catch(() => false);
		check(`${label}: 주소창의 ?load-url= 이 ${expectOn ? '확인 창을 띄운다' : '무시된다'}`, asked === expectOn, `(확인 창 ${asked})`);
		await page.keyboard.press('Escape').catch(() => {});

		// 화면 캡처의 다른 입구: 채널 입력창의 메뉴
		const token = await page.evaluate(() => sessionStorage.getItem('token'));
		const created = await ctx.request.post(base + '/api/v1/channels/create', { headers: { Authorization: 'Bearer ' + token }, data: { name: 'capture-check', description: '', access_grants: [] } });
		const channel = created.ok() ? await created.json() : null;
		if (channel?.id) {
			await page.goto(base + '/channels/' + channel.id); await sleep(4500);
			// 탭 구조 때문에 뒤에 깔린 채팅 화면에도 같은 id 의 버튼이 있다 → 보이는 것 중 마지막(채널 입력창)을 누른다
			await page.locator('#input-menu-button:visible').last().click().catch(() => {}); await sleep(900);
			const menu = await page.evaluate(() => [...document.querySelectorAll('button')].map((b) => b.innerText.replace(/\s+/g, ' ').trim()).filter((t) => /파일 업로드|캡처|Upload Files|Capture/.test(t)));
			const hasCapture = menu.some((t) => /캡처|Capture/.test(t));
			check(`${label}: 채널 입력창 메뉴가 열리고 "캡처"가 ${expectOn ? '있다' : '없다'}`, menu.length >= 1 && hasCapture === expectOn, JSON.stringify(menu));
			if (OUT) await page.screenshot({ path: `${OUT}/channel-menu-${expectOn ? 'on' : 'off'}.png` });
		} else {
			check(`${label}: 채널을 만들 수 있다(ENABLE_CHANNELS=true 로 띄웠는지 확인)`, false, `(${created.status()} ${(await created.text()).slice(0, 120)})`);
		}

		// 화면 캡처의 또 다른 입구: 음성 통화 화면의 카메라(화면 공유) 버튼. 주소창의 ?call=true 로 통화 화면을 연다
		await page.goto(base + '/?call=true'); await sleep(4000);
		await page.getByRole('button', { name: /^확인$/ }).first().click().catch(() => {}); await sleep(5000);
		const callButtons = await page.evaluate(() => [...document.querySelectorAll('button[aria-label]')].map((b) => b.getAttribute('aria-label')).filter((t) => /카메라|음소거|통화 종료/.test(t)));
		check(`${label}: 통화 화면이 열리고 카메라 버튼이 ${expectOn ? '있다' : '없다'}`, callButtons.includes('음소거') && callButtons.includes('카메라') === expectOn, JSON.stringify(callButtons));
		if (OUT) await page.screenshot({ path: `${OUT}/call-${expectOn ? 'on' : 'off'}.png` });
		await ctx.close();
	}
	await browser.close();
	const fail = results.filter((r) => !r).length; console.log(`\nRESULT pass=${results.length - fail} fail=${fail}`); process.exit(fail ? 1 : 0);
})().catch((e) => { console.error('ERR', String(e).slice(0, 600)); process.exit(1); });
