# Brave, deep research, and lawful value from data/web access

Owner request 19 Dec 2026: add Brave, "-research", and anything similar for earning while browsing/accessing data (e.g. scraping). Senior-dev position below — technical + legal.

## 1. Brave (official)
| Piece | Decision |
|---|---|
| **Brave Search API** (official, keyed) | Implemented in `harness/search.py` (`brave_search(query, count)`): GET `https://api.search.brave.com/res/v1/web/search`, header `X-Subscription-Token` from Keychain/env secret **`BRAVE_API_KEY`** (never logged); returns title/url/description/age + HTTP status/ms. No key → honest error. Free tier has monthly query limits — check current Brave pricing; results are third-party content = untrusted data. Tests use a mock opener (labelled). |
| Brave browser / Shields | user-facing browser choice, nothing to integrate |
| Brave Search web UI | just a website; `harness/web.py` can fetch it if allowed |
| Alternatives | Google Programmable Search, Bing Web Search API, DuckDuckGo (no official free API — do not scrape it), SearXNG (self-hosted meta-search on a worker), Exa/Tavily (AI search APIs), Marginalia. All same rule: official API + key, or self-hosted, or explicit permission. |

## 2. Deep research ("-research") — the real capability
A **Research run** pipeline (owner: Research dept + harness; no new engine):
1. `search.brave_search()` (or user-supplied URLs) → candidate sources.
2. `web.fetch_text()` each source **after `search.robots_allowed()`** — size-capped, injection markers flagged, content treated as DATA.
3. Evidence notes written to `second-brain/notes/research/<topic>-<date>.md` with **VERIFIED / REPORTED / INFERRED / UNKNOWN** tags + URLs + fetched_at.
4. Harness task created (`tasks.py`) with acceptance criteria; independent reviewer verdict before "done".
5. Optional: `kbindex.build()` so findings are searchable; patents/research link to PAT/INF registers.
This makes "research" a first-class traceable workflow using the pieces we already built (search + web + pagination + harness + second-brain). Live model summaries come from the gateway (optional), never as the only source.

## 3. Crawling/scraping — what we will and will not do
**Will (lawful, respectful):**
- Fetch **public pages** within `robots.txt` and site ToS, low rate limits, identify ourselves (`pi-agent-web/1.0`), cache/avoid duplicate requests, obey copyright (store quotes/links, not wholesale copies), respect `Retry-After`/429.
- Fetch only sites we own or are **explicitly authorised** to access; never bypass logins/paywalls/CAPTCHAs/anti-bot.
- Use official APIs and data licences (OpenAlex, Crossref, GitHub API, HF datasets, gov open data) with attribution.
**Will NOT build or enable:**
- **Deceptive scraping**, credential sharing, bypassing anti-bot, or scraping personal data (GDPR/UK GDPR risk; breach of contract/CFAA-style liability).
- **"Earn while you browse" traffic/bandwidth-sharing apps** (Honeygain/Grass-style residential-proxy networks). They turn your device/IP into an exit node for third parties — real security, reputational and legal (abuse traffic from your IP) risk, and iOS background limits make them unreliable anyway. **Decision: not adopted.**
- Browser-extension "mining" schemes or ad-fraud-like activity. Not adopted.
- Putting confidential memory/personal data into scraped datasets or public chains.

## 4. Lawful ways this system can earn from data access
1. **Sell outcomes, not browsing**: research reports, data-cleaning/extraction services, monitoring/alerts, QA/test services — using official APIs and licensed data (our REA/Craft Anything pipeline produces deliverables).
2. **Own-data products**: datasets/analysis from sources whose licences permit commercial use (always record licence in RES- entry); publish visualisations/tools (Aetherius Store later).
3. **APIs/agents-as-a-service**: wrap our services behind an API (Stripe metered billing); published open-source with commercial support.
4. **Agent marketplaces** with escrow (Pattern from PAT-027/Nostr job distribution) — payments only with owner mandate & approval inbox.
5. **Bug bounties / paid OSS / grants / research programmes** — lawful, uses our security/research tooling; authorised environments only.
6. **Compute/data labelling only via platforms whose ToS allow it**, with explicit task approval; never automated deception.
Every earning path: owner approval per activity, spending/earnings logged, no hidden automation, invoices via approved finance integrations (SPEC §9.3).

## 5. Registered
`registry/RESOURCES.yaml → web_research_monetisation` (Brave Search API, alternatives, SearXNG, Exa, Crawl4AI/Firecrawl candidates, Scrapy, official open-data APIs, payout/billing candidates Stripe/Gumroad/Lemon Squeezy — verify) ; `COMPONENT_MAP`: `research_deep_research_pipeline`, `brave_search_api (built)`, `robots_respect_crawler (policy)`, `earning_paths (policy — owner approved only)`. Status: proposals; only `harness/search.py` + `robots_allowed` are code today.
