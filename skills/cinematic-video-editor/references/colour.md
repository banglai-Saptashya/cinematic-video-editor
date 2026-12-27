# Colour

For each shot, build one 33-point 3D table that does everything in this order, and apply it with FFmpeg's lut3d filter (tetrahedral) at 10 bits or more, before going down to 8 bits with dithering: decode the camera profile, balance the shot, apply the look.

## 1. Decode the camera
Normal footage needs nothing. For the rest, turn the code value into scene light (middle gray is 0.18), convert the primaries to Rec.709, pull negative values towards gray instead of clipping them, then apply the display curve: the Rec.709 curve up to 0.62, and above it a soft roll-off, 0.62 plus 0.38 times one minus e to the power of minus (x - 0.62) / 0.38.

| Profile | Middle gray sits at | Primaries |
| - | - | - |
| HLG (phone HDR) | 38 % | Rec.2020 |
| PQ (HDR10) | 203 nits is diffuse white | Rec.2020 |
| Sony S-Log3 | 41 % | S-Gamut3.Cine |
| Apple Log | 49 % | Rec.2020 |
| DJI D-Log | 40 % | D-Gamut |
| Panasonic V-Log | 42 % | V-Gamut |
| Canon C-Log3 | 34 % | Cinema Gamut |
| Fujifilm F-Log | 46 % | Rec.2020 |
| ARRI LogC3 | 39 % | Wide Gamut 3 |

Use the maker's published formula, and test it: the code value in the table has to come out at 0.18. Canon's gives 0.2 unless you multiply by 0.9. Phone HDR is tagged in the file. Log usually isn't, so look at the picture, and ask the person for the camera setting if two would fit. For a flat profile you can't name, stretch black and white and raise saturation by half.

## 2. Balance the shots
Sample three frames per shot. Take the median shot of the film as the target, then move each shot part of the way:

- **Black and white points**: about 70 % of the way to 2 % and 94 %, by no more than 0.07 and 0.12.
- **Middle brightness**: a gamma between 0.62 and 1.55, at 70 % strength. A shot that is really dark only goes about halfway, so that night stays night.
- **White balance**: measured on pixels with little colour only, or a sunset turns gray. At 40 % strength, 0.84 to 1.19 per channel.
- **Saturation**: at 35 % strength.

Remember the target with the project, so that fixing one shot never shifts the others. Correct a stubborn shot by hand.

## 3. The look
Work on brightness for contrast, and on colour separately. Protect skin (hue near 22 degrees, medium saturation): it gets a fifth of the hue changes and half of the tint.

| Look | Contrast | Shadows | Highlights | Colours |
| - | - | - | - | - |
| Teal and orange | Strong, 0.26 | Red -0.03, blue +0.03 | Red +0.03, blue -0.03 | Greens darker and less saturated, blues towards teal |
| Clean | 0.18 | Barely cool | Barely warm | Greens slightly calmer |
| Golden | 0.16, black lifted 3 % | Slightly cool | Red +0.04, blue -0.04 | Greens towards olive, blues muted |
| Moody | 0.32, a little darker | Cool | Slightly warm | Saturation 0.82, greens halved |
| Vivid | 0.22 | Slightly cool | Slightly warm | Saturation 1.2 |
| Neon | 0.24 | Blue +0.04 | Slightly magenta | Magenta and cyan up, greens down |
| Black and white | 0.34 | - | - | None, always at full strength |

Contrast is an S-curve on brightness: subtract that amount times sin(2πy) / 7. Use 80 % of the look by default, 50 % for subtle. Reduce saturation in the brightest fifth, so that whites stay clean. Judge skin first, then anything that should be white or gray, then the mood.

## 4. Over the whole film
In this order, lightly: sharpen (0.35 with a 1.1-pixel radius), a soft glow around highlights over 165 of 255 (worked at quarter size), a vignette that darkens the corners by about a seventh, and fine grain that changes every frame. Noisy low-light clips get less sharpening and a little more grain.
