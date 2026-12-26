---
name: borme-registry
description: Answer questions about Spanish companies from the official commercial registry gazette (BORME, Boletín Oficial del Registro Mercantil) through the BORME MCP server at mcp.bormeapi.com. Use when the user wants to look up or check a Spanish company (empresa, sociedad) or asks about its history, incorporation (constitución), director or officer appointments and terminations (nombramientos, ceses, administrador, apoderado, consejero), insolvency (concurso de acreedores), dissolution, liquidation or extinction, registered-office or name changes (domicilio social, denominación), capital changes, mergers, whether it is still active, a NIF/CIF tax ID, who owns a brand or trading name (marca, nombre comercial), or what was published in BORME on a given day or in a given province.
---

# BORME - the gazette of Spain's commercial registry

The `borme` MCP server holds the company notices of BORME Section A since
2009, parsed into typed events, plus tax-ID and trademark lookups, EU VAT
number checks, and searches for public contract awards and public aid. This
skill says which tool to call, how to chain them, and how to report what comes
back. Each tool's description and parameter schema explain its parameters;
read them too.

## Connect

The hosted endpoint is `https://mcp.bormeapi.com/mcp` (Streamable HTTP). It
works without a key on the free plan. With a key, send it in the `X-API-Key`
header:

- Claude Code:
  `claude mcp add --transport http --scope user --header "X-API-Key: YOUR_KEY" borme https://mcp.bormeapi.com/mcp`
- Clients configured with JSON (Cursor's `mcp.json` and similar):
  `{"mcpServers": {"borme": {"url": "https://mcp.bormeapi.com/mcp", "headers": {"X-API-Key": "YOUR_KEY"}}}}`
- Assistants with custom connectors that sign in with OAuth (Claude.ai,
  ChatGPT, Copilot): `https://mcp.bormeapi.com/mcp/oauth`. The user signs in
  with their BORME API account and the plan of that account applies; there is
  no key to paste.

Keys: https://bormeapi.com/account. Plans and prices: https://bormeapi.com/#pricing.
Setup for each client: https://bormeapi.com/mcp.

If the `borme` tools are not available in this session, say the BORME MCP
server is not connected, give the user the lines above, and do not answer from
memory.

## What each plan includes

- **No key (free):** `search_events`, `company_history` and `daily_digest`
  over the last 7 days; `search_companies` (first 5 results);
  `list_act_types`, `registry_stats` and `account_status`. 50 calls a day per
  IP address.
- **basic:** the last 365 days, plus `company_by_nif`, `brand_owner`,
  `company_brands`, `company_snapshot`, `company_contracts`,
  `company_grants` and `vat_check`.
- **pro:** everything in basic, with the full history back to 2009, plus
  `company_signals`, `act_stats`, `company_group` and `group_history`.
- **risk:** everything in pro, plus `recent_signals` and the
  `CONSOLIDATION` and `PE_ENTRY` signals in `company_signals`.

On every plan, calls to `list_act_types`, `registry_stats` and
`account_status` do not count against the daily quota.

When an answer carries `plan_window`, the plan's window was applied
(`company_history` carries it on every free or basic answer). Tell the user
once, in one sentence, and say what covers the rest: a key for the last 365
days (basic), pro for the full history. Do not retry with older dates - the
server cuts them the same way - and do not take an empty result as proof that
nothing happened earlier.

A refusal that names a plan, or says a company's notices lie outside the
window, is not a server failure: relay its message, say which plan covers it,
and do not retry. `account_status` shows the plan, what is left of today's
quota and the state of the key.

## Pick the tool

- **"How much data is there / how fresh is it?"** → `registry_stats`. Call it
  before you trust a date filter for an unusual period.
- **"What plan am I on, how many requests are left today, is my key still
  valid?"** → `account_status`. Call it too after a `KEY_REJECTED`,
  `PLAN_REQUIRED` or `QUOTA_EXCEEDED` error and before a long run of calls.
- **A company name** → `search_companies` first, then `company_history` with
  the slug of the company the user means. A `fuzzy` match is a lead, not an
  identification; say so.
- **One company's story** → `company_history`. Pass a slug; if you only have
  a name, use `search_companies` first. If `company_history` is given a name
  and returns a list of candidate slugs, show them and let the user choose; do
  not pick one yourself.
- **A company's profile** (status, officer roles taken from the published
  acts, sole shareholder as named in the published notice, capital, address,
  NIF with its source) → `company_snapshot`. The officer roles are not a verified list of
  current officers; for dated acts use `company_history`.
- **One company's risk signals** → `company_signals`. No signals is not proof
  of good health.
- **Companies linked to one company through sole shareholders** →
  `company_group`; the BORME events of all of them → `group_history`. The
  links come from BORME publications and do not establish current ownership,
  control or a legal group.
- **Public contracts a company has won** → `company_contracts`.
- **Public aid a company has been granted** → `company_grants`. Only the
  instrument `subsidy` is a grant: for a loan the amount is the principal
  lent, for a guarantee the amount guaranteed. Do not add them up.
- **How many mergers, incorporations or other acts per month, quarter or
  year** → `act_stats`. `companies` counts distinct companies in each row, so
  do not add rows up.
- **Whether VIES reports an EU VAT number as valid for intra-EU
  transactions** → `vat_check`. Give the date of the check (`request_date`).
  It does not identify the holder, and a negative result says nothing about
  the Spanish tax ID.
