---
name: vox-style-animation
description: Turns a script into finished documentary animation in the style of Johnny Harris and Vox, rendered as real video files (full film plus one clip per scene, 1080p, 30 fps). Maps the camera flies over, tilts and orbits, old maps laid on real terrain, routes, city lights; investigation boards, marked documents, newspapers, photo cards, timelines, icon counts, then-and-now comparisons, quotes, hand-drawn charts the camera rides, collages, archive film, old TV, parallax, paper tears, light burns, built-in sounds. Use this skill whenever the user hands over a script, narration or story and wants it animated like Johnny Harris, Vox or a Netflix explainer, or asks for a map animation, a paper texture look, a highlighter on a document, a newspaper animation, an evidence board, a kinetic headline, an animated timeline or chart, archive treatment or documentary B-roll, even if they never say "Vox". Also use it for "EZ" or "EZ Эдийн Засаг" in this paper documentary treatment. Works for English and Mongolian scripts.
---

# Vox-style animation

**Johnny Harris is the first model for this skill, Vox the second.** The user gives a script. You turn it into a storyboard file, render it, look at the frames, fix what is wrong, and hand over the video. The engine (`voxkit`) draws everything itself; no AI video generator is involved, so words, numbers and maps are exact.

**The one idea behind the style: if you can't touch it, it doesn't belong in the frame.** Paper looks like paper, ink sinks into it, a screen looks like a screen that somebody filmed. A clean digital element on a clean background is what makes an imitation look cheap. The engine already treats every surface; your job is to choose what the viewer is looking at.

## Before the storyboard: three decisions

These come from how Johnny Harris works (`references/sources.md` has the details and the research behind them).

1. **The promise.** The title asks or promises something. The first minute says it in pictures and the last scene keeps it. Write it down in one line; the opening and the ending are chosen from it ("Openings" and "Endings" in `references/sources.md`).
2. **Two columns.** Put every sentence of the script next to *one* thing to see, and write what the thing is, not what the scene type is: "the page with the signature", "the road from Kyakhta". If you cannot name a thing, the beat is a headline. The user's words stay as they are.
3. **The ingredients of this film.** Each film gets its own small set of materials, taken from its subject: one map look, one wall, one or two papers, one recurring object or place. Set `"art": { "map": "...", "wall": "..." }` and keep to it; do not use every effect the engine has.

## Workflow

`VOX=<this skill's folder>/scripts/vox`. The first call installs what it needs (about a minute).

1. **Read the script and split it into beats.** One beat is one thing to look at: usually one sentence, 3 to 9 seconds. Keep the user's words exactly; put them in `say`. If the script has a factual slip, tell the user and do not silently rewrite it.
2. **Pick a scene for each beat** from the table below. Ask what the sentence *is*: a claim, a proof, a place, a number, a person, an idea.
3. **Collect what the scenes need**: pictures, exact quotes, exact data, sources. See "Pictures and facts".
4. **Write `story.json`** in a new folder for the film, pictures in `img/` next to it. Read `references/scenes.md` for every scene's fields before you write; unknown fields are refused with a message that says what is allowed. `examples/dollar/story.json` is a complete film to start from.
5. **`$VOX story.json --stills`** makes one contact sheet per scene in `out/stills/`. Open every one and check it against "Look before you render". This takes seconds per scene; a render takes minutes, so find the problems here.
6. **`$VOX story.json`** renders. Expect 8 to 10 seconds of work per second of film on 4 cores, so about 10 minutes for a one-minute film: run it in the background. After a fix, `--only id,id` re-renders just those scenes and joins the film again. `--draft` gives a fast half-size preview.
7. **Look at the result**: pull a few frames from `out/video.mp4` around the cuts and marks.
8. **`$VOX subs story.json`** puts the script on the film as subtitles (`out/video-subtitled.mp4`) and writes `out/subtitles.srt` for YouTube. Nothing is rendered again, so run it after every change to the film or its words. Look at one frame per subtitle: no line may cover a number, a name or a mark. Then send the subtitled film and say where the clean one and the clips are.

Do not come back with questions you can settle yourself: pace, scene choice, colours and transitions are your decisions. Ask only when the script cannot be animated without the answer, such as a quote with no source or a number that contradicts itself.

