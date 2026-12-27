# Steady the shot and frame it

Do stabilising, cropping to the new shape and zoom effects in one warp per frame. Each extra warp softens the picture.

## Camera movement
Work on gray frames, 640 pixels on the long side, at the clip's own frame rate, with 0.4 seconds extra on both sides of the shot.

1. Take up to 14 corners from each cell of a 6 x 4 grid, so that the background always gets a vote.
2. Follow them into the next frame with pyramidal Lucas-Kanade (21-pixel window, 4 levels), and back again. Keep points that return to within 0.7 pixels.
3. Fit shift, rotation and scale with RANSAC, at a 0.8-pixel threshold, about the frame centre.
4. If the winning shift is over 1 pixel but more than 28 % of the points, spread over the frame, did not move at all, the camera was still and a big subject won the vote. Use zero.

## The smooth path
Add the movements into four paths: across, down, rotation, scale. Replace each with the closest path made of still, steady and gently accelerating pieces, which is what a tripod or slider would do. As a linear programme (SciPy's HiGHS solver does it in moments): minimise the absolute speed (weight 8), acceleration (1) and jerk (60), and keep the path within these limits of the real one:

| | Limit |
| - | - |
| Across, down | 80 % of the margin that a 1.24 zoom gives |
| Rotation | 1.6 degrees |
| Scale | 2 % |

Round the corners with a Gaussian of 0.22 seconds. Leave the shot alone if its shake is under 0.02 % of the width.

**Chain the matrices exactly.** The correction for each frame is the smooth step, times the last correction, times the inverse of the real step. Adding up shifts and angles separately leaves a visible wobble.

## Prove that it helped
Compare frames 1 and 5 apart, before and after, on small gray copies. Split the difference into 12 x 8 blocks and take the median block. With the right movement the background sits still and the number drops. If it doesn't, the tracker followed a moving arm or a passing car: turn stabilising off for that shot.

## The crop
Find the smallest zoom at which one steady offset keeps the crop inside the picture for the whole shot, stepping by 1 %. Don't let the crop drift along its limits, because that brings the shake back. Allow a zoom of 1.08 plus 0.8 times the shake percentage, between 1.10 and 1.24. If it still doesn't fit, reduce the correction to 85, 70, 50, then 30 %. Never show an empty edge.

Centre the crop on the focus point you noted. Without one, follow the centre of the action, pulled towards the middle and smoothed over 0.75 seconds, and hold still if it travels less than 10 % of the frame. A shot that is only slightly handheld can keep some life at 60 % strength.

## Speed
Use cubic interpolation for the warp. Lanczos is many times slower in OpenCV and looks the same here. Shrink big sources to just above the size needed before warping. Decode a shot as a stream and keep only the last few frames in memory, because a few seconds of 4K fill it. Render shots in parallel, one per processor core.

Very fast shutter wobble (jelly) needs the camera's gyro data. For GoPro, DJI or Insta360 clips, the free desktop app Gyroflow does that well before the edit.
