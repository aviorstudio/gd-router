#!/usr/bin/env python3
"""Disposable source and installed-tree controls; never mutate the checkout."""

import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile


ROOT = Path(__file__).resolve().parents[1]


class PackageContractTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        shutil.copytree(ROOT / "addon", self.root / "addon")
        shutil.copyfile(ROOT / "package.files", self.root / "package.files")
        self.archive = self.root / "dist/@aviorstudio_gd-router.zip"

    def build(self, succeeds=True):
        result = subprocess.run([
            "akros", "package", "--tag", "build", "--addon", "@aviorstudio_gd-router",
            "--output", "dist", "--script-uids", "true",
        ], cwd=self.root, capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode == 0, succeeds, result.stderr)
        return result.stderr

    def verify(self, installed=None):
        args = ["akros", "package", "--verify-addon", str(self.archive), "--script-uids", "true"]
        if installed is not None:
            args.extend(["--installed", str(installed)])
        digest = hashlib.sha256(self.archive.read_bytes()).hexdigest()
        self.archive.with_name("checksums.txt").write_text(f"{digest}  {self.archive.name}\n")
        subprocess.run(args, cwd=self.root, check=True, capture_output=True, text=True, timeout=15)

    def test_reproducible_known_good(self):
        self.build()
        first = self.archive.read_bytes()
        self.build()
        self.assertEqual(first, self.archive.read_bytes())

    def test_missing_uid_from_source_and_manifest_fails_then_restores(self):
        relative = "src/core/route_result.gd.uid"
        sidecar = self.root / "addon" / relative
        original = sidecar.read_bytes()
        manifest = self.root / "package.files"
        declared = manifest.read_text()
        sidecar.unlink()
        manifest.write_text(declared.replace(relative + "\n", ""))
        self.assertIn("Missing UID sidecar", self.build(False))
        sidecar.write_bytes(original)
        manifest.write_text(declared)
        self.build()

    def test_malformed_uid_fails(self):
        (self.root / "addon/src/core/route_result.gd.uid").write_text("not a UID\n")
        self.assertIn("Expected a Godot UID", self.build(False))

    def test_manifest_only_uid_removal_fails(self):
        manifest = self.root / "package.files"
        manifest.write_text(manifest.read_text().replace("src/core/route_result.gd.uid\n", ""))
        self.assertIn("files differ from package.files", self.build(False))

    def test_source_only_uid_removal_fails(self):
        (self.root / "addon/src/core/route_result.gd.uid").unlink()
        self.assertIn("files differ from package.files", self.build(False))

    def test_duplicate_uid_fails(self):
        shutil.copyfile(self.root / "addon/autoload.gd.uid", self.root / "addon/src/core/route_result.gd.uid")
        self.assertIn("Invalid or duplicate Godot UID", self.build(False))

    def test_undeclared_uid_fails(self):
        (self.root / "addon/extra.gd.uid").write_text("uid://extra\n")
        self.assertIn("files differ from package.files", self.build(False))

    def test_complete_installed_tree_controls(self):
        self.build()
        installed = self.root / "installed"
        with zipfile.ZipFile(self.archive) as archive:
            archive.extractall(installed)
        self.verify(installed)
        for relative, extra_name in (
            ("src/core/route_result.gd.uid", "generated.gd.uid"),
            ("plugin.cfg", "unexpected.cfg"),
        ):
            target = installed / relative
            original = target.read_bytes()
            for mutation in ("missing", "changed", "unexpected"):
                with self.subTest(path=relative, mutation=mutation):
                    extra = installed / extra_name
                    if mutation == "missing":
                        target.unlink()
                    elif mutation == "changed":
                        target.write_bytes(original + b"mutated\n")
                    else:
                        extra.write_text("unexpected\n")
                    with self.assertRaises(subprocess.CalledProcessError):
                        self.verify(installed)
                    target.write_bytes(original)
                    extra.unlink(missing_ok=True)
                    self.verify(installed)

    def test_archive_path_and_byte_controls(self):
        self.build()
        original = self.archive.read_bytes()
        with zipfile.ZipFile(self.archive) as archive:
            files = [(info, archive.read(info)) for info in archive.infolist()]
        for mutation in ("missing", "changed", "unexpected"):
            with self.subTest(mutation=mutation):
                with zipfile.ZipFile(self.archive, "w") as archive:
                    for info, content in files:
                        if info.filename == "plugin.cfg":
                            if mutation == "missing":
                                continue
                            if mutation == "changed":
                                content += b"mutated\n"
                        archive.writestr(info, content)
                    if mutation == "unexpected":
                        archive.writestr("unexpected.cfg", b"unexpected\n")
                with self.assertRaises(subprocess.CalledProcessError):
                    self.verify()
                self.archive.write_bytes(original)
                self.verify()


if __name__ == "__main__":
    unittest.main()
