---
name: cinematic-video-editor
description: Edits raw video footage plus a song into a finished cinematic, high-energy film. Finds the best moments, cuts on the beat, stabilises shaky shots, colour corrects and grades, adds speed ramps, slow motion and transitions, and delivers a ready-to-post MP4. Use whenever someone uploads clips (phone, drone, GoPro, camera) and wants an edit, reel, montage, travel or event film, wedding or gym teaser, car or product video, beat-synced cut, colour grade or stabilised footage, even if they only say "make this look professional" or "edit these to this song". Not for talking-head captioning or animated explainers.
license: MIT
---

# Cinematic Video Editor

Raw clips and a song go in, a finished film comes out. The scripts do the measuring and the heavy lifting.
**You are the editor.** You look at the footage, decide which pictures matter, and refuse to ship a cut you have not watched.

`S` below is this skill's `scripts` folder: `S=${CLAUDE_SKILL_DIR}/scripts` (or the `scripts/` folder next to this file).

## Before you start

- **Needs:** at least one video and one song. No song: ask for one, or offer a cut with the clips' own sound. Never download commercial music.
- **Files too big to attach:** raw footage often is. Suggest connecting the folder in the Claude desktop app, or sending 1080p exports.
- **Ask at most one question card**, and only if the request leaves it open: where it will be posted (vertical, horizontal), length, and the feeling they want. If they don't care, or are away, use **vertical 9:16, 30 seconds, style `energy`, look `teal-orange`** and say so in one line.
- Work in a new folder, never in the originals.

## The edit, step by step

```bash
S=${CLAUDE_SKILL_DIR}/scripts; W=work
python3 $S/check_setup.py                                   # once per session: reports what is missing, changes nothing
python3 $S/music.py SONG --out $W --seconds 30              # beats, sections, drops, best part of the song
python3 $S/footage.py --out $W CLIPS_OR_FOLDER              # usable moments, shake, focus, light
```

If check_setup.py lists missing packages, tell the person which ones and ask. After a yes, run it again with `--install`.

**1. Look, then listen with your eyes.** Read `W/music.png` (energy curve, sections, drops, suggested windows) and every
`W/sheets/moments_*.jpg`. Each row is one moment: first frame, peak of the action, last frame, with its id and numbers.
Check that drops and big changes sit on the tall white bar marks. If music.py says it is unsure, or they clearly don't, run it again with
`--bar-shift 1`, `2` or `3` and keep the version that fits.

**2. Write `W/notes.json`.** This is where the edit gets good. The scripts know what is sharp and moving. Only you know what is
*interesting*: a face, a laugh, a jump at its highest point, a reveal, a landscape that sets the scene.

```json
{"C03-2": {"rank": 5, "role": "hero", "why": "jump over the water, lands on the drop"},
 "C06-1": {"rank": 5, "role": "hook", "why": "strongest first picture"},
 "C02-4": {"rank": 4, "role": "closer", "why": "sunset, calm"},
 "C05":   {"focus": [0.25, 0.5], "why": "the person sits on the left"},
 "C01-1": {"role": "skip", "why": "lens cap, people looking for the button"}}
```
- `rank` 0-5, 3 is normal. Rank at least a third of the moments; be ruthless.
- `role`: `hook` opens the film, `hero` goes on the drop, `closer` ends it, `skip` is never used.
- `focus` [x, y] from 0 to 1: what must stay in the picture. **Set it for every wide clip going vertical.** A 9:16 crop shows only a third of a
  16:9 frame, and without a focus point the crop simply follows whatever moves.
- Skip near-duplicates, accidental shots, anything unflattering or private.

**3. Plan the cut** and read the printed list as an editor (see the checklist below).
```bash
python3 $S/plan.py $W --format 9x16 --style energy --look teal-orange
```
Formats: `9x16 16x9 1x1 4x5`, `-hd` (720p) and `-4k` versions of the first two. Styles, fastest first: `hype energy travel cinematic calm`.
Looks: `teal-orange clean-pro golden-film moody-dark vivid-travel neon-night mono none`. Also `--window 2` (another part of the
song), `--order chrono` (keep the story in order), `--pace 1.2` (longer shots).

