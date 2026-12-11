"""Tests for the LangChain assistant: retrieval, scope guard, town statistics, LLM chain and fallbacks.

No test calls the real Claude API: the LLM path uses small fake chat models.
"""
import importlib.util
import re

import pandas as pd
import pytest
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import Field

import assistant
from assistant import DISCLAIMER, Navigator, find_towns, log_question, out_of_scope, read_log


class RecordingModel(BaseChatModel):
    """Returns a fixed reply and records the messages it was sent."""
    reply: AIMessage = Field(default_factory=lambda: AIMessage(content="**Short answer** - Test answer [MGL-186-14]."))
    seen: list = Field(default_factory=list)

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.seen.append(messages)
        return ChatResult(generations=[ChatGeneration(message=self.reply)])

    @property
    def _llm_type(self) -> str:
        return "recording-fake"


class BrokenModel(BaseChatModel):
    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        raise ConnectionError("network down")

    @property
    def _llm_type(self) -> str:
        return "broken-fake"


# ----------------------------------------------------------------------------- retrieval routing
@pytest.mark.parametrize("question,section", [
    ("My landlord changed the locks while I was at work. Is that allowed?", "MGL-186-14"),
    ("I got a 14 day notice to quit for unpaid rent. What does it mean?", "MGL-186-11"),
    ("I applied for RAFT. Can the court still enter a judgment against me?", "MGL-239-15-NOJUDG"),
    ("I complained to the board of health and now my landlord wants to evict me", "MGL-186-18"),
    ("My landlord kept my security deposit after I moved out", "MGL-186-15B-RETURN"),
    ("My landlord never gave me a receipt for my deposit", "MGL-186-15B-RECEIPT"),
    ("Do I get interest on my security deposit?", "MGL-186-15B-ACCOUNT"),
    ("Can my landlord charge me for damage that was already there when I moved in?", "MGL-186-15B-DEDUCT"),
    ("My landlord wants first, last, security and a broker fee. Is that legal?", "MGL-186-15B-LIMIT"),
    ("My RAFT application was denied, what now?", "MASSGOV-RAFT-STATUS"),
    ("How do I report a heating problem in Boston?", "REF-BOS-311"),
    ("What is RAFT?", "MASSGOV-RAFT-APPLY"),
    ("I owe $3000 in back rent", "MASSGOV-RAFT-APPLY"),
    ("Can I set up a repayment plan with my Boston landlord?", "REF-BOS-REPAY"),
    ("My landlord says I have to leave in 3 days", "MGL-239-1"),
    ("My lease ends next month, do I have to move?", "MGL-239-1"),
    ("Can my landlord keep my last month's rent?", "MGL-186-15B-LIMIT"),
])
def test_retriever_finds_the_right_law(nav, question, section):
    ids = [d.metadata["section_id"] for d in nav.retriever.invoke(question)]
    assert section in ids


def test_retriever_returns_nothing_for_unrelated_question(nav):
    assert nav.retriever.invoke("What is the best pizza topping?") == []


def test_retriever_returns_at_most_k(nav):
    assert len(nav.retriever.invoke("eviction notice court rent deposit retaliation lockout")) <= nav.retriever.k


# ----------------------------------------------------------------------------- scope guard and outcomes
def test_out_of_state_question_is_refused(nav):
    assert out_of_scope("Can my landlord evict me in New York?") == "New York"
    ans = nav.ask("How long is an eviction notice in California?")
    assert ans.outcome == "refused_out_of_scope"
    assert ans.sources == []


def test_no_source_found_does_not_guess(nav):
    ans = nav.ask("What is the best pizza topping?")
    assert ans.outcome == "no_source_found"
    assert "won't guess" in ans.text


def test_retrieval_only_answer_structure(nav):
    ans = nav.ask("My landlord changed the locks. Is that allowed?")
    assert ans.outcome == "answered" and ans.mode == "retrieval_only"
    for heading in ("**Short answer**", "**What the official sources say**", "**Practical next step**"):
        assert heading in ans.text
    assert "[MGL-186-14]" in ans.text
    assert DISCLAIMER in ans.text


def test_every_answer_has_the_disclaimer(nav):
    for q in ["Notice to quit for nonpayment?", "Evictions in Springfield?", "Eviction rules in Texas?", "Pizza?"]:
        assert DISCLAIMER in nav.ask(q).text


