"""Local stdio MCP server that wraps the BORME API REST endpoints.

The tools, with their names, titles, descriptions, input schemas and
annotations, come from
tools.json, a copy of the hosted server's tools/list (regenerate it with
scripts/update_tools.py). Each tool call becomes one or more requests to the
public REST API at https://api.bormeapi.com/v1, with BORME_API_KEY, when set,
in the X-API-Key header. The prompts and resources come from prompts.py, a
copy of the hosted server's module. Nothing touches the network until a tool
is called or a resource is read.

The hosted server at https://mcp.bormeapi.com/mcp is the recommended way to
use BORME API from an MCP client; this server is for stdio-only clients and
for MCP directories that build and inspect a container.
"""
import asyncio
import datetime as dt
import json
import os
from pathlib import Path
from urllib.parse import quote, urlsplit

import httpx
import mcp.server.stdio
import mcp.types as types
from mcp.server.lowlevel import NotificationOptions, Server
from mcp.server.lowlevel.helper_types import ReadResourceContents
from mcp.server.models import InitializationOptions

import prompts

VERSION = "2.3.1"
HERE = Path(__file__).resolve().parent
SPEC = json.loads((HERE / "tools.json").read_text(encoding="utf-8"))
TOOLS = {t["name"]: t for t in SPEC["tools"]}

API_BASE = os.environ.get("BORME_API_URL", "https://api.bormeapi.com").rstrip("/")
USER_AGENT = f"borme-mcp-local/{VERSION} (+https://github.com/bormeapi/borme-mcp)"
NO_KEY_HINT = (
    "This tool needs a BORME API key when used through the local server: set "
    "BORME_API_KEY (a free key is available at https://bormeapi.com/account), "
    "or connect to the hosted server at https://mcp.bormeapi.com/mcp, which "
    "serves the free plan without a key."
)

MAX_REDIRECTS = 3
LOOPBACK_HOSTS = ("localhost", "127.0.0.1", "::1")


def check_base(url):
    """The API address; https, or plain http for a server on this machine."""
    parts = urlsplit(url)
    if parts.hostname and (parts.scheme == "https" or
                           (parts.scheme == "http" and parts.hostname in LOOPBACK_HOSTS)):
        return url
    raise ValueError("BORME_API_URL must be an https address (plain http is accepted "
                     "only for localhost, 127.0.0.1 and ::1)")


def check_key(key):
    if not (key.isascii() and key.isprintable()):
        raise ValueError("BORME_API_KEY contains a line break or another character "
                         "that an API key cannot have: copy the key again")
    return key


server = Server("borme-mcp", version=VERSION)


class ApiError(Exception):
    def __init__(self, status, body):
        super().__init__(f"HTTP {status}")
        self.status = status
        self.body = body


def seg(value):
    """One URL path segment, fully encoded."""
    return quote(str(value), safe="")


def clean(params):
    """Drop arguments the caller did not give; lists become repeated params."""
    out = []
    for key, value in params.items():
        if value is None or value == "" or value == []:
            continue
        if isinstance(value, (list, tuple)):
            out.extend((key, str(v)) for v in value)
        elif isinstance(value, bool):
            out.append((key, "true" if value else "false"))
        else:
            out.append((key, str(value)))
    return out


class Api:
    # Tests pass an httpx.MockTransport; normal use leaves it None.
    transport = None

    def __init__(self):
        headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
        key = check_key(os.environ.get("BORME_API_KEY", "").strip())
        if key:
            headers["X-API-Key"] = key
        self.has_key = bool(key)
        self.client = httpx.AsyncClient(base_url=check_base(API_BASE), headers=headers,
                                        timeout=60, follow_redirects=False,
                                        transport=self.transport)

    async def get(self, path, params=None):
        resp = await self.client.get(path, params=clean(params or {}))
        # An old company slug redirects to the current one on the same host.
        origin = resp.request.url.copy_with(raw_path=b"/")
        for _ in range(MAX_REDIRECTS):
            following = resp.next_request
            if following is None or following.url.copy_with(raw_path=b"/", fragment=None) != origin:
                break
            resp = await self.client.send(following)
        if 300 <= resp.status_code < 400:
            raise ApiError(resp.status_code, {"detail": "redirect not followed"})
        try:
            body = resp.json()
        except ValueError:
            body = {"detail": resp.text[:500]}
        if resp.status_code >= 400:
            raise ApiError(resp.status_code, body)
        return body

    async def close(self):
        await self.client.aclose()