Then edit `W/edl.json` directly: swap a shot, move `src_in`, change `speed`, `transition`, `fx`, `reframe`, add titles.
Every field is explained in `references/cut-list.md`.

**4. Draft, watch, fix.** Never go straight to the full render.
```bash
python3 $S/render.py $W --draft && python3 $S/sound.py $W --draft && python3 $S/qa.py $W --draft
```
Open every `W/sheets/film_*.jpg` and look at each shot: is the subject in frame, is any picture broken, does the colour flow from shot to
shot, is the hook strong? The numbers can all pass while a shot is plainly wrong. Fix the cut list and draft again. Only changed shots re-render.
If the person is around, send the draft now so they can redirect early.

**5. Finish.**
```bash
nohup sh -c "python3 $S/render.py $W && python3 $S/sound.py $W && python3 $S/qa.py $W" > $W/full.log 2>&1 &
```
A 30 s film takes a few minutes on two CPU cores. Run it in the background and read `W/full.log` now and then. If it is stopped, run it again:
finished shots are kept.

**6. Look again, then deliver.** Read the final sheets, fix every WARN or be able to say why it is fine, then copy
`W/final.mp4` to a clear name such as `Goa Trip 9x16.mp4` and send it so it plays in the chat.

## What makes it look professional

Check the plan and the draft against these. Reasons and more depth in `references/editing-craft.md`.

- **The first second earns the rest.** Strongest or strangest picture first, never a slow establishing shot.
- **The best shot lands on the drop**, held longer than its neighbours, in slow motion if it was filmed at 50 fps or more. Shots shorten towards it.
- **Cut on the beat, but not on every beat.** Vary 2-1-1-2-½-½. Constant cutting is as dull as none.
- **Action peaks land on a beat** (the foot hits the ball, the door slams). Shift `src_in` by a few frames to get it.
- **Neighbours differ** in subject, distance or direction. Same clip twice in a row is a jump cut.
- **Four cuts in five are plain cuts.** A whip or zoom needs a reason: movement in the shot, or a new section of the song.
- **Calm is what makes energy feel fast.** Let quiet music breathe with 2-4 s shots.
- **One look for the whole film**, skin stays skin, night stays night. If the grade is what you notice, lower `strength`.
- **End on purpose**: last picture on the last bar, a beat of rest, clean fade.

## When something is off

| You see | Do |
| --- | --- |
| Subject cut off in vertical | `"focus"` in notes.json, or `"reframe": [x, y]` on that shot |
| Still shaky, or swimming edges | pick a calmer moment; `"stabilize": 0.6` for a natural handheld feel; motion-blurred frames cannot be saved |
| Grey, flat footage | camera log: set `"inputs": {"C01": "slog3"}` in edl.json, list in `references/color.md` |
| One shot too dark, warm, green | `"exposure": 0.4`, `"temp": -0.5`, `"tint": 0.3` on that shot |
| Soft picture | low-resolution source: `-hd` format, or 16:9 |
| Cuts feel late or random | open music.png; if bars are off use `music.py --bar-shift 1`; or use another part of the song: `plan.py --window 2` or `music.py --start 42` |
| Too frantic / too slow | `--pace 1.3` / `--pace 0.8`, or another `--style` |
| Few clips | fine: longer shots, slower style, use different parts of the same take |
| No clear beat (ambient, speech) | style `calm`; cut on changes in the music instead |

## Changes after delivery

Match each note to a shot number (the sheets show number and time), change only those entries in `edl.json`, and render again: untouched shots
come from the cache. Do not run `plan.py` again, it would replace your cut. Say what you changed, note by note.
For another format, copy the work folder, re-plan with the same notes, and check every crop again.

## Delivering

Two or three lines: length and format, the idea of the cut in one sentence, and anything they should know (a clip that was too blurred to use,
low-resolution sources). If the song is a commercial track, mention once that Instagram, YouTube and TikTok may mute it, and that they can post the
film with the same song from the app's own music library, starting at the second given by `song.start` in edl.json.
Offer one next step, such as a 16:9 version, a different look, or a shorter teaser.

Only edit people's footage in ways they would expect: grading, cutting, stabilising, speed. Don't change faces or bodies or invent events.
Keep flashes to one per second at most, because faster flashing can trigger seizures.
