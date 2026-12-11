"""Housing Policy Navigator - AI assistant (LangChain + Claude, grounded in the DuckDB warehouse).

Flow for every question
  1. Scope check            - Massachusetts housing only; other states are referred elsewhere.
  2. Retrieve sources       - PolicyRetriever (a LangChain BaseRetriever) ranks the verified
                              official excerpts (statutes and Mass.gov guides) in table `policy_section`.
  3. Retrieve local data    - if the question names a Massachusetts city/town, a fixed,
                              parameterized, READ-ONLY SQL query pulls that town's eviction and
                              affordability statistics from `vw_town_profile`, plus the town's
                              filing rate predicted by the Q2d model (analysis/affordability_model.py).
  4. Generate               - with Claude credentials: LangChain prompt | ChatAnthropic chain writes a
                              plain-language answer that may only use the retrieved context.
                              Without credentials: a retrieval-only answer is assembled from the
                              same verified sources (the app still works offline).
  5. Log                    - topic, outcome and mode (never the question text) are written to
                              warehouse/assistant_log.duckdb for the dashboard's usage panel.

The assistant never runs model-generated SQL and never gives a legal determination.
"""
from __future__ import annotations

import datetime as dt
import importlib.util
import math
import os
import pathlib
import re
from collections import Counter
from dataclasses import dataclass, field

import duckdb
from langchain_core.callbacks import CallbackManagerForRetrieverRun
from langchain_core.documents import Document
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.retrievers import BaseRetriever

ROOT = pathlib.Path(__file__).resolve().parents[1]
WAREHOUSE = ROOT / "warehouse" / "housing_navigator.duckdb"
LOG_DB = ROOT / "warehouse" / "assistant_log.duckdb"
DEFAULT_MODEL = "claude-opus-5-5"
DISCLAIMER = "General information from official sources, not legal advice or a legal determination."

STOPWORDS = set("""a an and are as at be been but by can could do does for from get got has have how i if in into is it
its me my no not of on or our so than that the their them then there they this to up us was we were what when
where which who why will with would you your am im i'm want need about after any did dont don't just still""".split())

OTHER_STATES = ["alabama", "alaska", "arizona", "arkansas", "california", "colorado", "connecticut", "delaware",
                "florida", "georgia", "hawaii", "idaho", "illinois", "indiana", "iowa", "kansas", "kentucky",
                "louisiana", "maine", "maryland", "michigan", "minnesota", "mississippi", "missouri", "montana",
                "nebraska", "nevada", "new hampshire", "new jersey", "new mexico", "new york", "north carolina",
                "north dakota", "ohio", "oklahoma", "oregon", "pennsylvania", "rhode island", "south carolina",
                "south dakota", "tennessee", "texas", "utah", "vermont", "virginia", "washington state",
                "west virginia", "wisconsin", "wyoming"]

SYSTEM_PROMPT = """You are Housing Policy Navigator, a plain-language guide to Massachusetts eviction and \
tenant law built by an IT471 student team. Your readers may be facing eviction and may not have a lawyer.

Use ONLY the official source excerpts and warehouse statistics in the CONTEXT below. If the context does \
not answer the question, say what is missing and point to the help resources in the context instead of \
guessing. Never invent deadlines, dollar amounts, eligibility rules, or court outcomes. Keep every \
condition and exception that a source lists. Write at about an 8th-grade reading level.

Format your answer in Markdown with these headings:
**Short answer** - two or three sentences.
**What the official sources say** - bullet points, each ending with its source ID in square brackets, e.g. [MGL-186-11].
**What may depend on your situation** - the conditions and exceptions that apply.
**Practical next step** - one or two concrete actions (for example, contact a listed help resource).
If warehouse statistics are provided, add **Local data** with the exact numbers and say they describe \
court filings, not any one person's case.

End with: _{disclaimer}_"""

USER_PROMPT = """CONTEXT - official source excerpts (verified against the saved official pages):
{sources}

CONTEXT - warehouse statistics:
{stats}

QUESTION: {question}"""


# ----------------------------------------------------------------------------- retrieval
GENERIC = {"landlord", "tenant", "apartment", "allowed", "legal", "law", "massachusetts", "mass", "home", "house", "eviction"}


def _stem(t: str) -> str:
    return t[:-1] if len(t) > 3 and t.endswith("s") and not t.endswith("ss") else t


