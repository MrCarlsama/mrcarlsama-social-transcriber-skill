from __future__ import annotations

import ast
import sys
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "skills" / "mrcarlsama-social-transcriber" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from providers import xhs_provider
from providers.yt_dlp_provider import VideoInfo


class SubprocessEncodingAndXhsOgStatsTests(unittest.TestCase):
    def test_all_text_mode_subprocess_calls_use_utf8_replace(self) -> None:
        missing: list[str] = []
        for path in sorted(SCRIPTS_DIR.rglob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                func = node.func
                is_subproc = (
                    isinstance(func, ast.Attribute)
                    and isinstance(func.value, ast.Name)
                    and func.value.id == "subprocess"
                    and func.attr in {"run", "Popen"}
                )
                if not is_subproc:
                    continue
                kw = {k.arg: k.value for k in node.keywords if k.arg is not None}
                text_kw = kw.get("text") or kw.get("universal_newlines")
                if isinstance(text_kw, ast.Constant) and text_kw.value is True:
                    enc = kw.get("encoding")
                    errs = kw.get("errors")
                    enc_ok = isinstance(enc, ast.Constant) and enc.value == "utf-8"
                    err_ok = isinstance(errs, ast.Constant) and errs.value == "replace"
                    if not (enc_ok and err_ok):
                        missing.append(f"{path.relative_to(SCRIPTS_DIR)}:{node.lineno}")
        self.assertEqual(missing, [], f"Missing encoding='utf-8', errors='replace': {missing}")

    def test_parse_og_stats_extracts_xhs_meta_counts(self) -> None:
        html = """
        <html><head>
          <meta name="og:xhs:note_like" content="29">
          <meta property="og:xhs:note_collect" content="88">
          <meta name="og:xhs:note_comment" content="12">
          <meta property="og:xhs:note_share" content="5">
        </head></html>
        """
        stats = xhs_provider.parse_og_stats(html)
        self.assertEqual(
            stats,
            {
                "like_count": 29,
                "favorite_count": 88,
                "comment_count": 12,
                "share_count": 5,
            },
        )

    def test_xhs_probe_backfills_missing_stats_from_og_meta(self) -> None:
        base_info = VideoInfo(
            platform="xiaohongshu",
            video_id="note123",
            title="demo",
            url="https://www.xiaohongshu.com/explore/note123",
            webpage_url="https://www.xiaohongshu.com/explore/note123",
            duration=15.0,
            uploader="tester",
            raw={"id": "note123", "like_count": None, "comment_count": 7},
        )
        with (
            mock.patch.object(xhs_provider, "yt_probe", return_value=base_info),
            mock.patch.object(
                xhs_provider,
                "_fetch_og_stats",
                return_value={"like_count": 29, "favorite_count": 88, "comment_count": 99},
            ),
        ):
            enriched = xhs_provider.probe(base_info.url)

        self.assertEqual(enriched.raw["like_count"], 29)
        self.assertEqual(enriched.raw["favorite_count"], 88)
        # Preserve existing non-null value from yt-dlp
        self.assertEqual(enriched.raw["comment_count"], 7)


if __name__ == "__main__":
    unittest.main()
