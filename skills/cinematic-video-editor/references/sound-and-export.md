# Sound and export

## Sound
Work in stereo at 48 kHz. Cut the song at exactly the start you chose, and fade in over 0.02 s. At the end, fade the sound over 0.6 s and the picture over 0.35 s.

Accents are optional and quiet. Set them against the song's average level, and calculate them:

| Sound | How | Where |
| - | - | - |
| Whoosh | Noise in four bands, 250 to 5,000 Hz, one after the other over half a second, moving across the stereo field. 0.35 of the song's level | Peaks on a whip or zoom cut |
| Impact | A sine falling from 98 to 38 Hz with a 0.4 s decay, plus a breath of noise. 0.75 of the level | On the drop |
| Riser | Noise that opens upwards over up to 1.6 s and stops dead. 0.25 of the level | Into the drop |

Where the clip's own sound is the point (laughter, an engine, a vow), mix it in for that shot and lower the song by more than half under it, with soft edges.

Bring the mix to -14 LUFS, with peaks under -1 dB, using a measured gain and a limiter. Then measure the finished file again: AAC can overshoot on loud music. If it does, turn off the encoder's intensity stereo and noise substitution, and lower the limiter step by step until the file itself is under -0.8 dB.

## Export
| | |
| - | - |
| Sizes | 1080 x 1920, 1920 x 1080, 1080 x 1080, 1080 x 1350. For 720p sources, 720 x 1280 or 1280 x 720 looks better. 4K only from 4K footage |
| Video | H.264, high profile, quality 17, yuv420p, a ceiling of about 14 Mbit/s at 1080p, or grain makes the file huge |
| Colour | Convert to BT.709 and tag the file with it |
| Sound | AAC at 320 kb/s, 48 kHz |
| File | Index at the start, so that it plays while loading |

Keep finished shots nearly lossless (quality 8, full colour resolution), and join them in one last encode together with the grain, glow and titles. Folder names with apostrophes or accents break FFmpeg filters, so hand tables and subtitles over from a plain temporary folder.
