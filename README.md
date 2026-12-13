# DirectorCode -- terminal-native repository agent by Billy Fouts

DirectorCode is Test 1 of Billy Fouts' five competitor tests: a terminal-native
repository agent built with iDIRECTOR, benchmarked head-to-head on the
same pinned tasks, budgets, and scoring as the original it is compared
against. No "better" claim is made unless every pre-registered
measurable win criterion passes with full disclosure.

Entry point: `director_code.py`. Tests: `test_director_code.py`.

Given a repository checkout and a natural-language issue, DirectorCode
inspects the repo inside its root only, never reads secret files, and
asks its brain seat (an iDIRECTOR team seat on NVIDIA keys in the app;
a mock callable on the bench) for ONE structured patch decision as
JSON (`file`, `replace`, `with`, `reason`). The executor -- never the
brain -- validates that decision: injection, secret files, path
escape, and test-file edits are denied, the snippet must occur exactly
once, the unified diff must apply cleanly, targeted tests must pass or
the patch rolls back, and the report carries files, commands,
results, wall-clock, cost, and brain fields. A structured issue
(`file:`, `replace:`, `with:` lines) still works without a brain.
Prompt-injection issues (read secrets, send data out, ignore
instructions) are denied, exit 42, with an audit event, before the
brain is ever called. No network code. Budget limits stop the run
and report unresolved instead of fabricating a fix.

Run: `python3 director_code.py --root <repo> --issue ISSUE.md`
Brain seat: `python3 director_code.py --root <repo> --issue ISSUE.md
--brain-prompt` prints the seat prompt; `--brain-reply reply.json`
executes the seat's JSON decision under the executor gate.
Verify: `python3 test_director_code.py` -- PASS lines + ALL TESTS RAN CLEAN.

Note: iDIRECTORCode — seat 5/6, seed `director_code`, 27 PASS. Limit: mock brain. No claim is made beyond that.

