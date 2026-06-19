#!/usr/bin/env python3
"""Black-box acceptance runner for a quantitative trading system.

The runner intentionally uses only Python's standard library so it can run in
restricted UAT environments. Test cases are JSON files; adapt endpoints and
JSON paths to the target system.
"""

from __future__ import annotations

import argparse
import copy
import datetime as dt
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any


MISSING = object()
PLACEHOLDER_RE = re.compile(r"\{\{([A-Za-z0-9_.-]+)\}\}")


@dataclass
class CaseResult:
    case_id: str
    name: str
    severity: str
    status: str
    elapsed_ms: int = 0
    http_status: int | None = None
    message: str = ""


class UatError(Exception):
    pass


class HttpClient:
    def __init__(self, base_url: str, timeout_sec: float, headers: dict[str, str]):
        self.base_url = base_url.rstrip("/")
        self.timeout_sec = timeout_sec
        self.headers = headers

    def request(
        self,
        method: str,
        endpoint: str,
        body: Any | None = None,
    ) -> tuple[int, Any, str]:
        url = self.base_url + endpoint
        data = None
        headers = dict(self.headers)

        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers.setdefault("Content-Type", "application/json")

        request = urllib.request.Request(
            url=url,
            data=data,
            headers=headers,
            method=method.upper(),
        )

        try:
            with urllib.request.urlopen(request, timeout=self.timeout_sec) as response:
                raw = response.read().decode("utf-8", errors="replace")
                return response.status, parse_json_or_text(raw), raw
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="replace")
            return exc.code, parse_json_or_text(raw), raw
        except urllib.error.URLError as exc:
            raise UatError(f"request failed: {exc}") from exc
        except TimeoutError as exc:
            raise UatError(f"request timed out after {self.timeout_sec}s") from exc


def parse_json_or_text(raw: str) -> Any:
    if not raw:
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return raw


def load_json(path: str) -> dict[str, Any]:
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def merge_context(config: dict[str, Any]) -> dict[str, Any]:
    context: dict[str, Any] = {}
    context.update(config.get("variables", {}))
    if "expected_environment" in config:
        context["expected_environment"] = config["expected_environment"]
    context["now_iso"] = dt.datetime.now(dt.timezone.utc).isoformat()
    return context


def build_headers(config: dict[str, Any]) -> dict[str, str]:
    headers = dict(config.get("headers", {}))
    token_env = config.get("auth_token_env")
    if token_env:
        token = os.environ.get(token_env)
        if token:
            headers.setdefault("Authorization", f"Bearer {token}")
    return headers


def substitute(value: Any, context: dict[str, Any]) -> Any:
    if isinstance(value, str):
        full_match = PLACEHOLDER_RE.fullmatch(value)
        if full_match:
            key = full_match.group(1)
            return context.get(key, value)

        def replace(match: re.Match[str]) -> str:
            key = match.group(1)
            return str(context.get(key, match.group(0)))

        return PLACEHOLDER_RE.sub(replace, value)

    if isinstance(value, list):
        return [substitute(item, context) for item in value]

    if isinstance(value, dict):
        return {key: substitute(item, context) for key, item in value.items()}

    return value


def get_path(payload: Any, path: str) -> Any:
    current = payload
    if path == "":
        return current

    for part in path.split("."):
        if isinstance(current, dict):
            current = current.get(part, MISSING)
        elif isinstance(current, list):
            try:
                current = current[int(part)]
            except (ValueError, IndexError):
                return MISSING
        else:
            return MISSING

        if current is MISSING:
            return MISSING

    return current


def as_number(value: Any) -> float:
    if isinstance(value, bool):
        raise AssertionError("boolean is not a numeric value")
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise AssertionError(f"{value!r} is not numeric") from exc


def parse_timestamp(value: Any) -> dt.datetime:
    if isinstance(value, (int, float)):
        # Treat very large values as milliseconds.
        if value > 10_000_000_000:
            value = value / 1000
        return dt.datetime.fromtimestamp(value, tz=dt.timezone.utc)

    if not isinstance(value, str):
        raise AssertionError(f"{value!r} is not a timestamp")

    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"

    try:
        parsed = dt.datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise AssertionError(f"{value!r} is not an ISO timestamp") from exc

    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(dt.timezone.utc)


