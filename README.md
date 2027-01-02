# Torrent Downloader

A simple Python script for downloading torrents from a magnet link or a `.torrent` file.

## Requirements

- Python 3.14.5
- `aria2` 1.37+
- `aria2p` library 0.13.0

Installation:

```bash
brew install aria2
python3.14 -m venv ~/.venv
~/.venv/bin/python -m pip install -r requirements.txt
```

## Usage

Magnet link:

```bash
python torrent_downloader.py "magnet:?xt=urn:btih:..."
```

`.torrent` file:

```bash
python torrent_downloader.py /path/to/file.torrent
```

Directory with `.torrent` files:

```bash
python torrent_downloader.py /path/to/directory
```

The script lists the `.torrent` files in that directory (subdirectories are not searched) and asks which ones to download:

```text
   1) first.torrent
   2) second.torrent
   3) third.torrent
   Select files (e.g. 1, 1-3 or 1,3; a = all; Enter = none): 1-2
```

Numbers and ranges can be combined, e.g. `1,3-5`. A directory can also be entered as a source in the prompts, but not in a batch file.

Text file with multiple entries:

```bash
python torrent_downloader.py --batch-file list.txt
```

Interactive mode:

```bash
python torrent_downloader.py --interactive
```

Run without arguments:

```bash
python torrent_downloader.py
```

The no-argument flow asks for the destination directory, one or more sources, and whether existing files may be overwritten. The `--interactive` option additionally prompts for the listen port, metadata timeout, and seeding when those values are left at their defaults.

Additional options:

- `-o`, `--output ~/WORK` - destination directory for downloaded data; defaults to `~/WORK` and is created if missing
- `--listen-port 6881` - BitTorrent client listen port
- `--listen-port-end 6891` - end of the BitTorrent and DHT port range; defaults to `--listen-port` + 10
- `--rpc-port 0` - aria2 RPC port; defaults to a random free port
- `--listen-address localhost` - RPC listen scope: `localhost` (default), `127.0.0.1`, or `0.0.0.0`
- `--local-only` - shortcut for `--listen-address localhost`
- `--public-rpc` - shortcut for `--listen-address 0.0.0.0`
- `--timeout 120` - maximum time to wait for metadata
- `--stall-timeout 600` - gives up on a download that receives no data for this many seconds (e.g. no peers) and moves on to the next source; partial data is kept and can be resumed; `0` waits forever
- `--seed` - keeps the client in seeding mode after the download finishes; Ctrl+C stops seeding and moves on to the next source
- `--allow-overwrite` - allows overwriting an existing destination file when there's no `*.aria2` file
- `--interactive` - forces prompts for the source and additional options in the terminal
- `--batch-file list.txt` - reads multiple sources from a text file, one per line
- `--log-file ./torrent.log` - writes logs to the specified file

Example `list.txt` file:

```text

# comments are ignored

magnet:?xt=urn:btih:...
/path/to/archive.torrent
```

If one source fails, the script continues with the next one, prints a summary at the end, and exits with code 1.

While downloading, a progress bar shows the percentage, size, speed, estimated time left (ETA), and peers. In a narrow terminal the less important fields are hidden so that the line does not wrap. When the output is not a terminal, the same data is printed without the bar.

## Standalone program

`build.sh` builds a single executable with PyInstaller, so Python is not needed to run it. `aria2` still has to be installed (`brew install aria2`).

```bash
./build.sh      # creates dist/torrent-downloader
./run.command   # starts it; you can also double-click the file in Finder
```

The build uses its own virtual environment in `.build-venv/`. Run `./build.sh` again after changing the script.

`run.command` accepts the same options as the script, e.g. `./run.command /path/to/file.torrent`. Downloads go to `~/WORK` by default. Without arguments it starts the prompts and writes the log file to the project directory; with arguments the log file goes to the current directory.

## Notes

The script does not bypass any protections and should only be used to download content you have the rights to.

The script runs `aria2c` in RPC mode on a local port and shuts it down once the work is finished.
By default RPC listens only on this machine (`localhost`); the script itself never needs more.
RPC is protected with a random `rpc-secret`, which is passed to `aria2c` in a private (`0600`) temporary config file rather than on the command line, so other local users cannot read it from `ps`.
BitTorrent and DHT ports use the `6881-6891` range by default, which can be changed via `--listen-port` and `--listen-port-end`.
`--local-only` keeps the default explicitly.
If you really need to expose RPC on all host interfaces, use `--public-rpc` — anyone who obtains the secret can then make aria2 write files anywhere your user can.
The `--local-only` and `--public-rpc` flags cannot be combined in a single run.
The `--listen-address` option only controls RPC exposure: `localhost` restricts RPC to this machine, while `0.0.0.0` exposes RPC on host interfaces. `aria2c` does not offer an equivalent option for binding IPv4 BitTorrent to a specific address.
If you don't provide `--rpc-port`, the script automatically picks a random free RPC port on the host. An explicitly provided `--rpc-port` causes a hard failure on conflict.
The overwrite confirmation is asked in both the no-argument flow and `--interactive` mode.

While running, the script writes logs to the `torrent_downloader.log` file in the current directory, unless you provide a different path via `--log-file`. Progress is logged every 30 seconds, and the file is rotated at 1 MB (3 old copies are kept). Magnet links are logged only as their info hash, because tracker URLs may contain a private passkey; torrent names and file paths are logged in full.

## Tests

```bash
python -m pytest  # requires pytest
```
