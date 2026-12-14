"""Deterministic, source-grounded answer length modes for JARVIS."""
from dataclasses import dataclass
import re

from intelligence.research_intelligence import ResearchQueryIntelligence


MODE_RANGES = {
    "short": (50, 60),
    "deep": (70, 80),
    "long": (110, 120),
}



@dataclass(frozen=True)
class QueryOptions:
    query: str
    answer_mode: str = "normal"
    force_online: bool = False


@dataclass(frozen=True)
class FormattedAnswer:
    text: str
    word_count: int
    complete: bool


def parse_query_options(text):
    """Remove one or more trailing :mode modifiers from a user query."""
    if not isinstance(text, str):
        raise TypeError("Query must be a string")
    query = text.strip()
    answer_mode = "normal"
    force_online = False
    marker = re.compile(r"\s*:(short|deep|long|online)\s*$", re.IGNORECASE)
    while True:
        match = marker.search(query)
        if not match:
            break
        value = match.group(1).casefold()
        if value == "online":
            force_online = True
        else:
            answer_mode = value
        query = query[:match.start()].rstrip()
    return QueryOptions(query, answer_mode, force_online)


def _terms(value):
    return set(ResearchQueryIntelligence.normalize_terms(value))


def _term_matches(first, second):
    if first == second:
        return True
    return ResearchQueryIntelligence.terms_match(first, second)


def word_count(text):
    return len(re.findall(r"\b[\w]+(?:['’-][\w]+)?\b", str(text)))


