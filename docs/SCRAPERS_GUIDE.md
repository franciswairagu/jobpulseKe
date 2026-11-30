# JobPulse Scrapers: Complete Code Guide

This guide follows the scraper code in this repository as it exists today. It
covers the registered production scraper suite, shared parsing and record
helpers, standalone collectors, historical collectors, and the path from an
HTTP response to the RAG index.

> **Scope note:** "Scraper" here means code under [`src/collectors/`](../src/collectors/)
> and the orchestration scripts that call it. The main runner uses 15 of those
> collectors. The legacy/historical modules are present in the package but are
> not in the default registry.

## 1. Big-picture flow

```text
scripts/run_scrapers.py
  ├─ source name -> scraper class (SCRAPER_REGISTRY)
  ├─ scraper.scrape(max_pages=...)
  │    ├─ BaseScraper.get() -> requests/cloudscraper session
  │    ├─ source-specific JSON, RSS, or HTML parser
  │    └─ build_record() -> canonical 22-field job dictionary
  ├─ output/<source>.csv
  └─ output/master_africa_tech_jobs.csv (deduplicated by job_id)

scripts/run_pipeline.py or scripts/run_scheduled_scrape.py
  ├─ optionally ingest TechMap JSONL
  ├─ merge scraper/TechMap data into the Africa master
  ├─ update data/processed/master_full.csv
  └─ ingestion -> cleaning -> NLP -> analytics
       └─ scheduled refresh also rebuilds data/rag/
```

The newer all-data wrapper, [`scripts/run_complete_pipeline.py`](../scripts/run_complete_pipeline.py),
calls `run_pipeline.py` and then explicitly rebuilds the RAG index. It does
not start the web app or update a running backend database.

## 2. The public record contract

Every collector registered in `run_scrapers.py` returns `list[dict]`. A record
is produced with [`build_record()`](../src/utils/helpers.py), which returns a
dictionary in the order of [`SCHEMA_COLUMNS`](../src/scraping_config.py):

| Field | Meaning |
|---|---|
| `job_id` | Stable 16-character SHA-256 prefix generated from source + source job ID (or URL). |
| `source` | Normalized source tag, e.g. `brightermonday` or `remoteok`. |
| `source_job_id` | Source-specific listing ID or URL slug. |
| `job_title`, `company`, `job_description` | Listing text. |
| `location`, `country` | City/region and country if known. |
| `work_mode`, `remote_scope` | `remote`, `hybrid`, `onsite`, or `unknown`, plus any known scope. |
| `job_field`, `industry` | Source category/industry when available. |
| `employment_type`, `experience_required`, `education_required` | Job conditions where exposed. |
| `salary`, `currency` | Salary is retained as text; currency is inferred if possible. |
| `date_posted`, `application_deadline` | Source date strings; later pipeline stages normalize dates. |
| `tech_category` | Rule-based technology category if one can be inferred. |
| `vacancy_url` | Link to the original job post. |
| `scraped_at` | UTC ISO timestamp when the record was built. |

`build_record()` cleans text and fills some missing values using heuristics:
country, work mode, remote scope, tech category, and salary currency. It does
**not** fetch or verify a posting itself. Each source parser decides what data
is available and passes it into this helper.

## 3. Shared infrastructure

### [`src/collectors/base_scraper.py`](../src/collectors/base_scraper.py)

All 15 registered HTML/API/RSS classes subclass `BaseScraper`.

**Imports and why they are used**

- `logging`, `os`, `random`, `time`: logging, debug directory creation,
  randomized pauses, and sleeps.
- `pandas`: constructing/saving a DataFrame.
- `requests`: default HTTP session and request exception type.
- `tenacity.retry`, `stop_after_attempt`, `wait_exponential`,
  `retry_if_exception_type`: retry transient request failures.
- `src.scraping_config`: shared headers, request timeout, delay bounds, retry
  count, schema, and output directory.
- Optional `cloudscraper`: used only if installed and a subclass sets
  `use_cloudscraper = True`.

**Class API**

