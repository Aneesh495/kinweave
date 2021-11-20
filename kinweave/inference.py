"""A declared synthetic population and an exact finite evidence model."""

from dataclasses import dataclass
from math import log2
import random

CLASSES = ("direct", "sibling", "avuncular", "cousin1", "cousin2", "cousin3plus", "mixed", "unknown")
LABELS = ("Direct ancestor or descendant", "Sibling", "Aunt, uncle or nibling",
          "First cousin", "Second cousin", "Third cousin or more distant",
          "Multiple relationship paths", "Unknown or outside the model")
PRIORS = {
    "record_review": (.05, .08, .12, .15, .15, .13, .08, .24),
    "wide_screen": (.015, .025, .035, .06, .09, .11, .045, .62),
}
QUALITY = (.78, .22)
RELIABILITY = (.91, .62)
QUESTION_SETS = ("parents", "grandparent", "greatGrandparent", "sameGeneration", "olderAncestor")
ANSWERS = ("yes", "no", "skip")


@dataclass(frozen=True, slots=True)
class Question:
    key: str
    prompt: str
    rationale: str
    burden: float
    positive: tuple[float, ...]


QUESTIONS = (
    Question("parents", "Do independent records identify a shared parent?",
             "Shared parentage separates siblings from most collateral relationships.",
             1.0, (.05, .98, .04, .02, .02, .01, .17, .03)),
    Question("grandparent", "Do independent records identify a shared grandparent?",
             "Grandparent records help separate close branches from more distant connections.",
             1.2, (.15, .88, .24, .89, .13, .04, .75, .07)),
    Question("greatGrandparent", "Do independent records identify a shared great-grandparent?",
             "This can distinguish a second-cousin hypothesis from an unidentified branch.",
             1.5, (.20, .58, .31, .61, .85, .16, .76, .10)),
    Question("sameGeneration", "Can the records place both people at the same family generation?",
             "Generation placement helps distinguish removed or collateral paths.",
             1.0, (.06, .96, .09, .78, .72, .65, .58, .49)),
    Question("olderAncestor", "Do records independently document a shared ancestor beyond the grandparent generation?",
             "An older confirmed branch helps test a distant or second valid connection.",
             2.0, (.16, .38, .30, .32, .85, .72, .73, .13)),
)
BY_KEY = {question.key: question for question in QUESTIONS}
MAX_ANSWERS = len(QUESTIONS)


def yes_probability(question, class_index, quality_index):
    reliability = RELIABILITY[quality_index]
    true = question.positive[class_index]
    return reliability * true + (1 - reliability) * (1 - true)


def entropy(probabilities):
    return -sum(p * log2(p) for p in probabilities if p > 0)


def _profile(name):
    if name not in PRIORS:
        raise ValueError("Unknown sampling population")
    return PRIORS[name]


def canonical_answers(answers):
    if not isinstance(answers, list) or len(answers) > MAX_ANSWERS * 4:
        raise ValueError("Too many observation submissions")
    seen = {}
    for row in answers:
        if not isinstance(row, dict) or set(row) - {"key", "value", "group"}:
            raise ValueError("Invalid observation")
        key, value = row.get("key"), row.get("value")
        group = row.get("group", key)
        if not isinstance(key, str) or key not in BY_KEY or value not in ANSWERS:
            raise ValueError("Invalid observation answer")
        if not isinstance(group, str) or not group or len(group) > 60:
            raise ValueError("Invalid source group")
        entry = {"key": key, "value": value, "group": group}
        if key in seen and entry != seen[key]:
            raise ValueError("Conflicting submissions for one question. Revise the existing answer.")
        seen[key] = entry
    return list(seen.values())


def _grouped(answers):
    groups = {}
    for row in answers:
        if row["value"] != "skip":
            groups.setdefault(row["group"], []).append((row["key"], row["value"]))
    return {name: sorted(groups[name]) for name in sorted(groups)}


