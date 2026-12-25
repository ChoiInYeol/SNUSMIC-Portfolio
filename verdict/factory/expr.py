"""The language a signal is written in: `rank(close / delay(close, 252) - 1)`.

A formula is Python syntax read as a tree, never executed as code. Every name is a field of the panel (days by shares)
and every function below looks at the same day or earlier, so a formula cannot see ahead: windows and delays must be
positive whole numbers. Results are cached by their text, so settings that share a piece compute it once.

    delay(x, n)  change(x, n)            x n sessions ago; x over that, minus 1; sessions are those of the share's own market
    mean  std  max  min  sum (x, n)      over the last n sessions, this one included
    ema(x, n)  corr(x, y, n)
    rank(x)  zscore(x)  demean(x)        across the shares in the list that day; rank runs 0 to 1, strongest 1
    rsi(n)  atr(n)  macd(a, b, c)        of the share's own prices; macd is the histogram over the close
    where(test, a, b)  log  abs  sign
    & | ~  and comparisons               tests; an unknown value fails every test
"""
from __future__ import annotations

import ast
import functools
from collections.abc import Sequence

import numpy as np


class FormulaError(ValueError):
    pass


# ── Kernels ──────────────────────────────────────────────────────────────────

@functools.cache
def _kernels() -> dict:
    """Windows down each column, compiled on first use. A window with a missing value has no result."""
    import numba as nb

    @nb.njit(cache=True, parallel=False)
    def moments(x, n, square):
        out = np.full(x.shape, np.nan)
        for j in range(x.shape[1]):
            total, squares, good = 0.0, 0.0, 0
            for i in range(x.shape[0]):
                v = x[i, j]
                if np.isfinite(v):
                    total, squares, good = total + v, squares + v * v, good + 1
                else:
                    total, squares, good = 0.0, 0.0, 0
                if good > n:
                    old = x[i - n, j]
                    total, squares, good = total - old, squares - old * old, n
                if good == n:
                    out[i, j] = np.sqrt(max(squares / n - (total / n) ** 2, 0.0) * n / (n - 1)) if square else total / n
        return out

    @nb.njit(cache=True)
    def extreme(x, n, sign):
        out = np.full(x.shape, np.nan)
        queue = np.zeros(x.shape[0], np.int64)
        for j in range(x.shape[1]):
            head, tail, good = 0, 0, 0
            for i in range(x.shape[0]):
                v = sign * x[i, j]
                if not np.isfinite(v):
                    head, tail, good = 0, 0, 0
                    continue
                good += 1
                while tail > head and sign * x[queue[tail - 1], j] <= v:
                    tail -= 1
                queue[tail] = i
                tail += 1
                if queue[head] <= i - n:
                    head += 1
                if good >= n:
                    out[i, j] = x[queue[head], j]
        return out

    @nb.njit(cache=True)
    def ema(x, alpha, warm):
        out = np.full(x.shape, np.nan)
        for j in range(x.shape[1]):
            value, good = np.nan, 0
            for i in range(x.shape[0]):
                v = x[i, j]
                if np.isfinite(v):
                    value = v if good == 0 else value + alpha * (v - value)
                    good += 1
                    if good >= warm:
                        out[i, j] = value
                else:
                    value, good = np.nan, 0
        return out

    @nb.njit(cache=True)
    def rank(x, inside):
        out = np.full(x.shape, np.nan)
        for i in range(x.shape[0]):
            at = np.flatnonzero(inside[i] & np.isfinite(x[i]))
            if len(at) < 2:
                continue
            row = x[i, at]
            order = np.argsort(row)
            k = 0
            while k < len(at):  # ties share the lowest place, as rank(method="min")
                m = k
                while m + 1 < len(at) and row[order[m + 1]] == row[order[k]]:
                    m += 1
                for q in range(k, m + 1):
                    out[i, at[order[q]]] = k / (len(at) - 1)
                k = m + 1
        return out

    return {"moments": moments, "extreme": extreme, "ema": ema, "rank": rank}


def _window(n) -> int:
    if not isinstance(n, (int, np.integer)) or isinstance(n, bool) or n < 1:
        raise FormulaError(f"a window must be a whole number of sessions, 1 or more; got {n!r}")
    return int(n)


def _wide(x) -> np.ndarray:
    if not isinstance(x, np.ndarray):
        raise FormulaError("a window needs a field, not a number")
    return np.ascontiguousarray(x, dtype=np.float64)


