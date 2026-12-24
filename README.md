# Shin Kisekae Monogatari, English Translation

*(Shin Kisekae Monogatari, roughly "New Dress-Up Story")*

An English translation of *Shin Kisekae Monogatari*, a dress-up and life sim released for the Game Boy Advance in Japan
on 5 September 2003 by Marvelous Interactive (formerly Victor Interactive Software, the company behind the *Bokujou
Monogatari* games).

This repository holds the translation's source: the build tools, the patch code and the English script
(`src/text/en/`). It does not contain the game. A BPS patch is available in
[releases](https://github.com/moonanon/shin-kisekae-monogatari-en/releases).

The localization is Persona-style: it's still set in Japan, names are in western order, and characters keep their -san, -kun
and -chan. Jokes, puns and sayings are adapted so they work in English.

The whole game is in English: the script (12,030 lines), menus, name entry, Note Mode, profile, timetable, town map, signs,
name plates and title logo, with a variable-width font.

# About the Game

*Shin Kisekae Monogatari* is part of Victor's Kisekae series, and is one of those odd pseudo-sequel-reboots to the series'
first title, [*Majokko Mari-chan no Kisekae Monogatari*](https://github.com/moonanon/majokko-mari-chan-no-kisekae-monogatari-en).
Mari, the young witch from the Land of Magic, comes to the human world with her cat Mimi for a year of learning style, this
time with the goal of becoming a fashion designer. The first game's best endings close with Mari coming back to Earth, but
this game retcons that: Mari arrives for the first time, and once again uses magic to age herself up. She then spends the
year doing much of what she did in the first game: working, eating, and making friends with the same faces as before (Ichijo,
Kanako, Ayaka, Tsujii, Akemi and Sakuragi). Nobody remembers her, though; as far as the story goes, she is meeting
everyone for the first time.

The game benefits a lot from a remake. There is more structure and less empty time: the day has fewer time slots to fill,
and events come from a more cohesive system that follows your friendships and the calendar rather than invisible map triggers
and RNG. Its 120-odd outfits run from casual to gothic lolita, and *each* of the
boys has a style they explicitly like now, so dressing matters a bit more. The base is better, even if the graphics are a little
rough on the eyes and lack the original's charm.

It looks low-budget, but the engine got reused half a year later for *Licca-chan no Oshare Nikki*. While *Shin Kisekae
Monogatari* may unfortunately and technically be the last game to carry the *Kisekae* name, it's not really the last.

## Notes

**The Kisekae series.** All by Victor Interactive Software, which Marvelous acquired in 2003, so the later games carry the
Marvelous name.
- *Majokko Mari-chan no Kisekae Monogatari* (GBC, 1999). The first game.
  [English translation](https://github.com/moonanon/majokko-mari-chan-no-kisekae-monogatari-en).
- *Kisekae Series 2: Oshare Nikki* ("Fashion Diary", GBC, March 2001). A new heroine, at school.
  [English translation](https://github.com/moonanon/kisekae-series-2-oshare-nikki-en).
- *Kisekae Series 3: Kisekae Hamster* (GBC, December 2001). A sequel starring a cast of hamsters.
- *Shin Kisekae Monogatari* (GBA, 5 September 2003). This game.
- *Licca-chan no Oshare Nikki* ("Licca-chan's Fashion Diary", GBA, 26 March 2004, made with Takara). Not called a
  *Kisekae* game, but built on this one.

## How to play

Mari has one year, starting in April. Each day begins in her apartment, and the door leads out to town. Walk around and pick
something to do: shop for clothes, eat out, take classes (cooking, kimono, handicrafts, beauty), or work part-time jobs to
pay for it all.

You'll also meet six college students: Ichijo, Kanako, Ayaka, Tsujii, Akemi and Sakuragi. Each has their own story, and the
three boys can become more than friends. The ending depends on who Mari grew close to.

Tips:
- Save often.
- Dress for the occasion and for the person: the boys have styles they like.
- Money is tight early on; the part-time jobs pay for the clothes.

## Screenshots

| | | | |
| --- | --- | --- | --- |
| ![Title](docs/screenshots/title.png) | ![Outfit screen](docs/screenshots/outfit.png) | ![Downtown](docs/screenshots/downtown.png) | ![Ayaka](docs/screenshots/ayaka.png) |
| ![Sparklers with Tsujii](docs/screenshots/sparklers.png) | ![Sakuragi](docs/screenshots/sakuragi.png) | ![Akemi's horse](docs/screenshots/horse.png) | ![Skiing with Kanako](docs/screenshots/skiing.png) |
| ![Yukata at the festival](docs/screenshots/yukata.png) | ![Cherry blossoms](docs/screenshots/cherry-blossoms.png) | ![Fireworks](docs/screenshots/fireworks.png) | ![Kanako's sweets](docs/screenshots/sweets.png) |

### A few lines

> **Mari:** My dream is to become a wonderful fashion designer...

> **Mari:** Of course I am! I'm going to learn all about Earth fashion and become a real fashionista!

> **Mimi:** Don't "you know" me! Honestly!!

> **Mimi:** Just imagine the most gorgeous woman in the world. If she had a nasty personality, she wouldn't be charming at all, would she?

> **Ayaka:** I really should give it to Tsujii-san, shouldn't I?

## Applying the patch

You'll need your own dump of the game (a `.gba` of 8,388,608 bytes, md5 `055b47930ba47d234d91bdbf63dd974e`) and a BPS patcher
like [Flips](https://github.com/Alcaro/Flips). Grab the `.bps` file from the
[latest release](https://github.com/moonanon/shin-kisekae-monogatari-en/releases/latest), open it in Flips, pick your dump, and it'll save a patched
copy that's ready to play. If Flips says the patch isn't intended for your file, you've got a different version of the game or a
bad dump.

## Building

Requirements:
- Python 3.10 or later; Pillow is installed below.
- clang and LLVM (`llvm-objcopy`) for the patch code.
- A dump of *Shin Kisekae Monogatari* (Japan, Game Boy Advance) as a `.gba` ROM, 8,388,608 bytes, md5
  `055b47930ba47d234d91bdbf63dd974e`.

Copy the ROM to `roms/Shin Kisekae Monogatari (Japan).gba`, then run:

    python3 -m venv .venv
    .venv/bin/pip install -r requirements.txt
    .venv/bin/python tools/build.py

The build inserts the English script and writes `build/Shin Kisekae Monogatari (Japan) (en).gba`. It stops with a
message if the ROM is missing or is not the dump above.

*Shin Kisekae Monogatari* © 2003 Isoda Design Office / Marvelous Interactive. This is an unofficial, non-commercial fan
translation, not affiliated with or endorsed by the rights holders. Never distribute the ROM, original or patched.
