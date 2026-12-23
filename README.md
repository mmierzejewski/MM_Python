# MM Python

- [BMI Calculator](BMI/README.md) — interactive BMI calculations with health categories, recommendations, and result export.
- [Bike Service Proxy](Courses/BIKE/README.md) — client for rowermevo.pl station data and bike battery levels.
- [Fibonacci Calculator](Fibonacci/README.md) — tools for generating and analyzing Fibonacci sequences.
- [Knight's Tour](Horse/README.md) — chess-knight tour solver using Warnsdorff's heuristic and backtracking.
- [macOS Clear Cache](MacOSClearCache/README.md) — categorized cleanup of caches, logs, and temporary files, with dry-run support.
- [Prime Number Generator](PNA/README.md) — prime-number generation using the Sieve of Eratosthenes and segmented sieve.
- [Python Course](Courses/python-course-master/README.md) — Python learning materials with notebooks and a Docker environment.
- [Pythagorean Triple Generator](PITAGORAS/README.md) — generator and analyzer of primitive Pythagorean triples.
- [Torrent Downloader](Torrent/README.md) — downloads from magnet links and `.torrent` files through aria2.
- [3D Triangle Visualizer](TRIANGLE/README.md) — validates, measures, and visualizes triangles in three-dimensional space.
- [Video Downloader](YT-DLP/README.md) — yt-dlp-based downloader with audio-track selection.

## Development

Each module is an independent script with its own `requirements.txt`. Lint and
test settings for the whole repository live in [pyproject.toml](pyproject.toml):

```bash
python -m pip install ruff pytest
ruff check .        # lint every module (the course materials are excluded)
python -m pytest    # run every module's tests from the repository root
```

The same checks run on GitHub Actions for every push and pull request
([.github/workflows/tests.yml](.github/workflows/tests.yml)).
