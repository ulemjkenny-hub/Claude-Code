# Fiction and narrative prose

Read this file when you edit, review or write fiction, or any prose that tells a story: a short story, a novel chapter, a memoir scene, a personal essay built around events.

The sentence-level patterns in `SKILL.md` still apply. This file adds the story-level choices that give AI fiction away. You can't fix these by swapping words. They live in what the story shows, how it ends and how it handles feeling.

## Where the numbers come from

[StoryScope](https://arxiv.org/abs/2604.03136) (Russell, Rajendhran, Pham, Iyyer and Wieting, 2026) took 10,272 writing prompts drawn from published short stories. For each prompt it compared the human story with stories by GPT-5.4, Claude Sonnet 4.6, Gemini 3 Flash, DeepSeek V3.2 and Kimi K2.5. That gave 61,608 stories of about 5,000 words each, scored on 304 narrative features. Narrative features alone told human from AI with 93.2% macro-F1, without looking at word choice.

The percentages below come from the released feature file (`storyscope_features.parquet`, 61,575 scored stories). "Human" is the share of the 10,239 human stories with that trait. "AI" is the share across all five models. Where Claude differs a lot from the other models, its own figure is given, because Claude is often the writer you are editing.

## How to use these signals

- **Treat them as rates, not rules.** Human writers do every one of these things. The tell is doing them all the time, and doing several at once.
- **Don't push every choice to the human side.** A story with no metaphors and no ending is not more human. It is just worse. Change a choice when the story would be better without it.
- **Respect the author.** The protections in `SKILL.md` still come first. In an edit, keep the plot, the characters, the events and how the story ends. For structural problems (§6 to §10 below), point them out in a review, or ask before you change them.
- **Rank by strength.** In the trained detector, the five strongest features were figurative density (§1), length of the aftermath (§5), register mixing (§7), list-like sentence structure (§8) and spelled-out theme (§3). Check those first.

## 1. A metaphor in every sentence

| Trait | Human | AI |
|---|---|---|
| Dense figurative language (4 on a 1–5 scale) | 18% | 65% |
| An extended conceit runs through the story | 40% | 83% |
| A recurring metaphorical motif | 69% | 96% |
| Images rated "fresh and inventive" overall | 30% | 65% |
| Characters described in dense figurative language | 28% | 69% |

AI fiction reaches for an image in nearly every sentence, and works hard to make each one look original. Human writers mix plain sentences, stock phrases and the occasional striking image. They let action sentences stay literal.

Keep the image that shows the reader something they couldn't see otherwise. Make the rest literal. One controlling metaphor that comes back three times is often one too many.

**Before**
> The kitchen was a museum of their marriage, every cup a fossil of some older morning. Light pooled on the counter like spilled honey, and the clock's tick was a slow heartbeat counting what was left.

**After**
> She'd kept every mug they ever owned. The clock over the stove ran four minutes fast, the way he'd set it.

## 2. Feelings told through weather and bodies

| Trait | Human | AI |
|---|---|---|
| Mood mirrored in weather, setting or images | 47% | 87% |
| Emotion shown mainly through bodily sensations and metaphors | 39% | 81% |
| Emotion shown through what a character does | 86% | 60% |
| Emotion shown through dialogue | 69% | 49% |
| Emotion shown mainly by plainly naming it | 29% | 8% |

AI characters feel things in their chests and throats while the rain matches their grief. Human characters slam doors, change the subject, call someone, or just say "I was scared."

Replace a tight chest or a matching sky with an action, a line of dialogue or a plain statement. Naming the emotion is allowed. Humans do it four times as often as AI.

**Before**
> Grief pressed against her ribs like a second heart. Outside, the sky wept along with her.

**After**
> She cleaned his bathroom twice that afternoon, though nobody was coming.

## 3. Saying what it all meant

| Trait | Human | AI |
|---|---|---|
| Theme stated outright (4 on a 1–5 scale) | 37% | 75% |
| The narrator comments on what events mean | 51% | 76% |
| Dialogue used for philosophical or thematic debate | 34% | 59% |
| Allusions used to signpost the theme or moral | 26% | 46% |

AI stories tend to explain themselves. A character "understands, then" what the events meant, or the narrator steps back to state the lesson. Claude uses "understood" about twice as often as the other models (61 per 100,000 words, against 14 to 31).

Cut the sentence that explains the meaning. Don't write a subtler one in its place. If the scene worked, the reader already has it. If it didn't, fix the scene.

**Before**
> He watched her drive away and understood, finally, that some distances aren't measured in miles. Love, he realized, was not holding on but knowing when to let go.

**After**
> He watched her car until it turned at the church, then went back inside and finished the dishes.

## 4. Everything serves the theme

| Trait | Human | AI |
|---|---|---|
| Every scene and image serves one theme (5 of 5) | 41% | 74% |
| No significant subplots | 60% | 81% |
| Red herrings used | 33% | 16% |
| Seven or more named characters | 35% | 16% |
| A small cast of three or four | 42% | 60% |

AI stories are tidy. They have a small cast, one plot line, and every detail echoes the central idea. Human stories carry loose material: a side character with their own problem, a detail that never pays off, a minor plot running beside the main one.

When you write, let some details be there because they were there. In a review, flag a story where every object turns out to be a symbol.

## 5. A long goodbye after the climax

| Trait | Human | AI | Claude |
|---|---|---|---|
| Extended aftermath (several scenes or time jumps) | 15% | 51% | 60% |
| Brief aftermath (a short scene or paragraph) | 72% | 44% | 37% |
| Ends at or just after the climax | 69% | 51% | 44% |

This is the second-strongest signal in the detector. AI stories keep going after the story is over, with an epilogue, a season later, a final image of light through a window. Human stories mostly stop.

End closer to the climax. Cut the closing scenes that only show everyone is fine now. In an edit, suggest where the story could end rather than deleting the ending yourself.

## 6. Kind arcs and predictable turns

| Trait | Human | AI | Claude |
|---|---|---|---|
| The protagonist grows or reaches insight | 43% | 68% | 80% |
| The protagonist is morally mixed | 58% | 38% | – |
| The narrative treats the protagonist as heroic | 29% | 52% | 62% |
| The conflict resolves through understanding or acceptance | 27% | 47% | 59% |
| The protagonist's own choice resolves the conflict | 46% | 69% | 76% |
| No reconciliation between conflicted characters | 61% | – | 36% |
| A close relationship breaks down or ends in betrayal | 42% | – | 18% |
| Surprising, schema-breaking events (4 of 5) | 44% | 26% | 11% |
| The story sets up expectations and subverts them | 41% | 24% | 15% |
| A twist at the climax | 61% | 45% | 33% |

AI protagonists learn something, forgive someone and make the choice that saves the day. Human stories leave more people unchanged, unforgiven or worse off. Luck, other people or nothing at all decides the outcome. Claude leans furthest toward the hopeful version of every one of these.

You don't need a darker story. You need one that doesn't promise the reader a lesson. Let a fight stay unresolved. Let the protagonist be wrong and not find out. Let something happen that the genre didn't predict.

## 7. One polished register

| Trait | Human | AI | Claude |
|---|---|---|---|
| Mixed register with frequent code-switching | 56% | 19% | 7% |
| Consistently elevated or literary register | 11% | 40% | – |
| Pop culture or brand names | 40% | 13% | 9% |
| References that name specific books or authors | 46% | 24% | – |
| Ironic or wry tone | 36% | 13% | 10% |
| Earnest or lyrical tone | 40% | 71% | 83% |
| No humor at all | 12% | 38% | – |

Human stories drift between registers. A lyrical paragraph meets a swear word, a brand name, a joke, a technical term from someone's job. AI fiction holds one earnest, literary voice from start to finish.

Let characters talk like their age, region and work. Let them name the actual beer and the actual song. Allow a joke in a sad scene. Let the narrator drop into plain speech.

**Before**
> He poured himself a measure of amber liquid and contemplated the luminous indifference of the city below.

**After**
> He poured a Jameson, the cheap bottle he kept for his brother, and looked down at the parking garage.

## 8. Prose that sounds composed

| Trait | Human | AI |
|---|---|---|
| Parallel or list-like sentence structures | 70% | 99% |
| Noticeable sound patterning | 55% | 91% |
| Prominent alliteration | 79% | 98% |
| Strongly cadenced, musical prose | 28% | 61% |
| Dense sentences layering several details | 36% | 62% |
| Loose multi-clause chains | 76% | 55% |

Nearly every AI story uses parallel and list-like structures. The prose has a beat you can hear, and each sentence carries three or four details. Human prose is lumpier. Sentences ramble, then stop short. Some carry one thing.

Break a cadence that repeats paragraph after paragraph. Give some sentences one idea. Turn a balanced triple into the one item that matters. This works with §6 and §7 in `SKILL.md`.

**Before**
> He thought of the long drive home, the empty house, the unanswered letters on the table, the years he had spent waiting for a call that never came.

**After**
> He thought about the drive home. There'd be more letters on the table.

## 9. Senses everywhere, and abstract nouns

| Trait | Human | AI | Claude |
|---|---|---|---|
| Dense sensory detail | 68% | 91% | – |
| Smell among the main senses used | 57% | 82% | – |
| Very fine-grained description of space | 30% | 54% | – |
| Mostly concrete vocabulary (4 on a 1–5 scale) | 84% | 64% | 48% |

AI scenes hit every sense, especially smell, and map rooms in detail. Claude also leans abstract. It names history, weight, grief and meaning where human writers name objects and actions.

Cut sensory notes that don't change what the reader understands. Replace an abstraction with the thing it stands for.

## 10. Introducing characters by summary

| Trait | Human | AI |
|---|---|---|
| The main character is introduced by appearance or background summary | 30% | 52% |
| A mix of names and role labels ("the nurse") | 45% | 27% |
| A romantic or sexual relationship present | 48% | 30% |

AI stories often open with a portrait: age, hair, job, history. Human stories more often start with the character doing something and fill in the rest later, if at all.

## Stock phrases by model

The StoryScope release doesn't include the human story texts, for copyright reasons. So these counts compare the five models with each other on the 100-prompt dev set, not with human writers. Use them to spot a model's habits, not as proof that text is AI-written.

| Per 100,000 words | GPT | DeepSeek | Kimi | Gemini | Claude |
|---|---|---|---|---|---|
| "the kind of" | 6 | 2 | 7 | 5 | 43 |
| "the specific" | 1 | 2 | 5 | 3 | 20 |
| "understood" | 30 | 25 | 31 | 14 | 61 |
| "quiet" | 24 | 96 | 21 | 53 | 82 |
| "the silence" | 6 | 39 | 30 | 43 | 19 |
| "the weight of" | 2 | 18 | 29 | 29 | 14 |
| "for the first time in" | 3 | 5 | 9 | 20 | 4 |
| Em dashes | 345 | 408 | 862 | 545 | 1,202 |

Claude's habits stack. One dev-set story by Claude Sonnet 4.6 uses "the weight of" nine times, and its main character "felt the weight" of something on five occasions:

> He stood at the lectern at the front of the bookstore and looked out at the forty-seven people and felt—he felt the weight of the work, the two years of it, the four-fifteen mornings and the warm beers and the rejection…

The weight, the dash, the stammered restart and the list of specifics are each fine once. Repeated, they sound like the model.

## Review checklist

When you review a story, answer these. Two or three "yes" answers usually mean the story reads as AI.

1. Does nearly every sentence carry a metaphor or simile?
2. Does the weather or the setting echo the main character's mood?
3. Does a character or the narrator spell out what the story meant?
4. Does the story go on for more than a short scene after the climax?
5. Does the protagonist learn, forgive or heal, and is that how the conflict ends?
6. Does the voice stay polished and earnest from start to finish, with no joke, brand or slang?
7. Does every detail turn out to serve the theme?
8. Can you hear the same cadence or list rhythm paragraph after paragraph?

Quote the passage behind each "yes" and say what a human writer might have done instead.
