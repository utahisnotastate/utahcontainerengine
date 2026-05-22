"""
LUMEN RUNTIME - CHRONO-DEBUGGER
Purpose: Teleological debugging — compare broken state to golden templates and suggest patches.
"""

import ast
import logging
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger("CHRONO_DEBUGGER")

GOLDEN_TEMPLATES: Dict[str, str] = {
    "flask_app": """
from flask import Flask
app = Flask(__name__)

@app.route("/")
def index():
    return "ok"

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
""",
    "worker": """
def main():
    print("worker ready")

if __name__ == "__main__":
    main()
""",
}


@dataclass
class DebugFinding:
    severity: str
    category: str
    message: str
    line: Optional[int] = None


@dataclass
class ChronoPatch:
    description: str
    original: str
    suggested: str
    confidence: float


@dataclass
class ChronoAnalysis:
    status: str
    findings: List[DebugFinding] = field(default_factory=list)
    patches: List[ChronoPatch] = field(default_factory=list)
    golden_template: Optional[str] = None


class ChronoDebugger:
    """
    Analyzes runtime errors and code entropy against target logic-state templates.
    Produces heuristic self-healing patch suggestions without requiring a live LLM.
    """

    def __init__(self, templates: Optional[Dict[str, str]] = None):
        self.templates = templates or GOLDEN_TEMPLATES

    def analyze_entropy(
        self, code_str: str, error_log: str, template_key: str = "worker"
    ) -> ChronoAnalysis:
        logger.info("Analyzing entropy against target logic-state...")
        findings: List[DebugFinding] = []
        patches: List[ChronoPatch] = []
        golden = self.templates.get(template_key, self.templates["worker"])

        try:
            ast.parse(code_str)
        except SyntaxError as error:
            findings.append(
                DebugFinding("critical", "syntax", str(error.msg), error.lineno)
            )
            patches.append(
                ChronoPatch(
                    "Fix syntax error at reported line",
                    code_str,
                    f"# AUTO-PATCH: review line {error.lineno}\n{code_str}",
                    0.85,
                )
            )

        findings.extend(self._match_error_patterns(error_log))
        patches.extend(self._generate_patches(code_str, error_log, golden))

        rot_score = self._logic_rot_score(code_str, golden)
        if rot_score > 0.35:
            findings.append(
                DebugFinding(
                    "warn",
                    "logic_rot",
                    f"Code diverges from golden template (entropy={rot_score:.2f})",
                )
            )

        syntax_critical = any(
            f.severity == "critical" and f.category == "syntax" for f in findings
        )
        if syntax_critical:
            status = "CRITICAL_ENTROPY"
        elif patches:
            status = "LOGIC_PATCH_READY"
        else:
            status = "STABLE"

        return ChronoAnalysis(status, findings, patches, golden)

    def analyze_runtime_log(
        self, error_log: str, code_path: Optional[str] = None
    ) -> ChronoAnalysis:
        code_str = ""
        if code_path:
            try:
                from pathlib import Path

                code_str = Path(code_path).read_text(encoding="utf-8")
            except OSError:
                code_str = ""
        template_key = "flask_app" if "flask" in code_str.lower() else "worker"
        return self.analyze_entropy(code_str, error_log, template_key)

    def _match_error_patterns(self, error_log: str) -> List[DebugFinding]:
        findings: List[DebugFinding] = []
        patterns = [
            (r"ModuleNotFoundError: No module named '(\w+)'", "import", "critical"),
            (r"NameError: name '(\w+)'", "undefined", "critical"),
            (r"IndentationError", "syntax", "critical"),
            (r"ConnectionRefusedError", "network", "warn"),
            (r"PermissionError", "filesystem", "warn"),
            (r"OOM|out of memory|MemoryError", "memory", "critical"),
        ]
        for pattern, category, severity in patterns:
            match = re.search(pattern, error_log, re.IGNORECASE)
            if match:
                findings.append(
                    DebugFinding(
                        severity,
                        category,
                        match.group(0),
                    )
                )
        return findings

    def _generate_patches(
        self, code_str: str, error_log: str, golden: str
    ) -> List[ChronoPatch]:
        patches: List[ChronoPatch] = []

        import_match = re.search(
            r"ModuleNotFoundError: No module named '(\w+)'", error_log
        )
        if import_match:
            module = import_match.group(1)
            patch_line = f"import {module}  # Chrono-Debugger: restored missing import"
            patches.append(
                ChronoPatch(
                    f"Add missing import for '{module}'",
                    "",
                    patch_line,
                    0.9,
                )
            )

        name_match = re.search(r"NameError: name '(\w+)'", error_log)
        if name_match and "def main" in code_str and "main()" not in code_str:
            patches.append(
                ChronoPatch(
                    "Invoke main() entrypoint",
                    code_str,
                    code_str.rstrip() + '\n\nif __name__ == "__main__":\n    main()\n',
                    0.75,
                )
            )

        if "ConnectionRefusedError" in error_log and "host=" not in code_str:
            patches.append(
                ChronoPatch(
                    "Bind service to 0.0.0.0 for container networking",
                    "",
                    '# Chrono-Debugger: use host="0.0.0.0" in app.run() or listen calls',
                    0.7,
                )
            )

        if not patches and self._logic_rot_score(code_str, golden) > 0.5:
            patches.append(
                ChronoPatch(
                    "Align structure with golden template",
                    code_str[:120],
                    golden.strip(),
                    0.6,
                )
            )

        return patches

    def _logic_rot_score(self, code_str: str, golden: str) -> float:
        if not code_str.strip():
            return 1.0
        code_tokens = set(re.findall(r"\w+", code_str.lower()))
        golden_tokens = set(re.findall(r"\w+", golden.lower()))
        if not golden_tokens:
            return 0.0
        overlap = len(code_tokens & golden_tokens) / len(golden_tokens)
        return max(0.0, 1.0 - overlap)

    def format_report(self, analysis: ChronoAnalysis) -> str:
        lines = [f"// CHRONO STATUS: {analysis.status}"]
        for finding in analysis.findings:
            line = f"  [{finding.severity}] {finding.category}: {finding.message}"
            if finding.line:
                line += f" (line {finding.line})"
            lines.append(line)
        for patch in analysis.patches:
            lines.append(
                f"  PATCH ({patch.confidence:.0%}): {patch.description}"
            )
        return "\n".join(lines)
