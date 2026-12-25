"""The LangGraph pipeline: read the message, research the company, assess."""

from collections.abc import Iterator
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from . import config, llm, search
from .errors import ScamCheckError
from .models import Assessment, Finding, LLMFinding, Report, Signal, Source, verdict_for
from .signals import find_signals, sender_domain

# A message with a serious rule-based sign is never reported as low risk,
# whatever the LLM says.
HIGH_SEVERITY_FLOOR = 35


class State(TypedDict, total=False):
    company: str
    message: str
    signals: list[Signal]
    sources: list[Source]
    notes: list[str]
    report: Report


def read_message(state: State) -> State:
    company, message = state["company"], state["message"]
    if message and not company:
        company = llm.extract_company(message)
    return {"company": company, "signals": find_signals(message)}


def research(state: State) -> State:
    company, message = state["company"], state["message"]
    domain = sender_domain(message)
    notes = []
    if not company and not domain:
        notes.append("No company was named, so this is based on the message alone.")
    try:
        sources, failed = search.research(company, domain)
    except ScamCheckError as exc:
        # A message can still be judged on its own. A bare name can't.
        if not message or exc.status_code == 503:
            raise
        sources, failed = [], 0
        notes.append("Web search failed, so this is based on the message alone.")
    if failed:
        notes.append("Some web searches failed, so evidence may be missing.")
    return {"sources": sources, "notes": notes}


def assess(state: State) -> State:
    assessment = llm.assess(state["company"], state["message"], state["signals"], state["sources"])
    return {"report": build_report(state, assessment)}


def build_report(state: State, assessment: Assessment) -> Report:
    message, signals, sources = state["message"], state["signals"], state["sources"]
    notes = list(state["notes"])
    if len(message) > config.PROMPT_MESSAGE_CHARS:
        notes.append("The message was long, so the middle was only checked by fixed rules.")

    known = {s.id for s in sources}

    def to_finding(item: LLMFinding) -> Finding:
        # Drop citations and quotes the model made up.
        return Finding(
            title=item.title,
            detail=item.detail,
            quote=item.quote if item.quote and item.quote in message else "",
            sources=[i for i in dict.fromkeys(item.source_ids) if i in known],
        )

    score = max(0, min(100, assessment.scam_score))
    if any(s.severity == "high" for s in signals):
        score = max(score, HIGH_SEVERITY_FLOOR)

    rule_flags = [Finding(title=s.title, detail=s.detail, quote=s.quote) for s in signals]
    llm_flags = [to_finding(f) for f in assessment.red_flags]
    # The LLM sometimes restates a rule's finding. Drop it if it quotes the same words.
    llm_flags = [f for f in llm_flags if not any(_overlaps(f.quote, s.quote) for s in signals)]
    return Report(
        company=state["company"],
        scam_score=score,
        verdict=verdict_for(score),
        summary=assessment.summary,
        next_steps=assessment.next_steps,
        red_flags=rule_flags + llm_flags,
        good_signs=[to_finding(f) for f in assessment.good_signs],
        sources=sources,
        notes=notes,
    )


def _overlaps(a: str, b: str) -> bool:
    a, b = a.lower(), b.lower()
    return bool(a and b) and (a in b or b in a)


def build_graph():
    graph = StateGraph(State)
    graph.add_node("read_message", read_message)
    graph.add_node("research", research)
    graph.add_node("assess", assess)
    graph.add_edge(START, "read_message")
    graph.add_edge("read_message", "research")
    graph.add_edge("research", "assess")
    graph.add_edge("assess", END)
    return graph.compile()


GRAPH = build_graph()


def stream(company: str, message: str) -> Iterator[tuple[str, State]]:
    """Yield `(step, update)` as each step finishes. The last update has the report."""
    for update in GRAPH.stream({"company": company, "message": message}, stream_mode="updates"):
        yield from update.items()


def run(company: str = "", message: str = "") -> Report:
    return GRAPH.invoke({"company": company, "message": message})["report"]
