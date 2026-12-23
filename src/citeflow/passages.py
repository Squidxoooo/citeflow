"""Reading aids for a user selection. Keep editorial definitions separate from quotes."""

import re

from citeflow.chat import OVERVIEW, normalize
from citeflow.conversation import DEFINE, SIMPLER, TERMS, _simple_sentence
from citeflow.paper_text import readable
from citeflow.retrieval import tokens

DEFINITIONS = {
    **TERMS,
    "hdbscan": (
        "A method for finding groups of nearby points, even when some groups are more "
        "tightly packed than others."
    ),
    "dbscan": "A method that groups points by counting nearby neighbors within a chosen distance.",
    "glosh": "A score that flags points that look unusual compared with their local group.",
    "hierarchical": "Organized in levels, with smaller groups nested inside larger ones.",
    "cluster": "A group of similar or nearby data points.",
    "parameter": "A value that controls how a method behaves.",
    "randomized trial": (
        "A study that assigns participants to groups by chance to compare outcomes."
    ),
    "statistical significance": (
        "Evidence against a specified null hypothesis under the assumptions of a "
        "statistical test. This alone does not establish a large effect."
    ),
    "effect size": "A measure of how large a difference or association is.",
    "ablation": (
        "An experiment that removes or changes one part of a system to see how it "
        "affects the result."
    ),
    "transformer": (
        "In machine learning, a model that uses attention to weigh relationships "
        "between parts of an input."
    ),
    "accuracy": "In classification, the share of predictions that are correct.",
    "few shot": "Giving the model a few worked examples before it tries a new task.",
    "chain of thought": "A sequence of intermediate reasoning steps used to work toward an answer.",
    "umap": "A way to map complex data into fewer dimensions while keeping nearby items close.",
    "posterior": "In Bayesian analysis, the distribution after accounting for the observed data.",
}

PLAIN = (
    (r"\bsubsequent to\b", "after"),
    (r"\bprior to\b", "before"),
    (r"\bin the absence of\b", "without"),
    (r"\bin the presence of\b", "with"),
    (r"\bwith respect to\b", "for"),
    (r"\bapproximately\b", "about"),
    (r"\bexhibits\b", "shows"),
    (r"\bmethodology\b", "method"),
    (r"\bthe majority of\b", "most"),
    (r"\bdue to the fact that\b", "because"),
    (r"\bwere randomly assigned to\b", "were put by chance into"),
    (r"\bwas observed to be\b", "was seen to be"),
    (r"\bperforms better than\b", "does better than"),
)


def selection_terms(text, requested=None):
    """Look across a whole selection, including fragments missed by sentence splitting."""
    words = " ".join(tokens(text))
    terms = []
    for key in sorted(DEFINITIONS, key=len, reverse=True):
        m = re.search(rf"\b{re.escape(key)}s?\b", words)
        if not m:
            continue
        if key in {"recall", "precision", "accuracy"} and not re.search(
            r"classif|positives?|predictions?", words
        ):
            continue
        if key == "epsilon" and len(words.split()) > 1 and not re.search(r"cluster|dbscan", words):
            continue
        if key == "transformer" and re.search("voltage|power|electric", words):
            continue
        if requested is not None and key != requested:
            continue
        terms.append(
            {
                "term": key.upper()
                if key in {"llm", "glosh", "hdbscan", "dbscan", "umap", "mcmc"}
                else key,
                "definition": DEFINITIONS[key],
            }
        )
        words = words[: m.start()] + " " + words[m.end() :]
        if len(terms) == 5:
            break
    return terms


def selection_reply(text, question):
    """Handle direct reading aids before invoking the general question reader."""
    prompt = normalize(question)
    if (
        OVERVIEW.fullmatch(prompt)
        or SIMPLER.fullmatch(prompt)
        or prompt
        in {"what does this passage mean", "what is this passage about", "explain this passage"}
    ):
        aid = explain_selection(text)
        if aid["simple"]:
            return [{"text": aid["simple"]}]
        terms = aid["terms"][:2]
    else:
        match = DEFINE.fullmatch(prompt)
        requested = match[1] if match else prompt
        if requested not in DEFINITIONS:
            requested = requested.removesuffix("s")
        if requested not in DEFINITIONS:
            return None
        terms = selection_terms(text, requested)
    return [{"text": item["term"] + " — " + item["definition"], "glossary": True} for item in terms]


def explain_selection(text):
    """Only return a rewrite when we have a useful change. Never discard a measurement."""
    clean = readable(text)
    terms = selection_terms(text)
    simple = _simple_sentence(clean)
    for pattern, replacement in PLAIN:
        simple = re.sub(pattern, replacement, simple)

    def facts(value):
        return re.findall(
            r"\d+(?:\.\d+)?%?|\b(?:not|never|without|may|might|could|cannot|no)\b", value.lower()
        )

    if (
        simple.casefold() == clean.casefold()
        or facts(simple) != facts(text)
        or text.count("(") != text.count(")")
        or text.count("[") != text.count("]")
    ):
        simple = ""
    return {"simple": simple, "terms": terms}
