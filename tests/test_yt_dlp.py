import importlib.util
from pathlib import Path

import pytest


SCRIPT_PATH = Path(__file__).resolve().parents[1] / 'yt-dlp.py'
SPEC = importlib.util.spec_from_file_location('video_downloader', SCRIPT_PATH)
video_downloader = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(video_downloader)


VIDEO_ONLY = {'format_id': 'v', 'ext': 'mp4', 'vcodec': 'avc1', 'acodec': 'none'}
MUXED = {'format_id': 'mux', 'ext': 'mp4', 'vcodec': 'avc1', 'acodec': 'mp4a.40.2'}
AUDIO = {
    'format_id': 'audio-pl',
    'format_note': None,
    'ext': 'm4a',
    'acodec': 'mp4a.40.2',
    'vcodec': 'none',
    'abr': 128,
    'language': 'pl',
}


def test_get_audio_tracks_accepts_missing_format_note():
    tracks = video_downloader.get_audio_tracks({'formats': [AUDIO, VIDEO_ONLY]})

    assert len(tracks) == 1
    assert tracks[0]['format_id'] == 'audio-pl'
    assert tracks[0]['language_name'] == 'Polish'


@pytest.mark.parametrize('formats', [[AUDIO, MUXED], [AUDIO], []])
def test_no_audio_choice_without_video_only_format(formats):
    assert video_downloader.get_audio_tracks({'formats': formats}) == []


def test_download_uses_selected_audio_without_fallback(monkeypatch, tmp_path):
    captured_options = {}

    class FakeYoutubeDL:
        def __init__(self, options):
            captured_options.update(options)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def extract_info(self, url, download=False):
            return {'id': 'video', 'requested_downloads': [{'filepath': str(tmp_path / 'video.mp4')}]}

    monkeypatch.setattr(video_downloader, 'YoutubeDL', FakeYoutubeDL)

    succeeded = video_downloader.download_video(
        'https://example.com/video',
        tmp_path,
        audio_format_id='audio-pl',
    )

    assert succeeded is True
    assert captured_options['format'] == 'bestvideo+audio-pl'


@pytest.mark.parametrize(
    'contents',
    [
        '# My notes\nnot\ta\tcookie\trow\n',
        '# Netscape HTTP Cookie File\nmalformed cookie row\n',
        'domain\tTRUE\t/path\tTRUE\tnot-an-expiry\tname\tvalue\n',
        'domain\tMAYBE\t/path\tTRUE\t123\tname\tvalue\n',
    ],
)
def test_validate_cookie_file_rejects_malformed_files(tmp_path, contents):
    cookie_file = tmp_path / 'cookies.txt'
    cookie_file.write_text(contents, encoding='utf-8')

    assert video_downloader.validate_cookie_file(cookie_file) is False


def test_validate_cookie_file_accepts_netscape_cookie_row(tmp_path):
    cookie_file = tmp_path / 'cookies.txt'
    cookie_file.write_text(
        '# Netscape HTTP Cookie File\n'
        '.example.com\tTRUE\t/\tTRUE\t1798761600\tsession\ttoken\n',
        encoding='utf-8',
    )

    assert video_downloader.validate_cookie_file(cookie_file) is True


def test_validate_cookie_file_accepts_httponly_cookie(tmp_path):
    cookie_file = tmp_path / 'cookies.txt'
    cookie_file.write_text(
        '# Netscape HTTP Cookie File\n'
        '#HttpOnly_.example.com\tTRUE\t/\tTRUE\t1798761600\tsession\ttoken\n',
        encoding='utf-8',
    )

    assert video_downloader.validate_cookie_file(cookie_file) is True

@pytest.mark.parametrize(
    ('format_id', 'expected'),
    [
        ('hls-audio-pol', 'pl'),
        ('dash-audio_pl=128000', 'pl'),
        ('audio-Polski', 'pl'),
        ('dash-audio_eng=128000', 'en'),
        ('hls-English-160', 'en'),
        ('sample-audio', 'und'),      # "pl" inside "sample"
        ('length-hls-128', 'und'),    # "en" inside "length"
        ('hls-gen-audio', 'und'),     # "en" inside "gen"
        ('140', 'und'),
    ],
)
def test_guess_language_matches_whole_tokens(format_id, expected):
    assert video_downloader.guess_language(format_id) == expected


def test_output_template_uses_max_filename_length():
    assert f'.{video_downloader.MAX_FILENAME_LENGTH}B' in video_downloader.OUTPUT_TEMPLATE


def output_name(video_id, title):
    options = {'quiet': True, 'outtmpl': video_downloader.OUTPUT_TEMPLATE, 'windowsfilenames': True}
    with video_downloader.YoutubeDL(options) as ydl:
        return ydl.prepare_filename({'id': video_id, 'title': title, 'ext': 'mp4'})