- `BaseScraper.__init__(headers=None, timeout=...)`: constructs a persistent
  session, sets headers/timeout/logger, and initializes collected records and
  debug-dump count. It selects a cloudscraper session only when the subclass
  requests it and the optional package is installed.
- `BaseScraper.get(url, params=None, **kwargs)`: GETs through the persistent
  session, raises for HTTP errors, waits an extra 10 seconds on HTTP 429, and
  retries `requests` exceptions up to the configured attempt count with
  exponential backoff. An exhausted request error is raised to the source
  scraper, which usually logs it and stops that search branch.
- `BaseScraper.polite_sleep()`: sleeps for a random duration between
  `MIN_DELAY` and `MAX_DELAY` (currently 1.5–3.5 seconds).
- `BaseScraper.debug_dump(html, tag="")`: writes at most two HTML samples per
  scraper instance to `output/debug/` after a page produces no parsed cards.
  These files help distinguish changed markup from CAPTCHA/blocked/empty
  results.
- `BaseScraper.scrape(max_pages=5, **kwargs)`: interface placeholder; raises
  `NotImplementedError`. Each source implements it.
- `BaseScraper.to_dataframe()`: returns `self.records` in canonical column
  order.
- `BaseScraper.save_csv(path)`: writes the DataFrame as a CSV.
- `BaseScraper.run_and_save(path, max_pages=5, **kwargs)`: convenience method
  that runs `scrape()`, stores records, and saves the CSV.

The base class does not decide which listings are relevant and does not
deduplicate across different source classes. That is handled by each scraper
locally and by the runner after collection.

### [`src/utils/parsing.py`](../src/utils/parsing.py)

Shared HTML resilience tools. Imports only `re` and accepts BeautifulSoup
objects from callers.

- `select_first_nonempty(soup, selectors)`: tries CSS selectors in order and
  returns `(first_nonempty_matches, selector_used)`. It avoids relying on one
  fragile card class.
- `anchor_based_cards(soup, href_patterns, min_text_len=25, max_climb=4)`:
  finds matching job-link anchors, deduplicates hrefs, then climbs up to four
  ancestors until it has a container with enough text. Returns `(anchor,
  container)` pairs. This is the fallback when the site's card wrapper has
  changed.
- `text_or_none(tag)`: returns normalized visible text or `None`.
- `guess_field_near(container, keywords, tag_names=...)`: returns the first
  descendant whose text matches a caller-supplied predicate. Available for
  loose field discovery; not every scraper uses it.

These are heuristic parsers, not a browser automation layer. BeautifulSoup
only sees HTML received over HTTP; content rendered solely in a browser by
JavaScript may not appear in the response.

### [`src/utils/helpers.py`](../src/utils/helpers.py)

Rule-based data normalization shared by current collectors. Imports `hashlib`,
`re`, UTC datetime tools, and scraper configuration.

- `now_iso()`: current UTC time as an ISO timestamp.
- `clean_text(text)`: collapses whitespace; returns `None` for blank input.
- `make_job_id(source, source_job_id, vacancy_url=None)`: stable identifier
  from `source|source_job_id` (falling back to URL), SHA-256 truncated to 16
  hex characters. Stable IDs make repeat runs idempotently deduplicable.
- `guess_country(text_blobs)`: first configured African country name found in
  title/description/location text.
- `guess_work_mode(text_blobs)`: checks for hybrid, remote/work-from-home, or
  onsite phrases; otherwise returns `unknown`.
- `guess_remote_scope(text_blobs)`: if remote, returns Global, Africa-wide,
  or Country-only when the text gives enough clues.
- `is_tech_job(text_blobs)`: broad substring match against `TECH_KEYWORDS`.
- `classify_tech_category(text_blobs)`: first matching category in
  `TECH_CATEGORY_MAP`; otherwise `Other Tech` for a tech match or `None`.
- `guess_currency(text)`: searches currency-specific regex patterns.
- `clean_salary(text)`: cleans whitespace but intentionally retains salary
  as text rather than guessing a numeric interpretation.
- `build_record(...)`: infers missing fields, cleans text, generates the
  stable ID and timestamp, and returns exactly the canonical schema keys.

