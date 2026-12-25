"""Running the checker code of text questions.

A checker is Python code written by an admin (or received with a quiz from another server).
It runs with a small set of builtins, after a check of its syntax tree that rejects the usual
ways out of such a namespace (dunder names, frame and code objects, ``str.format`` attribute
lookups). The server runs it in a separate process with a time limit (``CheckerPool``), so an
endless loop fails one answer instead of stopping the server for every user.

This module is imported by the checker processes: keep its imports small.
"""

import ast
import asyncio
import logging
import math
import multiprocessing
import os
import threading
from concurrent.futures import ProcessPoolExecutor
from typing import Optional, Tuple

from testum import checker as checker_module
from testum.translations import get_translations

logger = logging.getLogger(__name__)

# Seconds one checker may run before the answer is counted as wrong
CHECKER_TIMEOUT_SECONDS = 5

# Attribute names that lead from an ordinary object to frames, code or globals
_FORBIDDEN_ATTRIBUTES = {"format", "format_map", "mro"}
_FORBIDDEN_ATTRIBUTE_PREFIXES = ("_", "gi_", "cr_", "ag_", "f_", "tb_", "co_")

_SAFE_BUILTIN_NAMES = [
    "abs", "all", "any", "bool", "chr", "dict", "enumerate", "filter", "float", "format",
    "frozenset", "int", "isinstance", "len", "list", "map", "max", "min", "ord", "pow", "range",
    "repr", "reversed", "round", "set", "slice", "sorted", "str", "sum", "tuple", "type", "zip",
]  # fmt: skip


def checker_violation(code: str) -> Optional[str]:
    """Return the forbidden name the checker uses, or None when it is allowed.

    A syntax error is not reported here (the caller compiles the code and reports it).
    """
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return None
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute):
            name = node.attr
            if name in _FORBIDDEN_ATTRIBUTES or name.startswith(_FORBIDDEN_ATTRIBUTE_PREFIXES):
                return name
        elif isinstance(node, ast.Name) and node.id.startswith("__"):
            return node.id
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            return "import"
    return None


def _safe_builtins() -> dict:
    import builtins

    safe = {name: getattr(builtins, name) for name in _SAFE_BUILTIN_NAMES}
    safe["math"] = math
    safe["__import__"] = None
    for name in checker_module.__all__:
        safe[name] = getattr(checker_module, name)
    return safe


def run_checker(code: str, user_answer: str, language: str = "uk") -> Tuple[bool, Optional[str]]:
    """Run the checker in this process: (True, None) when it raises nothing, else (False, message).

    Messages of the helper functions (to_int, distance, ...) are in `language`.
    """
    violation = checker_violation(code)
    if violation is not None:
        return (False, f"Checker uses a forbidden name: {violation}")
    try:
        exec(code, {"__builtins__": _safe_builtins()}, {"user_answer": user_answer})
        return (True, None)
    except checker_module.AnswerFormatError as e:
        return (False, get_translations(language)[e.key])
    except Exception as e:
        return (False, str(e))


def _exit_with_the_server():
    """Initializer of a checker process: end it as soon as the server process is gone.

    A killed server cannot stop its pool, and the processes would wait for work forever
    (each holds the other's end of the queue), keeping files such as the log open.
    """
    server = multiprocessing.parent_process()

    def wait():
        server.join()
        os._exit(0)

    threading.Thread(target=wait, daemon=True).start()


def _warm_up() -> bool:
    return True


class CheckerTimeout(Exception):
    """The checker ran longer than CHECKER_TIMEOUT_SECONDS."""


class CheckerPool:
    """Processes that run checkers; a checker that runs too long has its processes killed.

    The processes are started with "spawn" on every platform: they do not inherit the
    server's sockets or threads, and the same code path is used on Windows, Linux and macOS.
    """

    def __init__(self, timeout: float = CHECKER_TIMEOUT_SECONDS, max_workers: int = 2):
        self.timeout = timeout
        self.max_workers = max_workers
        self._executor: Optional[ProcessPoolExecutor] = None

    def _get_executor(self) -> ProcessPoolExecutor:
        if self._executor is None:
            self._executor = ProcessPoolExecutor(
                max_workers=self.max_workers,
                mp_context=multiprocessing.get_context("spawn"),
                initializer=_exit_with_the_server,
            )
        return self._executor

    def warm_up(self):
        """Start the processes in the background, so the first answer does not wait for them."""
        try:
            self._get_executor().submit(_warm_up)
        except Exception as e:
            logger.warning(f"Could not start the checker processes: {e}")

    async def run(self, code: str, user_answer: str, language: str = "uk") -> Tuple[bool, Optional[str]]:
        """Run the checker in a process; raises CheckerTimeout when it does not finish in time."""
        loop = asyncio.get_running_loop()
        executor = self._get_executor()
        future = loop.run_in_executor(executor, run_checker, code, user_answer, language)
        try:
            return await asyncio.wait_for(future, self.timeout)
        except asyncio.TimeoutError:
            logger.warning(f"Checker did not finish in {self.timeout} s, its processes are stopped")
            self._kill()
            raise CheckerTimeout()
        except Exception:
            # A broken pool (a process died) is replaced on the next call
            self._kill()
            raise

    def _kill(self):
        executor, self._executor = self._executor, None
        if executor is None:
            return
        # ProcessPoolExecutor cannot stop a running call: end its processes
        for process in list(getattr(executor, "_processes", {}).values()):
            try:
                process.kill()
            except Exception:
                pass
        executor.shutdown(wait=False, cancel_futures=True)

    def shutdown(self):
        self._kill()
