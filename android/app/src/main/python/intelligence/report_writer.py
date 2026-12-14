"""Safe UTF-8 text report persistence for JARVIS research runs."""
from datetime import datetime
from pathlib import Path
import re


class ResearchReportWriter:
    def __init__(self, directory=None):
        self.directory = Path(directory) if directory else (
            Path(__file__).resolve().parents[1] / "workspace" / "reports"
        )

    @staticmethod
    def _safe_stem(value):
        value = re.sub(r"[^A-Za-z0-9._-]+", "_", str(value)).strip("._-")
        return (value[:72] or "research_report")

    def save(self, query, content, filename=None):
        if not isinstance(query, str) or not query.strip():
            raise ValueError("A report query is required.")
        if not isinstance(content, str) or not content.strip():
            raise ValueError("Report content is empty.")

        self.directory.mkdir(parents=True, exist_ok=True)
        if filename:
            # Ignore directories supplied by callers; never write outside the report folder.
            stem = self._safe_stem(Path(str(filename)).name)
            if stem.lower().endswith(".txt"):
                stem = stem[:-4]
        else:
            stem = self._safe_stem(query)

        stamp = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")
        target = self.directory / f"{stem}_{stamp}.txt"
        suffix = 1
        while target.exists():
            target = self.directory / f"{stem}_{stamp}_{suffix}.txt"
            suffix += 1

        header = f"JARVIS Research Report\nQuery: {query.strip()}\nCreated: {datetime.now().astimezone().isoformat()}\n\n"
        temporary = target.with_suffix(target.suffix + ".tmp")
        temporary.write_text(header + content.rstrip() + "\n", encoding="utf-8")
        temporary.replace(target)
        return target
