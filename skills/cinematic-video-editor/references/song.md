# Hear the song

Decode to mono at 22,050 Hz. Work with a hop of 256 samples and a window of 2,048.

## Beats
1. **Onset curve.** Three mel bands: low (25 to 140 Hz), middle (200 to 2,500 Hz), high (3,000 to 10,000 Hz). In each, take the log, keep only the rises from frame to frame, subtract 0.8 of a two-second running average, drop what falls below zero, and scale by the 97th percentile. Add them as 1.1 low, 0.9 middle, 0.7 high.
2. **Tempo.** For every tempo from 60 to 200 in steps of 0.25, measure how strongly the onset curve pulses at that rate (its Fourier component), in 12-second pieces, averaged. Add 0.6 of the strength at double the rate, 0.35 at half and 0.25 at four times. Weight by a bell curve on a log scale centred on 118 BPM, 0.62 octaves wide. Refine the winner in steps of 0.02.
3. **Beats.** Run librosa's dynamic-programming beat tracker on the onset curve with that tempo and a high tightness of 600. Its default guess alone gets the tempo or the bars wrong on many songs.
4. **Off-beat check.** Compare low onsets and chord changes on the beats with the points halfway between them. If the halfway points are clearly stronger (by 15 %), move everything by half a beat.
5. **Straighten.** Fill gaps by dividing them evenly and extend the grid to both ends of the song. Snap each beat to the strongest onset within 30 ms, using a fine hop of 64 samples, and take 7 ms off, because onset curves peak slightly late. Then fit a straight line through each beat and its eight neighbours on both sides, and use the line where the median error is under 15 ms. Nearly all modern music runs on a steady click, so this brings the error down to a few milliseconds.

## Bar lines
Assume four beats to a bar and score the four possible positions of beat 1. Turn each clue into standard scores over the whole song, average it per position, and add:

| Clue | Weight |
| - | - |
| Low onset (kick) on 1, plus 0.3 of the one on 3 | 0.7 |
| Snare: middle and high onset minus 0.8 of low, on 2 and 4, minus 0.4 of what is on 1. Or 0.8 of it on 3 for half-time drums, whichever fits better | 0.7 |
| Chord change on 1: chroma of the two beats after against the two before | 1.3 |
| Change of overall sound, four beats after against four before | 0.5 |
| New bass note on 1 | 0.6 |

If the best position beats the second by less than about 0.35, you are not sure: look at the picture and move the bar lines by 1, 2 or 3 beats until drops start a bar. Drum-only tracks, waltzes and loose live playing often need this.

If no steady beat can be found, use a half-second grid and a calm style.

## Energy, sections and drops
- **Energy per beat**, 0 to 1: 0.4 loudness, 0.3 bass under 150 Hz, 0.15 treble over 4 kHz, 0.15 onset density. Map the 24 dB below the 95th percentile to 0 to 1. Average over each bar.
- **Sections** start on a bar where the next four bars differ from the last four in energy (weight 3) or timbre (MFCC distance, weight 0.12), at least four bars apart. Call each one low, middle or high against the loudest bar: high from about half to 0.85 of it, low under 0.6 of it or in the quietest third.
- **Drops**: bars where the energy of the next four minus the last two, plus 0.7 of the jump in bass, is over 0.18, and the new level is near the top of the song. Keep the strongest, four bars apart.

## Which part to use
Start and end on bar lines, within about 12 % of the length asked for. Prefer: high and varied energy, a drop about a third of the way in, a start on a new section, a length that is a multiple of four bars, and the song's own ending. Avoid a start in near silence.

## The picture
One wide image: waveform, energy curve, sections in colour with their level, tall marks for bars and short ones for beats, drops in red, the chosen part underlined.
