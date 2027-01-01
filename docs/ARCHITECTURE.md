# How the code works

A map of `Gestor Ikemen.pyw` for anyone who is going to change it. The code comments explain each function. This page explains how the parts fit together and where to make each kind of change.

## Overview

One file, standard library only, in two layers:

```
window   ventana(): Editor, Formulario, Parrilla, Grupos, Sonido…
            │  calls methods, shows ErrorGestor messages
            ▼
disk     Gestor: scans, checks, saves, undoes, redoes
            │
            ├── SelectDef           editable copy of data/select.def, in memory
            ├── leer_def            read-only view of any .def
            ├── sprite_png, componer   images from .sff files
            ├── extraer, es_audio   archives and songs
            └── pedir, consultar    GitHub, only for the versions of the game
```

`Gestor` and everything below it work without the window, so they can be tested from a plain script:

```python
import importlib.util
from importlib.machinery import SourceFileLoader

loader = SourceFileLoader("gestor", "Gestor Ikemen.pyw")
G = importlib.util.module_from_spec(importlib.util.spec_from_loader("gestor", loader))
loader.exec_module(G)

g = G.Gestor("C:/path/to/a/COPY/of/Ikemen GO")
print(len(g.chars_disco), len(g.stages_disco), len(g.canciones))
```

## Sections, in file order

| Section | Main names | What it does |
|---|---|---|
| language | `tr`, `EN`, `IDIOMAS`, `idioma_sistema` | Spanish texts in the code, English in `EN`; until the user chooses, the language Windows is shown in decides |
| reading .def files | `leer_def`, `texto`, `norm` | Parsing for display and comparison |
| select.def | `SelectDef`, `Entrada`, `Slot`, `Opcion` | Edits the roster without altering untouched lines |
| | `reparto`, `orders_que_salen`, `combates` | Works out which matches the game will really play |
| .sff images | `sprite_png`, `_sff1`, `_sff2` | Sprites to PNG |
| character colours | `leer_act`, `sprite_con_color`, `pose` | Palettes, and sprites painted with them as the game does |
| victory quotes | `leer_frases`, `escribir_frases` | The `[Quotes]` section of a `.cns` |
| stage previews | `componer`, `anadir_sprite` | Draws a stage and stores the picture in its `.sff` |
| songs | `es_audio`, `mismas_canciones`, `pausar_propia` | Real audio check, duplicates, extra music fix |
| archives | `descomprimir`, `abrir_comprimido`, `extraer` | `.zip`, `.7z`, `.rar`; `ErrorDanado` when one is broken, `ErrorClave` when it needs another password |
| screenpacks | `rejilla`, `huecos_de_lista`, `filas_vistas`, `poner_claves`, `parrilla_para` | The grid of a `system.def`, and changing single values |
| | `leer_colocacion`, `poner_colocacion`, `agrupar_para` | Where each character is, and grouping them to fit |
| plugins | `rutas_plugin`, `leer_codigo`, `peligros`, `leeme` | What the code of a plugin names, and what it can reach |
| versions of the game | `versiones_publicadas`, `novedades`, `pedir`, `consultar` | The only code that uses the network |
| | `version_de`, `slots_viejos`, `huellas`, `bloque` | What a program, a `main.lua` or a file says about its version |
| disk | `Gestor` | The only code that writes to the game folder |
| song playback | `Reproductor` | Windows' MFPlay through ctypes |
| window | `ventana`, `CAMPOS`, `LISTAS` | The whole interface |

Inside `ventana`:

| Part | Role |
|---|---|
| `Sonido` | Playback bar shared by every tab |
| `Lista` | Tickable list of what is not in the game yet |
| `Formulario` | Settings of the selected entries, built from `CAMPOS` |
| `ayuda`, `numerico`, `sin_rueda` | The (i) with its text, the digits-only box, and protection from the mouse wheel |
| `Galeria` | Dialog with pictures to tick: stages, or the colours of a character |
| `Iconos` | Loads images little by little; base of `Parrilla`, `Tarjetas` and `Grupos` |
| `Parrilla` | Character grid and stage cards, with drag and drop. `seguida` tells the two character views apart, and `medir` adapts it to the screenpack in use every time it is drawn |
| `Tarjetas` | Stage cards of the Music tab |
| `Editor` | A whole tab: grid or list, form and new items |
| `Grupos` | Board with the characters in each order |
| `Packs` | Screenpacks tab: the table, the details (`datos`) and the drawing |
| `musica_del_pack` | Dialog with the music of each screen of a screenpack |
| `cambiar_pack` | Dialog with the ways of placing the characters |
| `Plugins` | Plugins tab: the table, the details and the author's instructions |
| `Copias`, `podar`, `leer_limites`, `estrenar_total` | Backups tab, applying the total and the space limit, and asking before the default total deletes anything |
| `Versiones` | Game version tab: the table, what's new, and the dialog with what would change |
| `esperando` | Runs slow work in a thread; with `progreso`, it shows how far it is and can be cancelled |

