"""va: one command line for the Verdict Archive pipeline and site.

    uv run va steps                  # the publish steps, in order
    uv run va refresh                # reports → backtest → … → export → health (dry run)
    uv run va refresh --from backtest --to export
    uv run va collect [--full]       # all collectors; one failure does not stop the rest
    uv run va transcribe             # new PDFs → markdown (needs tools/kordoc)
    uv run va web                    # export, then the local dev server
    uv run va market                 # newest ranks and industries from the private naver-stock → pages (needs gh login)
    uv run va factory study [KEY]    # strategy files in strategies/: search and judge
    uv run va check                  # everything CI checks

`refresh` runs the steps one after another in this process (each module's main() with its own argv), so pandas and the
rest load once instead of once per step; --separate runs each as its own process. refresh-daily.yml calls `refresh` too,
so this file owns the order. The commands in JOBS hand their options to a module: `va factory --help` shows that module's.
"""
from __future__ import annotations

import importlib
import os
import shutil
import subprocess
import sys
import threading
import time
import traceback
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import typer

from verdict.lake import ROOT

app = typer.Typer(add_completion=False, no_args_is_help=True, help=__doc__.split("\n\n")[0])


@dataclass(frozen=True)
class Step:
    name: str
    module: str
    args: tuple[str, ...] = ()
    about: str = ""
    optional: bool = False  # when it fails, its last results stand and the refresh goes on


# Same order as refresh-daily.yml (collect and transcribe run before, as their own commands). The first three
# are the price batch: the only steps that download quotes. Everything after reads what they stored.
STEPS = (
    Step("benchmarks", "verdict.prices.benchmarks", (), "price batch: DCA comparison indices, month-end top-10 members"),
    Step("prices", "verdict.reports.build", ("--fetch-prices-only", "--sleep", "0.3"), "price batch: indices and report tickers"),
    Step("price-frames", "verdict.prices.warm", (), "price batch: indices current, derived price frames ready"),
    Step("reports", "verdict.reports.build", ("--cached-prices-only",), "parse reports, score them on stored prices"),
    Step("first-seen", "verdict.reports.first_seen", (), "date each report was first held"),
    Step("market", "verdict.market.publish", (), "ranks, industries and index lists from the private data, where it is", optional=True),
    Step("backtest", "verdict.backtest.run", (), "the adopted strategies, headline, model book, paper accounts"),
    Step("ideas", "verdict.portfolio.ideas", (), "what to buy at the next open, with prices to size it by"),
    Step("robustness", "verdict.backtest.robustness", (), "headline robustness scenarios"),
    Step("signals", "verdict.portfolio.signals", (), "freeze today's signals (append-only)"),
    Step("forward", "verdict.portfolio.forward", (), "score published signals forward"),
    Step("stats", "verdict.reports.stats", (), "publication-time factor statistics"),
    Step("export", "verdict.site.export", (), "gold → apps/web/data page models"),
    Step("health", "verdict.ops.health", ("--dry-run",), "publication gates (no Telegram, no baseline change)"),
)
# One lane per source, all lanes at once: each club's site still sees one polite request at a time, and the
# manifest store (collect/manifest.py) lets the lanes save side by side. Within a lane the commands run in
# order: `kuvic --items` reads the list the browser wrote. The market lane fetches the private naver-stock database.
COLLECT_LANES = (
    ("kuvic", (("verdict.collect.kuvic_browser",), ("verdict.collect.kuvic",), ("verdict.collect.kuvic", "--items"))),
    ("yig", (("verdict.collect.yig",),)),
    ("star", (("verdict.collect.star",),)),
    ("smic", (("verdict.collect.smic",),)),
    ("ewha", (("verdict.collect.ewha",),)),
    ("voera", (("verdict.collect.voera",),)),
    ("market", (("verdict.market.naver",),)),
)
# Commands with options of their own: name -> (module, help).
JOBS = {
    "transcribe": ("verdict.collect.transcribe", "Transcribe PDFs that have no current markdown (needs tools/kordoc)."),
    "screen": ("verdict.market.screen", "The private market data on one local page: the model book, ranks, industries, what fills would have cost."),
    "factory": ("verdict.factory.command", "Strategies as files: read one, search its settings, judge it (docs/ALPHA-FACTORY.md)."),
    "params": ("verdict.backtest.parameters", "Rerun every setting around the ones in use, for the overfitting page (by hand; needs cache/naver)."),
    "account": ("verdict.portfolio.account.command", "Funded account: start it, replay or check its records, cancel a plan (docs/FUNDED-ACCOUNT.md)."),
    "orders": ("verdict.telegram.orders", "Send the evening's order cards to Telegram; --dry-run draws them only."),
    "stops": ("verdict.telegram.stops", "Send a Telegram alert when a held share trades below its stop; --dry-run prints it."),
    "refreshed": ("verdict.telegram.refreshed", "Answer the Telegram command that started a refresh."),
    "webhook": ("verdict.telegram.webhook", "Set up the Telegram bot's webhook on Vercel."),
    "evaluate": ("verdict.reports.evaluate", "Measure a change to the parser against the hand-labelled reports."),
    "health": ("verdict.ops.health", "The publication gates on their own; --dry-run sends nothing."),
    "prune": ("verdict.ops.prune", "Delete old Vercel deployments."),
}


def run(module: str, *args: str) -> int:
    return subprocess.run([sys.executable, "-m", module, *args], cwd=ROOT).returncode


