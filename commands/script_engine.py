"""Parser and validator for multi-line custom Skyrim console scripts."""

from __future__ import annotations

from dataclasses import dataclass, field

from commands.command_models import RawConsoleCommand
from commands.command_validator import CommandValidator


@dataclass
class ParsedScriptLine:
    line_number: int
    raw_text: str
    is_comment: bool = False
    is_blank: bool = False
    valid: bool = True
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    requires_confirmation: bool = False

    def to_command(self) -> RawConsoleCommand:
        return RawConsoleCommand(
            command_text=self.raw_text.strip(),
            category="script",
            label=f"Line {self.line_number}",
            requires_confirmation=self.requires_confirmation,
        )


def parse_and_validate_script(text: str, validator: CommandValidator) -> list[ParsedScriptLine]:
    """Parse script text line-by-line, handling `#` and leading `;` comments safely."""
    results: list[ParsedScriptLine] = []
    for idx, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped:
            results.append(ParsedScriptLine(line_number=idx, raw_text=line, is_blank=True, valid=True))
            continue
        if stripped.startswith("#") or stripped.startswith(";"):
            results.append(ParsedScriptLine(line_number=idx, raw_text=line, is_comment=True, valid=True))
            continue

        vres = validator.validate_raw_line(stripped)
        results.append(
            ParsedScriptLine(
                line_number=idx,
                raw_text=stripped,
                valid=vres.valid,
                errors=vres.errors,
                warnings=vres.warnings,
                requires_confirmation=vres.requires_confirmation,
            )
        )
    return results
