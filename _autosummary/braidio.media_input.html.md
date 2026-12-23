# braidio.media_input

How braidio hands a media file to ffmpeg or ffprobe: as sound or video, nothing else.

ffmpeg finds a file’s format from its content, and some formats (HLS, ffmpeg’s concat
script, DASH) are lists of other files. A source, a bed or a sting is one recording, so
[`media_input()`](#braidio.media_input.media_input) names the formats a recording comes in and ffmpeg refuses the rest.

### Module Attributes

| [`MEDIA_FORMATS`](#braidio.media_input.MEDIA_FORMATS)   | containers of sound or video.   |
|------------------------------------------------------------------|---------------------------------|

### Functions

| [`media_input`](#braidio.media_input.media_input)(path)   | The ffmpeg (or ffprobe) arguments that open `path` as one recording.   |
|----------------------------------------------------------------------|------------------------------------------------------------------------|

### braidio.media_input.MEDIA_FORMATS *= 'aac,ac3,aiff,amr,amrnb,amrwb,ape,asf,au,avi,caf,dsf,dts,dv,eac3,flac,flv,gif,ivf,loas,matroska,mlp,mov,mp3,mpc,mpc8,mpeg,mpegts,mxf,nut,ogg,rm,tak,truehd,tta,voc,w64,wav,webm,wv,yuv4mpegpipe'*

containers of sound or video.
`yb.download.bounded.MEDIA_FORMATS` is this list without the two that hold no
sound (`ivf`, `yuv4mpegpipe`): change both.

* **Type:**
  ffmpeg’s names of the formats a recording comes in

### braidio.media_input.media_input(path)

The ffmpeg (or ffprobe) arguments that open `path` as one recording.

```pycon
>>> media_input("talk.mp3")[-2:]
['-i', 'talk.mp3']
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]
