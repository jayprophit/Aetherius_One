"""Reusable bounded HTTP/API pagination (Stage 66).

Supports offset/limit, cursor, next-link JSON and HTML rel=next pagination with:
stable record IDs, duplicate elimination, repeated-page/loop detection, bounded
page/record budgets, completion flags, retries and provenance.  Does not stop at
page one and never claims exhaustive retrieval when the budget was hit.
"""
from __future__ import annotations

import hashlib
import json
import time
import urllib.parse
import urllib.request
from html.parser import HTMLParser

UA = "aetherius-pagination/1.0"


class PaginationError(ValueError):
    pass


class _NextLinkParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.next_href = None

    def handle_starttag(self, tag, attrs):
        if self.next_href or tag.lower() != "a":
            return
        d = {k.lower(): (v or "") for k, v in attrs}
        rel = d.get("rel", "").lower().split()
        cls = d.get("class", "").lower()
        if "next" in rel or "next" in cls.split():
            self.next_href = d.get("href")


def html_next_link(html: str, base_url: str):
    p = _NextLinkParser()
    p.feed(html or "")
    if not p.next_href:
        return None
    return urllib.parse.urljoin(base_url, p.next_href)


def _default_fetch(url, headers=None, timeout=20, retries=2):
    last = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json,text/html;q=0.8", **(headers or {})})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status, r.read(5_000_000)
        except Exception as e:
            last = e
            if attempt < retries:
                time.sleep(min(2 ** attempt, 5))
    raise PaginationError(f"fetch failed: {last}")


def _parse_body(raw):
    if isinstance(raw, (dict, list)):
        return raw, "json"
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8", "replace")
    if isinstance(raw, str):
        try:
            return json.loads(raw), "json"
        except Exception:
            return raw, "html"
    return raw, "unknown"


def _extract_items(data, items_key):
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        cur = data
        for part in (items_key or "items").split("."):
            if isinstance(cur, dict) and part in cur:
                cur = cur[part]
            else:
                return None
        if isinstance(cur, list):
            return cur
    return None


