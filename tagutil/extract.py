"""Extract the distinct values of chosen tags, with how many files carry each."""
from __future__ import annotations

import csv
import json
from collections import Counter


class Extract:
    def __init__(self, tags: list[str]):
        self.tags = tags
        # Only per-value counters are kept, never per-file data.
        self._counts: dict[str, Counter] = {name: Counter() for name in tags}

    def add(self, tags: dict[str, list[str]]) -> None:
        """Add one file's tags. A value is counted once per file, however
        often the file repeats it."""
        for name in self.tags:
            self._counts[name].update(set(tags.get(name, ())))

    def __len__(self) -> int:
        """Number of distinct values over all requested tags."""
        return sum(len(c) for c in self._counts.values())

    def entries(self) -> dict[str, list[dict]]:
        """{tag: [{"value", "count"}, ...]}, values sorted case-insensitively.
        Values differing only in case are kept apart (they are often tagging mistakes)."""
        return {
            name: [
                {"value": v, "count": c}
                for v, c in sorted(counter.items(), key=lambda kv: (kv[0].casefold(), kv[0]))
            ]
            for name, counter in self._counts.items()
        }

    def write_csv(self, fh) -> None:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(["TAG", "VALUE", "COUNT"])
        for name, items in self.entries().items():
            for item in items:
                writer.writerow([name, item["value"], item["count"]])

    def write_txt(self, fh, counts: bool = False) -> None:
        """One `TAG=value` line per distinct value, with ` [count]` appended if
        `counts`. Without counts the lines can be used as rules input."""
        for name, items in self.entries().items():
            for item in items:
                suffix = f" [{item['count']}]" if counts else ""
                fh.write(f"{name}={item['value']}{suffix}\n")

    def write_json(self, fh) -> None:
        json.dump(self.entries(), fh, ensure_ascii=False, indent=2)
        fh.write("\n")