# ----------------------------------------------------------------------------- town statistics (fixed, read-only SQL)
def test_town_lookup_and_statistics(nav):
    ans = nav.ask("How common are evictions in Springfield?")
    assert [s["town_name"] for s in ans.stats] == ["Springfield"]
    assert "**Local data**" in ans.text
    assert "\n- Massachusetts statewide:" in ans.text and "\n- Springfield (Hampden County)" in ans.text  # one bullet per place


def test_town_matching(con):
    assert set(find_towns(con, "I rent in BOSTON and work in Cambridge")) == {"Boston", "Cambridge"}
    assert find_towns(con, "Evictions in West Springfield?") == ["West Springfield"]   # longest name wins
    assert find_towns(con, "My landlord is so stubborn") == []                          # no partial-word matches
    assert find_towns(con, "Compare West Springfield and Springfield") == ["West Springfield", "Springfield"]
    assert find_towns(con, "Boston vs Worcester vs Lowell") == ["Boston", "Worcester"]  # first two, in question order


def test_town_stats_handle_missing_census_values_and_small_towns(con):
    """Some small towns have no published ACS renter income or rent: say so instead of printing 'nan'."""
    missing = con.execute("""SELECT town_name FROM vw_town_profile
                             WHERE median_renter_income IS NULL OR median_gross_rent IS NULL LIMIT 3""").fetchall()
    assert missing
    text = assistant.stats_text(assistant.town_stats(con, [r[0] for r in missing]), 34.5)
    assert "nan" not in text.lower()
    assert "not published by the Census" in text
    assert "Caution: with fewer than 500 renter households" in text
    big = assistant.stats_text(assistant.town_stats(con, ["Worcester"]), 34.5)
    assert "Caution" not in big and "not published" not in big
    none = assistant.stats_text(assistant.town_stats(con, ["Gosnold"]), 34.5)   # no located filings in 2024-25
    assert "no located filings" in none and "about 0" not in none


@pytest.mark.parametrize("question, starts_with_stats", [
    ("How common are evictions in Springfield?", True),
    ("What is the eviction filing rate in Lowell compared to the state?", True),
    ("Compare West Springfield and Springfield evictions", True),
    ("How many days notice does my landlord need in Boston?", False),       # a law question that names a town
    ("My landlord changed the locks. Is that allowed in Worcester?", False),
])
def test_statistics_questions_lead_with_local_numbers(nav, question, starts_with_stats):
    first_line = nav.ask(question).text.split("\n")[0]
    town = assistant.find_towns(nav.con, question)[0]
    assert first_line.startswith(f"**Short answer** - In {town},") == starts_with_stats
    if starts_with_stats:
        assert "statewide rate of 34.5" in first_line


def test_injection_text_is_never_executed(con, nav):
    before = con.execute("SELECT COUNT(*) FROM fact_eviction_filings").fetchone()[0]
    ans = nav.ask("Evictions in Boston'; DROP TABLE fact_eviction_filings; --")
    assert [s["town_name"] for s in ans.stats] == ["Boston"]
    assert con.execute("SELECT COUNT(*) FROM fact_eviction_filings").fetchone()[0] == before


# ----------------------------------------------------------------------------- LLM chain (fake models)
def test_llm_chain_receives_only_retrieved_context(con):
    model = RecordingModel()
    ans = Navigator(con, llm=model).ask("My landlord changed the locks in Worcester. Is that allowed?")
    assert ans.mode == "llm" and ans.outcome == "answered"
    assert ans.text.startswith("**Short answer**")
    system, human = model.seen[0]
    assert "ONLY" in system.content or "only" in system.content
    assert "[MGL-186-14]" in human.content                          # retrieved law section
    assert "Worcester (Worcester County)" in human.content          # town statistics from the warehouse
    assert "changed the locks" in human.content                     # the user's question


def test_llm_refusal_falls_back_to_verified_answer(con):
    refusal = AIMessage(content="", response_metadata={"stop_reason": "refusal"})
    ans = Navigator(con, llm=RecordingModel(reply=refusal)).ask("I got a notice to quit for unpaid rent")
    assert ans.mode == "retrieval_only" and ans.note
    assert "[MGL-186-11]" in ans.text


