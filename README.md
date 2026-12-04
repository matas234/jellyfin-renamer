# media-renamer

Renames movie and TV files to the [Jellyfin naming scheme][jellyfin]. It shows
every rename first and changes nothing until you answer `y`.

```
Movies/Title (Year)/Title (Year).mkv
Shows/Title (Year)/Season 02/Title S02E03.mkv
```

**Before you apply:** there is no undo. Renaming folders or files that a torrent
client is still seeding breaks the seed.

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

It asks for your key (right-click to paste, nothing shows as you do), prints the
planned renames and asks before applying them. Press Enter to cancel. Give only
`--movies` or only `--tv` to handle one library.

Add `--dry-run` if you want the preview without the question.

## Filenames

By default only folders change, and files keep their names. A video lying
outside a folder moves into a new one. `--files` picks another behaviour:

| Option | Resulting filename |
|---|---|
| `--files keep` (default) | unchanged |
| `--files info` | `Title (Year) - [1080p x265 DDP 5.1].mkv` |
| `--files clean` | `Title (Year).mkv` |

TV episodes use `Title S02E03` in place of `Title (Year)`. Specials and episodes
already filed under a tidy name stay as they are. `info` and `clean` discard the
rest of the old name, such as the release group.

With `info`, choose the details and their order:

```powershell
python -m media_renamer --movies "D:\Media\Movies" --files info --tags resolution,audio
```

Details come from the filename, and any it doesn't mention are left out. Add
`--info-from ffprobe` to read them from the file itself. That needs
[FFmpeg](https://ffmpeg.org/download.html) on your `PATH`.

## Optional: type `media-renamer` instead

pip puts `media-renamer.exe` in a `Scripts` folder. `PATH` is the list of folders
PowerShell searches for commands, and that folder is often missing from it. If
so, `media-renamer` gives "is not recognized". This adds it for your user:

```powershell
$scripts = python -c "import sysconfig; print(sysconfig.get_path('scripts', 'nt_user'))"
$path = [Environment]::GetEnvironmentVariable("Path", "User")
[Environment]::SetEnvironmentVariable("Path", "$path;$scripts", "User")
```

Close PowerShell and open a new window. Open windows keep the old `PATH`.

## Optional: save your API key

An environment variable is a named value that programs can read. If
`TMDB_API_KEY` is set, the tool uses it and stops asking.

For the current window only:

```powershell
$env:TMDB_API_KEY = "your-key"
```

For every new window:

```powershell
[Environment]::SetEnvironmentVariable("TMDB_API_KEY", "your-key", "User")
```

The second form stores the key unencrypted in your Windows user settings, and
PowerShell may keep the typed command in its history. Don't put the key in a
file you share.

## Problems

- `HTTP Error 401: Unauthorized`: TMDB rejected the key. Copy it again. A saved
  `TMDB_API_KEY` takes priority over typing one.
- `python` is not recognized: reinstall Python and tick **Add python.exe to
  PATH**.

## What it does

- Folders already named `Title (Year)` are trusted and not looked up.
- Other names are looked up on TMDB. Without a confident match, the item is
  skipped and the candidates are listed. Add the year to the name and run again.
- `S01` and `Specials` folders become `Season 01` and `Season 00`.
- Extras folders move with their movie or show.
- Items with unfinished downloads are skipped.
- Existing files are never overwritten.

This product uses the TMDB API but is not endorsed or certified by TMDB.

[jellyfin]: https://jellyfin.org/docs/general/server/media/movies/
