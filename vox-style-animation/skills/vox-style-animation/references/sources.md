# Where the method comes from

What was studied for version 2, and what each source changed in this skill. **Johnny Harris is the first model**; Vox is the second. Techniques are borrowed, never footage, artwork or wording.

## Johnny Harris

**How I make my maps** ([write-up](https://rosetta.to/u/johnnyharris/how-i-make-my-maps), [video](https://www.youtube.com/watch?v=GsojLuJpe_0))
A map is filmed, not shown. Five things are keyed: latitude, longitude, zoom, bearing and pitch. The move comes in stages: wide, the country, a wait of about four seconds while the ground slowly leans back, then the city. The bearing key is set later than the others, so the camera is still turning when it arrives: that is the orbit. The base map's own labels are switched off and only the names the story needs are added. The country's colour fades as the camera dives to the city. Engine: `map` with `path`; `turn` is always late.

**How I write** ([interview](https://bulletpointpodcast.com/howiwrite/johnny-harris-reveals-how-he-writes-you-tube-videos/))
The script has two columns: every sentence is paired with one thing to see. The title is a promise, said again in the first minute and kept at the end. Two voices take turns, the explainer and a quieter, poetic one. Every claim is checked. Each film gets its own page of "art ingredients" in place of a fixed brand look.

**Eyes Only, visual development** ([Sam Pickett](https://www.itsthatsam.com/project/eyes-only))
The red-yarn corkboard was tried and dropped as a cliché. What replaced it: photocopies with black edges, typewriter strips, name tags with the name in capitals and the role in italics, thin crop marks, and a camera that travels across the wall. Engine: `board`, whose default wall is dark felt and whose yarn is optional.

**Breakdowns by others** ([creatorssuite.ai](https://creatorssuite.ai/blog/johnny-harris-editing-style), [gist.ly](https://gist.ly/youtube-summarizer/master-johnny-harris-style-editing-in-capcut)): one idea per map; the old map laid over the modern one; slow, constant movement; film dust, typed titles, light that burns the shot out. Engine: `overlays`, `title`, `out: "burn"`.

## Vox

**Estelle Caswell** ([School of Motion](https://www.schoolofmotion.com/blog/estelle-caswell-vox-podcast)): start from the evidence you can show, not from the script. "Look at this thing", then show it. One visual motif that builds over the film. Few transitions. Engine: `detail`.
**Replicating Vox motion graphics** ([PremiumBeat](https://www.premiumbeat.com/blog/replicating-vox-motion-graphic/)): graphics at 12 frames a second. **Vox style, taken apart** ([Tella](https://www.tella.com/motion/vox-style-animation)): cut-outs, marker, maps filled country by country, dashed routes.

## Research papers

| Paper | What it says | Where it is used |
|---|---|---|
| [GeoCamera, CHI 2023](https://arxiv.org/abs/2303.06460) | a map camera has a purpose: stress one place, give the overview, compare, add, or keep the picture alive | choose the purpose first, then the `path` |
| [Communicating with motion in data videos, CHI 2021](https://xiaoyangtao.github.io/assets/pubs/2021CHI_DataVideo_Shi.pdf) | numbers running up hold attention; a line to beat makes a comparison; dimming the rest directs the eye | `count`, `bench`, `board`, `detail` |
| [Smooth and efficient zooming and panning](https://arxiv.org/pdf/1801.09358) (method of van Wijk and Nuij) | the shortest-feeling path between two places pulls back before it goes in | every flight and every board move |
| [Animated transitions in statistical graphics, 2007](https://homes.cs.washington.edu/~jheer/files/2007-AnimatedTrans-InfoVis.pdf) | change one thing at a time, in stages | `follow`: first the ride, then the whole chart |
| [ISOTYPE visualization, CHI 2015](https://tableau.com/sites/default/files/2023-01/Haroz_CHI_2015.pdf) | pictures that stand for a quantity are remembered; pictures added as decoration get in the way | `count` with icons; no clip art elsewhere |
| [Cinematic openings, CHI 2022](https://arxiv.org/pdf/2202.02709) | ways into a data story | "Openings" below |
| [Endings, CHI 2023](https://arxiv.org/pdf/2303.14491) | ways out of one | "Endings" below |
| [Data video storytelling, CHI 2015](https://hci.cs.umanitoba.ca/assets/publication_files/DataVideoStorytellingCHI2015_Revision_Final.pdf) | how long professional films spend on setup, peak and release | pacing |

## Openings

Pick one on purpose.

- **The object.** One real thing fills the screen: a page, a photograph, an old map (`detail`, `map` with `overlays`).
- **The ending first.** Show where it all leads, then go back.
- **Old film.** The past, already moving (`archive`).
- **The metaphor.** A picture that stands for the idea (`collage`).
- **From far away.** The camera comes down from the whole region to one street (`map` with `path`).
- **The big number** (`count` with one group).

## Endings

- **Full stop:** the claim again, now proven. **Question mark:** hand the open question to the viewer. **Exclamation mark:** the one fact that turns everything round. **Dots:** the story goes on; an image, no words.
- Whatever it is, it answers the title. Go back to the first object or place of the film: then and now (`compare`) is a strong last beat.

## More videos on the craft

Found in the search, not watched by the author of this file (YouTube does not open from here): [How Vox breaks the digital feel](https://www.youtube.com/watch?v=sACZlG7z35Q) · [Edit viral documentaries like Vox](https://www.youtube.com/watch?v=Ii3MVHwECys) · [Animate like Johnny Harris](https://www.youtube.com/watch?v=5iMo97AKz6Q) · [Maps like Johnny Harris without plugins](https://www.youtube.com/watch?v=64H89PpkzRs) · [A true-crime evidence board](https://www.youtube.com/watch?v=y2XzVT1q3ck) · [Vox-style transitions](https://www.youtube.com/watch?v=ZaFQyP3H9tk) · [Ten collage effects](https://www.youtube.com/watch?v=1rW2V1lQ1Gg)
