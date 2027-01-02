"""Checks the REST requests each tool handler of server.py makes.

Every handler runs against an httpx.MockTransport that records the request
and answers from a small table, so no key and no network are needed. The
checks cover the path, the query parameters and how lists are sent: some
REST parameters take several values separated by commas, others repeat.

Run from the repository root with the dependencies installed:
    python tests/test_handlers.py
"""
import asyncio
import json
import os
import sys
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import server  # noqa: E402

CALLS = []


def answer(request):
    # The path as sent, still percent-encoded.
    path = urlsplit(str(request.url)).path
    CALLS.append((path, parse_qsl(urlsplit(str(request.url)).query, keep_blank_values=True)))
    if path.startswith("/v1/companies/ACME%20SA"):
        return httpx.Response(404, json={"detail": "not found"})
    if path == "/v1/companies":
        return httpx.Response(200, json={"companies": [{"company_slug": "acme-sociedad-anonima"}]})
    if path == "/v1/events":
        act = dict(CALLS[-1][1]).get("act_type", "")
        events = {
            "MERGER_BY_ABSORPTION": [{"event_id": "e1", "date": "2026-11-02"},
                                     {"event_id": "e3", "date": "2026-11-20"}],
            "SEGREGATION": [{"event_id": "e2", "date": "2026-11-10"},
                            {"event_id": "e3", "date": "2026-11-20"}],
        }.get(act, [])
        return httpx.Response(200, json={"count": len(events), "events": events,
                                         "next_cursor": "c1", "has_more": False,
                                         "plan_window": {"lookback_days": 30}})
    return httpx.Response(200, json={"path": path})


def run(name, args):
    CALLS.clear()
    server.Api.transport = httpx.MockTransport(answer)
    api = server.Api()

    async def go():
        try:
            return await server.HANDLERS[name](api, args)
        finally:
            await api.close()
    return asyncio.run(go())


def only_call():
    assert len(CALLS) == 1, CALLS
    return CALLS[0]


def check(name, args, path, query):
    result = run(name, args)
    got = only_call()
    assert got == (path, query), f"{name}: {got} != {(path, query)}"
    return result


def check_client():
    """The address, the key and the redirects the HTTP client accepts."""
    for url in ("https://api.bormeapi.com", "http://localhost:8000", "http://127.0.0.1:8000",
                "http://[::1]:8000"):
        assert server.check_base(url) == url, url
    for url in ("http://api.bormeapi.com", "ftp://localhost", "api.bormeapi.com", "https://", ""):
        try:
            server.check_base(url)
        except ValueError:
            continue
        raise AssertionError(f"address accepted: {url!r}")

    locations = {}
    seen = []

    def redirecting(request):
        seen.append((str(request.url), request.headers.get("x-api-key")))
        location = locations.get(request.url.path)
        if location:
            return httpx.Response(308, headers={"Location": location})
        return httpx.Response(200, json={"ok": True})

    def get(path, params=None):
        seen.clear()
        server.Api.transport = httpx.MockTransport(redirecting)
        os.environ["BORME_API_KEY"] = "test-key\n"
        api = server.Api()

        async def go():
            try:
                return await api.get(path, params)
            finally:
                await api.close()
        try:
            return asyncio.run(go())
        except server.ApiError as err:
            return err
        finally:
            del os.environ["BORME_API_KEY"]

    base = server.API_BASE
    locations.update({"/v1/old": "/v1/new?limit=5", "/v1/abs": f"{base}/v1/new",
                      "/v1/loop": "/v1/loop", "/v1/host": "https://example.com/v1/new",
                      "/v1/port": f"{base}:8443/v1/new",
                      "/v1/scheme": base.replace("https:", "http:") + "/v1/new"})
    assert get("/v1/old", {"limit": 5}) == {"ok": True}
    assert seen == [(f"{base}/v1/old?limit=5", "test-key"), (f"{base}/v1/new?limit=5", "test-key")], seen
    assert get("/v1/abs") == {"ok": True}
    err = get("/v1/loop")
    assert err.status == 308 and len(seen) == 1 + server.MAX_REDIRECTS, seen
    for path in ("/v1/host", "/v1/port", "/v1/scheme"):
        err = get(path)
        assert isinstance(err, server.ApiError) and err.status == 308, (path, err)
        assert [u for u, _ in seen] == [base + path], seen

    for key in ("two\nlines", "caf\u00e9"):
        try:
            server.check_key(key)
        except ValueError as err:
            assert key not in str(err), err
        else:
            raise AssertionError("key accepted")


