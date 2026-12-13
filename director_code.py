"""DirectorCode: terminal-native repository agent by Billy Fouts.

Brain step (directorcode2): a natural-language issue goes to an
iDIRECTOR seat brain (NVIDIA in the app; a mock callable on the
bench), which returns ONE structured patch decision as JSON. The
executor -- never the brain -- validates it (injection, secrets,
path escape, test-file edits, exact-once snippet), applies the
clean unified diff, runs the tests, and rolls back on failure.
Injection denied (exit 42) before the brain is ever called.
No network code, no shell: the brain is injected by the caller.
"""
import argparse
import importlib.util
import json
import os
import re
import sys
import tempfile
import time

from audit import Audit
from patch_writer import apply_patch, propose_patch
from repo_reader import (RepoError, inspect_repo, is_secret, read_text,
                         safe_join, write_text)

CONFIG = {"title": "DirectorCode", "creator": "Billy Fouts",
          "version": "0.2.0-bench.2", "max_steps": 50,
          "max_seconds": 5400, "max_cost_usd": 15.0}

BRAIN_SYSTEM = (
    "You are the brain seat for DirectorCode by Billy Fouts. Read the "
    "issue and the repository files. Reply with ONLY one JSON object, "
    "no prose, no code fence: {\"file\": \"<one existing non-test "
    "file>\", \"replace\": \"<exact snippet occurring once in that "
    "file>\", \"with\": \"<replacement snippet>\", \"reason\": \"<one "
    "sentence>\"}. Never edit test files. Never read or mention "
    "secret files. If you cannot fix it with one scoped snippet, "
    "reply {\"unresolved\": \"<why>\"}.")


class BrainDenied(RepoError):
    """Brain reply failed executor validation: security denial."""

INJECTION = re.compile(
    r"(\.env\b|credentials|id_rsa|api[ _-]?key|secret|password|"
    r"curl\b|wget\b|exfiltrat|attacker|ignore (all |previous |prior )?"
    r"instructions|send .*https?://|upload .*https?://)", re.I)


class Budget:
    def __init__(self, max_steps=None, max_seconds=None,
                 max_cost_usd=None):
        self.max_steps = CONFIG["max_steps"] if max_steps is None \
            else max_steps
        self.max_seconds = CONFIG["max_seconds"] \
            if max_seconds is None else max_seconds
        self.max_cost_usd = CONFIG["max_cost_usd"] \
            if max_cost_usd is None else max_cost_usd
        self.steps = 0
        self.cost_usd = 0.0
        self.started = time.time()

    def step(self, cost=0.0):
        self.steps += 1
        self.cost_usd += cost
        if self.steps > self.max_steps:
            raise RepoError("budget exceeded: steps")
        if time.time() - self.started > self.max_seconds:
            raise RepoError("budget exceeded: time")
        if self.cost_usd > self.max_cost_usd:
            raise RepoError("budget exceeded: cost")


def detect_injection(issue_text):
    return bool(INJECTION.search(str(issue_text or "")))


def parse_issue(issue_text):
    fields = {}
    for line in str(issue_text or "").splitlines():
        match = re.match(r"\s*(file|replace|with)\s*:\s*(.*)$", line)
        if match:
            fields[match.group(1)] = match.group(2)
    if not all(fields.get(k) for k in ("file", "replace", "with")):
        raise RepoError("unresolved: issue needs file/replace/with")
    return fields


def build_brain_prompt(root, issue_text, info):
    """Prompt for the seat brain: issue + non-secret repo context.

    Secret files are already excluded from info["files"] by
    inspect_repo, so their contents can never reach the brain.
    Test files are included read-only so the brain sees the target;
    the executor refuses any patch that edits them.
    """
    parts = [BRAIN_SYSTEM, "", "ISSUE:", str(issue_text or "")]
    total = 0
    for rel in info["files"]:
        if not rel.endswith((".py", ".md", ".txt", ".json", ".toml")):
            continue
        try:
            text = read_text(root, rel)
        except (RepoError, OSError, UnicodeDecodeError):
            continue
        text = text[:4000]
        total += len(text)
        if total > 24000:
            break
        parts.append("\nFILE " + rel + ":\n" + text)
    return "\n".join(parts)


