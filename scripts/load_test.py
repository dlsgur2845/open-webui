#!/usr/bin/env python3
"""Concurrent-request load test against a server that is already running (production included).

THIS FILE IS ASCII-ONLY ON PURPOSE (comments and messages in English, unlike the rest of the repo).
It is carried by hand into closed-network servers, and transfer paths that re-encode text
(e.g. UTF-8 -> CP949) break any non-ASCII source file with "utf-8 codec can't decode byte ...".
Keep it ASCII: python3 -c "open('scripts/load_test.py', encoding='ascii').read()"

Standard library only. Run it from a PC that can reach the server, or copy it into the web container:

    docker cp load_test.py <web container>:/tmp/load_test.py
    docker exec -it -e LOADTEST_PASSWORD='<test account password>' <web container> \\
        python3 /tmp/load_test.py --base http://localhost:8080 --email <test account> --model <model id>

What it does: raises the number of simultaneous requests level by level, fires each level at the
same instant, and prints successes, failures and response times. It stops at the first level that
fails (--keep-going continues to the end).

Data:    nothing is created or deleted. Only reads, plus chat requests that are not saved as chats.
         The only thing that changes is the test account's login session (signing in with --email
         ends that account's other browser session). The script signs out when it exits.
Caution: while a level is failing, real users of the same server may also hang for tens of
         seconds or see errors. The chat scenario calls the real model server (short question,
         limited answer length).

Auth (one of): --email + password (env LOADTEST_PASSWORD, otherwise prompted) - use a normal-user test account
               env LOADTEST_TOKEN - a token or API key you already have

Scenarios (--scenarios, comma separated, default chat):
    chat     one chat (POST /api/chat/completions). The path where 'Model not found' appeared
    models   model list (GET /api/models). Page load and the model selector
    session  session check (GET /api/v1/auths/). Page load and the logout timer. Not usable with an API key
    chats    chat list (GET /api/v1/chats/?page=1). The sidebar
    open     page load - config, session, model list, chat list in sequence. Everyone logging in at once

Exit code: 0 all ok, 1 there were failures, 3 a single request did not come back to normal, 2 could not start.
"""
import argparse, atexit, collections, getpass, json, os, ssl, sys, threading, time
import urllib.error, urllib.request

try:  # never die on a character the terminal cannot show (server messages may be non-ASCII)
    sys.stdout.reconfigure(errors="backslashreplace")
except Exception:
    pass

p = argparse.ArgumentParser(description="Concurrent-request load test", formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
p.add_argument("--base", required=True, help="server address, e.g. http://localhost:8080")
p.add_argument("--email", help="test account email (normal user). Password: env LOADTEST_PASSWORD or prompt")
p.add_argument("--model", help="model id for the chat scenario (id of a model shown in the model selector)")
p.add_argument("--scenarios", default="chat")
p.add_argument("--levels", default="5,10,20,30,40", help="simultaneous requests per level. Default 5,10,20,30,40")
p.add_argument("--rounds", type=int, default=1, help="repetitions per level")
p.add_argument("--keep-going", action="store_true", help="continue to the next level even after failures")
p.add_argument("--prompt", default="hi")
p.add_argument("--max-tokens", type=int, default=8, help="answer length limit for chat")
p.add_argument("--timeout", type=float, default=150, help="time limit per request (seconds)")
p.add_argument("--recover-wait", type=int, default=300, help="how long to wait for the server to recover after failures (seconds). Default 300")
p.add_argument("--insecure", action="store_true", help="do not verify the https certificate")
p.add_argument("--yes", action="store_true", help="skip the confirmation before starting")
args = p.parse_args()

BASE = args.base.rstrip("/")
LEVELS = [int(x) for x in args.levels.split(",") if x.strip()]
SCENARIOS = [s.strip() for s in args.scenarios.split(",") if s.strip()]
KNOWN = ("chat", "models", "session", "chats", "open")
CTX = ssl._create_unverified_context() if args.insecure else None
TOKEN = os.environ.get("LOADTEST_TOKEN", "")
SIGNIN_ERROR = ""
PASSWORD = None  # set only when signed in with --email (used to sign in again if the token expires)
OK = "ok"


def die(msg):
    print("!! " + msg)
    sys.exit(2)


def call(method, path, body=None, token=None, timeout=None):
    """(status code, start of body, seconds). Connection failure or timeout gives status code 0."""
    headers = {"Accept": "application/json"}
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout or args.timeout, context=CTX) as r:
            return r.status, r.read(4000).decode("utf-8", "replace"), time.time() - t0
    except urllib.error.HTTPError as e:
        return e.code, e.read(4000).decode("utf-8", "replace"), time.time() - t0
    except Exception as e:  # connection refused, timeout, ...
        return 0, "%s: %s" % (type(e).__name__, e), time.time() - t0