### [`src/scraping_config.py`](../src/scraping_config.py)

Single source of truth for:

- `SCHEMA_COLUMNS`: the 22-field contract above.
- `WORK_MODES`: accepted normalized work modes.
- `AFRICAN_COUNTRIES`, `AFRICAN_COUNTRY_CODES`,
  `AFRICAN_COUNTRY_CODES_ALPHA3`: geography lists used by filtering/tagging.
- `TECH_KEYWORDS`: broad tech relevance list.
- `TECH_CATEGORY_MAP`: keyword buckets for software, data/AI, cloud/DevOps,
  security, IT/networking, product/design, and QA.
- `BROAD_TECH_SEARCH_TERMS`: shared query list for search-based sites.
- `REQUEST_TIMEOUT`, `MIN_DELAY`, `MAX_DELAY`, `MAX_RETRIES`,
  `DEFAULT_MAX_PAGES`, `HARD_PAGE_CAP`, `DEFAULT_HEADERS`, and `OUTPUT_DIR`:
  request defaults and output configuration.

The current registered scrapers do not all use every constant. For example,
API/RSS collectors can ignore page counts, and some boards use a fixed query
or category rather than the shared term list.

## 4. Production scraper registry

The authoritative registry and default run order live in
[`scripts/run_scrapers.py`](../scripts/run_scrapers.py), not in
`src/collectors/__init__.py`.

