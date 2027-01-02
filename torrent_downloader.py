#!/usr/bin/env python3
"""Simple torrent downloader built on aria2."""

from __future__ import annotations

import argparse
import logging
import logging.handlers
import math
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

try:
    import aria2p
except ImportError as e:  # pragma: no cover - depends on the environment
    print(f"Missing required package: {e.name}", file=sys.stderr)
    print("\nInstall dependencies:", file=sys.stderr)
    print("   pip install -r requirements.txt", file=sys.stderr)
    print("   or", file=sys.stderr)
    print("   pip install aria2p", file=sys.stderr)
    sys.exit(1)


MIN_PORT = 1024  # aria2 rejects BitTorrent ports below this value
MAX_PORT = 65535
DEFAULT_PORT_SPAN = 10
PROGRESS_LOG_INTERVAL = 30  # seconds between progress entries in the log file
LOG_MAX_BYTES = 1_000_000
LOG_BACKUP_COUNT = 3
DEFAULT_OUTPUT_DIR = str(Path.home() / "WORK")


class DownloadError(Exception):
    """A single source failed; the remaining sources can still be processed."""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Download torrents from a magnet link or a .torrent file.",
    )
    parser.add_argument(
        "source",
        nargs="?",
        help="Magnet link, path to a .torrent file, or a directory to choose .torrent files from",
    )
    parser.add_argument(
        "-o",
        "--output",
        default=DEFAULT_OUTPUT_DIR,
        help="Destination directory for downloaded data (default: ~/WORK)",
    )
    parser.add_argument(
        "--listen-port",
        type=int,
        default=6881,
        help="BitTorrent listen port (default: 6881)",
    )
    parser.add_argument(
        "--listen-port-end",
        type=int,
        default=None,
        help="End of the BitTorrent and DHT port range (default: listen port + 10)",
    )
    parser.add_argument(
        "--rpc-port",
        type=int,
        default=0,
        help="aria2 RPC port (default: random free port)",
    )
    parser.add_argument(
        "--listen-address",
        choices=("localhost", "127.0.0.1", "0.0.0.0"),
        default="localhost",
        help="RPC listen scope: localhost or 0.0.0.0 (default: localhost)",
    )
    parser.add_argument(
        "--local-only",
        action="store_true",
        help="Shortcut for --listen-address localhost.",
    )
    parser.add_argument(
        "--public-rpc",
        action="store_true",
        help="Shortcut for --listen-address 0.0.0.0 (exposes RPC on all host interfaces).",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=120,
        help="Maximum time to wait for metadata, in seconds (default: 120)",
    )
    parser.add_argument(
        "--stall-timeout",
        type=int,
        default=600,
        help="Give up on a download that receives no data for this many seconds; "
        "0 waits forever (default: 600)",
    )
    parser.add_argument(
        "--seed",
        action="store_true",
        help="Keep the client in seeding mode after the download finishes.",
    )
    parser.add_argument(
        "--allow-overwrite",
        action="store_true",
        help="Allow overwriting an existing destination file when aria2 blocks re-downloading.",
    )
    parser.add_argument(
        "-i",
        "--interactive",
        action="store_true",
        help="Run a simple interactive mode to provide the source and options.",
    )
    parser.add_argument(
        "-f",
        "--batch-file",
        help="Text file with a list of magnet links or paths to .torrent files.",
    )
    parser.add_argument(
        "--log-file",
        default="torrent_downloader.log",
        help="Path to the log file (default: torrent_downloader.log)",
    )
    return parser


def setup_logging(log_file: str) -> Path:
    log_path = Path(log_file).expanduser().resolve()
    log_path.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[
            logging.handlers.RotatingFileHandler(
                log_path,
                maxBytes=LOG_MAX_BYTES,
                backupCount=LOG_BACKUP_COUNT,
                encoding="utf-8",
            ),
        ],
        force=True,
    )
    logging.info("Starting torrent downloader script")
    return log_path


def source_for_log(source: str) -> str:
    """Reduce a magnet link to its info hash: tracker URLs may contain a private passkey."""
    if not source.startswith("magnet:"):
        return source
    hashes = parse_qs(urlsplit(source).query).get("xt", [])
    return f"magnet:?xt={hashes[0]}" if hashes else "magnet link without an info hash"


