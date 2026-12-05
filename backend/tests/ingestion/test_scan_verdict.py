"""Pure-Python tests for the typed scan verdict (no Django, no scanner, no network)."""
import dataclasses
import unittest

from workers.parser.scan_verdict import ScanVerdict, ScanVerdictError, clamscan_args_digest

H = "a" * 64
GOOD = ["--database=/sigs", "--max-filesize=1M", "--max-scansize=1M", "--max-scantime=5000",
        "--alert-exceeds-max=yes", "--stdout", "/in/clean.pdf"]


class ScanVerdictTests(unittest.TestCase):
    def test_good_argv_digest_ignores_paths_and_order(self):
        a = clamscan_args_digest(GOOD)
        b = clamscan_args_digest(["/other/file", *reversed(GOOD[:-1])])
        b2 = clamscan_args_digest([x.replace("/sigs", "/elsewhere") for x in GOOD])
        self.assertEqual(a, b2)
        self.assertEqual(a, b)

    def test_digest_changes_with_limit_values(self):
        self.assertNotEqual(clamscan_args_digest(GOOD), clamscan_args_digest(
            [x.replace("1M", "2M") if x.startswith("--max-filesize") else x for x in GOOD]))

    def test_size_suffix_case_is_normalised(self):
        lower = [x.replace("1M", "1m") if x.startswith("--max") and "size" in x else x for x in GOOD]
        self.assertEqual(clamscan_args_digest(GOOD), clamscan_args_digest(lower))

    def test_missing_or_altered_flags_rejected(self):
        for drop in ("--alert-exceeds-max=yes", "--stdout", "--max-scantime=5000", "--database=/sigs"):
            with self.subTest(drop=drop):
                with self.assertRaises(ScanVerdictError):
                    clamscan_args_digest([x for x in GOOD if x != drop])
        with self.assertRaises(ScanVerdictError):
            clamscan_args_digest([x.replace("=yes", "=no") for x in GOOD])

    def test_extra_repeated_short_and_unknown_flags_rejected(self):
        for extra in ("--allmatch", "--quiet", "--infected", "--remove", "--move=/x", "--copy=/x", "--no-summary",
                      "-d", "-r", "--max-dir-recursion=9", "--max-filesize=1M", "--stdout", "--database=/b"):
            with self.subTest(extra=extra):
                with self.assertRaises(ScanVerdictError):
                    clamscan_args_digest([*GOOD[:-1], extra, GOOD[-1]])

    def test_bad_targets_and_values_rejected(self):
        for argv in (GOOD[:-1], [*GOOD, "/second"], [*GOOD[:-1], "relative.pdf"],
                     [x.replace("5000", "0") for x in GOOD], [x.replace("1M", "-1") for x in GOOD],
                     [x.replace("/sigs", "sigs") for x in GOOD], "not-a-list", [], None, [*GOOD[:-1], 5]):
            with self.subTest(argv=argv):
                with self.assertRaises(ScanVerdictError):
                    clamscan_args_digest(argv)

    def test_verdict_validates_fields_and_is_frozen(self):
        v = ScanVerdict.from_run(scanner_id="clamscan-alpine.v1", source_sha256=H, status="clean",
                                 definitions_sha256="b" * 64, argv=GOOD)
        self.assertTrue(v.is_clean)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            v.status = "infected"
        for kw in ({"status": "ok"}, {"status": True}, {"source_sha256": "A" * 64}, {"source_sha256": H[:-1]},
                   {"definitions_sha256": ""}, {"scan_args_sha256": None}, {"scanner_id": "a b"},
                   {"scanner_id": ""}):
            with self.subTest(kw=kw):
                base = dict(scanner_id="s", source_sha256=H, status="clean", definitions_sha256=H,
                            scan_args_sha256=H)
                base.update(kw)
                with self.assertRaises(ScanVerdictError):
                    ScanVerdict(**base)

    def test_dict_is_not_a_verdict(self):
        self.assertIsNot(type({"asset_id": "s", "sha256": H, "status": "clean"}), ScanVerdict)

    def test_from_run_rejects_bad_argv(self):
        with self.assertRaises(ScanVerdictError):
            ScanVerdict.from_run(scanner_id="s", source_sha256=H, status="clean", definitions_sha256=H,
                                 argv=[x for x in GOOD if x != "--alert-exceeds-max=yes"])

    def test_errors_are_content_free(self):
        try:
            clamscan_args_digest([*GOOD, "/SECRET-private-path"])
        except ScanVerdictError as e:
            self.assertNotIn("SECRET", str(e))


if __name__ == "__main__":
    unittest.main()
