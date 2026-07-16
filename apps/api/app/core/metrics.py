from __future__ import annotations

from collections import defaultdict
from threading import Lock


class MetricsRegistry:
    def __init__(self) -> None:
        self._lock = Lock()
        self._counters: dict[tuple[str, tuple[tuple[str, str], ...]], int] = defaultdict(int)

    def increment(self, name: str, **labels: str) -> None:
        key = (name, tuple(sorted(labels.items())))
        with self._lock:
            self._counters[key] += 1

    def render_prometheus(self) -> str:
        lines = [
            "# HELP contextdesk_events_total ContextDesk application event counters.",
            "# TYPE contextdesk_events_total counter",
        ]
        with self._lock:
            items = list(self._counters.items())
        for (name, labels), value in sorted(items):
            label_pairs = {"event": name, **dict(labels)}
            label_text = ",".join(f'{key}="{value}"' for key, value in label_pairs.items())
            lines.append(f"contextdesk_events_total{{{label_text}}} {value}")
        return "\n".join(lines) + "\n"


metrics_registry = MetricsRegistry()
