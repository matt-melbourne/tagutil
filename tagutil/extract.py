"""Extract the distinct values of chosen tags, with how many files carry each."""
from __future__ import annotations

import csv
import json
from collections import Counter


class Extract:
    def __init__(self, tags: list[str], show_source: bool = False):
        self.tags = tags
        self.show_source = show_source
        # Only per-value counters are kept, never per-file data, unless show_source
        # asks for the paths (then memory grows with the number of tagged files).
        self._counts: dict[str, Counter] = {name: Counter() for name in tags}
        self._sources: dict[str, dict[str, list[str]]] = {name: {} for name in tags}

    def add(self, tags: dict[str, list[str]], path: str | None = None) -> None:
        """Add one file's tags. A value is counted once per file, however
        often the file repeats it. `path` is recorded if show_source is set."""
        for name in self.tags:
            values = set(tags.get(name, ()))
            self._counts[name].update(values)
            if self.show_source and path is not None:
                for v in values:
                    self._sources[name].setdefault(v, []).append(path)

    def __len__(self) -> int:
        """Number of distinct values over all requested tags."""
        return sum(len(c) for c in self._counts.values())

    def entries(self) -> dict[str, list[dict]]:
        """{tag: [{"value", "count"}, ...]}, values sorted case-insensitively.
        Values differing only in case are kept apart (they are often tagging mistakes)."""
        return {
            name: [
                {"value": v, "count": c, **self._files(name, v)}
                for v, c in sorted(counter.items(), key=lambda kv: (kv[0].casefold(), kv[0]))
            ]
            for name, counter in self._counts.items()
        }

    def _files(self, name: str, value: str) -> dict:
        if not self.show_source:
            return {}
        return {"files": sorted(self._sources[name].get(value, ()))}

    def write_csv(self, fh) -> None:
        """With show_source there is one row per file: TAG,VALUE,COUNT,SOURCE."""
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(["TAG", "VALUE", "COUNT"] + (["SOURCE"] if self.show_source else []))
        for name, items in self.entries().items():
            for item in items:
                if self.show_source:
                    for f in item["files"]:
                        writer.writerow([name, item["value"], item["count"], f])
                else:
                    writer.writerow([name, item["value"], item["count"]])

    def write_txt(self, fh, counts: bool = False) -> None:
        """One `TAG=value` line per distinct value, with ` [count]` appended if
        `counts`. Without counts the lines can be used as rules input."""
        for name, items in self.entries().items():
            for item in items:
                suffix = f" [{item['count']}]" if counts else ""
                fh.write(f"{name}={item['value']}{suffix}\n")
                for f in item.get("files", ()):  # show_source: one indented path per file
                    fh.write(f" {f}\n")

    def write_json(self, fh) -> None:
        json.dump(self.entries(), fh, ensure_ascii=False, indent=2)
        fh.write("\n")
