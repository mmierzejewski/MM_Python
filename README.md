# MM Python

A collection of independent Python projects. Each project lives on its own
branch, named after its directory. The `developer` branch holds only this
overview.

## Branches

| Branch | Project | Description |
| --- | --- | --- |
| [BMI](https://github.com/mmierzejewski/MM_Python/tree/BMI/BMI) | BMI Calculator | Interactive BMI calculations with health categories, recommendations, and result export. |
| [Courses](https://github.com/mmierzejewski/MM_Python/tree/Courses/Courses) | Bike Service Proxy, Python Course | Client for rowermevo.pl station data and bike battery levels, plus Python learning materials with notebooks and a Docker environment. |
| [Fibonacci](https://github.com/mmierzejewski/MM_Python/tree/Fibonacci/Fibonacci) | Fibonacci Calculator | Tools for generating and analyzing Fibonacci sequences. |
| [Horse](https://github.com/mmierzejewski/MM_Python/tree/Horse/Horse) | Knight's Tour | Chess-knight tour solver using Warnsdorff's heuristic and backtracking. |
| [MacOSClearCache](https://github.com/mmierzejewski/MM_Python/tree/MacOSClearCache/MacOSClearCache) | macOS Clear Cache | Categorized cleanup of caches, logs, and temporary files, with dry-run support. |
| [PITAGORAS](https://github.com/mmierzejewski/MM_Python/tree/PITAGORAS/PITAGORAS) | Pythagorean Triple Generator | Generator and analyzer of primitive Pythagorean triples. |
| [PNA](https://github.com/mmierzejewski/MM_Python/tree/PNA/PNA) | Prime Number Generator | Prime-number generation using the Sieve of Eratosthenes and segmented sieve. |
| [TRIANGLE](https://github.com/mmierzejewski/MM_Python/tree/TRIANGLE/TRIANGLE) | 3D Triangle Visualizer | Validates, measures, and visualizes triangles in three-dimensional space. |
| [Torrent](https://github.com/mmierzejewski/MM_Python/tree/Torrent/Torrent) | Torrent Downloader | Downloads from magnet links and `.torrent` files through aria2. |
| [YT-DLP](https://github.com/mmierzejewski/MM_Python/tree/YT-DLP/YT-DLP) | Video Downloader | yt-dlp-based downloader with audio-track selection. |

## Getting a project

```bash
git clone https://github.com/mmierzejewski/MM_Python.git
cd MM_Python
git switch BMI    # any branch from the table
```

Each branch contains the project directory with its own README, and the lint and
test settings. To run the checks, install the project's `requirements.txt` if it
has one, and then run these commands from the repository root:

```bash
python -m pip install ruff pytest
ruff check .
python -m pytest
```

The project branches are separate: do not merge them into `developer` or into
each other.
