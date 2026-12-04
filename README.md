# media-renamer

Renames movie and TV files to the [Jellyfin naming scheme][jellyfin]. It shows
every rename first and changes nothing until you answer `y`.

```
Movies/Title (Year)/Title (Year).mkv
Shows/Title (Year)/Season 02/Title S02E03.mkv
```

## Install

Python 3.10 or newer, no other dependencies.

```
pip install .
```

## Use

You need a free [TMDB API key](https://www.themoviedb.org/settings/api). Set it as
`TMDB_API_KEY`, or type it when asked.

```
media-renamer --movies "D:\Media\Movies" --tv "D:\Media\TV Shows" --dry-run
```

Drop `--dry-run` to be asked whether to apply the renames.

## What it does

- Folders already named `Title (Year)` are trusted and not looked up.
- Other names are looked up on TMDB. Without a confident match, the item is
  skipped and the candidates are listed. Add the year to the name and run again.
- `S01` and `Specials` folders become `Season 01` and `Season 00`.
- Extras folders move with their movie or show.
- Items with unfinished downloads are skipped.
- Existing files are never overwritten.

Renaming files that a torrent client is still seeding breaks the seed. There is
no undo, so read the preview.

This product uses the TMDB API but is not endorsed or certified by TMDB.

[jellyfin]: https://jellyfin.org/docs/general/server/media/movies/
