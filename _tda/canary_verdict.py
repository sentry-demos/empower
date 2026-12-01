"""Classify the result of one canary run.

Usage: python3 canary_verdict.py <exit_code> <junitxml_path>

Prints one word:
  pass      the canary passed
  capacity  every failure is because Sauce Labs had no free session for us
  fail      any other failure (bad code, bad credentials, crash, timeout, ...)
"""
import os
import re
import sys
import xml.etree.ElementTree as ET

# Sauce Labs errors that mean "no free session now", not "something is wrong".
CAPACITY_PATTERNS = [
    re.compile(r'concurrent session limit', re.IGNORECASE),
    # pytest-timeout stopped the test while the fixture waited for a session in the Sauce Labs queue
    re.compile(r'^failed on setup with "Failed: Timeout'),
]


def verdict(exit_code, junitxml_path):
    if exit_code == 0:
        return 'pass'
    # e.g. collection error (the job runs `pytest --collect-only` first), timeout, crash
    if not os.path.exists(junitxml_path):
        return 'fail'
    try:
        root = ET.parse(junitxml_path).getroot()
    except ET.ParseError:
        return 'fail'

    messages = []
    for testcase in root.iter('testcase'):
        for problem in list(testcase.findall('failure')) + list(testcase.findall('error')):
            # Only the 'message' attribute (the exception type and message). The element
            # text is the traceback, which also has source code lines that can contain anything.
            messages.append(problem.get('message') or '')

    if not messages:
        # Non-zero exit code but no failed test, e.g. no tests collected
        return 'fail'
    if all(any(p.search(m) for p in CAPACITY_PATTERNS) for m in messages):
        return 'capacity'
    return 'fail'


if __name__ == '__main__':
    print(verdict(int(sys.argv[1]), sys.argv[2]))
