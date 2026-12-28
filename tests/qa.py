"""Functional checks for the mail record checker. Drives the real page in headless Chromium."""
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
URL = (ROOT / "index.html").as_uri()
SHOTS = ROOT / "qa"
SHOTS.mkdir(exist_ok=True)
fails = []


def check(cond, label, extra=""):
    print(("PASS " if cond else "FAIL ") + label + (("  << " + str(extra)) if (extra and not cond) else ""), flush=True)
    if not cond:
        fails.append(label)


def rows(page):
    return page.eval_on_selector_all(
        "#results li[data-check]",
        "ls => ls.map(l => ({id: l.getAttribute('data-check'), level: l.className,"
        " title: l.querySelector('.rowtitle').innerText}))",
    )


def ids(page, level=None):
    return [r["id"] for r in rows(page) if level is None or r["level"] == level]


def run(page, spf="", dmarc="", domain=""):
    page.fill("#domain", domain)
    page.fill("#spf", spf)
    page.fill("#dmarc", dmarc)
    page.click("button[type=submit]")
    page.wait_for_timeout(60)


def summary(page):
    box = page.query_selector("#results .summary")
    if not box:
        return ("", "")
    return (box.get_attribute("class"), box.inner_text().strip())


INCLUDES11 = " ".join("include:s%d.example.net" % i for i in range(1, 12))
INCLUDES10 = " ".join("include:s%d.example.net" % i for i in range(1, 11))

console_errors = []
page_errors = []
requests = []

