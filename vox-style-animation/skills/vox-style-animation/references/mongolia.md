# Film and pictures of Mongolia

Where to find real footage of Mongolia, checked in December 2026. Read this before a film about Mongolia; it saves the search.

Contents: [Free, ready to fetch](#free-ready-to-fetch) · [Free, but label with care](#free-but-label-with-care) · [Modern footage](#modern-footage) · [Ask first](#ask-first) · [Traps](#traps) · [What nobody has for free](#what-nobody-has-for-free)

`$VOX fetch look <id> sheet.jpg` shows what is inside a film with the times. `$VOX fetch get <id> img/name.mp4 --start 1323 --length 4` cuts the piece. Pictures: `get <id> img/name.jpg`.

## Free, ready to fetch

**Urga in real colour, July 1913** (`--from kahn`). 98 colour photographs by Stéphane Passet for the Albert Kahn museum; every one is marked CC0, public domain. Search in French: `Ourga`, `Mongolie`, `lama`, `yourte`, `chasseur`. They are 800 px wide: good for `archive` with `"tone": "color"` and for `photos`, too small for a full-screen `parallax`. Crop the glass edge, the handwriting and the museum stamp away, `[0.03, 0.04, 0.95, 0.84]` fits most landscape ones, and name photographer and museum in `source`.

| id | shows |
|---|---|
| `kahn:IF12294` | riders by the great market square, 20 July 1913 |
| `kahn:IF12326`, `kahn:IF12331` | horses and soldiers of the Mongolian army on the market square |
| `kahn:IF12289` | the finance minister of independent Mongolia on the market square, 22 July 1913 |
| `kahn:IF12251`, `kahn:IF12361` | ox-cart caravan, camels of a caravan |
| `kahn:IF12253` | hunter on horseback with a flintlock |
| `kahn:IF12283`, `kahn:IF12272` | lama at a prayer wheel, lama on horseback |
| `kahn:IF12357`, `kahn:IF12305`, `kahn:IF12349` | Gandan monastery, temple of Maitreya, panorama of Gandan |
| `kahn:IF12325`, `kahn:IF12351` | two young Mongols by a ger, a camp of gers and tents |
| `kahn:IF12387`, `kahn:IF12270` | young noblewoman on horseback, married Khalkha woman |

About ten of the 98 show the prison and people being punished. Use those only when the script is about it.

**President Bush in Ulaanbaatar, 21 November 2005** (`archive:Political_videos-GeorgeWBush20051121_808`). The whole speech, 13:41, 426x240, one camera, Mongolian state emblem on the lectern. White House material, not protected by copyright. Needs `--ok "White House video, US government work"`.

**Vice President Biden's Asia trip, August 2011** (`File:West Wing Week 09-02-11 or "Dispatches- Asia".webm`). White House film, public domain, 1280x720. The Mongolia part is 316-422: Chinggis Khaan airport sign 319, honour guard and red carpet 325-332 (the band in one shot up to 330.7, then the airport), Government House and the square 338, joint statement with Prime Minister Batbold 344-351, ceremonial ger 357, President Elbegdorj 363-370, Sükhbaatar statue 376, ger district from a moving car 377, horse race with the flag 380.0 to 383.4 (one shot; politicians at a table right after it), singer 388, archery 395, khadag and horse 407-414. The rest is China and Japan, including Biden with Xi Jinping. The film itself writes the two names on screen. A small WH.GOV mark sits top right.

**Khaan Quest 2025, Mongolian culture day** (`File:(Kaahn Quest 2025) Mongolian Cultural Day (968313).webm`). US military film, public domain, 1920x1080, 55 s: morin khuur player 0-16, Mongolian flag 22-30, dancers 31-46, Mongolian soldiers 47-55. More from the same exercise is on dvidshub.net, which refuses robots: the user can download there by hand; check each clip's page for "public domain".

**Roads and steppe, 2025**: `File:20250918 Baruun Urt Bichigt port Road Mongolia6.webm` and about six more (search `Baruun Urt`). CC0, 1280x720, road building between Baruun-Urt and the Bichigt border port.

## Free, but label with care

- **Camel caravan in the snow, winter 1926** (`archive:gov.archives.arc.617938.r1`, 640x480). Morden and Clark's expedition for the American Museum of Natural History. The part that touches Mongolia is 1135-1345: route map with Kobdo and Mongolia 1135-1160, camp in the snow 1160-1225, camel train 1230-1345 (best: 1323-1327; after that a round flash marks the end of the reel). Earlier parts are Kashmir and Turkestan. The film does not say on which side of the border each shot was taken, so write "Camel caravan, 1926", not "Mongolia, 1926". The archive copy and Wikimedia Commons both call it public domain, while the US National Archives catalogue (no. 617938) says "Possibly Restricted": tell the user, and use `--ok` when they accept that.
- **Storm over Asia, Pudovkin, 1928** (`archive:storm-over-asia-1928`, 1472x1072, very sharp). A feature film with actors: faces, gers, a fur market, riders, lamas, and from about 3525 a real cham dance, filmed at the Tamchinsky datsan in Buryatia. Always label it as the film: "Storm over Asia, 1928". Never let it stand for a real event. The film is from 1928, but the restored copy may carry somebody's rights; say so.

## Modern footage

These go through the user's connected accounts, when the tools are there:

- **vidIQ** `vidiq_find_broll` (1 credit a search): free Pexels clips. Good ones: a girl walking into a ger (`https://videos.pexels.com/video-files/4360050/4360050-hd_1922_1080_25fps.mp4`), clouds over a green valley with gers (`.../4360139/4360139-hd_1922_1080_25fps.mp4`), both by Adrien JACTA. Fetch the MP4 link with `get <link> img/name.mp4 --ok "Pexels licence" --credit "Adrien JACTA / Pexels" --page <page> --title "..."`.
- **Adobe Stock** `asset_search` and **Freepik** `stock_search`: over a thousand clips each, most of them paid. Ask before spending.
- Wikimedia Commons has a few dozen small clips from Mongolia (`search mongolia --video -n 50`); many are share-alike.

## Ask first

Real newsreels of the Mongolian People's Republic exist only in these archives. None may be used without permission or a licence. Write the request for the user when they want one: what film, how many seconds, where it will be shown (YouTube, how long), in what language.

| Archive | Has | How |
|---|---|---|
| Архивын ерөнхий газар, National Archives of Mongolia | the state film, photo, video and sound collection | 1800-1205, archives.gov.mn/contact, Monday to Friday 8:30-17:00; it lists reference and copies from film, photo, video and sound records as a service |
| Монгол кино урлагийн зөвлөл, Mongolian National Film Council | film archive: about 1,083 issues of newsreels and film magazines, 1947-2012, by its own count | filmmongolia.gov.mn; its film archive page was down when checked and no licence terms were seen |
| Net-Film, Moscow | 172 Soviet newsreels under "Mongolia", for example Khalkhin Gol 1939 | net-film.ru, paid licence, price on request |
| Etnografiska museet, Stockholm (`--from europeana`) | about 20 films from 1927-30: riders, wrestling, cham dance, temples | carlotta@etnografiskamuseet.se. The record says CC0 but the files say CC BY-NC-ND: no paid use, no editing. Filmed in Inner Mongolia |
| Mongolian Digital Ethnography Archive | Caroline Humphrey's 22 colour Super 8 reels from the 1970s, one of the Naadam in Ulaanbaatar | digitalmongolia.org, copyright Caroline Humphrey |
| Penn Museum, Philadelphia | about 35 tapes from August 2000 | photos@pennmuseum.org, all rights reserved |
| American Museum of Natural History | Roy Chapman Andrews's Gobi expeditions, 1921-30 | licence on request |
| Luce Cinecittà, Czech Television, INA | single news items on Mongolia; the Czech ones are from 1974-1983 | paid licence |

Mongolian law protects a work for the author's life and 50 years more, and an anonymous or company work for 50 years after it was published. So state newsreels from before the mid-1970s may be free in Mongolia. That is a question for the archive or a lawyer, not something to assume.

## Traps

- **Inner Mongolia is in China.** Many hits for "Mongolia" were filmed in Hohhot, Hulunbuir or Ordos. Look for Улаанбаатар, an aimag name, Cyrillic signs, or a page that names the place. Stock searches for "Mongolia" also bring up Kyrgyzstan and clips whose page names no place at all.
- **"Public domain" on the Internet Archive is what the uploader ticked.** The 2007 feature film "Mongol" is marked public domain there. The tool prints "only the uploader says it is free" and stops until `--ok` gives a reason; the reason has to be a fact about who made the film.
- "Mongolia" in the Library of Congress is mostly a steamship.
- Old spellings: Urga, Ourga (Ulaanbaatar), Kobdo (Khovd), Outer Mongolia, Mongolie, Монголия, Mongoliet.

## What nobody has for free

This search found no free film of: the 1921 revolution, Choibalsan, Khalkhin Gol, collectivisation, the 1990 democratic revolution, or any Naadam before 2000. For these use maps, documents and quotes with sources, photographs, or a licensed newsreel. Never let other footage stand in for them.
