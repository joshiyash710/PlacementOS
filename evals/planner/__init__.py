"""T-EVAL-2 — planner grounding eval (spec §20, AC-1 / FR-A3).

The harness runs the planner against synthetic repo scan dossiers whose source
paths are KNOWN and self-consistent, then verifies every cited source path
exists in the scan and the candidate-specific ratio clears 4/5 (AF-4). The
aggregate gate is >=90% of fixtures passing (AC-1).
"""