with sync_playwright() as p:
    browser = p.chromium.launch()
    ctx = browser.new_context(viewport={"width": 1280, "height": 900})
    page = ctx.new_page()
    page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: page_errors.append(str(e)))
    page.on("request", lambda r: requests.append(r.url))
    page.goto(URL)
    page.wait_for_timeout(150)

    # --- initial state
    check(page.is_visible("#placeholder"), "starts with a placeholder, no report")
    check(len(rows(page)) == 0, "no result rows before checking")
    check(page.title() == "Mail record checker · M2SP", "page title", page.title())

    # --- example produces a clean report
    page.click("#example")
    page.wait_for_timeout(80)
    cls, text = summary(page)
    check(cls == "summary ok", "example: clean summary", cls)
    check("No problems found" in text, "example: summary headline", text)
    got = ids(page)
    for want in ("spf-all-strict", "spf-lookups-ok", "dmarc-policy-ok", "dmarc-rua-ok", "dmarc-pct-ok"):
        check(want in got, "example: %s present" % want)
    check(ids(page, "fail") == [], "example: no failures", ids(page, "fail"))
    check(ids(page, "warn") == [], "example: no warnings", ids(page, "warn"))
    check(page.input_value("#domain") == "example.com", "example fills the domain")
    check(page.is_visible("text=What this check cannot see"), "example: limits section shown")
    page.screenshot(path=str(SHOTS / "desktop-clean.png"), full_page=True)

    # --- SPF: permissive all
    run(page, "v=spf1 +all")
    check("spf-all-permissive" in ids(page, "fail"), "+all is a problem")
    check(summary(page)[0] == "summary fail", "+all drives the summary to fail")

    # --- SPF: no all
    run(page, "v=spf1 include:_spf.google.com")
    check("spf-all-missing" in ids(page, "fail"), "missing all is a problem")

    # --- SPF: mechanisms after all
    run(page, "v=spf1 ip4:203.0.113.9 -all include:_spf.google.com")
    check("spf-after-all" in ids(page, "fail"), "mechanisms after all are flagged")
    check("spf-all-missing" not in ids(page), "after-all is not also reported as a missing all")

    # --- SPF: softfail is a note, not a failure
    run(page, "v=spf1 include:_spf.google.com ~all")
    check("spf-all-soft" in ids(page, "note"), "~all reported as a note")
    check(ids(page, "fail") == [], "~all alone is not a failure", ids(page, "fail"))

    # --- SPF: lookup limit
    run(page, "v=spf1 %s -all" % INCLUDES11)
    check("spf-lookups" in ids(page, "fail"), "11 includes is over the limit")
    check(any("over the limit of 10" in r["title"] for r in rows(page)), "lookup title names the limit")
    run(page, "v=spf1 %s -all" % INCLUDES10)
    check("spf-lookups" in ids(page, "warn"), "10 includes is a warning")
    run(page, "v=spf1 %s -all" % " ".join("include:s%d.example.net" % i for i in range(1, 4)))
    check("spf-lookups-ok" in ids(page), "3 includes is within the limit")

    # --- SPF: ptr
    run(page, "v=spf1 ptr -all")
    check("spf-ptr" in ids(page, "warn"), "ptr is a warning")

    # --- SPF: address validity
    run(page, "v=spf1 ip4:203.0.113.300 -all")
    check("spf-ip4" in ids(page, "fail"), "bad IPv4 flagged")
    run(page, "v=spf1 ip4:203.0.113.0/33 -all")
    check("spf-cidr" in ids(page, "fail"), "IPv4 prefix over 32 flagged")
    run(page, "v=spf1 ip4:203.0.113.0/24 -all")
    check(ids(page, "fail") == [], "valid IPv4 range passes", ids(page, "fail"))
    run(page, "v=spf1 ip6:2001:db8::/32 -all")
    check(ids(page, "fail") == [], "valid IPv6 range passes", ids(page, "fail"))

    # --- SPF: self include and bad include
    run(page, "v=spf1 include:example.com -all", domain="example.com")
    check("spf-self-include" in ids(page, "fail"), "self include flagged")
    run(page, "v=spf1 include:mail.example.com -all", domain="example.com")
    check("spf-self-include" in ids(page, "fail"), "subdomain self include flagged")
    run(page, "v=spf1 include:_spf.example.net -all", domain="example.com")
    check("spf-self-include" not in ids(page), "other include is fine")
    run(page, "v=spf1 include: -all")
    check("spf-include-empty" in ids(page, "fail"), "empty include flagged")

    # --- SPF: version and unknown mechanism
    run(page, "spf1 include:_spf.google.com -all")
    check("spf-version" in ids(page, "fail"), "missing v=spf1 flagged")
    check(len(rows(page)) == 1, "bad version stops further SPF checks", len(rows(page)))
    run(page, "v=spf1 frobnicate:example.net -all")
    check("spf-unknown-mech" in ids(page, "fail"), "unknown mechanism flagged")

    # --- SPF: duplicates, redirect, length, unknown modifier
    run(page, "v=spf1 include:_spf.google.com include:_spf.google.com -all")
    check("spf-duplicate" in ids(page, "warn"), "duplicate term warned")
    run(page, "v=spf1 redirect=_spf.example.net -all")
    check("spf-redirect-ignored" in ids(page, "warn"), "redirect ignored when all present")
    long_rec = "v=spf1 " + " ".join("include:_spf-gateway-%02d.longvendor.example" % i for i in range(1, 8)) + " -all"
    check(len(long_rec) > 255, "test record really is over 255 characters", len(long_rec))
    run(page, long_rec)
    check("spf-length" in ids(page, "note"), "long record noted")
    run(page, "v=spf1 include:_spf.google.com zzz=1 -all")
    check("spf-unknown-mod" in ids(page, "note"), "unknown modifier noted")

    # --- DMARC
    run(page, dmarc="v=DMARC1; rua=mailto:d@example.com")
    check("dmarc-policy" in ids(page, "fail"), "missing p flagged")
    run(page, dmarc="v=DMARC1; p=bogus")
    check("dmarc-policy" in ids(page, "fail"), "invalid p flagged")
    run(page, dmarc="v=DMARC1; p=none; rua=mailto:d@example.com")
    check("dmarc-policy-none" in ids(page, "warn"), "p=none warned")
    run(page, dmarc="p=reject; v=DMARC1; rua=mailto:d@example.com")
    check("dmarc-version" in ids(page, "fail"), "v not first flagged")
    run(page, dmarc="v=DMARC1; p=reject; p=none; rua=mailto:d@example.com")
    check("dmarc-duplicate" in ids(page, "fail"), "duplicate tag flagged")
    run(page, dmarc="v=DMARC1; p=reject; pct=150; rua=mailto:d@example.com")
    check("dmarc-pct" in ids(page, "fail"), "bad pct flagged")
    run(page, dmarc="v=DMARC1; p=reject; pct=50; rua=mailto:d@example.com")
    check("dmarc-pct-partial" in ids(page, "warn"), "partial pct warned")
    run(page, dmarc="v=DMARC1; p=reject; rua=dmarc@example.com")
    check("dmarc-rua" in ids(page, "fail"), "rua without mailto flagged")
    run(page, dmarc="v=DMARC1; p=reject")
    check("dmarc-rua-missing" in ids(page, "warn"), "missing rua warned")
    run(page, dmarc="v=DMARC1; p=reject; rua=mailto:a@example.com; sp=maybe")
    check("dmarc-sp" in ids(page, "fail"), "bad sp flagged")
    run(page, dmarc="v=DMARC1; p=reject; rua=mailto:a@example.com; zzz=1")
    check("dmarc-unknown-tag" in ids(page, "note"), "unknown DMARC tag noted")
    run(page, dmarc="v=DMARC1; p=reject; rua=https://reports.example.com/dmarc")
    check("dmarc-rua-ok" in ids(page), "https reporting address accepted")

    # --- both records together
    run(page, "v=spf1 include:_spf.google.com ~all", "v=DMARC1; p=none; rua=mailto:d@example.com")
    check("combo-weak" in ids(page, "warn"), "softfail + p=none combination warned")
    run(page, "v=spf1 include:_spf.google.com -all", "v=DMARC1; p=reject; rua=mailto:d@example.com")
    check("combo-weak" not in ids(page), "strict pair does not trigger the combination warning")

    # --- SPF only, DMARC only
    run(page, "v=spf1 include:_spf.google.com -all", "")
    check("spf-all-strict" in ids(page) and not any(i.startswith("dmarc") for i in ids(page)),
          "SPF alone is reported without a DMARC section")
    check(not page.is_visible("text=Both records together"), "no combined section with one record")

    # --- keyboard submit
    page.fill("#domain", "example.com")
    page.fill("#spf", "v=spf1 +all")
    page.fill("#dmarc", "")
    page.focus("#domain")
    page.keyboard.press("Enter")
    page.wait_for_timeout(80)
    check("spf-all-permissive" in ids(page), "Enter in a field runs the check")

    # --- clear
    page.click("#clear")
    page.wait_for_timeout(60)
    check(page.is_visible("#placeholder") and len(rows(page)) == 0, "clear empties the report")
    check(page.input_value("#spf") == "" and page.input_value("#domain") == "", "clear empties the fields")

    # --- overflow, desktop
    page.click("#example")
    page.wait_for_timeout(80)
    ow = page.evaluate("() => [document.documentElement.scrollWidth, window.innerWidth]")
    check(ow[0] <= ow[1] + 1, "no horizontal overflow at 1280", ow)

    # --- failing record screenshot for the report
    run(page, "v=spf1 +all", "v=DMARC1; p=none")
    page.screenshot(path=str(SHOTS / "desktop-problems.png"), full_page=True)

    ctx.close()

    # --- mobile
    mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                              is_mobile=True, has_touch=True)
    mpage = mctx.new_page()
    mpage.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
    mpage.on("pageerror", lambda e: page_errors.append(str(e)))
    mpage.on("request", lambda r: requests.append(r.url))
    mpage.goto(URL)
    mpage.wait_for_timeout(150)
    mpage.click("#example")
    mpage.wait_for_timeout(100)
    mw = mpage.evaluate("() => [document.documentElement.scrollWidth, window.innerWidth]")
    check(mw[0] <= mw[1] + 1, "no horizontal overflow at 390", mw)
    check("spf-all-strict" in ids(mpage), "example runs on mobile")
    mpage.screenshot(path=str(SHOTS / "mobile-clean.png"), full_page=True)
    run(mpage, "v=spf1 %s +all" % INCLUDES11, "v=DMARC1; p=none")
    mw2 = mpage.evaluate("() => [document.documentElement.scrollWidth, window.innerWidth]")
    check(mw2[0] <= mw2[1] + 1, "no overflow on mobile with long rows", mw2)
    mpage.screenshot(path=str(SHOTS / "mobile-problems.png"), full_page=True)

    # tap targets
    box = mpage.eval_on_selector("button[type=submit]", "b => { const r = b.getBoundingClientRect(); return [r.width, r.height]; }")
    check(box[1] >= 40, "submit button is a usable tap target", box)
    mctx.close()
    browser.close()

# --- side effect checks
check(console_errors == [], "no console errors", console_errors[:3])
check(page_errors == [], "no page errors", page_errors[:3])
external = [u for u in requests if not (u.startswith("file://") or u.startswith("data:"))]
check(external == [], "no network requests", external[:5])

print()
if fails:
    print("%d FAILED" % len(fails))
    for f in fails:
        print(" - " + f)
    sys.exit(1)
print("ALL CHECKS PASSED")