def chat_body():
    return {"model": args.model, "messages": [{"role": "user", "content": args.prompt}], "stream": False, "max_tokens": args.max_tokens}


def run_scenario(name):
    """One run of a scenario: (status code, body, seconds). 'open' returns its first failing request, else the last one."""
    if name == "chat":
        return call("POST", "/api/chat/completions", chat_body(), TOKEN)
    if name == "models":
        return call("GET", "/api/models", token=TOKEN)
    if name == "session":
        return call("GET", "/api/v1/auths/", token=TOKEN)
    if name == "chats":
        return call("GET", "/api/v1/chats/?page=1", token=TOKEN)
    t0 = time.time()
    last = None
    for method, path in (("GET", "/api/config"), ("GET", "/api/v1/auths/"), ("GET", "/api/models"), ("GET", "/api/v1/chats/?page=1")):
        last = call(method, path, token=TOKEN)
        if not 200 <= last[0] < 300:
            break
    return last[0], last[1], time.time() - t0


def signin():
    """Sign in with --email and replace TOKEN. Returns None on failure (reason in SIGNIN_ERROR), else the response dict."""
    global TOKEN, SIGNIN_ERROR
    st, text, _ = call("POST", "/api/v1/auths/signin", {"email": args.email, "password": PASSWORD}, timeout=60)
    if st != 200:
        SIGNIN_ERROR = "HTTP %s %s" % (st, text[:160])
        return None
    info = json.loads(text)
    TOKEN = info["token"]
    return info


def probe(name):
    """A single request. If the token expired (401, the test ran longer than the token lifetime), sign in again and retry once."""
    st, text, took = run_scenario(name)
    if st == 401 and PASSWORD and signin():
        print("        (token expired - signed in again)")
        st, text, took = run_scenario(name)
    return st, text, took


def classify(status, text):
    if 200 <= status < 300:
        return OK
    if "Model not found" in text:
        return "Model not found"
    if "QueuePool limit" in text:
        return "DB pool exhausted (shown in body)"
    if status == 0:
        return "connection failed / timeout"
    if status in (401, 403):
        return "auth (%d)" % status
    if status == 429:
        return "rate limited (429)"
    return "HTTP %d" % status


# -- check the arguments
for s in SCENARIOS:
    if s not in KNOWN:
        die("unknown scenario: %s (available: %s)" % (s, ", ".join(KNOWN)))
if "chat" in SCENARIOS and not args.model:
    die("the chat scenario needs --model")
if not TOKEN and not args.email:
    die("give --email, or set env LOADTEST_TOKEN")

st, text, _ = call("GET", "/health", timeout=20)
if st != 200:
    die("cannot reach the server: %s/health -> %s %s" % (BASE, st, text[:120]))

if not TOKEN:
    PASSWORD = os.environ.get("LOADTEST_PASSWORD") or getpass.getpass("test account password: ")
    info = signin()
    if not info:
        die("sign-in failed: " + SIGNIN_ERROR)
    # however the script ends (normal exit, stopped midway, Ctrl-C), invalidate the token it obtained
    atexit.register(lambda: call("POST", "/api/v1/auths/signout", token=TOKEN, timeout=20))
    print("signed in: %s (role=%s)" % (args.email, info.get("role")))
    if info.get("role") == "admin":
        print("   note: an admin account skips the model access check, so results can differ from a normal user. Use a normal-user account.")

print("target %s | scenarios %s | levels %s | rounds per level %d" % (BASE, ",".join(SCENARIOS), ",".join(map(str, LEVELS)), args.rounds))
print("watch on the server side (another terminal):")
print("   docker logs -f --since 1m <web container> 2>&1 | grep -E 'Model not found|Model access denied|QueuePool limit'")
print("   psql: select state, count(*) from pg_stat_activity where datname = current_database() group by 1;")
if not args.yes:
    if not sys.stdin.isatty():
        die("cannot ask for confirmation. If you have read the above, add --yes")
    print("While a level is failing, real users of this server may also hang for tens of seconds or see errors.")
    if input("type yes to start: ").strip().lower() != "yes":
        die("cancelled")