| Registry key / class | Source and approach | Collection and parsing behavior |
|---|---|---|
| `brightermonday` / `BrighterMondayScraper` | BrighterMonday Kenya and Uganda; HTML search/category pages. | `scrape()` loops country and page, tries card selectors then `/listings/` anchors, dedupes by URL, stops a country at the first page with no parsed jobs. `_parse_card()` and `_parse_anchor()` funnel to `_build()`, which extracts title, company, location, salary and summary. `enrich_with_description(record)` is an optional extra detail-page fetch; the main runner does not call it. Imports BeautifulSoup, `BaseScraper`, `build_record`, and three shared parsing helpers. |
| `fuzu` / `FuzuScraper` | Fuzu; search endpoint with broad tech query terms. | `scrape()` loops terms/pages and tries selectors before `/jobs/...` anchors; dedupes by URL-derived source ID. `_parse_card()` and `_parse_anchor()` call `_build()`, which assembles title/company/location/deadline. Imports BeautifulSoup, base class, record builder, parsing helpers, and `BROAD_TECH_SEARCH_TERMS`. |
| `myjobmag` / `MyJobMagScraper` | MyJobMag Nigeria and Kenya; recent/general listing pages. | `scrape()` loops country and page and tries selectors then `/job/` anchors. `_is_relevant(record)` filters title/description using `is_tech_job()`. `_parse_card()` may extract multiple child vacancies from one card; `_parse_anchor()` handles fallback anchors; `_build()` extracts company, description, location and employment type. Imports BeautifulSoup, base, `build_record`, `is_tech_job`, and HTML parsing helpers. |
| `jobberman` / `JobbermanScraper` | Jobberman Nigeria and Ghana; date-sorted search pages. | `scrape()` loops country, broad search term, and page. Card selectors or `/listings/` anchors feed `_parse_card()` / `_parse_anchor()` and `_build()`. Deduplicates by source job ID. Imports BeautifulSoup, base, `build_record`, parsing helpers, and shared search terms. |
| `jobwebkenya` / `JobWebKenyaScraper` | JobWebKenya; WordPress search endpoint. | `scrape()` runs each broad term via `?s=...` and paginates WordPress-style paths. `_parse_card()` or `_parse_anchor()` calls `_build()`, which derives title/company, date and excerpt; tags country Kenya. Imports BeautifulSoup, base, `build_record`, parsing helpers, and broad terms. |
| `remoteok` / `RemoteOKScraper` | RemoteOK public JSON API. | `scrape()` fetches one JSON list; filters to Africa-related or open-to-all postings, then maps API keys to the schema. `max_pages` is accepted for interface compatibility but unused. `_format_salary(job)` formats available min/max values. Imports `build_record`, country guesser, base, and African country list; no BeautifulSoup. |
| `weworkremotely` / `WeWorkRemotelyScraper` | We Work Remotely category RSS feeds. | `scrape()` reads Programming, DevOps/SysAdmin and Product RSS feeds with BeautifulSoup's XML parser; parses company/title, description and publication date. `max_pages` is unused because feeds are not paginated. Global/Africa scope is inferred, but the code deliberately does not drop items that lack a geographic marker. Imports BeautifulSoup, base, record/country helpers, and African country list. |
| `careerjet` / `CareerJetScraper` | CareerJet country editions; date-sorted search pages. | `scrape()` loops country, broad term, and page; selectors fall back to `/jobad/` or `/job/` anchors. `_parse_card()` / `_parse_anchor()` call `_build()` for title, company, location, description and date. Imports BeautifulSoup, base, `build_record`, parsing helpers and broad terms. |
| `linkedin` / `LinkedInGuestScraper` | Logged-out LinkedIn guest jobs endpoint. | `scrape()` loops locations, terms and offsets of 25; parses `<li>` cards. `_parse_card()` extracts title/company/location/link/date, with no full description. Adds a four-second delay in addition to base politeness. Imports `time`, BeautifulSoup, base and `build_record`. **High fragility and policy caution are documented in the module; requests can be blocked/rate-limited.** |
| `indeed` / `IndeedScraper` | Indeed country subdomains with global-domain fallback. | `scrape()` resolves a domain per country, then loops terms and 10-result offsets; `_resolve_working_domain()` probes candidate domains, `_parse_card()` maps result card fields. `use_cloudscraper=True` enables optional cloudscraper support. Imports BeautifulSoup, base, `build_record` and `text_or_none`. The module documents strong anti-bot/availability caveats. |
| `jobicy` / `JobicyScraper` | Jobicy public remote-jobs JSON API. | `scrape()` fetches a batch (`count`, default 100), applies tech and Africa/global filters, then maps JSON fields. `max_pages` is unused. Imports record/country/tech helpers, base and African country list. |
| `careers24` / `Careers24Scraper` | Careers24 South Africa; date-sorted broad tech search. | `scrape()` loops terms/pages, uses candidate card selectors or job URL anchors. `_parse_card()` / `_parse_anchor()` call `_build()` for title/company/location/salary/date. Imports BeautifulSoup, base, `build_record`, parsing helpers, and broad terms. |
| `pnet` / `PNetScraper` | PNet South Africa; fixed IT category facet. | `__init__()` sets a longer 45-second timeout. `scrape()` loops category pages, then card/anchor parsing; `_parse_card()` and `_parse_anchor()` funnel to `_build()`. Imports BeautifulSoup, base, `build_record`, and parsing helpers. |
| `talent_com` / `TalentComScraper` | Talent.com country subdomains and search URLs. | `slugify(text)` builds query/location URL slugs. `scrape()` loops country, broad term and page; collects `/view?id=...` anchors. `_parse()` extracts title, company/location bullet line, snippet and update text. Imports `re`, BeautifulSoup, base, `build_record`, anchor/text helpers, and shared search terms. |
| `hotnigerianjobs` / `HotNigerianJobsScraper` | Hot Nigerian Jobs technology-industry HTML listing. | `scrape()` walks the industry path and inferred subsequent-page paths, using `/hotjobs/...html` anchors. `_parse()` applies regexes to listing text for posted date/company/location/salary and builds a Nigeria record. Imports `re`, BeautifulSoup, base, `build_record`, and anchor/text helpers. The module warns that pagination beyond page 1 is inferred rather than verified. |

### Source classes: shared and source-specific method pattern

The search-based HTML classes generally have this shape:

1. `scrape()` owns query loops, request errors, page stopping, deduplication
   and politeness delays.
2. `_parse_card()` consumes a wrapper found by a CSS selector.
3. `_parse_anchor()` consumes fallback `(anchor, container)` results.
4. `_build()` extracts fields and calls `build_record()`.

Not every scraper has all four methods. Remote/API/RSS sources parse a
different payload and do not need `_parse_card()`. `_` names mean helpers
intended for the class itself, not a separate public runner API.

