import logging
import re
from datetime import UTC, datetime
from functools import lru_cache
from threading import Lock

from backend.core.errors import LanguageUnavailable
from backend.database.repository import MemoryRepository
from backend.models.language import ISO_DAY, Answer, AskRequest, RankedClaim
from backend.models.memory import Memory, MemoryQuery

CANDIDATE_LIMIT = 100
EVIDENCE_LIMIT = 25
STOPWORDS = {
    "a",
    "an",
    "and",
    "as",
    "did",
    "do",
    "does",
    "for",
    "in",
    "is",
    "on",
    "of",
    "the",
    "to",
    "use",
    "uses",
    "was",
    "what",
    "which",
    "when",
    "with",
}
_model_lock = Lock()
logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def load_embedding_model():
    from fastembed import TextEmbedding

    return TextEmbedding(model_name="BAAI/bge-small-en-v1.5", threads=2)


def semantic_scores(question: str, descriptions: list[str]) -> list[float]:
    try:
        with _model_lock:
            model = load_embedding_model()
        query = next(model.query_embed(question))
        return [
            float(query @ passage) for passage in model.passage_embed(descriptions, batch_size=16)
        ]
    except Exception as exc:
        logger.warning("Local embeddings unavailable (%s)", type(exc).__name__)
        raise LanguageUnavailable(
            "Local embeddings are unavailable; retry or use keyword mode"
        ) from exc


def describe(claim: Memory) -> str:
    predicate = claim.predicate.replace("_", " ")
    return f"{claim.entity} {predicate} {claim.value} {claim.context or ''}".strip()


def terms(text: str) -> set[str]:
    return set(re.findall(r"[^\W_]+", text.casefold())) - STOPWORDS


def keyword_scores(question: str, descriptions: list[str]) -> list[float]:
    words = terms(question)
    scores = []
    for description in descriptions:
        overlap = len(words & terms(description))
        scores.append(overlap / len(words) if overlap >= min(2, len(words)) and words else 0.0)
    return scores


def answer_question(repository: MemoryRepository, request: AskRequest) -> Answer:
    as_of = request.as_of or datetime.now(UTC)
    filters = {"context": request.context, "as_of": as_of}
    pool = repository.list(
        MemoryQuery(
            **filters, entity=request.entity, predicate=request.predicate, limit=CANDIDATE_LIMIT + 1
        )
    )
    summary = Answer(
        status="insufficient_evidence",
        answer="No relevant stored evidence was found.",
        as_of=as_of,
        mode=request.mode,
        candidates_truncated=len(pool) > CANDIDATE_LIMIT,
        matches=[],
        evidence=[],
    )
    if not pool:
        return summary
    candidates = pool[:CANDIDATE_LIMIT]
    question = ISO_DAY.sub("", request.question).strip()
    descriptions = [describe(claim) for claim in candidates]
    if request.mode == "semantic":
        scores = semantic_scores(question, descriptions)
        minimum = 0.50
    else:
        scores = keyword_scores(question, descriptions)
        minimum = 0.01
    ranked = sorted(zip(scores, candidates, strict=True), key=lambda pair: -pair[0])
    relevant = [(score, claim) for score, claim in ranked if score >= minimum]
    if not relevant:
        return summary

    _, topic = relevant[0]
    matches = [
        RankedClaim(
            claim_id=claim.claim_id,
            entity=claim.entity,
            predicate=claim.predicate,
            score=round(score, 5),
        )
        for score, claim in relevant[: request.limit]
    ]
    evidence = repository.list(
        MemoryQuery(
            **filters, entity=topic.entity, predicate=topic.predicate, limit=EVIDENCE_LIMIT + 1
        )
    )
    return summarize(summary, topic, matches, evidence)


def summarize(
    summary: Answer, topic: Memory, matches: list[RankedClaim], evidence: list[Memory]
) -> Answer:
    summary.matches = matches
    summary.evidence = evidence[:EVIDENCE_LIMIT]
    if not evidence:
        return summary
    if len(evidence) > EVIDENCE_LIMIT:
        summary.status = "needs_review"
        summary.answer = "The selected topic has more evidence than this response can review."
        return summary
    groups: dict[str | None, set[str]] = {}
    for claim in evidence:
        groups.setdefault(claim.context, set()).add(claim.value)
    if any(len(values) > 1 for context, values in groups.items() if context is not None):
        summary.status = "disputed"
        summary.answer = (
            "Overlapping claims disagree within the same context. Review their sources."
        )
    elif None in groups and len(set().union(*groups.values())) > 1:
        summary.status = "needs_review"
        summary.answer = (
            "The stored values differ and some claims lack context. Review their sources."
        )
    else:
        summary.status = "answered"
        values = [
            f"{context or 'unspecified context'}: {next(iter(values))}"
            for context, values in groups.items()
        ]
        summary.answer = f"{topic.entity} ({topic.predicate.replace('_', ' ')}) — " + "; ".join(
            values
        )
    return summary
