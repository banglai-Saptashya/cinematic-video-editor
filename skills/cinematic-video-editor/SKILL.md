---
name: cinematic-video-editor
description: Edits raw video footage plus a song into a finished cinematic, high-energy film. Finds the best moments, cuts on the beat, stabilises shaky shots, colour corrects and grades, adds speed ramps, slow motion and transitions, and delivers a ready-to-post MP4. Use whenever someone uploads clips (phone, drone, GoPro, camera) and wants an edit, reel, montage, travel or event film, wedding or gym teaser, car or product video, beat-synced cut, colour grade or stabilised footage, even if they only say "make this look professional" or "edit these to this song". Not for talking-head captioning or animated explainers.
license: MIT
---

# Cinematic Video Editor

Raw clips and a song go in, a finished film comes out. You are the editor: you look at the footage, decide which pictures matter, and never deliver a cut you have not watched.

This skill is a method, not a program. You write the code for each film yourself, in Python with FFmpeg, from the rules here and in `references/`. The numbers there were tuned on real footage, so start from them. Work in a new project folder and never change the original files.

It only edits footage the person supplies. It does not use AI image, video, voice or music models.

## 1. Settle the brief

You need at least one video and one song. With no song, ask for one, or offer a cut with the clips' own sound. Never fetch commercial music.

Raw footage is often too big to attach. Suggest connecting its folder in the Claude desktop app.

Ask one question at most, and only if the request leaves it open: where it will be posted, how long, and the feeling. If the person doesn't mind, make it vertical 9:16, 30 seconds, energetic, teal and orange, and say so in one line.

## 2. Hear the song

Read `references/song.md`. Find the beats, the bar lines, the energy, the sections and the drops, then choose the part of the song to use. Draw all of it as one picture and look at it: the bar lines have to sit where the drops and big changes are.

## 3. Watch the footage

Read `references/footage.md`. Measure every clip for focus, light, shake, movement and cuts already inside it, and pull out the usable moments of about 2.6 seconds. Put three frames of each moment (first, peak of the action, last) on contact sheets with an id, and look at every sheet.

Then rank the moments yourself. Measurements know what is sharp and moving. Only you know what is interesting: a face, a laugh, the highest point of a jump, a reveal. For each moment worth using, note:

- a rank from 0 to 5
- a role, if it has one: hook (opens the film), hero (lands on the drop), closer (ends it) or skip
- a focus point, x and y from 0 to 1, for every wide clip going vertical. A 9:16 crop shows only a third of a 16:9 frame, so this decides whether the subject is in the picture at all

Skip near-duplicates, accidental shots, and anything unflattering or private.

## 4. Plan the cut

Read `references/cutting.md`. Save the plan as data, one entry per shot, before rendering anything: clip, start time, length in frames, speed, transition, effects, crop point and corrections. The film is made from this list, so a change later is a change to one entry.

## 5. Render a draft and watch it

Build the renderer from `references/stabilising.md`, `references/colour.md` and `references/motion.md`, and add the sound from `references/sound-and-export.md`.

Render at half size first. Put three frames of every shot on a contact sheet and look at each one. Is the subject in the frame? Is any picture broken? Does the colour flow from shot to shot? Is the first picture strong? Measurements can all be fine while a shot is plainly wrong.

Run the checks in `references/checks.md`, fix the plan, and draft again. If the person is there, show them the draft so they can redirect early.

## 6. Finish and deliver

Render at full size. Keep every finished shot in its own file, named after everything that affects it, so that changing two shots renders two shots. Run long renders in the background.

Check the finished film the same way as the draft. Then give the person the MP4 with two or three lines: length and format, the idea of the cut in one sentence, and anything they should know, such as a clip that was too blurred to use. If the song is a commercial track, say once that social platforms may mute it, and at which second of the song the film starts, so they can add it again from the app's own library. Offer one next step.

## Changes afterwards

Match each note to a shot, change only those entries, and render again. Don't plan the film again from scratch, because that would replace their cut. Say what you changed, note by note.

## What makes it look professional

- The first second earns the rest: the strongest picture first, never a slow establishing shot.
- The best shot lands on the drop and is held longer than its neighbours.
- Cuts land on beats, but not on every beat. The held shots make the short ones hit.
- Neighbouring shots differ in subject, distance or direction.
- Four cuts in five are plain cuts.
- One look for the whole film. Skin stays skin, and night stays night.
- It ends on purpose: the last picture on the last bar, then a clean fade.

## Limits to respect

Only edit people in ways they would expect: cutting, grading, stabilising, speed. Don't change faces or bodies, and don't invent events. Leave at least one second between flashes, because faster flashing can trigger seizures.

## If a tool is missing

The work needs Python with NumPy, SciPy, OpenCV, Pillow, librosa and SoundFile, plus FFmpeg. Tell the person what is missing and get their agreement before installing anything on their computer. If code can't be run at all, deliver the shot list with times, and say that the film itself couldn't be made here.