## What happens when…

**The window opens.** `ventana` creates a `Gestor`, which loads `select.def` (`recargar`) and scans the folders (`escanear`). Then `refrescar` draws every tab.

**A field is edited.** `Formulario.cambio` checks the value and calls `Entrada.poner`. Only the model in memory changes. `actualizar_pie` enables **Save** because `SelectDef.sucio` is now true.

**A menu colour or a quote is changed.** `Formulario.elegir_color` and `Formulario.editar_frases` call `Gestor.poner_color` and `Gestor.guardar_frases`, which write the character's files at once. `Formulario._de_sus_archivos` hides their rows when `Gestor.colores` or `Gestor.frases` return `None`.

**Stages and music are copied to variants.** `Formulario.copiar_a_variantes` takes the first entry of each slot on screen as the main one. It works out every value before changing anything, and it stays pending until **Save**.

**Save is clicked.** `Gestor.guardar_select` refuses if the file has changed on disk. Otherwise it backs up the original and writes the new one, together with the stages that `_ajustar_propias` has to modify.

**The game is opened.** `abrir`, in the bottom bar, offers to save, because the game only reads its files when it starts. It uses `Gestor._comprobar_cerrado` to know whether it is already open, and then asks before opening another one. `Gestor.abrir_juego` starts `Ikemen_GO.exe` from its own folder, as the game looks for its files there, and doesn't wait for it: it stays open when the manager is closed.

**A stage's own music is set.** `musica_en_def` calls `Gestor.poner_musica`, which writes the stage's `.def` at once, without waiting for **Save**. The song comes from `poner` in the Music tab, which then selects the next stage if the filter hides this one, or from the `elegir_cancion` dialog opened by `Formulario`. Both functions take a list of stages: the form passes every stage on screen (`Formulario.rutas`, a whole slot if that is what is selected), and they are saved as one change. `_con_cancion` prepares each file first, so nothing is written if one of them fails.

**Something is typed in a search box.** `buscador` calls the function that redraws its list, and that one keeps what `coincide` accepts. In the Music tab, `datos["todos"]` has every stage and `datos["stages"]` only those on screen. `Galeria.ordenar` hides the rest, which keep their tick. The stage picker, `Formulario.elegir_stages`, also hides by the **Show** buttons (all, ticked, unassigned); ticking doesn't hide anything until `ordenar` runs again, so that a mistaken click can be put right.

**An archive has a password.** `descomprimir` raises `ErrorClave`, and `abrir_comprimido` tries the passwords already known and then calls `pedir`, until one works or the user gives up. Since that happens in the thread of `esperando`, `pedir_clave` leaves the question in `dudas` and waits; `esperando` shows `dialogo_clave` and answers. The passwords that worked stay in `claves`, in memory only. 7-Zip gets them through its input, not in its command line, which other programs can read; `tar.exe`, used for `.zip` files when there is no 7-Zip, only takes them in the command line.

**A package is installed.** `extraer` unpacks it into a temporary folder, `Gestor.analizar` describes its contents, the user chooses, and `Gestor.instalar` copies. Then it is ticked in `Lista`, but not added to the game.

**Something is deleted.** `borrar_del_disco` shows `Gestor.borrables`, asks twice and calls `Gestor.borrar`. That one checks everything again, moves the files to `gestor_copias/<date>/borrado` and removes every mention of them, as a single change. `_usos_archivos` and `_usuarios_canciones` know who needs each file.

**A screenpack is installed.** `Gestor.analizar_screenpacks` finds each `system.def` with pictures. `_paquete_pack` chooses its folder in `data` and `_traer_sueltos` adds the fonts and sounds it takes from outside its folder, placed where the engine looks first. `_faltan` checks that everything it asks for would be found. `Gestor.instalar` copies it, like any other package.

