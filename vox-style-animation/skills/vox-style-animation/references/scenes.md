# Scenes and their fields

Contents: [The file](#the-file) · [Fields every scene takes](#fields-every-scene-takes) · [Marks](#marks) · [headline](#headline) · [document](#document) · [newspaper](#newspaper) · [photos](#photos) · [chapter](#chapter) · [collage](#collage) · [archive](#archive) · [parallax](#parallax) · [map](#map) · [map, flown](#map-flown) · [board](#board) · [detail](#detail) · [timeline](#timeline) · [count](#count) · [compare](#compare) · [quote](#quote) · [chart](#chart) · [screen](#screen) · [Icons](#icons)

Positions inside a picture (`crop`, `cut`, `focus`, `to`, `box`) are 0 to 1: x left to right, y top to bottom. Positions on screen are pixels in a 1920x1080 frame. Times are seconds from the start of the scene. Paths are relative to the storyboard file.

## The file

```json
{
  "title": "The day the dollar left gold",
  "theme": "vox",
  "scenes": [ { "id": "hook", "type": "headline", "say": "...", "text": "..." } ]
}
```

`theme` is `vox` or `ez`. `art` sets what this film is made of: `{ "map": "atlas", "wall": "felt" }`, the look of every flown map and every board. `lang` (`en` or `mn`) is detected from the words. `sound` true or false overrides the theme; leave it out.

## Fields every scene takes

| Field | Meaning |
|---|---|
| `id` | short name, used for the clip file and `--only` |
| `type` | one of the scenes below |
| `say` | the script words spoken over this scene, unchanged. Sets the length and the timing of marks |
| `dur` | length in seconds. Use it to fit a recorded voice; otherwise leave it out |
| `pace` | reading speed, 1 is normal, 0.9 slower |
| `lead` | silence before the first word, 0.35 |
| `out` | `cut` (default), `speed`, `clouds`, `paper` (a torn sheet is pulled across), `burn` (the film burns out in light), `fade`. The next scene answers all but `fade` by itself |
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

`image` or `video` (with `start`, in seconds, and `speed`, 1 as shot, 0.8 a little slower). A clip that changes shot inside the scene is refused with the exact second, so nothing unchosen slips in; `cuts: true` allows it. `tone`: `bw`, `sepia`, `color`, or `tv`, a tube set playing tape, for roughly 1960 to 2005. `push` (zoom over the shot, 1.07), `to` (point it drifts towards), `ratio` (1.37), `height`, `crop`, `focus`. Works with any video file on disk; `crop` and `focus` apply to video too. Get real film with `vox fetch search "..." --video` (see SKILL.md). Trim black borders and station marks with `crop`, and use `"tone": "color"` for colour film.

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

## map, flown

Give a map any of `path`, `look`, `routes`, `overlays`, `tilt`, `turn` or `title` and it becomes a flight over real ground. Everything from `map` above still works.

```json
{ "id": "road", "type": "map", "say": "...", "center": [104, 47], "span_km": 4200, "look": "atlas",
  "title": { "text": "In colour\n1913", "kicker": "A photographer on the steppe", "at": 0.5, "until": 3.0 },
  "overlays": [{ "image": "img/map1900.jpg", "at": 0.15, "until": 3.9, "points": [[0.558, 0.267, 106.45, 50.35], [0.564, 0.357, 106.92, 47.92], [0.53, 0.198, 104.28, 52.29], [0.731, 0.624, 116.4, 39.9]] }],
  "highlight": [{ "iso": "MNG", "style": "outline" }],
  "routes": [{ "points": [[106.45, 50.35], [106.2, 49.5], [106.92, 47.92]], "icon": "horse", "cue": "Khuree" }],
  "pins": [{ "lon": 106.92, "lat": 47.92, "label": "Khuree", "cue": "Khuree" }],
  "path": [{ "lon": 106.7, "lat": 49.0, "zoom": 6, "tilt": 38, "turn": -8, "at": 5.1, "dur": 2.3 }] }
```

- `path`: the stops of the camera, `{lon, lat, zoom, tilt, turn}` with `cue` or `at`. **`at` is the second the camera arrives**; `dur` is how long the move takes, so a move with `at` 5.1 and `dur` 2.3 leaves at 2.8. Left alone the engine picks the length from the distance. `{ "route": 0 }` follows the head of that route. `zoom` is counted from the opening view; about 15 from a 3000 km view shows one city. `tilt` leans the ground back, 0 to 60 degrees; `turn` is the compass turn and always finishes after the move, which is what makes the shot orbit. Six stops at most, and two or three are enough: wide, the country, hold, the town.
- `look`: `terrain` (dark satellite relief), `atlas` (printed school atlas with a strong blue sea), `paper` (quiet grey relief, best under colour), `night` (city lights). Set one for the whole film with `"art": { "map": "atlas" }` at the top of the storyboard.
- `highlight` also takes `style` `fill`, `hatch` or `outline`; `grow` `[lon, lat]`, where the colour starts and spreads from (an empire, an epidemic, a fire); `lift` (0.3 to 1) raises the country out of the map; `until`; `keep: true` so the colour stays when the camera dives in.
- `routes`: `points` `[lon, lat]`, `icon` (see Icons) riding at the head, `arc` (0.15 for a flight), `dash`, `color`, `label`, `cue` or `at`, `dur`, `until`.
- `overlays`: an old map laid exactly on the ground. `points` are at least four places you can find on both, `[x, y, lon, lat]`, x and y from 0 to 1 on the picture. Six or more give a better fit; spread them out. The engine says how many kilometres the worst one misses. It is refused when the fit is bad.
- `title`: the film's name on a swipe of marker. Also on `board` and `detail`. `text` (a line break is `\n`), `kicker`, `at` or `cue`, `until`, `x`, `y`, `size`, `color`.

## board

An investigation wall. The camera travels from one thing to the next and the rest goes dark.

```json
{ "id": "wall", "type": "board", "say": "...", "wall": "felt",
  "items": [{ "kind": "photo", "image": "img/rider.jpg", "name": "A rider", "role": "20 July 1913", "color": true },
            { "kind": "clipping", "headline": "...", "body": ["..."] }, { "kind": "strip", "text": "Urga, Mongolia" }],
  "links": [{ "from": 0, "to": 1 }], "path": [{ "item": 0, "cue": "photographer" }, { "item": 1, "cue": "people" }], "source": "..." }
```

`wall` is `felt`, `cloth`, `cork`, `kraft` or `desk`. `items`, 2 to 12: `photo` (`image`, `name`, `role`, `caption`, `color`, `xerox: true` for a photocopied look), `page` (`org`, `title`, `meta`, `body`, or `image`), `clipping` (`headline`, `body`), `note` (`text`, `color`), `strip` (one typed line). They hang themselves; `x`, `y`, `w`, `rot` override. `fix` is `pin`, `tape`, `clip` or `none`. An item can have one `mark`. `links` are red yarn between items, numbered from 0; use two or three, for connections the script actually makes, or the wall becomes a joke. `path` stops as in the map, by `item` or `x`, `y`. Typed pages and clippings need a `source`. `tilt` and `turn` set how the camera stands at the start, `frame: false` removes the viewfinder corners. The wide view always holds the whole wall.

## detail

"Look at this." One picture, old map or page, and the camera goes to each thing as it is named while the rest goes dark.

`image` or `pdf` and `page`, `crop`, `color: true`, `points`: 1 to 5 of `{ "x", "y", "r", "label", "role", "cue" }`, positions 0 to 1 in the (cropped) picture, `r` the radius of the spot. `ring: false` leaves out the pen circle, `zoom` sets how close, `side` puts the tag `left` or `right`. `back: true` pulls out again at the end. `table`, `border`, `spot` (how dark the rest gets). The picture has to be large enough to go into: about 2000 px for a zoom of 2.5. The engine refuses a blurry close-up. `tilt`, `turn` and `title` as in the flown map.

## timeline

A long printed strip; the red line runs to each date as it is said and the camera runs with it. `title`, `sub`, `events`: 2 to 7 of `{ "when", "text", "image", "crop", "name", "color", "cue" }`. They stand at equal steps; `scale: true` puts them at their true distances. Allow about 2.5 seconds per event. With 3.5 seconds left after the last date the camera pulls back until all of them (up to five) are in view; `back: false` stays on the last one. With a `title` the camera waits for it to be read before it leaves. `zoom`, `tilt`, `paper` if you need them.

## count

A number you can see.

- With icons: `per` (what one icon stands for), `unit`, `groups`: 1 to 5 of `{ "value", "label", "icon", "color", "cue" }`. One icon size for all rows, so lengths can be compared honestly. Best for 5 to 60 icons in all.
- Without icons the number runs up and lands: one group is a full-screen number (`circle: true` rings it), up to five share the frame. `from` sets where it starts.

With three rows or more the names stand beside the numbers, so keep them to one or two words. `prefix`, `suffix`, `decimals`, `title`, `sub`, `paper`. `source` is required.

## compare

`left` and `right`: `{ "image", "crop", "focus", "color", "title", "role", "value", "text", "cue" }`. Without an `image` a side is coloured paper. `mode` `split` (default): the first fills the frame until the second slides in along a torn edge. `wipe`: the same place then and now, the new picture pulled over the old (`slow`: seconds it takes, 1.5; `stop`: part of the old one left showing, 0 to 1); the two must be framed alike, so crop them until the horizon and the main building sit in the same spot.

## quote

`text` (the exact words), `name`, `role`, `source` (when and where; required), `marks`. `image` is a cut-out portrait, or a framed print with `cutout: false`; leave it out for words alone. Write "translation" in `role` when the words are not in the original language. The picture takes `cut`, `crop`, `focus` and `color` as in `collage`; `size`, `measure`, `reveal`, `paper` and `push` work as in `headline`.

## Icons

Cut from paper, used in `count` and on `routes`. Names: baby, bag, ballot, bank, barrel, boat, bolt, bomb, book, box, bread, building, bus, camel, car, child, city, clock, coin, cow, disk, document, drop, factory, family, ferry, fire, fish, flag, gem, goat, gold, heart, helicopter, helmet, horse, hospital, house, jet, laptop, meat, milk, money, mountain, people, person, phone, pick, pill, pin, plane, rice, rocket, satellite, scales, school, sheep, ship, snow, star, sun, tent, train, tree, truck, wheat, worker, wrench. Any single emoji works too.

## chart

```json
{ "id": "gold", "type": "chart", "say": "...", "kind": "line", "title": "The price of gold", "sub": "US dollars per ounce, annual average",
  "prefix": "$", "data": [[1970, 36], [1971, 41], [1972, 58]], "highlight": 1972,
  "note": { "x": 1971, "text": "gold window closes" }, "source": "LBMA annual averages" }
```

`kind` `line` or `bar`. `data` is a list of `[x, value]`; numeric x values are placed on a true scale. `highlight` is the x that gets the big number (default the last). `note` writes by hand with an arrow and finds a free spot; `side` and `up` override. `prefix`, `suffix`, `decimals`, `y0` (line charts only), `first: false` to hide the first value on a line. `source` is required. Say in `sub` what the number is and its unit. `note` also takes `size` (46; about 78 for the one number the scene is about). A run of years is labelled at round years plus both ends, and up to about 90 bars fit.

`follow: true` makes the camera ride the tip of a single line with the running value beside it, then step back to show the whole. Give it 8 seconds or more; `push` sets how close (2). `band` `{ "from", "to", "label", "cue" }` shades a period (a war, a recession); `bench` `{ "y", "label", "cue" }` rules a dashed line to beat (a record, a limit, an average).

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