- **Events across many companies** (by date, province, event type, or a
  substring of the company name) → `search_events`.
- **"What happened in BORME on day X?"** → `daily_digest`.
- **A NIF/CIF tax ID** → `company_by_nif`, then `company_history` with the
  returned slug.
- **A brand or trading name** that is not the registered company name →
  `brand_owner`, then `company_history` with the slug.
- **What trading names a company uses, or which trademarks it sells under** →
  `company_brands` with the slug.
- **Latest risk signals** (insolvency declarations, phoenix companies, mass
  officer exits, AEAT debtor-list entries) → `recent_signals`. It returns a
  sample, at most 10 rows from the last 7 days: never present it
  as a complete list.

## Filters that work first time

- **Event types are enums.** Call `list_act_types` once and use its
  `act_type` values (`INCORPORATION`, `APPOINTMENTS`, `TERMINATIONS`,
  `INSOLVENCY_DECLARATION`, …). Do not invent enum names from the Spanish
  wording.
- **Insolvency:** filter on both `INSOLVENCY_DECLARATION` and
  `INSOLVENCY_STATUS`. An `INSOLVENCY_STATUS` (*Situación concursal*) notice
  can record any stage of the proceedings, among them a request for a
  declaration, the declaration, the appointment of the insolvency
  administrator, the opening of the liquidation phase and the conclusion:
  read `payload` before you say a company was declared insolvent; otherwise
  call it an insolvency-proceedings notice. The older suspension-of-payments
  and bankruptcy procedures the registry still records are
  `SUSPENSION_OF_PAYMENTS` and `BANKRUPTCY_LEGACY`.
- **Provinces** take the name BORME prints, without regard to accents or case:
  `MADRID`, `CADIZ`. Either name of a bilingual pair works (`VALENCIA` or
  `VALÈNCIA`), and so do common alternatives (`VIZCAYA`, `GERONA`, `SEVILLE`).
- **Dates** are `YYYY-MM-DD` and refer to the BORME publication day, not the
  day the company took the decision. The registry inscription date is in
  `registral.reg_date`.
- **Name search** needs at least three letters or digits. A very common word
  matches thousands of companies; `company_name_match` then says the answer
  is partial. Narrow the search with a province or a date range.
- **`count` in `search_events` is the size of this page, not a total.** The
  tool returns up to `limit` events (default 50, at most 200), newest first
  unless `order` is `asc`. While `has_more` is true, pass `next_cursor` as
  `cursor` for the next page; to count the events of a period, add up the
  `count` of every page. National totals per event type for one day are in
  `daily_digest`.
- `company_history` pages with `offset` and returns `next_offset`.

## Report it faithfully

- **Registry data stays as published.** Company names, people's names,
  addresses and `act_type_raw` / `role_raw` are quoted as BORME printed them.
  Translate the labels around them into the user's language: event types,
  roles and powers of attorney (`PROXY_HOLDER` is an *apoderado*, a person
  holding a power of attorney), statuses and headings. For a Spanish-speaking
  user, take act-type labels from the `spanish` field of `list_act_types` and
  spell out the registry's role abbreviations (`Adm. Solid.` → administrador
  solidario) instead of translating the English enums back.
- **BORME records changes, not the current state.** Before saying who holds a
  post now, check later events for a termination or a new appointment to the
  same post, and say "according to BORME notices up to <date of the latest
  event>". Under a plan window, say the appointment may predate it.
- **A NIF miss means "not matched yet"**, not "this company does not exist":
  BORME has no tax-ID field and the mapping covers only some of the
  companies. The exception is the reason `nif_check_character_failed`: that
  identifier fails the official check-character rule and was never issued.
  Say so, and pass on the identifier with a valid check character
  (`corrected_check_character`, which assumes the error is in the last
  character) and any `did_you_mean` companies; do not present either as the
  company's NIF.
- **`nif_caveat`** means the tax ID's first letter (the entity-type letter)
  disagrees with the legal form in the company's name. Show the caveat; do
  not present the match as settled.
- **`ambiguous: true`** means several companies are candidates. List them and
  ask which one the user means.
- **Trademarks are not names.** In `brand_owner` and `company_brands`, a
  `commercial_name` is another name for the business; a `trademark` is
  something it sells. Never say a company "is called" one of its trademarks.
  Brands are linked to companies by the holder's name (the patent office
  publishes no tax IDs), so present a hit as strong evidence, not as a
  registry-confirmed fact.
- **Risk signals are flags, not findings.** Say a company "was flagged as a
  possible phoenix company" or "appeared on the AEAT debtor list of <year>",
  never that it "is" a phoenix company or "owes" tax; name the events behind
  the flag and their dates.
- **Counts from `registry_stats` come from the latest hourly snapshot; each
  falls back to a planner estimate if its snapshot value is missing or
  unreadable.** The response does
  not identify which source was used or provide a snapshot timestamp. Explain
  these limits when presenting the counts; do not describe them as live counts
  or assign them a specific timestamp.
- Give the BORME publication date and the `borme_id` of every event you cite,
  so the user can find the notice.

## Not in this server

- Annual accounts and balance sheets: BORME publishes registry events, not
  accounts.
- BORME Section C notices (legal announcements such as general-meeting calls
  and merger announcements).
- Sole traders (*autónomos*) and companies that never appeared in Section A.
- Notices published before 2009.

Say so instead of guessing, and do not fill the gap from memory.