**The screenpack is switched.** `cambiar_pack` shows what `Gestor.opciones_pack` offers and calls `Gestor.usar_pack`. That one writes the `Motif` line, makes the `system.def` read `data/select.def`, and places the characters or changes the grid, all as one change. The placement being left is kept in the settings under `colocaciones`, and the grid a screenpack came with under `parrillas`.

**The gaps of a screenpack are found.** `huecos_de_lista` reads the select.def that comes with the screenpack and returns the cells filled with names that are not characters (`NOMBRE_HUECO`). `Gestor._con_huecos` adds them to the parsed `system.def`, so limits, drawings and placements already count them, and `usar_pack` writes them as `cell.column-row.skip = 1`. They never go in the user's select.def. If a `system.def` already skips any cell, its list is not looked at again, or the gaps would add up every time. `parrilla_para` moves the gaps and the cursors' starting cells to the smaller grid.

**A screenpack's music is changed.** `musica_del_pack` lists `Gestor.musica_pack` and calls `Gestor.poner_musica_pack`, which writes the `[Music]` section of that `system.def` at once. `_canciones_packs` makes those songs count as used, blocks deleting them, and lets `arreglar_cancion` update their name.

**A plugin is installed.** `Gestor.analizar_plugins` looks for `.lua` files in the extracted folders. If the package comes with `external/mods`, everything below it is used, plus its files for `data`, `font`, `sound`, `chars` or `stages` (`extras`); `external/script` is never copied. If it is just a folder, `Gestor._carpeta_plugin` finds the name it must have, because plugins have their own path written in the code. Lua code beside a character or a screenpack is not a plugin. `Gestor.instalar_plugins` copies it like any other package and keeps the `extras` in the settings under `plugins`.

**A plugin is uninstalled.** `Gestor.desinstalar_plugins` refuses if the game is open or `Gestor.usos_plugin` finds someone who names it. It moves to the backup its folder, its `extras` and the files it made in `save` (those its code names and that are called like it). `Gestor._quitar_comunes` takes its files out of `[Common]` in `config.ini` and notes them down in `comunes.json`, inside the backup; `Gestor._devolver_comunes` puts them back, keeping whatever has changed since. Undoing an installation does the same.

**A backup is deleted.** `Gestor.borrar_copias` only accepts undone changes, or the oldest ones without gaps, because undo goes from last to first. Those that can be redone only go all together. `podar` runs from `actualizar_pie` whenever there is a new last change, with the limits of `leer_limites`: the user's, or `TOTAL_COPIAS` changes and no space limit. While `total_copias` is not in the settings, `podar` deletes nothing because of the total: `estrenar_total` asks once, and the answer is saved as the user's choice (20, or 0 to keep them all). `Gestor.podar_copias` deletes the undone ones first and then the oldest; the total counts both, and never the ones that can be redone.

**Something is a duplicate.** Files are compared by content, never by name. `mismas_canciones` groups songs with the same sound, ignoring .mp3 tags. `Gestor._personaje_igual` and `Gestor._stage_igual` look for an installed twin of a package; for stages, the name, music and preview may differ, and for characters, the colour and quotes (`sin_ajustes`). They only add a note and remove the tick. `borrar_repetidas` shows `Gestor.repetidas` and calls `Gestor.borrar` with the songs to use instead.

**Undo is clicked.** `Gestor.deshacer` reads the newest `info.json` in `gestor_copias` without a `deshecho` mark. If any file has changed since, it stops before touching anything. A screenpack switch is undone by value (`motif` in `info.json`), not by restoring `config.ini`, because the game writes that file too. Before finishing, it leaves in the backup folder what redoing needs (`despues0`, `despues1`…, and installed files in `borrado`) and a `deshecho` file. That file is empty if an old version undid the change, which then can't be redone.

**The user goes back to a change.** `Gestor.pasos` lists the backups to go through and `Gestor.restaurar` calls `Gestor.deshacer` on each one, newest first. For a change that can be redone it calls `Gestor.rehacer`, oldest first. `Gestor.copias` marks as `rehacible` only those undone after the last change that stands, so any new change closes the way forward. If one step fails, the ones already taken are reverted. Each step is all or nothing too, thanks to `_aplicar`.