### Import inventory for the registered collectors

- **HTML parsers:** `BeautifulSoup` is used by
  `brightermonday.py`, `fuzu.py`, `myjobmag.py`, `jobberman.py`,
  `jobwebkenya.py`, `careerjet.py`, `careers24.py`, `pnet.py`,
  `talent_com.py`, `hotnigerianjobs.py`, `linkedin_guest.py`, and `indeed.py`.
  The first ten use the `lxml` parser; We Work Remotely uses BeautifulSoup's
  `xml` parser for RSS.
- **Common scraper imports:** `BaseScraper` and `build_record` are used by
  all registered collectors. Selector/anchor/text helpers are used by the
  search-board collectors; API/RSS sources instead map structured payloads.
- **Configuration imports:** `BROAD_TECH_SEARCH_TERMS` is used by Fuzu,
  Jobberman, JobWebKenya, CareerJet, Careers24 and Talent.com. African
  country lists and `guess_country()` are used by global remote feeds.
- **Special imports:** `time` in LinkedIn for extra delay; `re` in
  HotNigerianJobs and Talent.com; optional `cloudscraper` is loaded in the
  base class but activated only for Indeed.

The direct `if __name__ == "__main__"` blocks in most source files call
`run_and_save()` for an individual local test. They are separate from the
registry runner and often use lower page limits.

## 5. Registry runner and downstream flow

### [`scripts/run_scrapers.py`](../scripts/run_scrapers.py)

**Imports:** `argparse` parses CLI options; `os` creates output directories;
`sys` adjusts imports/exits; `Path` resolves the project root; `pandas`
concatenates and writes frames. It imports the schema/output directory and
each of the 15 registered classes.

**Functions**

- `run_sources(source_names, max_pages)`: creates `output/`, instantiates
  each class from the registry, calls `.scrape(max_pages=...)`, writes
  `output/<registry-key>.csv`, concatenates returned frames, drops duplicate
  `job_id`s, then writes `output/master_africa_tech_jobs.csv`.
- `main()`: handles `--sources`, `--max-pages`, and `--list`; defaults to
  `RECOMMENDED_PRIORITY`.

**Failure behavior to know**

- An exception from one scraper is logged and the runner continues with
  later sources.
- A scraper returning an empty list still produces an empty per-source CSV
  and contributes an empty frame.
- If all selected scrapers return empty lists but did not raise, the runner
  can write an empty master. Check source counts before using a run as an
  authoritative refresh.
- Deduplication is by `job_id`; each source's own `seen_urls`/`seen_ids`
  avoids repeated pages/queries before this cross-source pass.

### The default source order

`RECOMMENDED_PRIORITY` currently runs: RemoteOK, We Work Remotely, Jobicy,
Talent.com, Hot Nigerian Jobs, LinkedIn, MyJobMag, JobWebKenya,
BrighterMonday, Fuzu, Jobberman, CareerJet, Careers24, PNet, then Indeed.
This reflects observed reliability/volume, not guaranteed availability.

### Pipeline callers

- [`scripts/run_pipeline.py`](../scripts/run_pipeline.py): `step_scrapers()`
  invokes the registry; `step_merge_techmap()` converts TechMap JSONL;
  `step_merge_master()` unions existing master + current scraper master +
  TechMap and dedupes; `step_update_master_full()` accumulates into the
  comprehensive backend CSV; `step_stage1()` through `step_stage4()` run
  data loading, cleaning, NLP and analytics. Its flags include
  `--no-scrape`, `--scrape-only`, `--max-pages`, `--nlp-batch-size`,
  `--dry-run`.
- [`scripts/run_scheduled_scrape.py`](../scripts/run_scheduled_scrape.py):
  cron-oriented runner. `exclusive_run_lock()` uses Linux `fcntl` so
  scheduled runs don't overlap; `configure_logging()` writes
  `logs/scraper-schedule.log`; `main()` validates source names, runs the
  registry, merges TechMap and then invokes `run_full_refresh()`.
