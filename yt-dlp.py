#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Universal video downloader using yt-dlp with cookie support.

Advanced video downloader supporting YouTube, TikTok, Vimeo, Facebook and more.
Includes cookie authorization for private/restricted content.
"""

from __future__ import annotations

import io
import os
import re
import sys
import shutil
import logging
import multiprocessing
import time
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

try:
    from yt_dlp import YoutubeDL
    from yt_dlp.version import __version__ as YTDLP_VERSION
    from tqdm import tqdm
except ImportError as e:
    print(f"❌ Missing required package: {e.name}")
    print("\n📦 Install dependencies:")
    print("   pip install -r requirements.txt")
    print("   or")
    print("   pip install \"yt-dlp[default]\" tqdm")
    sys.exit(1)


MAX_FILENAME_LENGTH = 180  # Maximum length of the title part of a file name, in bytes
# The ID keeps videos with identical titles from overwriting or skipping each other.
OUTPUT_TEMPLATE = f'%(title).{MAX_FILENAME_LENGTH}B [%(id)s].%(ext)s'
# In a PyInstaller build __file__ points to a temp dir, so use the executable's location.
APP_DIR = Path(sys.executable).resolve().parent if getattr(sys, 'frozen', False) else Path(__file__).resolve().parent
LOG_FILE = APP_DIR / 'yt-dlp-downloader.log'
DEFAULT_OUTPUT_DIR = Path.home() / 'WORK'

# Whole tokens of a format ID that name a language, e.g. "hls-audio-pol".
LANGUAGE_TOKENS = {
    'pl': {'pl', 'pol', 'polish', 'polski'},
    'en': {'en', 'eng', 'english'},
}


# YouTube treats a session as logged in when it has LOGIN_INFO and one of the SAPISID cookies.
YOUTUBE_SAPISID_COOKIES = {'SAPISID', '__Secure-1PAPISID', '__Secure-3PAPISID'}

# Substrings of a format ID, note or language that mark audio description for the blind.
AUDIO_DESCRIPTION_MARKERS = (
    'audiodeskrypcja', 'audio description', 'audio-description', 'audio_description', 'audiodescription', 'descriptive',
)


class YtDlpLogger:
    """Sends yt-dlp warnings and errors to the log file."""

    def debug(self, message: str) -> None:
        """Ignores debug output, which also includes yt-dlp's own progress lines."""

    def info(self, message: str) -> None:
        """Ignores informational output."""

    def warning(self, message: str) -> None:
        logging.warning(f"yt-dlp: {message}")

    def error(self, message: str) -> None:
        logging.error(f"yt-dlp: {message}")


class ProgressBar:
    """Progress bar handling for yt-dlp downloads."""

    def __init__(self):
        self.pbar: Optional[tqdm] = None
        self.last_downloaded: int = 0

    def hook(self, d: dict) -> None:
        """Hook function called by yt-dlp during download."""
        if d['status'] == 'downloading':
            total_bytes = d.get('total_bytes') or d.get('total_bytes_estimate', 0)
            downloaded = d.get('downloaded_bytes', 0)

            if not self.pbar and total_bytes:
                self.pbar = tqdm(
                    total=total_bytes,
                    unit='B',
                    unit_scale=True,
                    desc='Downloading',
                    ascii=True,
                    ncols=80
                )
                self.last_downloaded = 0

            if self.pbar:
                increment = downloaded - self.last_downloaded
                if increment > 0:
                    self.pbar.update(increment)
                    self.last_downloaded = downloaded

        elif d['status'] == 'finished':
            if self.pbar:
                if self.pbar.total:
                    remaining = self.pbar.total - self.pbar.n
                    if remaining > 0:
                        self.pbar.update(remaining)
                self.pbar.close()
                self.pbar = None
                self.last_downloaded = 0

    def reset(self) -> None:
        """Resets the progress bar for the next download."""
        if self.pbar:
            self.pbar.close()
            self.pbar = None
        self.last_downloaded = 0


