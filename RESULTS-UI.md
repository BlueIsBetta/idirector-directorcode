# iDIRECTORCode UI — bench results

Creator: Billy Fouts. Exact backend artifact seat 6/6, bundle
e4711420a3c14ba80ef5d05f04c5e664907e09fd536700b64de4d078dc422e61.

- Backend suite: 27 PASS + ALL TESTS RAN CLEAN
- UI suite: 12 PASS + ALL TESTS RAN CLEAN (structure/no-prices,
  embedded JS parity, real HTTP: structured resolved, natural+brain
  resolved, natural no-brain unresolved honest, injection denied
  exit 42, wrong patch rolled back, health, serves UI)
- No better-than claim until head-to-head passes.

## Brain seat wired
- Natural issues now call the brain seat automatically: Finn's carried
  key first (`idirector-teammate-brains-v1`), then shared NVIDIA key
  (`idirector-nvidia-v1`) — same origin as Studio, keys carry over.
- Call goes to the NVIDIA relay; key read in-page only, never shown,
  stored, or logged. Executor still validates every brain patch;
  injection denied before the brain is called.
- Bench (stubbed relay): seat Finn, relay+auth correct, prompt has
  issue and no key, reply resolves, no-key honest error with zero
  calls, brain test-edit denied 42. UI suite 13 PASS, backend 27 PASS.
- Live proof still owed: open the Code UI in Billy's browser (key
  carried from Studio) and run the natural example.
