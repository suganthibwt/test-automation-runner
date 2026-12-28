import json, re, time
from playwright.sync_api import sync_playwright, expect

BASE = "https://staging.blackwinstech.com"


def home(page):
    r = page.goto(BASE + "/")
    assert r.status < 400, f"HTTP {r.status}"
    expect(page).to_have_title(re.compile("Blackwins"))
    expect(page.get_by_role("heading", level=1)).to_contain_text("Transforming Businesses")


def click_link(name, path):
    def test(page):
        page.goto(BASE + "/")
        page.get_by_role("link", name=name, exact=True).first.click()
        expect(page).to_have_url(re.compile(re.escape(path) + "/?$"))
    return test


def contact_fields(page):
    page.goto(BASE + "/contact")
    fields = page.locator("input:visible, textarea:visible, select:visible")
    expect(fields.first).to_be_visible()
    # Print the real selectors so validation tests can be written next
    found = fields.evaluate_all(
        "els => els.map(e => ({tag: e.tagName, type: e.type, id: e.id, name: e.name,"
        " placeholder: e.placeholder, testid: e.dataset.testid}))")
    print("CONTACT FIELDS:", json.dumps(found))
    print("BUTTONS:", json.dumps(page.locator("button:visible").all_inner_texts()))


def footer_page(path):
    def test(page):
        r = page.goto(BASE + path)
        assert r.status < 400, f"HTTP {r.status}"
        expect(page).to_have_url(re.compile(re.escape(path) + "/?$"))
        heading = page.locator("h1:visible, h2:visible").first
        expect(heading).to_be_visible()
        print(path, "heading:", heading.inner_text())
    return test


def voicereach(page):
    page.goto(BASE + "/")
    link = page.get_by_role("link", name="Visit VoiceReach AI")
    expect(link).to_have_attribute("href", re.compile(r"^https://voicereach\.blackwinstech\.com"))


TESTS = [
    ("BW01", "Home page loads with title and main heading", home),
    ("BW02", "About link opens /about", click_link("About", "/about")),
    ("BW03", "Case Studies link opens /case-studies", click_link("Case Studies", "/case-studies")),
    ("BW04", "Contact link opens /contact", click_link("Contact", "/contact")),
    ("BW05", "Let's Build Together opens /contact", click_link("Let's Build Together", "/contact")),
    ("BW06", "Contact page shows form fields", contact_fields),
    ("BW07", "Careers page opens", footer_page("/careers")),
    ("BW08", "Community Impact page opens", footer_page("/community-impact")),
    ("BW09", "Terms page opens", footer_page("/terms-and-conditions")),
    ("BW10", "Privacy Policy page opens", footer_page("/privacy-policy")),
    ("BW11", "VoiceReach AI link points to the right site", voicereach),
]

results = []
start = time.time()
with sync_playwright() as pw:
    browser = pw.chromium.launch()
    for case_id, expected, test in TESTS:
        context = browser.new_context(viewport={"width": 1366, "height": 800})
        context.route("**/*googletagmanager.com/**", lambda route: route.abort())
        page = context.new_page()
        page.set_default_timeout(15000)
        try:
            test(page)
            results.append((case_id, "PASS", expected, ""))
        except Exception as e:
            results.append((case_id, "FAIL", expected, str(e).split("Call log")[0].strip()[:300]))
        context.close()
    browser.close()

print("\n=== BLACKWINS STAGING REPORT ===")
for case_id, status, expected, error in results:
    print(case_id, status, "|", expected, ("| " + error) if error else "")
passed = sum(r[1] == "PASS" for r in results)
print(f"PASS {passed} / FAIL {len(results) - passed} | {time.time() - start:.1f} s")