- [`src/pipeline/full_refresh.py`](../src/pipeline/full_refresh.py):
  `run_full_refresh(master_csv, nlp_batch_size)` executes stages 1–4 and
  rebuilds the RAG index from the current stage-3 output.
  `_latest_file(directory, pattern)` selects the newly generated latest
  stage file by modification time.
- [`scripts/run_complete_pipeline.py`](../scripts/run_complete_pipeline.py):
  data-only wrapper around `run_pipeline.py` followed by
  `build_rag_index.py`. It preserves generated outputs and cleans/restores
  the `.last_stage1_output` marker. It does not start web services or ingest
  into a running backend database.
- [`scripts/jobpulse.py`](../scripts/jobpulse.py): convenience CLI for
  refresh/scrape/recommend/ask. `main()` delegates to other scripts through
  `_run(script, arguments)`.

`run_scrapers.py` itself does not ingest rows into the application database.
Database ingestion is a separate backend API/startup concern. After new
files/indexes are generated, an already-running backend/frontend may need a
restart or explicit data refresh, depending on how that deployment stores
its database.

## 6. Other collector modules (not in `SCRAPER_REGISTRY`)

### [`src/collectors/remotive.py`](../src/collectors/remotive.py)

Standalone Remotive JSON API collector; imported by no class in
`run_scrapers.py` and is not run by the default source list.

- Imports `re`, `hashlib`, `requests`, `pandas`, and UTC datetime helpers.
- `clean_text(text)`: strips HTML-looking tags and collapses whitespace.
- `generate_job_id(value)`: SHA-256 prefix helper.
- `classify_category(title, category)`: heuristic category classifier.
- `collect(limit=100)`: requests the API, filters for tech categories/title
  terms, maps records, and returns a DataFrame.

It uses direct `requests.get()` instead of `BaseScraper`, and its returned
columns are not identical to `SCHEMA_COLUMNS`: it includes
`remote_eligible` and `_is_tech_candidate`, uses title-case source/work mode,
and does not use the canonical `build_record()` hash. Normalize it before
merging with the registered scraper master.

### [`src/collectors/BM.py`](../src/collectors/BM.py)

Older standalone BrighterMonday Kenya historical/detail-page collector. It
is not the same implementation as registered `BrighterMondayScraper`.

**Imports:** `re`, `time`, `hashlib`, `requests`, `pandas`,
`BeautifulSoup`, `datetime/timezone`, and `urljoin/urlparse`.

**Functions:** `create_session()` configures requests headers;
`clean_text()` normalizes whitespace; `normalize_url()` strips query/fragment
to canonical page URL; `generate_job_id()` hashes a URL; `get_page()` delays,
requests and raises for HTTP errors; `extract_job_links()` finds
`/listings/` links; `find_next_page()` finds next pagination anchors;
`extract_description()` chooses sufficiently long main/article text;
`classify_category(title)` maps title keywords; `detect_work_mode(location,
text)` returns work mode, remote flag and scope; `parse_job_page(html, url)`
extracts a detail page into a legacy record; `collect(max_pages=10)` walks
listing pages, fetches each detail page, and returns a DataFrame.

This module uses its own HTTP session and schema variant (`remote_eligible`,
`_is_tech_candidate`, source `"BrighterMonday"`). It doesn't inherit
`BaseScraper`.

### [`src/collectors/brightermonday_historical.py`](../src/collectors/brightermonday_historical.py)

Older long-history BrighterMonday detail scraper, not in the current runner.

**Imports:** `os`, `re`, `time`, `hashlib`, `requests`, `pandas`,
`BeautifulSoup`, `datetime/timezone`, and URL joining/parsing utilities.

**Functions:** `create_session`, `clean_text`, `normalize_url`,
`generate_job_id`, `get_page`, `is_job_url`, `extract_job_links`,
`find_next_page`, `classify_category`, `extract_description`,
`parse_job_page`, `discover_historical_urls`, `collect_historical_jobs`,
and `main`. The first five provide HTTP/text/ID primitives;
`is_job_url` and `extract_job_links` filter posting URLs;
`find_next_page` handles next links and repeated-page protection;
the classifiers/detail parser create records; `discover_historical_urls()`
walks up to `MAX_PAGES`; `collect_historical_jobs()` fetches each discovered
detail page into a DataFrame; `main()` saves to
`data/raw/brightermonday_historical_jobs.csv`.

