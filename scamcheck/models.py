"""Data shapes shared by the pipeline, the API and the LLM."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .config import MAX_COMPANY_CHARS, MAX_MESSAGE_CHARS

Verdict = Literal["low", "caution", "high"]


def verdict_for(score: int) -> Verdict:
    if score <= 30:
        return "low"
    if score <= 60:
        return "caution"
    return "high"


# --- API ---------------------------------------------------------------------


class AnalyzeRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    company: str = Field("", max_length=MAX_COMPANY_CHARS)
    email_content: str = Field("", max_length=MAX_MESSAGE_CHARS)

    @model_validator(mode="after")
    def require_input(self):
        if not self.company and not self.email_content:
            raise ValueError("Enter a company name or paste a message.")
        return self


class Source(BaseModel):
    id: int
    title: str
    url: str
    snippet: str = Field(exclude=True)


class Signal(BaseModel):
    """A warning sign found in the message by a fixed rule, not by the LLM."""

    title: str
    detail: str
    severity: Literal["medium", "high"]
    quote: str


class Finding(BaseModel):
    title: str
    detail: str
    quote: str = ""
    sources: list[int] = []


class Report(BaseModel):
    company: str
    scam_score: int
    verdict: Verdict
    summary: str
    next_steps: list[str]
    red_flags: list[Finding]
    good_signs: list[Finding]
    sources: list[Source]
    notes: list[str]


# --- LLM output --------------------------------------------------------------
# Every field is required because Groq's strict JSON schema mode demands it.


class ExtractedCompany(BaseModel):
    company: str = Field(description="Hiring company or staffing firm, or '' if not stated")


class LLMFinding(BaseModel):
    title: str = Field(description="Under 8 words")
    detail: str = Field(description="One sentence of concrete evidence")
    quote: str = Field(description="Exact words copied from the message, or ''")
    source_ids: list[int] = Field(description="Ids of supporting web sources, or []")


class Assessment(BaseModel):
    red_flags: list[LLMFinding]
    good_signs: list[LLMFinding]
    scam_score: int = Field(description="0 to 100")
    summary: str = Field(description="Two to four plain sentences")
    next_steps: list[str] = Field(description="Two to four specific actions")
