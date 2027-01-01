# Gestor Ikemen GO

[Español](README.md)

A simple window to organise your [Ikemen GO](https://github.com/ikemen-engine/Ikemen-GO) without editing files by hand: characters, stages, music and opponents. It's a single Python file with no libraries to install.

The app starts in Spanish. To switch, pick **English** in the bottom-left corner.

![Stages tab](docs/stages.png)

## What you can do

- **Characters:** arrange them on a grid like your screenpack's, group them in slots, disable them, and set their stage, music or AI for when they're your opponent.
- **Stages:** see them with a picture, sort them, group them, and generate previews for those without one.
- **Install from file:** add characters and stages from `.zip`, `.7z` or `.rar`.
- **Music:** listen to songs, assign them to stages, import them, and fix names the game can't read.
- **Matches:** choose how many matches each `order` gets, who is in each one, and who never appears.
- **Undo:** the original is backed up before every change.
- **Language:** Spanish or English.

## Requirements

| | |
|---|---|
| **System** | Windows 10 or 11. Only tested on Windows 10. |
| **Python** | 3.10 or later, with tkinter (included by default). Tested with 3.11. |
| **Ikemen GO** | Already installed, with its `data/select.def` file. |
| **7-Zip** | Optional. Needed for `.7z` and recommended for `.rar`. `.zip` files open without it. |

Linux and macOS are untested. Listening to songs inside the app only works on Windows.

## Installation

1. Install Python from [python.org](https://www.python.org/downloads/windows/), keeping the default options.
2. Download this repository: green button **Code → Download ZIP**, then unzip it.
3. Copy `Gestor Ikemen.pyw` into your Ikemen GO folder, **next to `Ikemen_GO.exe`**.
4. Double-click `Gestor Ikemen.pyw`.

To **update**, close the app and replace the file. To **uninstall**, delete the file, `gestor_ajustes.json` and the `gestor_copias` folder. Without that folder you can no longer undo changes.

You can also run it from a terminal, giving it the game folder:

```powershell
python "Gestor Ikemen.pyw" "C:\path\to\Ikemen GO"
```

## How to use it

Changes to characters, stages and matches stay pending until you click **Save**. A stage's own music, installs, imports and previews are written when you confirm them. If the game is open, restart it to see the changes.

- **Characters:** drag one onto **the centre** of another to group them in a slot, or onto **an edge** to place it before or after. Characters that are in `chars` but not in the game are listed at the bottom.
- **Install from file…** shows what each archive contains and where it will go. It never overwrites anything. Installed items are then ticked in the bottom list, ready to be added to the game.
- **Stages:** switch between **Images** and **List**. You can drag in both.
- **Music:** pick a stage, pick a song and assign it. It's written to the `bgmusic` line of the stage's `.def`. Songs marked ⚠ have a comma, semicolon or hash in their name, which the game can't read; **Fix name…** renames the file and updates the stages that use it.
- **Options:** set the number of matches per `order` at the top (`-1` is no limit, `0` is none) and drag characters between orders below. Those in order 0 are never your opponents, but you can still pick them. Survival has its own setup.

## Files it changes

| File | When |
|---|---|
| `data/select.def` | When you click Save. Your comments are kept. |
| A stage's `.def` | When you set or remove its music. |
| A stage's `.sff` | When you generate its preview. |
| `chars/`, `stages/`, `sound/` | When you install or import. It only adds files. |
| A song's name | When you use **Fix name…** |
| `gestor_copias/` | Backups used to undo. |
| `gestor_ajustes.json` | Language, volume and chosen views. |

**Undo last change** restores the files. If another program has modified them since, it warns you and leaves them alone.

## License

[MIT](LICENSE). It covers the tool and its documentation, not the Ikemen GO content shown in the screenshots.

## Credits

Unofficial project, not affiliated with the Ikemen GO team or Elecbyte. It includes no characters, stages or music. The screenshots show content that ships with Ikemen GO, by its respective authors, including Elecbyte, Phantom.of.the.Server, SuperFromND and Ohmga Shironeko.