def _words(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9']+", text.lower().replace("\u2019", "'"))   # phones type a curly apostrophe
    # "landlord's" -> "landlord", "what's" -> "what"; contractions such as "don't" keep their apostrophe
    return [w[:-2] if w.endswith("'s") else w.strip("'") for w in words]


def _tokens(text: str) -> list[str]:
    return [_stem(t) for t in _words(text) if t not in STOPWORDS and len(t) > 1]


NEGATION = "<not>"
NEGATION_WORDS = {"no", "not", "never", "nothing", "none", "dont", "doesnt", "didnt", "wont", "cant", "isnt", "wasnt",
                  "arent", "werent", "havent", "hasnt", "hadnt", "shouldnt", "wouldnt", "couldnt"}


def _phrase_tokens(text: str) -> list[str]:
    """Tokens for keyword matching. Unlike _tokens, a negation ("no", "not", "don't", "won't", ...) is kept as one shared
    token, so the keyword "no lease" needs a negation in the question instead of matching every mention of a lease."""
    out = []
    for t in _words(text):
        if t.replace("'", "") in NEGATION_WORDS or t.endswith("n't"):
            out.append(NEGATION)
        elif t not in STOPWORDS and (len(t) > 1 or t.isdigit()):   # keep "6" so "6 months" is not just "months"
            out.append(_stem(t))
    return out


class PolicyRetriever(BaseRetriever):
    """Keyword-scored retriever over the verified `policy_section` table (LangChain BaseRetriever)."""

    sections: list[dict]
    k: int = 3
    min_score: float = 2.0

    @classmethod
    def from_warehouse(cls, con: duckdb.DuckDBPyConnection, **kw) -> "PolicyRetriever":
        rows = con.execute("""SELECT p.*, t.topic_name, t.topic_label FROM policy_section p
                              JOIN dim_policy_topic t USING (topic_key) ORDER BY section_id""").df()
        return cls(sections=rows.to_dict("records"), **kw)

    def score(self, question: str, s: dict) -> float:
        qt, qp = set(_tokens(question)), Counter(_phrase_tokens(question))
        score = 0.0
        for phrase in (s.get("keywords") or "").split("|"):
            pt = Counter(_phrase_tokens(phrase))
            if pt and pt <= qp:                     # every word of the keyword phrase is in the question ("month to
                score += 3.0 if len(pt) > 1 else 2.0  # month" needs "month" twice, so "last month's rent" is no match)
        title, summary = set(_tokens(s["title"])), set(_tokens(s["plain_language_summary"]))
        # each other question word counts once (1.5 in the title, else 0.5 in the summary), so one shared word on its
        # own can never reach min_score: an answer needs a keyword phrase or several matching words
        score += sum(1.5 if w in title else 0.5 if w in summary else 0.0 for w in qt - GENERIC)
        if s.get("topic_name") == "getting_help":
            score *= 0.8                            # prefer the law itself; help pages are added separately
        return score

    def _get_relevant_documents(self, query: str, *, run_manager: CallbackManagerForRetrieverRun) -> list[Document]:
        ranked = sorted(((self.score(query, s), s) for s in self.sections), key=lambda x: -x[0])
        top = ranked[0][0] if ranked else 0
        docs = []
        for sc, s in ranked[: self.k]:
            if sc < self.min_score or sc < 0.5 * top:  # drop weak matches relative to the best one
                break
            docs.append(Document(page_content=s["plain_language_summary"],
                                 metadata={**{k: s[k] for k in ("section_id", "title", "publisher", "url", "section_locator",
                                                                 "excerpt", "conditions", "jurisdiction", "topic_name",
                                                                 "topic_label", "retrieved_at", "review_status")},
                                           "score": round(sc, 1)}))
        return docs


def help_sections(retriever: PolicyRetriever, boston: bool) -> list[dict]:
    ids = ["REF-HUD-MA"] + (["REF-BOS-OHS"] if boston else [])
    return [s for s in retriever.sections if s["section_id"] in ids]


# ----------------------------------------------------------------------------- warehouse statistics
TOWN_SQL = """SELECT town_name, county_name, renter_households, ROUND(avg_annual_filings_2024_25, 0) AS avg_annual_filings,
                     filing_rate_per_1000_renters, rent_burden_30plus_pct, median_gross_rent, median_renter_income
              FROM vw_town_profile WHERE town_name = ?"""
STATE_SQL = """SELECT ROUND(1000.0 * SUM(avg_annual_filings_2024_25) / SUM(renter_households), 1) FROM vw_town_profile"""


def find_towns(con: duckdb.DuckDBPyConnection, question: str) -> list[str]:
    names = [r[0] for r in con.execute("SELECT town_name FROM dim_municipality").fetchall()]
    found, rest = [], question
    for n in sorted(names, key=len, reverse=True):       # longest first, so "West Springfield" wins over "Springfield"
        pattern = rf"\b{re.escape(n)}\b"
        m = re.search(pattern, rest, flags=re.I)
        if m:
            found.append((m.start(), n))
            # blank the name out (same length, so positions stay put); a shorter name must then appear on its own
            rest = re.sub(pattern, lambda x: " " * len(x.group()), rest, flags=re.I)
    return [n for _, n in sorted(found)][:2]          # the first two towns, in the order the question names them


def town_stats(con: duckdb.DuckDBPyConnection, towns: list[str]) -> list[dict]:
    out = []
    for t in towns:  # parameterized query; the question text never becomes SQL
        row = con.execute(TOWN_SQL, [t]).df()
        if not row.empty:
            out.append(row.iloc[0].to_dict())
    return out


SMALL_TOWN_RENTERS = 500   # same threshold the affordability analysis uses


def model_predictions(con: duckdb.DuckDBPyConnection) -> dict[str, float]:
    """Q2d model: each town's filing rate predicted from its affordability measures and housing age.
    Uses the same code and input query as the analysis (analysis/affordability_model.py, q2d_model_data.sql)."""
    try:
        spec = importlib.util.spec_from_file_location("affordability_model", ROOT / "analysis" / "affordability_model.py")
        model = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(model)
        rows = con.execute((ROOT / "sql" / "analysis" / "q2d_model_data.sql").read_text(encoding="utf-8")).df()
        towns = model.run(rows)["towns"]
        return dict(zip(towns["town_name"], towns["predicted_rate"]))
    except Exception:   # the assistant still works without the model line
        return {}


def _value(v):
    """None for missing values (the Census does not publish some estimates for towns with very few renters)."""
    return None if v is None or (isinstance(v, float) and math.isnan(v)) else v


def _yearly_count(avg) -> int:
    """Average filings a year as a whole number: round half up, and never show 0 when there were some filings."""
    avg = float(_value(avg) or 0)
    return 0 if avg == 0 else max(1, int(avg + 0.5))


def stats_text(stats: list[dict], state_rate: float) -> str:
    if not stats:
        return "None requested."
    lines = [f"Massachusetts statewide: {state_rate} eviction filings per 1,000 renter households per year (2024-2025 average; filings that name a city or town, as for every town below)."]
    for s in stats:
        rate, filings = _value(s["filing_rate_per_1000_renters"]), _yearly_count(s["avg_annual_filings"])
        renters = int(_value(s["renter_households"]) or 0)
        burden, rent, income = (_value(s[k]) for k in ("rent_burden_30plus_pct", "median_gross_rent", "median_renter_income"))
        count = (f"about {filings:,} filing{'' if filings == 1 else 's'}/year" if filings else "no located filings")
        parts = [f"{rate if rate is not None else 'no rate available'} filings per 1,000 renter households per year "
                 f"(2024-2025 average, {count}, {renters:,} renter households)"]
        parts.append(f"{burden}% of renters pay 30%+ of income on rent" if burden is not None
                     else "rent burden not published by the Census for this town")
        parts.append(f"median gross rent ${rent:,.0f}/month" if rent is not None
                     else "median rent not published by the Census for this town")
        parts.append(f"median renter household income ${income:,.0f}/year" if income is not None
                     else "median renter income not published by the Census for this town")
        predicted = _value(s.get("predicted_rate"))
        if predicted is not None and rate is not None:
            parts.append(f"a model of affordability and housing age predicts {predicted} filings per 1,000 renter "
                         f"households for this town, so it files {abs(rate - predicted):.1f} "
                         f"{'more' if rate >= predicted else 'fewer'} than its affordability suggests")
        caution = (f" Caution: with fewer than {SMALL_TOWN_RENTERS} renter households, this rate rests on very few cases "
                   "and can change a lot from year to year." if renters < SMALL_TOWN_RENTERS else "")
        lines.append(f"{s['town_name']} ({s['county_name']} County): " + "; ".join(parts) + "." + caution +
                     " Sources: MassCourts summary-process records (compiled by MassLandlords) and U.S. Census ACS 2020-2024.")
    return "\n".join(lines)


# ----------------------------------------------------------------------------- answer
@dataclass
class AssistantAnswer:
    text: str
    outcome: str                      # answered | no_source_found | refused_out_of_scope
    mode: str                         # llm | retrieval_only
    sources: list[dict] = field(default_factory=list)
    stats: list[dict] = field(default_factory=list)
    topic: str | None = None
    note: str | None = None
    usage: dict | None = None         # token counts reported by the model (LLM mode only)


def out_of_scope(question: str) -> str | None:
    q = question.lower()
    for st in OTHER_STATES:
        if re.search(rf"\b{st}\b", q):
            return st.title()
    return None


# Questions about eviction numbers ("How common are evictions in Springfield?") get a short answer from the
# warehouse statistics; questions about the law ("How many days notice in Boston?") keep the legal short answer.
STATS_QUESTION = re.compile(r"\b(how common|how frequent|how many (evictions|eviction cases|cases|filings)|how often\b.*\bevict"
                            r"|filing rates?|eviction rates?|statistics|stats|numbers|compare|compared|comparison|trends?|rank(ing|s)?)\b",
                            re.I)


def stats_short_answer(stats: list[dict], state_rate: float) -> str | None:
    """One sentence per town comparing its filing rate with the statewide rate."""
    out = []
    for s in stats:
        rate = _value(s["filing_rate_per_1000_renters"])
        if rate is None or not state_rate:
            continue
        filings, ratio = _yearly_count(s["avg_annual_filings"]), rate / state_rate
        if filings == 0:
            out.append(f"No eviction cases with a location in {s['town_name']} were filed in 2024-2025 "
                       f"(the statewide rate is {state_rate} per 1,000 renter households).")
            continue
        compare = (f"about {ratio:.1f} times the statewide rate of {state_rate}" if ratio >= 1.5 else
                   f"above the statewide rate of {state_rate}" if ratio > 1.1 else
                   f"close to the statewide rate of {state_rate}" if ratio >= 0.9 else
                   f"below the statewide rate of {state_rate}")
        small = (f" {s['town_name']} has fewer than {SMALL_TOWN_RENTERS} renter households, so this rate rests on very few cases."
                 if int(_value(s["renter_households"]) or 0) < SMALL_TOWN_RENTERS else "")
        out.append(f"In {s['town_name']}, about {filings:,} eviction case{'' if filings == 1 else 's'} a year "
                   f"{'was' if filings == 1 else 'were'} filed in 2024-2025: {rate} per 1,000 renter households, {compare}.{small}")
    return " ".join(out) or None


def retrieval_only_answer(question: str, docs: list[Document], help_secs: list[dict], stats: list[dict], state_rate: float) -> str:
    top = docs[0].metadata
    pieces = re.split(r"(?<=[.!?])\s", docs[0].page_content, maxsplit=1)
    first_sentence, rest = pieces[0], (pieces[1].strip() if len(pieces) > 1 else "")
    stats_answer = stats_short_answer(stats, state_rate) if stats and STATS_QUESTION.search(question) else None
    if stats_answer:
        parts = [f"**Short answer** - {stats_answer} See the local data and the related official sources below.", ""]
    else:
        parts = [f"**Short answer** - {first_sentence} See the details and conditions below.", ""]
    parts.append("**What the official sources say**")
    for i, d in enumerate(docs):
        m = d.metadata
        # the first sentence of the top source is already the short answer (unless the short answer is statistics)
        summary = rest if i == 0 and not stats_answer else d.page_content
        lead = f"{summary} [{m['section_id']}]  \n  " if summary else f"[{m['section_id']}] "
        parts.append(f"- {lead}_Official text:_ \"{m['excerpt']}\" ({m['section_locator']})")
    conds = [c for d in docs for c in (d.metadata.get("conditions") or "").split("|") if c]
    if conds:
        parts += ["", "**What may depend on your situation**"] + [f"- {c}" for c in dict.fromkeys(conds)]
    parts += ["", "**Practical next step**"]
    for h in help_secs:
        parts.append(f"- {h['plain_language_summary']} [{h['section_id']}]")
    if stats:
        parts += ["", "**Local data**"] + local_data_bullets(stats, state_rate)
    parts += ["", f"_{DISCLAIMER}_", "",
              f"_Answer assembled from verified sources without a language model (topic: {top['topic_label']})._"]
    return "\n".join(parts)


def stats_only_answer(question: str, help_secs: list[dict], stats: list[dict], state_rate: float) -> str:
    """Answer when no verified section matches but the question names a town: say so, then help and the town's numbers."""
    towns = " and ".join(s["town_name"] for s in stats)
    short = (stats_short_answer(stats, state_rate) if STATS_QUESTION.search(question) else None) or (
        "This tool's verified sources do not answer that question directly, so I won't guess. Below are places to get "
        f"help and the eviction statistics for {towns}.")
    parts = [f"**Short answer** - {short}"]
    if help_secs:
        parts += ["", "**Practical next step**"] + [f"- {h['plain_language_summary']} [{h['section_id']}]" for h in help_secs]
    parts += ["", "**Local data**"] + local_data_bullets(stats, state_rate) + ["", f"_{DISCLAIMER}_"]
    return "\n".join(parts)


def local_data_bullets(stats: list[dict], state_rate: float) -> list[str]:
    """One Markdown bullet per line of statistics (statewide first, then each town)."""
    return [f"- {line}" for line in stats_text(stats, state_rate).splitlines()]


def source_block(docs: list[Document], help_secs: list[dict]) -> str:
    blocks = []
    for d in docs:
        m = d.metadata
        blocks.append(f"[{m['section_id']}] {m['title']} - {m['publisher']}, {m['section_locator']} ({m['jurisdiction']})\n"
                      f"Exact excerpt: \"{m['excerpt']}\"\nPlain-language summary: {d.page_content}\n"
                      f"Conditions: {m.get('conditions') or 'none listed'}")
    for h in help_secs:
        blocks.append(f"[{h['section_id']}] {h['title']} - {h['publisher']} ({h['jurisdiction']})\n"
                      f"Summary: {h['plain_language_summary']}\nConditions: {h.get('conditions') or 'none listed'}")
    return "\n\n".join(blocks)


def make_llm(model: str = DEFAULT_MODEL, api_key: str | None = None) -> BaseChatModel:
    from langchain_anthropic import ChatAnthropic
    kwargs = {"model": model, "max_tokens": 4000, "reasoning_effort": "medium", "timeout": 120}
    if api_key:
        kwargs["api_key"] = api_key
    return ChatAnthropic(**kwargs)  # with no key, the Anthropic SDK's own credentials (env var / `ant auth login`) are used


def ant_config_dirs() -> list[pathlib.Path]:
    """Where `ant auth login` keeps its sign-in: ANTHROPIC_CONFIG_DIR, %APPDATA%/Anthropic on Windows, ~/.config/anthropic."""
    dirs = [pathlib.Path(os.environ[v]) / sub for v, sub in (("ANTHROPIC_CONFIG_DIR", ""), ("APPDATA", "Anthropic"))
            if os.environ.get(v)]
    return dirs + [pathlib.Path.home() / ".config" / "anthropic"]


def llm_available(api_key: str | None = None) -> bool:
    if api_key or os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        return True
    return any((d / "credentials").is_dir() or (d / "configs").is_dir() for d in ant_config_dirs())


NO_CREDENTIALS = ("Claude isn't connected: no API key or `ant auth login` sign-in was found. Enter a key in the sidebar, "
                  "set ANTHROPIC_API_KEY, or run `ant auth login`.")


def fallback_reason(exc: Exception) -> str:
    """Plain-English reason for falling back to the verified-source answer (no secrets or stack traces)."""
    name, msg = type(exc).__name__, str(exc).lower()
    if "authentication" in msg and ("no api key" in msg or "credentials" in msg) and name == "TypeError":
        return NO_CREDENTIALS
    reasons = {
        "AuthenticationError": "Claude rejected the credentials (check the API key, or run `ant auth login` again).",
        "PermissionDeniedError": "this Claude account is not allowed to use that model.",
        "NotFoundError": "the model name in the sidebar was not found.",
        "RateLimitError": "Claude is rate-limited right now; try again in a minute.",
        "APITimeoutError": "Claude did not answer in time.",
        "APIConnectionError": "Claude could not be reached (check the internet connection).",
        "InternalServerError": "Claude had a temporary server error.",
        "OverloadedError": "Claude is overloaded right now; try again in a minute.",
    }
    if name in reasons:
        return reasons[name]
    if "declined" in msg:
        return "Claude declined to answer this question."
    return f"Claude returned an error ({name})."


class Navigator:
    def __init__(self, con: duckdb.DuckDBPyConnection, llm: BaseChatModel | None = None):
        self.con = con
        self.retriever = PolicyRetriever.from_warehouse(con)
        self.llm = llm
        self.state_rate = con.execute(STATE_SQL).fetchone()[0]
        self.predicted = model_predictions(con)
        self.prompt = ChatPromptTemplate.from_messages([("system", SYSTEM_PROMPT), ("human", USER_PROMPT)])

    def ask(self, question: str) -> AssistantAnswer:
        question = question.strip()
        state = out_of_scope(question)
        if state:
            return AssistantAnswer(
                text=(f"**Short answer** - This tool only covers Massachusetts housing law, so it can't explain the rules in "
                      f"{state}. Eviction rules differ by state.\n\n**Practical next step** - Look for your state's court or "
                      f"attorney general tenant guide, or call a HUD-approved housing counselor at (800) 569-4287.\n\n_{DISCLAIMER}_"),
                outcome="refused_out_of_scope", mode="retrieval_only")

        docs = self.retriever.invoke(question)
        towns = find_towns(self.con, question)
        stats = town_stats(self.con, towns)
        for s in stats:
            s["predicted_rate"] = self.predicted.get(s["town_name"])
        boston = "boston" in question.lower() or any(t == "Boston" for t in towns)
        if towns and not boston:  # the question is about another town, where Boston-only resources do not apply
            docs = [d for d in docs if d.metadata["jurisdiction"] != "Boston"]
        help_secs =[h for h in help_sections(self.retriever, boston) if h["section_id"] not in {d.metadata["section_id"] for d in docs}]

        if not docs and not stats:
            text = ("**Short answer** - I couldn't find an official source in this tool's collection that answers that question, "
                    "so I won't guess.\n\n**Practical next step**\n" +
                    "\n".join(f"- {h['plain_language_summary']} [{h['section_id']}]" for h in help_sections(self.retriever, True)) +
                    "\n\nTry asking about notices to quit, the eviction court process, rental assistance (RAFT), lockouts, "
                    f"retaliation, security deposits, or repairs in Boston.\n\n_{DISCLAIMER}_")
            return AssistantAnswer(text=text, outcome="no_source_found", mode="retrieval_only")

        topic = docs[0].metadata["topic_name"] if docs else None
        cited = [d.metadata for d in docs] + [{k: h[k] for k in ("section_id", "title", "publisher", "url", "section_locator", "excerpt", "jurisdiction")} for h in help_secs]

        if self.llm is not None:
            try:
                msg = (self.prompt | self.llm).invoke({
                    "disclaimer": DISCLAIMER, "question": question,
                    "sources": source_block(docs, help_secs) or "No matching official sources.",
                    "stats": stats_text(stats, self.state_rate)})
                if msg.response_metadata.get("stop_reason") == "refusal":
                    raise RuntimeError("model declined the request")
                text = msg.text.strip()
                if text:
                    return AssistantAnswer(text=text, outcome="answered", mode="llm", sources=cited, stats=stats, topic=topic,
                                           usage=dict(msg.usage_metadata or {}))
            except Exception as exc:  # fall back to verified retrieval-only answer
                note = f"{fallback_reason(exc)} Showing the verified-source answer instead."
                if docs:
                    text = retrieval_only_answer(question, docs, help_secs, stats, self.state_rate)
                else:
                    text = stats_only_answer(question, help_secs, stats, self.state_rate)
                return AssistantAnswer(text=text, outcome="answered", mode="retrieval_only", sources=cited, stats=stats, topic=topic, note=note)

        if docs:
            text = retrieval_only_answer(question, docs, help_secs, stats, self.state_rate)
        else:
            text = stats_only_answer(question, help_secs, stats, self.state_rate)
        return AssistantAnswer(text=text, outcome="answered", mode="retrieval_only", sources=cited, stats=stats, topic=topic)


# ----------------------------------------------------------------------------- usage log (separate file)
def log_question(ans: AssistantAnswer, db_path: pathlib.Path = LOG_DB) -> None:
    con = duckdb.connect(str(db_path))
    try:
        con.execute("""CREATE TABLE IF NOT EXISTS fact_assistant_question (
                           asked_at TIMESTAMP NOT NULL, topic_name VARCHAR, outcome VARCHAR NOT NULL,
                           sources_cited INTEGER NOT NULL, answer_mode VARCHAR NOT NULL, towns_looked_up INTEGER NOT NULL)""")
        con.execute("INSERT INTO fact_assistant_question VALUES (?, ?, ?, ?, ?, ?)",
                    [dt.datetime.now(), ans.topic, ans.outcome, len(ans.sources), ans.mode, len(ans.stats)])
    finally:
        con.close()


def read_log(db_path: pathlib.Path = LOG_DB):
    if not db_path.exists():
        return None
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        return con.execute("SELECT * FROM fact_assistant_question").df()
    finally:
        con.close()