def _record_id(item, id_key="id"):
    if isinstance(item, dict):
        for k in (id_key, "id", "uuid", "key", "name", "sha"):
            if k in item and item[k] is not None:
                return f"{k}:{item[k]}"
        return "json:" + hashlib.sha256(json.dumps(item, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:24]
    return "val:" + str(item)[:200]


def paginate(fetch_page, *, mode="offset", items_key="items", id_key="id",
             max_pages=50, max_records=5000, initial_state=None, state_mutator=None,
             next_link_extractor=None, checkpoint=None):
    """Generic paginator.

    ``fetch_page(state)`` must return either ``(status, body)`` / ``body`` / a dict
    with ``items`` (and optionally ``next`` cursor/link).  ``mode`` is one of
    ``offset``, ``cursor``, ``next_link`` or ``repeated_page`` (fetch same URL until
    an empty/short page).  ``state_mutator(state, page_index, data, items)`` returns
    the next state or ``None`` to stop.
    """
    if not callable(fetch_page):
        raise PaginationError("fetch_page must be callable")
    if mode not in ("offset", "cursor", "next_link", "repeated_page"):
        raise PaginationError("unsupported pagination mode")
    state = dict(initial_state or {})
    records = []
    seen_ids = set()
    seen_page_digests = set()
    pages = 0
    complete = False
    stop_reason = None
    duplicates = 0
    provenance = []
    while pages < max_pages:
        status = None
        try:
            res = fetch_page(state)
        except Exception as e:
            stop_reason = f"fetch_error: {str(e)[:200]}"
            break
        if isinstance(res, tuple) and len(res) == 2:
            status, body = res
        elif isinstance(res, dict) and "status" in res and "body" in res:
            status, body = res.get("status"), res.get("body")
        else:
            body = res
        data, kind = _parse_body(body)
        items = _extract_items(data, items_key)
        if items is None:
            if mode == "next_link" and isinstance(data, str):
                nxt = html_next_link(data, state.get("url", ""))
                items = []
                state["next"] = nxt
            else:
                stop_reason = "malformed_page: items missing"
                break
        page_digest = hashlib.sha256(json.dumps({"status": status, "data": data}, sort_keys=True, default=str).encode()).hexdigest()
        if page_digest in seen_page_digests:
            stop_reason = "repeated_page_detected"
            break
        seen_page_digests.add(page_digest)
        pages += 1
        for item in items:
            rid = _record_id(item, id_key)
            if rid in seen_ids:
                duplicates += 1
                continue
            seen_ids.add(rid)
            records.append({"record_id": rid, "data": item, "page": pages})
            if len(records) >= max_records:
                complete = False
                stop_reason = "max_records_budget_reached"
                break
        provenance.append({"page": pages, "status": status, "items": len(items), "page_digest": page_digest})
        if stop_reason == "max_records_budget_reached":
            break
        if callable(checkpoint):
            checkpoint({"pages": pages, "records": len(records), "last_state": dict(state)})
        # Determine next state
        nxt = None
        if callable(state_mutator):
            nxt = state_mutator(state, pages, data, items)
        elif mode == "offset":
            s = dict(state)
            offset = int(s.get("offset", 0))
            limit = int(s.get("limit", 100))
            if items and len(items) >= limit:
                s["offset"] = offset + limit
                nxt = s
        elif mode == "cursor":
            s = dict(state)
            cursor = None
            if isinstance(data, dict):
                for k in ("next_cursor", "nextCursor", "cursor", "next"):
                    if data.get(k):
                        cursor = data.get(k)
                        break
            if cursor and cursor != s.get("cursor"):
                s["cursor"] = cursor
                nxt = s
        elif mode == "next_link":
            if next_link_extractor:
                link = next_link_extractor(data, state)
            elif isinstance(data, dict):
                link = data.get("next") or data.get("next_url") or data.get("next_page_url")
                if isinstance(link, dict):
                    link = link.get("href") or link.get("url")
            else:
                link = state.get("next")
            if link:
                s = dict(state)
                s["url"] = link
                nxt = s
        elif mode == "repeated_page":
            limit = int(state.get("limit", 100))
            if items and len(items) >= limit:
                s = dict(state)
                s["page"] = int(s.get("page", 1)) + 1
                s["offset"] = int(s.get("offset", 0)) + limit
                nxt = s
        if mode == "repeated_page" and not items:
            nxt = None
        if nxt is None:
            complete = not bool(items) or mode == "repeated_page" or (len(items) < int(state.get("limit", 100)) if mode == "offset" else (mode != "repeated_page"))
            if mode in ("cursor", "next_link"):
                complete = True
            stop_reason = stop_reason or "source_exhausted"
            break
        state = nxt
    if pages >= max_pages and stop_reason is None:
        complete = False
        stop_reason = "max_pages_budget_reached"
    digest = hashlib.sha256(json.dumps([r["data"] for r in records], sort_keys=True, default=str).encode()).hexdigest()
    return {
        "schema": "aetherius.pagination-result/v1",
        "mode": mode, "complete": bool(complete), "stop_reason": stop_reason,
        "pages": pages, "records": len(records), "duplicates_removed": duplicates,
        "items": [r["data"] for r in records],
        "record_ids": [r["record_id"] for r in records],
        "provenance": provenance, "result_sha256": "sha256:" + digest,
    }


def make_url_fetch(url_builder, parse_json=True, headers=None, timeout=20):
    """Build a fetch_page callback from a state->URL function using stdlib urllib."""
    if not callable(url_builder):
        raise PaginationError("url_builder must be callable")
    def fetch_page(state):
        url = url_builder(state)
        status, raw = _default_fetch(url, headers=headers, timeout=timeout)
        if parse_json:
            data, kind = _parse_body(raw)
            return status, data
        return status, raw
    return fetch_page
