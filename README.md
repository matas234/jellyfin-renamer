# media-renamer

Renames movie and TV files to the [Jellyfin naming scheme][jellyfin]. You see
each rename first, and nothing changes until you answer `y`.

```
Movies/Title (Year)/Title (Year).mkv
Shows/Title (Year)/Season 02/Title S02E03.mkv
```

**Before you apply:** you can [undo](docs/USAGE.md#undo) a run. If your torrent
client is still seeding a file or folder, renaming it breaks the seed.

The commands below are for Windows PowerShell.

## Install

1. Install [Python](https://www.python.org/downloads/) 3.10 or newer.
2. Download this project (green **Code** button, then **Download ZIP**) and
   unzip it.
3. Open the unzipped folder, the one holding `pyproject.toml`, in File Explorer.
   Click the address bar, type `powershell` and press Enter.
4. Install it:

```powershell
python -m pip install --user .
```

## Run

You need a free [TMDB API key](https://www.themoviedb.org/settings/api). Replace
the two folders with yours:

```powershell
python -m media_renamer --movies "D:\Media\Movies" --tv "D:\Media\TV Shows"
```

The tool asks for your key. Right-click to paste; the key stays hidden. It then
shows the planned renames and asks before applying them. Press Enter to cancel.
Give `--movies` or `--tv` alone to handle one library.

Add `--dry-run` to see the preview without the question.

The preview is a folder tree. Old names are grey, new names green and skipped
items yellow. A folder made for a loose file is blue:

```
Invented.Title.2014.1080p  ---> Invented Title (2014)
|
`-- Invented.Title.2014.1080p.mkv
           ---> Invented Title (2014).mkv

1 file and 1 folder to rename, 0 skipped
```

## More

The [usage guide](docs/USAGE.md) covers filenames, undo, the cache, saving your
API key and common problems. `python -m media_renamer --help` lists the options.

This product uses the TMDB API but is not endorsed or certified by TMDB.

[jellyfin]: https://jellyfin.org/docs/general/server/media/movies/
