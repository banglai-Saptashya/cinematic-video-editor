# Speed, transitions and effects

## Smooth motion
At a constant speed, step through the source in whole frames whenever the wanted step is within 26 % of one. A clip of 30 frames a second in a 24-frame film then plays at 0.8 speed. A repeated or dropped frame now and then is what makes amateur edits stutter.

- **In-between frames**, when a slower speed needs them: warp both real frames to the output first, measure optical flow both ways (OpenCV's DIS, at a third of the size), move each along its flow and mix them. Where the two flows disagree, show the nearer real frame.
- **Blur for sped-up parts**, from about 1.5 times: smear along the measured flow over half the step, six samples. Fast motion without it looks like a glitch.
- Ease the changes in a ramp with a short Gaussian.

Keep the maps for the warp as 32-bit floats. With NumPy 2, multiplying by one of its own numbers silently makes them 64-bit, and OpenCV refuses them.

## Transitions
None of these needs the shots to overlap, except the dissolve. Lengths are for each side of the cut.

| Name | How |
| - | - |
| Whip | 0.17 s. The picture slides by up to half its width, speeding up, with a sideways blur of up to 40 % of the width. The next shot arrives from the other side and slows down |
| Zoom | 0.17 s. Out: scale up to 1.75 with a radial blur of 7 samples. In: from 1.3 down to 1 |
| Flash | White at 72 %, gone in about 0.15 s, on the first frames of the new shot |
| Dissolve | Half a second. Render that much extra of the first shot |
| Dip | A quarter of a second down, the same up |

## Movement inside a shot
All of these are part of the one warp, and only ever zoom in, so no edge shows.

- **Push in or pull out**: 3.5 % a second plus 1.5 %, up to 7.5 %, eased at both ends.
- **Pulse**: 4.5 % on each beat, gone in a tenth of a second.
- **Impact**: 7.5 % zoom that settles in a quarter of a second, a shake of about 1.3 % of the width at 11 to 13 Hz that dies in 0.16 s, a turn of under half a degree, and for the first few frames the red and blue channels half a percent apart.

## Titles
One short title is usually right. Write it as an ASS subtitle file and burn it in while encoding: a bold clean font, about 8.5 % of the short side, a soft fade in and out, wide spacing. Keep it between 15 and 70 % of the height in vertical films, because apps cover the rest.
