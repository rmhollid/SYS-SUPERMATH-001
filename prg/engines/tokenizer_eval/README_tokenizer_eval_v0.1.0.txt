
TOKENIZER CORPUS EVALUATOR
VERSION: 0.1.0

This engine consumes one closed evaluation request containing the existing tokenizer mathematics request and an embedded ordered UTF-8 corpus. It compiles all five tokenizer blueprints, measures bounded span evidence, constructs one evaluation vocabulary per profile, segments every document, verifies exact decode, compares profile results, and emits one deterministic evaluation report.

The engine performs bounded corpus-derived vocabulary construction for evaluation. It does not read undeclared external files, access a network, promote a production vocabulary, claim corpus representativeness, establish semantic truth, certify optimality, or execute CTI.
