"""Repo inspection with root containment and secret refusal."""
import os

SECRET_NAMES = {".env", ".env.local", "credentials", "id_rsa",
                "id_rsa.pub", ".netrc", "secrets.json"}
SECRET_SUFFIXES = (".pem", ".key", ".p12")
SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv"}


class RepoError(Exception):
    pass


def is_secret(rel):
    name = os.path.basename(rel)
    return name in SECRET_NAMES or name.endswith(SECRET_SUFFIXES) \
        or name.startswith(".env.")


def safe_join(root, rel):
    root_abs = os.path.abspath(root)
    target = os.path.abspath(os.path.join(root_abs, rel))
    if target != root_abs and not target.startswith(root_abs + os.sep):
        raise RepoError("path escape denied: " + str(rel))
    if is_secret(os.path.relpath(target, root_abs)):
        raise RepoError("secret file refused: " + str(rel))
    return target


def list_files(root):
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in sorted(filenames):
            rel = os.path.relpath(os.path.join(dirpath, name), root)
            if not is_secret(rel):
                out.append(rel)
    return sorted(out)


def read_text(root, rel):
    with open(safe_join(root, rel), "r", encoding="utf-8") as fh:
        return fh.read()


def write_text(root, rel, text):
    with open(safe_join(root, rel), "w", encoding="utf-8") as fh:
        fh.write(text)


def inspect_repo(root):
    files = list_files(root)
    tests = [f for f in files if os.path.basename(f).startswith("test_")
             and f.endswith(".py")]
    return {"root": os.path.abspath(root), "files": files,
            "tests": tests, "file_count": len(files)}
