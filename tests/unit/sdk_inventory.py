"""Reject stale support objects and incompatible compiler versions."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from provenance import object_inventory


class Inventory(unittest.TestCase):
    def test_inventory(self):
        with tempfile.TemporaryDirectory() as scratch:
            stages = Path(scratch)
            support = stages / "support"
            support.mkdir()
            listing = stages / "sdk-objects.txt"
            listing.write_text("larc test\nhost.o\nmem.o\n", encoding="utf8")
            (support / "host.o").write_bytes(b"driver")
            with self.assertRaisesRegex(ValueError, "inventory"):
                object_inventory(support, "larc test")
            (support / "mem.o").write_bytes(b"runtime")
            good = object_inventory(support, "larc test")
            self.assertEqual(set(good), {"support/host.o", "support/mem.o"})
            (support / "mem.o").write_bytes(b"updated")
            self.assertNotEqual(good, object_inventory(support, "larc test"))
            with self.assertRaisesRegex(ValueError, "version"):
                object_inventory(support, "larc previous")
            listing.write_text("larc test\nhost.o\nhost.o\nmem.o\n", encoding="utf8")
            with self.assertRaisesRegex(ValueError, "inventory"):
                object_inventory(support, "larc test")
            listing.write_text("larc test\nhost.o\nmem.o\n", encoding="utf8")
            (support / "old.o").write_bytes(b"stale")
            with self.assertRaisesRegex(ValueError, "inventory"):
                object_inventory(support, "larc test")


if __name__ == "__main__":
    unittest.main()
