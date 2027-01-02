# How the look works

The style was studied from a tutorial on Vox and Netflix documentary graphics. This is what each technique is for, what the engine does, and what to change when it looks wrong.

## The techniques

1. **Real text.** Screen text is razor sharp and that gives it away. Printed text has slightly rough edges, a very slight blur, black at 98% instead of 100%, about 15% of the paper grain showing through, and a few paper fibres in the ink. Every printed word goes through this.
2. **Highlighting.** A marker stroke is wider than the words, uneven at both ends, streaky inside, and no two are alike. Circles overshoot and wobble. Marks are drawn on along the path the hand took, with their sound.
3. **Backgrounds.** Two collages. One: a cut-out building, sky cut into pieces behind it, old print dim in the paper, halftone, scratches. Two: black paper, one photo cut into shapes that overlap a little wrong, dashed guides. A collage sells an idea; for a proof show a document.
4. **Documents.** Folded corner, thin dark edge, shadow, specks, slight tilt, a stack beneath. Never perfectly solid, never perfectly straight.
5. **Archive film.** The gate weaves, the light flickers, the dust plate changes on every frame, corners are soft and dark. Runs at 18 frames a second.
6. **Newspaper.** Halftone photo, column rules, a masthead, blurred print where no real text is needed.
7. **Screen.** Lens curve, shallow focus, colour fringing, glow, visible subpixels, a slow roll, fresh noise.
8. **Camera.** Goes to what matters, and the lens hunts: soft on the move, sharp on arrival. Blur appears whenever the camera is fast.
9. **Parallax and transitions.** Layers at different depths. A speed cut leaves at top speed and the next shot picks up the same speed and direction. Clouds cover the frame completely before the picture changes.
10. **Map.** Dark ground, real relief, one strong colour, thin pale borders, condensed capitals for the main country and italics for the rest, clouds that part as the camera comes down.

11. **The flown map.** Camera keys for longitude, latitude, zoom, tilt and turn; the turn starts and ends late, so the shot is still orbiting when it arrives. Far ground goes hazy. Names, pins and routes stand on the ground and lean with it; the country's colour gives way as the camera dives in.
12. **The wall.** Photocopied black edges, typed strips, name tags (name in capitals, role in italics), thin viewfinder corners round the thing being looked at, everything else dimmed.
13. **Old maps.** Fitted to the real ground by places found on both, torn at the edge, then lifted away.
14. **Tape on a tube set.** Lines that will not hold still, colour that lags, noise at the foot of the picture. For about 1960 to 2005; before that it is film.
15. **Paper and fire.** A torn sheet pulled across by hand, or a burn-out in orange light, covers the frame completely before the picture changes.

Hand-made things move twelve times a second; only the camera is smooth. That contrast is a large part of the style.

## When something looks wrong

| You see | Do this |
|---|---|
| the title of a collage hidden behind the subject | shorter title, `title_y` smaller, or `subject_h` smaller |
| ragged cut-out | give `cut` with straight sides, or `crop` closer; a plain background helps |
| "no clear subject" error | another picture, or `cut` by hand |
| parallax edge smears | crop so the subject does not touch the frame edge, or smaller camera `move` |
| camera too close on one word | `zoom` on that mark, 1.3 to 1.6 |
| two marks fight | drop one, or split the scene |
| map label off screen | `label_at` near the place the camera ends |
| a mark comes too early or late | `cue` with the words it belongs to, or `at` |
| arrangement is unlucky | another `seed` |
| a subtitle covers something | move the content up in that scene (`y`, `focus`), or shorten what stands at the bottom; subtitles sit above the source line, 2 lines at most |
| something flashes for single frames | run the joined film through a frame-by-frame brightness check before you send it; contact sheets miss it |
| an archive clip is refused for changing shot | news films cut every two to four seconds: move `start` past the cut, or stretch the good part with `speed` 0.6 to 0.9 |
| the flight starts before the words | `at` is the arrival; make it later or `dur` shorter |
| the old map sits crooked | more points, six to twelve, spread to all sides; use towns and lake corners, not borders |
| the map is a blur of relief at the end | less `zoom`, or a `look` with towns (`night`) |
| the wall looks like a film cliché | fewer `links`, `wall: "felt"`, `strip` and `xerox` in place of pins |
| icons too small to read | larger `per`, or fewer groups |
| scene feels empty | raise `size`, or join it with the next beat |
| scene feels rushed | split the sentence or set `pace` 0.9 |

## Changing the engine

Each look lives in one place under `voxkit/`: `type.py` (`printed` is the ink), `marks.py`, `textures.py`, `theme.py` (colours and type), `stage.py` (camera, transitions, lens), `camera.py` (flights and orbits), `icons.py`, then `pages.py`, `pictures.py`, `maps.py`, `flight.py` (flown maps), `board.py`, `facts.py` (timeline, count, compare, quote), `chart.py`, `screen.py` for the scenes. Baked textures are kept in `~/.cache/voxkit/bake`; change the key string in the `cached((...))` call when you change what a texture looks like. A new scene is a class with `build` and `draw`, registered in `render.py` (`classes` and `KEYS`).
