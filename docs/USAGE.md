# Usage guide

New here? Start with the [README](../README.md). To list the options, run:

```powershell
python -m media_renamer --help
```

## What it does

- It trusts folders already named `Title (Year)` and skips the lookup.
- It looks up other names on TMDB. Without a confident match, it skips the item
  and lists the candidates. Add the year to the name and run again.
- It renames `S01` and `Specials` folders to `Season 01` and `Season 00`.
- It moves extras folders with their movie or show.
- Inside a movie folder, it renames a folder such as `Film.Extras-GRP` to
  `extras`, and does the same for `featurettes`.
- It skips items with unfinished downloads.
- It never overwrites a file.

## Filenames

By default the tool renames folders and leaves filenames as they are. It moves a
loose video into a new folder. `--files` picks another behaviour:

| Option | Resulting filename |
|---|---|
| `--files keep` (default) | unchanged |
| `--files info` | `Title (Year) - [1080p][x265][DDP 5.1].mkv` |
| `--files clean` | `Title (Year).mkv` |

TV episodes use `Title S02E03` in place of `Title (Year)`. Specials keep their
names, as do episodes already filed under a tidy name. `info` and `clean` drop
the rest of the old name, such as the release group.

With `info`, choose from `resolution`, `video`, `audio` and `language`. Each gets
its own brackets, in the order you give. The default is all but `language`.

```powershell
python -m media_renamer --movies "D:\Media\Movies" --files info --info-from ffprobe --tags resolution,audio,language
```

The tool reads details from the filename and leaves out any the name lacks. Add
`--info-from ffprobe` to read them from the file itself, eight videos at a time.
That needs [FFmpeg](https://ffmpeg.org/download.html) on your `PATH`.

`ffprobe` can also list several audio tracks and their languages, for example
`[EAC3 5.1 + AC3 5.1][ENG FRE]`. It shows repeats once and leaves out tracks
marked as commentary.

## Undo

```powershell
python -m media_renamer --undo
```

The tool lists the latest renames and asks before reversing them. One undo covers
one library from one run, so run it again to go further back. Add `--dry-run` to
look without changing anything. Undo never overwrites a file.

If you have since deleted, moved or renamed a file, undo reports it once and
drops it. It keeps a copy of that record, ending in `.incomplete`. After other
failures, such as a name clash, fix the cause and undo again.

The tool records old and new paths in `%LOCALAPPDATA%\media-renamer\history`.

## Cache

The tool saves TMDB matches and `ffprobe` details, so a second run is quicker.
The file is `%LOCALAPPDATA%\media-renamer\cache.json`, or
`~/.cache/media-renamer/cache.json` where you have no `LOCALAPPDATA` variable. It
lists your titles and video paths in plain text.

The tool reads a video again if its size or modified time changes, and retries
failed lookups. `--no-cache` ignores the file for one run. After a wrong match,
delete the file to start over.

## Optional: type `media-renamer` instead

pip puts `media-renamer.exe` in a `Scripts` folder. `PATH` is the list of folders
PowerShell searches for commands, and it often lacks that folder. You then see
"is not recognized" when you type `media-renamer`. This adds the folder for your
user:

```powershell
$scripts = python -c "import sysconfig; print(sysconfig.get_path('scripts', 'nt_user'))"
$path = [Environment]::GetEnvironmentVariable("Path", "User")
[Environment]::SetEnvironmentVariable("Path", "$path;$scripts", "User")
```

Close PowerShell and open a new window. Open windows keep the old `PATH`.

## Optional: save your API key

An environment variable is a named value that programs can read. If you set
`TMDB_API_KEY`, the tool uses it and stops asking.

For the current window:

```powershell
$env:TMDB_API_KEY = "your-key"
```

For each new window:

```powershell
[Environment]::SetEnvironmentVariable("TMDB_API_KEY", "your-key", "User")
```

The second form stores the key unencrypted in your Windows user settings, and
PowerShell may keep the typed command in its history. Don't put the key in a
file you share.

## Problems

- `HTTP Error 401: Unauthorized`: TMDB rejected the key. Copy it again. The tool
  prefers a saved `TMDB_API_KEY` over typing one.
- `python` is not recognized: reinstall Python and tick **Add python.exe to
  PATH**.