## Which scene

| The sentence is | Use | Why |
|---|---|---|
| a claim, a question, a hook | `headline` | words land as they are said, then one phrase gets the marker |
| proof: law, report, letter, speech, filing | `document` | "to show a proof you need to show a document" |
| news, a public reaction, a date everybody remembers | `newspaper` | puts the event in its day |
| an idea, an institution, a theme | `collage` | cut-outs sell an idea, but never use one as proof |
| people or places to introduce | `photos` | prints dropped on a table, 1 to 5 |
| the past, seen | `archive` | still or video turned into old film |
| a place, a route, a neighbour, a distance | `map` | real terrain and borders; with `path` the camera flies, leans and orbits |
| how a place used to be drawn or divided | `map` with `overlays` | the old map lies exactly on the real ground, then gives way to it |
| several people, papers and places that belong together | `board` | the camera travels along a wall of evidence |
| "look at this": one object with telling details | `detail` | the rest goes dark, the camera goes to each thing as it is named |
| three or more dates in a row | `timeline` | the red line runs from date to date |
| how many, how much more | `count` | one icon stands for so many; or one number runs up and lands |
| then and now, this against that | `compare` | two sides of one frame, or the new pulled over the old |
| somebody's exact words | `quote` | the words large, the person beside them |
| a number over time, two rivals on one graph | `chart` | drawn by hand on exact axes; `follow` lets the camera ride the line |
| something found online, a post, a page | `screen` | looks filmed off a display |
| a mood, an opening, a closing line | `parallax` | one photo split in depth, title between the layers |
| a new part of the story | `chapter` | timeline card with a red progress line |

Rhythm matters as much as choice. Never run the same scene type three times in a row. Alternate wide and close, picture and text. A one-minute film wants 7 to 11 scenes. Put the most tangible thing you have (a real document, a real photograph) near the start.

## Rules of the style

- **One highlight per scene.** With two, nobody knows where to look. The engine refuses a second one. A highlight plus one pen circle on a single word inside it is the strongest combination.
- **Highlight the words that carry the point**, 2 to 7 of them, not the whole sentence.
- **Marks follow the voice.** A mark on words that also appear in `say` is timed to them automatically; otherwise give it `cue` with the words it should land on.
- **Transitions are punctuation.** Plain cuts by default. `speed` when two shots belong to one thought, `clouds` for a jump in place or time, `paper` to turn to a new subject, `burn` in or out of old film, `fade` at the end. Two or three in a minute are plenty. A transition is set as `out` on the first scene; the next one answers it automatically.
- **A camera move has a reason.** Going in stresses one place, pulling out gives the overview, travelling compares or adds. A flight is wide, country, hold, place: two or three stops, with the words spoken during the hold. If a map has nothing to say about distance, shape or neighbours, use something else.
- **One idea per map, chart or wall.** The next idea gets the next scene.
- **Yarn is a spice.** Red strings on a board only for links the script makes, two or three at most; many walls are better with none.
- **Numbers become things.** Under about 60 use icons, above that a running number with something known beside it. Icons only stand for quantities; they are never decoration.
- **Labels tell, sources prove.** `label` names what is on screen, `source` says where it came from. Give every photo, quote and chart a source.
- Short text on screen. If a headline needs more than nine words, the scene is a document.

## Pictures and facts

This style looks like evidence, so the content has to be true.