def flatten_text(value: Any) -> str:
    if value is MISSING:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return " ".join(flatten_text(item) for item in value)
    if isinstance(value, dict):
        return " ".join(f"{key} {flatten_text(item)}" for key, item in value.items())
    return str(value)


def assert_one(assertion: dict[str, Any], response: Any) -> None:
    path = assertion.get("path", "")
    op = assertion["op"]
    actual = get_path(response, path)

    if op == "exists":
        if actual is MISSING or actual is None:
            raise AssertionError(f"{path} does not exist")
        return

    if op == "missing":
        if actual is not MISSING and actual is not None:
            raise AssertionError(f"{path} exists: {actual!r}")
        return

    if actual is MISSING:
        raise AssertionError(f"{path} does not exist")

    expected = assertion.get("value")

    if op == "eq":
        if actual != expected:
            raise AssertionError(f"{path} expected {expected!r}, got {actual!r}")
    elif op == "ne":
        if actual == expected:
            raise AssertionError(f"{path} unexpectedly equals {expected!r}")
    elif op == "in":
        values = assertion["values"]
        if actual not in values:
            raise AssertionError(f"{path} expected one of {values!r}, got {actual!r}")
    elif op == "not_in":
        values = assertion["values"]
        if actual in values:
            raise AssertionError(f"{path} unexpectedly in {values!r}")
    elif op == "gt":
        if not as_number(actual) > as_number(expected):
            raise AssertionError(f"{path} expected > {expected!r}, got {actual!r}")
    elif op == "ge":
        if not as_number(actual) >= as_number(expected):
            raise AssertionError(f"{path} expected >= {expected!r}, got {actual!r}")
    elif op == "lt":
        if not as_number(actual) < as_number(expected):
            raise AssertionError(f"{path} expected < {expected!r}, got {actual!r}")
    elif op == "le":
        if not as_number(actual) <= as_number(expected):
            raise AssertionError(f"{path} expected <= {expected!r}, got {actual!r}")
    elif op == "contains":
        text = flatten_text(actual)
        if str(expected) not in text:
            raise AssertionError(f"{path} does not contain {expected!r}: {text!r}")
    elif op == "contains_any":
        text = flatten_text(actual)
        values = [str(item) for item in assertion["values"]]
        if not any(item in text for item in values):
            raise AssertionError(f"{path} does not contain any of {values!r}: {text!r}")
    elif op == "truthy":
        if not actual:
            raise AssertionError(f"{path} is not truthy: {actual!r}")
    elif op == "falsy":
        if actual:
            raise AssertionError(f"{path} is not falsy: {actual!r}")
    elif op == "max_age_seconds":
        timestamp = parse_timestamp(actual)
        age = dt.datetime.now(dt.timezone.utc) - timestamp
        max_age = as_number(expected)
        if age.total_seconds() > max_age:
            raise AssertionError(
                f"{path} age {age.total_seconds():.3f}s exceeds {max_age}s"
            )
    else:
        raise AssertionError(f"unsupported assertion op: {op}")


def run_case(
    case: dict[str, Any],
    client: HttpClient,
    context: dict[str, Any],
    allow_probe: bool,
    verbose: bool,
) -> CaseResult:
    case_id = case["id"]
    name = case.get("name", "")
    severity = case.get("severity", "major")

    if case.get("risk_level") == "live_probe" and not allow_probe:
        return CaseResult(case_id, name, severity, "skipped", message="live_probe skipped")

    rendered = substitute(copy.deepcopy(case), context)
    method = rendered.get("method", "GET")
    endpoint = rendered["endpoint"]
    body = rendered.get("body")
    expected_status = int(rendered.get("expected_status", 200))

    start = time.perf_counter()
    try:
        status, response, raw = client.request(method, endpoint, body)
        elapsed_ms = int((time.perf_counter() - start) * 1000)

        if verbose:
            print(f"\n{case_id} raw response:")
            print(raw)

        if status != expected_status:
            return CaseResult(
                case_id,
                name,
                severity,
                "failed",
                elapsed_ms=elapsed_ms,
                http_status=status,
                message=f"expected HTTP {expected_status}, got {status}",
            )

        for assertion in rendered.get("assertions", []):
            assert_one(assertion, response)

        for capture in rendered.get("captures", []):
            captured = get_path(response, capture["path"])
            if captured is MISSING or captured is None:
                raise AssertionError(
                    f"capture {capture['name']} missing at {capture['path']}"
                )
            context[capture["name"]] = captured

        return CaseResult(
            case_id,
            name,
            severity,
            "passed",
            elapsed_ms=elapsed_ms,
            http_status=status,
        )
    except (AssertionError, UatError) as exc:
        elapsed_ms = int((time.perf_counter() - start) * 1000)
        return CaseResult(
            case_id,
            name,
            severity,
            "failed",
            elapsed_ms=elapsed_ms,
            message=str(exc),
        )


