"""Rich terminal UI for QVET.AI demo (screen-recording friendly)."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from typing import Any, TextIO

from qvet_demo import __version__
from qvet_demo.telemetry.terminal_init import init_terminal, stdout_supports_color

# Layer tag → (Rich style, icon)
LAYER_META: dict[str, tuple[str, str]] = {
    "BOOT": ("bold cyan", "◇"),
    "PERCEPTION": ("bold green", "◉"),
    "TRACKING": ("bold blue", "◎"),
    "STATE": ("bold magenta", "◈"),
    "DECISION": ("bold yellow", "◆"),
    "SIMULATION": ("bold cyan", "▶"),
    "METRIC": ("white", "│"),
    "ARTIFACT": ("dim", "↓"),
    "PILOT": ("bold green", "✓"),
}


def use_plain_console() -> bool:
    if os.environ.get("QVET_PLAIN", "").strip() in ("1", "true", "yes"):
        return True
    if os.environ.get("QVET_FORCE_COLOR", "").strip() in ("1", "true", "yes"):
        init_terminal()
        return False
    if os.environ.get("NO_COLOR"):
        return True
    if not stdout_supports_color():
        return True
    return False


def rich_available() -> bool:
    if use_plain_console():
        return False
    try:
        import rich  # noqa: F401

        return True
    except ImportError:
        return False


@dataclass
class QvetConsole:
    """Professional console output with Rich (fallback to plain text)."""

    plain: bool = False
    stream: TextIO = sys.stdout

    def __post_init__(self) -> None:
        init_terminal()
        self.plain = self.plain or use_plain_console()
        self._rich = None
        if hasattr(self.stream, "reconfigure"):
            try:
                self.stream.reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass
        if not self.plain and rich_available():
            from rich.console import Console

            self._rich = Console(
                file=self.stream,
                highlight=False,
                soft_wrap=True,
                legacy_windows=False,
            )

    @property
    def enabled(self) -> bool:
        return self._rich is not None

    def emit(self, layer: str, message: str) -> None:
        if self._rich is not None:
            from rich.text import Text

            style, icon = LAYER_META.get(layer, ("white", "•"))
            line = Text()
            line.append(f" {icon} ", style=style)
            line.append("QVET.AI ", style="bold white")
            line.append(f"{layer:<11}", style=style)
            line.append(message, style="default")
            self._rich.print(line)
            return
        print(f"[QVET.AI][{layer}] {message}", file=self.stream)

    def rule(self, title: str, *, style: str = "cyan") -> None:
        if self._rich is not None:
            self._rich.rule(f"[bold {style}]{title}[/]", characters="─")
            return
        print(f"\n--- {title} ---\n", file=self.stream)

    def print_banner(self, *, command: str | None = None) -> None:
        if self._rich is not None:
            from rich.align import Align
            from rich.columns import Columns
            from rich.panel import Panel
            from rich.text import Text

            title = Text()
            title.append("QVET.AI\n", style="bold white")
            title.append("Coordinated Traffic Signal Intelligence", style="cyan")
            subtitle = Text(
                "Perception -> State -> Decision -> Simulation -> Dashboard",
                style="dim",
            )
            meta = Text(f"v{__version__}", style="bold yellow")
            if command:
                meta.append(f"  |  {command}", style="dim white")

            body = Columns(
                [Align.center(title), Align.center(subtitle)],
                padding=(0, 2),
            )
            panel = Panel(
                body,
                subtitle=meta,
                border_style="bright_cyan",
                box=_rounded_box(),
                padding=(1, 2),
            )
            self._rich.print()
            self._rich.print(panel)
            self._rich.print()
            return

        print(
            "\n  +==============================================================+\n"
            "  |   QVET.AI  -  Coordinated Traffic Signal Intelligence      |\n"
            "  |   Technical Prototype  -  Perception -> State -> Decision    |\n"
            "  +==============================================================+\n",
            file=self.stream,
        )
        print(f"  Version {__version__}", file=self.stream)
        if command:
            print(f"  Command: {command}", file=self.stream)
        print(file=self.stream)

    def print_run_summary(
        self,
        *,
        mode: str,
        input_desc: str,
        artifacts: list[str],
        key_results: list[str],
        pilot_notes: list[str],
    ) -> None:
        if self._rich is not None:
            from rich.panel import Panel
            from rich.table import Table

            table = Table.grid(padding=(0, 2))
            table.add_column(style="bold cyan", justify="right", width=14)
            table.add_column()

            table.add_row("Mode", mode)
            table.add_row("Input", input_desc)

            table.add_row("", "")
            table.add_row("Artifacts", "")
            for path in artifacts:
                table.add_row("", f"[dim]↓[/] {path}")

            table.add_row("", "")
            table.add_row("Key results", "")
            for item in key_results:
                table.add_row("", f"[green]•[/] {item}")

            table.add_row("", "")
            table.add_row("Pilot notes", "")
            for note in pilot_notes:
                table.add_row("", f"[italic]{note}[/]")

            panel = Panel(
                table,
                title="[bold white]RUN SUMMARY[/]",
                border_style="green",
                box=_rounded_box(),
                padding=(1, 2),
            )
            self._rich.print()
            self._rich.print(panel)
            self._rich.print()
            return

        bar = "=" * 48
        print(bar, file=self.stream)
        print("QVET.AI RUN SUMMARY", file=self.stream)
        print(f"Mode: {mode}", file=self.stream)
        print(f"Input: {input_desc}", file=self.stream)
        print("Artifacts:", file=self.stream)
        for item in artifacts:
            print(f"  - {item}", file=self.stream)
        print("Key Results:", file=self.stream)
        for item in key_results:
            print(f"  - {item}", file=self.stream)
        print("Pilot interpretation:", file=self.stream)
        for item in pilot_notes:
            print(f"  - {item}", file=self.stream)
        print(bar, file=self.stream)

    def print_kv_block(self, title: str, rows: list[tuple[str, str]]) -> None:
        """Structured key-value block (e.g. camera state export)."""
        if self._rich is not None:
            from rich.panel import Panel
            from rich.table import Table

            t = Table.grid(padding=(0, 1))
            t.add_column(style="bold cyan", justify="right")
            t.add_column()
            for key, val in rows:
                t.add_row(key, val)
            self._rich.print(
                Panel(t, title=f"[bold]{title}[/]", border_style="magenta", box=_rounded_box())
            )
            return
        print(title, file=self.stream)
        for key, val in rows:
            print(f"  {key}={val}", file=self.stream)

    def print_demo_sequence_banner(self) -> None:
        """Opening banner for full demo demonstration sequence."""
        if self._rich is not None:
            from rich.align import Align
            from rich.panel import Panel
            from rich.text import Text

            title = Text("QVET.AI Technical Demo Sequence\n", style="bold white")
            title.append("Coordinated traffic signal intelligence prototype", style="cyan")
            panel = Panel(
                Align.center(title),
                subtitle=f"[bold yellow]v{__version__}[/]  |  screen-recording orchestration",
                border_style="bright_magenta",
                box=_rounded_box(),
                padding=(1, 2),
            )
            self._rich.print()
            self._rich.print(panel)
            self._rich.print()
            return
        print("\n=== QVET.AI Technical Demo Sequence ===\n", file=self.stream)

    def print_architecture_layers(self) -> None:
        layers = [
            ("Perception", "Camera / SUMO inputs, YOLO + tracking"),
            ("State", "Normalized TrafficState"),
            ("Decision Engine", "Queue-pressure phase selection"),
            ("Simulation", "SUMO multi-intersection validation"),
            ("Metrics", "CSV artifacts + demo report"),
            ("Pilot Integration", "Controller / camera stubs"),
        ]
        if self._rich is not None:
            from rich.panel import Panel
            from rich.table import Table

            table = Table(title="System architecture", box=_rounded_box(), border_style="cyan")
            table.add_column("Layer", style="bold cyan", no_wrap=True)
            table.add_column("Role", style="white")
            for name, role in layers:
                table.add_row(name, role)
            flow = (
                "[bold]Pipeline:[/]  "
                "[green]Perception[/] -> [magenta]State[/] -> [yellow]Decision Engine[/] -> "
                "[cyan]Simulation[/] -> [white]Metrics[/] -> [green]Pilot Integration[/]"
            )
            self._rich.print(Panel(table, subtitle=flow, border_style="dim", box=_rounded_box()))
            self._rich.print()
            return
        print("Architecture: Perception -> State -> Decision -> Simulation -> Metrics -> Pilot")
        for name, role in layers:
            print(f"  {name}: {role}", file=self.stream)

    def print_step_header(self, step: int, total: int, title: str) -> None:
        self.rule(f"Step {step}/{total}  -  {title}", style="bright_cyan")

    def print_artifacts_table(self, title: str, rows: list[tuple[str, str, bool]]) -> None:
        """Rows: (label, path, exists)."""
        if self._rich is not None:
            from rich.panel import Panel
            from rich.table import Table

            table = Table(box=_rounded_box(), show_header=True, header_style="bold")
            table.add_column("Artifact", style="cyan")
            table.add_column("Path")
            table.add_column("Status", justify="center")
            for label, path, exists in rows:
                status = "[green]ready[/]" if exists else "[red]missing[/]"
                table.add_row(label, path, status)
            self._rich.print(Panel(table, title=f"[bold]{title}[/]", border_style="blue"))
            return
        print(title, file=self.stream)
        for label, path, ok in rows:
            print(f"  {label}: {path} ({'ok' if ok else 'missing'})", file=self.stream)

    def print_comparison_summary(
        self,
        *,
        fixed: dict[str, float | int],
        adaptive: dict[str, float | int],
        deltas: dict[str, float],
    ) -> None:
        if self._rich is not None:
            from rich.panel import Panel
            from rich.table import Table

            def fmt_pct(v: float) -> str:
                sign = "+" if v >= 0 else ""
                color = "green" if v > 0 else "white"
                return f"[{color}]{sign}{v:.1f}%[/]"

            table = Table(
                title="Fixed-time vs QVET adaptive",
                box=_rounded_box(),
                border_style="green",
            )
            table.add_column("KPI", style="bold")
            table.add_column("Fixed-time", justify="right")
            table.add_column("QVET adaptive", justify="right")
            table.add_column("Change", justify="right")

            table.add_row(
                "Total waiting time",
                f"{fixed.get('total_waiting_time', 0):,.1f}",
                f"{adaptive.get('total_waiting_time', 0):,.1f}",
                fmt_pct(deltas.get("waiting_time_delta_pct", 0)),
            )
            table.add_row(
                "Avg queue length",
                f"{fixed.get('avg_queue_length', 0):,.2f}",
                f"{adaptive.get('avg_queue_length', 0):,.2f}",
                fmt_pct(deltas.get("avg_queue_delta_pct", 0)),
            )
            table.add_row(
                "Throughput (arrived)",
                f"{int(fixed.get('throughput', 0)):,}",
                f"{int(adaptive.get('throughput', 0)):,}",
                fmt_pct(deltas.get("throughput_delta_pct", 0)),
            )
            self._rich.print()
            self._rich.print(Panel(table, title="[bold white]DEMO COMPLETE  -  KPI comparison[/]"))
            self._rich.print()
            return
        print("Comparison:", file=self.stream)
        for k, v in deltas.items():
            print(f"  {k}: {v:.1f}%", file=self.stream)

    def print_setup_errors(self, errors: list[str]) -> None:
        if self._rich is not None:
            from rich.panel import Panel

            body = "\n\n".join(f"[bold red]{i + 1}.[/] {err}" for i, err in enumerate(errors))
            self._rich.print(Panel(body, title="[bold]Setup required[/]", border_style="red"))
            return
        print("Setup required:", file=self.stream)
        for i, err in enumerate(errors, 1):
            print(f"{i}. {err}", file=self.stream)

    def print_decision_replay_banner(self) -> None:
        if self._rich is not None:
            from rich.align import Align
            from rich.panel import Panel
            from rich.text import Text

            title = Text("QVET.AI Decision Engine Replay\n", style="bold white")
            title.append("Traffic state → pressure → phase selection", style="cyan")
            panel = Panel(
                Align.center(title),
                subtitle="[dim]visualization layer  -  reads simulation artifacts only[/]",
                border_style="yellow",
                box=_rounded_box(),
                padding=(1, 2),
            )
            self._rich.print()
            self._rich.print(panel)
            self._rich.print()
            return
        print("\n=== QVET.AI Decision Engine Replay ===\n", file=self.stream)

    def print_ai_decision_explanation(self, body: str) -> None:
        if self._rich is not None:
            from rich.panel import Panel

            self._rich.print(
                Panel(body.strip(), title="[bold]AI decision explanation[/]", border_style="green")
            )
            return
        print("AI decision explanation:", file=self.stream)
        print(body, file=self.stream)

    def print_decision_replay_table(self, records: list[Any]) -> None:
        """Records: DecisionRecord-like objects with required attributes."""
        if self._rich is not None:
            from rich.panel import Panel
            from rich.table import Table

            table = Table(
                title="Representative decisions (latest changes + top pressure)",
                box=_rounded_box(),
                border_style="yellow",
                show_lines=True,
            )
            table.add_column("Time", style="dim", no_wrap=True)
            table.add_column("ID", justify="right")
            table.add_column("Phase", style="cyan")
            table.add_column("Pressure", justify="right")
            table.add_column("Reason")
            table.add_column("Context", style="dim")

            for rec in records:
                t = f"~{rec.sim_time_sec:.0f}s" if rec.sim_time_sec is not None else " - "
                phase = f"{rec.phase_from}→{rec.phase_to}" if rec.phase_changed else f"hold {rec.phase_to}"
                ctx_parts = []
                if rec.network_queue is not None:
                    ctx_parts.append(f"Q={int(rec.network_queue)}")
                if rec.intersection_stopped is not None:
                    ctx_parts.append(f"appr={int(rec.intersection_stopped)}")
                table.add_row(
                    t,
                    str(rec.intersection_id),
                    phase,
                    f"{rec.pressure:.3f}",
                    rec.reason[:40] + ("…" if len(rec.reason) > 40 else ""),
                    " ".join(ctx_parts) or " - ",
                )
            self._rich.print(Panel(table, border_style="dim"))
            self._rich.print()
            return
        for rec in records:
            print(
                f"  ts={rec.intersection_id} phase {rec.phase_from}->{rec.phase_to} "
                f"p={rec.pressure:.3f} {rec.reason}",
                file=self.stream,
            )

    def print_decision_interpretations(self, records: list[Any], *, max_rows: int = 4) -> None:
        if self._rich is not None:
            from rich.panel import Panel

            lines = []
            for rec in records[:max_rows]:
                lines.append(
                    f"[bold yellow]Intersection {rec.intersection_id}[/]  -  {rec.interpretation}"
                )
            if lines:
                self._rich.print(
                    Panel(
                        "\n\n".join(lines),
                        title="[bold]Why these decisions matter[/]",
                        border_style="cyan",
                    )
                )
            return
        for rec in records[:max_rows]:
            print(f"  {rec.interpretation}", file=self.stream)

    def print_next_steps(self, steps: list[str]) -> None:
        if self._rich is not None:
            from rich.panel import Panel

            body = "\n".join(f"  [cyan]{i + 1}.[/] {s}" for i, s in enumerate(steps))
            self._rich.print(
                Panel(body, title="[bold]Next steps[/]", border_style="dim", box=_rounded_box())
            )
            return
        print("Next steps:", file=self.stream)
        for i, s in enumerate(steps, 1):
            print(f"  {i}. {s}", file=self.stream)


def _rounded_box():
    from rich import box

    return box.ROUNDED


_console: QvetConsole | None = None


def get_console(*, plain: bool | None = None, force_new: bool = False) -> QvetConsole:
    global _console
    use_plain = use_plain_console() if plain is None else plain
    if force_new or _console is None or _console.plain != use_plain:
        _console = QvetConsole(plain=use_plain)
    return _console


def reset_console() -> None:
    global _console
    _console = None
