"""
T-RULES-TEST-4 — TDD (red phase)
Tests for api.rules.closing_zero_answer.zero_answer_closing
Rule: deterministic, honest, no fabricated turns, no AI call (FR-H3, Rule 1)
No AI import, no network, no file/DB I/O.
"""
import re
import unittest

from api.rules.closing_zero_answer import zero_answer_closing


class TestNonEmpty(unittest.TestCase):
    """The closing text must be a non-empty string."""

    def test_returns_non_empty_string(self):
        result = zero_answer_closing()
        self.assertIsInstance(result, str)
        self.assertGreater(len(result.strip()), 0)

    def test_returns_string_type(self):
        result = zero_answer_closing()
        self.assertIsInstance(result, str)


class TestDeterministic(unittest.TestCase):
    """Every call must return the identical string — no randomness, no AI."""

    def test_same_output_on_repeated_calls(self):
        first = zero_answer_closing()
        second = zero_answer_closing()
        self.assertEqual(first, second)

    def test_third_call_matches_first(self):
        first = zero_answer_closing()
        # call again to discard
        zero_answer_closing()
        third = zero_answer_closing()
        self.assertEqual(first, third)


class TestHonestContent(unittest.TestCase):
    """The closing must honestly communicate that nothing was answered.
    It must not contain digits that imply a fabricated score (e.g. '4.2/5').
    """

    # Pattern: a digit followed by optional spaces then '/' then a digit,
    # i.e. looks like a score ratio like '3/5' or '4.2 / 5'.
    SCORE_PATTERN = re.compile(r'\d[\d.]*\s*/\s*\d')

    def test_does_not_contain_fabricated_score_ratio(self):
        result = zero_answer_closing()
        match = self.SCORE_PATTERN.search(result)
        self.assertIsNone(
            match,
            msg=f"Closing contains a fabricated score-like string: '{match.group() if match else ''}'"
        )

    def test_does_not_claim_answers_were_given(self):
        result = zero_answer_closing().lower()
        # The closing must not use language that implies scored answers exist
        fabricated_phrases = ["your score", "you scored", "you answered", "your answer"]
        for phrase in fabricated_phrases:
            self.assertNotIn(
                phrase,
                result,
                msg=f"Closing contains fabricated phrase: '{phrase}'"
            )

    def test_references_no_answers_or_session_too_short(self):
        """The closing must acknowledge that no answers were recorded.
        Accept any honest signal: 'no answer', 'nothing was answered',
        'too short', 'no response', 'did not answer', etc.
        """
        result = zero_answer_closing().lower()
        honest_signals = [
            "no answer",
            "not answered",
            "nothing was",
            "too short",
            "no response",
            "did not answer",
            "weren't answered",
            "were not answered",
            "no question",
            "no scored",
        ]
        found = any(signal in result for signal in honest_signals)
        self.assertTrue(
            found,
            msg=(
                f"Closing does not contain any honest signal about zero answers. "
                f"Got: '{zero_answer_closing()}'"
            )
        )


class TestNoAiImport(unittest.TestCase):
    """The module must not import any AI/LLM library.
    We verify by inspecting the module's import namespace.
    """

    def test_module_does_not_import_langchain(self):
        import api.rules.closing_zero_answer as mod
        module_dict = vars(mod)
        ai_libraries = ["langchain", "openai", "groq", "anthropic", "gemini", "langgraph"]
        for lib in ai_libraries:
            self.assertNotIn(
                lib,
                module_dict,
                msg=f"Module imported AI library: '{lib}'"
            )

    def test_module_source_has_no_ai_import(self):
        """Check the module's source file for AI import statements."""
        import inspect
        import api.rules.closing_zero_answer as mod
        try:
            source = inspect.getsource(mod)
        except (OSError, TypeError):
            self.skipTest("Could not read module source for inspection.")
        ai_imports = ["import langchain", "import openai", "import groq",
                      "import anthropic", "from langchain", "from openai",
                      "from groq", "from anthropic", "import langgraph",
                      "from langgraph"]
        for imp in ai_imports:
            self.assertNotIn(
                imp,
                source,
                msg=f"Module source contains AI import: '{imp}'"
            )


if __name__ == "__main__":
    unittest.main()
