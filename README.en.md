# Ikemen GO Manager (Gestor Ikemen GO)

[Español](README.md) · **English**

A simple window to organise your [Ikemen GO](https://github.com/ikemen-engine/Ikemen-GO) without editing files by hand: characters, stages, music and opponents. It's a single Python file with no libraries to install.

> **The app starts in Spanish.** To switch to English, use the **Español** drop-down in the bottom-left corner. It remembers your choice.

![Stages tab](docs/en/stages.png)

## What you can do

- **Characters:** arrange them on a grid, one after another or just like in your screenpack, group them in slots, disable them, and set their stage, music or AI for when they're your opponent.
- **Colours and quotes:** see each character in all its colours, choose the one it has in the menu, and edit what it says when it wins.
- **Stages:** see them with a picture, sort them, group them, and generate previews for those without one.
- **Install from file:** add characters and stages from `.zip`, `.7z` or `.rar`.
- **Music:** listen to songs, assign them to stages, import them, and fix names the game can't read.
- **Fights:** choose how many fights each `order` gets, who is in each one, and who never appears.
- **Screenpacks:** install them, see them drawn, switch between them, and place the characters that don't fit.
- **Plugins:** install and uninstall the modules that add things to the game.
- **Delete:** characters, stages, songs and screenpacks, with two confirmations and a way back.
- **Undo:** the original is backed up before every change, and you can go back to any earlier point.
- **Game version:** move to a newer or older version of Ikemen GO without losing what is yours, and go back to the one you had.
- **Open the game:** with the **Open Ikemen** button, in sight on every tab.
- **Language:** Spanish or English. It starts in Spanish if your Windows is in Spanish, and in English if it is in any other language. You can change it at the bottom left, and the app remembers your choice.

## Requirements

| | |
|---|---|
| **System** | Windows 10 or 11. Only tested on Windows 10. |
| **Python** | 3.10 or later, with tkinter (included by default). Tested with 3.11. |
| **Ikemen GO** | Already installed, with its `data/select.def` file. |
| **7-Zip** | Optional. Needed for `.7z` and recommended for `.rar`. `.zip` files open without it, even with a password; `.rar` and `.7z` files with a password need it. |

You only need an internet connection to change the version of the game. Linux and macOS are untested. Listening to songs inside the app only works on Windows.

## Installation

1. Install Python from [python.org](https://www.python.org/downloads/windows/), keeping the default options.
2. Download this repository: green button **Code → Download ZIP**, then unzip it.
3. Copy `Gestor Ikemen.pyw` into your Ikemen GO folder, **next to `Ikemen_GO.exe`**:

   ```
   Ikemen GO/
   ├── Ikemen_GO.exe
   ├── Gestor Ikemen.pyw   ← here
   ├── chars/
   ├── data/
   ├── sound/
   └── stages/
   ```

4. Double-click `Gestor Ikemen.pyw`.

To **update**, close the app and replace the file with the new one. To **uninstall**, delete the file, `gestor_ajustes.json` and the `gestor_copias` and `gestor_versiones` folders. Without the first one you can no longer undo changes, and without the second you lose the game versions kept on disk.

You can also run it from a terminal, giving it the game folder:

```powershell
python "Gestor Ikemen.pyw" "C:\path\to\Ikemen GO"
```

## How to use it

Changes to characters, stages and fights stay pending until you click **Save**. A stage's own music, a character's colour and quotes, installs, imports and previews are written when you confirm them. If the game is open, restart it to see the changes.

**Open Ikemen**, at the bottom right, starts the game without leaving the app. If there are unsaved changes it offers to save them first, and if the game is already open it tells you. You can close the app and the game stays open.

### Characters

![Characters tab](docs/en/characters.png)

- Choose how to see them in the top-left corner. **Grid** shows them one after another, without the screenpack's gaps, and is the easiest to work with. **Like the screenpack** uses its same rows, columns and gaps. **List** is a table with their settings. You can do the same in all three, and the app remembers the one you use.
- Hover over a character to see its row and column in the game.
- Drag a character onto **the centre** of another to group them in a slot, or onto **an edge** to place it before or after.
- Set up the selected character on the right. Use Ctrl or Shift to select several. Hover over the **ⓘ** of a field to see what it does.
- **Opponent order** and **Order in Survival** only take numbers. With 0 it will never be an opponent, and it also tells you if no fight uses that number.
- **Stage** opens a gallery with a search box. **Ticked** leaves only the stages chosen for that character; if you untick one there, it stays in view until you click the button again. **Unassigned** leaves only the stages that no other character has.
- **Copy to its variants…** gives the stages and music of the first character in a slot, the main one, to the others. You choose which ones and what gets copied.
- **Menu colour** shows the character in all its colours, to choose the one it has on the select screen. It is also the first one it uses as an opponent.
- **Victory quotes** lets you change, add and remove what it says when it wins, or create them if it has none. Some characters pick the quote by number in their code: it tells you so, because added ones may never show.
- These three options only appear when they can be used. Copying needs a slot with more than one character, and the colour needs several to choose from. Colours and quotes can't be changed if the character is inside a `.zip`.
- Characters that are in `chars` but not in the game are listed at the bottom. Tick them and click **Add ticked**.

### Install from file

In Characters or Stages, click **Install from file…** and choose one or more archives. You'll see what they contain and where each item will go. Nothing you already have is ever overwritten.

If the archive has a password, the app asks for it. This works for characters, stages, songs, screenpacks and plugins. Until you close it, it tries the ones you have already typed before asking again, and it never saves them to disk.

Installing only copies the files. They are then ticked in the bottom list, ready for you to add to the game. If you already have that character or stage in another folder or under another name, it tells you and leaves it unticked.

### Stages

- Switch between **Images** and **List** in the top-left corner. You can drag in both.
- **Generate previews…** creates the picture for stages without one. You see them before saving, and they also show up in the game.
- The **Music** button on the right opens the list of songs. Search by text, double-click to listen and press Enter to choose. Songs nobody uses yet come first.
- **A whole group:** if you select a cell with a number, without picking a variant, the song is set in every stage of the group. If you pick a variant in the **In this slot** row, only that one changes. It also works with several stages selected. **(several)** means they don't have the same song. A single **Undo last change** puts the whole group back as it was.

### Music

![Music tab](docs/en/music.png)

- Pick a stage, pick a song and click **Use this song**. It's written to the `bgmusic` line of the stage's `.def`.
- **Search** filters stages by name or file, and songs by name, folder or the stage that uses them. It ignores case and accents, and you can type several separate words: `kof96 boss`.
- **Without music**, **With music** and **All** filter the stages. With **Without music**, setting a song moves on to the next stage, so you can set up several in a row.
- The ▶ button on each card plays that stage's song. Double-clicking a song plays it too.
- **Import songs…** takes loose songs or archives, and saves them in `sound` or in the subfolder you choose. Type a new name to create it. It remembers your last choice. If you already have that song elsewhere or under another name, it tells you and leaves it unticked.
- **Find duplicates…** shows songs you have more than once, even if their names or mp3 tags differ. Tick the extra copies: the stages and characters that used them switch to the one that stays. It asks for the same double confirmation as deleting, and you can undo it.
- Songs marked ⚠ have a comma, semicolon or hash in their name, which the game can't read. **Fix name…** renames the file and updates the stages that use it.
- The **Won't play** group holds files the game can't play, such as a web page saved with an mp3 name.

### Options: fights and order

![Options tab](docs/en/order.png)

- At the top, set how many fights you play against each `order`. `-1` means no limit and `0` means none.
- Below, see who is in each `order`. Drag characters from one row to another, or click **+** to add them.
- Characters in the **Never appear** row are never your opponents, but you can still pick them.
- Survival has its own setup, under the **Survival** button.

### Screenpacks

![Screenpacks tab](docs/en/screenpacks.png)

All screenpacks use the same characters, stages and options. Select one to see its character limit, how many cells are free, what it lacks, and how the select screen looks with your characters.

- **Install from file…** accepts `.zip`, `.7z` and `.rar`. Each one goes to its own folder inside `data`, with its fonts and sounds. Programs and scripts are not copied. If the download is damaged, the app tells you, and you can see what is still usable.
- **Use this one…** switches the game to that screenpack. Close the game first.
- If your characters don't all fit, you choose what to do:
  - **Group them in slots:** each cell holds several. The screenpack doesn't change.
  - **Make more, smaller cells:** this changes the grid in `system.def`. You can go back to the original later.
  - **Leave them as they are:** you can't pick the extra ones, but they still appear as opponents.
- **Set or change music…** shows the song of each screen (title, character select, victory, options…), with those that don't play in red. There you can listen to it, choose another one from your `sound` folder, or leave the screen without music.
- **Gaps:** some screenpacks leave cells empty on purpose, because the big portraits go on top. The app finds them in the sample list that comes with the screenpack and, when you use it, makes your characters skip them. Your character list doesn't change, so gaps don't carry over from one screenpack to another. If you were already using it, click **Place characters…**.
- The app remembers how your characters were placed in each screenpack, and offers to bring that back when you return to it.

### Plugins

Plugins, which Ikemen GO calls modules, add things to the game: effects, statistics, new modes… They go in `external/mods` and the game loads them by itself when it opens.

![Plugins](docs/en/plugins.png)

- **Install from file…** takes `.zip`, `.7z` and `.rar`. Each plugin goes to the folder its code expects, even if the download has another name, and nothing you already have is ever overwritten.
- **Author's instructions:** if the plugin has them, they are shown on the right. Some ask for steps the app doesn't do for you, such as adding a line to the screenpack's menu.
- **config.ini:** the app tells you whether the plugin's own code already adds what it needs. If so, there is nothing to edit, even if the instructions ask for it.
- **Uninstall…** removes its folder, the settings it has kept in `save` and what the game has written about it in `config.ini`. If you delete it by hand and it is still named there, fights don't start. It asks twice and can be undone.
- A plugin used by `select.def`, a screenpack, a character or another plugin can't be removed. The game must be closed.
- **Safety:** a plugin is a program. Only install those from places you trust. The app warns about those that can run other programs or delete files, but it is not an antivirus.
- Plugins stay when you change the version of the game, although some may stop working.

### Backups

Every time you save, install, import or delete something, the app keeps what was there before. The tab shows all those changes, newest first, and the blue line marks how the game is now.

![Backups](docs/en/backups.png)

- **Go back to before this change…** leaves the game as it was just before the selected change. That change and all the later ones are undone, and you see them first. Double-clicking works too.
- **Redo up to this change…** goes the other way. Undone changes stay above the blue line, and can be redone until you make another change.
- If another program has modified one of the files since, the app tells you which change has the problem and touches nothing.
- **Changes** is how many backups are kept, and **Space limit** how much room they can take. When you save something that goes beyond that, the oldest ones are deleted on their own. The space limit always keeps the last 20 changes; the total doesn't. At first the last 20 changes are kept, with no space limit. Until you choose a total, the app asks once before deleting what goes beyond 20; if you say no, it switches to keeping **All of them**.
- **Delete this and older ones** and **Delete those already undone** remove them by hand, asking twice. What you delete there can't be recovered.

### Game version

To change the version of Ikemen GO, to a newer or an older one.

![Game version](docs/en/version.png)

1. **Look for versions on GitHub** asks which versions there are on the [official GitHub](https://github.com/ikemen-engine/Ikemen-GO/releases). Select one to see what it adds and fixes compared to yours.
2. **Use this version…** downloads it, checks that it arrived intact and shows you what will change. Your game isn't touched until you accept.

- **What changes:** the program, its libraries, its scripts and its common rules. Also whatever came with the game and is still as it came.
- **What doesn't:** your characters, stages, music, settings and the other screenpacks. If you have modified something built in, such as the `ikemen1` screenpack, it stays as you have it. It is listed in case you prefer the one from the new version.
- **Going back:** with **Undo last change**, from **Backups**, or by picking the one you had again, which is kept on your disk. Undoing also brings back the settings you had at that moment.
- **Space:** each version kept takes 50 to 70 MB, and each change also leaves a backup of what was replaced. **Delete the one on disk…** removes those you don't want.
- **Nightly:** this is the development version. GitHub only keeps the latest one, so you will only have the older ones if they are on your disk.
- **v1.0.0:** it writes slots another way, and the app adapts `select.def` both on the way there and back. It can't group stages: they show up one by one in the game, but the app remembers the groups.
- Versions before v1.0.0 aren't offered, because their settings and screenpacks are of another kind.
- Close the game before changing. GitHub takes 60 questions an hour; if they run out, the app tells you.

#### How versions are compared

**What each one brings.** The program has written inside which exact point of the code it was built from. The app reads yours and asks GitHub for the difference with that of the other version:

- **It has N changes that yours doesn't:** what you gain by changing.
- **It lacks N changes that yours has:** what you lose. A version can have both. v1.0.0, for example, has 146 changes that aren't in the nightly of 31/12/2026, and lacks 1024 of its changes.
- **New** and **Fixed:** the changes its authors mark that way. They add up to less than the total because internal changes, and those marked for the web, Linux, macOS, Android or iOS, aren't listed.

**What changes in your game.** The app compares each file in three places: as it came with your version, as you have it now, and as it comes in the other one.

| The file… | What the app does |
|---|---|
| is the same in the other version | Nothing. If only the line endings differ, it counts as the same. |
| belongs to the program | Always replaces it, because the whole program must be of the same version. If you had modified it, the app tells you and yours is kept in the backup. |
| is built in and is as it came | Replaces it with the one from the other version. |
| is built in, but isn't as it came | It stays as you have it and is listed with the reason: **you have changed it** or **comes from another official version**. |
| only comes in the other version | Adds it. |
| is built in and you deleted it | It doesn't come back, unless it belongs to the program. |
| belongs to the program, but the other version doesn't use it | Removes it, and it is kept in the backup. |
| didn't come with the game | Doesn't even look at it: it is yours. |

- **Part by part:** if you have changed one file of a screenpack, the whole screenpack stays, because its files only work together. The same goes for each character, for each stage, and for the lifebars, effects, sounds and fonts as a whole.
- **Never replaced:** `data/select.def` and the `save` folder. In `select.def`, only the way slots are written is adapted.
- **Without a connection:** if your version isn't kept on disk and GitHub doesn't answer, there is no way to know which files are the original ones. The app tells you and leaves everything that is different as it is, except the program.

### Delete

**Delete from disk…**, in Characters, Stages and Screenpacks, and **Delete songs…**, in Music, show a list with the files and the size of each item. You confirm twice before anything is deleted.

- **Characters and stages** must be out of the game first: click **Disable** and **Save**. Those not loaded can be deleted directly.
- Whatever something else needs can't be deleted: a stage that belongs to a character, a folder shared with an active character, or files used by the game's configuration or the screenpack.
- **Screenpacks:** the one you are using can't be deleted, nor one that another depends on.
- **Songs** can be deleted even if they are in use. The stages and characters that used them are left without that music. Those used by a screenpack can't be deleted until you give it another one.
- **Undo last change** brings everything back. Deleted files wait in `gestor_copias`, so they still take up space until you delete them from the **Backups** tab

## Files it changes

| File | When |
|---|---|
| `data/select.def` | When you click Save. Your comments are kept. |
| `save/config.ini` | When you switch screenpack, only the `Motif` line. When you remove a plugin, what names it in `[Common]`. When you undo a version change, the one you had comes back. |
| `Ikemen_GO.exe`, `lib/`, `external/`, `data/`, `font/` and the rest of what comes with the game | When you change version. What you have modified stays, unless you tick it. |
| A screenpack's `system.def` | When you use it, so that it reads your `select.def` and skips the gaps for the portraits, and when you change its grid or music. |
| A stage's `.def` | When you set or remove its music. |
| A character's `.def` | When you choose its menu colour (`pal.defaults`). |
| A character's `.cns` | When you save its victory quotes (`[Quotes]`). |
| A stage's `.sff` | When you generate its preview. |
| `chars/`, `stages/`, `sound/`, `data/` | When you install or import. It only adds files and never overwrites existing ones. Deleting moves them to `gestor_copias`. |
| A song's name | When you use **Fix name…** |
| `external/mods/` | When you install or uninstall plugins. |
| `gestor_copias/` | Backups used to undo, and deleted files. |
| `gestor_versiones/` | The game versions kept on disk, and what GitHub has answered, so as not to ask twice. |
| `gestor_ajustes.json` | Language, volume, chosen views, backup total and limit, and how the characters and the grid were in each screenpack. |

**Undo last change** restores the files as they were. If another program has modified them since, the app warns you and leaves them alone.

## Troubleshooting

- **"Can't find … select.def"** ("No encuentro…" in Spanish): the app isn't in the Ikemen GO folder.
- **Nothing opens when you double-click:** Python isn't installed, or `.pyw` files open with another program. Right-click → **Open with** → **Python**.
- **A character or stage shows "missing …":** it lacks an essential file. The app won't let you add it, because the game wouldn't start.
- **An archive doesn't open:** it may be damaged or need 7-Zip. If it doesn't accept a password you know is right, the file is damaged: download it again.
- **A MIDI file doesn't play in the game:** Ikemen GO needs a SoundFont, set in `save/config.ini`.

## Changing the code

[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) explains how each section works, how they connect and where to make each kind of change.

## License

[MIT](LICENSE). It covers the tool and its documentation, not the Ikemen GO content shown in the screenshots.

## Credits

Unofficial project, not affiliated with the Ikemen GO team or Elecbyte. It includes no characters, stages or music. The screenshots show content that ships with Ikemen GO, by its respective authors, including Elecbyte, Phantom.of.the.Server, SuperFromND and Ohmga Shironeko.
