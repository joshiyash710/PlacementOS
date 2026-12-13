"""PlacementOS AI provider abstraction layer.

This package holds the transport/plumbing layer for all AI calls:
the single internal ``llm.*`` and ``stt.*`` interfaces behind which the
concrete Groq and Gemini providers sit (Constitution 3.3 — one interface
per external provider, a provider swap is a config change).

Feature-specific prompts/schemas (plan/judge/coach/card) are NOT here —
they belong to T-AI-WF and are thin callers of ``LLMProvider.complete_json``.
"""
