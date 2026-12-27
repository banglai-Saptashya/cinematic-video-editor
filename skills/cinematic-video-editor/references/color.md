# Colour

Order of work, per shot, in one table look-up at the footage's own bit depth:
**decode the camera profile, balance the shot, match it to the film, apply the look, keep skin natural.** Grain, glow and vignette go on last, over the whole film.

## Input profiles
`auto` handles normal footage and phone HDR (HLG and Dolby Vision 8.4 from iPhone, HDR10/PQ). Log footage usually carries no label, so *look*: grey blacks, no bright
whites, faded colour. footage.py prints a hint. Set it per clip in `edl.json`:

| `inputs` value | Cameras |
| --- | --- |
| `slog3` | Sony S-Log3 / S-Gamut3.Cine |
| `applelog` | iPhone Pro Apple Log |
| `dlog` | DJI D-Log. D-Log M is milder: use `flat` |
| `vlog` | Panasonic V-Log |
| `clog3` | Canon C-Log3 / Cinema Gamut |
| `flog` | Fujifilm F-Log. F-Log2: use `flat` |
| `logc3` | ARRI LogC3 |
| `flat` | anything flat you cannot identify (GoPro Flat, S-Log2, D-Log M, Cinelike) |

If two are possible, render one shot with each (`render.py W --draft --shots 3`) and keep the one with believable skin and a grey that is grey. If the person knows the camera
setting, ask; it takes one line.

## Matching
`match` 0-1 is how strongly each shot is pulled towards the film's middle in exposure, white balance and saturation. Corrections are capped, so a night scene is not lifted to
day. For films that mix day and night use 0.5. If one shot still jumps, correct that shot with `exposure` and `temp`; do not change the whole film.
Matching is remembered in `WORK/grade.json`, so fixing one shot never shifts the others. `--regrade` starts it again after big changes.

## Looks
| Look | Feel | Watch out for |
| --- | --- | --- |
| teal-orange | blockbuster, travel, cars | blue skies go teal; lower `strength` to 0.5 if that bothers |
| clean-pro | commercial, honest colour | the safe choice for products and property |
| golden-film | warm, nostalgic, weddings | already-orange tungsten light |
| moody-dark | muted, dramatic, gym, rain | dark footage: add exposure 0.2-0.4 |
| vivid-travel | sunny, saturated | skin in hard sun |
| neon-night | city nights, parties | daylight shots |
| mono | black and white | needs contrast and shape |

`strength` 0.5 subtle, 0.8 default, 1.0 bold. Judge on skin first, then on anything that should be white or grey, then on mood.
Low light and noise: keep `sharpen` at 0-0.2, and let `grain` 0.4 hide blocky compression.
