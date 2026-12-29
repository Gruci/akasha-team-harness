"""Entry point for a direct python -m unittest command when the change needs case evidence."""

import sys

if __name__ == "__main__":
    # Run unittest as -m does. In particular, don't put akasha/code.py ahead of the standard library.
    sys.path[0] = __import__("os").getcwd()

import inspect
import json
import os
import unittest
from pathlib import Path


class ReportingResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.ran = []

    def addSuccess(self, test):
        super().addSuccess(test)
        method = getattr(type(test), getattr(test, "_testMethodName", ""), None)
        if method:
            source = inspect.getsourcefile(inspect.unwrap(method))
            if source:
                self.ran.append([str(Path(source).resolve()), f"{type(test).__name__}.{test._testMethodName}"])


class ReportingRunner(unittest.TextTestRunner):
    resultclass = ReportingResult

    def run(self, test):
        result = super().run(test)
        if result.wasSuccessful():
            Path(os.environ["AKASHA_TEST_REPORT"]).write_text(json.dumps(result.ran), encoding="utf-8")
        return result


if __name__ == "__main__":
    unittest.main(module=None, testRunner=ReportingRunner)
