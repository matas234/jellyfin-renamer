"""Find a video's resolution and encodings, for informative filenames."""

import json
import re
import subprocess
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path

DEFAULT_TAGS = ("resolution", "video", "audio")
TAGS = (*DEFAULT_TAGS, "language")

RESOLUTION = re.compile(r"(?i)\b(2160p|1080p|720p|576p|480p)\b")
VIDEO_CODEC = re.compile(r"(?i)\b(x26[45]|h[ .]?26[45]|HEVC|AVC|AV1|VC-1)\b")
AUDIO_CODEC = re.compile(
    r"(?i)\b(TrueHD|DTS-HD[ .]?MA|DTS-HD|DTS|DDP|DD\+|EAC3|AC3|DD|AAC|FLAC)"
    r"(?![a-z])"
    r"(?:[ .+]?Atmos)?"
    r"(?:[ .]?([1257][ .][01])(?!\d))?"
)
ATMOS = re.compile(r"(?i)\bAtmos\b")

VIDEO_NAMES = {"hevc": "HEVC", "h264": "H.264", "av1": "AV1", "vc1": "VC-1"}
AUDIO_NAMES = {"truehd": "TrueHD", "eac3": "EAC3", "ac3": "AC3", "aac": "AAC"}
CHANNEL_LAYOUTS = {1: "1.0", 2: "2.0", 6: "5.1", 8: "7.1"}


@dataclass(frozen=True)
class MediaInfo:
    resolution: str | None = None
    video: str | None = None
    audio: str | None = None
    language: str | None = None


InfoReader = Callable[[Path], MediaInfo]


def _join_found(parts: list[str | None]) -> str | None:
    found = [part for part in parts if part]
    return " ".join(found) or None


def _tidy_video_codec(codec: str) -> str:
    lowered = codec.lower()
    if lowered.startswith("x"):
        return lowered
    if lowered.startswith("h2") or lowered.startswith(("h.", "h ")):
        return f"H.{lowered[-3:]}"
    return codec.upper()


def _find_audio_in_name(name: str) -> str | None:
    found = AUDIO_CODEC.search(name)
    if not found:
        return None
    codec = found.group(1).upper().replace(".", " ")
    codec = codec.replace("TRUEHD", "TrueHD")
    # DTS never carries Atmos; it belongs to a second track the name lists.
    has_atmos = ATMOS.search(name) and not codec.startswith("DTS")
    atmos = "Atmos" if has_atmos else None
    channels = found.group(2)
    if channels:
        channels = channels.replace(" ", ".")
    return _join_found([codec, atmos, channels])


def read_info_from_name(path: Path) -> MediaInfo:
    name = path.stem.replace("_", " ")
    resolution = RESOLUTION.search(name)
    video = VIDEO_CODEC.search(name)
    return MediaInfo(
        resolution.group(1).lower() if resolution else None,
        _tidy_video_codec(video.group(1)) if video else None,
        _find_audio_in_name(name),
    )


def _run_ffprobe(path: Path) -> list[dict[str, object]]:
    command = ["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(path)]
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            check=True,
            encoding="utf-8",
        )
    except subprocess.CalledProcessError as error:
        raise OSError(f"ffprobe could not read {path.name}") from error
    return json.loads(result.stdout)["streams"]


def _find_stream(
    streams: list[dict[str, object]],
    kind: str,
) -> dict[str, object]:
    for stream in streams:
        if stream.get("codec_type") == kind:
            return stream
    return {}


def _name_resolution(stream: dict[str, object]) -> str | None:
    width = int(str(stream.get("width", 0)))
    height = int(str(stream.get("height", 0)))
    if not height:
        return None
    # Width matters too: widescreen films are cropped to less than 1080 lines.
    if width >= 3800 or height >= 2000:
        return "2160p"
    if width >= 1900 or height >= 1000:
        return "1080p"
    if width >= 1260 or height >= 700:
        return "720p"
    return f"{height}p"


def _name_video_codec(stream: dict[str, object]) -> str | None:
    codec = str(stream.get("codec_name", ""))
    return VIDEO_NAMES.get(codec, codec.upper()) or None


def _is_commentary(stream: dict[str, object]) -> bool:
    disposition = stream.get("disposition", {})
    title = stream.get("tags", {}).get("title", "")
    return bool(disposition.get("comment")) or "commentary" in title.lower()


def _find_audio_tracks(
    streams: list[dict[str, object]],
) -> list[dict[str, object]]:
    audio = [stream for stream in streams if stream.get("codec_type") == "audio"]
    return [stream for stream in audio if not _is_commentary(stream)]


def _name_language(stream: dict[str, object]) -> str | None:
    code = stream.get("tags", {}).get("language", "")
    # "und" is the code for an undetermined language.
    if code == "und":
        return None
    return code.upper() or None


def _drop_repeats(values: list[str | None]) -> list[str]:
    return list(dict.fromkeys(value for value in values if value))


def _name_audio(stream: dict[str, object]) -> str | None:
    codec = str(stream.get("codec_name", ""))
    profile = str(stream.get("profile", ""))
    name = AUDIO_NAMES.get(codec, codec.upper())
    if codec == "dts" and profile.startswith("DTS-HD"):
        name = profile.split(" +")[0]
    atmos = "Atmos" if "Atmos" in profile else None
    channels = CHANNEL_LAYOUTS.get(int(str(stream.get("channels", 0))))
    return _join_found([name, atmos, channels])


def read_info_with_ffprobe(path: Path) -> MediaInfo:
    streams = _run_ffprobe(path)
    video = _find_stream(streams, "video")
    tracks = _find_audio_tracks(streams)
    formats = _drop_repeats([_name_audio(track) for track in tracks])
    languages = _drop_repeats([_name_language(track) for track in tracks])
    return MediaInfo(
        _name_resolution(video),
        _name_video_codec(video),
        " + ".join(formats) or None,
        " ".join(languages) or None,
    )


INFO_READERS = {"name": read_info_from_name, "ffprobe": read_info_with_ffprobe}


def build_label(info: MediaInfo, tags: tuple[str, ...]) -> str:
    """Bracket each wanted detail, leaving out unknown ones.

    Example:
        MediaInfo("1080p", "x265", None), ("resolution", "video", "audio")
        -> [1080p][x265]
    """
    values = asdict(info)
    return "".join(f"[{values[tag]}]" for tag in tags if values[tag])