- Find pictures with `$VOX fetch search "..." --from loc` (Library of Congress) or `--from commons` (Wikimedia Commons), download with `$VOX fetch get <page> img/name.jpg`. Credits are kept in `img/credits.json`. Check the date and the licence it prints, and look at the picture: a search hit is not proof that it shows what the script says. Pictures the user supplies come first.
- More places to look: `--from kahn` (colour photographs of 1909 to 1931 from some fifty countries, search in French), `--from europeana` (museums of Europe).
- **Real film**: `$VOX fetch search "..." --video --from commons`, `archive` (Internet Archive) or `europeana`. Then `$VOX fetch look <id> sheet.jpg` draws a contact sheet with the time under every frame, and `$VOX fetch get <id> img/name.mp4 --start 72 --length 8` cuts the piece and keeps the credit. Use it in an `archive` scene. The tool stops at film that is not clearly free. Pass `--ok "reason"` only when you know who made it and why it may be used, never just to get past the stop; if it needs a permission, tell the user whom to ask.
- For anything about Mongolia read `references/mongolia.md` first: checked film and photographs with their ids, and whom to ask for the rest.
- Wikimedia refuses most requests for original files, so the tool takes its standard sizes. It also allows few requests a minute and may ask for a wait of up to three minutes; the tool waits. Do one download at a time, in the background, while you write the storyboard. If a web search tool is available, use it to find exact file names first.
- `$VOX pick img/name.jpg grid.jpg` draws a 0 to 1 grid over a picture so you can read off `crop`, `cut`, `focus` and `box` values. Crop scan borders and handwritten numbers away.
- **Never fake a record.** `document` and `newspaper` pages you typeset must be readable as recreations: quote exactly, name the source, keep the neutral masthead, and write "Transcript excerpt" or "Recreated page" where the real thing would carry a seal or a logo. To show the real page, use the scan or PDF itself (`image` or `pdf`).
- Do not put a real person in a place or a pose they were not in, and do not invent a quote, a post or an article for `screen`.
- Charts need real values and a source. The engine plots them exactly and starts at zero unless you set `y0`. If you only have two numbers, say them in a headline.

## Look before you render

Open each contact sheet and ask:

- Is the marked phrase in frame, readable, and fully covered by its mark?
- Does any text sit on other text, on a line, on a face, or half behind something so that the word is lost?
- Is the subject of the photo in the frame, and is the cut-out clean? For buildings give a straight-sided `cut`; for people and objects crop closer so the automatic mask has one clear subject.
- Can you read the smallest text at phone size?
- Is there anything a viewer would take for a real document that is not one?
- On a flight: does the camera arrive when the place is named, and is the label readable once it is there?

Contact sheets show four moments only, and mistakes hide at the very start and end of a scene. For a scene with several camera stops, also render `--draft --only id` and watch the move.

Errors name the scene and say what to change. `FitError` means the words do not fit at a readable size: shorten them, never shrink them.

## Sound

Marker, pen, paper, stamp, whoosh, click and projector sounds are made by the engine and placed on the action. They are mixed into the video and every clip, and saved apart as `out/sound-effects.wav`. There is no music and no voice. Files dropped in `assets/sfx/` replace the built-in sounds.

## What the user gets

In `out/`: `video.mp4` (whole film), `clips/01-id.mp4` and so on (one per scene, transitions included, so they can be stretched or trimmed to a recorded voice), `sound-effects.wav`, and `timing.txt` (start, end and words of each scene). After `$VOX subs`: `video-subtitled.mp4` and `subtitles.srt`; the user wants subtitles on finished films, so make them unless told otherwise. Upload the clean film with the `.srt`, or the subtitled film alone, never both, or the words show twice. Scenes are timed from the script at 150 English or 125 Mongolian words a minute. If the user records a voice and a scene runs long or short, set `dur` on that scene to the measured seconds and re-render it with `--only`.

## The EZ look

When the user says EZ, or the script is for EZ Эдийн Засаг, set `"theme": "ez"` and read `references/ez-look.md` first. It changes colours, type, the text card and the allowed transitions, and it is **silent**: the user has retired sound effects for that channel's animations.

## References

- `references/scenes.md`: every scene type with all fields and a sample. Read it before writing a storyboard.
- `references/sources.md`: what was learned from Johnny Harris, Vox and research papers, with links; openings and endings to choose from. Read it when you plan a film.
- `references/style.md`: how the look is built, what each of the ten techniques is for, and which setting to touch when something looks wrong.
- `references/ez-look.md`: the EZ theme and its banned list.
- `references/mongolia.md`: where to get real film and photographs of Mongolia, what is free and what needs permission.
- `examples/colour-1913/`: a Mongolian film that uses the version 2 scenes: flown maps, old map overlay, board, detail, timeline, icon count, riding chart, then and now.
- `examples/gauge-85mm/`: one minute built like a question: a small detail (8.5 cm), why it exists, and an ending that answers the opening. Maps, a to-scale drawing made for the film, a timeline on a true scale.
- `examples/dollar/`: a complete one-minute film with its pictures and sources.
