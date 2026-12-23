"""va: one command line for the Verdict Archive pipeline and site.

    uv run scripts/va.py steps                  # the publish steps, in order
    uv run scripts/va.py refresh                # reports → backtest → … → export → health (dry run)
    uv run scripts/va.py refresh --from backtest --to export
    uv run scripts/va.py collect [--full]       # all collectors; one failure does not stop the rest
    uv run scripts/va.py transcribe             # new PDFs → markdown (needs tools/kordoc)
    uv run scripts/va.py web                    # export, then the local dev server
    uv run scripts/va.py naver [--backtest]     # private screen: RS, industries, minute bars (needs gh login)
    uv run scripts/va.py factory study [KEY]    # strategy files in strategies/: search and judge
    uv run scripts/va.py check                  # everything CI checks

Every step is an existing script. `refresh` runs them one after another in this process (each step's
main() with its own argv), so pandas and the rest load once instead of once per step; --separate runs
each as its own process. refresh-daily.yml calls `refresh` too, so this file owns the order.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import typer

for _stream in (sys.stdout, sys.stderr):  # ✔ and ▶ do not exist in a Korean Windows console's cp949
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
app = typer.Typer(add_completion=False, no_args_is_help=True, help=__doc__.split("\n\n")[0])


@dataclass(frozen=True)
class Step:
    name: str
    script: str
    args: tuple[str, ...] = ()
    about: str = ""


# Same order as refresh-daily.yml (collect and transcribe run before, as their own commands). The first three
# are the price batch: the only steps that download quotes. Everything after reads what they stored.
STEPS = (
    Step("benchmarks", "build_benchmarks.py", (), "price batch: DCA comparison indices, month-end top-10 members"),
    Step("prices", "build_report_performance.py", ("--fetch-prices-only", "--sleep", "0.3"), "price batch: indices and report tickers"),
    Step("price-frames", "warm_prices.py", (), "price batch: indices current, derived price frames ready"),
    Step("reports", "build_report_performance.py", ("--cached-prices-only",), "parse reports, score them on stored prices"),
    Step("first-seen", "build_report_first_seen.py", (), "date each report was first held"),
    Step("backtest", "backtest_momentum.py", (), "the adopted strategies, headline, model book, paper accounts"),
    Step("ideas", "build_ideas.py", (), "what to buy at the next open, with prices to size it by"),
    Step("robustness", "build_strategy_robustness.py", (), "headline robustness scenarios"),
    Step("signals", "snapshot_signals.py", (), "freeze today's signals (append-only)"),
    Step("forward", "build_forward_record.py", (), "score published signals forward"),
    Step("stats", "build_stats.py", (), "publication-time factor statistics"),
    Step("export", "export_web.py", (), "gold → apps/web/data page models"),
    Step("health", "pipeline_health.py", ("--dry-run",), "publication gates (no Telegram, no baseline change)"),
)
# One lane per club site, all lanes at once: each site still sees one polite request at a time, and the
# manifest store (report_manifest.py) lets the lanes save side by side. Within a lane the commands run in
# order: collect_reports reads the item list the KUVIC browser collector writes.
COLLECT_LANES = (
    ("kuvic", (("collect_kuvic_browser.py",), ("collect_reports.py", "--source", "kuvic"),
               ("collect_reports.py", "--source", "kuvic-items"))),
    ("yig", (("collect_reports.py", "--source", "yig"),)),
    ("star", (("collect_reports.py", "--source", "star"),)),
    ("smic", (("collect_smic.py",),)),
    ("ewha", (("collect_ewha.py",),)),
    ("voera", (("collect_voera.py",),)),
)


def run(script: str, *args: str) -> int:
    cmd = [sys.executable, str(ROOT / "scripts" / script), *args]
    return subprocess.run(cmd, cwd=ROOT).returncode


def run_here(script: str, *args: str) -> int:
    """The script's main() in this process, as `python scripts/<script> <args>` would run it: its argv,
    its exit status, and the bronze/price-frame writes its __main__ block finishes with."""
    import importlib
    import traceback

    module = importlib.import_module(Path(script).stem)
    argv, sys.argv = sys.argv, [str(ROOT / "scripts" / script), *args]
    try:
        status = module.main()
    except SystemExit as exc:
        status = exc.code if isinstance(exc.code, int) else (0 if exc.code is None else 1)
    except Exception:  # noqa: BLE001 - reported like an uncaught exception in its own process
        traceback.print_exc()
        status = 1
    finally:
        sys.argv = argv
    from lake_prices import flush_bronze, save_price_frames
    save_price_frames()
    flush_bronze()
    sys.stdout.flush()
    return int(status or 0)


def step_index(name: str) -> int:
    names = [s.name for s in STEPS]
    if name not in names:
        raise typer.BadParameter(f"unknown step {name!r}; choose from {', '.join(names)}")
    return names.index(name)


@app.command()
def steps() -> None:
    """List the publish steps in order."""
    for i, s in enumerate(STEPS, 1):
        typer.echo(f"{i:>2}. {s.name:<11} {s.script:<30} {s.about}")


@app.command()
def refresh(
    start: str = typer.Option(STEPS[0].name, "--from", help="first step to run"),
    stop: str = typer.Option("health", "--to", help="last step to run"),
    send: bool = typer.Option(False, help="let the health check message Telegram and record its baseline"),
    separate: bool = typer.Option(False, help="run each step as its own process"),
) -> None:
    """Run the publish steps in order; stop at the first failure."""
    os.chdir(ROOT)
    first, last = step_index(start), step_index(stop)
    if first > last:
        raise typer.BadParameter("--from comes after --to")
    for s in STEPS[first:last + 1]:
        args = tuple(a for a in s.args if not (send and a == "--dry-run"))
        typer.secho(f"▶ {s.name}: {s.about}", bold=True)
        began = time.monotonic()
        code = (run if separate else run_here)(s.script, *args)
        if s.name == "export" and not code:
            code = web_contract()
        if code:
            typer.secho(f"✖ {s.name} failed (exit {code}). Resume with: va refresh --from {s.name}", fg="red", err=True)
            raise typer.Exit(code)
        typer.echo(f"  done in {time.monotonic() - began:.1f}s")
    typer.secho("✔ refresh complete", fg="green")


def _lane(name: str, commands: tuple[tuple[str, ...], ...], extra: tuple[str, ...], out: threading.Lock) -> bool:
    """Run a lane's commands in order, prefixing their output with the lane; a failure does not stop the lane."""
    ok = True
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"}
    for script, *args in commands:
        proc = subprocess.Popen([sys.executable, str(ROOT / "scripts" / script), *args, *extra], cwd=ROOT, env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
        assert proc.stdout is not None
        for line in proc.stdout:
            with out:
                print(f"[{name}] {line}", end="", flush=True)
        ok = proc.wait() == 0 and ok
    return ok


@app.command()
def collect(
    full: bool = typer.Option(False, help="walk every listing page instead of stopping at known reports"),
    failed_to: Path | None = typer.Option(None, help="write the failed lanes here, space separated (for CI)"),
) -> None:
    """Run every collector, one lane per site at the same time; a failed lane is reported, not fatal."""
    extra = ("--full",) if full else ()
    out = threading.Lock()
    began = time.monotonic()
    with ThreadPoolExecutor(len(COLLECT_LANES)) as pool:
        done = dict(zip([n for n, _ in COLLECT_LANES], pool.map(lambda lane: _lane(*lane, extra, out), COLLECT_LANES)))
    failed = [name for name, ok in done.items() if not ok]
    typer.echo(f"collected in {time.monotonic() - began:.0f}s")
    if failed_to is not None:
        failed_to.write_text(" ".join(failed), encoding="utf-8")
    if failed:
        typer.secho(f"collectors failed: {', '.join(failed)}", fg="yellow", err=True)


@app.command()
def transcribe(jobs: int = typer.Option(4, help="parallel kordoc workers")) -> None:
    """Transcribe PDFs that have no current markdown."""
    if not (ROOT / "tools" / "kordoc" / "node_modules").exists():
        typer.secho("tools/kordoc is not installed: npm ci --prefix tools/kordoc", fg="red", err=True)
        raise typer.Exit(1)
    raise typer.Exit(run("transcribe_pdfs.py", "--jobs", str(jobs)))


def npm(*args: str, cwd: Path = ROOT) -> int:
    exe = shutil.which("npm")
    if exe is None:
        typer.secho("npm not found", fg="red", err=True)
        raise typer.Exit(1)
    return subprocess.run([exe, *args], cwd=cwd).returncode


def web_contract() -> int:
    """The new page files against the site's own schemas, in half a second; the build would find out a minute later."""
    if not (ROOT / "node_modules" / "zod").exists():
        typer.echo("  web packages are not installed (npm ci): the build will check the page files")
        return 0
    return npm("run", "--silent", "check:data", "-w", "web")


@app.command()
def web(port: int = typer.Option(3000, help="dev server port")) -> None:
    """Export the page models, then start the local dev server."""
    if run("export_web.py"):
        raise typer.Exit(1)
    raise typer.Exit(npm("run", "dev", "--", "--port", str(port), cwd=ROOT / "apps" / "web"))


@app.command()
def naver(offline: bool = typer.Option(False, help="use the copies already in cache/naver"),
          backtest: bool = typer.Option(False, help="rerun the RS and industry backtests"),
          publish: bool = typer.Option(False, help="write data/gold/market for the website (then run the export step)"),
          backfill: bool = typer.Option(False, help="with --publish: rebuild the weekly history from the long daily one"),
          no_open: bool = typer.Option(False, help="write the screen without opening it")) -> None:
    """Fetch the private naver-stock database and open the private screen: RS, industries, minute bars, backtests."""
    flags = {"--offline": offline, "--backtest": backtest, "--publish": publish, "--backfill": backfill, "--no-open": no_open}
    raise typer.Exit(run("naver_data.py", *(flag for flag, on in flags.items() if on)))


@app.command()
def params() -> None:
    """Rerun every setting around the ones in use, for the overfitting page (by hand; needs cache/naver)."""
    raise typer.Exit(run("parameter_tests.py"))


@app.command()
def factory(do: str = typer.Argument(help="build, check, study, sweep, grow, try or list"), keys: list[str] = typer.Argument(None, help="strategy files in strategies/, without .toml")) -> None:
    """Strategies as files: read one, search its settings, judge it (docs/ALPHA-FACTORY.md; needs cache/naver for build)."""
    raise typer.Exit(run("alpha_factory.py", do, *(keys or [])))


@app.command()
def check() -> None:
    """Run what CI runs: pytest, web tests, lint, types, production build."""
    pytest = subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=ROOT).returncode
    results = {"pytest": pytest}
    for name in ("test", "lint", "typecheck", "build"):
        results[name] = npm("run", name)
    for name, code in results.items():
        typer.secho(f"{'✔' if code == 0 else '✖'} {name}", fg="green" if code == 0 else "red")
    if any(results.values()):
        raise typer.Exit(1)


if __name__ == "__main__":
    app()