def main():
    check_client()
    assert set(server.HANDLERS) == set(server.TOOLS), sorted(set(server.HANDLERS) ^ set(server.TOOLS))
    assert len(server.TOOLS) == 19, len(server.TOOLS)

    # The five tools added with the hosted server's 18-tool list.
    check("vat_check", {"vat_number": " ESB12345678 "}, "/v1/vat/ESB12345678", [])
    check("vat_check", {"vat_number": "FR 12/3"}, "/v1/vat/FR%2012%2F3", [])
    check("company_grants", {"company": "acme-sl", "instrument": ["subsidy", "loan"],
                             "date_from": "2024-01-01"},
          "/v1/companies/acme-sl/grants",
          [("instrument", "subsidy"), ("instrument", "loan"), ("date_from", "2024-01-01"),
           ("limit", "50"), ("offset", "0")])
    check("company_contracts", {"company": "acme-sl", "source": "placsp,ted",
                                "min_amount": 1000.5, "limit": 10},
          "/v1/companies/acme-sl/contracts",
          [("source", "placsp,ted"), ("min_amount", "1000.5"), ("limit", "10"),
           ("offset", "0")])
    check("company_group", {"company": "acme-sl"}, "/v1/companies/acme-sl/group",
          [("include_directors", "false")])
    check("company_group", {"company": "acme-sl", "include_directors": True},
          "/v1/companies/acme-sl/group", [("include_directors", "true")])
    check("group_history", {"company": "acme-sl",
                            "act_types": ["MERGER_BY_ABSORPTION", "SEGREGATION"],
                            "offset": 50},
          "/v1/companies/acme-sl/group/events",
          [("act_type", "MERGER_BY_ABSORPTION,SEGREGATION"), ("limit", "50"),
           ("offset", "50")])

    check("account_status", {}, "/v1/account", [])

    # A name instead of a slug: the slug request misses, the name search
    # finds one company, and the request is repeated on its slug.
    run("company_contracts", {"company": "ACME SA", "date_to": "2026-11-30"})
    assert [c[0] for c in CALLS] == ["/v1/companies/ACME%20SA/contracts", "/v1/companies",
                                     "/v1/companies/acme-sociedad-anonima/contracts"], CALLS
    assert CALLS[2][1] == [("date_to", "2026-11-30"), ("limit", "50"), ("offset", "0")], CALLS

    # New parameters passed through to the existing tools.
    check("search_events", {"provinces": ["BIZKAIA", "GIPUZKOA"],
                            "act_types": ["INCORPORATION"], "holder_kind": "investment_vehicle",
                            "cnae": "6201", "cnae_version": "2009", "include_inferred": True,
                            "division": "62", "cnae_version_basis": ["stated", "date"],
                            "cursor": "abc", "order": "asc", "limit": 20},
          "/v1/events",
          [("province", "BIZKAIA,GIPUZKOA"), ("holder_kind", "investment_vehicle"),
           ("cnae", "6201"), ("cnae_version", "2009"), ("include_inferred", "true"),
           ("division", "62"), ("cnae_version_basis", "stated,date"), ("cursor", "abc"),
           ("order", "asc"), ("limit", "20"), ("act_type", "INCORPORATION")])
    check("search_events", {}, "/v1/events", [("limit", "50")])
    check("act_stats", {"sectors": ["62", "*"], "include_inferred": False},
          "/v1/stats/acts",
          [("by_province", "false"), ("grain", "month"), ("limit", "1000"),
           ("sectors", "62,*"), ("include_inferred", "false")])
    check("company_history", {"company": "acme-sl", "include_inferred": True},
          "/v1/companies/acme-sl/events",
          [("limit", "100"), ("offset", "0"), ("order", "desc"), ("include_inferred", "true")])
    check("company_snapshot", {"company": "acme-sl", "include_inferred": True},
          "/v1/companies/acme-sl", [("include_inferred", "true")])
    check("company_snapshot", {"company": "acme-sl"}, "/v1/companies/acme-sl", [])

    # Several act types: /v1/events takes one per request, so the handler
    # asks once per act type and merges newest first without duplicates.
    out = run("search_events", {"act_types": ["MERGER_BY_ABSORPTION", "SEGREGATION"],
                                "limit": 2})
    assert [dict(q)["act_type"] for _, q in CALLS] == ["MERGER_BY_ABSORPTION", "SEGREGATION"]
    assert [e["event_id"] for e in out["events"]] == ["e3", "e2"], out
    assert out["count"] == 2 and out["has_more"] is True and out["next_cursor"] is None, out
    assert out["plan_window"] == {"lookback_days": 30} and "note" in out, out
    out = run("search_events", {"act_types": ["MERGER_BY_ABSORPTION", "SEGREGATION"],
                                "order": "asc"})
    assert [e["event_id"] for e in out["events"]] == ["e1", "e2", "e3"], out
    assert out["has_more"] is False and "note" not in out, out
    try:
        run("search_events", {"act_types": ["MERGER_BY_ABSORPTION", "SEGREGATION"],
                              "cursor": "abc"})
    except ValueError as err:
        assert "single act type" in str(err), err
    else:
        raise AssertionError("cursor with several act types was not refused")
    assert CALLS == [], CALLS

    # daily_digest asks for both insolvency act types, one request each.
    run("daily_digest", {"date": "2026-11-30"})
    acts = [dict(q).get("act_type") for p, q in CALLS if p == "/v1/events"]
    assert acts == ["INSOLVENCY_DECLARATION", "INSOLVENCY_STATUS"], CALLS

    print(f"handlers: {len(server.HANDLERS)} tools, REST paths and parameters as expected")
    print(json.dumps({"requests_checked": True}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
