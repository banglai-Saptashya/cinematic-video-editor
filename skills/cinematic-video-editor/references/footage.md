# Watch the footage

## Read each file
Take size, rotation, frame rate, bit depth and colour tags from ffprobe. Swap width and height for clips turned by 90 degrees. Phones record a variable frame rate, so round the average to the nearest standard rate and convert to it while decoding. One broken file must never stop the edit: skip it and tell the person.

Untagged HD video has to be decoded as BT.709. FFmpeg's scaler assumes BT.601 otherwise, which shifts skin and greens.

## Measure
Decode once, at 512 pixels on the long side and at most 30 frames a second. For each frame:

| What | How |
| - | - |
| Focus | 98th percentile of the Laplacian, compared with the clip's own best frames. Under about half of them is blurred |
| Light | Median brightness, 2nd and 98th percentile, share of clipped pixels |
| Camera movement | From `stabilising.md` |
| Action | Move the previous frame by the camera movement, subtract it from this one, blur by 5 pixels, ignore differences under 7. The average is the action, its centre is where the action is |
| Cuts inside the file | A 64 x 36 colour version that differs from the last by over 14 levels and over three times its neighbours |

**Shake** is what no smooth move explains: add up the camera movement into a path, subtract a cubic Savitzky-Golay fit over 1.3 seconds, and take the RMS of the rest as a percentage of the frame width. Under 0.03 is a tripod or gimbal, up to 0.12 handheld, up to 0.45 shaky, and more is wild. Run the proof from `stabilising.md` on every two seconds, because a pouring arm or a conveyor belt looks just like camera movement.

## Moments
Work inside each continuous take. Leave out the first 0.35 and last 0.45 seconds of longer takes, where the camera wobbles from pressing the button.

Score each frame: focus x light x steadiness, times 0.6 plus 0.4 of the action. Take the best windows of 2.6 seconds that don't overlap, about one for every 3.4 seconds of footage and eight per clip at most. Note the peak of the action in each, and whether the camera is still, panning, tilting, pushing in or pulling out.

## Contact sheets
Two moments per row, three frames each, about 150 pixels high. Under each: id, clip name, times, peak, shake, camera movement, frame rate. Twenty moments per sheet stay readable.

## Warnings worth giving
- Grey blacks, no bright whites and little colour: log footage, see `colour.md`.
- Under 720 pixels on the short side: it will look soft, above all in vertical.
- Shake over 0.45: use the calmer moments. Motion blur can't be repaired.
- Less usable footage than film: suggest a shorter film or more clips.