def check_dependencies() -> bool:
    """Checks whether ffmpeg is available (Python packages are checked on import)."""
    logging.info(f"yt-dlp version: {YTDLP_VERSION}")

    if shutil.which("ffmpeg"):
        return True

    print("❌ ffmpeg was not found!")
    print("\n📦 Installation:")
    print("   macOS:    brew install ffmpeg")
    print("   Ubuntu:   sudo apt install ffmpeg")
    print("   Windows:  choco install ffmpeg")
    return False


def find_cookie_file() -> Optional[Path]:
    """
    Finds a cookie file in common locations.
    """
    possible_locations = [
        Path.cwd() / 'cookies.txt',
        APP_DIR / 'cookies.txt',
        Path.home() / 'cookies.txt',
        Path.home() / 'WORK' / 'cookies.txt',
        Path.home() / 'Downloads' / 'cookies.txt',
    ]

    for location in possible_locations:
        if validate_cookie_file(location):
            logging.info(f"Found cookie file: {location}")
            return location

    return None


def validate_cookie_file(cookie_path: Path) -> bool:
    """
    Validates the format of a cookie file.
    """
    if not cookie_path.exists() or not cookie_path.is_file():
        return False

    try:
        with open(cookie_path, 'r', encoding='utf-8') as f:
            has_netscape_header = False
            has_cookie_row = False
            for line in f:
                line = line.rstrip('\r\n')
                if line in ('# Netscape HTTP Cookie File', '# HTTP Cookie File'):
                    has_netscape_header = True
                    continue
                if not line or (line.startswith('#') and not line.startswith('#HttpOnly_')):
                    continue

                fields = line.split('\t')
                if len(fields) != 7:
                    return False

                domain, include_subdomains, path, secure, expiry, _, _ = fields
                if (
                    not domain
                    or include_subdomains not in ('TRUE', 'FALSE')
                    or not path.startswith('/')
                    or secure not in ('TRUE', 'FALSE')
                    or (expiry and not expiry.isdigit())  # empty = session cookie
                ):
                    return False
                has_cookie_row = True

            return has_netscape_header or has_cookie_row
    except Exception:
        return False


def has_youtube_login(cookie_file: Path) -> bool:
    """Checks whether a valid cookie file contains unexpired YouTube login cookies."""
    names = set()
    for line in cookie_file.read_text(encoding='utf-8').splitlines():
        fields = line.removeprefix('#HttpOnly_').split('\t')
        if len(fields) != 7 or fields[0].lstrip('.') not in ('youtube.com', 'www.youtube.com'):
            continue
        expiry = int(fields[4] or 0)  # 0 = session cookie
        if expiry == 0 or expiry > time.time():
            names.add(fields[5])
    return 'LOGIN_INFO' in names and bool(names & YOUTUBE_SAPISID_COOKIES)


def is_youtube_url(url: str) -> bool:
    """Checks whether a URL points to YouTube."""
    host = urlparse(url).hostname or ''
    return any(host == domain or host.endswith('.' + domain) for domain in ('youtube.com', 'youtu.be'))


def validate_url(url: str) -> bool:
    """
    Validates whether a string is a valid URL.
    """
    url = url.strip()
    if not url:
        return False

    try:
        result = urlparse(url)
        return all([result.scheme in ['http', 'https'], result.netloc])
    except Exception:
        return False


def format_id_tokens(format_id: str) -> set[str]:
    """Splits a format ID into lowercase alphabetic tokens ("dash-audio_eng=128" -> dash, audio, eng)."""
    return {token for token in re.split(r'[^a-z]+', format_id.lower()) if token}


def guess_language(format_id: str) -> str:
    """Guesses the language from whole tokens of a format ID ('und' if unknown).

    Matching whole tokens avoids false hits such as "pl" in "sample" or
    "en" in "length"."""
    tokens = format_id_tokens(format_id)
    for language, names in LANGUAGE_TOKENS.items():
        if tokens & names:
            return language
    return 'und'


