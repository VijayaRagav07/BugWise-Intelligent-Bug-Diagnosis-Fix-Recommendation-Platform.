from typing import Any, List, Optional
from pydantic import BaseModel, Field


class TriageOutput(BaseModel):
    severity: str = "Medium"
    priority: str = "P3"
    affected_component: str = "General"
    agrees_with_user_component: bool = True
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    reasoning: str = ""


class FailurePoint(BaseModel):
    file_name: Optional[str] = None
    class_name: Optional[str] = None
    method_name: Optional[str] = None
    line_number: Optional[int] = None


class LogAnalysisOutput(BaseModel):
    has_stack_trace: bool = False
    exception_type: Optional[str] = None
    error_message: Optional[str] = None
    failure_point: Optional[FailurePoint] = None
    affected_code_path: List[str] = Field(default_factory=list)
    runtime_clues: List[str] = Field(default_factory=list)
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)


class RootCauseOutput(BaseModel):
    probable_root_cause: str
    fault_category: str = "Unknown"
    primary_location: Optional[str] = None
    supporting_evidence: List[str] = Field(default_factory=list)
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)


class FixRecommendationOutput(BaseModel):
    summary: str
    recommended_steps: List[str] = Field(default_factory=list)
    code_suggestion: Optional[str] = None
    verification_steps: List[str] = Field(default_factory=list)
    grounded_in_bug_ids: List[str] = Field(default_factory=list)
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)


class BugContext(BaseModel):
    bug_id: str
    title: str
    user_component: str = "General"
    environment: str = "Unknown"
    description: str = ""
    has_logs: bool = False
    triage: Optional[TriageOutput] = None
    log_analysis: Optional[LogAnalysisOutput] = None
    root_cause: Optional[RootCauseOutput] = None
    fix_recommendation: Optional[FixRecommendationOutput] = None
    orchestration_status: str = "COMPLETE"
    m3_status: Optional[str] = None
    errors: List[str] = Field(default_factory=list)
    raw_extra: Optional[Any] = None