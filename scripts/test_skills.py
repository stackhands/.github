#!/usr/bin/env python3
"""A sound guide passes, and a fault in another is named."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RUN = Path(__file__).resolve().parents[1] / "tools" / "skills" / "run.py"
GUIDE = """\
---
name: kit
description: Use the kit.
---

Run `scripts/kit.py`, as [the page](page.md) says.

```python
print("a block")
```

```python norun
import gone
```
"""


class Skills(unittest.TestCase):
    def check(self, guide=GUIDE, script="print('a script')\n", options=()):
        with tempfile.TemporaryDirectory() as folder:
            skill = Path(folder) / "skills" / "kit"
            (skill / "scripts").mkdir(parents=True)
            (skill / "SKILL.md").write_text(guide)
            (skill / "page.md").write_text("A page.\n")
            (skill / "scripts" / "kit.py").write_text(script)
            done = subprocess.run(
                [sys.executable, str(RUN), *options],
                cwd=folder,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
            )
        return done.returncode, done.stdout

    def test_a_sound_guide_passes(self):
        code, output = self.check()
        self.assertEqual(code, 0, output)
        self.assertIn("a block", output)
        self.assertIn("a script", output)

    def test_a_fault_in_the_text_is_named(self):
        for old, new, named in (
            ("name: kit", "name: Kit", "name 'Kit'"),
            ("description: Use the kit.\n", "", "missing 'description'"),
            ("page.md", "gone.md", "gone.md"),
            ("scripts/kit.py", "the script", "scripts/kit.py is not named"),
        ):
            with self.subTest(named):
                code, output = self.check(GUIDE.replace(old, new), options=["--no-run"])
                self.assertEqual(code, 1, output)
                self.assertIn(named, output)

    def test_an_example_that_stops_is_named(self):
        code, output = self.check(script="raise SystemExit(3)\n")
        self.assertEqual(code, 1, output)
        self.assertIn("scripts/kit.py): exit status 3", output)