**Versions are looked for.** `Versiones.buscar` calls `Gestor.buscar_versiones` and, for each version, `novedades`. GitHub is only asked here and when a version is used, always after pressing a button. `Versiones.pintar` joins three lists by commit: the installed one (`Gestor.version`, read from the build data inside `Ikemen_GO.exe`), those in `gestor_versiones` (`Gestor.versiones_guardadas`) and the published ones.

**The version is changed.** It takes three steps, and only the last one touches the game:

1. `Gestor.descargar_version` downloads the `.zip`, compares its SHA-256 with the one GitHub gives, and keeps it in `gestor_versiones`.
2. `Gestor.plan_version` compares the game with the new version and with the one installed (`Gestor._originales`). Files of the program (`MOTOR`) are always replaced. The rest are replaced if they are as they came. If not, their whole `bloque` stays and is offered in the dialog. `Gestor._es_oficial` tells what the user changed from what comes from another official version. The next section has the details.
3. `Gestor.usar_version` keeps the version being left (`Gestor._guardar_instalada`) and writes the change as one backup, with the files in `antes` and `despues` and the list in `cambiados` of `info.json`. `Gestor._intercambiar` swaps them, and is also what undo and redo use. `config.ini` travels with the backup, because each version writes it again in its own way.

**select.def is adapted to a version.** `SelectDef.viejo` says how slots are written and `SelectDef.convertir` changes it. `Gestor.recargar` finds it out with `slots_viejos`. For v1.0.0, slots are `slot = {` with the keys in `TECLAS_SLOT`, and stage slots are left as comments (`;gestor: slot {`) that `SelectDef` still understands.

## How versions are compared

**Which version is which.** A version is its commit, never its name, because every nightly is called `nightly`. `version_de` reads `vcs.revision` and `vcs.time` from the data Go leaves inside `Ikemen_GO.exe`. The names of the stable ones are learnt in `Gestor.buscar_versiones` and kept in the settings under `versiones`; until then, an installed version that isn't kept on disk is shown as a nightly. Published versions show the day they were released, and the others the day of their commit, so the date of one version can move by a day.

**What a version brings.** `novedades` uses GitHub's `compare/<installed>...<other>`. `ahead_by` and `behind_by` are the changes it adds and lacks; two versions from different branches have both. The lists come from the commit messages: `feat:` is new and `fix:` is fixed. Those with the scope of another system, such as `fix(macos):`, are left out. It reads 500 commits at most.

**Whether two files are the same.** `huellas` returns the names git gives to a file (the SHA-1 of its blob), as it is and with Unix line endings. Two files are the same if they share any. So files on disk, in a `.zip` and in GitHub's lists can be compared without downloading them, and git changing the line endings doesn't count as a change.

**How a file came.** `Gestor._originales` returns `{file: names}` for the installed version, from the first of these that works:

1. What was already found out, kept in `gestor_versiones/consultas.json`.
2. Its `.zip` in `gestor_versiones`. Those made by `_guardar_instalada` only have the program and the files that were as they came, so they carry the whole list in `originales.json`.
3. The lists of files on GitHub. A release joins two repositories, Ikemen-GO and Ikemen-GO-Screenpack, and nothing says which commit of the second one was used. So it takes the last three until an hour after the program's commit, and any of their contents counts as original.

If none works it returns `None`, and the plan says so in `conocidos`.

**What happens to each file.** `Gestor.plan_version` goes through the files of the new version. `data/select.def` and `save/` are skipped, and the rest end up in one of these keys:

| On disk | Belongs to `MOTOR` | Doesn't |
|---|---|---|
| Same as the new one | nothing | nothing |
| As it came | `poner` | `poner`, unless another file of its `bloque` isn't as it came |
| Not as it came | `poner`, and `motor` to warn about it | `bloques`: the whole part stays unless the user ticks it |
| Missing, and the installed version had it | `poner` | nothing: the user deleted it |
| Missing, and the installed version didn't have it | `poner` | `poner` |

Then `quitar` gets the files of the program that the new version doesn't have: everything in `lib`, and the rest only if they are as they came. Files that are in neither version are never looked at.

**Who changed it.** `Gestor._es_oficial` asks GitHub for the blob with that name. If the repository has it, the file comes from some official version (`viejos`); if not, the user changed it (`tuyos`); without an answer, it is `dudosos`. It only changes the text in the dialog, never what is replaced.

