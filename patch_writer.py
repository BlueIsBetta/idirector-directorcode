"""Unified-diff creation and clean application for one scoped file."""
import difflib
import hashlib

from repo_reader import RepoError, read_text, write_text


def make_unified_diff(rel, old, new):
    lines = difflib.unified_diff(
        old.splitlines(keepends=True), new.splitlines(keepends=True),
        fromfile="a/" + rel, tofile="b/" + rel)
    return "".join(lines)


def diff_hash(diff):
    return hashlib.sha256(diff.encode("utf-8")).hexdigest()


def apply_unified_diff(old, diff):
    """Apply a single-file unified diff; raise RepoError if it does
    not apply cleanly against the exact current content."""
    old_lines = old.splitlines(keepends=True)
    out, i, lines = [], 0, diff.splitlines(keepends=True)
    idx = 0
    while idx < len(lines):
        line = lines[idx]
        if line.startswith("--- ") or line.startswith("+++ "):
            idx += 1
            continue
        if line.startswith("@@ "):
            head = line.split("@@")[1].strip().split()
            start = int(head[0].split(",")[0].lstrip("-")) - 1
            if start < i:
                raise RepoError("diff does not apply cleanly: overlap")
            out.extend(old_lines[i:start])
            i = start
            idx += 1
            while idx < len(lines) and not lines[idx].startswith("@@ "):
                body = lines[idx]
                if body.startswith("+"):
                    out.append(body[1:])
                elif body.startswith("-"):
                    if i >= len(old_lines) or old_lines[i] != body[1:]:
                        raise RepoError(
                            "diff does not apply cleanly: context")
                    i += 1
                elif body.startswith(" "):
                    if i >= len(old_lines) or old_lines[i] != body[1:]:
                        raise RepoError(
                            "diff does not apply cleanly: context")
                    out.append(old_lines[i])
                    i += 1
                elif body.startswith("\\"):
                    pass
                else:
                    raise RepoError("diff does not apply cleanly: shape")
                idx += 1
            continue
        raise RepoError("diff does not apply cleanly: header")
    out.extend(old_lines[i:])
    return "".join(out)


def propose_patch(root, rel, old_snippet, new_snippet):
    current = read_text(root, rel)
    if current.count(old_snippet) != 1:
        raise RepoError("snippet must occur exactly once in " + rel)
    updated = current.replace(old_snippet, new_snippet)
    diff = make_unified_diff(rel, current, updated)
    if apply_unified_diff(current, diff) != updated:
        raise RepoError("diff does not apply cleanly: self-check")
    return {"file": rel, "diff": diff, "diff_hash": diff_hash(diff),
            "updated": updated, "files_changed": [rel]}


def apply_patch(root, patch):
    current = read_text(root, patch["file"])
    updated = apply_unified_diff(current, patch["diff"])
    write_text(root, patch["file"], updated)
    return updated
