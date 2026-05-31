# Banned Lexicon (machine-checkable)

Lists consumed by ``anti_slop.py``. The Python module embeds these defaults so it
works standalone; it will also parse this file at runtime and **merge** any extra
entries, so editing here customizes the checker without touching code.

## Parsing contract

- Each section is introduced by a level-3 heading whose text is an ALL-CAPS
  section id (e.g. `### EN_VOCAB`).
- Entries are markdown list items: a line beginning with `- `.
- Blank lines and any non-list prose are ignored.
- In `EN_SYNTAX` and `RU_SYNTAX`, each entry is `label :: regex` (Python `re`,
  matched case-insensitively, Unicode). Everything after the first ` :: ` is the
  raw pattern.
- In vocab/filler/hedging sections, each entry is a literal word or phrase;
  the checker matches it on word boundaries, case-insensitively.

---

### EN_VOCAB
- delve
- tapestry
- testament to
- a testament
- realm
- in the realm of
- navigate the complexities
- navigating the complexities
- foster
- leverage
- unlock
- unleash
- elevate
- embark
- journey
- landscape
- ever-evolving
- ever-changing
- fast-paced world
- in today's world
- in today's digital age
- when it comes to
- the world of
- at the end of the day
- needless to say
- it goes without saying
- beacon
- treasure trove
- game-changer
- game changer
- plethora
- myriad
- robust
- seamless
- seamlessly
- cutting-edge
- state-of-the-art
- paradigm shift
- harness the power
- dive deep
- deep dive
- in conclusion
- in summary
- last but not least
- first and foremost
- rest assured
- look no further
- whopping
- boasts
- nestled
- bustling
- vibrant
- pivotal
- crucial
- utilize
- utilization
- furthermore
- moreover
- aforementioned

### EN_PHYSIO_CLICHE
- heart hammered
- heart pounding
- heart pounded
- heart racing
- pulse raced
- pulse spiked
- heart skipped a beat
- breath hitched
- breath caught
- breath catching
- shivers down her spine
- shivers down his spine
- shiver down the spine
- shivers down the spine
- chills down the spine
- butterflies in the stomach
- stomach dropped
- a pit in the stomach
- knuckles whitened
- jaw clenched
- jaw tightened
- blood ran cold
- blood turned to ice
- a wave of
- released a breath
- let out a breath she didn't know
- let out a breath he didn't know
- eyes darkened
- eyes blazed
- gaze hardened
- sent shivers

### EN_SYNTAX
- not_x_but_y :: \bnot\s+\w+(?:\s+\w+){0,4},?\s+but\s+\w+
- it_was_not_x_it_was_y :: \bit\s+(?:was|is|wasn't|isn't)\s+not\b.*\bit\s+(?:was|is)\b
- no_x_just_y :: \bno\s+\w+,?\s+just\s+\w+
- in_conclusion :: \bin\s+(?:conclusion|summary)\b
- without_further_ado :: \bwithout\s+further\s+ado\b
- lets_dive_in :: \blet'?s\s+(?:dive|jump)\s+(?:in|into|right in)\b
- buckle_up :: \bbuckle\s+up\b
- little_did_they_know :: \blittle\s+did\s+(?:they|he|she|i|we)\s+know\b
- in_this_video_we :: \bin\s+this\s+video,?\s+(?:we|i|i'?ll|we'?ll)\b
- ellipsis_overuse :: \.\.\.
- em_dash_overuse :: \s—\s
- rhetorical_question_cascade :: \?[^.?!\n]*\?[^.?!\n]*\?

### RU_VOCAB
- сердце бешено колотилось
- сердце колотилось
- мурашки по коже
- холодок пробежал по спине
- кровь застыла в жилах
- затаив дыхание
- в этом видео мы расскажем
- в этом видео я расскажу
- не секрет, что
- ни для кого не секрет
- в современном мире
- каждый из нас
- давайте разберёмся
- давайте разберемся
- дамы и господа
- оставайтесь с нами
- без лишних слов
- подведём итог
- подведем итог
- на протяжении многих веков
- как говорится
- стоит отметить, что
- нельзя не сказать
- захватывающий дух

### RU_SYNTAX
- ne_x_a_y :: \bне\s+\w+,\s+а\s+\w+

### FILLER
- basically
- actually
- literally
- really
- very
- just
- simply
- quite
- pretty much
- kind of
- sort of
- you know
- i mean
- so yeah
- and stuff
- or whatever
- to be honest
- honestly
- obviously
- of course
- as you can see
- as we all know

### HEDGING
- i think
- i guess
- maybe
- perhaps
- probably
- it seems
- it appears
- somewhat
- arguably
- in my opinion
- i would say
- more or less
- to some extent
- if i'm being honest