# --- one handler per tool -------------------------------------------------

def event_order(event):
    return (event.get("date") or "", str(event.get("event_id") or ""))


async def events_by_act_types(api, params, act_types, order):
    """GET /v1/events for several act types.

    REST /v1/events filters by one act type per request, so several act types
    become one request each, merged by publication date in the requested
    order, without duplicates, and cut to the limit. A merged page has no
    next_cursor: narrow the filters, or ask for one act type at a time.
    """
    limit = int(params.get("limit") or 50)
    pages = [await api.get("/v1/events", {**params, "act_type": t}) for t in act_types]
    seen, events = set(), []
    for page in pages:
        for event in page.get("events") or []:
            if event.get("event_id") not in seen:
                seen.add(event.get("event_id"))
                events.append(event)
    events.sort(key=event_order, reverse=(order or "desc") != "asc")
    more = len(events) > limit or any(p.get("has_more") for p in pages)
    out = {key: value for key, value in pages[0].items()
           if key not in ("events", "count", "next_cursor", "has_more")}
    out.update({"count": min(len(events), limit), "events": events[:limit],
                "next_cursor": None, "has_more": more})
    if more:
        out["note"] = ("several act types were merged from one request each; there "
                       "is no next page: narrow the filters or ask for one act type "
                       "at a time to page with cursor")
    return out


async def search_events(api, a):
    params = {
        "date_from": a.get("date_from"),
        "date_to": a.get("date_to"),
        # REST takes several provinces, and several CNAE version bases,
        # separated by commas.
        "province": ",".join(a.get("provinces") or []) or None,
        "company_name_contains": a.get("company_name_contains"),
        "holder_kind": a.get("holder_kind"),
        "cnae": a.get("cnae"),
        "cnae_version": a.get("cnae_version"),
        "include_inferred": a.get("include_inferred"),
        "division": a.get("division"),
        "cnae_version_basis": ",".join(a.get("cnae_version_basis") or []) or None,
        "cursor": a.get("cursor"),
        "order": a.get("order"),
        "limit": a.get("limit", 50),
    }
    act_types = list(dict.fromkeys(a.get("act_types") or []))
    if len(act_types) > 1:
        if a.get("cursor"):
            raise ValueError("cursor pages one act type at a time through the REST "
                             "API: pass a single act type with cursor")
        return await events_by_act_types(api, params, act_types, a.get("order"))
    params["act_type"] = act_types[0] if act_types else None
    return await api.get("/v1/events", params)


async def company_history(api, a):
    company = str(a["company"]).strip()
    page = {"limit": a.get("limit", 100), "offset": a.get("offset", 0),
            "order": a.get("order", "desc"),
            "include_inferred": a.get("include_inferred")}
    return await company_request(api, company, "/events", page)


async def company_request(api, company, suffix="", params=None):
    """Use a slug first, then the same name fallback for company tools."""
    company = str(company).strip()
    try:
        return await api.get(f"/v1/companies/{seg(company)}{suffix}", params)
    except ApiError as err:
        if err.status != 404:
            raise
    # Not a known slug: treat it as a name.
    found = await api.get("/v1/companies", {"name": company, "limit": 10})
    cards = found.get("companies") or []
    if len(cards) == 1:
        slug = cards[0]["company_slug"]
        return await api.get(f"/v1/companies/{seg(slug)}{suffix}", params)
    return {
        "company": company,
        "detail": ("no company with this slug; candidates by name follow, "
                   "call again with one company_slug" if cards else
                   "no company found with this slug or name"),
        "candidates": [
            {k: c.get(k) for k in ("company_slug", "name", "province", "status", "match")}
            for c in cards
        ],
    }


async def company_snapshot(api, a):
    return await company_request(api, a["company"], "",
                                 {"include_inferred": a.get("include_inferred")})


async def company_signals(api, a):
    return await company_request(api, a["company"], "/signals", {
        "signal_type": ",".join(a.get("signal_types") or []) or None,
        "date_from": a.get("date_from"), "date_to": a.get("date_to"),
        "limit": a.get("limit", 50), "offset": a.get("offset", 0),
    })