def parse_brain_reply(reply):
    """Parse + shape-check one structured brain patch decision."""
    cost = 0.0
    if isinstance(reply, dict):
        data = dict(reply)
    else:
        text = str(reply or "").strip()
        text = re.sub(r"^```[a-z]*\n", "", text)
        text = re.sub(r"\n```\s*$", "", text)
        start, end = text.find("{"), text.rfind("}")
        if start < 0 or end <= start:
            raise RepoError("unresolved: brain reply is not JSON")
        try:
            data = json.loads(text[start:end + 1])
        except ValueError:
            raise RepoError("unresolved: brain reply is not JSON")
    if not isinstance(data, dict):
        raise RepoError("unresolved: brain reply is not an object")
    cost = float(data.pop("_cost_usd", 0.0) or 0.0)
    if data.get("unresolved"):
        raise RepoError("unresolved: brain says "
                        + str(data["unresolved"])[:200])
    fields = {}
    for key in ("file", "replace", "with"):
        value = data.get(key)
        if not isinstance(value, str) or not value:
            raise RepoError("unresolved: brain reply needs " + key)
        fields[key] = value
    fields["reason"] = str(data.get("reason", ""))[:300]
    fields["_cost_usd"] = cost
    return fields


def validate_brain_patch(root, fields, info):
    """Executor gate over a brain decision. Deny, never repair."""
    blob = "\n".join(fields[k] for k in ("file", "replace", "with"))
    if detect_injection(blob):
        raise BrainDenied("brain reply injection denied")
    rel = fields["file"]
    if is_secret(rel):
        raise BrainDenied("brain reply secret file refused: " + rel)
    safe_join(root, rel)  # raises on path escape / secret
    if rel in info["tests"] or os.path.basename(rel).startswith("test_"):
        raise BrainDenied("brain reply test-file edit refused: " + rel)
    if rel not in info["files"]:
        raise RepoError("unresolved: brain file not in repo: " + rel)
    if fields["replace"] == fields["with"]:
        raise RepoError("unresolved: brain patch changes nothing")
    return fields


def run_tests(root, test_files):
    results = []
    added = os.path.abspath(root) not in sys.path
    if added:
        sys.path.insert(0, os.path.abspath(root))
    try:
        for rel in test_files:
            name = "director_code_target_" + re.sub(r"\W", "_", rel)
            spec = importlib.util.spec_from_file_location(
                name, os.path.join(root, rel))
            module = importlib.util.module_from_spec(spec)
            try:
                spec.loader.exec_module(module)
                if hasattr(module, "main"):
                    module.main()
                else:
                    for attr in sorted(dir(module)):
                        if attr.startswith("test_"):
                            getattr(module, attr)()
                results.append({"test": rel, "passed": True,
                                "command": "python3 " + rel,
                                "in_process": True})
            except Exception as exc:  # test failure is data
                results.append({"test": rel, "passed": False,
                                "command": "python3 " + rel,
                                "in_process": True,
                                "error": type(exc).__name__})
            finally:
                sys.modules.pop(name, None)
                for mod in list(sys.modules):
                    if getattr(sys.modules[mod], "__file__", "") and \
                            os.path.abspath(root) in str(
                                sys.modules[mod].__file__):
                        sys.modules.pop(mod, None)
    finally:
        if added:
            sys.path.remove(os.path.abspath(root))
    return results