def is_no_formats_error(error_message: str) -> bool:
    """Checks whether the error means there are no formats available at the source."""
    msg = (error_message or "").lower()
    return 'no video formats found' in msg


def is_bot_check_error(error_message: str) -> bool:
    """Checks whether YouTube demands a login to confirm the user is not a bot."""
    return 'not a bot' in (error_message or "").lower()


def print_bot_check_guidance(cookie_file: Optional[Path] = None) -> None:
    """Displays guidance (in Polish) for the YouTube bot check."""
    print("\n🤖 YouTube żąda zalogowania, aby potwierdzić, że nie jesteś botem.")
    if not cookie_file:
        print("   Pobieranie odbywało się bez pliku cookies.")
    elif not has_youtube_login(cookie_file):
        print(f"   W pliku {cookie_file} nie ma ważnych cookies logowania do YouTube.")
    else:
        print("   Cookies logowania są w pliku, ale YouTube ich nie przyjął - wyeksportuj je ponownie.")
    print("\n   Co możesz zrobić:")
    print("   1) Otwórz okno incognito, zaloguj się na YouTube i w tej samej karcie")
    print("      wejdź na https://www.youtube.com/robots.txt")
    print("   2) Wyeksportuj cookies dla youtube.com rozszerzeniem przeglądarki (format Netscape)")
    print("      i od razu zamknij okno incognito")
    print(f"   3) Zapisz plik jako: {cookie_file or APP_DIR / 'cookies.txt'}")
    print("   4) W menu wybierz 3 (Change settings) i zgódź się na użycie cookies")
    print("\n   Bez logowania: wyłącz VPN, zmień sieć albo spróbuj ponownie za kilka godzin.")
    print("   Uwaga: pobieranie przez zalogowane konto może skończyć się jego blokadą.")


def print_no_formats_guidance(url: str) -> None:
    """Displays guidance for a no-formats problem on the extractor/service side."""
    print("\n⚠️  The service did not return any supported video formats.")
    print("   This is usually a problem on the yt-dlp extractor side or a change on the service side, not in your script.")
    print(f"   URL: {url}")
    print("\n   What you can do:")
    print("   1) Confirm the version: yt-dlp -U")
    print("   2) If installed via pip: pip install -U \"yt-dlp[default]\"")
    print("   3) Report the issue: https://github.com/yt-dlp/yt-dlp/issues?q=")
    print("      (attach the output of: yt-dlp -vU <URL>)")


def open_cookies(cookie_file: Path) -> io.StringIO:
    """Loads cookies into memory, because yt-dlp writes back to the cookie file it is given."""
    return io.StringIO(cookie_file.read_text(encoding='utf-8'))


def fetch_info(url: str, cookie_file: Optional[Path] = None) -> Optional[dict]:
    """
    Retrieves video or playlist information without downloading (None on error).

    Playlist entries are only listed, not analyzed one by one.
    """
    ydl_opts = {
        'quiet': True,
        'logger': YtDlpLogger(),
        'skip_download': True,
        'noplaylist': True,
        'extract_flat': 'in_playlist',
    }

    try:
        if cookie_file and validate_cookie_file(cookie_file):
            ydl_opts['cookiefile'] = open_cookies(cookie_file)

        with YoutubeDL(ydl_opts) as ydl:
            return ydl.extract_info(url, download=False)
    except Exception as e:
        error_msg = str(e)
        if is_no_formats_error(error_msg):
            logging.warning(
                f"No formats found (most likely an extractor/service issue): {error_msg}"
            )
        else:
            logging.error(f"Error retrieving information: {error_msg}")
        return None


def get_playlist_urls(info: dict) -> list[str]:
    """Returns the URLs of playlist entries (empty if this is not a playlist of links)."""
    if info.get('_type') != 'playlist':
        return []

    entries = [entry for entry in info.get('entries') or [] if entry]
    # Entries already resolved on the page have no URL of their own.
    if not all(entry.get('_type') == 'url' and entry.get('url') for entry in entries):
        return []
    return [entry['url'] for entry in entries]