### [`src/collectors/fuzu_historical.py`](../src/collectors/fuzu_historical.py)

Older Fuzu historical collector, not in the current runner.

**Imports:** `re`, `time`, `hashlib`, `requests`, `pandas`,
`BeautifulSoup`, `datetime/timezone`, and URL joining/parsing utilities.

**Functions:** `create_session`, `clean_text`, `normalize_url`,
`generate_job_id`, `get_page`, `is_job_url`, `extract_job_links`,
`build_page_url`, `extract_description`, `extract_value`, `is_tech_job`,
`classify_category`, `detect_work_mode`, `parse_job_page`, and `collect`.
They configure HTTP, identify valid detail URLs, paginate multiple category
pages, parse labeled detail values and descriptions, classify tech roles,
and gather older records. `collect()` guards against repeated pages using a
hash of visible page text and returns a DataFrame; the script entry point
saves `data/raw/fuzu_historical_jobs.csv`.

### [`src/collectors/myjobmag_historical.py`](../src/collectors/myjobmag_historical.py)

Older deep-history MyJobMag Kenya collector, not in the current runner.

**Imports:** `os`, `re`, `time`, `hashlib`, `requests`, `pandas`,
`BeautifulSoup`, `datetime/timezone`, and URL joining/parsing utilities.

**Functions:** `create_session`, `clean_text`, `normalize_url`,
`generate_job_id`, `get_page`, `is_job_url`, `extract_job_links`,
`is_tech_title`, `classify_category`, `extract_labeled_value`,
`extract_description`, `parse_job_page`, `collect_category`, and `collect`.
They handle session/normalization, detect job detail URLs, filter job titles
against tech regexes, extract labeled fields, parse detail pages, crawl a
category's page range, and combine historical records.

**Known issue:** `collect()` currently builds the final frame with
`pd.DataFrame(record)` instead of the accumulated `records` list. As a
result, pandas receives a mapping of scalar values and raises a `ValueError`
when records were collected. If no record was assigned, it raises an
`UnboundLocalError` instead. This standalone legacy collector should be fixed
before relying on its output.

## 7. What changes when a website changes

For a registered HTML source, debug in this order:

1. Run only one source with a small page limit:
   `python scripts/run_scrapers.py --sources myjobmag --max-pages 1`.
2. Check the log for request failures, HTTP status, parsed record counts and
   the stop page.
3. If zero cards were parsed, inspect the latest
   `output/debug/<source>_*.html`. Confirm whether it is the real listing,
   an empty page, a CAPTCHA, or a JavaScript shell.
4. Confirm the job link URL pattern first. The anchor fallback depends on
   stable detail URLs and can survive changed wrapper classes, but cannot
   recover content absent from the returned HTML.
5. Update candidate selectors or extraction logic for the changed markup,
   then test the parser against a saved HTML sample before a larger crawl.

For JSON/RSS sources, inspect the response shape/content instead of CSS
selectors. For 403/429/rate-limiting, lowering request volume and respecting
the source's access rules is preferable to trying to evade blocks.

## 8. Running and inspecting the scraper suite

```bash
# See the 15 registered names
python scripts/run_scrapers.py --list

# Test one source with one page/round
python scripts/run_scrapers.py --sources remoteok --max-pages 1

# Run selected sources
python scripts/run_scrapers.py --sources remoteok weworkremotely myjobmag --max-pages 3

# Run the registered suite at the runner default
python scripts/run_scrapers.py

# Run scrape, stages 1–4 and rebuild the RAG index (data only)
python scripts/run_complete_pipeline.py
```

Inspect `output/<source>.csv` first, then `output/master_africa_tech_jobs.csv`.
The runner's success exit does not guarantee every site returned data:
scraper failures are isolated so the rest of the source list can continue.
Always compare per-source row counts and check the logs/debug HTML before
treating an output as complete.
