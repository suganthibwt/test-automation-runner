"""Generic explorer + plan runner. No site-specific code lives here."""
import ipaddress, os, re, socket
from urllib.parse import urlparse, urljoin, urldefrag

ALLOWED_ACTIONS = {'goto', 'click', 'fill', 'expect_text', 'expect_url',
                   'expect_title', 'expect_visible'}


class PlanError(Exception):
    """The plan is wrong (bad selector / blocked step). Not a site bug."""


def check_public_url(url):
    p = urlparse(url)
    if p.scheme not in ('http', 'https') or not p.hostname:
        raise ValueError('Only http/https URLs are allowed')
    if os.environ.get('ALLOW_PRIVATE') == '1':  # local testing only
        return
    try:
        for info in socket.getaddrinfo(p.hostname, None):
            ip = ipaddress.ip_address(info[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                raise ValueError('Private addresses are not allowed')
    except socket.gaierror:
        raise ValueError('Host not found')


def same_origin(a, b):
    pa, pb = urlparse(a), urlparse(b)
    return (pa.scheme, pa.netloc) == (pb.scheme, pb.netloc)


def _norm(t):
    """Lowercase, unify quotes/dashes, remove ALL whitespace (line breaks too)."""
    t = str(t).lower()
    t = t.replace('\u2019', "'").replace('\u2018', "'").replace('\u201c', '"').replace('\u201d', '"')
    t = t.replace('\u2013', '-').replace('\u2014', '-')
    return re.sub(r'\s+', '', t)


def _scroll_all(page):
    """Scroll the whole page so lazy sections load and counters finish animating."""
    try:
        y = 0
        h = page.evaluate('document.body.scrollHeight')
        while y < h and y < 40000:
            page.evaluate(f'window.scrollTo(0,{y})')
            page.wait_for_timeout(250)
            y += 600
            h = page.evaluate('document.body.scrollHeight')
        page.wait_for_timeout(2500)
        page.evaluate('window.scrollTo(0,0)')
    except Exception:
        pass


EXPLORE_JS = r"""
() => {
  const q = s => s.replace(/\\/g,'\\\\').replace(/'/g,"\\'");
  const vis = el => { const r = el.getBoundingClientRect(); const st = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && st.visibility !== 'hidden' && st.display !== 'none'; };
  const text = el => (el.innerText || el.value || el.getAttribute('aria-label') || '').trim().replace(/\s+/g,' ').slice(0,80);
  const out = [], seen = new Set();
  const nodes = document.querySelectorAll('a[href],button,input,select,textarea,[role=button]');
  for (const el of nodes) {
    if (!vis(el)) continue;
    const tag = el.tagName.toLowerCase();
    const type = el.getAttribute('type') || '';
    if (tag === 'input' && type === 'hidden') continue;
    const t = text(el);
    let sel = null;
    const tid = el.getAttribute('data-testid') || el.getAttribute('data-test');
    if (tid) sel = `[${el.hasAttribute('data-testid') ? 'data-testid' : 'data-test'}='${q(tid)}']`;
    else if (el.id && !/\d{4,}|:r/.test(el.id)) sel = `#${CSS.escape(el.id)}`;
    else if (el.getAttribute('name')) sel = `${tag}[name='${q(el.getAttribute('name'))}']`;
    else if (tag === 'a' && el.getAttribute('href') && !el.getAttribute('href').startsWith('#') && el.getAttribute('href') !== '/')
      sel = `a[href='${q(el.getAttribute('href'))}']`;
    else if (el.getAttribute('aria-label')) sel = `${tag}[aria-label='${q(el.getAttribute('aria-label'))}']`;
    else if (t && tag !== 'input') sel = `${tag}:has-text("${t.replace(/"/g,'\\"')}")`;
    else if (el.getAttribute('placeholder')) sel = `${tag}[placeholder='${q(el.getAttribute('placeholder'))}']`;
    if (!sel) continue;
    const key = sel + '|' + t;
    if (seen.has(key)) continue;
    seen.add(key);
    const kind = tag === 'a' ? 'link' : (tag === 'button' || type === 'submit' || type === 'button' || el.getAttribute('role') === 'button') ? 'button' : 'input';
    const item = {type: kind, text: t, selector: sel};
    if (tag === 'a') item.href = el.href;
    if (kind === 'input') { item.input_type = type || tag; item.placeholder = el.getAttribute('placeholder') || ''; }
    if (type === 'submit' || (tag === 'button' && type !== 'button' && el.closest('form'))) item.submits_form = true;
    out.push(item);
    if (out.length >= 80) break;
  }
  const headings = [...document.querySelectorAll('h1,h2,h3')].filter(vis).map(h => ({level: h.tagName.toLowerCase(), text: text(h)})).filter(h => h.text).slice(0, 20);
  return {title: document.title, url: location.href, headings, elements: out};
}
"""


def load(page, url):
    page._scrolled = False
    page.goto(url, wait_until='domcontentloaded', timeout=30000)
    try:
        page.wait_for_load_state('networkidle', timeout=10000)
    except Exception:
        pass  # some React sites keep connections open; DOM is enough


def explore(page, url, max_pages=5):
    check_public_url(url)
    max_pages = max(1, min(int(max_pages), 8))
    load(page, url)
    first = page.evaluate(EXPLORE_JS)
    pages = [first]
    visited = {urldefrag(first['url'])[0]}
    links = [urldefrag(urljoin(first['url'], e['href']))[0]
             for e in first['elements'] if e['type'] == 'link' and same_origin(e['href'], first['url'])]
    for link in links:
        if len(pages) >= max_pages:
            break
        if link in visited:
            continue
        visited.add(link)
        try:
            load(page, link)
            pages.append(page.evaluate(EXPLORE_JS))
        except Exception:
            continue
    return {'start_url': url, 'pages': pages}


def _loc(page, selector, log, need_visible=True):
    loc = page.locator(selector).first
    try:
        loc.wait_for(state='visible' if need_visible else 'attached', timeout=6000)
    except Exception:
        raise PlanError(f'Selector not found on page: {selector}')
    return loc


def run_steps(page, base_url, steps, log, allow_submit=False):
    for i, s in enumerate(steps, 1):
        act = s.get('action')
        if act not in ALLOWED_ACTIONS:
            raise PlanError(f'Unknown action: {act}')
        log.append(f'{i}. {act} {s.get("selector") or s.get("url") or s.get("text") or s.get("contains") or ""}'.strip())
        if act == 'goto':
            target = urljoin(base_url, s.get('url', '/'))
            if not same_origin(target, base_url):
                raise PlanError('goto outside the base site is blocked')
            load(page, target)
        elif act == 'click':
            loc = _loc(page, s['selector'], log)
            if not allow_submit and loc.evaluate(
                    "e => e.type === 'submit' || (e.tagName === 'BUTTON' && e.type !== 'button' && !!e.closest('form'))"):
                raise PlanError('Blocked: clicking a form submit button (allow_submit is off)')
            before = page.url
            loc.click()
            page._scrolled = False
            try:
                page.wait_for_load_state('domcontentloaded', timeout=4000)
            except Exception:
                pass
            page.wait_for_timeout(500)
        elif act == 'fill':
            if not allow_submit:
                raise PlanError('Blocked: filling form fields (allow_submit is off)')
            _loc(page, s['selector'], log).fill(str(s.get('value', '')))
        elif act == 'expect_visible':
            _loc(page, s['selector'], log)
        elif act == 'expect_text':
            want = str(s['text'])
            if s.get('selector'):
                got = _loc(page, s['selector'], log).inner_text()
            else:
                if not getattr(page, '_scrolled', False):
                    _scroll_all(page)
                    page._scrolled = True
                got = page.locator('body').inner_text()
            assert _norm(want) in _norm(got), f'Expected text "{want}" not found'
        elif act == 'expect_url':
            page.wait_for_timeout(300)
            assert s['contains'] in page.url, f'Expected URL containing "{s["contains"]}" but was {page.url}'
        elif act == 'expect_title':
            assert s['contains'].lower() in page.title().lower(), \
                f'Expected title containing "{s["contains"]}" but was "{page.title()}"'