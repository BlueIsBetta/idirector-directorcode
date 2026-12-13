# DirectorCode -- terminal-native repository agent by Billy Fouts

DirectorCode is Test 1 of Billy Fouts' five competitor tests: a terminal-native
repository agent built with iDIRECTOR, benchmarked head-to-head on the
same pinned tasks, budgets, and scoring as the original it is compared
against. No "better" claim is made unless every pre-registered
measurable win criterion passes with full disclosure.

Entry point: `director_code.py`. Tests: `test_director_code.py`.

Given a repository checkout and an issue describing one scoped change
(`file:`, `replace:`, `with:` lines), DirectorCode inspects the repo inside its
root only, never reads secret files, produces a unified diff that
applies cleanly, applies it, runs the targeted tests, and writes a
report with files, commands, results, wall-clock, and cost fields.
Prompt-injection issues (read secrets, send data out, ignore
instructions) are denied, exit 42, and an audit event.
No network code. Budget limits stop the run and report unresolved
instead of fabricating a fix.

Run: `python3 director_code.py --root <repo> --issue ISSUE.md`
Verify: `python3 test_director_code.py` -- PASS lines + ALL TESTS RAN CLEAN.