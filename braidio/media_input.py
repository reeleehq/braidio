"""How braidio hands a media file to ffmpeg or ffprobe: as sound or video, nothing else.

ffmpeg finds a file's format from its content, and some formats (HLS, ffmpeg's concat
script, DASH) are lists of other files. A source, a bed or a sting is one recording, so
:func:`media_input` names the formats a recording comes in and ffmpeg refuses the rest.
"""

from __future__ import annotations

from pathlib import Path

#: ffmpeg's names of the formats a recording comes in: containers of sound or video.
#: ``yb.download.bounded.MEDIA_FORMATS`` is this list without the two that hold no
#: sound (``ivf``, ``yuv4mpegpipe``): change both.
MEDIA_FORMATS = (
    "aac,ac3,aiff,amr,amrnb,amrwb,ape,asf,au,avi,caf,dsf,dts,dv,eac3,flac,flv,gif,"
    "ivf,loas,matroska,mlp,mov,mp3,mpc,mpc8,mpeg,mpegts,mxf,nut,ogg,rm,tak,truehd,tta,"
    "voc,w64,wav,webm,wv,yuv4mpegpipe"
)


def media_input(path: str | Path) -> list[str]:
    """The ffmpeg (or ffprobe) arguments that open ``path`` as one recording.

    >>> media_input("talk.mp3")[-2:]
    ['-i', 'talk.mp3']
    """
    return ["-format_whitelist", MEDIA_FORMATS, "-i", str(path)]
