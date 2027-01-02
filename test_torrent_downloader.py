import contextlib
import io
import logging
import socket
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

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

    def test_failed_sources_do_not_stop_the_batch(self) -> None:
        errors = [td.DownloadError("missing"), td.aria2p.ClientException(1, "corrupt"), None]
        with patch.object(td, "run_download", side_effect=errors) as mock_run, \
                contextlib.redirect_stdout(io.StringIO()) as stdout, \
                contextlib.redirect_stderr(io.StringIO()), self.assertLogs(level="ERROR"):
            failed = td.run_all_downloads(MagicMock(), ["a", "b", "c"], Path("."), 1, 1, False, False)

        self.assertEqual(mock_run.call_count, 3)
        self.assertEqual(failed, ["a", "b"])
        self.assertIn("1 succeeded, 2 failed", stdout.getvalue())

    def test_missing_torrent_file_raises_download_error(self) -> None:
        with self.assertRaises(td.DownloadError):
            td.add_download(MagicMock(), "/nonexistent/x.torrent", Path("."), False, False)

    def test_metadata_timeout_removes_download_and_raises_download_error(self) -> None:
        item = MagicMock(is_metadata=True, followed_by=[], has_failed=False, is_removed=False)
        with self.assertRaises(td.DownloadError):
            td.wait_for_metadata(item, timeout=-1)
        item.remove.assert_called_once_with(force=True, files=False)

    def test_stopping_seeding_frees_the_aria2_slot_and_keeps_files(self) -> None:
        item = MagicMock(has_failed=False, is_removed=False, seeder=True)
        with patch.object(td, "print_progress", return_value=""), \
                patch.object(td.time, "sleep", side_effect=KeyboardInterrupt), \
                contextlib.redirect_stdout(io.StringIO()):
            td.download(item, seed=True)
        item.remove.assert_called_once_with(force=True, files=False)

    def test_listen_port_range(self) -> None:
        self.assertEqual(td.resolve_listen_ports(6881, None), (6881, 6891))
        self.assertEqual(td.resolve_listen_ports(47000, None), (47000, 47010))
        self.assertEqual(td.resolve_listen_ports(65530, None), (65530, 65535))
        for start, end in ((7000, 6891), (70000, None), (80, None), (6881, 70000)):
            with self.subTest(start=start, end=end), \
                    contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as raised:
                td.resolve_listen_ports(start, end)
            self.assertEqual(raised.exception.code, 2)

    def test_prompts_use_defaults_on_end_of_input(self) -> None:
        with patch("builtins.input", side_effect=EOFError), contextlib.redirect_stdout(io.StringIO()):
            self.assertFalse(td.prompt_bool("?", default=False))
            self.assertTrue(td.prompt_bool("?", default=True))
            self.assertEqual(td.prompt_int("?", 120), 120)

    def test_aria2_startup_error_is_reported_without_traceback(self) -> None:
        with tempfile.TemporaryDirectory() as output:
            runtime = td.Aria2Runtime(6881, 6891, 6800, "localhost", Path(output))
            error = subprocess.CalledProcessError(28, ["aria2c"], stderr="bad option")
            with patch.object(td.subprocess, "run", side_effect=error), \
                    contextlib.redirect_stderr(io.StringIO()) as stderr, \
                    self.assertLogs(level="ERROR"), self.assertRaises(SystemExit) as raised:
                runtime.start()
            runtime.close()
        self.assertEqual(raised.exception.code, 1)
        self.assertIn("bad option", stderr.getvalue())

    def test_main_exits_with_1_when_a_source_failed(self) -> None:
        with tempfile.TemporaryDirectory() as output, \
                patch("sys.argv", ["td", "x.torrent", "-o", output]), \
                patch.object(td, "setup_logging"), patch.object(td, "ensure_aria2"), \
                patch.object(td, "Aria2Runtime") as mock_runtime, \
                patch.object(td, "run_all_downloads", return_value=["x.torrent"]), \
                contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as raised:
            td.main()
        self.assertEqual(raised.exception.code, 1)
        mock_runtime.return_value.close.assert_called_once_with()

    def run_stalling_download(self, stall_timeout: int, polls: int = 30, **attributes: object) -> MagicMock:
        """Poll a download with a fake clock (1 s per poll); it completes after `polls` polls."""
        values = {
            "has_failed": False, "is_removed": False, "is_complete": False, "seeder": False,
            "download_speed": 0, "verify_integrity_pending": None,
            "completed_length": 10, "verified_length": 0, "total_length": 100,
        }
        item = MagicMock(**(values | attributes))
        clock = {"now": 0}

        def sleep(seconds: int) -> None:
            clock["now"] += seconds
            item.is_complete = clock["now"] >= polls

        self.item = item
        with patch.object(td, "print_progress", return_value=""), \
                patch.object(td.time, "sleep", side_effect=sleep), \
                patch.object(td.time, "monotonic", side_effect=lambda: clock["now"]), \
                contextlib.redirect_stdout(io.StringIO()):
            td.download(item, False, stall_timeout)
        return item

    def test_stalled_download_is_abandoned_but_stays_resumable(self) -> None:
        with self.assertRaisesRegex(td.DownloadError, "No data received for 5 s"):
            self.run_stalling_download(5)
        self.item.api.remove.assert_called_once_with([self.item], force=True, files=False, clean=False)

    def test_stall_timeout_ignores_active_or_disabled_cases(self) -> None:
        cases = {
            "disabled": (0, {}),
            "receiving data": (5, {"download_speed": 1}),
            "checking files": (5, {"verify_integrity_pending": True}),
            "all data present": (5, {"completed_length": 100}),
        }
        for name, (stall_timeout, attributes) in cases.items():
            with self.subTest(name):
                self.run_stalling_download(stall_timeout, **attributes).api.remove.assert_not_called()

    def test_progress_is_logged_every_30_seconds(self) -> None:
        with self.assertLogs(level="INFO") as logs:
            self.run_stalling_download(0, polls=90)
        progress = [line for line in logs.output if "Progress:" in line]
        self.assertEqual(len(progress), 4)  # at 0, 30, 60 and 90 s

    def test_log_never_contains_magnet_trackers(self) -> None:
        magnet = "magnet:?xt=urn:btih:abc&dn=name&tr=https%3A%2F%2Ftracker%2FPASSKEY%2Fannounce"
        self.assertEqual(td.source_for_log(magnet), "magnet:?xt=urn:btih:abc")
        self.assertEqual(td.source_for_log("magnet:?tr=PASSKEY"), "magnet link without an info hash")
        self.assertEqual(td.source_for_log("/tmp/a.torrent"), "/tmp/a.torrent")

        api = MagicMock()
        api.add_magnet.side_effect = td.aria2p.ClientException(1, "rejected")
        with self.assertLogs(level="INFO") as logs, contextlib.redirect_stderr(io.StringIO()):
            failed = td.run_all_downloads(api, [magnet], Path("."), 1, 1, False, False)
        self.assertEqual(failed, [magnet])
        self.assertNotIn("PASSKEY", "\n".join(logs.output))

    def test_default_output_is_work_in_home(self) -> None:
        expected = str(Path.home() / "WORK")
        self.assertEqual(td.build_parser().parse_args([]).output, expected)
        with patch("builtins.input", return_value=""), patch("builtins.print"):
            self.assertEqual(td.get_output_directory(), str(Path(expected).resolve()))

    def test_parse_selection(self) -> None:
        cases = {
            "1": [1], "1-2": [1, 2], "1-3": [1, 2, 3], "2": [2], "2-3": [2, 3], "3": [3],
            "1,3": [1, 3], "1 3": [1, 3], "3, 1 - 2": [3, 1, 2], "1-2,2-3": [1, 2, 3],
            "a": [1, 2, 3], "": [],
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(td.parse_selection(text, 3), expected)
        for text in ("0", "4", "1-4", "3-1", "x", "1-", "-1", "1-2-3"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                td.parse_selection(text, 3)

    def test_directory_source_offers_its_torrent_files(self) -> None:
        with tempfile.TemporaryDirectory() as name:
            directory = Path(name).resolve()
            for file_name in ("b.torrent", "a.torrent", "C.TORRENT", "notes.txt", "._a.torrent"):
                (directory / file_name).touch()
            (directory / "dir.torrent").mkdir()

            # The invalid answer is asked again; the last empty answer finishes the source list.
            answers = [str(directory), "9", "1,3", "magnet:?xt=urn:btih:abc", ""]
            with patch("builtins.input", side_effect=answers), patch("builtins.print"):
                sources = td.collect_interactive_sources()
            self.assertEqual(
                sources,
                [str(directory / "a.torrent"), str(directory / "C.TORRENT"), "magnet:?xt=urn:btih:abc"],
            )

            args = td.build_parser().parse_args([name])
            with patch("builtins.input", side_effect=["2"]), patch("builtins.print"):
                self.assertEqual(td.resolve_sources(args), [str(directory / "b.torrent")])

    def test_directory_without_selection_gives_no_source(self) -> None:
        with tempfile.TemporaryDirectory() as name, patch("builtins.print"):
            self.assertEqual(td.expand_source(name), [])
            (Path(name) / "a.torrent").touch()
            for answer in ([""], EOFError):
                with self.subTest(answer=answer), patch("builtins.input", side_effect=answer):
                    self.assertEqual(td.expand_source(name), [])

    def test_log_file_is_rotated(self) -> None:
        root = logging.getLogger()
        old_handlers, old_level = root.handlers[:], root.level
        root.handlers = []
        try:
            with tempfile.TemporaryDirectory() as directory, patch.object(td, "LOG_MAX_BYTES", 200):
                log_path = td.setup_logging(str(Path(directory) / "x.log"))
                for _ in range(20):
                    logging.info("some message")
                names = sorted(path.name for path in log_path.parent.iterdir())
                root.handlers[0].close()
            self.assertEqual(names, ["x.log", "x.log.1", "x.log.2", "x.log.3"])
        finally:
            root.handlers = old_handlers
            root.setLevel(old_level)

    def test_progress_uses_the_same_units_for_size_and_speed(self) -> None:
        item = MagicMock(
            progress=50.0, download_speed=2048, upload_speed=0, connections=3,
            completed_length=1024, total_length=2048,
        )
        with contextlib.redirect_stdout(io.StringIO()):
            line = td.print_progress(item)
        self.assertIn("1.00 KiB/2.00 KiB", line)
        self.assertIn("2.00 KiB/s", line)

    def test_rpc_port_selection(self) -> None:
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertGreater(td.resolve_rpc_port(0, "localhost"), 0)
            with socket.socket() as busy:
                busy.bind(("127.0.0.1", 0))
                busy.listen(1)
                with self.assertRaises(SystemExit) as raised:
                    td.resolve_rpc_port(busy.getsockname()[1], "localhost")
            self.assertEqual(raised.exception.code, 1)
            for port in (-1, 80, 70000):
                with self.subTest(port=port), self.assertRaises(SystemExit) as raised:
                    td.resolve_rpc_port(port, "localhost")
                self.assertEqual(raised.exception.code, 2)

    def test_metadata_is_followed_by_the_real_download(self) -> None:
        real = MagicMock()
        item = MagicMock(is_metadata=True, followed_by=[real])
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertIs(td.wait_for_metadata(item, 10), real)
        real.update.assert_called_once_with()

    def test_eta_format(self) -> None:
        cases = {(100, 0): "--:--", (22, 1): "0:22", (3723, 1): "1:02:03", (183600, 1): "2d 3h", (1, 1000): "0:01"}
        for (remaining, speed), expected in cases.items():
            with self.subTest(expected):
                self.assertEqual(td.format_eta(remaining, speed), expected)

    def test_progress_bar_fill_and_ascii_fallback(self) -> None:
        with patch.object(td.sys, "stdout", MagicMock(encoding="utf-8")):
            self.assertEqual(td.render_bar(0, 4), "[░░░░]")
            self.assertEqual(td.render_bar(50, 4), "[██░░]")
            self.assertEqual(td.render_bar(99.9, 4), "[███░]")
            self.assertEqual(td.render_bar(100, 4), "[████]")
        with patch.object(td.sys, "stdout", MagicMock(encoding="ascii")):
            self.assertEqual(td.render_bar(50, 4), "[##--]")

    def test_progress_line_never_exceeds_the_terminal_width(self) -> None:
        fields = {
            "percent": " 36.0%", "size": "1000.00 MiB/1000.00 GiB", "download": "DL 1000.00 KiB/s",
            "upload": "UL 1000.00 KiB/s", "eta": "ETA 10:00:00", "peers": "peers 100",
        }
        for columns in range(1, 200):
            self.assertLessEqual(len(td.fit_progress_line(36, fields, columns)), columns)
        self.assertIn("peers", td.fit_progress_line(36, fields, 150))
        narrow = td.fit_progress_line(36, fields, 79)
        self.assertTrue(narrow.startswith("["))
        self.assertIn("ETA", narrow)


if __name__ == "__main__":
    unittest.main()
