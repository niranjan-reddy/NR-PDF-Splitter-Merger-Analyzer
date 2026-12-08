"""Read-only source regressions for the upgrade path in build_windows/setup.iss.

These conservative checks target the current Pascal implementation, not an Inno
Setup interpreter. A substantially different safe implementation may require
updating the checks and reviewing its behavior separately. No installer is run.
"""

import re
import unittest
from pathlib import Path


SETUP = Path(__file__).resolve().parents[1] / "build_windows" / "setup.iss"


def procedure(source, name):
    match = re.search(
        rf"(?ims)^(?:procedure|function)\s+{name}\b.*?(?=^(?:procedure|function)\s+|\Z)",
        source,
    )
    if match is None:
        raise AssertionError(f"Procedure {name} not found")
    return re.sub(r"//[^\n]*", "", match.group())


class SetupUpgradeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = SETUP.read_text(encoding="utf-8-sig")
        cls.postinstall = procedure(source, "CurStepChanged")
        if re.search(r"(?im)^function\s+PrepareToInstall\b", source):
            cls.upgrade = procedure(source, "PrepareToInstall")
        else:
            cls.upgrade = cls.postinstall
        cls.shortcuts = procedure(source, "RecreateApplicationShortcuts")
        cls.icons = re.search(r"(?ims)^\[Icons]\s*(.*?)(?=^\[|\Z)", source).group(1)

    def test_removal_is_limited_to_explicit_upgrade_choice(self):
        self.assertRegex(self.upgrade, r"(?i)SameNames\.Count\s*=\s*0")
        self.assertRegex(self.upgrade, r"(?i)ExistingNames\.Count\s*>\s*0")
        self.assertRegex(self.upgrade, r"(?i)SelectedValueIndex\s*=\s*0")

    def test_overlapping_destination_is_not_guarded_by_equality_alone(self):
        # Equality alone misses both ancestor directions, case/relative path
        # aliases and trailing separators. A fix needs canonical, boundary-aware
        # overlap checks before either uninstaller can run.
        self.assertRegex(
            self.upgrade,
            r"(?i)(ExpandFileName|Canonicalize|Normalize|Overlap)",
            "Review the canonical, boundary-aware overlap guard in this static test",
        )
        self.assertRegex(self.upgrade, r"(?i)AddBackslash\(OldLocation\).*AddBackslash\(AppLocation\)")
        self.assertRegex(self.upgrade, r"(?i)AddBackslash\(AppLocation\).*AddBackslash\(OldLocation\)")
        self.assertIn("folders overlap", self.upgrade)

    def test_exec_never_overwrites_the_loop_index(self):
        self.assertRegex(self.upgrade, r"(?i)\bExec\s*\(")
        self.assertNotRegex(
            self.upgrade,
            r"(?is)Exec\s*\([^;]*?ewWaitUntilTerminated\s*,\s*I\s*\)",
            "Exec writes its result code into the installation loop counter",
        )

    def test_uninstaller_start_and_exit_status_are_checked(self):
        calls = re.findall(r"(?im)^\s*(?:if\s+(?:not\s+)?)?Exec\s*\([^\n]*\)", self.upgrade)
        self.assertTrue(calls, "Expected waited uninstaller calls")
        for call in calls:
            with self.subTest(call=call.strip()[-100:]):
                self.assertRegex(call, r"(?i)\bif\s+(?:not\s+)?Exec\s*\(",
                                 "Exec launch failure must be handled")
                output = re.search(r"(?i)ewWaitUntilTerminated\s*,\s*(\w+)\s*\)", call)
                self.assertIsNotNone(output, "Expected a waited process result")
                self.assertRegex(self.upgrade, rf"(?i)\b{output.group(1)}\s*(?:=|<>|!=)\s*0\b",
                                 "Nonzero uninstaller exit codes must be handled")

    def test_shortcuts_are_recreated_only_after_uninstall(self):
        calls = list(re.finditer(r"(?i)\bRecreateApplicationShortcuts\s*;", self.postinstall))
        executions = list(re.finditer(r"(?i)\bExec\s*\(", self.upgrade))
        self.assertTrue(executions, "Expected uninstaller calls")
        self.assertEqual(len(calls), 1, "Recreate shortcuts once after all uninstall attempts")
        if self.upgrade == self.postinstall:
            self.assertGreater(calls[0].start(), executions[-1].start())
        else:
            self.assertNotRegex(self.upgrade, r"(?i)\bRecreateApplicationShortcuts\s*;")
            self.assertRegex(self.postinstall, r"(?i)CurStep\s*=\s*ssPostInstall")

    def test_recreation_covers_all_selectable_shortcuts(self):
        tasks = ["startmenu", "desktopicon"]
        if self.upgrade == self.postinstall:
            tasks.append("quicklaunch")
        else:
            self.assertRegex(self.icons, r"(?im)^.*Quick Launch.*Tasks:\s*quicklaunch\b")
        for task in tasks:
            with self.subTest(task=task):
                self.assertRegex(self.shortcuts, rf"(?i)IsTaskSelected\s*\(\s*'{task}'\s*\)",
                                 f"Recreate selected {task} shortcuts after uninstall")


if __name__ == "__main__":
    unittest.main()
