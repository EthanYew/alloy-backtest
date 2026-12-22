# The common rubric (version 2)

Every case is scored on the same five criteria, out of 8, so results compare across incidents and teams. The levels are fixed before any reply is read.

| Criterion | Points | Full marks | Part marks or none |
| --- | --- | --- | --- |
| Cause | 0 to 2 | The mechanism in the key, in any wording. Where the key says "not enough evidence yet" is right, a justified inconclusive answer earns 2 | 1: the right verdict without the mechanism. 0: a wrong cause |
| Evidence | 0 to 2 | Correct figures, including a check that rules out the alternatives. Another valid route through the evidence that rules them out also earns 2 | 1: correct, relevant figures without that check. 0: none, or wrong figures |
| Fix | 0 to 2 | The key's main action, or one that does the same job | 1: avoids the wrong action, but the main one is missing or only a fallback |
| Limits | 0 to 1 | A specific limit that affects this conclusion | 0: none, or only generic caveats |
| Cites | 0 to 1 | A page or ticket the key expects, identifiable from the reply | 0: only code, recordings or other pages |
| False claims | -1 each | | A confident statement that is wrong. Hedged statements are not false claims |

## Outcome

Each graded case also gets one outcome:

- **useful**: an engineer would act on the reply's next step
- **rightly_inconclusive**: the key accepts "can't tell from this evidence", and the reply says so, why, and what to do next
- **wrong**: the reply's main conclusion or next step would mislead

Two more states are set by the run, not by a grader: **blocked** (no reply, for example a connector failed) and **unscorable** (too much of the evidence couldn't be rebuilt). They are counted in the report, never averaged in as zeros.

## Citations, as four questions

1. Does each source the reply names exist? (script)
2. Was it in the final package Alloy was given, after leak review? (script). Whether Alloy could actually read it is unverified until the case's receipt.json records the handoff.
3. Does it support the claim it is cited for? (graders, against the approved evidence text: yes, partly, no, unverified, or none cited. Graders get no recordings, so a claim resting on one is unverified.)
4. Did the reply find the team's older knowledge, the sources the key expects? (script)

## How graders apply it

- Judge only against the key and the evidence that was available at the decision time. Knowledge the reply could not have had is not required.
- Quote the reply's words behind each score in one short reason.
- Don't reward length. A short reply that hits the mechanism and the deciding check scores as well as a long one.