def prompt_bool(message: str, default: bool = False) -> bool:
    suffix = "[Y/n]" if default else "[y/N]"
    try:
        answer = input(f"{message} {suffix}: ").strip().lower()
    except EOFError:
        print()
        return default
    if not answer:
        return default
    return answer in {"t", "tak", "y", "yes"}


def prompt_int(message: str, default: int) -> int:
    try:
        answer = input(f"{message} [{default}]: ").strip()
    except EOFError:
        print()
        return default
    return int(answer) if answer else default


def resolve_listen_ports(start: int, end: int | None) -> tuple[int, int]:
    if end is None:
        end = min(start + DEFAULT_PORT_SPAN, MAX_PORT)
    if not MIN_PORT <= start <= MAX_PORT or not MIN_PORT <= end <= MAX_PORT:
        print(f"Listen ports must be between {MIN_PORT} and {MAX_PORT}.", file=sys.stderr)
        raise SystemExit(2)
    if end < start:
        print("--listen-port-end must be greater than or equal to --listen-port.", file=sys.stderr)
        raise SystemExit(2)
    return start, end


def get_output_directory(default_output: str = DEFAULT_OUTPUT_DIR) -> str:
    default_path = Path(default_output).expanduser().resolve()

    print(f"Output directory [default: {default_path}]:")
    try:
        user_input = input("   (press Enter to use the default directory): ").strip()
    except EOFError:
        print()
        return str(default_path)

    if not user_input:
        return str(default_path)

    output_path = Path(user_input).expanduser().resolve()
    if not output_path.exists():
        print(f"Directory does not exist: {output_path}")
        if not prompt_bool("Create the directory?", default=False):
            print(f"Using default directory: {default_path}")
            return str(default_path)

    return str(output_path)


def find_torrent_files(directory: Path) -> list[Path]:
    """Return the .torrent files directly in the directory, without hidden ones."""
    return sorted(
        (
            path
            for path in directory.iterdir()
            if path.suffix.lower() == ".torrent" and not path.name.startswith(".") and path.is_file()
        ),
        key=lambda path: path.name.casefold(),
    )


def parse_selection(text: str, count: int) -> list[int]:
    """Turn "2", "1-3" or "1,3-4" into unique numbers between 1 and count, in the given order."""
    if text.strip().lower() in {"a", "all"}:
        return list(range(1, count + 1))

    selected: list[int] = []
    for part in re.sub(r"\s*-\s*", "-", text).replace(",", " ").split():
        match = re.fullmatch(r"([0-9]+)(?:-([0-9]+))?", part)
        if match is None:
            raise ValueError(f"Invalid selection: {part}")
        start = int(match[1])
        end = int(match[2] or start)
        if not 1 <= start <= end <= count:
            raise ValueError(f"Selection out of range 1-{count}: {part}")
        selected.extend(range(start, end + 1))
    return list(dict.fromkeys(selected))


def select_torrent_files(directory: Path) -> list[str]:
    """List the .torrent files in the directory and ask which ones to download."""
    try:
        files = find_torrent_files(directory)
    except OSError as error:
        logging.error("Cannot read directory %s: %s", directory, error)
        print(f"   Cannot read directory: {error}")
        return []
    if not files:
        print(f"   No .torrent files in: {directory}")
        return []

    print(f"   Torrent files in {directory}:")
    width = len(str(len(files)))
    for number, path in enumerate(files, start=1):
        print(f"   {number:>{width}}) {path.name}")

    while True:
        try:
            answer = input("   Select files (e.g. 1, 1-3 or 1,3; a = all; Enter = none): ").strip()
        except EOFError:
            print()
            return []
        try:
            numbers = parse_selection(answer, len(files))
        except ValueError as error:
            print(f"   {error}")
            continue
        logging.info("Selected %d of %d torrent files in %s", len(numbers), len(files), directory)
        return [str(files[number - 1]) for number in numbers]


def expand_source(source: str) -> list[str]:
    """Replace a directory with the .torrent files chosen from it."""
    if source.startswith("magnet:"):
        return [source]
    directory = Path(source).expanduser()
    return select_torrent_files(directory.resolve()) if directory.is_dir() else [source]


def collect_interactive_sources() -> list[str]:
    print("Enter magnet links, paths to .torrent files, or a directory to choose files from.")
    print("Enter one entry per line; an empty line finishes.")

    entries: list[str] = []

    while True:
        try:
            source = input(f"   Source #{len(entries) + 1}: ").strip()
        except EOFError:
            print()
            if entries:
                break
            print("   Enter at least one source")
            raise SystemExit(2) from None
        if not source:
            if entries:
                break
            print("   Enter at least one source")
            continue
        is_first = not entries
        entries.extend(expand_source(source))
        if is_first and entries:
            print("   (press Enter to finish or provide another source)")

    return entries