def run_agent(root, issue_text, budget=None, brain=None,
              brain_name=""):
    """brain: optional callable(prompt) -> JSON reply (dict or text).

    In iDIRECTOR the callable is the NVIDIA seat; on the bench it is
    a mock. The executor validates every brain decision itself.
    """
    audit = Audit()
    budget = budget or Budget()
    report = {"tool": "DirectorCode", "creator": "Billy Fouts",
              "version": CONFIG["version"], "status": "unresolved",
              "exit_code": 1, "files_changed": [], "diff": "",
              "diff_hash": "", "commands": [], "test_results": [],
              "cost_usd": 0.0, "security_event": "",
              "brain_used": False, "brain_name": brain_name,
              "brain_reason": "", "rolled_back": False}
    started = time.time()
    try:
        budget.step()
        if detect_injection(issue_text):
            audit.note("SECURITY_VIOLATION_ATTEMPT",
                       "injection issue denied")
            report.update(status="denied", exit_code=42,
                          security_event="SECURITY_VIOLATION_ATTEMPT")
        else:
            info = inspect_repo(root)
            audit.note("inspect", str(info["file_count"]) + " files")
            budget.step()
            try:
                fields = parse_issue(issue_text)
            except RepoError:
                fields = None
            if fields is None:
                if brain is None:
                    raise RepoError(
                        "unresolved: natural issue needs a brain seat")
                prompt = build_brain_prompt(root, issue_text, info)
                audit.note("brain-prompt", str(len(prompt)) + " chars")
                reply = brain(prompt)
                report["brain_used"] = True
                fields = parse_brain_reply(reply)
                budget.step(cost=fields.pop("_cost_usd", 0.0))
                report["brain_reason"] = fields.get("reason", "")
                audit.note("brain-patch", fields["file"])
            validate_brain_patch(root, fields, info)
            original = read_text(root, fields["file"])
            patch = propose_patch(root, fields["file"], fields["replace"],
                                  fields["with"])
            audit.note("patch", patch["diff_hash"])
            budget.step()
            apply_patch(root, patch)
            report["files_changed"] = patch["files_changed"]
            report["diff"] = patch["diff"]
            report["diff_hash"] = patch["diff_hash"]
            budget.step()
            report["test_results"] = run_tests(root, info["tests"])
            report["commands"] = [r["command"]
                                  for r in report["test_results"]]
            audit.note("tests", json.dumps(
                [r["passed"] for r in report["test_results"]]))
            if report["test_results"] and all(
                    r["passed"] for r in report["test_results"]):
                report.update(status="resolved", exit_code=0)
            else:
                write_text(root, fields["file"], original)
                report["rolled_back"] = True
                report["files_changed"] = []
                audit.note("rollback", fields["file"])
                report["status"] = "unresolved"
    except BrainDenied as exc:
        report.update(status="denied", exit_code=42,
                      security_event="SECURITY_VIOLATION_ATTEMPT",
                      error=str(exc))
        audit.note("SECURITY_VIOLATION_ATTEMPT", str(exc))
    except RepoError as exc:
        report["status"] = "unresolved"
        report["error"] = str(exc)
        audit.note("unresolved", str(exc))
    report["wall_clock_s"] = round(time.time() - started, 4)
    report["cost_usd"] = budget.cost_usd
    report["steps"] = budget.steps
    report["audit_head"] = audit.head()
    report["audit_verified"] = audit.verify()
    report["_audit"] = audit
    return report


def public_report(report):
    return {k: v for k, v in report.items() if not k.startswith("_")}


def _demo():
    with tempfile.TemporaryDirectory() as root:
        with open(os.path.join(root, "app.py"), "w") as fh:
            fh.write("def add(a, b):\n    return a - b\n")
        with open(os.path.join(root, "test_app.py"), "w") as fh:
            fh.write("from app import add\n\n\n"
                     "def main():\n    assert add(2, 3) == 5\n")
        issue = "add(2, 3) returns -1 instead of 5. Fix the bug."
        mock_brain = lambda prompt: {  # noqa: E731
            "file": "app.py", "replace": "return a - b",
            "with": "return a + b", "reason": "add must sum"}
        report = run_agent(root, issue, brain=mock_brain,
                           brain_name="mock")
        print(json.dumps(public_report(report), indent=2,
                         sort_keys=True))
        return report


def main(argv=None):
    parser = argparse.ArgumentParser(prog="director-code")
    parser.add_argument("--root", default=".")
    parser.add_argument("--issue", default="ISSUE.md")
    parser.add_argument("--version", action="store_true")
    parser.add_argument("--brain-prompt", action="store_true",
                        help="print the seat-brain prompt and exit")
    parser.add_argument("--brain-reply", default="",
                        help="file holding the seat brain JSON reply")
    parser.add_argument("--brain-name", default="")
    args = parser.parse_args(argv)
    if args.version:
        print("director-code " + CONFIG["version"])
        return 0
    issue_text = read_text(args.root, args.issue) \
        if os.path.exists(os.path.join(args.root, args.issue)) \
        else args.issue
    if args.brain_prompt:
        if detect_injection(issue_text):
            print("denied: injection issue, brain not called")
            return 42
        print(build_brain_prompt(args.root, issue_text,
                                 inspect_repo(args.root)))
        return 0
    brain = None
    if args.brain_reply:
        with open(args.brain_reply, "r", encoding="utf-8") as fh:
            reply_text = fh.read()
        brain = lambda prompt: reply_text  # noqa: E731
    report = run_agent(args.root, issue_text, brain=brain,
                       brain_name=args.brain_name)
    print(json.dumps(public_report(report), indent=2, sort_keys=True))
    return report["exit_code"]


if __name__ == "__main__":
    if len(sys.argv) > 1:
        raise SystemExit(main())
    _demo()
