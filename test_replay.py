# Copyright (c) Meta Platforms, Inc. and affiliates.
#
# This source code is licensed under the MIT license found in the
# LICENSE file in the root directory of this source tree.

"""Exercise the same strict reader used by reviewers."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from typing import ClassVar, TYPE_CHECKING

if TYPE_CHECKING or __package__:
    from . import replay
else:
    import replay


class ReplayTest(unittest.TestCase):
    packaged_root: ClassVar[Path | None] = None

    def setUp(self) -> None:
        source = self.packaged_root or Path(__file__).absolute().parent
        self.pin = replay.digest((source / replay.MANIFEST).read_bytes())
        manifest, files = replay.snapshot(source, self.pin)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.files = files
        for name, blob in {**files, replay.MANIFEST: manifest}.items():
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(blob)
            target.chmod(0o644)
        for directory in (self.root / ".github", self.root / ".github/workflows"):
            directory.chmod(0o755)

    def repin(self, name: str, data: object) -> str:
        path = self.root / replay.MANIFEST
        manifest = replay.decode(path.read_bytes())
        blob = json.dumps(data).encode()
        (self.root / name).write_bytes(blob)
        for row in manifest["files"]:
            if row["path"] == name:
                row.update(bytes=len(blob), sha256=replay.digest(blob))
        path.write_bytes(json.dumps(manifest).encode())
        return replay.digest(path.read_bytes())

    def test_clean_replay_repeats(self) -> None:
        expected = replay.decode(self.files[replay.REFERENCE])
        self.assertEqual(replay.run(self.root, self.pin, "verify")["files"], len(replay.FILES) + 1)
        for _ in range(2):
            self.assertEqual(
                replay.run(self.root, self.pin, "replay")["output_agreement"], expected
            )
        self.assertEqual(replay.snapshot(self.root, self.pin)[1], self.files)

    def test_changed_input_fails_after_repin(self) -> None:
        obs = replay.decode(self.files[replay.INPUT])
        obs["collection_a"]["matching"] -= 500
        pin = self.repin(replay.INPUT, obs)
        replay.run(self.root, pin, "verify")
        computed = replay.summarize((self.root / replay.INPUT).read_bytes())
        self.assertNotEqual(computed["collection_a"]["agreement_percent"], "93.1")
        with self.assertRaisesRegex(ValueError, "differs from frozen reference"):
            replay.run(self.root, pin, "replay")

    def test_reference_does_not_drive_computation(self) -> None:
        expected = replay.summarize(self.files[replay.INPUT])
        oracle = replay.decode(self.files[replay.REFERENCE])
        oracle["collection_a"]["agreement_percent"] = "0.0"
        pin = self.repin(replay.REFERENCE, oracle)
        files = replay.snapshot(self.root, pin)[1]
        self.assertEqual(replay.summarize(files[replay.INPUT]), expected)
        with self.assertRaisesRegex(ValueError, "differs from frozen reference"):
            replay.run(self.root, pin, "replay")

    def test_count_schema_and_denominator(self) -> None:
        for field, value in (
            ("compared", 0),
            ("matching", True),
            ("known_episodes", -1),
        ):
            with self.subTest(field=field):
                obs = replay.decode(self.files[replay.INPUT])
                obs["collection_a"][field] = value
                with self.assertRaisesRegex(ValueError, "counts or denominator"):
                    replay.summarize(json.dumps(obs).encode())
        obs = replay.decode(self.files[replay.INPUT])
        obs["collection_a"]["unlisted"] = 0
        with self.assertRaisesRegex(ValueError, "invalid count fields"):
            replay.summarize(json.dumps(obs).encode())
        del obs["collection_b"]
        with self.assertRaisesRegex(ValueError, "collections differ"):
            replay.summarize(json.dumps(obs).encode())

    def test_one_decimal_rounding(self) -> None:
        obs = replay.decode(self.files[replay.INPUT])
        obs["collection_a"].update(compared=16, matching=1)
        obs["collection_b"].update(compared=16, matching=3)
        out = replay.summarize(json.dumps(obs).encode())
        self.assertEqual(out["collection_a"]["agreement_percent"], "6.2")
        self.assertEqual(out["collection_b"]["agreement_percent"], "18.8")

    def test_wrong_trusted_pin_and_changed_member(self) -> None:
        with self.assertRaisesRegex(ValueError, "trusted pin"):
            replay.snapshot(self.root, "0" * 64)
        (self.root / replay.INPUT).write_bytes(b"{}")
        with self.assertRaisesRegex(ValueError, "manifest mismatch"):
            replay.snapshot(self.root, self.pin)

    def test_missing_and_extra_members(self) -> None:
        for name in (
            ".git",
            "__pycache__",
            ".github/workflows/extra.yml",
            "CODE_OF_CONDUCT.md.bak",
            "CONTRIBUTING.md\n",
        ):
            with self.subTest(extra=name):
                p = self.root / name
                p.touch()
                with self.assertRaisesRegex(ValueError, "undeclared|unexpected"):
                    replay.snapshot(self.root, self.pin)
                p.unlink()
        for name in (replay.INPUT, "CODE_OF_CONDUCT.md", "CONTRIBUTING.md"):
            with self.subTest(missing=name):
                path = self.root / name
                path.unlink()
                with self.assertRaisesRegex(ValueError, "missing or undeclared"):
                    replay.snapshot(self.root, self.pin)
                path.write_bytes(self.files[name])
                path.chmod(0o644)

    def test_modes_symlinks_and_hardlinks(self) -> None:
        manifest = self.root / replay.MANIFEST
        manifest.chmod(0o755)
        with self.assertRaisesRegex(ValueError, "file type, mode"):
            replay.snapshot(self.root, self.pin)
        manifest.chmod(0o644)
        directory = self.root / ".github"
        directory.chmod(0o700)
        with self.assertRaisesRegex(ValueError, "directory mode"):
            replay.snapshot(self.root, self.pin)
        directory.chmod(0o755)
        member = self.root / replay.INPUT
        scratch = Path(self.enterContext(tempfile.TemporaryDirectory()))
        alias = scratch / "alias"
        os.link(member, alias)
        with self.assertRaisesRegex(ValueError, "link count"):
            replay.snapshot(self.root, self.pin)
        member.unlink()
        member.symlink_to(alias)
        with self.assertRaises(OSError):
            replay.snapshot(self.root, self.pin)

    def test_duplicate_keys_paths_and_traversal(self) -> None:
        with self.assertRaisesRegex(ValueError, "duplicate JSON key"):
            replay.decode(b'{"schema":1,"schema":1}')
        manifest = replay.decode((self.root / replay.MANIFEST).read_bytes())
        manifest["files"][1] = manifest["files"][0].copy()
        with self.assertRaisesRegex(ValueError, "duplicate manifest member"):
            replay.manifest_rows(json.dumps(manifest).encode())
        manifest["files"][0]["path"] = "../observations.json"
        with self.assertRaisesRegex(ValueError, "invalid or duplicate manifest member"):
            replay.manifest_rows(json.dumps(manifest).encode())
