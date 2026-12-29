## Core principle: fix the formula, not the test
Solve the problem; do not chase green tests. Every change comes from a correct, general model of the problem (the
"formula"). When a test fails, find out which part of the formula is wrong or incomplete and fix that part.
Forbidden: special-casing the test input (an extra `if`, a hard-coded value or a branch that only makes this test
pass); weakening, skipping or deleting tests; changing expected values without a reason in the problem itself.
If a test itself is wrong, say so, explain why, and get approval for it like for any other decision.
