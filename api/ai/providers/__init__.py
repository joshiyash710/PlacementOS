"""Concrete AI providers behind the ``llm.*`` / ``stt.*`` interfaces.

Each module here is vendor-specific plumbing. Nothing outside this package
imports a vendor SDK directly (Constitution 3.3) — call sites depend on
:mod:`api.ai.llm_interface` / :mod:`api.ai.stt_interface` and construct the
concrete provider via :mod:`api.ai.provider_config`.
"""
