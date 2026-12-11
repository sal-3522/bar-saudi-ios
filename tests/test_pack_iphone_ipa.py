import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from tools.pack_iphone_ipa import FAVORITES, MAP_SOURCE, ROUTING_SOURCE, TRACK_SOURCE, pack


class PackIpaTest(unittest.TestCase):
    def test_injects_complete_private_atlas_into_unsigned_app(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            ipa, atlas, output = (base / name for name in ("base.ipa", "atlas.osf", "ready.ipa"))
            with ZipFile(ipa, "w") as archive:
                archive.writestr("Payload/BarSaudi.app/Info.plist", b"plist")
            with ZipFile(atlas, "w") as archive:
                archive.writestr(MAP_SOURCE, b"test-map")
                archive.writestr(TRACK_SOURCE, b"test-track")
                for name in FAVORITES:
                    archive.writestr(name, name.encode())

            pack(ipa, atlas, output, "2026-12-01")
            with ZipFile(output) as archive:
                prefix = "Payload/BarSaudi.app/BarSaudiOffline/"
                self.assertEqual(archive.read(prefix + "Saudi-arabia_asia_2.obf"), b"test-map")
                self.assertEqual(archive.read(prefix + TRACK_SOURCE), b"test-track")
                self.assertIn(b'routingProfile name="bar_saudi"', archive.read(prefix + ROUTING_SOURCE))
                self.assertEqual(archive.read(prefix + "map-version.txt"), b"2026-12-01\n")
                self.assertEqual(len([name for name in archive.namelist() if name.startswith(prefix + "favorites/")]), 13)

    def test_rejects_incomplete_atlas_without_creating_installable_output(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            ipa, atlas, output = (base / name for name in ("base.ipa", "atlas.osf", "ready.ipa"))
            with ZipFile(ipa, "w") as archive:
                archive.writestr("Payload/BarSaudi.app/Info.plist", b"plist")
            with ZipFile(atlas, "w") as archive:
                archive.writestr(MAP_SOURCE, b"test-map")
            with self.assertRaisesRegex(ValueError, "missing"):
                pack(ipa, atlas, output, "2026-12-01")
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