def delay(x, n):
    n, x = _window(n), _wide(x)
    out = np.full(x.shape, np.nan)
    out[n:] = x[:-n] if n < len(x) else out[n:]
    return out


def _change(x, n): return _wide(x) / delay(x, n) - 1


def _mean(x, n): return _kernels()["moments"](_wide(x), _window(n), False)


def _sum(x, n): return _mean(x, n) * n


def _std(x, n):
    if _window(n) < 2:
        raise FormulaError("std needs a window of 2 or more")
    return _kernels()["moments"](_wide(x), int(n), True)


def _max(x, n): return _kernels()["extreme"](_wide(x), _window(n), 1.0)


def _min(x, n): return _kernels()["extreme"](_wide(x), _window(n), -1.0)


def _ema(x, n): return _kernels()["ema"](_wide(x), 2 / (_window(n) + 1), int(n))


def _corr(x, y, n):
    x, y = np.broadcast_arrays(_wide(x), _wide(y))
    both = np.isfinite(x) & np.isfinite(y)
    x, y = np.where(both, x, np.nan), np.where(both, y, np.nan)
    cover = _mean(x * y, n) - _mean(x, n) * _mean(y, n)
    return cover / (_std(x, n) * _std(y, n) * (n - 1) / n)


def _rsi(close, n):
    move = close - delay(close, 1)
    up = _kernels()["ema"](np.where(np.isfinite(move), np.maximum(move, 0), np.nan), 1 / _window(n), int(n))
    down = _kernels()["ema"](np.where(np.isfinite(move), np.maximum(-move, 0), np.nan), 1 / int(n), int(n))
    return 100 - 100 / (1 + up / np.where(down > 0, down, 1e-12))


def _atr(high, low, close, n):
    last = delay(close, 1)
    return _mean(np.fmax(np.fmax(high - low, np.abs(high - last)), np.abs(low - last)), n)


def _macd(close, fast, slow, signal):
    line = _ema(close, fast) - _ema(close, slow)
    return (line - _ema(line, signal)) / close


# ── Reading a formula ────────────────────────────────────────────────────────

