from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[1]
SISTER_DOMAINS = {
    'outlier.host',
    'crispvideo.app',
    'checkengineseo.com',
    'docketseo.app',
    'adplaybook.app',
    'kerrandcompanyholdings.com',
    'bedsidereader.com',
    'studytin.com',
    'gridhound.app',
    'grammarnest.com',
    'cardlifeboat.com',
    'counttwice.app',
    'mindtheminutes.com',
    'stitchograph.com',
    'matthewkerr.dev',
    'bookbreaker.bet',
    'kerrco.workers.dev',
}


class SisterLinkParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.missing_nofollow = []

    def handle_starttag(self, tag, attrs):
        if tag not in ('a', 'area'):
            return

        attrs = dict(attrs)
        href = attrs.get('href') or ''
        url = urlsplit(href.strip())
        if url.scheme not in ('', 'http', 'https') or not url.hostname:
            return

        host = url.hostname.rstrip('.')
        if any(host == domain or host.endswith('.' + domain) for domain in SISTER_DOMAINS):
            rel = (attrs.get('rel') or '').lower().split()
            if 'nofollow' not in rel:
                self.missing_nofollow.append((self.getpos()[0], href))


def test_sister_links_have_nofollow():
    missing = []
    for path in sorted(ROOT.rglob('*.html')):
        parser = SisterLinkParser()
        parser.feed(path.read_text(encoding='utf-8'))
        parser.close()
        missing.extend(f'{path.relative_to(ROOT)}:{line}: {href}'
                       for line, href in parser.missing_nofollow)

    assert not missing, f'{len(missing)} sister links missing nofollow:\n' + '\n'.join(missing)
