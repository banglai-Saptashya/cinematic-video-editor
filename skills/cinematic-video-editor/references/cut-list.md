# The cut list: WORK/edl.json

Shots play in list order. `n` and `frame` are filled in by the renderer; you only change the rest. To move, add or delete a shot, move, add or
delete its entry. **To stay on the beat keep the total of `frames` up to any later shot unchanged**: give a deleted shot's frames to its neighbour.

```json
{
 "format": {"name": "9x16", "w": 1080, "h": 1920, "fps": 30},
 "song":   {"path": "/…/song.mp3", "start": 31.35, "seconds": 23.2, "bpm": 124},
 "look":   {"name": "teal-orange", "strength": 0.8, "match": 0.7, "grain": 0.35, "vignette": 0.25, "glow": 0.2, "sharpen": 0.35, "letterbox": 0, "fade_out": 0.35},
 "sound":  {"sfx": 0.5, "fade_in": 0.02, "fade_out": 0.6},
 "inputs": {"C01": "auto", "C02": "slog3"},
 "titles": [{"text": "LADAKH", "start": 0.4, "end": 2.0, "pos": "center", "size": 1.4, "font": "Montserrat"}],
 "shots":  [{"clip": "C06", "moment": "C06-2", "src_in": 5.46, "frames": 58, "speed": 1.0, "transition": "cut", "fx": ["push-in"], "stabilize": 1.0, "reframe": "auto"}]
}
```

| Shot field | Meaning |
| --- | --- |
| `src_in` | start inside the clip, in seconds |
| `frames` | length in the film. One beat = 60 / bpm x fps frames |
| `speed` | 1.0, or a ramp `[[0, 2.2], [0.4, 1.0], [1, 0.5]]` (position 0-1 in the shot, speed). Constant speeds snap to whole source frames when close, so motion never stutters; `"exact_speed": true` turns that off |
| `transition` | how this shot *begins*: `cut whip-left whip-right zoom flash dissolve dip` |
| `fx` | any of `push-in pull-out punch impact` |
| `stabilize` | 0-1. 1 = tripod or slider, 0.5 = calm handheld, 0 = off. Tripod shots are detected and left alone |
| `reframe` | `auto` follows the movement, `center`, or `[x, y]` to hold on one point |
| `zoom` | 1.0 up; crop closer, e.g. to hide something at the edge |
| `exposure` / `temp` / `tint` | stops / -1 cool to 1 warm / -1 green to 1 magenta |
| `natural` | 0-1: keep the clip's own sound here, the music ducks under it (constant speed only) |

Film settings: `letterbox` 2.39 or 2.0 adds cinema bars (16:9 only). `fps` 24 feels like film, 30 is smooth, 60 only if every source is 50 fps or more.
`grain` 0 gives smaller files. `sfx` 0 removes whooshes and hits.

Titles: `pos` is `upper`, `center` or `lower`, all inside the area that Reels, Shorts and TikTok leave free. Break lines with `\n`. Use a font from `fc-list`,
or put font files in `WORK/fonts`. One short title is usually right; two is plenty.