class Formulas:
    """Evaluates formulas on one panel. `fields` maps names to days-by-shares arrays (or days by 1 for the market).

    `sessions`: for a list of two countries, the rows on which each market was open and the columns of its shares."""

    def __init__(self, fields: dict[str, np.ndarray], inside: np.ndarray, keep: int = 400, sessions: Sequence[tuple[np.ndarray, np.ndarray]] = ()):
        self.fields, self.inside, self.keep, self.sessions = fields, inside, keep, sessions
        self._done: dict[str, np.ndarray] = {}
        windows = {"delay": delay, "change": _change, "mean": _mean, "std": _std, "max": _max, "min": _min, "sum": _sum, "ema": _ema, "corr": _corr}
        own = {"rsi": (_rsi, ["close"]), "atr": (_atr, ["high", "low", "close"]), "macd": (_macd, ["close"])}
        self.functions = {
            **{name: functools.partial(self._counted, window) for name, window in windows.items()},
            **{name: lambda *n, window=window, prices=prices: self._counted(window, *(self.fields[p] for p in prices), *n) for name, (window, prices) in own.items()},
            "rank": self._rank, "zscore": self._zscore, "demean": self._demean, "where": self._where,
            "log": lambda x: np.log(np.where(x > 0, x, np.nan)), "abs": np.abs, "sign": np.sign}

    def _counted(self, window, *args):
        """`window` over the sessions of each share's own market, as on any chart: a 50-day average is one of 50 closes, though the
        list has days on which only the other market traded. Such a day keeps the value before. One column speaks of the whole
        list, by the index of its first market."""
        fields = [x for x in args if isinstance(x, np.ndarray)]
        if not self.sessions or not fields:
            return window(*args)
        shape = np.broadcast_shapes(*(x.shape for x in fields))
        out = np.full(shape, np.nan)
        for rows, columns in self.sessions if shape[1] > 1 else [(self.sessions[0][0], np.array([0]))]:
            cut = (x if not isinstance(x, np.ndarray) else x[np.ix_(rows, columns)] if x.shape[1] > 1 else x[rows] for x in args)
            last = np.searchsorted(rows, np.arange(shape[0]), side="right") - 1
            out[np.ix_(last >= 0, columns)] = window(*cut)[last[last >= 0]]
        return out

    def __call__(self, text: str) -> np.ndarray:
        try:
            tree = ast.parse(text.strip(), mode="eval").body
        except SyntaxError as problem:
            raise FormulaError(f"cannot read {text!r}: {problem.msg}") from None
        with np.errstate(all="ignore"):
            out = self._read(tree)
        if not isinstance(out, np.ndarray):
            raise FormulaError(f"{text!r} is a number, not a field")
        return out

    def test(self, text: str) -> np.ndarray:
        out = self(text)
        if out.dtype != bool:
            raise FormulaError(f"{text!r} is not a test; compare it with something")
        return out

    def _read(self, node: ast.AST):
        if isinstance(node, ast.Constant):
            if isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
                return node.value
            raise FormulaError(f"{node.value!r} is not a number")
        if isinstance(node, ast.Name):
            if node.id not in self.fields:
                raise FormulaError(f"no field named {node.id!r}; there are {', '.join(sorted(self.fields))}")
            return self.fields[node.id]
        key = ast.dump(node)
        if key in self._done:
            return self._done[key]
        out = self._apply(node)
        if isinstance(out, np.ndarray):
            if len(self._done) >= self.keep:
                self._done.pop(next(iter(self._done)))
            self._done[key] = out
        return out

    def _apply(self, node: ast.AST):
        if isinstance(node, ast.UnaryOp):
            x = self._read(node.operand)
            if isinstance(node.op, ast.USub):
                return -x
            if isinstance(node.op, (ast.Invert, ast.Not)) and isinstance(x, np.ndarray) and x.dtype == bool:
                return ~x
        elif isinstance(node, ast.BinOp):
            a, b = self._read(node.left), self._read(node.right)
            if isinstance(node.op, (ast.BitAnd, ast.BitOr)):
                if not all(isinstance(x, np.ndarray) and x.dtype == bool for x in (a, b)):
                    raise FormulaError("& and | join tests; put each comparison in brackets")
                return a & b if isinstance(node.op, ast.BitAnd) else a | b
            sums = {ast.Add: np.add, ast.Sub: np.subtract, ast.Mult: np.multiply, ast.Div: np.divide, ast.Pow: np.power}
            if type(node.op) in sums:
                return sums[type(node.op)](a, b) if isinstance(a, np.ndarray) or isinstance(b, np.ndarray) else float(sums[type(node.op)](float(a), float(b)))
        elif isinstance(node, ast.BoolOp):
            parts = [self._read(v) for v in node.values]
            if all(isinstance(x, np.ndarray) and x.dtype == bool for x in parts):
                return functools.reduce(np.logical_and if isinstance(node.op, ast.And) else np.logical_or, parts)
        elif isinstance(node, ast.Compare):
            ways = {ast.Gt: np.greater, ast.GtE: np.greater_equal, ast.Lt: np.less, ast.LtE: np.less_equal}
            values = [self._read(v) for v in (node.left, *node.comparators)]
            if all(type(op) in ways for op in node.ops):
                return functools.reduce(np.logical_and, [ways[type(op)](a, b) for op, a, b in zip(node.ops, values, values[1:])])
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and not node.keywords:
            if node.func.id not in self.functions:
                raise FormulaError(f"no function named {node.func.id!r}; there are {', '.join(sorted(self.functions))}")
            try:
                return self.functions[node.func.id](*(self._read(a) for a in node.args))
            except TypeError as problem:
                raise FormulaError(f"{node.func.id}: {problem}") from None
        raise FormulaError(f"cannot use {ast.unparse(node)!r} in a formula")

    # Across the list
    def _rank(self, x): return _kernels()["rank"](np.ascontiguousarray(np.broadcast_to(_wide(x), self.inside.shape)), self.inside)

    def _demean(self, x):
        x = np.where(self.inside, x, np.nan)
        return x - np.nanmean(x, axis=1, keepdims=True)

    def _zscore(self, x):
        x = self._demean(x)
        return x / np.nanstd(x, axis=1, keepdims=True)

    @staticmethod
    def _where(test, a, b):
        if not (isinstance(test, np.ndarray) and test.dtype == bool):
            raise FormulaError("where needs a test first")
        return np.where(test, a, b).astype(np.float64)
