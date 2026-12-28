"""Run the system tests without invoking a compiler, VM, package manager or ISO builder."""
from pathlib import Path
import sys
import unittest

QA = Path(__file__).resolve().parent
sys.path.insert(0, str(QA))
TESTS = (
    "test_system.DiskTests", "test_system.LayoutTests", "test_system.MaintenanceTests",
    "test_install_settings", "test_larkinstall", "test_artwork", "test_boot", "test_larkboot", "test_larkpkg", "test_workstation", "test_builder", "test_fetch", "test_local_repo", "test_larkbuild", "test_maintenance", "test_archive", "test_larkrepo",
)

if __name__ == "__main__":
    tests = unittest.defaultTestLoader.loadTestsFromNames(TESTS)
    sys.exit(not unittest.TextTestRunner(verbosity=1).run(tests).wasSuccessful())