def test_same_title_gives_different_file_names():
    assert output_name('id1', 'Film') != output_name('id2', 'Film')


def test_file_name_keeps_non_ascii_title():
    assert output_name('id1', 'Zażółć gęślą jaźń') == 'Zażółć gęślą jaźń [id1].mp4'


def test_yt_dlp_warnings_are_logged(monkeypatch, tmp_path, caplog):
    captured_options = []

    class FakeYoutubeDL(video_downloader.YoutubeDL):
        def __init__(self, options):
            captured_options.append(options)
            super().__init__(options)

        def extract_info(self, url, download=False):
            self.report_warning('test warning')
            return None

    monkeypatch.setattr(video_downloader, 'YoutubeDL', FakeYoutubeDL)

    video_downloader.fetch_info('https://example.com/video')
    video_downloader.download_video('https://example.com/video', tmp_path)

    assert caplog.text.count('yt-dlp: test warning') == 2
    assert all('restrictfilenames' not in options for options in captured_options)


def test_validate_cookie_file_accepts_empty_expiry(tmp_path):
    cookie_file = tmp_path / 'cookies.txt'
    cookie_file.write_text('.example.com\tTRUE\t/\tTRUE\t\tsession\ttoken\n', encoding='utf-8')

    assert video_downloader.validate_cookie_file(cookie_file) is True


def test_cookie_file_is_used_but_not_modified(monkeypatch, tmp_path):
    cookie_file = tmp_path / 'cookies.txt'
    contents = (
        '# Netscape HTTP Cookie File\n# my note\n'
        '.example.com\tTRUE\t/\tTRUE\t4102444800\tsession\ttoken\n'
    )
    cookie_file.write_text(contents, encoding='utf-8')
    loaded = []

    class FakeYoutubeDL(video_downloader.YoutubeDL):
        def extract_info(self, url, download=False):
            loaded.append([cookie.name for cookie in self.cookiejar])
            return None

    monkeypatch.setattr(video_downloader, 'YoutubeDL', FakeYoutubeDL)
    video_downloader.fetch_info('https://example.com/video', cookie_file)
    video_downloader.download_video('https://example.com/video', tmp_path, cookie_file=cookie_file)

    assert loaded == [['session'], ['session']]
    assert cookie_file.read_text(encoding='utf-8') == contents


PLAYLIST = {
    '_type': 'playlist',
    'title': 'My list',
    'entries': [
        {'_type': 'url', 'url': 'https://example.com/1'},
        {'_type': 'url', 'url': 'https://example.com/2'},
    ],
}


def test_get_playlist_urls():
    assert video_downloader.get_playlist_urls(PLAYLIST) == ['https://example.com/1', 'https://example.com/2']
    assert video_downloader.get_playlist_urls({'formats': [MUXED]}) == []
    assert video_downloader.get_playlist_urls({'_type': 'playlist', 'entries': [{'formats': [MUXED]}]}) == []


@pytest.mark.parametrize(
    ('answer', 'expected'),
    [
        ('y', ['https://example.com/1', 'https://example.com/2', 'https://example.com/single']),
        ('', ['https://example.com/single']),
    ],
)
def test_playlist_needs_confirmation(monkeypatch, tmp_path, answer, expected):
    answers = iter(['https://example.com/list', answer, 'https://example.com/single', ''])
    downloaded = []
    monkeypatch.setattr('builtins.input', lambda prompt='': next(answers))
    monkeypatch.setattr(
        video_downloader, 'fetch_info', lambda url, cookies=None: PLAYLIST if url.endswith('list') else {}
    )
    monkeypatch.setattr(
        video_downloader, 'download_video', lambda url, *args: downloaded.append(url) or True
    )

    assert video_downloader.run_download_round(None, False, tmp_path) == 0
    assert downloaded == expected


def test_get_saved_files_handles_playlists():
    video = {'requested_downloads': [{'filepath': '/x/a.mp4'}]}
    assert video_downloader.get_saved_files(video) == ['/x/a.mp4']
    assert video_downloader.get_saved_files({'_type': 'playlist', 'entries': [video, None]}) == ['/x/a.mp4']


@pytest.mark.parametrize(
    'marker',
    [{'format_id': 'audio-Audiodeskrypcja'}, {'format_note': 'English descriptive'}, {'language': 'en-desc'}],
)
def test_audio_description_is_hidden(marker):
    tracks = video_downloader.get_audio_tracks({'formats': [VIDEO_ONLY, AUDIO, {**AUDIO, 'format_id': 'x', **marker}]})

    assert [track['format_id'] for track in tracks] == ['audio-pl']