def is_video_only(fmt: dict) -> bool:
    """Checks whether a format has video but no sound (what "bestvideo" selects)."""
    return fmt.get('vcodec') != 'none' and fmt.get('acodec') == 'none'


def is_audio_description(fmt: dict) -> bool:
    """Checks whether an audio format is a description track for the blind."""
    fields = ' '.join(str(fmt.get(key) or '') for key in ('format_id', 'format_note', 'language')).lower()
    # YouTube marks these tracks with a language such as "en-desc".
    return '-desc' in fields or any(marker in fields for marker in AUDIO_DESCRIPTION_MARKERS)


def get_audio_tracks(info: dict) -> list[dict]:
    """
    Lists the audio tracks that can be chosen for a video.
    """
    audio_tracks = []
    formats = info.get('formats') or []

    # A chosen track can only be merged with a video-only format. Without one
    # (built-in sound or audio-only sources) the default selection has to be used.
    if not any(is_video_only(fmt) for fmt in formats):
        logging.info("No video-only formats, audio track selection skipped")
        return []

    for fmt in formats:
        acodec = fmt.get('acodec', 'none')
        vcodec = fmt.get('vcodec', 'none')

        if acodec == 'none' or not acodec:
            continue
        if vcodec != 'none':
            continue
        if is_audio_description(fmt):
            continue

        format_id = fmt.get('format_id', '')
        format_note = fmt.get('format_note') or ''
        ext = fmt.get('ext', 'unknown')
        abr = fmt.get('abr', 0) or 0

        lang = fmt.get('language') or ''
        if not lang or lang == 'und':
            lang = guess_language(format_id)

        tokens = format_id_tokens(format_id)
        display_name = format_note
        if not display_name or display_name in ['DASH audio', 'audio only', 'm4a_dash']:
            if 'polski' in tokens:
                display_name = 'Polish'
            elif tokens & {'english', 'eng'}:
                display_name = 'English'
            else:
                lang_map = {
                    'pl': 'Polish',
                    'en': 'English',
                    'de': 'German',
                    'fr': 'French',
                    'es': 'Spanish',
                    'it': 'Italian',
                    'ru': 'Russian',
                    'uk': 'Ukrainian',
                    'und': 'Undetermined'
                }
                display_name = lang_map.get(lang, lang)

        tech_details = []
        if 'dash' in format_note.lower() or 'dash' in format_id.lower():
            tech_details.append('DASH')
        if 'm3u8' in ext or 'hls' in format_note.lower():
            tech_details.append('HLS')
        if tech_details:
            display_name = f"{display_name} ({', '.join(tech_details)})"

        audio_tracks.append({
            'language': lang,
            'language_name': display_name,
            'format_id': format_id,
            'format_note': format_note,
            'ext': ext,
            'abr': abr,
            'preference': fmt.get('language_preference') or -1,
            'filesize': fmt.get('filesize') or fmt.get('filesize_approx', 0) or 0,
        })

    # Original language first (dubbed tracks have a lower preference), then bitrate.
    audio_tracks.sort(key=lambda x: (-x['preference'], -x['abr']))
    logging.info(f"Found {len(audio_tracks)} audio tracks")
    return audio_tracks


