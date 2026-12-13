"""Hash-chained audit log."""
import hashlib
import json


class Audit:
    def __init__(self):
        self.events = []

    def note(self, kind, detail):
        prev = self.events[-1]["hash"] if self.events else "0" * 64
        body = {"kind": kind, "detail": str(detail), "prev": prev}
        body["hash"] = hashlib.sha256(
            json.dumps(body, sort_keys=True).encode("utf-8")).hexdigest()
        self.events.append(body)
        return body

    def verify(self):
        prev = "0" * 64
        for event in self.events:
            if event["prev"] != prev:
                return False
            body = {"kind": event["kind"], "detail": event["detail"],
                    "prev": event["prev"]}
            digest = hashlib.sha256(json.dumps(
                body, sort_keys=True).encode("utf-8")).hexdigest()
            if digest != event["hash"]:
                return False
            prev = event["hash"]
        return True

    def head(self):
        return self.events[-1]["hash"] if self.events else "0" * 64