async def act_stats(api, a):
    return await api.get("/v1/stats/acts", {
        "act_types": ",".join(a.get("act_types") or []) or None,
        "provinces": ",".join(a.get("provinces") or []) or None,
        "by_province": a.get("by_province", False),
        "grain": a.get("grain", "month"),
        "date_from": a.get("date_from"), "date_to": a.get("date_to"),
        "limit": a.get("limit", 1000),
        "sectors": ",".join(a.get("sectors") or []) or None,
        "include_inferred": a.get("include_inferred"),
    })


async def company_by_nif(api, a):
    return await api.get(f"/v1/companies/by-nif/{seg(a['nif'])}")


async def brand_owner(api, a):
    return await api.get("/v1/brands", {"q": a["brand"], "limit": a.get("limit", 20)})


async def company_brands(api, a):
    return await api.get(f"/v1/companies/{seg(a['company'])}/brands",
                         {"limit": a.get("limit", 50)})


async def recent_signals(api, a):
    since = (dt.date.today() - dt.timedelta(days=10)).isoformat()
    return await api.get("/v1/signals", {"signal_type": a.get("signal_type"),
                                         "date_from": since, "limit": 10})


async def daily_digest(api, a):
    day = a.get("date")
    if not day:
        day = (await api.get("/v1/health")).get("latest_publication")
    stats = await api.get("/v1/stats/daily", {"date_from": day, "date_to": day})
    found = await events_by_act_types(
        api, {"date_from": day, "date_to": day, "limit": 200},
        ["INSOLVENCY_DECLARATION", "INSOLVENCY_STATUS"], "desc")
    # The REST API has no per-day breakdown by event type or province, so
    # this digest carries the day's totals and its insolvency notices only.
    days = stats.get("days") or []
    return {
        "date": day,
        "events": days[0].get("events") if days else 0,
        "parse_completeness": days[0].get("completeness") if days else None,
        "insolvencies": [
            {"company_name": e.get("company_name"), "company_slug": e.get("company_slug"),
             "province": e.get("province"),
             "act_types": sorted({x.get("act_type") for x in e.get("acts") or []
                                  if x.get("act_type")})}
            for e in found.get("events") or []
        ],
        "tier": stats.get("tier"),
    }


async def vat_check(api, a):
    return await api.get(f"/v1/vat/{seg(str(a['vat_number']).strip())}")


async def company_grants(api, a):
    # REST repeats instrument for several instruments.
    return await company_request(api, a["company"], "/grants", {
        "instrument": a.get("instrument") or None,
        "date_from": a.get("date_from"), "date_to": a.get("date_to"),
        "limit": a.get("limit", 50), "offset": a.get("offset", 0),
    })


async def company_contracts(api, a):
    return await company_request(api, a["company"], "/contracts", {
        "date_from": a.get("date_from"), "date_to": a.get("date_to"),
        "source": a.get("source"), "min_amount": a.get("min_amount"),
        "limit": a.get("limit", 50), "offset": a.get("offset", 0),
    })


async def company_group(api, a):
    return await company_request(api, a["company"], "/group", {
        "include_directors": bool(a.get("include_directors", False)),
    })


async def group_history(api, a):
    return await company_request(api, a["company"], "/group/events", {
        # REST takes several act types separated by commas here.
        "act_type": ",".join(a.get("act_types") or []) or None,
        "date_from": a.get("date_from"), "date_to": a.get("date_to"),
        "limit": a.get("limit", 50), "offset": a.get("offset", 0),
    })


async def search_companies(api, a):
    return await api.get("/v1/companies", {
        "name": a["name"], "province": a.get("province"), "status": a.get("status"),
        "limit": a.get("limit", 10), "offset": a.get("offset", 0),
    })


async def list_act_types(api, a):
    return await api.get("/v1/act-types")


