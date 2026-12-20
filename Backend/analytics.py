import re
from collections import Counter, defaultdict
from typing import Dict, List, Optional

from database import get_connection, safe_json_loads
from schemas import AnalyticsResponse, BucketCount, DefectCluster, TimeSeriesPoint


def _top_buckets(counter: Counter, limit: int = 10) -> List[BucketCount]:
    return [
        BucketCount(label=label, count=count)
        for label, count in counter.most_common(limit)
    ]


def build_defect_analytics(
    component: Optional[str] = None,
    severity: Optional[str] = None,
    priority: Optional[str] = None,
    exception_type: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
) -> AnalyticsResponse:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM bug_submissions ORDER BY created_at DESC"
        ).fetchall()

    severity_counts: Counter = Counter()
    priority_counts: Counter = Counter()
    component_counts: Counter = Counter()
    exception_counts: Counter = Counter()
    fault_counts: Counter = Counter()
    date_counts: Counter = Counter()
    cluster_map: Dict[str, List[Dict[str, str]]] = defaultdict(list)

    total_bugs = 0
    diagnosed_bugs = 0
    resolved_bugs = 0
    kb_approved_bugs = 0

    for row in rows:
        cols = set(row.keys())
        triage = safe_json_loads(row["triage_json"], {}) if "triage_json" in cols else {}
        log_analysis = (
            safe_json_loads(row["log_analysis_json"], {})
            if "log_analysis_json" in cols
            else {}
        )
        root_cause = (
            safe_json_loads(row["root_cause_json"], {})
            if "root_cause_json" in cols
            else {}
        )

        # Support both 'detected_exceptions' and 'detected_exceptions_json'
        if "detected_exceptions" in cols:
            exceptions = safe_json_loads(row["detected_exceptions"], [])
        elif "detected_exceptions_json" in cols:
            exceptions = safe_json_loads(row["detected_exceptions_json"], [])
        else:
            exceptions = []

        triage = triage or {}
        log_analysis = log_analysis or {}
        root_cause = root_cause or {}
        exceptions = exceptions if isinstance(exceptions, list) else []

        row_comp = (
            row["component"] or triage.get("affected_component") or "General"
        ).strip()
        row_sev = str(triage.get("severity") or "UNKNOWN").upper()
        row_prio = str(triage.get("priority") or "UNKNOWN").upper()
        row_exc_list = [str(e) for e in exceptions]
        if log_analysis.get("exception_type"):
            row_exc_list.append(str(log_analysis["exception_type"]))
        row_exc_list = list(dict.fromkeys(row_exc_list))
        created_at = str(row["created_at"] or "")
        day_key = created_at[:10] if len(created_at) >= 10 else "unknown"

        if component and component.lower() not in row_comp.lower():
            continue
        if severity and severity.upper() != row_sev:
            continue
        if priority and priority.upper() != row_prio:
            continue
        if exception_type and not any(
            exception_type.lower() in e.lower() for e in row_exc_list
        ):
            continue
        if date_from and day_key < date_from[:10]:
            continue
        if date_to and day_key > date_to[:10]:
            continue

        total_bugs += 1
        if ("root_cause_json" in cols and row["root_cause_json"]) or (
            "fix_recommendation_json" in cols and row["fix_recommendation_json"]
        ):
            diagnosed_bugs += 1
        if (row["status"] or "").upper() == "RESOLVED":
            resolved_bugs += 1
        if "kb_approved" in cols and int(row["kb_approved"] or 0) == 1:
            kb_approved_bugs += 1

        component_counts[row_comp] += 1
        severity_counts[row_sev] += 1
        priority_counts[row_prio] += 1
        date_counts[day_key] += 1

        for exc in row_exc_list:
            exception_counts[exc] += 1

        fault_cat = str(root_cause.get("fault_category") or "UNDIAGNOSED").strip()
        fault_counts[fault_cat] += 1

        tokens = [
            t.lower()
            for t in re.findall(r"[A-Za-z]{4,}", str(row["title"] or ""))
            if t.lower() not in {"when", "with", "from", "into", "during", "build", "error"}
        ]
        cluster_key = f"{row_comp} :: {'-'.join(sorted(set(tokens))[:2]) or 'general'}"
        cluster_map[cluster_key].append(
            {"bug_id": row["bug_id"], "title": row["title"]}
        )

    time_series = [
        TimeSeriesPoint(date=d, count=date_counts[d])
        for d in sorted(date_counts.keys())
        if d != "unknown"
    ]

    clusters = [
        DefectCluster(
            cluster_key=key,
            bug_ids=[item["bug_id"] for item in items],
            count=len(items),
            sample_title=items[0]["title"],
        )
        for key, items in sorted(
            cluster_map.items(), key=lambda kv: len(kv[1]), reverse=True
        )[:8]
    ]

    return AnalyticsResponse(
        total_bugs=total_bugs,
        diagnosed_bugs=diagnosed_bugs,
        resolved_bugs=resolved_bugs,
        kb_approved_bugs=kb_approved_bugs,
        by_severity=_top_buckets(severity_counts),
        by_priority=_top_buckets(priority_counts),
        by_component=_top_buckets(component_counts),
        by_exception=_top_buckets(exception_counts),
        by_fault_category=_top_buckets(fault_counts),
        time_series=time_series,
        clusters=clusters,
    )