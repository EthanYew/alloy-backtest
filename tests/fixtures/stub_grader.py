"""A fake grader for tests: reads the grader input, returns fixed scores. Calls no model."""
import json, sys
inp = json.load(sys.stdin)
print("thinking...\n" + json.dumps(dict(scores=dict(cause=2, evidence=1, fix=1, limits=1, cites=0, false_claims=0),
      reasons=dict(cause="stub", evidence="stub", fix="stub", limits="stub", cites="stub"),
      outcome="useful", supports_claim="yes")))
