# Editing craft

The reasons behind the checklist in SKILL.md. Read it when planning a cut or when a draft feels flat.

## Choosing moments
Rank by these, in this order:
1. **Emotion**: a real expression, a reaction, a connection between people. Slightly soft but alive beats sharp and empty.
2. **Action with a peak**: something begins, tops out and lands. The peak time is in footage.json as `peak`.
3. **Beauty**: light, reflection, symmetry, scale, texture.
4. **Information**: where are we, who is this about. One or two per film are enough.

Throw away the first and last half second of handheld takes (button wobble), anything out of focus, near-duplicates (keep the best one), people waiting
or walking to their marks. Ten great seconds beat thirty decent ones: if there isn't enough good footage, make the film shorter.

## Shape
| Part | Share | Picture |
| --- | --- | --- |
| Hook | first 1-2 s | the most arresting image, mid-action |
| Set-up | to about 25-35 % | wider, calmer, longer shots; who and where |
| Build | last 1-2 bars before the drop | shots get shorter, closer, more movement |
| Drop | on the hit | the hero shot, held, slow motion or a big move |
| Run | the high section | variety and rhythm: wide, close, detail, face |
| End | last bar or two | a picture that closes the thought; let it breathe |

Tell the story in order when time matters (a trip, a wedding, a build, a match): `--order chrono`, with the hook as a flash-forward.

## Rhythm
- Bars come in fours and eights. Big changes (place, colour, speed) belong on bar 1 of a phrase.
- Build patterns out of long and short: `2 1 1 2`, `1 1 ½ ½ 1`, then hold. The hold is what makes the short ones hit.
- The picture may lead the beat by a frame. It must never trail it. The planner takes care of this; keep it if you edit `frames`.
- Under 100 BPM cut on beats and half beats; over 150 BPM think in half time, or it turns to flicker.

## From shot to shot
- Change size by at least one step (wide, medium, close) or change the subject.
- **Match movement**: cut a pan to the right into something else moving right. Opposite directions feel like a collision; use that once, on purpose.
- **Match shape**: wheel to sun, door to door, eyes to horizon. Look for one of these in the sheets; it is what people remember.
- Keep the eye in the same area of the frame across fast cuts, above all in vertical video.

## Speed
- Real slow motion needs 50 fps or more. From 24-30 fps, stay at 0.7 or faster: below that, fast hands and feet start to smear.
- Slow down impact, water, hair, fabric, smiles. Don't slow down walking or talking; it looks like a mistake.
- Speed ramp: enter fast, land slow on the beat. `[[0, 2.4], [0.4, 1.0], [0.55, 0.5], [1, 0.5]]` (for 50 fps and up; otherwise end at 0.8).

## Transitions
| Name | Use it when |
| --- | --- |
| cut | always, unless there is a reason |
| whip-left / whip-right | one of the two shots already pans that way, or the place changes |
| zoom | a push into the next phrase; at most two per film |
| flash | the drop, once or twice |
| dissolve | slow sections, time passing, shots longer than 1.5 s |
| dip | chapter change or before the final shot |

Effects inside a shot: `push-in` and `pull-out` give life to tripod shots, `punch` pulses with the beat (one shot in four at most), `impact` belongs on the drop only.

## By genre
| Film | Style, look | Notes |
| --- | --- | --- |
| Travel | travel; golden-film, vivid-travel | place, people, food, detail, view. Chronological works |
| Cars, bikes | hype; teal-orange, moody-dark | details in the build, the pull-away on the drop, rolling shots after it |
| Gym, sport | hype; moody-dark, teal-orange | effort in slow motion, impact on beats, faces |
| Wedding, family | cinematic, calm; golden-film, clean-pro | emotion over effects, no flashes, keep key sounds with `natural` |
| Event, party | energy; neon-night, vivid-travel | crowd, performer, crowd reaction |
| Product, food | cinematic; clean-pro | macro texture, light moving across a surface, product close to true colour |
| Property | calm; clean-pro | slow pushes, straight lines, wide first, no punch or whip |