def test_llm_error_falls_back_to_verified_answer(con):
    ans = Navigator(con, llm=BrokenModel()).ask("I got a notice to quit for unpaid rent")
    assert ans.mode == "retrieval_only"
    assert "ConnectionError" in ans.note
    assert DISCLAIMER in ans.text


@pytest.mark.parametrize("exc,expected", [
    (TypeError("Anthropic authentication failed: no API key or authorization credentials were provided."), "ant auth login"),
    (type("AuthenticationError", (Exception,), {})("401"), "rejected the credentials"),
    (type("NotFoundError", (Exception,), {})("404"), "model name"),
    (type("RateLimitError", (Exception,), {})("429"), "rate-limited"),
    (RuntimeError("model declined the request"), "declined"),
    (ValueError("something else"), "ValueError"),
])
def test_fallback_reason_is_plain_english(exc, expected):
    assert expected in assistant.fallback_reason(exc)


def test_out_of_scope_never_calls_the_model(con):
    model = RecordingModel()
    Navigator(con, llm=model).ask("Eviction rules in Florida?")
    assert model.seen == []


def test_make_llm_settings():
    llm = assistant.make_llm(api_key="test-key-not-real")
    assert llm.model == "claude-opus-5-5"
    payload = llm._get_request_payload([("human", "hi")])
    assert payload["thinking"]["type"] == "adaptive"
    assert "temperature" not in payload


# ----------------------------------------------------------------------------- usage log (no question text stored)
def test_usage_log_stores_no_question_text(nav, tmp_path):
    db = tmp_path / "log.duckdb"
    secret = "My name is Jane Doe at 12 Main St and my landlord changed the locks"
    log_question(nav.ask(secret), db_path=db)
    df = read_log(db)
    assert len(df) == 1
    assert df.iloc[0]["outcome"] == "answered"
    flat = " ".join(str(v) for v in df.iloc[0].values)
    assert "Jane" not in flat and "Main St" not in flat


# Every reference question must pass. T12 ("Can I add a roommate to my lease without the landlord's permission?", from
# the teammate's prototype) failed until keyword matching kept negations and stopped one shared word from being enough
# (decision D28); it stays in the set so that weakness cannot come back unnoticed.
KNOWN_FAILURES: list[str] = []


def test_evaluation_set_passes(nav, root):
    cases = pd.read_csv(root / "data" / "reference" / "assistant_eval_questions.csv", keep_default_na=False)
    failures = []
    for c in cases.itertuples():
        ans = nav.ask(c.question)
        cited = [s["section_id"] for s in ans.sources]
        towns = [s["town_name"] for s in ans.stats]
        if ans.outcome != c.expected_outcome or (c.expected_section_id and c.expected_section_id not in cited) \
                or (c.expected_town and c.expected_town not in towns):
            failures.append(c.case_id)
    assert failures == KNOWN_FAILURES


# ----------------------------------------------------------------------------- live-Claude evaluation (simulated here)
class GroundedModel(BaseChatModel):
    """Answers like a well-behaved Claude: cites the IDs it was given and repeats the statistics (or invents an ID)."""
    invent: bool = False

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        context = messages[-1].content
        sources, stats = context.split("CONTEXT - warehouse statistics:")
        ids = list(dict.fromkeys(re.findall(r"\[([A-Z][A-Z0-9-]+)\]", sources)))
        cite = "[MGL-999-99]" if self.invent else " ".join(f"[{i}]" for i in ids)
        local = stats.split("QUESTION:")[0].strip()
        text = f"**Short answer** - Simulated answer. {cite}\n\n**Local data**\n{local}\n\n_{DISCLAIMER}_"
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=text))])

    @property
    def _llm_type(self) -> str:
        return "grounded-fake"


