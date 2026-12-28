import json
import unittest
from unittest.mock import patch
from contextlib import redirect_stdout
from io import StringIO

from failrecall.__main__ import main
from failrecall.scoring import Evidence, encoder, score, summarize


class Legacy(unittest.TestCase):
    def test_optional(self):
        result = score("plain", b"test", b"", Evidence(("test",), ()))
        self.assertNotIn("raw_tokens", result.export())
        self.assertNotIn("tokens_saved", summarize([result]))

    def test_missing_extra(self):
        encoder.cache_clear()
        with patch.dict("sys.modules", {"tiktoken": None}), redirect_stdout(StringIO()) as out:
            self.assertEqual(main(["demo", "--tokens", "--json"]), 2)
            self.assertIn("tokens extra", json.loads(out.getvalue())["error"])


try:
    import tiktoken
except ImportError:
    tiktoken = None


@unittest.skipUnless(tiktoken, "requires optional tokens extra")
class Tokens(unittest.TestCase):
    def test_recorded_cases(self):
        for case, code, counts in [("log", 1, (82, 2, 1)), ("pairs", 0, (30, 4, 4))]:
            with redirect_stdout(StringIO()) as out:
                self.assertEqual(main(["demo", "--case", case, "--json", "--tokens"]), code)
            data = json.loads(out.getvalue())
            s = data["summary"]
            self.assertEqual(s["encoding"], "o200k_base")
            self.assertEqual(s["raw_tokens"], 108)
            self.assertEqual((s["filtered_tokens"], s["tests_kept"], s["diagnostics_kept"]), counts)
            self.assertEqual(s["exit_codes_compared"], 0)
            self.assertEqual(data["results"][0]["filtered_tokens"], counts[0])

    def test_count_original_and_treat_special_strings_as_text(self):
        raw = b"fail\r\n\x1b[32m<|endoftext|>\x1b[0m"
        for name in ("o200k_base", "cl100k_base"):
            result = score("demo", raw, b"", Evidence(("fail",), ()), encoding=name)
            self.assertEqual(result.raw_tokens, len(tiktoken.get_encoding(name).encode_ordinary(raw.decode())))
            self.assertEqual(summarize([result])["savings_percent"], 100)
            self.assertFalse(result.passed)

    def test_total_uses_sum_and_allows_growth(self):
        marker = Evidence(("bad",), ())
        small, large = b"bad", b"bad" + b" news" * 20
        first = score("more", small, large, marker, encoding="o200k_base")
        second = score("less", large, small, marker, encoding="o200k_base")
        self.assertLess(summarize([first])["tokens_saved"], 0)
        self.assertEqual(summarize([first, second])["savings_percent"], 0)
        self.assertTrue(first.passed)