def interactive_args(args: argparse.Namespace, full_interactive: bool = True) -> argparse.Namespace:
    print("Torrent downloader interactive mode")
    logging.info("Started interactive mode")

    if args.output == DEFAULT_OUTPUT_DIR:
        args.output = get_output_directory(args.output)

    if not args.source and not args.batch_file:
        args.interactive_sources = collect_interactive_sources()

    if not args.allow_overwrite:
        args.allow_overwrite = prompt_bool(
            "Overwrite existing destination files if aria2 blocks resuming?",
            default=False,
        )

    if full_interactive and args.listen_port == 6881:
        args.listen_port = prompt_int("Listen port", args.listen_port)

    if full_interactive and args.timeout == 120:
        args.timeout = prompt_int("Metadata timeout in seconds", args.timeout)

    if full_interactive and not args.seed:
        args.seed = prompt_bool("Keep seeding after the download finishes?", default=False)

    return args


def resolve_sources(args: argparse.Namespace) -> list[str]:
    sources: list[str] = list(getattr(args, "interactive_sources", None) or [])

    if args.source:
        sources.extend(expand_source(args.source))

    if args.batch_file:
        batch_path = Path(args.batch_file).expanduser().resolve()
        if not batch_path.is_file():
            logging.error("Batch file not found: %s", batch_path)
            print(f"Batch file not found: {batch_path}", file=sys.stderr)
            raise SystemExit(1)

        lines = batch_path.read_text(encoding="utf-8").splitlines()
        batch_sources = [line.strip() for line in lines if line.strip() and not line.strip().startswith("#")]
        sources.extend(batch_sources)

    unique_sources: list[str] = []
    seen: set[str] = set()
    for source in sources:
        if source in seen:
            continue
        seen.add(source)
        unique_sources.append(source)

    if not unique_sources:
        logging.error("No download source was provided")
        print("You must provide a source, --interactive, or --batch-file.", file=sys.stderr)
        raise SystemExit(2)

    logging.info("Prepared %d unique sources", len(unique_sources))
    return unique_sources


def ensure_aria2() -> None:
    if shutil.which("aria2c"):
        return

    logging.error("aria2c program not found")
    print(
        "The 'aria2c' program is missing. Install dependencies: brew install aria2",
        file=sys.stderr,
    )
    raise SystemExit(1)


def find_free_port(bind_host: str) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind((bind_host, 0))
        probe.listen(1)
        return int(probe.getsockname()[1])