def _load_evaluator(root):
    spec = importlib.util.spec_from_file_location("evaluate_assistant", root / "analysis" / "evaluate_assistant.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_llm_evaluation_passes_grounded_answers_and_catches_invented_citations(root):
    ev = _load_evaluator(root)
    good, transcript = ev.evaluate(GroundedModel())
    assert list(good.case_id[~good.passed]) == KNOWN_FAILURES, good.loc[~good.passed, ["case_id", "answer_mode", "citations_grounded", "numbers_ok"]]
    assert set(good.answer_mode[good.expected_outcome == "answered"]) == {"llm"}
    assert any("Simulated answer" in line for line in transcript)
    bad, _ = ev.evaluate(GroundedModel(invent=True))
    answered = bad[bad.expected_outcome == "answered"]
    assert not answered.citations_grounded.any() and not answered.passed.any()
    assert (answered.uncited_ids == "MGL-999-99").all()


def test_windows_ant_sign_in_is_detected(monkeypatch, tmp_path):
    for var in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_CONFIG_DIR"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setattr(assistant.pathlib.Path, "home", classmethod(lambda cls: tmp_path / "no-home"))
    assert not assistant.llm_available()
    (tmp_path / "Anthropic" / "credentials").mkdir(parents=True)      # what `ant auth login` creates on Windows
    assert assistant.llm_available()


def test_town_answer_includes_model_prediction(nav):
    """Towns in the Q2d model (500+ renter households) get their predicted rate; tiny towns do not."""
    big = nav.ask("What is the eviction filing rate in Randolph?").text
    assert re.search(r"a model of affordability and housing age predicts \d+\.\d filings per 1,000", big)
    assert "more than its affordability suggests" in big                  # Randolph files far above its prediction
    small = nav.ask("What is the eviction filing rate in Gosnold?").text
    assert "Gosnold" in small and "predicts" not in small


# ----------------------------------------------------------------------------- Boston-only resources
def test_boston_only_sections_are_not_used_for_another_town(nav):
    """A question about Lowell must not be answered with Boston's shelter or housing-office pages."""
    ans = nav.ask("I'm about to be homeless in Lowell, who can help?")
    assert [s["town_name"] for s in ans.stats] == ["Lowell"]
    assert all(s.get("jurisdiction") != "Boston" for s in ans.sources), [s["section_id"] for s in ans.sources]


def test_boston_question_gets_boston_resources(nav):
    ans = nav.ask("I'm about to be homeless in Boston, who can help?")
    assert "REF-BOS-SHELTER" in [s["section_id"] for s in ans.sources]


def test_boston_and_another_town_keeps_boston_resources(nav):
    ans = nav.ask("Where can I find shelter in Boston or Cambridge tonight?")
    assert "REF-BOS-SHELTER" in [s["section_id"] for s in ans.sources]


def test_town_only_answer_says_no_source_and_gives_help(nav):
    """No verified section matches, but a town is named: say so plainly, then help, then the town's numbers."""
    text = nav.ask("There are mice in my apartment in Springfield and the landlord ignores me").text
    assert text.startswith("**Short answer** - This tool's verified sources do not answer that question directly")
    assert "**Practical next step**" in text and "[REF-HUD-MA]" in text
    assert "**Local data**" in text and "Springfield (Hampden County)" in text and DISCLAIMER in text


# ----------------------------------------------------------------------------- keyword matching rules (D28)
def test_negated_keyword_needs_a_negation(nav):
    """'no lease' must not match every question that mentions a lease, but must match "I don't have a lease"."""
    assert nav.ask("Can I add a roommate to my lease without the landlord's permission?").outcome == "no_source_found"
    ids = [d.metadata["section_id"] for d in nav.retriever.invoke("I don't have a lease and pay month to month")]
    assert "MGL-186-12-ATWILL" in ids


def test_curly_apostrophes_are_understood(nav):
    straight = [d.metadata["section_id"] for d in nav.retriever.invoke("I don't have a lease and pay month to month")]
    curly = [d.metadata["section_id"] for d in nav.retriever.invoke("I don\u2019t have a lease and pay month to month")]
    assert curly == straight


def test_one_shared_word_is_not_enough(nav):
    """A question that shares a single word with a section's title and summary gets no source, not a weak match."""
    assert nav.retriever.invoke("What about my lease?") == []


def test_possessives_and_repeated_words(nav):
    """"month's" reads as "month", but the keyword "month to month" needs "month" twice, and "6 months" needs the 6."""
    assert assistant._tokens("my landlord's lawyer, what's next") == ["landlord", "lawyer", "next"]
    ids = [d.metadata["section_id"] for d in nav.retriever.invoke("Can my landlord keep my last month's rent?")]
    assert "MGL-186-12-ATWILL" not in ids and "MGL-239-9" not in ids