async def registry_stats(api, a):
    health = await api.get("/v1/health")
    report = {
        "coverage": {"to": health.get("latest_publication")},
        "source": "BORME (Agencia Estatal Boletin Oficial del Estado)",
    }
    # Parse completeness comes from /v1/stats/daily, which needs a key; the
    # REST API publishes no event or company estimates, so they are left out.
    if api.has_key:
        try:
            stats = await api.get("/v1/stats/daily")
            days = sorted(stats.get("days") or [], key=lambda d: d["date"])[-30:]
            total = sum(d.get("events") or 0 for d in days)
            if total:
                report["parse_completeness_last_30d"] = round(
                    sum((d.get("events") or 0) * (d.get("completeness") or 0)
                        for d in days) / total, 4)
        except ApiError:
            pass
    return report


async def account_status(api, a):
    return await api.get("/v1/account")


HANDLERS = {
    "search_events": search_events,
    "company_history": company_history,
    "company_snapshot": company_snapshot,
    "company_signals": company_signals,
    "act_stats": act_stats,
    "company_by_nif": company_by_nif,
    "brand_owner": brand_owner,
    "company_brands": company_brands,
    "recent_signals": recent_signals,
    "daily_digest": daily_digest,
    "search_companies": search_companies,
    "list_act_types": list_act_types,
    "registry_stats": registry_stats,
    "account_status": account_status,
    "vat_check": vat_check,
    "company_grants": company_grants,
    "company_contracts": company_contracts,
    "company_group": company_group,
    "group_history": group_history,
}


# --- prompts and resources ----------------------------------------------

# Prompt arguments the text can do without; every other argument is required.
OPTIONAL_ARGS = {"board_changes": {"since"}, "new_companies_digest": {"date"}}

# The resources this server serves, besides the borme://company/{slug}
# template below. Descriptions differ from the hosted ones where the REST API
# differs.
LOCAL_RESOURCES = {
    "act-types": prompts.RESOURCES["act-types"]["description"],
    "provinces": (
        "The 52 province values BORME prints (Ceuta and Melilla among them), "
        "each with the spellings listed for it, plus Spain's autonomous "
        "communities and the autonomous cities, each with its accepted filter "
        "names and the province values included when filtering by that "
        "community or city. The same list "
        "as GET /v1/provinces. Needs BORME_API_KEY (a free key works); "
        "without one, reading it returns how to get a key."),
    "coverage": (
        "How fresh the BORME data is: the latest publication day held and, "
        "when BORME_API_KEY is set and the daily statistics return events, "
        "the event-weighted parse completeness of up to the last 30 "
        "publication days. The same report as the registry_stats tool of this server."),
}
RESOURCE_BY_URI = {prompts.RESOURCES[k]["uri"]: k for k in LOCAL_RESOURCES}


async def read_provinces(api):
    if not api.has_key:
        return {"detail": (
            "This resource reads GET /v1/provinces, which needs a BORME API "
            "key when used through the local server: set BORME_API_KEY (a free "
            "key is available at https://bormeapi.com/account), or connect to "
            "the hosted server at https://mcp.bormeapi.com/mcp.")}
    return await api.get("/v1/provinces")


async def read_act_types(api):
    return await list_act_types(api, {})


async def read_coverage(api):
    return await registry_stats(api, {})


READERS = {"act-types": read_act_types, "provinces": read_provinces,
           "coverage": read_coverage}

# The resource template: one company's latest events, as company_history
# returns them with limit 20 and order desc.
COMPANY = prompts.RESOURCES["company"]
COMPANY_PREFIX = COMPANY["uri"].split("{", 1)[0]
COMPANY_DESCRIPTION = (
    "Up to 20 of the most recent published events of one company, by slug "
    "(e.g. vaz-metales-sl, as returned by search_companies), with "
    "total_events, first_seen and last_seen: the same answer as "
    "company_history with company set to the slug, limit 20 and order desc. "
    "Needs BORME_API_KEY (a free key works); without one, reading it returns "
    "how to get a key. For more, call company_history.")


async def read_company(api, slug):
    return await api.get(f"/v1/companies/{seg(slug)}/events",
                         {"limit": 20, "offset": 0, "order": "desc"})


# --- MCP wiring -----------------------------------------------------------

@server.list_tools()
async def list_tools():
    return [types.Tool(name=t["name"], title=t.get("title"),
                       description=t["description"], inputSchema=t["inputSchema"],
                       annotations=(types.ToolAnnotations(**t["annotations"])
                                    if t.get("annotations") else None))
            for t in SPEC["tools"]]