# -- ready check: a single request must work for every scenario
for s in SCENARIOS:
    st, text, took = probe(s)
    kind = classify(st, text)
    print("ready [%s] single request -> %s (%.1fs)%s" % (s, kind, took, "" if kind == OK else "  " + text[:160]))
    if kind != OK:
        hint = ""
        if kind == "Model not found":
            hint = " - if a single request already gives this, it is not about load: this account cannot use that model (check the model id and access)"
        if s == "session" and st == 403:
            hint = " - the session check cannot be used with an API key. Drop the session/open scenarios or sign in with --email"
        die("fails before any load is applied" + hint)

summary = []  # (scenario, level, count per kind, max seconds)
stopped = False
stuck = False
for s in SCENARIOS:
    if stopped:
        break
    for K in LEVELS:
        for rd in range(args.rounds):
            # before each level, make sure a single request works (an expired token is renewed here)
            st, text, _ = probe(s)
            if classify(st, text) != OK:
                print("[%s] single request failed before sending %d at once: %s  %s" % (s, K, classify(st, text), text.strip()[:120]))
                stuck = stopped = True
                break
            barrier = threading.Barrier(K)
            out = [None] * K

            def one(i):
                try:
                    barrier.wait(timeout=60)
                except threading.BrokenBarrierError:
                    pass
                out[i] = run_scenario(s)

            th = [threading.Thread(target=one, args=(i,), daemon=True) for i in range(K)]
            [t.start() for t in th]
            [t.join() for t in th]
            kinds = collections.Counter(classify(st, text) for st, text, _ in out)
            times = sorted(t for _, _, t in out)
            ok = kinds.get(OK, 0)
            print("[%s] concurrent %3d%s | ok %3d | failed %3d | time %.1f / %.1f / %.1fs (min/median/max)"
                  % (s, K, " (round %d)" % (rd + 1) if args.rounds > 1 else "", ok, K - ok, times[0], times[len(times) // 2], times[-1]))
            for kind, n in kinds.most_common():
                if kind != OK:
                    ex = next(text for st, text, _ in out if classify(st, text) == kind)
                    print("        %s x%d  e.g. %s" % (kind, n, ex.strip().replace("\n", " ")[:150]))
            summary.append((s, K, kinds, times[-1]))

            if ok < K:
                # wait until the server is back to normal (so the next level is not affected, and so we leave it healthy)
                t0 = time.time()
                recovered = False
                while time.time() - t0 < args.recover_wait:
                    st, text, _ = probe(s)
                    if classify(st, text) == OK:
                        recovered = True
                        break
                    time.sleep(3)
                if not recovered:
                    # do not put more load on a server that has not recovered (stop even with --keep-going)
                    print("        !! a single request did not come back to normal within %ds (last response: %s)" % (args.recover_wait, classify(st, text)))
                    print("        !! check the server now - if it does not clear, restart the web container")
                    stuck = True
                    stopped = True
                    break
                print("        single request back to normal after %.0fs" % (time.time() - t0))
                if not args.keep_going:
                    print("        stopping here because of the failures (use --keep-going to continue)")
                    stopped = True
                    break
            else:
                time.sleep(1)
        if stopped:
            break

print()
print("===== SUMMARY =====")
failed = False
for s in SCENARIOS:
    rows = [r for r in summary if r[0] == s]
    if not rows:
        print("%-8s not run (stopped in an earlier scenario)" % s)
        continue
    bad = [r for r in rows if r[2].get(OK, 0) < r[1]]
    if bad:
        failed = True
        first = bad[0]
        what = ", ".join("%s x%d" % (k, n) for k, n in first[2].most_common() if k != OK)
        print("%-8s first failure at concurrent %d - %s (max %.1fs)" % (s, first[1], what, first[3]))
    else:
        print("%-8s all ok up to concurrent %d (max %.1fs)" % (s, rows[-1][1], max(r[3] for r in rows)))
if stuck:
    print("RESULT: SERVER DID NOT RECOVER - check the server now")
    sys.exit(3)
print("RESULT: " + ("FAILURES" if failed else "ALL OK"))
sys.exit(1 if failed else 0)