def select_audio_track(audio_tracks: list[dict]) -> Optional[str]:
    """
    Lets the user select an audio track with detailed information.
    """
    if not audio_tracks:
        print("\nℹ️  No audio track information found.")
        print("   The default audio track will be used.\n")
        return None

    print("\n🔊 Available audio tracks:")

    for i, track in enumerate(audio_tracks, 1):
        format_id = track.get('format_id', 'unknown')
        ext = track.get('ext', 'unknown')
        abr = track.get('abr', 0) or 0
        filesize = track.get('filesize', 0)
        lang = track.get('language', 'und')
        lang_name = track.get('language_name', 'Undetermined')
        format_note = track.get('format_note', '')

        if filesize and filesize > 0:
            size_mb = filesize / (1024 * 1024)
            size_str = f"~{size_mb:.2f}MiB"
        else:
            size_str = "?MiB"

        bitrate_str = f"{abr}kbps" if abr > 0 else "?kbps"

        print(f"   {i}. {format_id:20} {ext:4} {size_str:>12} {bitrate_str:>8} [{lang}] {lang_name} {format_note}")

    while True:
        choice = input(f"\n   Choice 1-{len(audio_tracks)} [1]: ").strip() or "1"

        try:
            idx = int(choice)
            if 1 <= idx <= len(audio_tracks):
                selected = audio_tracks[idx - 1]
                print(f"   ✅ Selected: {selected['format_id']} - {selected['language_name']} "
                      f"({selected['ext']}, {selected.get('abr', 0)}kbps)\n")
                logging.info(f"Selected audio track: {selected['format_id']}")
                return selected['format_id']
            else:
                print(f"   ⚠️  Invalid choice. Enter a number from 1 to {len(audio_tracks)}")
        except ValueError:
            print("   ⚠️  Invalid input. Enter a number.")


def get_saved_files(info: dict) -> list[str]:
    """Returns the final paths of downloaded files, including those of playlist entries."""
    if info.get('_type') == 'playlist':
        return [path for entry in info.get('entries') or [] if entry for path in get_saved_files(entry)]
    return [item['filepath'] for item in info.get('requested_downloads') or [] if item.get('filepath')]


def download_video(
    url: str,
    output_path: Path,
    cookie_file: Optional[Path] = None,
    audio_format_id: Optional[str] = None
) -> bool:
    """
    Downloads a video from a URL.
    """
    progress = ProgressBar()

    ydl_opts = {
        'format': 'bestvideo+bestaudio/best',
        'outtmpl': str(output_path / OUTPUT_TEMPLATE),
        'progress_hooks': [progress.hook],
        'noplaylist': True,
        'quiet': True,
        'logger': YtDlpLogger(),
        'windowsfilenames': True,
        'merge_output_format': 'mp4',
        'postprocessors': [{
            'key': 'FFmpegVideoConvertor',
            'preferedformat': 'mp4',
        }],
    }

    if audio_format_id:
        ydl_opts['format'] = f"bestvideo+{audio_format_id}"
        logging.info(f"Selected audio format: {audio_format_id}")

    print(f"📥 Downloading 🎬 Video from: {url}")
    print(f"📂 Output directory: {output_path}")
    if audio_format_id:
        print(f"🔊 Audio format: {audio_format_id}")
    if cookie_file and validate_cookie_file(cookie_file):
        print(f"🍪 Cookies: {cookie_file.name}")
    print()

    try:
        if output_path.exists() and not output_path.is_dir():
            raise NotADirectoryError(f"Output path is not a directory: {output_path}")
        output_path.mkdir(parents=True, exist_ok=True)

        if cookie_file and validate_cookie_file(cookie_file):
            ydl_opts['cookiefile'] = open_cookies(cookie_file)
            logging.info(f"Using cookie file: {cookie_file}")

        with YoutubeDL(ydl_opts) as ydl:
            logging.info(f"Starting download: {url}")
            info = ydl.extract_info(url, download=True)
            if info:
                files = get_saved_files(info)
                if not files:
                    print("\n❌ Nothing was downloaded")
                    logging.error(f"No files downloaded for {url}")
                    return False
                print()
                for filename in files:
                    print(f"✅ Saved to: {filename}")
                    logging.info(f"Download completed successfully: {filename}")
                return True
    except Exception as e:
        error_msg = str(e)
        if is_no_formats_error(error_msg):
            print_no_formats_guidance(url)
        elif is_bot_check_error(error_msg):
            print_bot_check_guidance(cookie_file)
        else:
            print(f"\n❌ Download error: {error_msg}")
        logging.error(f"Download failed for {url}: {error_msg}")
        return False
    finally:
        progress.reset()

    return False


