// SSO 로 들어왔을 때 브라우저에서 실제로 로그인된 채 메인 화면에 도착하는지
const { chromium } = require("playwright");
const BASE = process.env.BASE; const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const results = []; const check = (n, ok, d = "") => { results.push(!!ok); console.log((ok ? "PASS" : "FAIL") + "  " + n + " " + d); };
const who = (page) => page.evaluate(async () => { const t = sessionStorage.getItem("token"); if (!t) return null; const r = await fetch("/api/v1/auths/", { headers: { Authorization: "Bearer " + t } }); return r.ok ? (await r.json()).email : "status " + r.status; });
(async () => {
	const browser = await chromium.launch();
	const init = () => { localStorage.setItem("locale", "ko-KR"); localStorage.setItem("agreedToTerms", "true"); };
	// 1) 처음 들어온 브라우저
	const c1 = await browser.newContext({ viewport: { width: 1280, height: 860 }, locale: "ko-KR" }); await c1.addInitScript(init);
	const p1 = await c1.newPage();
	await p1.goto(BASE + "/login?empno=1000002&k=K-HONG-OK");
	await p1.waitForURL((u) => u.pathname === "/", { timeout: 30000 }).catch(() => {}); await sleep(2500);
	check("SSO 주소로 들어오면 메인 화면에 로그인된 채 도착", new URL(p1.url()).pathname === "/" && (await who(p1)) === "hong@example.com", "(" + new URL(p1.url()).pathname + " / " + (await who(p1)) + ")");
	check("주소창에 k 가 남지 않는다", !p1.url().includes("k="), "(" + p1.url() + ")");
	await p1.screenshot({ path: process.env.OUT + "/sso-1-landed.png" });
	// 2) 이미 같은 계정으로 로그인된 탭에서 다시 SSO
	await p1.goto(BASE + "/login?empno=1000002&k=K-HONG-OK");
	await p1.waitForURL((u) => u.pathname === "/", { timeout: 30000 }).catch(() => {}); await sleep(2500);
	check("이미 로그인된 탭에서 다시 들어와도 정상", new URL(p1.url()).pathname === "/" && (await who(p1)) === "hong@example.com", "(" + (await who(p1)) + ")");
	// 3) 다른 계정으로 로그인된 탭에서 SSO → SSO 로 확인된 사람으로 바뀐다
	await p1.goto(BASE + "/login?empno=1000001&k=K-ADMIN-OK");
	await p1.waitForURL((u) => u.pathname === "/", { timeout: 30000 }).catch(() => {}); await sleep(2500);
	check("다른 사번으로 들어오면 그 사람으로 바뀐다", (await who(p1)) === "adm@example.com", "(" + (await who(p1)) + ")");
	await c1.close();
	// 4) 실패: 로그인 화면 + 안내
	const c2 = await browser.newContext({ viewport: { width: 1280, height: 860 }, locale: "ko-KR" }); await c2.addInitScript(init);
	const p2 = await c2.newPage();
	await p2.goto(BASE + "/login?empno=1000002&k=WRONG"); await p2.locator("input[type=password]").first().waitFor({ timeout: 30000 }); await sleep(800);
	const toast = (await p2.locator("[data-sonner-toast]").allInnerTexts()).join(" | ");
	check("틀린 k: 로그인 화면으로 가고 실패 안내가 뜬다", new URL(p2.url()).pathname === "/auth" && toast.includes("SSO 인증에 실패했습니다.") && (await who(p2)) === null, "(" + toast + ")");
	await p2.screenshot({ path: process.env.OUT + "/sso-2-failed.png" });
	// 5) 실패 뒤에도 일반 로그인은 된다
	await p2.locator("#email").fill("hong@example.com"); await p2.locator("input[type=password]").first().fill("Vk7!pQz92m"); await p2.locator("button[type=submit]").first().click();
	await p2.waitForURL((u) => !u.pathname.startsWith("/auth"), { timeout: 20000 }).catch(() => {});
	check("SSO 실패 뒤에도 이메일·비밀번호 로그인은 그대로 된다", !new URL(p2.url()).pathname.startsWith("/auth"));
	await browser.close();
	const fail = results.filter((r) => !r).length; console.log("\\nRESULT pass=" + (results.length - fail) + " fail=" + fail); process.exit(fail ? 1 : 0);
})().catch((e) => { console.error("ERR", String(e).slice(0, 400)); process.exit(1); });