## Where to change things

| To… | Change |
|---|---|
| Add a field to a form | Add `(key, label, help, type)` to `CAMPOS`, and both texts to `EN`. Reading, writing and saving already work. |
| Add a field type | The widget in `Formulario._campo`, the check in `valido`, and, if it is not shown as written, `Formulario._leer` and `Formulario.cambio` |
| Add a field that picks from a fixed list | Its values and texts in `LISTAS`, and use that name as the type |
| Change the notes next to the order fields | `Formulario.anotar` |
| Change which sprite shows a colour | `Gestor.imagen_color` |
| Add or change a text | Write it in Spanish inside `tr("…")` and add it to `EN`, with the same number of `{}` |
| Add a language | `IDIOMAS`, and make `tr` choose among dictionaries; today it only knows `EN` |
| Support another audio format | `AUDIO`, and its signature in `es_audio` |
| Change how the password of an archive is asked for | `dialogo_clave`, and `abrir_comprimido` for which ones are tried |
| Support another archive format | `COMPRIMIDOS`, its signature in `descomprimir`, and the filters in `instalar_paquetes` and `importar_musica` |
| Change what gets installed | `Gestor._paquete_personaje` and `Gestor._paquete_stage` |
| Change what can be deleted, or what goes with it | `Gestor.borrables`, `Gestor._propios_stage` and `Gestor._usos_archivos` |
| Change what counts as a duplicate | `mismas_canciones`, `Gestor._personaje_igual` and `Gestor._stage_igual` |
| Change which copy is suggested to keep | The order in `Gestor.repetidas` |
| Change which files are essential | `Gestor.falta`; for packages, the two methods above too |
| Change how searching works | `coincide` and `plano`, used by every search box |
| Add a search box to a list | `buscador(parent, redraw)`, and `coincide` when filling the list |
| Change what counts as having music | `con_musica` |
| Change how songs are grouped | `llenar_canciones`, used by the Music tab and by `elegir_cancion` |
| Change the look of the stage cards | `carta`, used by both the Stages and Music tabs |
| Change the look of the character grid | `Parrilla.celda` |
| Change what dragging does | `Parrilla.calcular` chooses the target and `Parrilla.soltar` applies it |
| Add a way of placing characters | `Gestor.opciones_pack` and `Gestor.usar_pack`, and its text in `cambiar_pack` |
| Add a screen that can have music | `PANTALLAS_MUSICA`, and its name to `EN` |
| Recognise another name used for gaps | `NOMBRE_HUECO` |
| Open the game with other options | `Gestor.abrir_juego` |
| Change what is shown about a screenpack | `Packs.datos` |
| Change what is never copied from a download | `PROGRAMAS` |
| Change the backup limits offered, or how many the space limit always keeps | `Copias.TOTALES`, `Copias.LIMITES` and `MINIMO_COPIAS` |
| Change how many changes are kept by default | `TOTAL_COPIAS`, which must be one of `Copias.TOTALES` |
| Change which language it starts in | `idioma_sistema` |
| Change which stages can be shown when choosing one for a character | `ordenar`, in `Formulario.elegir_stages` |
| Change which files always go with the program | `MOTOR` |
| Change what is shown about a plugin | `Gestor.plugins` and `Plugins.ver` |
| Change which code a plugin is warned about | `peligros` |
| Support another way of packing plugins | `Gestor.analizar_plugins` and `Gestor._carpeta_plugin` |
| Change which files are replaced together | `bloque` |
| Change what happens to each file | `Gestor.plan_version`, and the tables in this page and in both READMEs |
| Change which changes are listed as new or fixed | `novedades` |
| Change which versions are offered | `versiones_publicadas` and `NOMBRE_VERSION` |
| Change what is shown about a version | `Versiones.ver`, and `Versiones.resumen` for the dialog |
| Save a new kind of change | Add what it needs to `info.json`, and teach both `Gestor.deshacer` and `Gestor.rehacer` to use it |
| Add a saved setting | `guardar_ajuste` to write it and `leer_ajustes` to read it |
| Add a game mode | `MODOS` (default matches) and `NOMBRE_MODO` (its label) |
| Write a file | Always `Gestor._guardar` or `Gestor._guardar_varios`, so that it can be undone |

## Rules to keep

