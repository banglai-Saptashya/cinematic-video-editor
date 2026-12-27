# Cinematic Video Editor

Created by Remo (Saptashya) Saha.

Give Claude your own video clips and a song, and get back a finished, high-energy film that is ready to post. Claude looks through the footage, picks the best moments, cuts them on the beat, steadies the shaky shots, matches the colours and checks a draft before it renders the final film.

## Try it

- "Edit these clips to this song. 30 seconds, vertical, high energy."
- "Make a cinematic travel film from this folder, 16:9, with a golden look."
- "Cut these car clips to this track and put the best shot on the drop."

Then ask for changes in plain words: "make the opening faster", "swap shot 4", "less orange".

## What you get

- One MP4: vertical, horizontal, square or 4:5, up to 4K when the footage allows it
- Cuts that follow the beat, with the strongest shot saved for the drop
- Steadier shots without black edges
- Corrected and matched colours, plus one of seven looks. iPhone HDR and most camera log profiles are supported
- Speed ramps, a few whip and zoom transitions, and quiet sound accents

## How it works

The plugin contains one skill and ten Python scripts that you can read in `skills/cinematic-video-editor/scripts`. Claude runs them, looks at the still sheets they make, and decides which moments to use and in what order.

It only edits footage you supply. It uses no AI model to create images, video, voices or music. Beats, camera movement and colours are measured with ordinary signal processing. When a clip is slowed down, in-between frames are made by moving the pixels of the two real frames around them. The whoosh and impact sounds are calculated from sine waves and filtered noise.

## What it needs

Claude needs to be able to run code, with Python 3.10 or later, [FFmpeg](https://ffmpeg.org/download.html), and the Python packages NumPy, SciPy, OpenCV, Pillow, librosa and SoundFile. If a package is missing, Claude tells you and asks before installing it with pip. No graphics card is needed. A 30-second film takes a few minutes to render.

If your clips are too big to attach, connect their folder in the Claude desktop app.

## Limits

- Heavy motion blur can't be repaired.
- Low-resolution clips look softer when a horizontal shot is cropped to vertical.
- Real slow motion needs clips recorded at 50 frames a second or more.
- Use music you have the right to use. Social platforms may mute commercial songs.

## Privacy

The work happens where Claude runs. The scripts make no network connections, except for the pip install of missing packages if you agree to it. The plugin sends nothing to its author or anyone else. Your clips, song and working files stay in the project folder until you delete them. Your original files are never changed.

## Support

Open an issue on this plugin's GitHub repository.

## License

MIT
