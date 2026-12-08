"""Measure guest AI search against the running Alpha gateway with a labelled query set.

Usage: .venv/Scripts/python.exe scripts/test/live_search_probe.py --label after --reset-rate-limit
Writes a JSON report to artifacts/search-live/<label>.json. The query set references
listings by title so it can be re-run on the same catalog before and after a change.
"""

import argparse
import http.client
import json
import secrets
import statistics
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class Client:
    def __init__(self, host="127.0.0.1", port=8080):
        # Connect over IPv4 directly: on Windows, "localhost" tries ::1 first and adds ~2 s.
        self.host, self.port = host, port
        self.csrf = secrets.token_urlsafe(32)[:43].ljust(43, "x")
        self.cookies = {"__Host-kapo_csrf": self.csrf}

    def post(self, path, body, headers=None):
        conn = http.client.HTTPConnection(self.host, self.port, timeout=180)
        cookie = "; ".join(f"{k}={v}" for k, v in self.cookies.items())
        conn.request(
            "POST",
            path,
            json.dumps(body),
            {
                "Content-Type": "application/json",
                "Origin": f"http://localhost:{self.port}",
                "X-CSRF-Token": self.csrf,
                "Cookie": cookie,
                **(headers or {}),
            },
        )
        response = conn.getresponse()
        for header, value in response.getheaders():
            if header.lower() == "set-cookie":
                name, _, rest = value.partition("=")
                self.cookies[name] = rest.split(";", 1)[0]
        data = response.read()
        conn.close()
        try:
            return response.status, json.loads(data or b"{}")
        except ValueError:
            return response.status, {"raw": data[:200].decode(errors="replace")}


def reset_rate_limit():
    """Local measurement only: clear this hour's guest network counters in AI Search."""
    subprocess.run(
        [
            "docker",
            "exec",
            "kapo-local-postgres-1",
            "psql",
            "-q",
            "-U",
            "kapo_admin",
            "-d",
            "ai_search_db",
            "-c",
            "delete from kapo_networkattempts where window_start >= date_trunc('hour', now())",
        ],
        check=True,
        capture_output=True,
    )


def run_conversation(turns, locale, reset=False):
    if reset:
        reset_rate_limit()
    client = Client()
    status, session = client.post("/api/v1/search/sessions", {"locale": locale})
    if status != 201:
        return [{"status": status, "error": session}]
    version = session["version"]
    out = []
    for message in turns:
        started = time.perf_counter()
        status, body = client.post(
            f"/api/v1/search/sessions/{session['session_id']}/turns",
            {"message": message},
            {"If-Match": f'"{version}"'},
        )
        elapsed = time.perf_counter() - started
        version = body.get("version", version)
        out.append({"message": message, "status": status, "seconds": elapsed, "body": body})
    return out


def judge(case, turn):
    body = turn["body"]
    titles = [row["title"] for row in body.get("exact_matches", [])]
    expected = case.get("expect", [])
    top = titles[:10]
    hits = sum(any(e.casefold() in t.casefold() for t in top) for e in expected)
    # "allow" lists acceptable extra results that do not count against precision.
    accepted = expected + case.get("allow", [])
    unexpected = [t for t in top if not any(e.casefold() in t.casefold() for e in accepted)]
    violations = []
    for row in body.get("exact_matches", []):
        price = row.get("price", {}).get("amount_cents")
        if (limit := case.get("max_cents")) is not None and price is not None and price > limit:
            violations.append(f"{row['title']} price {price} > {limit}")
        if (low := case.get("min_cents")) is not None and price is not None and price < low:
            violations.append(f"{row['title']} price {price} < {low}")
        if forbid := case.get("forbid"):
            if any(f.casefold() in row["title"].casefold() for f in forbid):
                violations.append(f"{row['title']} is excluded")
    ok_status = turn["status"] == 200
    if expected:
        recall = hits / len(expected)
        precision = (len(top) - len(unexpected)) / len(top) if top else 0.0
    else:
        recall = 1.0 if not top else 0.0
        precision = 1.0 if not top else 0.0
    return {
        "ok_status": ok_status,
        "recall": recall,
        "precision": precision,
        "titles": top,
        "unexpected": unexpected,
        "violations": violations,
        "clarification": body.get("clarification"),
        "criteria": body.get("criteria"),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", default=str(ROOT / "tests/fixtures/live_search_queries.json"))
    parser.add_argument("--label", default="run")
    parser.add_argument("--only", default="")
    parser.add_argument(
        "--reset-rate-limit", action="store_true", help="Clear local guest rate counters"
    )
    args = parser.parse_args()
    cases = json.loads(Path(args.cases).read_text(encoding="utf-8"))
    results = []
    for case in cases:
        if args.only and args.only not in case["id"]:
            continue
        turns = case.get("turns") or [case["query"]]
        convo = run_conversation(turns, case.get("locale", "sk"), args.reset_rate_limit)
        final = convo[-1]
        verdict = judge(case, final) if "body" in final else {"ok_status": False}
        results.append({"id": case["id"], "turns": convo, **verdict})
        print(
            f"{case['id']:<28} {final.get('status')} {final.get('seconds', 0):6.2f}s "
            f"R={verdict.get('recall', 0):.2f} P={verdict.get('precision', 0):.2f} "
            f"{verdict.get('titles')} {verdict.get('violations') or ''}"
            f"{' CLARIFY' if verdict.get('clarification') else ''}",
            flush=True,
        )
    latencies = sorted(t["seconds"] for r in results for t in r["turns"] if "seconds" in t)
    final_lat = sorted(r["turns"][-1].get("seconds", 0) for r in results)

    def pct(values, p):
        return values[min(len(values) - 1, int(round(p * (len(values) - 1))))] if values else 0

    summary = {
        "label": args.label,
        "queries": len(results),
        "turns": len(latencies),
        "errors": sum(not r.get("ok_status") for r in results),
        "clarifications": sum(bool(r.get("clarification")) for r in results),
        "mean_recall_at_10": statistics.mean(r.get("recall", 0) for r in results),
        "mean_precision_at_10": statistics.mean(r.get("precision", 0) for r in results),
        "fully_correct": sum(
            r.get("recall") == 1 and not r.get("unexpected") and not r.get("violations")
            for r in results
        ),
        "filter_violations": sum(len(r.get("violations", [])) for r in results),
        "p50_seconds": pct(latencies, 0.5),
        "p95_seconds": pct(latencies, 0.95),
        "max_seconds": latencies[-1] if latencies else 0,
        "final_turn_p50": pct(final_lat, 0.5),
    }
    print(json.dumps(summary, indent=2))
    out = ROOT / "artifacts" / "search-live" / f"{args.label}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps({"summary": summary, "results": results}, ensure_ascii=False, indent=1),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