- **Edit bytes, not text.** Files mix encodings. Decode only to show or compare.
- **Untouched lines stay identical.** Saving without changes must produce the same file.
- **Expected problems raise `ErrorGestor`** with a text for the user. In the window, wrap the action in `intentar`.
- **Never delete user files.** Move them with `Gestor._retirar`, so that they can be recovered. Only `Gestor.borrar_copias` deletes for good, and only backups.
- **Only ask GitHub when the user presses a button**, always through `pedir`, and remember the answers: it takes 60 questions an hour.
- **Threads never touch Tk.** Slow work goes through `esperando`.
- **Every function has an English docstring**, and comments are in English. UI texts are in Spanish, through `tr`.
- **Try changes on a copy of the game folder**, and check the effect in the game itself.

## How the engine behaves

Found by testing with the real game, and the reason for some code that may look odd:

- A character with a missing essential file stops the game from starting, so `Gestor.anadir` refuses it.
- Characters in order 0 never appear as opponents. Nor do those in orders without matches, or after an order set to `-1`.
- Survival uses `ordersurvival` and ignores `order`.
- Song names with a comma, semicolon or hash cannot be read.
- A stage whose `bgmusic` is empty plays without music and without errors.
- If a stage has its own `[Music]` lines, even empty, they are drawn by lot against the extra music. `pausar_propia` comments them out.
- Colour 0 of a palette is transparent, so previews never use it.
- The colour on the select screen is the first number of `pal.defaults` that exists. As an opponent, a character uses the first one that is not taken.
- `pal.defaults` is read up to the first space after a number, so it is written without spaces.
- A file named in a `system.def` is looked for next to it, then in the game folder, then in `data`; each time also inside `font/` for fonts. So a screenpack with its own `select.def` would hide the user's.
- With `cell.column-row.skip = 1` in `[Select Info]`, the engine moves the character that would go there to the next cell, and the cursor jumps over it.
- Each screen of a screenpack plays its own `.bgm` from `[Music]`. A section in the game's language, such as `[en.Music]`, wins key by key.
- Characters beyond rows × columns are loaded and appear as opponents, but can't be picked. Rows that fall off the screen can be picked without being seen.
- A missing font or song doesn't stop the game. Without its pictures a screenpack opens, but nothing can be seen. Without `fight.def` the game uses the one in `data`, and if there is none it doesn't start.
- `.act` files store their 256 colours backwards.
- A palette only recolours the sprites that share the main one. Many big portraits have their own and never change.
- `[Quotes]` is only read from the file in `cns`, not from the `st` ones. A section in the game's language, such as `[en.Quotes]`, wins. Anything after a semicolon is lost.
- Without a number from the character's code, the victory screen picks one of its quotes at random.

- The program, `external/script` and the common files in `data` only work with those of the same version.
- v1.0.0 reads slots as `slot = {`, needs `next` and `previous` to reach the characters after the first, and has no slots for stages. Later versions read `slot {`. Each one takes the other's as separate characters.
- v1.0.0 rewrites `config.ini` when it starts: it changes the comments and adds two options of its own, but keeps the value of those it doesn't know.
- Every `.lua` in `external/mods` is loaded when the game opens, at any depth, except those whose name starts with `-`.
- A plugin adds its states to `Common.States` in memory. Saving the options leaves them out of `config.ini`, but saving an address in the network menu writes them there. If one of those files is missing later, the game opens but no fight starts.
- Windows doesn't let anyone replace `Ikemen_GO.exe` while the game is open.

## Names in Spanish

| Name | Meaning | Name | Meaning |
|---|---|---|---|
| `entrada` | entry (character or stage) | `ficha` | tab |
| `nodo` | node of `select.def` | `pie` | bottom bar |
| `casilla` | cell | `carta` | card |
| `parrilla` | grid | `cancion` | song |
| `rival` | opponent | `bucle` | loop |
| `elegidos` | selected | `marcados` | ticked |
| `falta` | missing | `fallo` | reason it fails |
| `sucio` | has unsaved changes | `copia` | backup |
| `anadir` | add | `quitar` | remove |
| `guardar` | save | `deshacer`, `rehacer` | undo, redo |
| `colocaciones` | placements | `podar` | prune |
| `pintar`, `dibujar` | draw | `coger`, `arrastrar`, `soltar` | press, drag, drop |
