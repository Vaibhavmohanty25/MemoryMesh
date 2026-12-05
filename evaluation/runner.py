from __future__ import annotations

import argparse
import json
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from typing import TYPE_CHECKING
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from uuid import uuid4

if TYPE_CHECKING:
    from evaluation.scenarios import Fixtures


@dataclass(frozen=True)
class Case:
    id: str
    title: str
    check: Callable[[Fixtures], str]


@dataclass(frozen=True)
class Result:
    id: str
    title: str
    status: str
    detail: str
    elapsed_ms: int


class RequestFailed(Exception):
    """A scenario request returned an unexpected result."""


class Http:
    def __init__(self, base_url: str, timeout: float):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def request(self, method, path, *, body=None, params=None, expected=200, raw=False, media=()):
        target = self.base_url + path + (f"?{urlencode(params)}" if params else "")
        request = Request(
            target,
            data=json.dumps(body).encode("utf-8") if body is not None else None,
            headers={"Content-Type": "application/json"} if body is not None else {},
            method=method,
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                status, data = response.status, response.read()
                content_type = response.headers.get_content_type()
        except HTTPError as error:
            with error:
                status, data = error.code, error.read()
                content_type = error.headers.get_content_type()
        except (URLError, TimeoutError, OSError) as error:
            reason = error.reason if isinstance(error, URLError) else type(error).__name__
            raise RequestFailed(f"{method} {path} could not reach the API: {reason}") from error
        if status != expected:
            raise RequestFailed(f"{method} {path} returned HTTP {status}; expected {expected}")
        if media and content_type not in media:
            raise RequestFailed(
                f"{method} {path} returned {content_type}; expected {', '.join(media)}"
            )
        if raw:
            return data.decode("utf-8")
        try:
            return json.loads(data)
        except ValueError as error:
            raise RequestFailed(f"{method} {path} did not return JSON") from error


def execute(fixtures: Fixtures, cases: list[Case]) -> list[Result]:
    results = []
    for case in cases:
        started = perf_counter()
        try:
            detail = case.check(fixtures)
            status = "pass"
        except (AssertionError, RequestFailed) as error:
            detail, status = str(error), "fail"
        except (KeyError, TypeError, ValueError, IndexError) as error:
            detail, status = f"Unexpected response shape ({type(error).__name__}): {error}", "fail"
        results.append(
            Result(case.id, case.title, status, detail, round((perf_counter() - started) * 1000))
        )
    return results


def outcome_code(results: list[Result], *, blocked: bool = False) -> int:
    if blocked:
        return 2
    return int(any(result.status != "pass" for result in results))


def markdown(
    run_id: str, mode: str, results: list[Result], *, blocked: str | None = None, started: str = ""
) -> str:
    passed = sum(item.status == "pass" for item in results)
    lines = [
        "# MemoryMesh evaluation scorecard",
        "",
        f"Run `{run_id}` · retrieval `{mode}`",
        "",
        f"**{passed} passed · {len(results) - passed} failed**",
        "",
    ]
    if started:
        lines.extend([f"Started at `{started}` (UTC).", ""])
    if blocked:
        lines.extend([f"The suite could not start. {blocked}", ""])
    else:
        lines.extend(["| Scenario | Result | Observation |", "| --- | --- | --- |"])
        for item in results:
            title = item.title.replace("|", r"\|")
            detail = " ".join(item.detail.splitlines()).replace("|", r"\|")
            lines.append(f"| {title} | {item.status.upper()} | {detail} |")
    lines.extend(
        [
            "",
            "This scorecard checks fixed synthetic scenarios against the running API.",
            "It does not estimate open-ended semantic retrieval or extraction accuracy.",
            "",
        ]
    )
    return "\n".join(lines)


def write_report(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    from evaluation.scenarios import Fixtures, cases_for

    parser = argparse.ArgumentParser(description="Evaluate a running MemoryMesh Docker stack.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--mode", choices=("both", "semantic", "keyword"), default="both")
    parser.add_argument("--timeout", type=float, default=120, help="Seconds per scenario request")
    parser.add_argument("--json", type=Path, help="Write a machine-readable report")
    parser.add_argument("--markdown", type=Path, help="Write a readable scorecard")
    options = parser.parse_args(argv)
    address = urlsplit(options.base_url)
    if (
        address.scheme not in {"http", "https"}
        or not address.hostname
        or address.username
        or address.password
        or address.query
        or address.fragment
    ):
        parser.error(
            "--base-url must be an HTTP(S) URL without credentials, a query, or a fragment"
        )
    if not 0 < options.timeout <= 600:
        parser.error("--timeout must be between 0 and 600 seconds")
    if options.json and options.markdown and options.json.resolve() == options.markdown.resolve():
        parser.error("--json and --markdown must use different paths")

    run_id = uuid4().hex[:12]
    started = datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
    blocked = None
    try:
        ready = Http(options.base_url, min(options.timeout, 8)).request("GET", "/health/ready")
        if (
            not isinstance(ready, dict)
            or ready.get("status") != "ok"
            or ready.get("database") != "neo4j"
        ):
            raise RequestFailed("Readiness did not confirm a Neo4j connection")
    except RequestFailed as error:
        blocked = str(error)
    results = (
        []
        if blocked
        else execute(
            Fixtures(Http(options.base_url, options.timeout), run_id), cases_for(options.mode)
        )
    )
    code = outcome_code(results, blocked=blocked is not None)
    passed = sum(result.status == "pass" for result in results)
    if blocked:
        print(f"BLOCKED: {blocked}")
    for item in results:
        print(f"{item.status.upper():4}  {item.title} ({item.elapsed_ms} ms)")
        if item.status == "fail":
            print(f"      {item.detail}")
    print(f"Run {run_id}: {passed} passed, {len(results) - passed} failed")
    if options.json:
        report = {
            "run_id": run_id,
            "started_at": started,
            "mode": options.mode,
            "blocked": blocked,
            "exit_code": code,
            "passed": passed,
            "failed": len(results) - passed,
            "cases": [asdict(item) for item in results],
        }
        write_report(options.json, json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    if options.markdown:
        write_report(
            options.markdown,
            markdown(run_id, options.mode, results, blocked=blocked, started=started),
        )
    return code
