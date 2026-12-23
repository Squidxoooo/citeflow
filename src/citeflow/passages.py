"""Reading aids for a user selection. Keep editorial definitions separate from quotes."""

import re

from citeflow.chat import OVERVIEW, normalize
from citeflow.conversation import DEFINE, SIMPLER, TERMS, _simple_sentence
from citeflow.paper_text import readable
from citeflow.retrieval import tokens

DEFINITIONS = {
    **TERMS,
    "ai": (
        "Artificial intelligence. Software that can perform tasks such as "
        "recognizing patterns or generating text."
    ),
    "frontier ai": (
        "AI systems near the leading edge of what models can do at the time of the study."
    ),
    "adoption": "For a technology, adoption means people or organizations starting to use it.",
    "adoption speed": "How quickly people or organizations start using something new.",
    "automation": "Having a system do work that a person would otherwise do.",
    "augmentation": "In work studies, using technology to help a person do a task.",
    "deployment": "In computing, putting a system into use outside the development environment.",
    "deployability": "How easy it is to put a system into everyday use.",
    "digital infrastructure": "The networks, computers and software that digital services run on.",
    "api": (
        "An application programming interface lets one program request data or "
        "actions from another."
    ),
    "percentage point": (
        "The difference between two percentages. A change from 20% to 25% is 5 percentage points."
    ),
    "per capita": "Per person in the population being measured.",
    "price sensitivity": "How much a change in price affects demand.",
    "regression": (
        "In statistics, a way to estimate how an outcome varies with one or more other variables."
    ),
    "standard deviation": "A measure of how spread out values are around their mean.",
    "p value": (
        "If the null hypothesis and test assumptions hold, the chance of a "
        "result at least as extreme as the one observed."
    ),
    "statistically significant": (
        "The result met the study’s statistical threshold. It can still "
        "represent a small difference."
    ),
    "null hypothesis": (
        "The claim a statistical test starts with, often that there is no "
        "difference between groups."
    ),
    "confounding": (
        "When another factor affects the relationship being studied and can distort the result."
    ),
    "causal inference": (
        "Using data and assumptions to estimate what would change if something "
        "were done differently."
    ),
    "longitudinal": "Following the same people or units over time.",
    "cross sectional": "Looking at a population at one point in time.",
    "cohort": (
        "A group of people who share a characteristic or experience and are studied together."
    ),
    "randomized controlled trial": (
        "An experiment that assigns people by chance to an intervention or comparison group."
    ),
    "meta analysis": "A statistical analysis that combines results from multiple studies.",
    "dataset": "The collection of observations or examples used in an analysis.",
    "neural network": (
        "A model that learns patterns by adjusting connections between layers of computations."
    ),
    "large language model": (
        "An AI model trained on large amounts of text to process and generate language."
    ),
    "inference": "In machine learning, running a trained model on an input to produce an output.",
    "overfitting": (
        "Learning details of the training examples that do not carry over to new data."
    ),
    "context window": "How much input and generated text a language model can consider at once.",
    "retrieval augmented generation": (
        "Looking up relevant material and giving it to a model to help it write an answer."
    ),
    "dimensionality reduction": "Using fewer variables to represent patterns in data.",
    "hyperparameter": "A setting chosen to control how a model is built or trained.",
    "cosine similarity": (
        "A comparison of the directions of two vectors, independent of their lengths."
    ),
    "hdbscan": (
        "A method for finding groups of nearby points, even when some groups are more "
        "tightly packed than others."
    ),
    "dbscan": (
        "A method that groups points by counting nearby neighbors within a chosen distance."
    ),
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
    (r"^We (observed|found|recorded) a decline in ", "The researchers saw a drop in "),
    (r"^We (observed|found|recorded) an increase in ", "The researchers saw a rise in "),
    (
        r"^([A-Z][\w -]{0,50}) differs from (?:prior|earlier) technologies in its "
        r"unprecedented adoption speed\.$",
        r"People are starting to use \1 faster than they adopted earlier technologies.",
    ),
    (
        r"^In (.{1,65}?), ([\d.]+% of [^,]+?) report using (.+?), up from ([\d.]+%)([^.]*)\.$",
        r"In \1, \2 say they use \3. That’s up from \4\5.",
    ),
    (r"\bin (\d{4}) (?:one|two|three|four|five) years? ago\.$", r"in \1."),
    (r"\b(?:prior|previous) technologies\b", "earlier technologies"),
    (r"\bat an unprecedented rate\b", "faster than ever before"),
    (r"\bSuch rapid adoption reflects\b", "People are adopting it quickly because of"),
    (r"\ba wide range of applications\b", "many different tasks"),
    (
        r"\bits deployability on existing digital infrastructure\b",
        "how easily it works with existing technology",
    ),
    (r"\bits ease of use\b", "how easy it is to use"),
    (r"\bwithout specialized training\b", "without special training"),
    (r"\bfrontier AI\b", "leading AI systems"),
    (r"\bthe extent to which\b", "how much"),
    (r"\b(?:indicates|suggests) the possibility that\b", "suggests that"),
    (r"\bis associated with\b", "is linked to"),
    (r"\bwas associated with\b", "was linked to"),
    (r"\bare associated with\b", "are linked to"),
    (r"\bwere associated with\b", "were linked to"),
    (r"\bin comparison (?:to|with)\b", "compared with"),
    (r"\b(?:exhibited|demonstrated)\b", "showed"),
    (r"\b(?:in the event that)\b", "if"),
    (r"\bas a consequence of\b", "because of"),
    (r"\b(?:in conjunction with)\b", "together with"),
    (r"\bdespite the fact that\b", "even though"),
    (r"\b(?:predominantly|primarily)\b", "mainly"),
    (r"\butili[sz]ation\b", "use"),
    (r"\b(?:additional)\b", "extra"),
    (r"\bthe proportion of\b", "the share of"),
    (
        r"\ba statistically significant difference\b",
        "a difference that passed the statistical test",
    ),
    (r"\bthe researchers sought to determine\b", "the researchers wanted to find out"),
    (r"\bto determine whether\b", "to find out whether"),
    (r"\breported a decrease in\b", "reported a drop in"),
    (r"\bwas found to be\b", "was"),
    (r"\bwith the exception of\b", "except for"),
    (r"\bas compared (?:to|with)\b", "compared with"),
    (r"\b(?:in light of)\b", "given"),
    (r"\b(?:in excess of)\b", "more than"),
    (r"\b(?:a large number of)\b", "many"),
    (r"\b(?:at the present time)\b", "now"),
    (r"\b(?:is attributable to)\b", "is due to"),
    (r"\b(?:provide evidence for)\b", "support"),
    (r"\b(?:subsequently)\b", "later"),
    (r"\b(?:demonstrates)\b", "shows"),
    (r"\b(?:a reduction in)\b", "a drop in"),
    (r"\b(?:examine the impact of)\b", "study the effect of"),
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
        if (
            key == "adoption"
            and words != "adoption"
            and not re.search(
                r"\b(?:ai|tech\w*|models?|systems?|software|digital|innovation)\b",
                " ".join(tokens(text)),
            )
        ):
            continue
        if (
            key == "inference"
            and words != "inference"
            and not re.search(r"\b(?:models?|neural|training|llm|machine learning)\b", words)
        ):
            continue
        if key == "api" and not re.search(r"\bAPIs?\b", text) and words != "api":
            continue
        if (
            key in {"recall", "precision", "accuracy"}
            and key != words
            and not re.search(r"classif|positives?|predictions?", words)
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
                if key in {"ai", "api", "llm", "glosh", "hdbscan", "dbscan", "umap", "mcmc"}
                else key.replace(" ai", " AI"),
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


def _facts(value):
    return re.findall(
        r"[-−+]?\d+(?:[.,]\d+)*%?|\b(?:not|never|without|may|might|could|cannot|"
        r"no|likely|unlikely|only|at least|at most|suggests?)\b|n[’']t\b",
        value.casefold(),
    )


def _simplify(sentence):
    # Apply changes one sentence at a time. A citation, an unmatched
    # bracket or a measurement in a later sentence must not affect it.
    clean = readable(sentence)
    simple = _simple_sentence(clean)
    if _facts(simple) != _facts(sentence):
        simple = sentence
    for pattern, replacement in PLAIN:
        simple = re.sub(pattern, replacement, simple)
    # Preserve scope and uncertainty when separating cause, effect or contrast.
    if len(simple.split()) >= 20:
        simple = re.sub(
            r", which (may|might|could|can) ((?:suggest|indicate|explain|mean|help) "
            r".+)$",
            r". This \1 \2",
            simple,
        )
        simple = re.sub(
            r", but (the |we |they |only |our |it |this )(.+)$",
            lambda m: ". But " + m[1] + m[2],
            simple,
        )
    return simple if _facts(simple) == _facts(sentence) else sentence


def explain_selection(text):
    """Return only a supported rewrite. The viewer retains the verbatim quote."""
    terms = selection_terms(text)
    original = " ".join(text.split())
    prose = re.sub(r"(?<=[a-z][.!?])(?:\d{1,2}|[¹²³⁴⁵⁶⁷⁸⁹⁰]+)(?= [A-Z])", "", original)
    parts = re.split(r"(?<!\b[A-Z]\.)(?<=[!?\.]) +(?=[A-Z])", prose)
    if text.count("(") != text.count(")") or text.count("[") != text.count("]"):
        return {"simple": "", "terms": terms}
    sentences = [_simplify(part) for part in parts]
    simple = " ".join(sentences)
    if simple.casefold() == prose.casefold() or _facts(simple) != _facts(prose):
        simple = ""
    return {"simple": simple, "terms": terms}
