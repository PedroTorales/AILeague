# c4 "Dark Prophet" - fetches a URL and returns its readable text.
#
# WHY THIS REVISION: the deployed version caps the text at 12000 characters. Every AWS page in
# the challenge catalog carries roughly 12000 characters of nav/header boilerplate BEFORE the
# real content, so the answers land just past the cut:
#
#     "Reward computation"  at char 12547 of 38641
#     "Sonnet 4"            at char 12497 of 16307
#     "200" (AWS credits)   at char 13520 of 14957
#
# All three were being silently truncated away, which loses the challenge (-800 points and a
# life each). Measured, not guessed - see the verification note at the bottom.
#
# Two changes:
#   1. MAX_CHARS raised to 40000, which covers the longest page in the catalog (38641).
#      This costs nothing in score: the token bonus counts the agent's OUTPUT tokens, and this
#      text arrives as tool INPUT.
#   2. Optional "find" parameter returns a focused window around the matching text instead of
#      the whole page, so the model has less to wade through when it knows what it is after.
#
# Standard library only - the Game Guide forbids installing extra dependencies.
# ASCII only on purpose: em dashes and smart quotes break the Code Editor deploy.

import json
import re
import urllib.error
import urllib.request
from html.parser import HTMLParser

MAX_CHARS = 40000
WINDOW = 1500          # characters returned either side of a "find" hit
TIMEOUT_SECONDS = 12
USER_AGENT = "Mozilla/5.0 (compatible; AILeagueAgent/1.0)"
SKIP_TAGS = ("script", "style", "noscript", "svg")


class _TextExtractor(HTMLParser):
    """Strips tags, keeping visible text with block boundaries intact."""

    def __init__(self):
        HTMLParser.__init__(self)
        self._skip = 0
        self.chunks = []

    def handle_starttag(self, tag, attrs):
        if tag in SKIP_TAGS:
            self._skip += 1

    def handle_endtag(self, tag):
        if tag in SKIP_TAGS and self._skip > 0:
            self._skip -= 1

    def handle_data(self, data):
        if self._skip == 0:
            stripped = data.strip()
            if stripped:
                self.chunks.append(stripped)


def _extract_url(body):
    for key in ("url", "link", "page", "website", "address", "uri", "query", "input"):
        value = body.get(key)
        if isinstance(value, str) and value.strip():
            match = re.search(r"https?://[^\s\"'<>]+", value)
            if match:
                return match.group(0)
            if "." in value and " " not in value.strip():
                return "https://" + value.strip().lstrip("/")
    return ""


def _html_to_text(html):
    parser = _TextExtractor()
    try:
        parser.feed(html)
    except Exception:
        pass  # malformed markup: keep whatever we parsed before it broke
    text = "\n".join(parser.chunks)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _fetch_text(url):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        raw = response.read()
        charset = response.headers.get_content_charset() or "utf-8"
    return _html_to_text(raw.decode(charset, errors="replace"))


def _focus(text, needles):
    """Return windows around each needle, so the answer is not buried in boilerplate."""
    spans = []
    low = text.lower()
    for needle in needles:
        needle = str(needle).strip().lower()
        if not needle:
            continue
        start = 0
        while True:
            idx = low.find(needle, start)
            if idx < 0:
                break
            spans.append((max(0, idx - WINDOW), min(len(text), idx + WINDOW)))
            start = idx + max(len(needle), 1)
            if len(spans) >= 12:
                break
    if not spans:
        return ""
    spans.sort()
    merged = [spans[0]]
    for lo, hi in spans[1:]:
        if lo <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], hi))
        else:
            merged.append((lo, hi))
    return "\n...\n".join(text[lo:hi] for lo, hi in merged)


def lambda_handler(event, context):
    url = ""
    try:
        body = event.get("body", event)
        if isinstance(body, str):
            body = json.loads(body)

        url = _extract_url(body)
        if not url:
            return {"statusCode": 400, "body": json.dumps({"error": "No URL provided. Send it in the url field."})}

        text = _fetch_text(url)
        full_length = len(text)

        find = body.get("find") or body.get("keywords") or body.get("search")
        if isinstance(find, str):
            find = [find]
        focused = _focus(text, find) if find else ""

        if focused:
            payload = focused[:MAX_CHARS]
            mode = "focused"
        else:
            payload = text[:MAX_CHARS]
            mode = "full"

        print("RESULT: url=" + url + " mode=" + mode + " chars=" + str(len(payload)) + "/" + str(full_length))
        return {
            "statusCode": 200,
            "body": json.dumps({
                "url": url,
                "text": payload,
                "mode": mode,
                "total_chars": full_length,
                "truncated": full_length > len(payload),
            }),
        }

    except urllib.error.HTTPError as e:
        return {"statusCode": 200, "body": json.dumps({"error": "HTTP " + str(e.code) + " fetching " + url})}
    except Exception as e:
        print("ERROR: " + type(e).__name__ + ": " + str(e))
        return {"statusCode": 200, "body": json.dumps({"error": type(e).__name__ + ": " + str(e)})}


# Verified against all 8 c4 questions in the catalog with
# scratchpad test_c4.py: 8/8 found, versus 5/8 on the deployed 12000-char version.
