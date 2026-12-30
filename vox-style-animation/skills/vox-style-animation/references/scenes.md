# Scenes and their fields

Contents: [The file](#the-file) · [Fields every scene takes](#fields-every-scene-takes) · [Marks](#marks) · [headline](#headline) · [document](#document) · [newspaper](#newspaper) · [photos](#photos) · [chapter](#chapter) · [collage](#collage) · [archive](#archive) · [parallax](#parallax) · [map](#map) · [chart](#chart) · [screen](#screen)

Positions inside a picture (`crop`, `cut`, `focus`, `to`, `box`) are 0 to 1: x left to right, y top to bottom. Positions on screen are pixels in a 1920x1080 frame. Times are seconds from the start of the scene. Paths are relative to the storyboard file.

## The file

```json
{
  "title": "The day the dollar left gold",
  "theme": "vox",
  "scenes": [ { "id": "hook", "type": "headline", "say": "...", "text": "..." } ]
}
```

`theme` is `vox` or `ez`. `lang` (`en` or `mn`) is detected from the words. `sound` true or false overrides the theme; leave it out.

## Fields every scene takes

| Field | Meaning |
|---|---|
| `id` | short name, used for the clip file and `--only` |
| `type` | one of the scenes below |
| `say` | the script words spoken over this scene, unchanged. Sets the length and the timing of marks |
| `dur` | length in seconds. Use it to fit a recorded voice; otherwise leave it out |
| `pace` | reading speed, 1 is normal, 0.9 slower |
| `lead` | silence before the first word, 0.35 |
| `out` | `cut` (default), `speed`, `clouds`, `fade`. The next scene answers `speed` and `clouds` by itself |
| `in` | only needed for `fade` at the start of the film |
| `dir` | direction of a speed cut, `left` or `right` |
| `label` | torn paper chip, bottom left: names the place or person on screen |
| `source` | small chip under it. The word "Source:" is added for you |
| `focus_hunt` | false stops the lens going soft on camera moves |
| `seed` | another number gives another arrangement, tear and stroke |

## Marks

`marks` is a list. At most one `highlight` and three marks in all.

```json
"marks": [
  { "kind": "highlight", "on": "suspend temporarily the convertibility" },
  { "kind": "circle", "on": "temporarily", "cue": "one careful word" }
]
```

- `kind`: `highlight`, `circle`, `underline`, `strike`, `box`, `arrow`.
- `on`: the words exactly as printed on the page. They may run over a line break.
- `box`: `[x0, y0, x1, y1]`, only on scanned pictures, where there are no words to find.
- `cue`: words from `say` that the mark lands on. Without it, `on` is looked up in `say`. `at` sets the second by hand.
- `color`: `yellow`, `red`, `blue`, `teal`, `black`, `white`, or a hex value. `double` underlines twice. `zoom` sets how close the camera goes for this mark; `stay` keeps the camera where it is. For arrows: `from` (`right-below`, `left-above`, ...), `len`, `bend`.

## headline

The words are printed on newsprint and land as they are spoken.

```json
{ "id": "claim", "type": "headline", "say": "By the 1960s, there were more dollars in the world than America had gold to cover.",
  "text": "More dollars in the world than gold to cover them",
  "marks": [{ "kind": "highlight", "on": "than gold to cover them" }] }
```

`text` (up to about nine words), `sub` (one line below), `kicker` (small red capitals above), `paper` (`newsprint`, `white`, `cream`, `aged`, `kraft`, `black`, `slate`), `align` (`left`, `center`), `size` (upper limit, 168), `measure` (line width), `push` (camera move, 1.06), `reveal` (`none` shows all words at once).

## document

A sheet of paper on a cutting mat, more sheets under it. The camera starts wide and goes to each mark in turn.

Typeset it: `org` (small capitals at the top), `title`, `meta` (author, date), `body` (list of paragraphs), `size` (body size, 25; use 30 to 36 for a short quote).
Or show the real page: `pdf` and `page`, or `image` and `crop`. Words in a PDF with a text layer can be marked with `on`; on an image use `box`.

Also `table` (`grid`, `cork`, `desk`, or a paper name), `stack` (sheets underneath, 2), `tilt` in degrees, `mark_start` (earliest mark, 1.5), `wide` (opening zoom), `title_size`.

Lines under your text are filled with blurred print, so the page looks full without inventing words.

## newspaper

```json
{ "id": "press", "type": "newspaper", "say": "The next morning ...", "date": "Monday, August 16, 1971", "edition": "Recreated page",
  "headline": "The dollar is cut loose from gold", "deck": "President suspends convertibility",
  "body": ["First paragraph.", "Second paragraph."], "photo": "img/treasury.jpg", "focus": [0.5, 0.55], "caption": "The Treasury",
  "marks": [{ "kind": "highlight", "on": "cut loose from gold" }] }
```

`masthead` defaults to a neutral invented name; do not use the name of a real paper. `photo_crop`, `photo_ratio` (height over width, 0.62), `align`, `headline_size`, `table`, `stack`, `tilt`, `mark_start`, `wide`. `persp` is the slight lean of the page (-0.00005); leave it unless the page should lie flat (0).

## photos

`photos`: 1 to 5 of `{ "image", "caption", "crop", "focus", "ratio", "color": true, "cue" }`. They drop in one by one, spread over the line, or on their `cue` words. Placed automatically; `x`, `y`, `w`, `rot` override. `table`: `kraft` (default), `cork`, `grid`, `desk`.

## chapter

`title`, `steps` (2 to 6 short names on the timeline, spaced evenly), `active` (which one, counting from 0), `number`.

## collage

`style: "skyline"` (default): a halftoned cut-out in front of torn pieces of sky, with the title half behind it.

- `image`, plus `cut` (polygon of straight scissor cuts, best for buildings) or nothing (automatic mask, best for people and objects), `crop`.
- `title` (one to three short words), `title_y`, `title_size`, `title_color`.
- `sky` with `sky_crop` (your own picture for the pieces), `tint` (two colours, dark and light), `pieces` (6), `back` with `back_cut` or `back_crop` (a second, dim cut-out), `ground` (paper), `subject_w`, `subject_h`, `subject_x`, `sink` (how far it sits below the edge).

`style: "shapes"`: one photo cut into nine overlapping shapes on black paper with dashed guides. `image`, `focus`, `title`, `title_y`, `color: true` for full colour, `tint`.

## archive

`image` or `video` (with `start`). `tone`: `bw`, `sepia`, `color`. `push` (zoom over the shot, 1.07), `to` (point it drifts towards), `ratio` (1.37), `height`, `crop`, `focus`. Works with any video file on disk; `crop` and `focus` apply to video too. Get real film with `vox fetch search "..." --video` (see SKILL.md). Trim black borders and station marks with `crop`, and use `"tone": "color"` for colour film.

## parallax

`image`: split into subject and background here. Choose a picture with one clear subject standing in front of something, and `crop` until that is what you have. `focus` keeps a point in frame. `title` stands between the layers and finds a place where the subject covers only a little of it; `title_x`, `title_y` override. `move`: `in`, `left`, `right`, `up`. `tone`: `color` or `bw`. `screen: false` removes the display texture.

Or supply `layers`: `[{ "image", "depth", "x", "y", "w", "cut": true }]` from back to front. Depth 0.5 is far, 1 is normal, 1.4 is near.

## map

```json
{ "id": "where", "type": "map", "say": "Mongolia sits between two giants.", "center": [104, 46], "span_km": 6500,
  "to": { "lon": 104, "lat": 45.5, "zoom": 1.9 },
  "highlight": [{ "iso": "MNG", "label": "Mongolia", "color": "red" }],
  "labels": [{ "text": "China", "lon": 104, "lat": 38.5 }, { "text": "Russia", "lon": 110, "lat": 51.8 }],
  "arrows": [{ "from": [106, 44], "to": [112, 39] }],
  "pins": [{ "lon": 106.9, "lat": 47.9, "label": "Ulaanbaatar" }], "source": "Natural Earth" }
```

- `center` is `[longitude, latitude]`; `span_km` is the width of the opening view, 300 to 15000.
- `to` is where the camera goes: `zoom` 1.2 to 3, optional `at` and `dur`.
- `highlight` fills a country (ISO three-letter code; `red`, `green`, `purple`, `gold`, `blue`, `teal` or hex). Its name is placed in the widest free strip. A map centred near longitude 180 shows the Pacific with America on the right; there give both countries `label_at`. If the camera ends on a part of a big country, give `label_at` `[lon, lat]` and `label_w` (width in pixels before zoom).
- `labels` are the quiet names: `kind` `country`, `sea` or `city`. Put them where the camera ends up; a name fades out when the camera leaves it at the edge.
- `arrows`, `pins` take `cue` or `at`. A pin's `side` is `right` or `left`. `clouds: false` clears the sky.
- Borders are Natural Earth's; they follow who controls a place on the ground. For a disputed region check that the drawing matches what the script says, and tell the user.

## chart

```json
{ "id": "gold", "type": "chart", "say": "...", "kind": "line", "title": "The price of gold", "sub": "US dollars per ounce, annual average",
  "prefix": "$", "data": [[1970, 36], [1971, 41], [1972, 58]], "highlight": 1972,
  "note": { "x": 1971, "text": "gold window closes" }, "source": "LBMA annual averages" }
```

`kind` `line` or `bar`. `data` is a list of `[x, value]`; numeric x values are placed on a true scale. `highlight` is the x that gets the big number (default the last). `note` writes by hand with an arrow and finds a free spot; `side` and `up` override. `prefix`, `suffix`, `decimals`, `y0` (line charts only), `first: false` to hide the first value on a line. `source` is required. Say in `sub` what the number is and its unit. `note` also takes `size` (46; about 78 for the one number the scene is about). A run of years is labelled at round years plus both ends, and up to about 90 bars fit.

**Two or three lines against each other** use `series` in place of `data`:

```json
{ "id": "power", "type": "chart", "say": "America peaked after 1945 ... China climbs from 1980 ...", "title": "Relative standing of great powers", "sub": "index, 1 = the highest in history",
  "series": [ { "name": "USA", "color": "blue", "data": [[1945, 0.97], [2020, 0.82]], "cue": "America" },
              { "name": "China", "color": "red", "data": [[1945, 0.2], [2020, 0.72]], "cue": "China" } ],
  "ring": { "x": 2020 }, "source": "..." }
```

Each line is drawn when its name (or its `cue`) is said, and its name is written where there is room. `ring` circles the lines at that x and the camera ends close on it. `push` sets how close: 1.9 with a ring, still without one; between 1.04 and 1.5 is refused because it would cut through the title. A series scene needs about 3 seconds more than its sentence takes to say when it has a ring, so give it a long sentence or a `dur`.

## screen

`site`, `section`, `title`, `byline`, `body`, `photo`; or `image`, a real screenshot, with marks by `box`. The pointer travels to the first mark. The highlight is thinner and sits low on the line, as a screen highlight does. Not available in the EZ look.
