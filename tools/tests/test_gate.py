"""The gate itself: a red check has to stop a push."""
import contextlib
import io
import os
import subprocess
import sys
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(REPO, "tools"))

import gate  # noqa: E402

GOOD, BAD = ([sys.executable, "-c", f"raise SystemExit({n})"] for n in (0, 3))


class GateTest(unittest.TestCase):
    def said(self, commands, idle):
        with contextlib.redirect_stdout(io.StringIO()):
            return gate.gate(commands, idle)

    def test_a_failing_command(self):
        for idle in (False, True):
            self.assertEqual([self.said(c, idle) for c in ([GOOD, GOOD], [BAD, GOOD], [GOOD, BAD])], [0, 3, 3])

    def test_as_the_shell_sees_it(self):
        """The whole program, on a country that does not exist."""
        self.assertNotEqual(subprocess.run([sys.executable, os.path.join(REPO, "tools", "gate.py"), "--idle", "zz"], capture_output=True).returncode, 0)


if __name__ == "__main__":
    unittest.main()