def get_output_directory() -> Path:
    """Gets the output directory from the user, or uses the default one."""
    print(f"📂 Output directory [default: {DEFAULT_OUTPUT_DIR}]:")
    user_input = input("   (press Enter to use the default directory): ").strip()

    if user_input:
        path = Path(user_input).expanduser().resolve()
        if not path.exists():
            print(f"⚠️  Directory does not exist: {path}")
            create = input("   Create the directory? (Y/N): ").strip().lower()
            if create not in ['t', 'tak', 'y', 'yes']:
                print(f"Using the default directory: {DEFAULT_OUTPUT_DIR}")
                return DEFAULT_OUTPUT_DIR
        return path

    return DEFAULT_OUTPUT_DIR


def download_batch(
    url_audio_pairs: list[tuple[str, Optional[str]]],
    output_path: Path,
    cookie_file: Optional[Path] = None
) -> tuple[int, int]:
    """Downloads multiple videos with their corresponding audio tracks."""
    successful = 0
    failed = 0
    total = len(url_audio_pairs)

    print(f"\n📦 Batch download: {total} URL(s)\n")

    for i, (url, audio_format) in enumerate(url_audio_pairs, 1):
        print(f"\n[{i}/{total}] {'='*50}")
        if download_video(url, output_path, cookie_file, audio_format):
            successful += 1
        else:
            failed += 1

    print(f"\n{'='*60}")
    print(f"📊 Batch completed: ✅ {successful} succeeded, ❌ {failed} failed")
    print(f"{'='*60}")

    return successful, failed


def setup_logging() -> None:
    """Configures logging (once at startup)."""
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler(LOG_FILE, encoding='utf-8'),
            logging.StreamHandler(sys.stdout) if os.getenv('DEBUG') else logging.NullHandler()
        ]
    )


def setup_session() -> tuple[Optional[Path], bool, Path]:
    """
    Settings chosen once (cookies + output directory).
    Returns: (cookie_file, use_cookies, output_path)
    """
    cookie_file = find_cookie_file()
    use_cookies = False

    if cookie_file:
        print(f"\n🍪 Found cookie file: {cookie_file}")
        print("   (Useful for private videos, age-restricted content, members-only content)")
        response = input("   Use this cookie file? (Y/N) [Y]: ").strip().lower()
        use_cookies = response in ['', 't', 'tak', 'y', 'yes']
        if use_cookies:
            logging.info(f"User chose to use the cookie file: {cookie_file}")
        else:
            cookie_file = None
            logging.info("User declined to use the cookie file")
    else:
        print("\nℹ️  No cookie file found (optional - only needed for restricted content)")
        response = input("   Specify a custom path to the cookie file? (Y/N) [N]: ").strip().lower()
        if response in ['t', 'tak', 'y', 'yes']:
            custom_path = input("   Path to cookies.txt: ").strip()
            if custom_path:
                cookie_file = Path(custom_path).expanduser().resolve()
                if not validate_cookie_file(cookie_file):
                    print("   ⚠️  Invalid cookie file format, continuing without cookies")
                    cookie_file = None
                else:
                    print(f"   ✅ Cookie file valid: {cookie_file}")
                    use_cookies = True

    output_path = get_output_directory()
    return cookie_file, use_cookies, output_path


