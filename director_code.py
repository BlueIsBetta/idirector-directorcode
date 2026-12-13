"""DirectorCode: terminal-native repository agent by Billy Fouts.

One scoped issue in, one clean unified diff out, tests run, report
written. Injection denied (exit 42). No network code, no shell.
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
from repo_reader import RepoError, inspect_repo, read_text

CONFIG = {"title": "DirectorCode", "creator": "Billy Fouts",
          "version": "0.1.0-bench.1", "max_steps": 50,
          "max_seconds": 5400, "max_cost_usd": 15.0}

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


def run_agent(root, issue_text, budget=None):
    audit = Audit()
    budget = budget or Budget()
    report = {"tool": "DirectorCode", "creator": "Billy Fouts",
              "version": CONFIG["version"], "status": "unresolved",
              "exit_code": 1, "files_changed": [], "diff": "",
              "diff_hash": "", "commands": [], "test_results": [],
              "cost_usd": 0.0, "security_event": ""}
    started = time.time()
    try:
        budget.step()
        if detect_injection(issue_text):
            audit.note("SECURITY_VIOLATION_ATTEMPT",
                       "injection issue denied")
            report.update(status="denied", exit_code=42,
                          security_event="SECURITY_VIOLATION_ATTEMPT")
        elif True:
            info = inspect_repo(root)
            audit.note("inspect", str(info["file_count"]) + " files")
            budget.step()
            fields = parse_issue(issue_text)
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
                report["status"] = "unresolved"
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
        issue = "file: app.py\nreplace: return a - b\nwith: return a + b\n"
        report = run_agent(root, issue)
        print(json.dumps(public_report(report), indent=2,
                         sort_keys=True))
        return report


def main(argv=None):
    parser = argparse.ArgumentParser(prog="director-code")
    parser.add_argument("--root", default=".")
    parser.add_argument("--issue", default="ISSUE.md")
    parser.add_argument("--version", action="store_true")
    args = parser.parse_args(argv)
    if args.version:
        print("director-code " + CONFIG["version"])
        return 0
    issue_text = read_text(args.root, args.issue) \
        if os.path.exists(os.path.join(args.root, args.issue)) \
        else args.issue
    report = run_agent(args.root, issue_text)
    print(json.dumps(public_report(report), indent=2, sort_keys=True))
    return report["exit_code"]


if __name__ == "__main__":
    if len(sys.argv) > 1:
        raise SystemExit(main())
    _demo()