def print_result(result: CaseResult) -> None:
    status_label = {
        "passed": "PASS",
        "failed": "FAIL",
        "skipped": "SKIP",
    }.get(result.status, result.status.upper())

    parts = [
        status_label.ljust(4),
        result.case_id.ljust(6),
        result.severity.ljust(8),
        f"{result.elapsed_ms}ms".rjust(8),
        result.name,
    ]
    if result.message:
        parts.append(f"- {result.message}")
    print("  ".join(parts))


def summarize(results: list[CaseResult]) -> int:
    counts = {"passed": 0, "failed": 0, "skipped": 0}
    for result in results:
        counts[result.status] = counts.get(result.status, 0) + 1

    failed_blockers = [
        result
        for result in results
        if result.status == "failed" and result.severity == "blocker"
    ]
    failed_major = [
        result
        for result in results
        if result.status == "failed" and result.severity == "major"
    ]

    print("\nSummary")
    print(f"  passed : {counts.get('passed', 0)}")
    print(f"  failed : {counts.get('failed', 0)}")
    print(f"  skipped: {counts.get('skipped', 0)}")

    if failed_blockers:
        print("\nAcceptance verdict: FAIL")
        print("Reason: one or more blocker cases failed.")
        return 2

    if failed_major:
        print("\nAcceptance verdict: CONDITIONAL PASS")
        print("Reason: blockers passed, but major cases need remediation.")
        return 1

    print("\nAcceptance verdict: PASS")
    return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run black-box UAT checks for a quantitative trading system."
    )
    parser.add_argument(
        "--config",
        default="docs/quant_trading_acceptance/uat_config.example.json",
        help="Path to UAT config JSON.",
    )
    parser.add_argument(
        "--cases",
        default="docs/quant_trading_acceptance/test_cases.example.json",
        help="Path to test cases JSON.",
    )
    parser.add_argument(
        "--case",
        action="append",
        dest="case_ids",
        help="Run only the specified case ID. Can be repeated.",
    )
    parser.add_argument(
        "--base-url",
        help="Override config base_url.",
    )
    parser.add_argument(
        "--allow-probe",
        action="store_true",
        help="Allow cases marked risk_level=live_probe to run.",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Print raw responses.",
    )
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    args = parse_args(argv)
    config = load_json(args.config)
    cases_doc = load_json(args.cases)
    if args.base_url:
        config["base_url"] = args.base_url

    context = merge_context(config)
    headers = build_headers(config)
    client = HttpClient(
        base_url=config["base_url"],
        timeout_sec=float(config.get("timeout_sec", 5)),
        headers=headers,
    )

    selected_ids = set(args.case_ids or [])
    cases = cases_doc.get("cases", [])
    if selected_ids:
        cases = [case for case in cases if case.get("id") in selected_ids]

    if not cases:
        print("No test cases selected.", file=sys.stderr)
        return 2

    print(f"Base URL: {config['base_url']}")
    print(f"Cases   : {len(cases)}")
    print(f"Probe   : {'enabled' if args.allow_probe else 'disabled'}")
    print("")

    results: list[CaseResult] = []
    for case in cases:
        result = run_case(case, client, context, args.allow_probe, args.verbose)
        results.append(result)
        print_result(result)

    return summarize(results)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