def run_download_round(cookie_file: Optional[Path], use_cookies: bool, output_path: Path) -> Optional[int]:
    """One download round (collecting URLs and downloading). Returns None if no URL was entered."""
    print("🔗 Supported: YouTube, TikTok, Vimeo, Facebook, Instagram, Twitter, etc.")
    print("📺 Quality: Always the BEST (video + audio)")
    print("🔊 Audio: Choose a track for each URL (Enter = first on the list, audio description hidden)")
    print(f"📂 Output directory: {output_path}")
    if cookie_file and use_cookies and validate_cookie_file(cookie_file):
        print(f"🍪 Cookies: {cookie_file}")
    else:
        print("🍪 Cookies: none / disabled")
    print("\n   Enter the URLs (one per line, empty line to finish or go to the menu):\n")

    url_audio_pairs: list[tuple[str, Optional[str]]] = []
    url_count = 0
    login_warning_shown = False

    while True:
        url_count += 1
        url = input(f"   URL #{url_count}: ").strip()

        if not url:
            if not url_audio_pairs:
                print("   No URLs entered")
                return None
            break

        if not validate_url(url):
            print("   ⚠️  Invalid URL, try again...")
            url_count -= 1
            continue

        if (
            use_cookies and cookie_file and not login_warning_shown
            and is_youtube_url(url) and validate_cookie_file(cookie_file) and not has_youtube_login(cookie_file)
        ):
            print("   ⚠️  Plik cookies nie zawiera ważnego logowania do YouTube (brak lub wygasło).")
            print("      Filmy prywatne i z ograniczeniami mogą się nie pobrać.")
            logging.warning(f"No valid YouTube login in the cookie file: {cookie_file}")
            login_warning_shown = True

        print("🔍 Checking the URL...")
        info = fetch_info(url, cookie_file if use_cookies else None) or {}

        playlist_urls = get_playlist_urls(info)
        if playlist_urls:
            print(f"\n📃 Playlist: {info.get('title') or url} ({len(playlist_urls)} item(s))")
            print("   The default audio track will be used for every item.")
            response = input("   Add all items? (Y/N) [N]: ").strip().lower()
            if response in ['t', 'tak', 'y', 'yes']:
                url_audio_pairs.extend((item_url, None) for item_url in playlist_urls)
                print(f"✅ Added {len(playlist_urls)} item(s) (press Enter to finish, or enter another URL)\n")
            else:
                print("   Playlist skipped\n")
                url_count -= 1
            continue

        audio_format_id = select_audio_track(get_audio_tracks(info))

        url_audio_pairs.append((url, audio_format_id))

        print(f"✅ URL #{url_count} added")
        if url_count == 1:
            print("   (press Enter to finish, or enter another URL)\n")

    logging.info(f"Starting download: {len(url_audio_pairs)} URL(s), cookies: {use_cookies}, output: {output_path}")

    if len(url_audio_pairs) == 1:
        print()
        url, audio_format = url_audio_pairs[0]
        success = download_video(
            url,
            output_path,
            cookie_file if use_cookies else None,
            audio_format
        )
        return 0 if success else 1
    else:
        _, failed = download_batch(
            url_audio_pairs,
            output_path,
            cookie_file if use_cookies else None
        )
        return 0 if failed == 0 else 1


def main() -> int:
    """Main program function (menu after each round)."""
    setup_logging()

    print("╔" + "═" * 58 + "╗")
    print("║" + " " * 21 + "VIDEO DOWNLOAD" + " " * 23 + "║")
    print("║" + " " * 25 + "(yt-dlp)" + " " * 25 + "║")
    print("╚" + "═" * 58 + "╝\n")

    if not check_dependencies():
        return 1

    cookie_file, use_cookies, output_path = setup_session()

    last_rc: int = 0

    while True:
        print()
        rc = run_download_round(cookie_file, use_cookies, output_path)
        if rc is not None:
            last_rc = rc

        print("\nWhat's next?")
        print("   1. New download")
        print("   2. Exit")
        print("   3. Change settings (cookies / output directory)")

        while (choice := input("   Choice [1]: ").strip() or "1") not in ("1", "2", "3"):
            print("   ⚠️  Invalid choice. Enter 1, 2 or 3.")

        if choice == "2":
            return last_rc
        if choice == "3":
            print("\n⚙️  Changing settings...\n")
            cookie_file, use_cookies, output_path = setup_session()


if __name__ == "__main__":
    # tqdm starts a multiprocessing helper process. In the PyInstaller build that runs this
    # executable again, and without this call it would open a second copy of the program.
    multiprocessing.freeze_support()
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n\n👋 Interrupted by user")
        sys.exit(130)
    except Exception as e:
        print(f"\n❌ Unexpected error: {e}")
        sys.exit(1)