@server.call_tool()
async def call_tool(name, arguments):
    handler = HANDLERS.get(name)
    if handler is None or name not in TOOLS:
        raise ValueError(f"unknown tool: {name}")
    api = Api()
    try:
        result = await handler(api, arguments or {})
    except ApiError as err:
        detail = err.body.get("detail") if isinstance(err.body, dict) else err.body
        message = {"error": f"BORME API answered HTTP {err.status}", "detail": detail}
        if err.status == 401 and not api.has_key:
            message["hint"] = NO_KEY_HINT
        raise ValueError(json.dumps(message, ensure_ascii=False)) from None
    finally:
        await api.close()
    return [types.TextContent(type="text",
                              text=json.dumps(result, ensure_ascii=False, indent=1))]


@server.list_prompts()
async def list_prompts():
    return [
        types.Prompt(
            name=name, title=spec["title"], description=spec["description"],
            arguments=[types.PromptArgument(
                name=arg, description=text,
                required=arg not in OPTIONAL_ARGS.get(name, ()))
                for arg, text in spec["arguments"].items()])
        for name, spec in prompts.PROMPTS.items()
    ]


@server.get_prompt()
async def get_prompt(name, arguments):
    spec = prompts.PROMPTS.get(name)
    if spec is None:
        raise ValueError(f"unknown prompt: {name}")
    given = {k: str(v) for k, v in (arguments or {}).items() if k in spec["arguments"]}
    missing = [a for a in spec["arguments"]
               if a not in OPTIONAL_ARGS.get(name, ()) and not given.get(a, "").strip()]
    if missing:
        raise ValueError(f"{name}: missing argument(s) {', '.join(missing)}")
    text = prompts.RENDER[name](**given)
    return types.GetPromptResult(
        description=spec["description"],
        messages=[types.PromptMessage(
            role="user", content=types.TextContent(type="text", text=text))])


@server.list_resources()
async def list_resources():
    return [
        types.Resource(uri=prompts.RESOURCES[key]["uri"], name=key,
                       title=prompts.RESOURCES[key]["title"],
                       description=description, mimeType="application/json")
        for key, description in LOCAL_RESOURCES.items()
    ]


@server.list_resource_templates()
async def list_resource_templates():
    return [types.ResourceTemplate(
        uriTemplate=COMPANY["uri"], name="company", title=COMPANY["title"],
        description=COMPANY_DESCRIPTION, mimeType="application/json")]


@server.read_resource()
async def read_resource(uri):
    uri = str(uri).rstrip("/")
    key = RESOURCE_BY_URI.get(uri)
    slug = uri[len(COMPANY_PREFIX):] if uri.startswith(COMPANY_PREFIX) else None
    if key is None and not (slug and prompts.SLUG.match(slug)):
        raise ValueError(f"unknown resource: {uri}")
    api = Api()
    try:
        result = await (READERS[key](api) if key else read_company(api, slug))
    except ApiError as err:
        detail = err.body.get("detail") if isinstance(err.body, dict) else err.body
        result = {"error": f"BORME API answered HTTP {err.status}", "detail": detail}
        if err.status == 401 and not api.has_key:
            result["hint"] = NO_KEY_HINT
    finally:
        await api.close()
    return [ReadResourceContents(content=json.dumps(result, ensure_ascii=False, indent=1),
                                 mime_type="application/json")]


async def main():
    async with mcp.server.stdio.stdio_server() as (read, write):
        await server.run(read, write, InitializationOptions(
            server_name="borme-mcp",
            server_version=VERSION,
            capabilities=server.get_capabilities(
                notification_options=NotificationOptions(),
                experimental_capabilities={}),
            instructions=("Spanish company registry (BORME) data through the "
                          "BORME API REST endpoints. Set BORME_API_KEY for your "
                          "plan; the hosted server at https://mcp.bormeapi.com/mcp "
                          "is the recommended way to connect."),
        ))


if __name__ == "__main__":
    if set(prompts.RENDER) != set(prompts.PROMPTS) or set(READERS) != set(LOCAL_RESOURCES):
        raise SystemExit("prompts.py and server.py disagree")
    if set(HANDLERS) != set(TOOLS):
        raise SystemExit(f"tools.json and server.py disagree: "
                         f"{sorted(set(HANDLERS) ^ set(TOOLS))}")
    asyncio.run(main())
