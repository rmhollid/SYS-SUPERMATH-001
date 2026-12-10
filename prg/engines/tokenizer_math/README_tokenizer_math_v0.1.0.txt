SUPERMATH TOKENIZER MATHEMATICS ENGINE
VERSION: 0.1.0
STATUS: OPERATIONAL_PROPOSAL_COMPILER

This component compiles a validated tokenizer mathematical problem into complete proposal-only tokenizer blueprints. It defines the byte base alphabet, candidate spans, evidence vectors, feasibility gates, profile-specific promotion order, bounded vocabulary, semantic anchors, runtime token IDs, deterministic segmentation, exact decoding, and vocabulary evolution.

It does not inspect a corpus, calculate measure values, train a tokenizer, select a winning blueprint, or certify optimality. Those are separate future governed components.

ENTRYPOINT
prg/engines/tokenizer_math/tokenizer_math_compiler_v0.1.0.py

CANONICAL REQUEST
fixtures/tokenizer/tokenizer_math_request_v0.1.0.json

CANONICAL OUTPUT
examples/tokenizer/tokenizer_math_blueprint_set_v0.1.0.json