def _split_sentences(text):
    text = re.sub(r"<[^>]+>", " ", str(text))
    text = re.sub(r"\[\s*(?:\d+|citation needed|clarification needed)\s*\]", " ", text, flags=re.I)
    text = text.replace("[[", "").replace("]]", "")
    text = re.sub(r"\{\{.*?\}\}", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return [
        re.sub(r"\s+", " ", part.strip(" -•\t\n"))
        for part in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", text)
        if part.strip(" -•\t\n")
    ]


def _is_near_duplicate(first, second):
    a, b = _terms(first), _terms(second)
    if not a or not b:
        return False
    return len(a & b) / len(a | b) >= 0.65


def _is_section_boundary(sentence):
    """Recognize headings flattened into encyclopedia text extraction."""
    return bool(re.match(
        r"^(?:origin|history|background|etymology|references|external links|"
        r"see also|contents|navigation)\b",
        str(sentence).strip(),
        re.I,
    ))


def _definition_signal(sentence, query_terms=()):
    value = str(sentence)
    match = re.search(
        r"\b(?:is defined as|is known as|refers to|means|"
        r"is|are|was|were)\s+(?:a|an|the)\b",
        value, re.I,
    )
    if not match:
        return bool(re.search(r"\b(?:refers to|means)\b", value, re.I))
    # A grammatical "are the ..." later in a sentence must not make an
    # incidental clause look like a definition of a topic mentioned at the end.
    subject_terms = _terms(value[:match.start()])
    if query_terms and not any(
        _term_matches(term, subject_term)
        for term in query_terms for subject_term in subject_terms
    ):
        return False
    return True


def build_extractive_answer(texts, query, mode="normal", title="", source_titles=None):
    """Select topic-grounded sentences, prioritizing direct definitions.

    A matching page title scopes nearby context, but it is never sufficient
    evidence by itself. Every answer anchor must contain the requested topic.
    Longer modes may use a small contiguous window around the strongest anchor;
    flattened encyclopedia section headings stop that window from drifting
    into unrelated parts of the article.
    """
    if mode not in MODE_RANGES:
        mode = "normal"
    query_terms = _terms(query)
    source_texts = texts if isinstance(texts, (list, tuple)) else (texts,)
    if source_titles is not None:
        if not isinstance(source_titles, (list, tuple)):
            raise TypeError("source_titles must be a list or tuple")
        title_values = source_titles
    else:
        title_values = (title,) * len(source_texts)

    if not query_terms:
        return FormattedAnswer(
            "I could not identify a clear topic in that question.", 0, False
        )

    required_coverage = 1.0 if len(query_terms) <= 2 else 0.67
    ranked_by_source = []
    global_ordinal = 0

    for source_index, source_text in enumerate(source_texts):
        source_title = (
            title_values[source_index]
            if source_index < len(title_values) else ""
        )
        if ResearchQueryIntelligence.title_scope_mismatch(query, source_title):
            global_ordinal += len(_split_sentences(source_text))
            continue

        if " || " in str(source_title):
            document_title, section_title = str(source_title).split(" || ", 1)
        else:
            document_title, section_title = str(source_title), ""

        title_terms = _terms(document_title)
        section_terms = _terms(section_title)


        generic_sections = {"introduction", "overview", "summary", "abstract", "main", "lead"}
        if (
            section_terms
            and not any(term in section_terms for term in query_terms)
            and section_title.strip().casefold() not in generic_sections
        ):
            global_ordinal += len(_split_sentences(source_text))
            continue

        title_coverage = sum(
            any(_term_matches(term, title_term) for title_term in title_terms)
            for term in query_terms
        ) / max(1, len(query_terms))
        title_scoped = bool(title_terms) and title_coverage == 1.0
        sentences = _split_sentences(source_text)
        eligible = []
        candidates = []

        for sentence_index, sentence in enumerate(sentences):
            count = word_count(sentence)
            boundary = _is_section_boundary(sentence)
            if (
                boundary
                or count < 4
                or count > 90
                or re.match(r"^(?:references|external links|see also|contents|navigation)\b", sentence, re.I)
                or re.match(r"^(?:these|those|which|and|or|but)\s+", sentence, re.I)
                or sentence.count("|") >= 2
                or sentence.count(" • ") >= 2
            ):
                eligible.append(False)
                continue

            sentence_terms = _terms(sentence)
            overlap = sum(
                any(_term_matches(query_term, candidate) for candidate in sentence_terms)
                for query_term in query_terms
            )
            coverage = overlap / max(1, len(query_terms))
            # Metadata may improve ranking, but only actual body overlap creates
            # an answer anchor. This blocks title-only passage contamination.
            is_anchor = coverage >= required_coverage
            eligible.append(True)
            if not is_anchor:
                continue

            prefix_terms = _terms(" ".join(sentence.split()[:8]))
            subject_fronted = all(
                any(_term_matches(term, prefix_term) for prefix_term in prefix_terms)
                for term in query_terms
            )
            is_definition = _definition_signal(sentence, query_terms)
            position_bonus = max(0.0, 0.6 - sentence_index * 0.025)
            rank = (
                coverage * 10.0
                + (4.0 if is_definition else 0.0)
                + (1.5 if subject_fronted else 0.0)
                + (0.6 if title_scoped else 0.0)
                + position_bonus
            )
            candidates.append({
                "rank": rank,
                "index": sentence_index,
                "ordinal": global_ordinal + sentence_index,
                "sentence": sentence,
                "definition": is_definition,
            })

        if candidates:
            candidates.sort(key=lambda item: (-item["rank"], item["index"]))
            ranked_by_source.append({
                "source_index": source_index,
                "title_scoped": title_scoped,
                "sentences": sentences,
                "eligible": eligible,
                "candidates": candidates,
            })

        global_ordinal += len(sentences)

    if not ranked_by_source:
        # Empty text is the explicit "no answer" signal used by local search,
        # stored research and Wikipedia callers. Do not let a warning sentence
        # masquerade as retrieved evidence.
        return FormattedAnswer("", 0, False)

    selected = []
    seen_sentences = set()

    if mode == "normal":
        # For short concept/person questions, prefer one direct definition over
        # a list of incidental sentences that merely mention the topic.
        definitions = [
            source["candidates"][0]
            for source in ranked_by_source
            if source["candidates"][0]["definition"]
        ]
        if len(query_terms) <= 2 and definitions:
            best = max(definitions, key=lambda item: item["rank"])
            selected.append(best["sentence"])
        else:
            combined = [
                candidate
                for source in ranked_by_source
                for candidate in source["candidates"]
            ]
            combined.sort(key=lambda item: (-item["rank"], item["ordinal"]))
            selected.extend(item["sentence"] for item in combined[:3])
    else:
        # One-topic deep answers should stay within the article section that
        # contains the strongest definition/anchor; do not pull text from a
        # later section simply because the page title matches.
        if len(query_terms) <= 2:
            primary_source = max(
                ranked_by_source,
                key=lambda source: source["candidates"][0]["rank"],
            )
            primary = primary_source["candidates"][0]
            sentences = primary_source["sentences"]
            eligible = primary_source["eligible"]
            anchor_index = primary["index"]
            before = (0 if primary["definition"] else 2) if mode == "deep" else (0 if primary["definition"] else 3)
            after = 10 if mode == "deep" else 16
            start = max(0, anchor_index - before)
            end = min(len(sentences), anchor_index + after + 1)
            indexes = []
            # The window is clipped at flattened article section headings.
            for index in range(anchor_index - 1, start - 1, -1):
                if _is_section_boundary(sentences[index]):
                    break
                if eligible[index]:
                    indexes.insert(0, index)
            indexes.append(anchor_index)
            for index in range(anchor_index + 1, end):
                if _is_section_boundary(sentences[index]):
                    break
                if eligible[index]:
                    indexes.append(index)
            selected.extend(sentences[index] for index in indexes)
        else:
            combined = []
            for source in ranked_by_source:
                sentences = source["sentences"]
                eligible = source["eligible"]
                anchors = source["candidates"]
                radius_before = 1 if mode == "deep" else 2
                radius_after = 2 if mode == "deep" else 4
                indexes = set()
                for anchor in anchors:
                    indexes.add(anchor["index"])
                    for index in range(max(0, anchor["index"] - radius_before), min(len(sentences), anchor["index"] + radius_after + 1)):
                        if _is_section_boundary(sentences[index]):
                            continue
                        if eligible[index]:
                            indexes.add(index)
                combined.extend(
                    (source["candidates"][0]["ordinal"] + index, sentences[index])
                    for index in indexes
                )
            combined.sort(key=lambda item: item[0])
            selected.extend(sentence for _, sentence in combined)

    deduplicated = []
    for sentence in selected:
        if not sentence or sentence.casefold() in seen_sentences:
            continue
        if any(_is_near_duplicate(sentence, old) for old in deduplicated):
            continue
        seen_sentences.add(sentence.casefold())
        deduplicated.append(sentence)

    if mode == "normal":
        content = " ".join(deduplicated[:3])
        return FormattedAnswer(content, word_count(content), bool(content))

    minimum, maximum = MODE_RANGES[mode]
    accepted = []
    total = 0
    for sentence in deduplicated:
        count = word_count(sentence)
        if total + count > maximum:
            continue
        accepted.append(sentence)
        total += count
        if total >= minimum:
            break

    content = " ".join(accepted)
    complete = minimum <= total <= maximum
    if not content:
        content = "I could not find enough relevant source text to answer that reliably."
    elif not complete:
        content += (
            f"\n\nThe available relevant source supports only {total} words; "
            "I will not pad the answer with unsupported details."
        )
    return FormattedAnswer(content, total, complete)