def test_enter_selects_original_language_before_dubbing(monkeypatch):
    dubbed = {**AUDIO, 'format_id': 'dub', 'abr': 200, 'language_preference': -1}
    original = {**AUDIO, 'format_id': 'orig', 'language_preference': 10}
    monkeypatch.setattr('builtins.input', lambda prompt='': '')

    tracks = video_downloader.get_audio_tracks({'formats': [VIDEO_ONLY, dubbed, original]})

    assert video_downloader.select_audio_track(tracks) == 'orig'


def test_empty_first_url_returns_to_menu(monkeypatch, tmp_path):
    monkeypatch.setattr('builtins.input', lambda prompt='': '')

    assert video_downloader.run_download_round(None, False, tmp_path) is None


def test_menu_asks_again_after_invalid_choice(monkeypatch, tmp_path):
    rounds = []
    answers = iter(['9', '2'])
    monkeypatch.setattr('builtins.input', lambda prompt='': next(answers))
    monkeypatch.setattr(video_downloader, 'setup_logging', lambda: None)
    monkeypatch.setattr(video_downloader, 'check_dependencies', lambda: True)
    monkeypatch.setattr(video_downloader, 'setup_session', lambda: (None, False, tmp_path))
    monkeypatch.setattr(video_downloader, 'run_download_round', lambda *args: rounds.append(args) or 1)

    assert video_downloader.main() == 1
    assert len(rounds) == 1


def write_cookies(path, *cookies):
    rows = [f'{domain}\tTRUE\t/\tTRUE\t{expiry}\t{name}\tvalue\n' for domain, expiry, name in cookies]
    path.write_text('# Netscape HTTP Cookie File\n' + ''.join(rows), encoding='utf-8')
    return path


@pytest.mark.parametrize(
    ('cookies', 'expected'),
    [
        ([('.youtube.com', 4102444800, 'LOGIN_INFO'), ('.youtube.com', 4102444800, 'SAPISID')], True),
        ([('#HttpOnly_.youtube.com', 0, 'LOGIN_INFO'), ('.youtube.com', '', '__Secure-3PAPISID')], True),
        ([('.youtube.com', 1000, 'LOGIN_INFO'), ('.youtube.com', 4102444800, 'SAPISID')], False),
        ([('.google.com', 4102444800, 'LOGIN_INFO'), ('.google.com', 4102444800, 'SAPISID')], False),
        ([('.youtube.com', 0, 'PREF')], False),
    ],
)
def test_has_youtube_login(tmp_path, cookies, expected):
    assert video_downloader.has_youtube_login(write_cookies(tmp_path / 'cookies.txt', *cookies)) is expected


@pytest.mark.parametrize(
    ('url', 'expected'),
    [
        ('https://www.youtube.com/watch?v=x', True),
        ('https://youtu.be/x', True),
        ('https://vod.tvp.pl/x', False),
        ('https://notyoutube.com/x', False),
    ],
)
def test_is_youtube_url(url, expected):
    assert video_downloader.is_youtube_url(url) is expected


@pytest.mark.parametrize(('host', 'warnings'), [('www.youtube.com', 1), ('vod.tvp.pl', 0)])
def test_missing_youtube_login_warning(monkeypatch, tmp_path, capsys, host, warnings):
    cookie_file = write_cookies(tmp_path / 'cookies.txt', ('.youtube.com', 0, 'PREF'))
    answers = iter([f'https://{host}/1', f'https://{host}/2', ''])
    monkeypatch.setattr('builtins.input', lambda prompt='': next(answers))
    monkeypatch.setattr(video_downloader, 'fetch_info', lambda *args: {})
    monkeypatch.setattr(video_downloader, 'download_video', lambda *args: True)

    video_downloader.run_download_round(cookie_file, True, tmp_path)

    assert capsys.readouterr().out.count('nie zawiera ważnego logowania') == warnings


def test_bot_check_shows_polish_guidance(monkeypatch, tmp_path, capsys):
    class FakeYoutubeDL(video_downloader.YoutubeDL):
        def extract_info(self, url, download=False):
            raise RuntimeError('[youtube] x: Sign in to confirm you\u2019re not a bot.')

    monkeypatch.setattr(video_downloader, 'YoutubeDL', FakeYoutubeDL)

    assert video_downloader.download_video('https://youtu.be/x', tmp_path) is False
    output = capsys.readouterr().out
    assert 'YouTube żąda zalogowania' in output
    assert 'bez pliku cookies' in output


@pytest.mark.parametrize('answers', [[''], ['/nonexistent/directory', 'n']])
def test_default_output_directory_is_work_in_home(monkeypatch, answers):
    replies = iter(answers)
    monkeypatch.setattr('builtins.input', lambda prompt='': next(replies))

    assert video_downloader.get_output_directory() == Path.home() / 'WORK'
