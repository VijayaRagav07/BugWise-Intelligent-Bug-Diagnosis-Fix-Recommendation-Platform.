from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class SimilarBugHit(BaseModel):
    chunk_id: str
    original_bug_id: str
    chunk_type: str = "submission"
    content: str
    product: str = "BugWise"
    component: str = "General"
    resolution: str = "SUBMITTED"
    duplicate_of: Optional[str] = None
    similarity_score: float = 0.0


class BugSubmissionResponse(BaseModel):
    bug_id: str
    title: str
    description: str
    stack_trace: Optional[str] = None
    environment: Optional[str] = None
    component: str
    status: str
    detected_exceptions: List[str] = Field(default_factory=list)
    attachments: List[str] = Field(default_factory=list)
    created_at: str
    kb_approved: bool = False
    kb_indexed_at: Optional[str] = None
    confirmed_fix: Optional[str] = None
    resolution_notes: Optional[str] = None
    bug_context: Optional[Dict[str, Any]] = None


class ResolveBugRequest(BaseModel):
    confirmed_fix: str = Field(..., min_length=5)
    resolution_notes: str = Field(default="")


class ResolveBugResponse(BaseModel):
    bug_id: str
    status: str
    kb_approved: bool
    kb_indexed_at: str
    content_hash: str
    deduplicated: bool
    faiss_appended: bool = False


class BucketCount(BaseModel):
    label: str
    count: int


class TimeSeriesPoint(BaseModel):
    date: str
    count: int


class DefectCluster(BaseModel):
    cluster_key: str
    bug_ids: List[str]
    count: int
    sample_title: str


class AnalyticsResponse(BaseModel):
    total_bugs: int
    diagnosed_bugs: int
    resolved_bugs: int
    kb_approved_bugs: int
    by_severity: List[BucketCount]
    by_priority: List[BucketCount]
    by_component: List[BucketCount]
    by_exception: List[BucketCount]
    by_fault_category: List[BucketCount]
    time_series: List[TimeSeriesPoint]
    clusters: List[DefectCluster]