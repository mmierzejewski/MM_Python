import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import torrent_downloader as td


class TorrentDownloaderTests(unittest.TestCase):
    def test_rpc_listens_on_localhost_by_default(self) -> None:
        args = td.build_parser().parse_args(["magnet:?xt=urn:btih:abc"])
        self.assertEqual(args.listen_address, "localhost")

    def test_public_rpc_requires_explicit_flag(self) -> None:
        args = td.build_parser().parse_args(["--public-rpc", "magnet:?xt=urn:btih:abc"])
        self.assertTrue(args.public_rpc)

    def test_rpc_secret_is_passed_in_private_config_not_command_line(self) -> None:
        with tempfile.TemporaryDirectory() as output:
            runtime = td.Aria2Runtime(6881, 6891, 6800, "localhost", Path(output))
            with patch.object(td.subprocess, "run") as mock_run, \
                    patch.object(td.aria2p, "Client"), patch.object(td.aria2p, "API"), \
                    contextlib.redirect_stdout(io.StringIO()):
                runtime.start()
                command = mock_run.call_args[0][0]
                config_path = Path(next(a for a in command if a.startswith("--conf-path=")).split("=", 1)[1])

                self.assertFalse(any(runtime.rpc_secret in argument for argument in command))
                self.assertIn("--rpc-listen-all=false", command)
                self.assertEqual(config_path.read_text(), f"rpc-secret={runtime.rpc_secret}\n")
                self.assertEqual(config_path.stat().st_mode & 0o777, 0o600)
            runtime.close()
            self.assertFalse(config_path.exists())

    def test_interactive_sources_need_no_temporary_file(self) -> None:
        args = td.build_parser().parse_args([])
        answers = iter(["magnet:?xt=urn:btih:a", "/tmp/b.torrent", ""])
        with patch("builtins.input", side_effect=lambda _: next(answers)), \
                patch.object(td.tempfile, "NamedTemporaryFile") as mock_temp, \
                contextlib.redirect_stdout(io.StringIO()):
            args.interactive_sources = td.collect_interactive_sources()
            sources = td.resolve_sources(args)

        mock_temp.assert_not_called()
        self.assertEqual(sources, ["magnet:?xt=urn:btih:a", "/tmp/b.torrent"])

    def test_interactive_sources_are_combined_with_batch_file_without_duplicates(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            batch = Path(directory) / "list.txt"
            batch.write_text("# comment\nmagnet:?xt=urn:btih:a\nmagnet:?xt=urn:btih:c\n")
            args = td.build_parser().parse_args(["--batch-file", str(batch)])
            args.interactive_sources = ["magnet:?xt=urn:btih:a"]

            sources = td.resolve_sources(args)

        self.assertEqual(sources, ["magnet:?xt=urn:btih:a", "magnet:?xt=urn:btih:c"])


if __name__ == "__main__":
    unittest.main()
