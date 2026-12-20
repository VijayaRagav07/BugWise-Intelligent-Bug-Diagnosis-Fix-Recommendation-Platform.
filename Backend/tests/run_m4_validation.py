import json
import statistics
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE_URL = "http://127.0.0.1:8000/api/bugs"

DEMO_BUGS = [
    {
        "title": "OutOfMemoryError during large workspace indexing",
        "component": "Core / Resources",
        "environment": "Windows 11 | JDK 21",
        "description": "Indexing a multi-module project exhausts heap memory during resource snapshot creation.",
        "stack_trace": "java.lang.OutOfMemoryError: Java heap space\n\tat org.eclipse.core.internal.resources.Workspace.save(Workspace.java:2410)",
        "log_name": "indexer.log",
        "log_content": "2026-12-20 INFO index start\n2026-12-20 ERROR GC overhead limit exceeded\n",
    },
    {
        "title": "ConcurrentModificationException in editor reconcile listener",
        "component": "UI / Workbench",
        "environment": "Windows 11 | JDK 21",
        "description": "Closing a dirty editor while background syntax highlighting is active crashes the UI thread.",
        "stack_trace": "java.util.ConcurrentModificationException\n\tat java.base/java.util.ArrayList$Itr.checkForComodification(ArrayList.java:1095)",
    },
    {
        "title": "Partial crash in build pipeline",
        "component": "JDT / Core",
        "environment": "Unknown",
        "description": "Build occasionally stops without a clear message.",
        "stack_trace": "",
    },
    {
        "title": "NullPointerException in ASTParser during incremental build",
        "component": "JDT / Core",
        "environment": "Windows 11 | JDK 21",
        "description": "Near-duplicate incremental build failure when reconciling annotated inner classes.",
        "stack_trace": "java.lang.NullPointerException\n\tat org.eclipse.jdt.core.dom.ASTParser.createAST(ASTParser.java:1042)",
    },
    {
        "title": "JSONDecodeError parsing corrupted launch configuration",
        "component": "Debug / Core",
        "environment": "Windows 11 | JDK 21",
        "description": "Launching a run configuration after power loss fails with malformed JSON metadata.",
        "stack_trace": "json.decoder.JSONDecodeError: Expecting value: line 1 column 1 (char 0)",
    },
]


def post_multipart(bug: dict) -> dict:
    boundary = "----BugWiseBoundary7MA4YWxkTrZu0gW"
    parts = []

    def add_field(name: str, value: str) -> None:
        parts.append(
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n".encode("utf-8")
        )

    for k in ("title", "component", "environment", "description", "stack_trace"):
        add_field(k, bug.get(k, ""))

    if bug.get("log_content"):
        filename = bug.get("log_name", "diag.log")
        parts.append(
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"files\"; filename=\"{filename}\"\r\nContent-Type: text/plain\r\n\r\n".encode("utf-8")
            + bug["log_content"].encode("utf-8")
            + b"\r\n"
        )

    parts.append(f"--{boundary}--\r\n".encode("utf-8"))
    body = b"".join(parts)
    req = urllib.request.Request(
        f"{BASE_URL}/submit",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read().decode("utf-8"))

def post_json(url: str, payload: dict, retries: int = 2) -> dict:
    last_err: Exception | None = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json", "Connection": "close"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=180) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except (ConnectionResetError, urllib.error.URLError) as exc:
            last_err = exc
            time.sleep(2 * (attempt + 1))
    if last_err is not None:
        raise last_err
    raise RuntimeError(f"POST {url} failed after {retries + 1} attempts")


def main() -> None:
    report = []
    latencies = []

    for bug in DEMO_BUGS:
        t0 = time.perf_counter()
        submitted = post_multipart(bug)
        bug_id = submitted["bug_id"]
        diag = post_json(f"{BASE_URL}/{bug_id}/diagnose", {})
        elapsed = round(time.perf_counter() - t0, 2)
        latencies.append(elapsed)

        schema_ok = bool(
            (submitted.get("bug_context") or {}).get("triage")
            and diag.get("root_cause")
            and diag.get("fix_recommendation")
        )
        report.append(
            {
                "bug_id": bug_id,
                "component": bug["component"],
                "m3_status": diag.get("m3_status"),
                "schema_ok": schema_ok,
                "elapsed_sec": elapsed,
            }
        )
        print(f"{bug_id} | {diag.get('m3_status')} | {elapsed}s | schema_ok={schema_ok}")

    analytics = json.loads(
        urllib.request.urlopen(f"{BASE_URL}/analytics", timeout=30).read().decode("utf-8")
    )
    out_path = Path(__file__).resolve().parent / "m4_validation_report.json"
    out_path.write_text(
        json.dumps(
            {
                "p50_sec": statistics.median(latencies) if latencies else 0,
                "p95_sec": max(latencies) if latencies else 0,
                "results": report,
                "analytics_total_bugs": analytics.get("total_bugs"),
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"Saved validation report to {out_path}")


if __name__ == "__main__":
    try:
        main()
    except urllib.error.HTTPError as exc:
        print(f"HTTP {exc.code}: {exc.read().decode('utf-8', errors='replace')}")