def run_here(module: str, *args: str) -> int:
    """The module's main() in this process, as `python -m <module> <args>` would run it: its argv, its exit status,
    and the bronze/price-frame writes its __main__ block finishes with."""
    found = importlib.import_module(module)
    argv, sys.argv = sys.argv, [module, *args]
    try:
        status = found.main()
    except SystemExit as exc:
        if isinstance(exc.code, str):
            print(exc.code, file=sys.stderr)
        status = exc.code if isinstance(exc.code, int) else (0 if exc.code is None else 1)
    except Exception:  # noqa: BLE001 - reported like an uncaught exception in its own process
        traceback.print_exc()
        status = 1
    finally:
        sys.argv = argv
    from verdict.prices.store import flush_bronze, save_price_frames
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
        typer.echo(f"{i:>2}. {s.name:<12} {s.module:<28} {s.about}")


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
        code = (run if separate else run_here)(s.module, *args)
        if s.name == "export" and not code:
            code = web_contract()
        if code and s.optional:
            typer.echo(f"::warning::{s.name} failed (exit {code}); its last results stand")
        elif code:
            typer.secho(f"✖ {s.name} failed (exit {code}). Resume with: va refresh --from {s.name}", fg="red", err=True)
            raise typer.Exit(code)
        typer.echo(f"  done in {time.monotonic() - began:.1f}s")
    typer.secho("✔ refresh complete", fg="green")


def _lane(name: str, commands: tuple[tuple[str, ...], ...], extra: tuple[str, ...], out: threading.Lock) -> bool:
    """Run a lane's commands in order, prefixing their output with the lane; a failure does not stop the lane."""
    ok = True
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"}
    if name != "market":  # the workflow's token reads naver-stock; no other lane needs it
        env.pop("GH_TOKEN", None)
    for module, *args in commands:
        proc = subprocess.Popen([sys.executable, "-m", module, *args, *extra], cwd=ROOT, env=env,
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
    """Run every collector, one lane per source at the same time; a failed lane is reported, not fatal."""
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


@app.command(context_settings={"allow_extra_args": True, "ignore_unknown_options": True})
def market(ctx: typer.Context, offline: bool = typer.Option(False, help="work from the copies already in cache/naver")) -> None:
    """Fetch the newest private market data and rewrite the pages that show it. --backtest and --backfill go to verdict/market/publish.py."""
    if not offline and run("verdict.market.naver"):
        raise typer.Exit(1)
    if run("verdict.market.publish", *ctx.args):
        raise typer.Exit(1)
    refresh(start="export", stop="export", send=False, separate=False)


def npm_command(*args: str) -> list[str]:
    exe = shutil.which("npm")
    if exe is None:
        typer.secho("npm not found", fg="red", err=True)
        raise typer.Exit(1)
    return [exe, *args]


def npm(*args: str, cwd: Path = ROOT) -> int:
    return subprocess.run(npm_command(*args), cwd=cwd).returncode


def web_contract() -> int:
    """The new page files against the site's own schemas, in half a second; the build would find out a minute later."""
    if not (ROOT / "node_modules" / "zod").exists():
        typer.echo("  web packages are not installed (npm ci): the build will check the page files")
        return 0
    return npm("run", "--silent", "check:data", "-w", "web")


@app.command()
def web(port: int = typer.Option(3000, help="dev server port")) -> None:
    """Export the page models, then start the local dev server."""
    if run("verdict.site.export"):
        raise typer.Exit(1)
    raise typer.Exit(npm("run", "dev", "--", "--port", str(port), cwd=ROOT / "apps" / "web"))


# What `check` runs, all lanes at once. The build empties apps/web/.next, which the type check reads, so those two take turns.
CHECK_LANES = (("pytest",), ("test",), ("ruff", "lint"), ("typecheck", "build"))


@app.command()
def check() -> None:
    """Run what CI runs, side by side: pytest, web tests, both linters, types, production build. Only a failure prints what it said."""
    python = {
        "pytest": ("pytest", "-n", "auto", "--maxprocesses", "8", "--dist", "worksteal"),  # more take longer to start than they save
        "ruff": ("ruff", "check"),
    }
    commands = {name: [sys.executable, "-m", *python[name]] if name in python else npm_command("run", name) for lane in CHECK_LANES for name in lane}
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "SKIP_TYPECHECK": "1"}  # the build need not check the types a second time
    out = threading.Lock()
    began = time.monotonic()
    failed: list[str] = []

    def run_lane(lane: tuple[str, ...]) -> None:
        for name in lane:
            start = time.monotonic()
            done = subprocess.run(commands[name], cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  text=True, encoding="utf-8", errors="replace")
            with out:
                if done.returncode:
                    typer.echo(done.stdout.strip("\n"))
                typer.secho(f"{'✖' if done.returncode else '✔'} {name} in {time.monotonic() - start:.0f}s", fg="red" if done.returncode else "green")
            if done.returncode:
                failed.append(name)

    with ThreadPoolExecutor(len(CHECK_LANES)) as pool:
        list(pool.map(run_lane, CHECK_LANES))
    typer.secho(f"✖ failed: {', '.join(failed)}" if failed else f"✔ all passed in {time.monotonic() - began:.0f}s",
                fg="red" if failed else "green")
    if failed:
        raise typer.Exit(1)


def _job(module: str) -> Callable[[typer.Context], None]:
    def command(ctx: typer.Context) -> None:
        raise typer.Exit(run(module, *ctx.args))
    return command


for _name, (_module, _about) in JOBS.items():
    app.command(_name, help=_about, add_help_option=False, context_settings={"allow_extra_args": True, "ignore_unknown_options": True})(_job(_module))


if __name__ == "__main__":
    app()