def can_bind_tcp_port(bind_host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        try:
            probe.bind((bind_host, port))
        except OSError:
            return False
        return True


def resolve_rpc_port(requested_port: int, listen_address: str) -> int:
    bind_host = "127.0.0.1" if listen_address in {"localhost", "127.0.0.1"} else "0.0.0.0"

    if requested_port == 0:
        random_port = find_free_port(bind_host)
        logging.info("Selected a random free RPC port: %d", random_port)
        print(f"Selected a random free RPC port: {random_port}", file=sys.stderr)
        return random_port

    if not MIN_PORT <= requested_port <= MAX_PORT:
        print(f"--rpc-port must be 0 or between {MIN_PORT} and {MAX_PORT}.", file=sys.stderr)
        raise SystemExit(2)

    if not can_bind_tcp_port(bind_host, requested_port):
        print(
            f"RPC port {requested_port} is already in use. Choose another one via --rpc-port.",
            file=sys.stderr,
        )
        raise SystemExit(1)

    return requested_port


class Aria2Runtime:
    def __init__(
        self,
        listen_port: int,
        listen_port_end: int,
        rpc_port: int,
        listen_address: str,
        output_dir: Path,
    ) -> None:
        self.listen_port = listen_port
        self.listen_port_end = listen_port_end
        self.rpc_port = rpc_port
        self.listen_address = listen_address
        self.output_dir = output_dir
        self.rpc_secret = secrets.token_hex(16)
        self.runtime_dir = tempfile.TemporaryDirectory(prefix="torrent-downloader-aria2-")
        self.client: aria2p.Client | None = None
        self.api: aria2p.API | None = None

    def write_config(self) -> Path:
        """Write the RPC secret to a private config file, so it does not appear in
        the aria2c command line (visible to every local user via ps)."""
        config_path = Path(self.runtime_dir.name) / "aria2.conf"
        descriptor = os.open(config_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as config:
            config.write(f"rpc-secret={self.rpc_secret}\n")
        return config_path

    def start(self) -> aria2p.API:
        aria2c_path = shutil.which("aria2c")
        if aria2c_path is None:
            ensure_aria2()

        rpc_listen_all = self.listen_address == "0.0.0.0"
        config_path = self.write_config()

        command = [
            aria2c_path or "aria2c",
            "--daemon=true",
            "--enable-rpc=true",
            f"--rpc-listen-all={'true' if rpc_listen_all else 'false'}",
            f"--rpc-listen-port={self.rpc_port}",
            f"--conf-path={config_path}",
            f"--dir={self.output_dir}",
            f"--listen-port={self.listen_port}-{self.listen_port_end}",
            f"--dht-listen-port={self.listen_port}-{self.listen_port_end}",
            f"--stop-with-process={os.getpid()}",
            "--max-concurrent-downloads=1",
            "--summary-interval=0",
            "--console-log-level=warn",
            "--bt-save-metadata=true",
        ]
        try:
            subprocess.run(command, check=True, capture_output=True, text=True)
        except subprocess.CalledProcessError as error:
            details = (error.stderr or error.stdout or "").strip() or f"exit status {error.returncode}"
            logging.error("Failed to start aria2c: %s", details)
            print(f"Failed to start aria2c: {details}", file=sys.stderr)
            raise SystemExit(1) from None

        self.client = aria2p.Client(host="http://localhost", port=self.rpc_port, secret=self.rpc_secret)
        self.api = aria2p.API(self.client)

        deadline = time.monotonic() + 10
        while True:
            try:
                self.client.get_version()
                break
            except Exception:
                if time.monotonic() >= deadline:
                    logging.exception("Failed to start aria2 RPC")
                    print(
                        f"Failed to start aria2 RPC on port {self.rpc_port}.",
                        file=sys.stderr,
                    )
                    raise SystemExit(1) from None
                time.sleep(0.2)

        logging.info("Started aria2 RPC on port %d", self.rpc_port)
        print(f"aria2 RPC is listening on {self.listen_address}:{self.rpc_port}")
        return self.api

    def close(self) -> None:
        if self.client is not None:
            shutdown = getattr(self.client, "shutdown", None)
            if shutdown is not None:
                try:
                    shutdown()
                except Exception:
                    logging.debug("Failed to shut down aria2 RPC", exc_info=True)
        self.runtime_dir.cleanup()


def add_download(
    api: aria2p.API,
    source: str,
    output_dir: Path,
    seed: bool,
    allow_overwrite: bool,
) -> aria2p.Download:
    options = {
        "dir": str(output_dir),
        "bt-save-metadata": "true",
    }
    if seed:
        options["seed-ratio"] = "0.0"
    else:
        options["seed-time"] = "0"
    if allow_overwrite:
        options["allow-overwrite"] = "true"

    if source.startswith("magnet:"):
        logging.info("Adding magnet link")
        return api.add_magnet(source, options=options)

    torrent_path = Path(source).expanduser().resolve()
    if not torrent_path.is_file():
        raise DownloadError(f"Torrent file not found: {torrent_path}")

    logging.info("Adding torrent file: %s", torrent_path)
    return api.add_torrent(str(torrent_path), options=options)


def fail_download(download: aria2p.Download, message: str) -> None:
    error_message = getattr(download, "error_message", "") or download.status
    if "control file(*.aria2) does not exist" in error_message:
        error_message = (
            error_message
            + " Use --allow-overwrite or delete the existing file before downloading again."
        )
    raise DownloadError(f"{message}: {error_message}")


def wait_for_metadata(download: aria2p.Download, timeout: int) -> aria2p.Download:
    started = time.monotonic()
    current = download
    while current.is_metadata:
        current.update()
        if current.followed_by:
            current = current.followed_by[0]
            current.update()
            logging.info("Torrent metadata downloaded")
            print("Metadata downloaded." + " " * 20)
            return current
        if current.has_failed or current.is_removed:
            fail_download(current, "Failed to download torrent metadata")
        if time.monotonic() - started > timeout:
            current.remove(force=True, files=False)
            raise DownloadError("Timed out waiting for torrent metadata.")
        print("Waiting for metadata...", end="\r", flush=True)
        time.sleep(1)
    return current


def format_size(size_bytes: int) -> str:
    units = ["B", "KiB", "MiB", "GiB", "TiB"]
    size = float(size_bytes)
    for unit in units:
        if size < 1024 or unit == units[-1]:
            return f"{size:.2f} {unit}"
        size /= 1024
    return f"{size_bytes} B"


def format_eta(remaining_bytes: int, speed: int) -> str:
    if speed <= 0:
        return "--:--"
    minutes, seconds = divmod(math.ceil(remaining_bytes / speed), 60)
    hours, minutes = divmod(minutes, 60)
    days, hours = divmod(hours, 24)
    if days:
        return f"{days}d {hours}h"
    if hours:
        return f"{hours}:{minutes:02d}:{seconds:02d}"
    return f"{minutes}:{seconds:02d}"


def render_bar(percent: float, width: int) -> str:
    full, empty = "█", "░"
    try:
        (full + empty).encode(sys.stdout.encoding or "utf-8")
    except UnicodeEncodeError:
        full, empty = "#", "-"
    filled = min(width, max(0, int(width * percent / 100)))
    return f"[{full * filled}{empty * (width - filled)}]"


def fit_progress_line(percent: float, fields: dict[str, str], columns: int) -> str:
    """Add a bar and drop the least important fields until the line fits in one row."""
    fields = dict(fields)
    for dropped in (None, "peers", "upload", "size", "download", "eta"):
        fields.pop(dropped, None)
        text = " | ".join(fields.values())
        for bar_width in (30, 20, 10):
            line = f"{render_bar(percent, bar_width)} {text}"
            if len(line) <= columns:
                return line
    return fields["percent"][:columns]


def print_progress(download: aria2p.Download) -> str:
    """Show the progress in the terminal and return the same data, without the bar, for the log."""
    percent = download.progress
    total = download.total_length
    remaining = total - download.completed_length
    fields = {
        "percent": f"{percent:5.1f}%",
        "size": f"{format_size(download.completed_length)}/{format_size(total)}",
        "download": f"DL {format_size(download.download_speed):>11}/s",
        "upload": f"UL {format_size(download.upload_speed):>11}/s",
        "eta": f"ETA {format_eta(remaining, download.download_speed)}",
        "peers": f"peers {download.connections}",
    }
    if total and remaining <= 0:
        del fields["eta"]

    line = " | ".join(fields.values())
    if sys.stdout.isatty():
        # The last column stays empty, because filling it makes some terminals wrap.
        columns = max(shutil.get_terminal_size().columns - 1, 1)
        print(fit_progress_line(percent, fields, columns).ljust(columns), end="\r", flush=True)
    else:
        print(line, end="\r", flush=True)
    return line


def is_waiting_for_data(download_item: aria2p.Download) -> bool:
    """Return False when aria2 is receiving data, checking files, or already has everything."""
    if download_item.download_speed > 0 or download_item.verify_integrity_pending:
        return False
    total = download_item.total_length
    return not total or download_item.completed_length < total


def download(download_item: aria2p.Download, seed: bool, stall_timeout: int = 0) -> None:
    next_log = time.monotonic()
    last_state: tuple[int, int] | None = None
    last_activity = time.monotonic()
    while True:
        download_item.update()
        if download_item.has_failed or download_item.is_removed:
            fail_download(download_item, "Download failed")

        if seed and download_item.seeder:
            logging.info("Seeding mode active")
            print("\nSeeding mode active. Press Ctrl+C to stop seeding.")
            try:
                while True:
                    download_item.update()
                    if download_item.has_failed or download_item.is_removed:
                        fail_download(download_item, "Seeding was interrupted")
                    line = print_progress(download_item)
                    if time.monotonic() >= next_log:
                        logging.info("Seeding: %s", line)
                        next_log = time.monotonic() + PROGRESS_LOG_INTERVAL
                    time.sleep(5)
            except KeyboardInterrupt:
                logging.info("Seeding stopped by the user")
                print("\nSeeding stopped.")
                # A seeding torrent keeps occupying the only aria2 download slot,
                # which would block the next source.
                download_item.remove(force=True, files=False)
                return

        line = print_progress(download_item)
        if time.monotonic() >= next_log:
            logging.info("Progress: %s", line)
            next_log = time.monotonic() + PROGRESS_LOG_INTERVAL
        if download_item.is_complete:
            break

        state = (download_item.completed_length, download_item.verified_length)
        if state != last_state or not is_waiting_for_data(download_item):
            last_state = state
            last_activity = time.monotonic()
        elif stall_timeout > 0 and time.monotonic() - last_activity >= stall_timeout:
            # clean=False keeps the *.aria2 control file, so the download can be resumed later.
            download_item.api.remove([download_item], force=True, files=False, clean=False)
            raise DownloadError(
                f"No data received for {stall_timeout} s, giving up. "
                "Run the same command again to resume."
            )
        time.sleep(1)

    final_line = print_progress(download_item)
    logging.info("Download finished: %s", final_line)
    print("\nDownload finished.")


def run_download(
    api: aria2p.API,
    source: str,
    output_dir: Path,
    timeout: int,
    stall_timeout: int,
    seed: bool,
    allow_overwrite: bool,
) -> None:
    logging.info("Starting to handle source: %s", source_for_log(source))
    download_item = add_download(api, source, output_dir, seed, allow_overwrite)
    download_item = wait_for_metadata(download_item, timeout)

    name = download_item.name or "unknown torrent"
    logging.info("Starting download: %s", name)
    print(f"Starting download: {name}")
    print(f"Destination directory: {output_dir}")
    download(download_item, seed, stall_timeout)


def run_all_downloads(
    api: aria2p.API,
    sources: list[str],
    output_dir: Path,
    timeout: int,
    stall_timeout: int,
    seed: bool,
    allow_overwrite: bool,
) -> list[str]:
    """Process every source and return the ones that failed."""
    failed: list[str] = []
    for index, source in enumerate(sources, start=1):
        if len(sources) > 1:
            print(f"\n[{index}/{len(sources)}] Source: {source}")
        try:
            run_download(api, source, output_dir, timeout, stall_timeout, seed, allow_overwrite)
        except (DownloadError, aria2p.ClientException) as error:
            logging.error("Source failed: %s: %s", source_for_log(source), error)
            print(f"\n{error}", file=sys.stderr)
            failed.append(source)

    if len(sources) > 1:
        print(f"\nSummary: {len(sources) - len(failed)} succeeded, {len(failed)} failed.")
        for source in failed:
            print(f"   Failed: {source}")
    return failed


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    if args.local_only and args.public_rpc:
        print("Cannot use --local-only and --public-rpc at the same time.", file=sys.stderr)
        raise SystemExit(2)

    if args.local_only:
        args.listen_address = "localhost"
    if args.public_rpc:
        args.listen_address = "0.0.0.0"

    if args.stall_timeout < 0:
        print("--stall-timeout must be 0 or greater.", file=sys.stderr)
        raise SystemExit(2)

    log_path = setup_logging(args.log_file)
    logging.info("Log file: %s", log_path)

    auto_interactive = not args.source and not args.batch_file

    if args.interactive or auto_interactive:
        try:
            args = interactive_args(args, full_interactive=args.interactive)
        except KeyboardInterrupt:
            logging.info("Interactive mode interrupted by the user")
            print("\nInterrupted.")
            raise SystemExit(130) from None
        except ValueError as error:
            logging.exception("Invalid value in interactive mode")
            print(f"Invalid value in interactive mode: {error}", file=sys.stderr)
            raise SystemExit(2) from error

    args.listen_port, args.listen_port_end = resolve_listen_ports(args.listen_port, args.listen_port_end)
    try:
        sources = resolve_sources(args)
    except KeyboardInterrupt:
        logging.info("Source selection interrupted by the user")
        print("\nInterrupted.")
        raise SystemExit(130) from None

    ensure_aria2()

    args.rpc_port = resolve_rpc_port(args.rpc_port, args.listen_address)

    output_dir = Path(args.output).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    logging.info("Destination directory: %s", output_dir)

    runtime = Aria2Runtime(
        args.listen_port,
        args.listen_port_end,
        args.rpc_port,
        args.listen_address,
        output_dir,
    )

    try:
        api = runtime.start()
        failed = run_all_downloads(
            api,
            sources,
            output_dir,
            args.timeout,
            args.stall_timeout,
            args.seed,
            args.allow_overwrite,
        )
    except KeyboardInterrupt:
        logging.info("Download interrupted by the user")
        print("\nDownload interrupted.")
        raise SystemExit(130) from None
    except Exception:
        logging.exception("Unexpected error during download")
        raise
    finally:
        runtime.close()

    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()