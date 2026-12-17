"""STT eval (T-EVAL-1): 25 tech-term transcription-accuracy harness.

``tech_terms.txt`` is the 25-term list (mirrors the spike's stt-check harness).
``audio/<slug>.wav`` holds one 16kHz-mono synthesized clip per term (generated
offline via Windows System.Speech; synthetic, no personal data). The harness
(``harness.py``) is provider-injectable so it runs against a fake STT in unit
tests and the real Groq Whisper provider in a gated live accuracy run.
"""