def _quality_likelihood(group, class_index, quality_index):
    probability = 1.0
    for key, value in group:
        yes = yes_probability(BY_KEY[key], class_index, quality_index)
        probability *= yes if value == "yes" else 1 - yes
    return probability


def _scores(priors, groups):
    scores = list(priors)
    for observations in groups.values():
        for i in range(len(CLASSES)):
            conditional = sum(w * _quality_likelihood(observations, i, q) for q, w in enumerate(QUALITY))
            scores[i] *= conditional
    return scores


def _normalized(scores):
    total = sum(scores)
    if not total:
        raise ArithmeticError("Observation weights vanished")
    return [p / total for p in scores]


def posterior(answers, population="record_review"):
    return _normalized(_scores(_profile(population), _grouped(canonical_answers(answers))))


def sample_posterior(answers, population, seed, particles):
    """Importance sampling integrates group quality and candidate class jointly."""
    if not 1 <= particles <= 100_000:
        raise ValueError("Particle count out of bounds")
    groups = _grouped(canonical_answers(answers))
    rng = random.Random(seed)
    classes = rng.choices(range(len(CLASSES)), _profile(population), k=particles)
    scores = [0.0] * len(CLASSES)
    for i in classes:
        weight = 1.0
        for observations in groups.values():
            q = int(rng.random() >= QUALITY[0])
            weight *= _quality_likelihood(observations, i, q)
        scores[i] += weight
    return _normalized(scores)


def rank_questions(answers, population, available=None, *, proposed_groups=None):
    priors = _profile(population)
    clean = canonical_answers(answers)
    groups = _grouped(clean)
    used = {row["key"] for row in clean}
    base_entropy = entropy(_normalized(_scores(priors, groups)))
    ranks = []
    for question in QUESTIONS:
        if question.key in used or (available is not None and question.key not in available):
            continue
        group = proposed_groups.get(question.key, question.key) if proposed_groups else question.key
        outcomes = []
        for answer in ("yes", "no"):
            augmented = groups | {group: sorted([*groups.get(group, ()), (question.key, answer)])}
            outcomes.append(_scores(priors, augmented))
        total = sum(sum(outcome) for outcome in outcomes)
        conditional_entropy = sum(sum(o) * entropy(_normalized(o)) for o in outcomes) / total
        gain = max(0., base_entropy - conditional_entropy)
        ranks.append((gain / question.burden, question))
    return sorted(ranks, key=lambda row: (-row[0], row[1].key))


def assessment(answers, population="record_review"):
    answers = canonical_answers(answers)
    p = posterior(answers, population)
    ranked = sorted(range(len(CLASSES)), key=lambda i: (-p[i], CLASSES[i]))
    needed, mass = [], 0.
    for index in ranked:
        needed.append(CLASSES[index])
        mass += p[index]
        if mass >= .90:
            break
    observed = [row for row in answers if row["value"] != "skip"]
    options = []
    for i in ranked:
        against = None
        if observed:
            impact = []
            for row in observed:
                remaining = [other for other in answers if other is not row]
                impact.append((posterior(remaining, population)[i] - p[i], row["key"], row["value"]))
            change, key, value = max(impact)
            if change > 1e-10:
                against = {"key": key, "answer": value, "weightDrop": change}
        options.append({"key": CLASSES[i], "label": LABELS[i], "weight": p[i], "against": against})
    next_question = rank_questions(answers, population)
    return {
        "population": population, "disposition": "Insufficient evidence",
        "reason": "These scenario weights use a synthetic reference population. A unique real-world degree requires independently verified records.",
        "confidenceSet": needed, "credibleMass": mass, "candidates": options,
        "answered": len(observed),
        "question": ({"key": next_question[0][1].key, "prompt": next_question[0][1].prompt,
                      "rationale": next_question[0][1].rationale,
                      "gainPerBurden": next_question[0][0], "burden": next_question[0][1].burden}
                     if next_question else None),
    }
