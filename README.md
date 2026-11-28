# LFD Viewer

Web pages for browsing the graphics, animations, cutscenes and sounds of the LucasArts space sims
that store their resources in **LFD archives**: **X-Wing** (1993) and **TIE Fighter** (1994).

This tool contains **no game data**. You need your own copy of at least one of the two games;
one is enough, the other is optional. A Python script reads its
archives (`RESOURCE/*.LFD`) and writes the images, films and sounds that the pages display.

## Screenshots

![Start page with the sections of both games](docs/index.png)

| | |
| --- | --- |
| ![A cutscene with sound, music and the game's subtitles](docs/films.png) | ![The X-Wing 3D model with its markings](docs/models.png) |
| Films: cutscenes rebuilt from their scripts, with sound, music and subtitles | Models: the 3D models with markings, shading and detail levels |
| ![The TIE Fighter cockpit](docs/cockpits.png) | ![Flying through the Death Star trench](docs/trench.png) |
| Cockpits: every craft and view direction | Trench: a Death Star trench run (free reconstruction) |

The screenshots show content of X-Wing and TIE Fighter (images, films, models), which belongs to its
rights holders and is not covered by this project's license.

## Usage

Requirements: Python 3.8 or newer and Pillow (`pip install pillow`).

```sh
python extract.py "C:\Games\X-Wing"        # if you have X-Wing
python extract.py "C:\Games\TIE Fighter"   # if you have TIE Fighter
python3 extract.py ~/games/tie          # Linux / macOS
```

Pass the folder that contains `RESOURCE/` with the `.LFD` files. The script detects the game
(`XWING.EXE` or `TIE.EXE`), takes about a minute and writes everything to `extracted/<game>/`. Run it
once for each game you have; the start page shows the extracted games and marks the other
one as not extracted. You can add the second game later at any time. Then open `index.html` in a browser.
The pages work straight from the file system (`file://`); no server is needed.

File and folder names are matched without regard to case, so a copy with `resource/species.lfd`
works as well as one with `RESOURCE/SPECIES.LFD`.

Options:

- `--no-films` extracts images and sounds only, which is much faster.
- `--game xwing` or `--game tie` skips the automatic game detection.
- `--jobs <n>` sets the number of worker processes.

## Pages

| Page | Content |
| --- | --- |
| `index.html` | Start page: one card per game with its sections |
| `images.html` | Images and animations with search, archive filter, zoom and playback speed |
| `films.html?view=scenes` | Scene sequences: the films the game plays in a row as one cutscene, with the music running on across them |
| `films.html` | The cutscene scripts (`FILM`), rebuilt and playable, with sound where available |
| `sounds.html` | All digital recordings: speech, radio messages, effects |
| `briefings.html` | Mission briefing texts: mission lists, briefing pages, map labels, officer questions, debriefing |
| `cockpits.html` | Cockpit views of every craft and direction, cockpit pictures and screens, instrument sprites, flight bitmaps (planets, debris, explosions) |
| `pilot.html` | Open a pilot file (X-Wing `.PLT`, TIE Fighter `.TFR`), show and edit it, download the edited copy |
| `music.html` | Music and MIDI effects, played through an AdLib (OPL2) emulation; General MIDI files to download |
| `models.html` | 3D models with their surface markings: rotate, zoom, detail levels, wireframe, OBJ download |
| `trench.html` | X-Wing only: a Death Star trench run in 3D, built from the game's trench models. **Free reconstruction:** the arrangement is invented, the game's own layout code has not been decoded |

All pages take the game as a parameter, e.g. `films.html?game=xwing`.

Keyboard: the arrow keys move between the entries of a page (tiles, films, scenes, sounds, music,
briefings, models, cockpit crafts and views, pictures), ArrowDown in the search box goes to the
first entry. Enter opens the focused entry; on films, scenes and models Enter again or Space plays /
pauses (models: rotation), sounds and music play on Enter. In an opened image the left/right keys
step through the frames and Enter / Space plays the animation; flight bitmaps stop and restart with
Enter / Space. The pilot page is a form and uses the Tab key.

## Generated files

```text
extracted/games.js                   extracted games (read by the start page)
extracted/<game>/manifest.js         images and animations
extracted/<game>/img/<LFD>/*.png     pictures, animation frames numbered
extracted/<game>/films/index.js      films, including their sound events
extracted/<game>/films/<LFD>/*.js    pre-rendered films, compressed
extracted/<game>/films/sequences.js  scene sequences (films played in a row)
extracted/<game>/sounds.js           sounds, embedded as base64
extracted/<game>/sound/<LFD>/*.wav   the same sounds as WAV files
extracted/<game>/music.js            music and MIDI effects (AdLib versions) and the AdLib driver tables
extracted/<game>/music/<LFD>/*.mid   the General MIDI versions as standard MIDI files
extracted/<game>/fonts.js            the games' bitmap fonts (used for the subtitles)
extracted/<game>/briefings.js        the texts of all mission briefings, in campaign order
extracted/<game>/pilot.js            names for the pilot page (ranks, medals, missions)
extracted/<game>/cockpits.js         cockpit views, sprites and flight bitmaps (index)
extracted/<game>/cockpit/*.png       their pictures
extracted/<game>/models/index.js     3D models with all detail levels and colour shades
extracted/<game>/models/obj/*.obj    each model (highest detail) as Wavefront OBJ + MTL
```

## X-Wing: what is extracted

- **583 image entries**: 286 pictures (`DELT`) and 297 animations (`ANIM`).
- **201 films** (`FILM`). Each film is a script that places pictures and animations over time,
  moves and mirrors them, clips them and switches palettes. The script is interpreted and every
  frame is pre-rendered. The game plays 9.84 ticks per second (one tick every 24 calls of
  its 236 Hz timer routine); the player uses that rate by default.
- **108 sounds** (`BLAS`, Creative VOC data, 8-bit, 5.5 to 11 kHz): 59 speech recordings,
  37 radio messages and weapons, 12 effects.
- **Sound in films**: 77 films play speech and effects at the right moment. A film only sends
  numbers on its CUST channel; which number triggers which sound is defined in the game code
  (`FRONTEND.OVL`). That mapping was worked out from the code and is stored in the script as a
  table of sound names.

- **259 pieces of music and MIDI effects** (`ADLB` for AdLib, `GMID` for General MIDI, `RLND` for
  Roland MT-32): 32 scene pieces, 124 in-flight pieces that the game joins together depending on
  the action, and 103 effects that exist only as music data (fly-bys, shuttles, beeps). They are
  played through an emulation of the AdLib card's OPL2 chip (`opl.js`), driven like the game's
  own AdLib driver (`imuse.js`, rebuilt from `ADLIB.IMS`): one MIDI track at a time with iMUSE
  jump hooks, voice allocation by part priority, the instrument definitions from the music data,
  the driver's frequency and volume tables (read from `ADLIB.IMS`) and its instrument modulation
  at 60 Hz. Jumps and part switches that the game triggers itself (hooks 1 and up) are not
  followed. The films play these effects at their cues, so 160 of the 201 films have sound.
- **Subtitles**: 100 films show the captions of their scene in the game's own font: narration
  fading in and out, spoken lines in the colour of the speaker (switchable, as the game's option
  "Spoken Text Shown"). The scene code in `FRONTEND.OVL` sets them up; the tool stores only where
  each text is and when it shows, and reads the texts from your `FRONTEND.OVL`. Where a text
  depends on the story so far (Red Leader's comment after training, for example), the first
  variant is shown.
- **Scene sequences**: 21 sequences of films the game plays one after another (the intro from
  the logo to the credits, the Death Star scenes, the launches and returns ...), found in the scene
  dispatcher of `FRONTEND.OVL`. They play as one cutscene, and the music runs on across the films
  where the game keeps it playing. Screens the game draws itself (title, credits text) are left
  out, and crossfades between two pieces become a short fade.
- **Film music**: 175 films play the background music of their scene, as the scene code in
  `FRONTEND.OVL` sets it up: the piece, the beat it starts from, the iMUSE jump hooks set at given
  frames (so the music turns where the picture does) and the volume fades under speech.
- **64 mission briefings** (training, historical missions, Tours I-III), read from the briefing
  files `MISSION/*.BRF` and `*.XWI` and the mission lists in `MISSIONS.LFD`: the mission list text,
  the captions of every briefing page with their highlighted words, the map labels and the
  messages at the end of a mission. Only the texts are shown, not the briefing map.
- **71 3D models** (`CRFT` in `SPECIES.LFD`): fighters, capital ships, the Death Star trench,
  buildings, asteroids, mines. Each model has up to 14 parts and up to 6 detail levels. Faces are
  flat polygons and lines; colours come from the in-flight palette (`VGA.PAC`) and the shading
  table in `FLIGHT.OVL`, both read from the game folder. Colour ids start at 1: id c uses row c - 1 of the table
  (checked against an in-game screenshot). The OBJ export uses y up and 1/100 of the
  game units.
- **Surface markings**: stripes, canopies, panels and patches are not part of the mesh but
  painted onto faces at draw time. The format and the drawing rules come from the flight
  engine's code in `FLIGHT.OVL`:
  - Each marking is a polygon or a thick line. Its points are given relative to a face corner,
    as fractions of 1/32 along the two edges leaving that corner.
  - Markings recolour their face only: they are clipped to it, filled even-odd in stored point
    order, and later markings lie on top of earlier ones.
  - They use the face's shade, or up to three palette steps lighter.
  - Thick lines are 2w model units wide.
  - A few markings are dropped by the game beyond a set distance; the viewer shows the close-up
    view, where all of them are drawn.
  The viewer shows them (switchable); the OBJ export has them as extra faces lifted slightly off
  their face.
- **Team colour**: colour 14 (the stripes) is replaced per craft by a red, gold or blue ramp; the
  viewer has a selector for it.
- **Blinking lights**: palette slots 244-246 (green, red, blue) are cycled through five steps by
  the game's timer interrupt, about 13 steps per second. The table is read from `XWING.EXE`, and
  the viewer animates it when "Runtime colours" is on.

## TIE Fighter: what is extracted

- **615 image entries**: 323 pictures and 292 animations, same formats as X-Wing.
- **93 films**, rendered with the same interpreter.
- **273 sounds** (`VOIC`, plain Creative VOC files): speech, effects, weapons.
- **75 3D models** (`SHIP` in `SPECIES.LFD` and `SPECIES2.LFD`), from fighters to the Star
  Destroyer (39 parts) and the platforms. The meshes have the X-Wing layout plus a block of vertex
  normals; the part headers in front of them (hit zones, hardpoints and the like) are not decoded,
  the detail-level lists are located directly.
- **Surface markings** in the same format as X-Wing (e.g. the struts of the TIE fighter's wing
  panels, the patches on the freighters), with these differences found in TIE Fighter's flight
  code:
  - A marking colour has a 6-bit colour id and a 2-bit lighter step.
  - On smoothly shaded faces, markings are shaded like the face; values from 64 up are fixed
    palette colours.
- **Smooth shading**: faces with flag bit 6 are Gouraud-shaded from the stored vertex normals,
  unless their colour has bit 7 set; all other faces are flat.
- **Blinking lights** as in X-Wing, in palette slots 248-250, read from `TIE.EXE` (driven by the
  250 Hz game clock: about 14 steps per second).
- **Team colour** as in X-Wing (red, gold, blue).
- **176 pieces of music** (`GMID`, General MIDI only): 35 scene pieces and 141 in-flight pieces.
  TIE Fighter's AdLib driver (`FM2.MDR`, used by the iMUSE engine `IMUSE.ENG`) plays the General
  MIDI data with a fixed bank of 128 instruments and 39 drum sounds; `imuse.js` rebuilds it
  (bank and tables read from `FM2.MDR`). It differs from X-Wing's driver: no instrument
  modulation, its own voice allocation and volume formula, and the pitch-bend wheel of some
  parts swells the volume instead of the pitch.
- **Film sound**: unlike X-Wing, TIE Fighter films carry their sounds themselves, as `VOIC`
  chunks with play, stop, volume, pan and fade commands; 69 films have sound. Two sounds come
  from the scene code (the logo's cannon shots, the greeting at the first registration).
- **Subtitles**: 33 films (the story scenes) show their captions, from a timing table in
  `FRONT.OVL` and the text resources `TIETEXT0` / `TIETEXT1`.
- **83 mission briefings** (training, the combat chamber, Battles 1-10) from `MISSION/*.TIE`
  and the battle lists in `BATTLE*.LFD` / `SHIP*.LFD`: briefing pages, map labels, the questions
  for the briefing officer and the Secret Order, the debriefing, end and radio messages.
- **Scene sequences**: 8, among them the intro and the story scenes of several parts, from the
  next-scene columns of the scene table in `FRONT.OVL`.
- **Film speed**: TIE Fighter counts a 250 Hz clock; story scenes with speech run at 10.4 ticks
  per second, all other films at 12.5 (the logo film speeds up for its fly-by).
- **Film music**: 64 films play the music of their scene (from the music module and scene table
  in `FRONT.OVL`). Many scenes continue the music of the scene before; played on their own they
  start where the game would catch up, and crossfades between two pieces are left out.

## Cockpits and flight bitmaps

`cockpits.html` shows what the flight engines draw around and into the 3D view, decoded with the
help of the flight code:

- **Cockpit views**: every craft and view direction from the view lists in `CP/*.INT` (X-Wing:
  X-wing, Y-wing, A-wing; TIE Fighter: all seven craft), with the window left open (shown with a
  starfield). Side and back views that the game draws as the mirror image of the other side are
  mirrored the same way; "HIGH" views look up from the same direction.
- **Screens**: every cockpit picture in `CP/` (each file holds the picture, the window mask and a
  64-colour palette), including TIE Fighter's in-flight menu screens.
- **Instruments**: the sprites of `CP/*.PNL` (needles, digits, lights, damage displays). Where the
  game puts them is listed per craft in the `.INT` file, but which sprite shows when is decided
  by the flight code, so the cockpits are shown without them.
- **Flight bitmaps**: the `BTMP` / `BMAP` entries of `SPECIES.LFD` (planets, the Death Star,
  nebulae, debris, explosions with all frames), coloured through the 16-colour maps the program
  keeps for them.

## Death Star trench (free reconstruction)

`trench.html` flies through a Death Star trench built from the models in `SPECIES.LFD` (entries 55-88:
towers, buildings, trench blocks, guns, bridges and the exhaust-port end `TRNCHEND`). The game does not
keep the trench in the mission files: `DSTAR2.XWI` and `DSTAR3.XWI` only set a Death Star flag (header
byte 0x08 = 1); the flight code in `FLIGHT.OVL` builds the trench and its walls. That code has not
been decoded, so the page invents the arrangement (seeded random, "New layout"), draws walls, floor and
wall panels itself (12288 x 12288 units, the width of the bridges) and has no collisions or enemies.

## Pilot files

`pilot.html` opens a pilot file from the game folder (X-Wing: `<name>.PLT`, 1706 bytes; TIE
Fighter: `<name>.TFR`, 3856 bytes: the pilot and a backup copy). It shows rank, scores, medals,
the progress in every tour or battle with the mission names, training and historical / combat
chamber results and the flight statistics, and lets you change them. The file is read in the
browser and never leaves the computer; "Download edited file" saves an edited copy, the original
is not changed. The field layout was checked against the game code: neither game checks a pilot
file, only the size must be exact. Bytes whose meaning is unknown are kept as they are. The page
points out values that do not fit together (for example more laser hits than shots, which makes
TIE Fighter's record screen divide by zero). Keep a copy of the original.

## Limitations

- Pictures have no fixed palette. The script picks the palette of the same archive with the
  smallest colour difference between neighbouring pixels, so a few pictures may have wrong colours.
- Some pictures are partial overlays that the game draws on top of another picture.
- The film opcodes were derived from the data without a specification. The length of the fade
  after an explosion flash is estimated.
- Film music follows the scene code where it does not depend on the story so far. Some scenes
  continue the music of the scene before, or pick a piece by the outcome of a mission (RESCUE plays
  "rescue" after a capture, "torture" otherwise); the viewer plays the usual case. Fade times are
  assumed to be in 1/60 s.
- The OPL2 emulation follows the chip's documented behaviour; it is not a cycle-exact copy.
- The sound mapping is uncertain for the Funeral, Fleets and Battle 1B scenes. For the battle
  scenes the game picks one of two variants depending on a system setting; the variant with more
  sounds is used.
- The 3D viewer uses WebGL with a depth buffer and the 16 shades of the game palette. The light
  direction and the game's dithering are not reproduced.
- The blinking-light faces are shown in neutral grey unless "Runtime colours" is on.
- Not included: cockpit panels (`CP/`), flight bitmaps (`BTMP`/`BMAP`), fonts, music.

## Adding a game

Game-specific settings live in `GAMES` in `lfdview/games.py`: detection files, base palette, the
film sound table and the preview images for the start page. The per-film tables (sound cues,
film speed, background music) are in `lfdview/filmtables.py`. The start page lists known games in
`KNOWN` in `index.html`.

## Code layout

`extract.py` is only the command line entry point; the extraction code is the package `lfdview/`:

| File | Content |
| --- | --- |
| `extract.py` | Entry point: checks for Pillow and runs `lfdview.cli.main` |
| `lfdview/cli.py` | Command line options, the worker processes (one job per archive), writing the manifests |
| `lfdview/lfd.py` | LFD archive directory, cached reads, case-insensitive file and folder lookup |
| `lfdview/resources.py` | `Resources`: index of all entries across the archives of a game, base palette |
| `lfdview/games.py` | `GAMES` (per-game settings), game detection, `extracted/games.js` |
| `lfdview/images.py` | `PLTT`, `DELT`, `ANIM` decoding, palette choice, PNG output |
| `lfdview/sound.py` | Creative VOC data from `BLAS` / `VOIC` entries, WAV files and `sounds.js` |
| `lfdview/music.py` | iMUSE music and MIDI effects, `.mid` files, AdLib driver tables, `music.js` |
| `lfdview/films.py` | `FILM` chunks and the interpreter that pre-renders every frame, film sound events |
| `lfdview/filmtables.py` | Tables from the scene code: X-Wing sound cues, TIE Fighter film speed, film music |
| `lfdview/briefings.py` | Mission texts from `MISSION/` (`.BRF`, `.XWI`, `.TIE`) and the mission lists |
| `lfdview/cockpits.py` | Cockpit pictures (`CP/`), view lists (`.INT`), instrument sprites (`.PNL`), flight bitmaps (`BTMP` / `BMAP`) |
| `lfdview/pilot.py` | Names for the pilot page, read from the game files |
| `lfdview/subtitles.py` | Film subtitles, bitmap fonts (`fonts.js`) |
| `lfdview/models.py` | `CRFT` / `SHIP` meshes, surface markings, shading tables, OBJ export, model poster |
| `common.js` | Shared page code: game selection, data loading, navigation |
| `opl.js` | OPL2 (AdLib chip) emulation |
| `imuse.js` | The games' iMUSE AdLib drivers, rebuilt on top of `opl.js` |
| `*.html` | The pages listed above |

## License

The code of this project (Python extractor, pages, scripts) is licensed under the GNU General
Public License, version 3 or (at your option) any later version. See [LICENSE](LICENSE).

## Rights

X-Wing, TIE Fighter and all their content belong to their respective rights holders. The license
above covers only the code of this project, not the games or anything extracted from them. The
files in `extracted/` are extracts from the game. They must not go into a public repository and are
excluded in `.gitignore`.
