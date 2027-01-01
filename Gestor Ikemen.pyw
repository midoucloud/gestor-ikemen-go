# -*- coding: utf-8 -*-
"""Simple manager for Ikemen GO: characters, stages, music and options.

Double-click to open it. It only modifies:
  - data/select.def     (characters, stages and options, when Save is clicked)
  - a stage's .def      (its bgmusic line, when a song is picked; if it only has extra music,
                         its empty [Music] is disabled so that the extra one always plays)
  - a stage's .sff      (its preview, if it has none and you generate it)
It also copies what you install from a file into chars, stages and sound, never overwriting.
What you delete from those folders is moved to the backup folder, so it can be undone.
The language is chosen at the bottom left and remembered in gestor_ajustes.json, like the views.
A backup is kept in the "gestor_copias" folder before every change.

UI texts are written in Spanish and go through tr(); their English version is in EN.

Each section starts with a summary of how it works. The full map, the data flow and where to make
each kind of change are in docs/ARCHITECTURE.md of the repository.
"""
import ctypes
import errno
import hashlib
import http.client
import itertools
import json
import mmap
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import urllib.error
import urllib.request
import webbrowser
import zipfile
import zlib
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

AUDIO = {".mp3", ".ogg", ".wav", ".flac", ".mid", ".midi", ".mod", ".xm", ".it", ".s3m"}
COPIAS = "gestor_copias"
BORRADO = "borrado"  # where deleted files wait, inside their backup folder
AJUSTES = "gestor_ajustes.json"  # only created when a setting changes
# Screens of a screenpack that can have music: {key in its [Music] section: name}
NOMBRE_HUECO = re.compile(r"[\W_]*|.*\b(?:empty|blank|dummy|null|none|vac[ií]o)\b.*")  # not a character, in a list
PANTALLAS_MUSICA = {"title.bgm": "Portada y menú", "select.bgm": "Selección de personaje",
                    "vs.bgm": "Presentación del combate", "victory.bgm": "Victoria",
                    "continue.bgm": "Pantalla de continuar", "continue.end.bgm": "Fin del juego",
                    "results.bgm": "Resultados", "hiscore.bgm": "Récords",
                    "option.bgm": "Opciones", "replay.bgm": "Repeticiones"}
MINIMO_COPIAS = 20  # the space limit never deletes the backups of the last changes
TOTAL_COPIAS = 20  # how many changes are kept if the user hasn't chosen
# Files that are never copied from a downloaded screenpack: programs and scripts
PROGRAMAS = {".exe", ".dll", ".bat", ".com", ".scr", ".msi", ".ps1", ".vbs", ".js", ".lua", ".lnk", ".reg", ".url"}
MARCA = ";desactivado: "
PLUGINS = "external/mods"  # the game loads every .lua in here, except those whose name starts with "-"
COMUNES = "comunes.json"  # in a backup folder: what was taken out of config.ini along with some plugins
GRUPO = ";gestor: "  # the lines of a slot of stages, for the versions of the game that don't have them
# ---- versions of the game
PROYECTO = "ikemen-engine/Ikemen-GO"
VERSIONES = "gestor_versiones"  # the versions kept on disk: <name>-<date>-<commit>.zip
CONSULTAS = "consultas.json"  # inside it: the files of each version, and which ones are official
NOMBRE_VERSION = re.compile(r"(.+)-(\d{8})-([0-9a-f]{12})\.zip")
# What belongs to the program and has to be of the same version: it is always replaced
MOTOR = re.compile(r"Ikemen_GO\.exe|LICENSES\.txt|README\.md|lib/.+|external/(?!mods/).+|data/[^/]+\.(?:zss|const|cmd)"
                   r"|data/common\.air|data/system\.base\.def", re.I)
ESPECIALES = {"randomselect", "dummyslot", "skipslot"}
TECLAS_SLOT = {"next": "d", "previous": "w"}  # to go through a slot in v1.0.0; later versions use these by default
MODOS = {"arcade": [6, 1, 1], "team": [4, 1, 1], "timeattack": [6, 1, 1], "survival": [-1]}


# ---------------------------------------------------------------- language
# UI texts are written in Spanish and wrapped in tr(); EN maps each one to English. A text missing from EN is
# shown in Spanish.

IDIOMAS = {"es": "Español", "en": "English"}
ESPANOL_WIN = 0x0a  # Windows' number for Spanish; the other bits of a language id are the country
idioma = "es"


def idioma_sistema():
    """Return the language used until the user chooses one: 'es' if Windows is shown in Spanish, 'en' otherwise."""
    if sys.platform != "win32":
        return "en"
    return "es" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3ff == ESPANOL_WIN else "en"


def tr(s, *datos):
    """Return a UI text in the chosen language, filling in its {} placeholders.

    Texts are written in Spanish in the code; EN holds their English version.
    """
    if idioma == "en":
        s = EN.get(s, s)
    return s.format(*datos) if datos else s


EN = {
    "{} tiene contraseña.": "{} has a password.",
    "No se puede abrir {}: está dañado.": "Can't open {}: it's damaged.",
    "No se puede abrir {}: está dañado o no es un comprimido.": "Can't open {}: it's damaged or isn't an archive.",
    "{} tiene contraseña, y para abrirlo hace falta tener instalado 7-Zip.":
        "{} has a password, and 7-Zip must be installed to open it.",
    "Abrir": "Open",
    "Contraseña": "Password",
    "Esa contraseña no lo abre. Revisa las mayúsculas y los espacios. Si estás seguro de que es la buena, el archivo "
    "está dañado.":
        "That password doesn't open it. Check the capital letters and the spaces. If you are sure it's the right one, "
        "the file is damaged.",
    "Escríbela para abrirlo. Suele estar en la página de donde lo descargaste.":
        "Type it to open the file. It's usually on the page you downloaded it from.",
    "Mostrar la contraseña": "Show the password",
    "Marcados ({})": "Ticked ({})",
    "No hay ningún stage marcado: saldrá cualquiera.": "No stage is ticked: any of them can come up.",
    "El gestor guarda los últimos {} cambios, y ahora hay {} más. ¿Borrar las copias más antiguas?\n\nEsos "
    "cambios ya no se podrán deshacer, y lo que borraste del juego en ellos no se podrá recuperar.\n\nSi "
    "dices que no, se guardan todos. Puedes cambiarlo en la pestaña Copias de seguridad.":
        "The app keeps the last {} changes, and there are {} more now. Delete the oldest backups?\n\nThose "
        "changes can no longer be undone, and what you deleted from the game in them can't be recovered.\n\nIf "
        "you say no, all of them are kept. You can change it in the Backups tab.",
    "ya hay otro con ese nombre: desinstálalo antes": "there is another one with that name: uninstall it first",
    "usa {}: puede tocar otras cosas de tu ordenador": "it uses {}: it can reach other things in your computer",
    "usa {}: puede tocar otras cosas de tu ordenador.": "it uses {}: it can reach other things in your computer.",
    "Ese plugin ya no está.": "That plugin is no longer there.",
    "«{}» hace falta para {}, así que no lo quito.": "“{}” is needed by {}, so it stays.",
    "Desinstalar {}": "Uninstall {}",
    "Los plugins (o módulos) añaden cosas al juego: efectos, estadísticas, modos… El juego los carga solo al "
    "abrirse. Son programas, así que instala solo los que vengan de un sitio del que te fíes.":
        "Plugins (or modules) add things to the game: effects, statistics, modes… The game loads them by itself when "
        "it opens. They are programs, so only install those from a place you trust.",
    "Desinstalar…": "Uninstall…",
    "Desinstalar": "Uninstall",
    "Instrucciones del autor": "Author's instructions",
    "se carga con el juego": "loaded with the game",
    "el juego lo carga solo al abrirse.": "the game loads it by itself when it opens.",
    "apagado": "off",
    "apagado: el juego no carga los archivos que empiezan por un guion ({}).":
        "off: the game doesn't load files that start with a dash ({}).",
    "no se carga": "not loaded",
    "no trae ningún .lua, así que el juego no lo carga.": "it has no .lua, so the game doesn't load it.",
    "Elegidos": "Selected",
    "no tienes ninguno instalado.": "you have none installed.",
    "su código no usa {}. Mira si las instrucciones piden apuntarlo en save/config.ini.":
        "its code doesn't use {}. Check whether the instructions ask to write it in save/config.ini.",
    "no hay que tocarlo: lo que necesita lo añade su propio código.":
        "no need to touch it: its own code adds what it needs.",
    "Ajustes": "Settings",
    "los guarda en {}.": "it keeps them in {}.",
    "Instalar plugin": "Install plugin",
    "No hay ningún plugin dentro (un .lua para external/mods).":
        "There is no plugin inside (a .lua for external/mods).",
    "Cada uno se copia a external/mods. Nunca se pisa nada de lo que ya tienes.":
        "Each one is copied to external/mods. Nothing you already have is ever overwritten.",
    "Instalado. Abre el juego para verlo.": "Installed. Open the game to see it.",
    "¿Desinstalar {}?\n\nSe quita su carpeta, lo que haya guardado en save y lo que el juego haya apuntado de él en "
    "config.ini.":
        "Uninstall {}?\n\nIts folder is removed, along with what it has kept in save and what the game has written "
        "about it in config.ini.",
    "Última comprobación: {} dejará de funcionar en el juego.\n\n¿Seguro?":
        "Last check: {} will stop working in the game.\n\nAre you sure?",
    "Desinstalado: {}. Con «Deshacer último cambio» lo recuperas.":
        "Uninstalled: {}. “Undo last change” brings it back.",
    "se quedan, pero alguno puede no funcionar en otra versión.":
        "they stay, but some may not work in another version.",
    "Plugins": "Plugins",
    "Abrir Ikemen": "Open Ikemen",
    "No encuentro Ikemen_GO.exe en la carpeta del juego.": "Can't find Ikemen_GO.exe in the game folder.",
    "Windows no deja abrir el juego: {}": "Windows won't open the game: {}",
    "Hay cambios sin guardar, y el juego no los verá.\n\n¿Guardarlos antes de abrirlo?":
        "There are unsaved changes, and the game won't see them.\n\nSave them before opening it?",
    "El juego ya está abierto. Para ver los cambios, ciérralo y ábrelo de nuevo.\n\n¿Abrir otra ventana de todas "
    "formas?":
        "The game is already open. To see the changes, close it and open it again.\n\nOpen another window anyway?",
    "Abriendo el juego… Puede tardar unos segundos.": "Opening the game… It may take a few seconds.",
    "GitHub no admite más consultas por ahora. Prueba dentro de una hora.":
        "GitHub won't take more questions for now. Try again in an hour.",
    "GitHub ha respondido con un error ({}).": "GitHub answered with an error ({}).",
    "No se puede conectar con GitHub. Comprueba tu conexión a internet.":
        "Can't connect to GitHub. Check your internet connection.",
    "versión desconocida": "unknown version",
    "nightly del {}": "nightly of {}",
    "Esa versión ya no está guardada.": "That version is no longer on disk.",
    "No hay espacio en el disco: hacen falta {} libres.": "There is no room on the disk: {} must be free.",
    "La descarga no ha llegado bien, así que no la uso. Prueba otra vez.":
        "The download didn't arrive intact, so it won't be used. Try again.",
    "Se ha cortado la conexión con GitHub. Prueba otra vez.": "The connection to GitHub was lost. Try again.",
    "Ese archivo no dice qué versión de Ikemen GO es.": "That file doesn't say which version of Ikemen GO it is.",
    "Ese archivo no es una versión de Ikemen GO.": "That file is not a version of Ikemen GO.",
    "Cambiar Ikemen GO de {} a {}": "Change Ikemen GO from {} to {}",
    "El juego está abierto. Ciérralo y prueba otra vez.": "The game is open. Close it and try again.",
    "{} ha cambiado después por otro lado, así que no lo toco.": "{} has been changed elsewhere since, so it stays.",
    "No se puede cambiar {}: otro programa lo está usando. Cierra el juego y prueba otra vez.":
        "Can't change {}: another program is using it. Close the game and try again.",
    "{} de {}": "{} of {}",
    "Pon otra versión de Ikemen GO, más nueva o más antigua. Tus personajes, stages, música y ajustes se quedan como "
    "están, y siempre puedes volver a la que tenías.":
        "Use another version of Ikemen GO, newer or older. Your characters, stages, music and settings stay as they "
        "are, and you can always go back to the one you had.",
    "Usar esta versión…": "Use this version…",
    "Borrar la guardada…": "Delete the one on disk…",
    "Buscar versiones en GitHub": "Look for versions on GitHub",
    "Ver en GitHub": "See on GitHub",
    "Versión": "Version",
    "Tienes: {}": "You have: {}",
    "● la que tienes": "● the one you have",
    "guardada en tu disco ({})": "on your disk ({})",
    "se puede descargar ({})": "can be downloaded ({})",
    "de desarrollo": "development",
    "de desarrollo. Sale casi a diario con lo último, y puede traer fallos. GitHub solo conserva la más reciente.":
        "development. It comes out almost daily with the latest changes, and may have bugs. GitHub only keeps the "
        "newest one.",
    "candidata": "candidate",
    "candidata a ser la siguiente estable.": "candidate to be the next stable one.",
    "estable": "stable",
    "estable. La más probada.": "stable. The most tested one.",
    "es la que tienes puesta.": "it is the one you are using.",
    "trae {} cambios que la tuya no tiene": "it has {} changes that yours doesn't",
    "le faltan {} cambios de la tuya": "it lacks {} changes that yours has",
    "Respecto a la tuya": "Compared to yours",
    "Ojo": "Careful",
    "GitHub ya no la tiene. Si borras la guardada, no podrás recuperarla.":
        "GitHub no longer has it. If you delete the one on disk, you can't get it back.",
    "Nuevo": "New",
    "Arreglado": "Fixed",
    "este juego no dice qué versión es.": "this game doesn't say which version it is.",
    "Preguntando a GitHub qué versiones hay…": "Asking GitHub which versions there are…",
    "Lista de versiones actualizada.": "List of versions refreshed.",
    "Cambiar de versión": "Change version",
    "Se va a descargar {} ({}) del GitHub oficial de Ikemen GO.\n\nTodavía no se cambia nada: antes verás qué "
    "archivos son.\n\n¿Descargarlo?":
        "{} ({}) will be downloaded from the official GitHub of Ikemen GO.\n\nNothing changes yet: you will see "
        "which files first.\n\nDownload it?",
    "Descargando {}…": "Downloading {}…",
    "Mirando qué cambiaría en tu juego…": "Checking what would change in your game…",
    "Cambiando de versión…": "Changing version…",
    "Lo de esta lista no está como vino con tu versión, así que se queda como lo tienes. Marca lo que prefieras "
    "cambiar por lo de {}.":
        "What is listed here isn't as it came with your version, so it stays as you have it. Tick what you would "
        "rather change to that of {}.",
    "Todo lo demás lo tienes como vino con tu versión.": "Everything else is as it came with your version.",
    "Archivos": "Files",
    "Por qué es distinto": "Why it is different",
    "Cambiar a {}": "Change to {}",
    "Listo: ahora tienes {}. Abre el juego para probarla.": "Done: now you have {}. Open the game to try it.",
    "Barras de vida, efectos, sonidos y letras": "Lifebars, effects, sounds and fonts",
    "Stage {}": "Stage {}",
    "Personaje {}": "Character {}",
    "el resto viene de otra versión oficial": "the rest comes from another official version",
    "no se ha podido comprobar de dónde viene": "couldn't check where it comes from",
    "viene de otra versión oficial": "comes from another official version",
    "lo has cambiado tú: {}": "you have changed it: {}",
    "Programa": "Program",
    "se cambian {} archivos: el juego, sus librerías, sus scripts y sus reglas comunes.":
        "{} files change: the game, its libraries, its scripts and its common rules.",
    "Contenido de serie": "Built-in content",
    "se actualizan {} archivos que tienes como vinieron.": "{} files that you have as they came are updated.",
    "No se toca": "Stays the same",
    "tus personajes, stages, música, ajustes y los demás screenpacks.":
        "your characters, stages, music, settings and the other screenpacks.",
    "Slots": "Slots",
    "select.def se adapta, porque {} los escribe de otra forma. Los stages agrupados saldrán sueltos en el juego; el "
    "gestor guarda los grupos para cuando vuelvas.":
        "select.def is adapted, because {} writes them another way. Grouped stages will show up one by one in the "
        "game; the app keeps the groups for when you come back.",
    "select.def se adapta a cómo los escribe {}.": "select.def is adapted to the way {} writes them.",
    "habías cambiado {}, y tienen que ser de la misma versión que el juego. Los tuyos se guardan en la copia.":
        "you had changed {}, and they must be of the same version as the game. Yours are kept in the backup.",
    "no se puede saber qué archivos son los originales, así que todo lo que sea distinto se queda como está.":
        "there is no way to know which files are the original ones, so everything that is different stays as it is.",
    "Para volver": "To go back",
    "se guarda copia de todo: «Deshacer último cambio», o elegir aquí la versión que tenías.":
        "everything is backed up: “Undo last change”, or pick the version you had here.",
    "Borrar versión guardada": "Delete version on disk",
    "¿Borrar {} de tu disco ({})?": "Delete {} from your disk ({})?",
    "Última comprobación: GitHub no conserva las nightly antiguas, así que no podrás volver a esta "
    "versión.\n\n¿Seguro?":
        "Last check: GitHub doesn't keep old nightlies, so you won't be able to go back to this version.\n\nAre you "
        "sure?",
    "Podrás descargarla otra vez desde aquí.\n\n¿Seguro?":
        "You will be able to download it again from here.\n\nAre you sure?",
    "Versión del juego": "Game version",
    "{} ha cambiado desde que se instaló, así que no lo quito.": "{} has changed since it was installed, so it stays.",
    "{} ha cambiado desde que se deshizo, así que no lo toco.": "{} has changed since it was undone, so it stays.",
    "No hay ningún cambio que rehacer.": "There is no change to redo.",
    "No puedo mover {}: ya hay otra cosa en su sitio o falta el archivo.":
        "Can't move {}: something else is in its place or the file is missing.",
    "Los cambios que se pueden rehacer se borran todos a la vez.":
        "The changes that can be redone are all deleted together.",
    "Ese cambio ya se deshizo y después hiciste otros, así que no se puede rehacer.":
        "That change was undone and you made others later, so it can't be redone.",
    "No he cambiado nada, porque no se puede pasar de este cambio:\n\n{} · {}\n\n{}":
        "Nothing has changed, because there is no way past this change:\n\n{} · {}\n\n{}",
    "Todos": "All of them",
    "Los últimos {}": "The last {}",
    "Cada vez que guardas, instalas, importas o borras algo, el gestor guarda aquí lo que había antes. Elige un "
    "cambio para dejar el juego como estaba justo antes de hacerlo.":
        "Every time you save, install, import or delete something, what was there before is kept here. Pick a change "
        "to leave the game as it was just before making it.",
    "Cuántas copias guardar": "How many backups to keep",
    "Cambios:": "Changes:",
    "Espacio máximo:": "Space limit:",
    "Al pasarse, se borran solas las más antiguas.": "Beyond that, the oldest ones are deleted on their own.",
    "● Así está el juego ahora": "● This is how the game is now",
    "se puede rehacer": "can be redone",
    "Ahora hay {} y ocupan {}.": "Now there are {}, taking up {}.",
    "Rehacer hasta este cambio ({})…": "Redo up to this change ({})…",
    "Volver a antes de este cambio ({})…": "Go back to before this change ({})…",
    "Volver a antes de este cambio…": "Go back to before this change…",
    "… y {} más": "… and {} more",
    "Borrar esta y las anteriores": "Delete this and older ones",
    "¿Borrar {} copias ({})?\n\n{} de esos cambios ya no se podrán deshacer ni rehacer.":
        "Delete {} backups ({})?\n\n{} of those changes can't be undone or redone any more.",
    "¿Volver a hacer estos cambios ({})?\n\n{}": "Redo these changes ({})?\n\n{}",
    "¿Dejar el juego como estaba antes del {}?\n\nSe deshacen estos cambios ({}):\n{}\n\nNo se pierden: puedes "
    "rehacerlos desde aquí mientras no hagas otro cambio nuevo.":
        "Leave the game as it was before {}?\n\nThese changes will be undone ({}):\n{}\n\nThey aren't lost: you can "
        "redo them from here until you make another change.",
    "Rehechos {} cambios. Reinicia el juego para verlo.": "{} changes redone. Restart the game to see it.",
    "Deshechos {} cambios. Reinicia el juego para verlo.": "{} changes undone. Restart the game to see it.",
    "Ahora hay {} más que ese total. ¿Borrar las más antiguas?\n\nEsos cambios ya no se podrán deshacer, y lo que "
    "borraste del juego en ellos no se podrá recuperar.":
        "There are {} more than that total. Delete the oldest ones?\n\nThose changes can't be undone any more, and "
        "what you deleted from the game in them can't be recovered.",
    "Ahora ocupan {} más que ese límite. ¿Borrar las más antiguas hasta que quepan?\n\nLas de los últimos {} cambios "
    "no se borran por el espacio.":
        "They take up {} more than that limit. Delete the oldest ones until they fit?\n\nThose of the last {} "
        "changes are never deleted because of space.",
    "Como el screenpack": "Like the screenpack",
    "Huecos": "Gaps",
    "{} casillas vacías a propósito, para los retratos.": "{} cells empty on purpose, for the portraits.",
    "Tus personajes las saltan.": "Your characters skip them.",
    "Ahora tus personajes las ocupan: pulsa Colocar personajes… para arreglarlo.":
        "Your characters are in them now: click Place characters… to fix it.",
    "Al usarlo, tus personajes las saltarán.": "When you use it, your characters will skip them.",
    "Se saltan los huecos que el screenpack deja para los retratos.":
        "The gaps that the screenpack leaves for the portraits are skipped.",
    "{} stages": "{} stages",
    "Portada y menú": "Title and menu",
    "Presentación del combate": "Versus screen",
    "Victoria": "Victory",
    "Pantalla de continuar": "Continue screen",
    "Fin del juego": "Game over",
    "Resultados": "Results",
    "Récords": "High scores",
    "Repeticiones": "Replays",
    "falta el archivo": "the file is missing",
    "Música de {} en {}: {}": "Music of {} in {}: {}",
    "Screenpack {}": "Screenpack {}",
    "el screenpack {}": "the screenpack {}",
    "Poner o cambiar música…": "Set or change music…",
    "(textos; funciona sin ellos)": "(texts; it works without them)",
    "{} de {} pantallas tienen canción.": "{} of {} screens have a song.",
    "No suena en: {}.": "It doesn't play in: {}.",
    "Música de {}": "Music of {}",
    "Elige una pantalla y ponle una canción de tu carpeta sound. Se guarda al momento y se puede deshacer.":
        "Pick a screen and give it a song from your sound folder. It is saved at once and can be undone.",
    "suena": "plays",
    "Elegir canción…": "Choose song…",
    "Música guardada. Reinicia el juego para oírla.": "Music saved. Restart the game to hear it.",
    "{} está dañado o le falta una parte. Vuelve a descargarlo.": "{} is damaged or incomplete. Download it again.",
    "No hay casillas suficientes para agrupar a los personajes.":
        "There are not enough cells to group the characters.",
    "El screenpack se ha cambiado después por otro lado, así que no lo toco.":
        "The screenpack was changed elsewhere afterwards, so I leave it alone.",
    "Hay cambios sin guardar. Guárdalos o descártalos antes.":
        "There are unsaved changes. Save or discard them first.",
    "Esa opción ya no se puede usar con este screenpack.": "That option is no longer possible with this screenpack.",
    "Falta save/config.ini. Abre el juego una vez para que lo cree.":
        "save/config.ini is missing. Open the game once so that it creates it.",
    "Usar el screenpack {}": "Use the screenpack {}",
    "Recolocar los personajes en {}": "Place the characters again in {}",
    "incompleto, no se puede usar: falta {}": "incomplete, can't be used: {} missing",
    "no se copian {} programas o ajustes de otro juego": "{} programs or settings of another game are not copied",
    "lo estás usando": "you are using it",
    "lo necesita {}": "{} needs it",
    "(copia sin terminar)": "(unfinished backup)",
    "Una copia solo se puede borrar junto con todas las anteriores.":
        "A backup can only be deleted together with all the older ones.",
    "El screenpack es el aspecto del juego: menús, pantalla de selección y barras de vida. Tus personajes, "
    "stages y opciones son los mismos con todos.":
        "The screenpack is the look of the game: menus, select screen and life bars. Your characters, stages "
        "and options are the same with all of them.",
    "Usar este…": "Use this one…",
    "Selección de personaje": "Character select",
    "Portada": "Title screen",
    "Screenpack": "Screenpack",
    "Screenpacks": "Screenpacks",
    "Pantalla": "Screen",
    "Tus personajes": "Your characters",
    "no se puede usar": "can't be used",
    "caben todos": "they all fit",
    "no caben {} de {}": "{} of {} don't fit",
    "Colocar personajes…": "Place characters…",
    "Límite": "Limit",
    "Carpeta": "Folder",
    "es el que estás usando": "the one you are using",
    "instalado": "installed",
    "{} casillas. En cada una caben varios personajes si los juntas en un slot.":
        "{} cells. Each one holds several characters if you group them in a slot.",
    "A la vista": "In view",
    "{} casillas. Las otras {} quedan fuera de la pantalla y no cuentan.":
        "{} cells. The other {} fall off the screen and don't count.",
    "ocupan {} casillas: no caben {}.": "take up {} cells: {} don't fit.",
    "ocupan {} casillas y quedan {} libres.": "take up {} cells and {} are free.",
    "una lista en vez de una parrilla: cada fila es un grupo y se pasa de un personaje a otro con izquierda y "
    "derecha.":
        "a list instead of a grid: each row is a group and you go through its characters with left and right.",
    "Imprescindible": "Essential",
    "Faltan": "Missing",
    "Dibujando…": "Drawing…",
    "No se puede dibujar este fondo.": "This background can't be drawn.",
    "Como los tenías con este screenpack": "As you had them with this screenpack",
    "Recupera el orden y los slots de la última vez. Los personajes nuevos van al final.":
        "Brings back the order and slots of the last time. New characters go at the end.",
    "Como estaban antes de agruparlos": "As they were before grouping them",
    "Deshace los slots que se hicieron para que cupieran en otro screenpack.":
        "Takes apart the slots made so that they would fit in another screenpack.",
    "Juntarlos en slots para que quepan todos": "Group them in slots so that they all fit",
    "Cada casilla guarda varios personajes y en el juego se pasa de uno a otro. Primero se juntan los de la "
    "misma carpeta. El aspecto del screenpack no cambia.":
        "Each cell holds several characters and in the game you switch between them. Those in the same folder "
        "are joined first. The look of the screenpack does not change.",
    "Hacer más casillas, más pequeñas: {} × {}": "Make more, smaller cells: {} × {}",
    "La parrilla ocupa lo mismo y cada personaje tiene su casilla. Cambia el system.def del screenpack; luego "
    "puedes volver a la original.":
        "The grid takes up the same space and each character has its own cell. It changes the screenpack's "
        "system.def; you can go back to the original later.",
    "Volver a la parrilla original: {} × {}": "Back to the original grid: {} × {}",
    "Quita del system.def las casillas pequeñas que puso el gestor.":
        "Removes from system.def the small cells set by the manager.",
    "Dejarlos como están": "Leave them as they are",
    "{} personajes se quedan sin casilla a la vista. De rivales sí salen.":
        "{} characters are left without a visible cell. They still appear as opponents.",
    "Mismo orden y mismos slots que ahora.": "Same order and same slots as now.",
    "Con este screenpack caben todos. Para cambiarlos de sitio usa la ficha Personajes.":
        "They all fit in this screenpack. To move them, use the Characters tab.",
    "Colocar personajes": "Place characters",
    "Cambiar de screenpack": "Switch screenpack",
    "Tiene {} casillas y tus personajes ocupan {}.": "It has {} cells and your characters take up {}.",
    "Cierra el juego antes de cambiar. Se guarda copia de todo y se puede deshacer.":
        "Close the game before switching. Everything is backed up and can be undone.",
    "Listo: {}. Abre el juego para verlo.": "Done: {}. Open the game to see it.",
    "Instalar screenpack": "Install screenpack",
    "¿Quieres ver lo que se puede aprovechar? Puede que le falten archivos.":
        "Do you want to see what can be used? Files may be missing.",
    "No hay ningún screenpack dentro (un system.def con su .sff).":
        "There is no screenpack inside (a system.def with its .sff).",
    "Cada uno se copia a su propia carpeta dentro de data. Nunca se pisa nada de lo que ya tienes.":
        "Each one is copied to its own folder inside data. Nothing you already have is ever overwritten.",
    "Instalado. Para verlo en el juego, elígelo y pulsa «Usar este».":
        "Installed. To see it in the game, select it and press “Use this one”.",
    "No se puede borrar: {}.": "It can't be deleted: {}.",
    "es parte del juego": "it is part of the game",
    "Sin límite": "No limit",
    "Copias de seguridad": "Backups",
    "Fecha": "Date",
    "Cambio": "Change",
    "Estado": "State",
    "deshecho": "undone",
    "se puede deshacer": "can be undone",
    "Borrar esta y las anteriores ({}, {})": "Delete this and older ones ({}, {})",
    "Borrar las ya deshechas ({})": "Delete those already undone ({})",
    "Última comprobación: estas copias se borran para siempre. Lo que borraste del juego y esté en ellas "
    "tampoco se podrá recuperar.\n\n¿Seguro?":
        "Last check: these backups are deleted for good. What you deleted from the game and is in them can't "
        "be recovered either.\n\nAre you sure?",
    "Cerrar": "Close",
    "La canción del stage. Se guarda al elegirla en su archivo .def. Si eliges un grupo entero, o varios stages, se "
    "pone en todos.":
        "The stage's song. It is saved in its .def file when you pick it. If you select a whole group, or several "
        "stages, it is set in all of them.",
    "Música de {} stages: {}": "Music of {} stages: {}",
    "Stages con puntos de bucle ajustados a su canción anterior: {}.\n\n"
    "¿Borrarlos para que la nueva suene entera? (recomendado)":
        "Stages with loop points set for their previous song: {}.\n\n"
        "Clear them so the new one plays in full? (recommended)",
    "La del juego": "The game's own",
    "1 (muy fácil)": "1 (very easy)",
    "8 (muy difícil)": "8 (very hard)",
    "Las del juego": "The game's own",
    "Order de rival": "Opponent order",
    "En qué tanda de combates puede tocarte como rival: los de order 1 salen primero, luego los de 2…\n\n0 "
    "= no saldrá nunca de rival (tú sí puedes elegirlo).\n1 = lo normal.\n\nCuántos combates hay de cada "
    "order se decide en la pestaña Order.":
        "In which round of matches you can meet it: order 1 opponents come first, then those of 2…\n\n0 = "
        "it will never be an opponent (you can still pick it).\n1 = the usual.\n\nHow many matches each "
        "order has is set in the Order tab.",
    "Order en Supervivencia": "Order in Survival",
    "Lo mismo, pero solo para el modo Supervivencia, que no mira el otro order.\n\n0 = no saldrá nunca en "
    "Supervivencia.\n1 = lo normal.":
        "The same, but only for Survival mode, which ignores the other order.\n\n0 = it will never appear "
        "in Survival.\n1 = the usual.",
    "Dónde se pelea cuando es tu rival. Con varios, sale uno al azar.":
        "Where you fight when it is your opponent. With several, one is picked at random.",
    "La canción que suena cuando es tu rival, en lugar de la del stage.":
        "The song that plays when it is your opponent, instead of the stage's own.",
    "Nivel de IA": "AI level",
    "Lo difícil que es como rival, siempre igual. «La del juego» usa la dificultad que tengas puesta en "
    "las opciones del juego.":
        "How hard it is as an opponent, always the same. “The game's own” uses the difficulty set in the "
        "game's options.",
    "Rondas": "Rounds",
    "Cuántas rondas tienes que ganarle para vencerlo.": "How many rounds you have to win to beat it.",
    "Tiempo": "Time",
    "Segundos que dura cada ronda contra él. Vacío = el del juego.":
        "Seconds each round against it lasts. Empty = the game's own.",
    "Cómo se ve en la pantalla de selección de personajes.": "How it looks on the character select screen.",
    "Solo como rival, sin casilla": "Opponent only, without a cell",
    "No ocupa sitio en la pantalla de selección, pero puede tocarte como rival.":
        "It takes no space on the select screen, but it can be your opponent.",
    "Order del stage": "Stage order",
    "Los rivales que no tienen un stage propio pelean en uno que tenga su mismo order.\n\n0 = no se "
    "reparte a ninguno de los que salen (tú sí puedes elegirlo).\n1 = lo normal.":
        "Opponents without a stage of their own fight in one with their same order.\n\n0 = it is not dealt "
        "to any that appear (you can still pick it).\n1 = the usual.",
    "Música extra": "Extra music",
    "Una segunda canción, que se guarda en select.def y se suma a la del stage: el juego elige entre las "
    "dos. Lo normal es dejarla vacía.":
        "A second song, kept in select.def and added to the stage's own: the game picks between both. It "
        "is usually left empty.",
    "Otros": "Others",
    "Parámetros de select.def que no tienen campo propio, separados por comas. Por ejemplo: select=/s. "
    "Lo normal es no tocarlo.":
        "select.def parameters without a field of their own, separated by commas. For example: "
        "select=/s. It is usually left alone.",
    "Color en el menú": "Menu colour",
    "El color con el que sale en la pantalla de selección, que es también el que usa primero cuando es "
    "tu rival. Se guarda al elegirlo en su archivo .def (pal.defaults).":
        "The colour it has on the select screen, which is also the first one it uses as your opponent. "
        "It is saved as soon as you pick it, in its .def file (pal.defaults).",
    "Copiar a sus variantes…": "Copy to its variants…",
    "Frases de victoria": "Victory quotes",
    "Lo que dice al ganar. Están en los archivos del personaje, en [Quotes], y se guardan al aceptar.":
        "What it says when it wins. They are in the character's files, in [Quotes], and are saved when "
        "you accept.",
    "La del stage": "The stage's own",
    "Ninguna": "None",
    "el del juego": "the game's own",
    "segundos": "seconds",
    "no saldrá nunca": "never appears",
    "ahora no sale": "not appearing now",
    "no se reparte": "not dealt",
    "sin rivales": "no opponents",
    "Color {} · Elegir…": "Colour {} · Pick…",
    "Crear…": "Create…",
    "{} · Editar…": "{} · Edit…",
    "Color en el menú: {}": "Menu colour: {}",
    "Pulsa el color con el que quieres que salga. Si es tu rival y tú ya usas ese color, sale con otro.":
        "Click the colour you want it to have. If it is your opponent and you already use that colour, "
        "it gets another one.",
    "Su retrato grande tiene colores propios, así que ese dibujo no cambia.":
        "Its big portrait has colours of its own, so that picture does not change.",
    "Usar este color": "Use this colour",
    "Guardado en {}: color {}": "Saved in {}: colour {}",
    "Frases de victoria: {}": "Victory quotes: {}",
    "Al ganar dice una de estas frases.": "It says one of these quotes when it wins.",
    "El código de este personaje elige la frase por su número: cambia las que ya tiene, porque las que "
    "añadas pueden no salir nunca.":
        "This character's code picks the quote by its number: change the ones it has, because those you "
        "add may never show.",
    "Nº": "No.",
    "Frase": "Quote",
    "Frase:": "Quote:",
    "No se puede escribir punto y coma, porque el juego corta la frase ahí. Para cambiar de línea escribe \\n.":
        "Semicolons can't be typed, because the game cuts the quote there. To start a new line, type \\n.",
    "Ya tiene las 100 que admite el juego.": "It already has the 100 the game allows.",
    "Frases guardadas: {}": "Quotes saved: {}",
    "¿Salir sin guardar las frases?": "Leave without saving the quotes?",
    "Añadir frase": "Add quote",
    "Quitar frase": "Remove quote",
    "Guardar frases": "Save quotes",
    "la del stage": "the stage's own",
    "Copiar los stages": "Copy the stages",
    "Copiar la música": "Copy the music",
    "El primero de cada slot es el principal. Sus stages y su música pasan a los que marques; no se "
    "escribe hasta que guardes.":
        "The first of each slot is the main one. Its stages and its music go to those you tick; nothing "
        "is written until you save.",
    "Variante": "Variant",
    "Stage ahora": "Stage now",
    "Música ahora": "Music now",
    "Principal": "Main",
    "Su stage": "Its stage",
    "Su música": "Its music",
    "Copiar": "Copy",
    "Ver:": "Show:",
    "Sin asignar ({})": "Unassigned ({})",
    "Sin asignar: los que no tiene puestos ningún otro personaje del juego.":
        "Unassigned: those that no other character in the game has.",
    "Color de {}: {}": "Colour of {}: {}",
    "Frases de {}": "Quotes of {}",
    "Ese color ya no está entre los del personaje.": "That colour is no longer among the character's.",
    "No encuentro el archivo de las frases.": "The file with the quotes can't be found.",
    "La frase {} tiene un punto y coma o un salto de línea, y el juego la cortaría ahí.":
        "Quote {} has a semicolon or a line break, and the game would cut it there.",
    "Buscar repetidas…": "Find duplicates…",
    "Canciones repetidas": "Duplicate songs",
    "Buscando canciones repetidas…": "Looking for duplicate songs…",
    "No hay canciones repetidas.": "There are no duplicate songs.",
    "Son copias iguales. Marca las que sobran: lo que use una de ellas pasará a usar la que se queda.":
        "These are identical copies. Tick the extra ones: whatever uses them will switch to the one that stays.",
    "Grupo": "Group",
    "para quedarse": "suggested to keep",
    "De cada canción tiene que quedar al menos una copia. Desmarca una de:\n\n{}":
        "At least one copy of each song must stay. Untick one of:\n\n{}",
    "El juego no puede leer el nombre de la copia que se queda. Arréglalo antes o quédate con otra:\n\n{}":
        "The game can't read the name of the copy that stays. Fix it first or keep another one:\n\n{}",
    "en su lugar: {}": "replaced by: {}",
    "ya la tienes en {}": "you already have it in {}",
    "es igual que {}": "same as {}",
    "ya lo tienes en {}": "you already have it in {}",
    "Buscar:": "Search:",
    "Todos ({})": "All ({})",
    "Sin música ({})": "Without music ({})",
    "Con música ({})": "With music ({})",
    "Ningún stage coincide.": "No stage matches.",
    "Elegir canción": "Choose a song",
    "Usar esta canción": "Use this song",
    "Doble clic: escuchar. Intro: usar.": "Double click: listen. Enter: use.",
    "Guardado en {}: {}. Siguiente: {}": "Saved in {}: {}. Next: {}",
    "Borrar del disco…": "Delete from disk…",
    "Borrar canciones…": "Delete songs…",
    "Borrar del disco": "Delete from disk",
    "Borrar": "Delete",
    "Ocupa": "Size",
    "Se borrará": "Will be deleted",
    "Hay cambios sin guardar. Guárdalos o descártalos antes de borrar.":
        "There are unsaved changes. Save or discard them before deleting.",
    "No hay nada que se pueda borrar.\n\nSolo se borra lo que no está en el juego: desactívalo y guarda antes.":
        "There is nothing to delete.\n\nOnly what is not in the game can be deleted: disable it and save first.",
    "No hay ninguna canción.": "There are no songs.",
    "Solo sale lo desactivado o sin cargar. Para borrar algo que está en el juego, desactívalo y guarda antes.":
        "Only what is disabled or not loaded is shown. To delete something in the game, disable it and save first.",
    "Marca las canciones que quieras borrar. Lo que las use se quedará sin esa música.":
        "Tick the songs you want to delete. Whatever uses them will lose that music.",
    "¿Borrar esto del disco? ({})\n\n{}": "Delete this from disk? ({})\n\n{}",
    "Última comprobación: se van a borrar {} elementos de tus carpetas del juego.\n\n¿Seguro que quieres borrarlos?":
        "Final check: {} items will be deleted from your game folders.\n\nAre you sure you want to delete them?",
    "Última comprobación: se va a borrar «{}» de tus carpetas del juego.\n\n¿Seguro que quieres borrarlo?":
        "Final check: “{}” will be deleted from your game folders.\n\nAre you sure you want to delete it?",
    "Borrado: {}. Con «Deshacer último cambio» lo recuperas.":
        "Deleted: {}. “Undo last change” brings it back.",
    "Borrar {}": "Delete {}",
    "incluye también: {}": "also includes: {}",
    "la usa: {}": "used by: {}",
    "lo usa {}": "used by {}",
    "es el stage de {}": "it is the stage of {}",
    "comparte carpeta con {}, que está en el juego": "shares its folder with {}, which is in the game",
    "está suelto en chars: bórralo a mano": "loose in chars: delete it by hand",
    "no está en el disco: solo se quita de la lista": "not on disk: it is only removed from the list",
    "la configuración del juego": "the game's configuration",
    "tu screenpack": "your screenpack",
    "un stage comprimido": "a zipped stage",
    "«{}» ya no se puede borrar: {}.": "“{}” can no longer be deleted: {}.",
    "ha cambiado": "it has changed",
    "No se puede borrar {}: otro programa lo está usando. Cierra el juego y prueba otra vez.":
        "Can't delete {}: another program is using it. Close the game and try again.",
    "No puedo devolver {}: ya hay otra cosa en su sitio o falta la copia.":
        "Can't restore {}: something else is in its place or the backup is missing.",
    "¿Dónde las guardo?": "Where should they go?",
    "En sound": "In sound",
    "En la subcarpeta:": "In the subfolder:",
    "Elige una o escribe un nombre nuevo para crearla.": "Pick one, or type a new name to create it.",
    "«{}» tiene {} escrito dos veces en select.def. Corrígelo a mano.":
        "“{}” has {} written twice in select.def. Fix it by hand.",
    "Arrastra un personaje a otra fila para cambiarle el order, o pulsa + para añadir. Ctrl: elegir varios.":
        "Drag a character to another row to change its order, or click + to add. Ctrl: pick several.",
    "Arcade, equipos y contrarreloj": "Arcade, team and time attack",
    "Quitar: que no salga nunca": "Remove: never appears",
    "Mover": "Move",
    "Mover a order:": "Move to order:",
    "No salen nunca de rival: {} de {}": "Never appear as opponents: {} of {}",
    "No salen nunca (order 0)": "Never appear (order 0)",
    "Order {}": "Order {}",
    "Nunca te tocan de rival. Tú sí puedes elegirlos.": "You never face them. You can still pick them.",
    "Tampoco salen: ningún modo llega a pedir combates de este order.":
        "These don't appear either: no mode gets to ask for matches from this order.",
    "sin límite": "no limit",
    "Libre: ponle combates arriba para usarlo.": "Free: give it matches above to use it.",
    "Escribe un número de 0 a 99.": "Type a number from 0 to 99.",
    "Marca los personajes que quieras pasar a este grupo.": "Tick the characters you want to move to this group.",
    "Ahora está en": "Now in",
    "Añadir": "Add",
    "Añadir personajes a este grupo": "Add characters to this group",
    "Soltar: no saldrá nunca de rival": "Drop: it will never be an opponent",
    "Soltar para pasarlo a order {}": "Drop to move it to order {}",
    "Quién está en cada order": "Who is in each order",
    "Ordenar:": "Sort:",
    "Por nombre": "By name",
    "Como en Stages": "As in Stages",
    "El juego no puede leer comas, puntos y coma ni almohadillas en el nombre de una canción:\n\n{}\n\n"
    "¿Cambiar el nombre del archivo a este?\n\n{}":
        "The game can't read commas, semicolons or hashes in a song's name:\n\n{}\n\nRename the file to this?\n\n{}",
    "Arreglar el nombre": "Fix the name",
    "Arreglar nombre…": "Fix name…",
    "Nombre arreglado: el juego ya puede leerla.": "Name fixed: the game can read it now.",
    "El juego no puede leer ese nombre. Pulsa «Arreglar nombre…».": "The game can't read that name. Click “Fix name…”.",
    "Cambiar el nombre de {} a {}": "Rename {} to {}",
    "select.def usa esta canción y tiene cambios sin guardar. Guárdalos o descártalos antes.":
        "select.def uses this song and has unsaved changes. Save or discard them first.",
    "No puedo devolver su nombre a {}: la canción ya no está donde la dejé.":
        "Can't give {} its name back: the song is no longer where it was left.",
    "Volumen": "Volume",
    "Escuchar": "Listen",
    "▶ Escuchar": "▶ Listen",
    "■ Parar": "■ Stop",
    "Windows no sabe tocar «{}» aquí dentro. ¿Abrirla con tu programa de música?":
        "Windows can't play “{}” in here. Open it with your music program?",
    "sin imagen": "no image",
    "{} no es un archivo comprimido, es una página web. Vuelve a descargarlo.":
        "{} isn't a compressed file, it's a web page. Download it again.",
    "No se puede abrir {}: está dañado o tiene contraseña.": "Can't open {}: it's damaged or has a password.",
    "Para abrir {} hace falta tener instalado 7-Zip.": "7-Zip must be installed to open {}.",
    "Con 7-Zip instalado se abren más formatos.": "With 7-Zip installed, more formats can be opened.",
    "ya lo tienes": "you already have it",
    "ya hay otro con ese nombre: se instala aparte": "the name is already taken: it's installed separately",
    "ya tienes otro archivo distinto en {}": "you already have a different file at {}",
    "Abriendo los archivos…": "Opening the files…",
    "Instalando…": "Installing…",
    "Instalar {}": "Install {}",
    "Instalar": "Install",
    "Instalar desde archivo": "Install from file",
    "Instalar desde archivo…": "Install from file…",
    "Elige los archivos comprimidos": "Choose the compressed files",
    "Comprimidos": "Compressed files",
    "No hay ningún personaje ni stage dentro.": "There are no characters or stages inside.",
    "Personaje": "Character",
    "Tipo": "Type",
    "Nota": "Note",
    "Se copiará a": "Will be copied to",
    "Se copia a las carpetas del juego lo que marques. Nunca se pisa nada de lo que ya tienes.":
        "What you tick is copied to the game folders. Nothing you already have is ever overwritten.",
    "Instalado. Falta añadirlo al juego: está marcado en la lista de abajo.":
        "Installed. It still has to be added to the game: it's ticked in the list below.",
    "Elige canciones o archivos comprimidos": "Choose songs or compressed files",
    "Canciones y comprimidos": "Songs and compressed files",
    "Canciones": "Songs",
    "Importar canciones": "Import songs",
    "Importar canciones…": "Import songs…",
    "Importar": "Import",
    "No hay ninguna canción dentro.": "There are no songs inside.",
    "Marca las que quieras y elige dónde guardarlas.": "Tick the ones you want and choose where to save them.",
    "Escribe el nombre de la subcarpeta.": "Type the subfolder name.",
    "Ya tenías todas esas canciones ahí.": "You already had all those songs there.",
    "Importar {} canciones a {}": "Import {} songs to {}",
    "ya la tienes ahí": "you already have it there",
    "Canciones importadas: {}.": "Songs imported: {}.",
    "Desactivados:": "Disabled:",
    "Casilla {}: ": "Cell {}: ",
    "Imágenes": "Images",
    "select.def no tiene la sección [{}].": "select.def has no [{}] section.",
    "Ese elemento ya no está en la lista.": "That item is no longer in the list.",
    "randomselect no puede ir dentro de un slot.": "randomselect can't go inside a slot.",
    "Elige dos o más (con Ctrl o Mayús) para juntarlos en un slot.":
        "Select two or more (with Ctrl or Shift) to group them in a slot.",
    "Elige un slot, o algo que esté dentro de uno, para separarlo.":
        "Select a slot, or something inside one, to ungroup it.",
    "Sin límite, con 1 rival": "No limit, with 1 opponent",
    "Sin límite, con {} rivales": "No limit, with {} opponents",
    "order {}: pides {} y solo hay {}": "order {}: you ask for {} and there are only {}",
    "order {}: pides {} y no hay nadie": "order {}: you ask for {} and there is nobody",
    "1 combate": "1 fight",
    "{} combates": "{} fights",
    " (equipos de 2)": " (teams of 2)",
    "No encuentro {}\n\nEl gestor tiene que estar en la carpeta de Ikemen GO.":
        "Can't find {}\n\nThe manager must be in the Ikemen GO folder.",
    "No se puede generar la vista previa de {}.": "Can't generate the preview of {}.",
    "El archivo {} tiene un formato raro y no lo he tocado.":
        "The file {} has an unusual format and was left untouched.",
    "Vistas previas de {} stages: {}": "Previews of {} stages: {}",
    "no existe en el disco": "not found on disk",
    "falta {}": "missing {}",
    "ya sale por un personaje": "already used by a character",
    "«{}» tiene una coma, un punto y coma o acaba en llave, y el juego no puede leerlo. "
    "Cambia el nombre y pulsa Actualizar.":
        "“{}” has a comma, a semicolon or ends in a brace, and the game can't read it. Rename it and press Refresh.",
    "A «{}» le falta {}. Si se añade así, el juego no arranca.":
        "“{}” is missing {}. If added like this, the game won't start.",
    "El juego no admite comas ni puntos y coma en el nombre de la canción.":
        "The game doesn't allow commas or semicolons in the song name.",
    "Esa canción no existe: elígela de la lista. No se aplica hasta corregirlo.":
        "That song doesn't exist: pick it from the list. It won't be applied until fixed.",
    "no existe": "missing",
    "no es audio de verdad; vuelve a descargarla": "it isn't real audio; download it again",
    "no se puede leer": "it can't be read",
    "los MIDI necesitan un SoundFont y no lo tienes": "MIDI files need a SoundFont and you don't have one",
    "«{}» no sonará: {}.": "“{}” won't play: {}.",
    "La música del stage no sonará: {}.": "The stage music won't play: {}.",
    "No suenan ({})": "Won't play ({})",
    "«{}» tiene una coma, un punto y coma o una almohadilla, y el juego no puede leerlo. "
    "Cambia el nombre del archivo y pulsa Actualizar.":
        "“{}” has a comma, a semicolon or a hash sign, and the game can't read it. "
        "Rename the file and press Refresh.",
    "Música de {}: {}": "Music of {}: {}",
    "ninguna": "none",
    "select.def ha cambiado por otro lado desde que se abrió aquí, así que no lo sobrescribo.\n\n"
    "Pulsa Descartar para cargar la versión del disco.":
        "select.def was changed elsewhere since it was opened here, so it won't be overwritten.\n\n"
        "Press Discard to load the version on disk.",
    "Cambios en select.def del {} a las {}": "Changes to select.def on {} at {}",
    "No hay ningún cambio que deshacer.": "There is nothing to undo.",
    "{} se ha modificado después por otro lado, así que no lo toco para no perder esos cambios.\n\n"
    "La copia original está en:\n{}":
        "{} was modified elsewhere afterwards, so it is left untouched to keep those changes.\n\n"
        "The original copy is in:\n{}",
    "Visible": "Visible",
    "Invisible, pero se puede elegir": "Invisible, but can be selected",
    "Oculto hasta desbloquearlo": "Hidden until unlocked",
    "Interrogación hasta desbloquearlo": "Question mark until unlocked",
    "Stage cuando es tu rival": "Stage when it's your opponent",
    "Arcade": "Arcade",
    "Arcade por equipos": "Team Arcade",
    "Contrarreloj": "Time Attack",
    "Supervivencia": "Survival",
    "Gestor Ikemen GO": "Ikemen GO Manager",
    "No se ha podido hacer": "It couldn't be done",
    "Desmarcar todos": "Untick all",
    "Marcar todos": "Tick all",
    "Nombre": "Name",
    "Autor": "Author",
    "Se añadirá como": "Will be added as",
    "No se puede: falta {}": "Not possible: missing {}",
    "Sin cargar en el juego ({}):": "Not loaded in the game ({}):",
    " y {} más": " and {} more",
    "Al azar": "Random",
    "(varios)": "(several)",
    "(sin música)": "(no music)",
    "Hay un valor que el juego no puede leer; no se aplica hasta corregirlo.":
        "There is a value the game can't read; it won't be applied until fixed.",
    "No existe en el disco": "Not found on disk",
    "Sin imagen": "No image",
    "Pulsa para marcar uno o varios. Con varios sale uno al azar; sin ninguno, cualquiera.":
        "Click to tick one or more. With several, one is picked at random; with none, any stage.",
    "{} marcados": "{} ticked",
    "1 marcado": "1 ticked",
    "Ninguno: saldrá cualquiera": "None: any stage can come up",
    "Aceptar": "OK",
    "Cancelar": "Cancel",
    "Sin casilla (desactivados o solo rivales):": "Without a cell (disabled or opponent only):",
    "Arrastra al centro de otro para juntarlos en un slot, o a un borde para ponerlo antes o después. "
    "Ctrl o Mayús: varios.":
        "Drag to the centre of another to group them in a slot, or to an edge to place it before or after. "
        "Ctrl or Shift: several.",
    "No caben en la parrilla de tu screenpack y no saldrán:":
        "They don't fit in your screenpack's grid and won't show:",
    "En este slot ({}):": "In this slot ({}):",
    "Elige una casilla con número para ver su slot.": "Select a cell with a number to see its slot.",
    "el slot de ": "the slot of ",
    "En el juego, fila {}, columna {}: ": "In the game, row {}, column {}: ",
    ". Ojo: {}": ". Warning: {}",
    "Suéltalo sobre una casilla.": "Drop it on a cell.",
    "Soltar para juntar en un slot con ": "Drop to group in a slot with ",
    "Soltar antes de ": "Drop before ",
    "Soltar después de ": "Drop after ",
    "Soltar dentro de ": "Drop inside ",
    "↑ Subir": "↑ Up",
    "↓ Bajar": "↓ Down",
    "Agrupar en slot": "Group in slot",
    "Separar": "Ungroup",
    "Desactivar": "Disable",
    "Activar": "Enable",
    "Generar vistas previas…": "Generate previews…",
    "También puedes arrastrar.": "You can also drag.",
    "Casilla": "Cell",
    "Order": "Order",
    "Stage": "Stage",
    "Otros ajustes": "Other settings",
    "Archivo": "File",
    "En el juego": "In the game",
    "Parrilla": "Grid",
    "Lista": "List",
    "Slot ({})": "Slot ({})",
    "Al azar (randomselect)": "Random (randomselect)",
    "al azar": "random",
    "\nOjo: {}": "\nWarning: {}",
    "{} elegidos": "{} selected",
    "Lo que cambies se aplica a todos. Un campo vacío puede tener valores distintos.":
        "Changes apply to all of them. An empty field may hold different values.",
    "Este elemento no tiene ajustes.": "This item has no settings.",
    "Elige algo de la lista para configurarlo. Con Ctrl o Mayús eliges varios.":
        "Select something to configure it. Use Ctrl or Shift to select several.",
    "Vistas previas": "Previews",
    "Todos los stages ya tienen su vista previa.": "All stages already have a preview.",
    "Generar vistas previas": "Generate previews",
    "Estos stages no tienen imagen. Pulsa una para marcarla o desmarcarla.":
        "These stages have no image. Click one to tick or untick it.",
    "Añadir {} al juego": "Add {} to the game",
    "Generando {} de {}…": "Generating {} of {}…",
    "No se puede generar: su fondo no se compone de capas 2D.":
        "Can't be generated: its background isn't made of 2D layers.",
    "¿Añadir la vista previa al .sff de {} stage(s)?\n\nSe guarda una copia y puedes deshacerlo.":
        "Add the preview to the .sff of {} stage(s)?\n\nA copy is saved and you can undo it.",
    "Vistas previas añadidas: {}. Reinicia el juego para verlas.": "Previews added: {}. Restart the game to see them.",
    "Añadir al juego": "Add to the game",
    "\n  … y {} más": "\n  … and {} more",
    "Confirmar personajes": "Confirm characters",
    "¿Seguro que quieres añadir al juego {} personaje(s)?\n\n{}":
        "Are you sure you want to add {} character(s) to the game?\n\n{}",
    "Personajes": "Characters",
    "Añadir marcados…": "Add ticked…",
    "Todos los personajes de la carpeta chars ya están en la lista.":
        "Every character in the chars folder is already in the list.",
    "Stages": "Stages",
    "Añadir marcados": "Add ticked",
    "Todos los stages de la carpeta stages ya están en la lista.":
        "Every stage in the stages folder is already in the list.",
    "Música": "Music",
    "1. Elige el stage": "1. Pick the stage",
    "Música actual": "Current music",
    "La usa": "Used by",
    "Canción": "Song",
    "Puntos de bucle": "Loop points",
    "Este stage tiene puntos de bucle ajustados a su canción anterior.\n\n"
    "¿Borrarlos para que la nueva suene entera? (recomendado)":
        "This stage has loop points set for its previous song.\n\n"
        "Remove them so the new one plays in full? (recommended)",
    "Guardado en {}: {}": "Saved in {}: {}",
    "sin música": "no music",
    "Poner esta canción": "Use this song",
    "Dejar sin música": "Remove music",
    "Abrir carpeta sound": "Open sound folder",
    "Sin usar ({})": "Unused ({})",
    "Ya usadas ({})": "Already used ({})",
    "2. Elige la canción": "2. Pick the song",
    "La carpeta sound está vacía: mete ahí tus canciones y pulsa Actualizar":
        "The sound folder is empty: put your songs there and press Refresh",
    "Opciones": "Options",
    "Cuántos combates juegas contra personajes de cada order. −1 es sin límite y 0 es ninguno.":
        "How many fights you play against characters of each order. −1 means no limit and 0 means none.",
    "Abajo ves quién está en cada order y puedes cambiarlo. También desde la ficha Personajes.":
        "Below you can see who is in each order and change it. Also from the Characters tab.",
    "Personajes que hay": "Characters available",
    "Personajes en Supervivencia": "Characters in Survival",
    ".  En {}.": ".  In {}.",
    "Hay cambios sin guardar en select.def.": "There are unsaved changes in select.def.",
    "No se ha guardado": "Not saved",
    "Hay algún valor que el juego no puede leer. Corrígelo en la ficha y vuelve a guardar.":
        "There is a value the game can't read. Fix it in its tab and save again.",
    "Guardado. Reinicia el juego para ver los cambios.": "Saved. Restart the game to see the changes.",
    "Descartar": "Discard",
    "¿Descartar todos los cambios sin guardar de select.def?": "Discard all unsaved changes to select.def?",
    "Cambios descartados.": "Changes discarded.",
    "Deshacer": "Undo",
    "¿Deshacer este cambio?\n\n{}": "Undo this change?\n\n{}",
    "Deshecho: {}": "Undone: {}",
    "Cambios sin guardar": "Unsaved changes",
    "¿Guardar los cambios antes de salir?": "Save the changes before closing?",
    "Guardar": "Save",
    "Deshacer último cambio": "Undo last change",
    "Actualizar": "Refresh",
    "Lista actualizada.": "List refreshed.",
}


# ---------------------------------------------------------------- reading .def files
# Small read-only helpers shared by everything else. They never write: to change a file, edit its bytes line by
# line.

def texto(datos):
    """Decode bytes for display or comparison only; files are always edited as bytes."""
    if datos.startswith(b"\xef\xbb\xbf"):
        datos = datos[3:]
    try:
        return datos.decode("utf-8")
    except UnicodeDecodeError:
        return datos.decode("cp1252", "replace")


def mostrar(s):
    """Turn text that was read with surrogateescape into something Tk can draw."""
    return texto(s.encode("utf-8", "surrogateescape"))


def sin_comentario(linea):
    """Return a .def line without its ';' comment and surrounding spaces."""
    return linea.split(";", 1)[0].strip()


def nombre_seccion(linea):
    """Return the lowercase name of a '[Section]' line, or None for any other line."""
    m = re.match(r"\s*\[\s*([^\]]*?)\s*\]", linea)
    return m.group(1).lower() if m else None


def leer_def(datos):
    """Parse a .def file into {section: {key: value}}.

    The first occurrence of a section key wins, as in the engine.
    """
    secciones, actual = {}, None
    for linea in texto(datos).splitlines():
        sec = nombre_seccion(linea)
        if sec is not None:
            actual = secciones.setdefault(sec, {})
            continue
        linea = sin_comentario(linea)
        if actual is not None and "=" in linea:
            clave, valor = linea.split("=", 1)
            actual.setdefault(clave.strip().lower(), valor.strip())
    return secciones


def es_personaje(d):
    """Tell whether a parsed .def describes a character."""
    f = d.get("files", {})
    return bool(f.get("sprite")) and any(f.get(k) for k in ("cmd", "cns", "anim"))


def es_stage(d):
    """Tell whether a parsed .def describes a stage."""
    return "stageinfo" in d or "bgdef" in d


def info(d, clave):
    """Return a value of the [Info] section without quotes, or '' if it is missing."""
    return d.get("info", {}).get(clave, "").strip('"').strip()


def titulo(d, alternativa):
    """Return the display name of a parsed .def, or the given alternative if it has none."""
    return info(d, "displayname") or info(d, "name") or alternativa


def norm(ruta):
    """Normalise a path for comparison: forward slashes, no outer slashes, lowercase."""
    return re.sub(r"/+", "/", ruta.replace("\\", "/")).strip("/ ").lower()


def plano(s):
    """Return a text in the form used for searching: no case, accents or apostrophes."""
    s = unicodedata.normalize("NFKD", s.casefold())
    return "".join(c for c in s if not unicodedata.combining(c) and c not in "'’`´")


def coincide(busca, *textos):
    """Tell whether every word searched for appears in any of the texts."""
    todo = plano(" ".join(textos))
    return all(p in todo for p in plano(busca).split())


def entero(s):
    """Return the text as an int, or None if it is not a whole number."""
    return int(s) if s is not None and re.fullmatch(r"\s*-?\d+\s*", s) else None


class ErrorGestor(Exception):
    """An expected problem whose message is meant to be shown to the user."""


# ---------------------------------------------------------------- select.def
# The file is turned into nodes. Whatever is not touched comes out identical, byte for byte. Texto, Entrada,
# Slot and Opcion are the nodes; SelectDef holds them and has every edit operation. Nothing here touches the
# disk: Gestor.guardar_select() writes the result.

def clave(parte):
    """Return the key of a 'key=value' parameter, or None if it has no '='."""
    return parte.split("=", 1)[0].strip() if "=" in parte else None


def trocear(cuerpo):
    """Split an entry by commas the way the game does.

    'unlock' runs to the end of the line, and 'select' accepts commas in its value.
    """
    m = re.search(r",\s*unlock\s*=", cuerpo)
    partes = []
    for p in (cuerpo[:m.start()] if m else cuerpo).split(","):
        if (partes and clave(partes[-1]) == "select" and p.strip() and "=" not in p
                and not p.strip().lower().endswith(".def")):
            partes[-1] += "," + p
        else:
            partes.append(p)
    return partes + ([cuerpo[m.start() + 1:]] if m else [])


class Texto:
    """A comment or blank line, which always stays where it is."""

    def __init__(self, linea, eol):
        """Keep the raw line and its line ending."""
        self.linea, self.eol = linea, eol

    def lineas(self):
        """Return the (text, line ending) pairs to write."""
        return [(self.linea, self.eol)]


class Entrada:
    """A character or stage with its parameters (or randomselect and the like)."""

    def __init__(self, cuerpo, sangria="", cola="", eol="", activa=True, nueva=False):
        """Split the entry into parts, remembering its indentation, trailing comment and state.

        'activa' is False when it is commented out; 'nueva' means added but not saved yet.
        """
        self.partes, self.sangria, self.cola, self.eol = trocear(cuerpo), sangria, cola, eol
        self.activa, self.nueva = activa, nueva

    def lineas(self):
        """Return the (text, line ending) pairs to write, with the mark if it is disabled."""
        return [(self.sangria + ("" if self.activa else MARCA) + ",".join(self.partes) + self.cola, self.eol)]

    @property
    def decl(self):
        """The path or keyword that declares the entry, without parameters."""
        return self.partes[0].strip()

    @property
    def especial(self):
        """Whether it is a keyword such as randomselect instead of a real character or stage."""
        return self.decl.lower() in ESPECIALES

    def _indices(self, k):
        """Return the positions of every parameter with the given key."""
        return [i for i, p in enumerate(self.partes) if i and clave(p) == k]

    def repetido(self, k):
        """Tell whether a parameter is written more than once."""
        return len(self._indices(k)) > 1

    def leer(self, k):
        """Return the value of a parameter, or None if it is missing or repeated."""
        i = self._indices(k)
        return self.partes[i[0]].split("=", 1)[1].strip() if len(i) == 1 else None

    def _insertar(self, nuevas, pos=None):
        """Insert parameters at a position; by default at the end, but before 'unlock'."""
        while len(self.partes) > 1 and not self.partes[-1].strip():  # stray trailing comma
            self.partes.pop()
        if pos is None:
            pos = len(self.partes) - (clave(self.partes[-1]) == "unlock" and len(self.partes) > 1)
        self.partes[pos:pos] = [" " + n.strip() for n in nuevas]

    def poner(self, k, valor):
        """Change, add or (with an empty value) remove one parameter, leaving the rest alone."""
        i = self._indices(k)
        if i and valor:
            izq, der = self.partes[i[0]].split("=", 1)
            antes = re.match(r"\s*", der).group() if der.strip() else ""
            self.partes[i[0]] = izq + "=" + antes + valor
        elif i:
            del self.partes[i[0]]
        elif valor:
            self._insertar([f"{k}={valor}"])

    def _es_stage(self, i):
        """Tell whether the part at a position is a stage path."""
        p = self.partes[i].strip().lower()
        return i > 0 and "=" not in p and p.endswith(".def")

    def stages(self):
        """Return the stages where this character is fought."""
        return [self.partes[i].strip() for i in range(len(self.partes)) if self._es_stage(i)]

    def poner_stages(self, rutas):
        """Replace the stages of a character; with none, the game picks one at random."""
        if [norm(r) for r in rutas] == [norm(r) for r in self.stages()]:
            return
        self.partes = [p for i, p in enumerate(self.partes)
                       if not self._es_stage(i) and not (i and p.strip().lower() == "random")]
        self._insertar(rutas or ["random"], 1)

    def _es_otro(self, i, conocidos):
        """Tell whether a part has no field of its own in the form."""
        p = self.partes[i].strip()
        if not i or not p or p.lower() == "random" or self._es_stage(i):
            return False
        k = clave(p)
        return k not in conocidos or self.repetido(k)

    def otros(self, conocidos):
        """Return the parameters without a field of their own, as comma-separated text."""
        return ", ".join(p.strip() for i, p in enumerate(self.partes) if self._es_otro(i, conocidos))

    def poner_otros(self, s, conocidos):
        """Replace the parameters without a field of their own with the given text."""
        if s.strip() == self.otros(conocidos):
            return
        self.partes = [p for i, p in enumerate(self.partes) if not self._es_otro(i, conocidos)]
        self._insertar([p for p in trocear("x," + s)[1:] if p.strip()])

    def orders(self):
        """Return {mode: order} as the game deals it out; Survival does not use 'order'."""
        res = {"default": 1, "survival": 1}
        for p in self.partes[1:]:
            k = clave(p) or ""
            n = entero(p.split("=", 1)[1]) if k.startswith("order") else None
            if n is not None:
                res[k[5:] or "default"] = n
        return res


class Slot:
    """Several entries that share a single cell."""

    def __init__(self, sangria="", cola="", eol=""):
        """Create an empty slot with the layout of its opening line."""
        self.sangria, self.cola, self.eol = sangria, cola, eol
        self.hijos, self.cierre = [], (sangria, "", eol)
        self.original = self.firma = None
        self.viejo = self.stages = False  # set by SelectDef before writing it

    def entradas(self):
        """Return the entries of the slot, without its comments."""
        return [h for h in self.hijos if isinstance(h, Entrada)]

    @property
    def activa(self):
        """Whether at least one of its entries is enabled."""
        return any(e.activa for e in self.entradas())

    def _firma(self):
        """Return the current lines of its children, used to detect changes."""
        return [l for h in self.hijos for l in h.lineas()]

    def sellar(self, lineas):
        """Remember the original lines so an untouched slot is written back unchanged."""
        self.original, self.firma = lineas, self._firma()

    def lineas(self):
        """Return the lines to write: the original ones unless something has changed."""
        if self.original and self._firma() == self.firma:
            return self.original
        marca = MARCA if not self.activa else GRUPO if self.viejo and self.stages else ""
        igual = "= " if self.viejo and not self.stages else ""
        if igual:  # without these keys only the first character could be chosen
            for e in self.entradas():
                for k, tecla in TECLAS_SLOT.items():
                    if not e.leer(k):
                        e.poner(k, tecla)
        sangria, cola, eol = self.cierre
        return ([(f"{self.sangria}{marca}slot {igual}{{{self.cola}", self.eol)] + self._firma()
                + [(f"{sangria}{marca}}}{cola}", eol)])


class Opcion:
    """A '<mode>.maxmatches = ...' line of [Options]."""

    def __init__(self, linea, eol, m=None, modo=None):
        """Read the line from its regex match, or create a mode with the game's default values."""
        self.linea, self.eol, self.nueva = linea, eol, m is None
        if m:
            self.antes, self.modo, self.igual, self.despues = m[1], m[2], m[3], m[5]
            self.valores = [entero(v) or 0 for v in m[4].split(",")]
        else:
            self.antes, self.modo, self.igual, self.despues = "", modo, ".maxmatches = ", ""
            self.valores = (MODOS[modo] + [0] * 10)[:10]
        self.de_serie = list(self.valores)

    def lineas(self):
        """Return the lines to write; a default that was never in the file is left out."""
        if self.valores == self.de_serie:
            return [] if self.nueva else [(self.linea, self.eol)]
        return [(self.antes + self.modo + self.igual + ",".join(map(str, self.valores)) + self.despues, self.eol)]


def partir(linea):
    """Split a line into (indentation, enabled, body, tail).

    The tail holds the trailing spaces and comment. The lines of a slot hidden with GRUPO are read as such.
    """
    oculta = re.match(rf"(\s*){GRUPO.strip()}\s*((?:slot\s*\{{|\}}).*)$", linea, re.I | re.S)
    linea = oculta[1] + oculta[2] if oculta else linea
    m = re.match(r"(\s*);\s*desactivado:\s?(.*)$", linea, re.I | re.S)
    sangria, resto = m.groups() if m else re.match(r"(\s*)(.*)$", linea, re.S).groups()
    cuerpo = resto.split(";", 1)[0].rstrip()
    return sangria, not m, cuerpo, resto[len(cuerpo):]


def leer_nodos(lineas):
    """Turn the lines of a section into Texto, Entrada and Slot nodes.

    An unclosed slot is accepted, and the loose lines after it are kept out of it.
    """
    nodos, slot, crudas = [], None, []
    for linea, eol in lineas:
        sangria, activa, cuerpo, cola = partir(linea)
        m = None if slot else re.match(r"slot\s*(?:=\s*)?\{\s*(.*)$", cuerpo, re.I | re.S)
        if m:
            cuerpo = m.group(1)
            slot, crudas = Slot(sangria, "" if cuerpo else cola, eol), [(linea, eol)]
            nodos.append(slot)
            if not cuerpo:
                continue
            sangria, cola = sangria + "    ", ""
        elif slot:
            crudas.append((linea, eol))
        if not slot:
            nodos.append(Entrada(cuerpo, sangria, cola, eol, activa) if cuerpo else Texto(linea, eol))
            continue
        fin = re.match(r"(.*?)\s*\}$", cuerpo, re.S)
        if fin:
            cuerpo = fin.group(1)
            slot.cierre = (slot.sangria if cuerpo or m else sangria, cola, eol)
            cola = ""
        if cuerpo:
            slot.hijos.append(Entrada(cuerpo, sangria, cola, eol, activa))
        elif not fin:
            slot.hijos.append(Texto(linea, eol))
        if fin:
            slot.sellar(crudas)
            slot = None
    if slot:  # unclosed: the loose lines at the end are not part of the slot
        sueltas = []
        while slot.hijos and isinstance(slot.hijos[-1], Texto):
            sueltas.insert(0, slot.hijos.pop())
            crudas.pop()
        slot.sellar(crudas)
        nodos += sueltas
    return nodos


class SelectDef:
    """Editable model of select.def that keeps untouched lines byte for byte."""

    def __init__(self, datos, viejo=False):
        """Split the file into sections and parse the ones the manager can edit.

        'viejo' tells that the game is v1.0.0, which writes 'slot = {' and has no slots of stages.
        """
        self.datos, self.viejo = datos, viejo
        self.eol = "\r\n" if b"\r\n" in datos else "\n"
        self.bloques = []  # [section name or None, nodes]
        nombre, lineas = None, []

        def cerrar():
            """Parse the lines gathered for the current section and store it as a block."""
            tipo = (nombre or "").split(".")[-1]
            if tipo in ("characters", "extrastages"):
                nodos = leer_nodos(lineas)
            elif nombre == "options":
                nodos = []
                for l, eol in lineas:
                    m = re.match(r"(\s*)([^\s;=]+?)(\.maxmatches\s*=\s*)([^;]*?)(\s*(?:;.*)?)$", l, re.I | re.S)
                    nodos.append(Opcion(l, eol, m) if m else Texto(l, eol))
            else:
                nodos = [Texto(*l) for l in lineas]
            self.bloques.append([nombre, nodos])

        for cruda in datos.splitlines(keepends=True):
            linea = cruda.rstrip(b"\r\n")
            par = (linea.decode("utf-8", "surrogateescape"), cruda[len(linea):].decode())
            sec = nombre_seccion(par[0].lstrip("\ufeff"))
            if sec is not None:
                cerrar()
                self.bloques.append([None, [Texto(*par)]])
                nombre, lineas = sec, []
            else:
                lineas.append(par)
        cerrar()

    def bytes(self):
        """Return the whole file as it would be written to disk."""
        for nombre, nodos in self.bloques:
            for n in nodos:
                if isinstance(n, Slot):
                    n.viejo, n.stages = self.viejo, nombre.split(".")[-1] == "extrastages"
        lineas = [l for _, nodos in self.bloques for n in nodos for l in n.lineas()]
        res = "".join(t + (eol or (self.eol if i < len(lineas) - 1 else ""))
                      for i, (t, eol) in enumerate(lineas))
        return res.encode("utf-8", "surrogateescape")

    def convertir(self, viejo):
        """Write the slots again the way another version of the game reads them."""
        self.viejo = viejo
        for n in [n for _, nodos in self.bloques for n in nodos if isinstance(n, Slot)]:
            n.original = None
            for e in n.entradas():
                for k, tecla in TECLAS_SLOT.items():
                    if e.leer(k) == tecla:
                        e.poner(k, "")

    def sucio(self):
        """Tell whether there are unsaved changes."""
        return self.bytes() != self.datos

    def nodos(self, seccion):
        """Return the nodes of a section, or raise ErrorGestor if the file lacks it."""
        for nombre, nodos in self.bloques:
            if nombre == seccion:
                return nodos
        raise ErrorGestor(tr("select.def no tiene la sección [{}].", seccion))

    def visibles(self, seccion):
        """Return the nodes of a section without comments and blank lines."""
        return [n for n in self.nodos(seccion) if not isinstance(n, Texto)]

    def entradas(self, seccion):
        """Yield every entry, including those inside slots and in per-language sections."""
        for nombre, nodos in self.bloques:
            if nombre and nombre.split(".")[-1] == seccion:
                for n in nodos:
                    yield from (n.entradas() if isinstance(n, Slot) else [n] if isinstance(n, Entrada) else [])

    # ---- structural changes
    # They take nodes, not positions, and compare them by identity: two entries may have the same text.

    def _lugar(self, seccion, nodo):
        """Return (list that contains the node, its slot or None)."""
        nodos = self.nodos(seccion)
        for n in nodos:
            if n is nodo:
                return nodos, None
            if isinstance(n, Slot) and any(h is nodo for h in n.hijos):
                return n.hijos, n
        raise ErrorGestor(tr("Ese elemento ya no está en la lista."))

    @staticmethod
    def _pos(lista, nodo):
        """Return the position of a node in a list, comparing by identity."""
        return next(i for i, n in enumerate(lista) if n is nodo)

    def _raices(self, seccion, elegidos):
        """Return the chosen nodes in file order.

        Children are dropped when their own slot is chosen too.
        """
        ids, res = {id(n) for n in elegidos}, []
        for n in self.visibles(seccion):
            if id(n) in ids:
                res.append(n)
            elif isinstance(n, Slot):
                res += [h for h in n.entradas() if id(h) in ids]
        return res

    def insertar(self, seccion, decls):
        """Add new entries at the end, but before any closing 'randomselect'.

        Characters get ', random' so that the game picks their stage.
        """
        nodos = self.nodos(seccion)
        pos = len(nodos)
        while pos and isinstance(nodos[pos - 1], Texto):
            pos -= 1
        if not pos:
            pos = len(nodos)
            while pos and (not nodos[pos - 1].linea.strip() or nodos[pos - 1].linea.startswith(";--")):
                pos -= 1
        while pos and isinstance(nodos[pos - 1], Entrada) and nodos[pos - 1].decl.lower() == "randomselect":
            pos -= 1
        nuevas = [Entrada(d + (", random" if seccion == "characters" else ""), eol=self.eol, nueva=True)
                  for d in decls]
        nodos[pos:pos] = nuevas
        return nuevas

    def desplazar(self, seccion, elegidos, paso):
        """Move the chosen nodes up (-1) or down (+1) one place; comments do not move."""
        ids, listas = {id(n) for n in self._raices(seccion, elegidos)}, {}
        for n in self._raices(seccion, elegidos):
            lista, _ = self._lugar(seccion, n)
            listas[id(lista)] = lista
        for lista in listas.values():
            huecos = [i for i, n in enumerate(lista) if not isinstance(n, Texto)]
            orden = [lista[i] for i in huecos]
            rango = range(1, len(orden)) if paso < 0 else range(len(orden) - 2, -1, -1)
            for i in rango:
                j = i + paso
                if id(orden[i]) in ids and id(orden[j]) not in ids:
                    orden[i], orden[j] = orden[j], orden[i]
            for i, n in zip(huecos, orden):
                lista[i] = n

    def _limpiar(self, seccion, tocados):
        """Dissolve the given slots that are left with fewer than two entries."""
        nodos = self.nodos(seccion)
        for s in tocados:
            if len(s.entradas()) < 2 and any(n is s for n in nodos):
                i = self._pos(nodos, s)
                for e in s.entradas():
                    e.sangria = s.sangria
                nodos[i:i + 1] = s.hijos

    def _sacar(self, seccion, nodo):
        """Take a node out of its list and return the slot it was in, as a list."""
        lista, slot = self._lugar(seccion, nodo)
        del lista[self._pos(lista, nodo)]
        return [slot] if slot else []

    def mover(self, seccion, nodo, destino, donde):
        """Place a node 'antes' (before), 'despues' (after) or 'dentro' (first in a slot) of another."""
        if nodo is destino or isinstance(nodo, Slot) and any(h is destino for h in nodo.hijos):
            return
        libre = isinstance(nodo, Entrada) and not nodo.especial  # allowed inside a slot
        lista, slot = self._lugar(seccion, destino)
        if slot and not libre:
            destino, slot = slot, None
        if donde == "dentro" and not (libre and isinstance(destino, Slot)):
            donde = "despues"
        tocados = self._sacar(seccion, nodo)
        if donde == "dentro":
            lista, slot, pos = destino.hijos, destino, 0
        else:
            lista, slot = self._lugar(seccion, destino)
            pos = self._pos(lista, destino) + (donde == "despues")
        if isinstance(nodo, Entrada):
            nodo.sangria = (slot.sangria + "    ") if slot else ""
        lista.insert(pos, nodo)
        self._limpiar(seccion, tocados)

    def juntar(self, seccion, nodo, destino):
        """Put a node, or everything in a slot, into the target's slot.

        The slot is created if the target is not in one yet.
        """
        entradas = nodo.entradas() if isinstance(nodo, Slot) else [nodo]
        nodos = self.nodos(seccion)
        _, padre = self._lugar(seccion, destino)
        destino = padre or destino
        if destino is nodo or any(h is nodo for h in getattr(destino, "hijos", [])):
            return
        if any(e.especial for e in entradas) or isinstance(destino, Entrada) and destino.especial:
            raise ErrorGestor(tr("randomselect no puede ir dentro de un slot."))
        slot = destino
        if isinstance(destino, Entrada):
            slot = Slot(destino.sangria, "", self.eol)
            nodos[self._pos(nodos, destino)] = slot
            destino.sangria += "    "
            slot.hijos = [destino]
        sangria, tocados = slot.entradas()[0].sangria, []
        for e in entradas:
            tocados += self._sacar(seccion, e)
            e.sangria = sangria
            slot.hijos.append(e)
        self._limpiar(seccion, tocados)

    def agrupar(self, seccion, elegidos):
        """Group the chosen entries in one slot and return it.

        The first chosen slot is reused; otherwise a new one is created.
        """
        raices = self._raices(seccion, elegidos)
        entradas = [e for n in raices for e in (n.entradas() if isinstance(n, Slot) else [n])]
        if any(e.especial for e in entradas):
            raise ErrorGestor(tr("randomselect no puede ir dentro de un slot."))
        if len(entradas) < 2:
            raise ErrorGestor(tr("Elige dos o más (con Ctrl o Mayús) para juntarlos en un slot."))
        nodos = self.nodos(seccion)
        slots = [n for n in raices if isinstance(n, Slot)]
        if slots:
            slot = slots[0]
        else:
            _, padre = self._lugar(seccion, raices[0])
            ancla = padre or raices[0]
            slot = Slot("", "", self.eol)
            nodos.insert(self._pos(nodos, ancla) + bool(padre), slot)
        dentro = {id(h) for h in slot.hijos}
        sangria = next((e.sangria for e in slot.entradas()), slot.sangria + "    ")
        tocados = []
        for e in entradas:
            if id(e) not in dentro:
                tocados += self._sacar(seccion, e)
                e.sangria = sangria
                slot.hijos.append(e)
        self._limpiar(seccion, tocados)
        return slot

    def separar(self, seccion, elegidos):
        """Dissolve the chosen slots, or take the chosen entries out of theirs."""
        nodos, tocados, hecho = self.nodos(seccion), [], False
        for n in reversed(self._raices(seccion, elegidos)):
            if isinstance(n, Slot):
                for e in n.entradas():
                    e.sangria = n.sangria
                i = self._pos(nodos, n)
                nodos[i:i + 1] = n.hijos
                hecho = True
                continue
            _, slot = self._lugar(seccion, n)
            if slot:
                tocados += self._sacar(seccion, n)
                n.sangria = slot.sangria
                nodos.insert(self._pos(nodos, slot) + 1, n)
                hecho = True
        self._limpiar(seccion, tocados)
        if not hecho:
            raise ErrorGestor(tr("Elige un slot, o algo que esté dentro de uno, para separarlo."))

    def quitar(self, seccion, entradas):
        """Remove entries for good, also in per-language sections.

        A slot left with fewer than two entries is dissolved.
        """
        ids = {id(e) for e in entradas}
        for nombre, nodos in self.bloques:
            if not nombre or nombre.split(".")[-1] != seccion:
                continue
            quedan = []
            for n in nodos:
                if id(n) in ids:
                    continue
                if isinstance(n, Slot) and any(id(h) in ids for h in n.hijos):
                    n.hijos = [h for h in n.hijos if id(h) not in ids]
                    if len(n.entradas()) < 2:
                        for h in n.entradas():
                            h.sangria = n.sangria
                        quedan += n.hijos
                        continue
                quedan.append(n)
            nodos[:] = quedan

    def activar(self, seccion, elegidos, activa):
        """Enable or disable the chosen nodes.

        Entries added but not saved yet are removed; the others are commented out.
        """
        tocados = []
        for n in self._raices(seccion, elegidos):
            for e in (n.entradas() if isinstance(n, Slot) else [n]):
                if e.nueva and not activa:
                    tocados += self._sacar(seccion, e)
                else:
                    e.activa = activa
        self._limpiar(seccion, tocados)

    # ---- [Options]

    def opciones(self):
        """Return the last line of each mode; missing ones appear with the game's defaults."""
        nodos = self.nodos("options")
        ya = {n.modo.lower(): n for n in nodos if isinstance(n, Opcion)}
        for modo in MODOS:
            if modo not in ya:
                pos = max((i + 1 for i, n in enumerate(nodos) if isinstance(n, Opcion)), default=0)
                ya[modo] = Opcion("", self.eol, modo=modo)
                nodos.insert(pos, ya[modo])
        return [ya[m] for m in MODOS] + [o for m, o in ya.items() if m not in MODOS]

    def guardado(self, datos):
        """Take the given bytes as saved, so no entry counts as new any more."""
        self.datos = datos
        for seccion in ("characters", "extrastages"):
            for e in self.entradas(seccion):
                e.nueva = False


def reparto(opcion, tablas):
    """Return which order table (default, survival...) a mode draws its opponents from."""
    modo = opcion.modo.lower().split(".")[-1]
    claves = ["arcade" if modo == "team" else modo, "survival" if "survival" in modo else "arcade"]
    return next((k for k in claves if tablas.get(k)), "default")


def orders_que_salen(opcion, tablas):
    """Return the orders a mode really draws opponents from.

    Nothing comes after an order without limit (-1).
    """
    tabla, res = tablas.get(reparto(opcion, tablas), {}), set()
    for order, pide in enumerate(opcion.valores, 1):
        if pide and pide >= -1 and tabla.get(order):
            res.add(order)
            if pide == -1:
                break
    return res


def combates(opcion, tablas):
    """Return (how many matches are really played, warnings).

    'tablas' is {mode: {order: number of characters}}.
    """
    modo = opcion.modo.lower().split(".")[-1]
    tabla = tablas.get(reparto(opcion, tablas), {})
    equipo = 2 if modo == "team" else 1
    total, avisos = 0, []
    for order, pide in enumerate(opcion.valores, 1):
        hay = tabla.get(order, 0)
        if pide == -1 and hay:
            return tr("Sin límite, con 1 rival") if hay == 1 else tr("Sin límite, con {} rivales", hay), []
        if pide <= 0:
            continue
        sale = min(pide, -(-hay // equipo))
        total += sale
        if sale < pide:
            avisos.append(tr("order {}: pides {} y solo hay {}", order, pide, hay) if hay else
                          tr("order {}: pides {} y no hay nadie", order, pide))
    return (tr("1 combate") if total == 1 else tr("{} combates", total)) + tr(" (equipos de 2)") * (equipo == 2), avisos


# ---------------------------------------------------------------- .sff images
# Decoders for sprite files v1 (PCX) and v2 (RLE8, RLE5, LZ5, PNG, raw). sprite_png() is the way in; the result
# is always a PNG that Tk can show.

def _rle8(d, total):
    """Decompress an RLE8 sprite of an .sff v2 file, up to the given number of pixels."""
    p, i = bytearray(), 0
    while len(p) < total and i < len(d):
        c = d[i]
        i += 1
        if c & 0xC0 == 0x40 and i < len(d):
            p += d[i:i + 1] * (c & 0x3F)
            i += 1
        else:
            p.append(c)
    return p


def _rle5(d, total):
    """Decompress an RLE5 sprite of an .sff v2 file, up to the given number of pixels."""
    p, i = bytearray(), 0
    while len(p) < total and i + 1 < len(d):
        veces, n, color = d[i], d[i + 1] & 0x7F, 0
        con_color = d[i + 1] >> 7
        i += 2
        if con_color:
            color = d[i]
            i += 1
        p += bytes([color]) * (veces + 1)
        for c in d[i:i + n]:
            p += bytes([c & 0x1F]) * ((c >> 5) + 1)
        i += n
    return p


def _lz5(d, total):
    """Decompress an LZ5 sprite of an .sff v2 file, up to the given number of pixels."""
    p, i, reciclado, bits = bytearray(), 1, 0, 0
    control, paso = d[0], 0
    while len(p) < total and i < len(d):
        c = d[i]
        i += 1
        if control >> paso & 1:
            if c & 0x3F == 0:
                atras, n = (c << 2 | d[i]) + 1, d[i + 1] + 3
                i += 2
            else:
                reciclado |= (c & 0xC0) >> bits
                bits += 2
                n = (c & 0x3F) + 1
                if bits < 8:
                    atras = d[i] + 1
                    i += 1
                else:
                    atras, reciclado, bits = reciclado + 1, 0, 0
            for _ in range(n):
                p.append(p[-atras])
        elif c & 0xE0 == 0:
            p += bytes([c]) * (d[i] + 8)
            i += 1
        else:
            p += bytes([c & 0x1F]) * (c >> 5)
        paso += 1
        if paso == 8 and i < len(d):
            control, paso = d[i], 0
            i += 1
    return p


def _pcx(d, ancho, alto):
    """Decode an 8-bit PCX image into width x height colour indices."""
    bpl = struct.unpack_from("<H", d, 66)[0]
    if d[2] != 1:
        p = bytearray(d[128:128 + bpl * alto])
    else:
        p, i, total = bytearray(), 128, bpl * alto
        while len(p) < total and i < len(d):
            c = d[i]
            i += 1
            if c >= 0xC0 and i < len(d):
                # a run never continues on the next line
                p += d[i:i + 1] * min(c & 0x3F, bpl - len(p) % bpl)
                i += 1
            else:
                p.append(c)
    return b"".join(bytes(p[y * bpl:y * bpl + ancho]).ljust(ancho, b"\0") for y in range(alto))


def _trozo(tipo, d):
    """Build a PNG chunk: length, type, data and checksum."""
    return struct.pack(">I", len(d)) + tipo + d + struct.pack(">I", zlib.crc32(tipo + d))


def _paleta_png(rgb):
    """Build the PNG palette chunks for 768 RGB bytes, with colour 0 transparent."""
    return _trozo(b"PLTE", rgb) + _trozo(b"tRNS", b"\0")  # colour 0 is transparent


def _png(ancho, alto, tipo, pixeles, paleta=b""):
    """Build an 8-bit PNG. Type 3 is indexed, 2 is RGB and 6 is RGBA."""
    fila = ancho * {3: 1, 2: 3, 6: 4}[tipo]
    datos = b"".join(b"\0" + bytes(pixeles[y * fila:(y + 1) * fila]).ljust(fila, b"\0") for y in range(alto))
    return (b"\x89PNG\r\n\x1a\n" + _trozo(b"IHDR", struct.pack(">IIBBBBB", ancho, alto, 8, tipo, 0, 0, 0))
            + paleta + _trozo(b"IDAT", zlib.compress(datos, 1)) + _trozo(b"IEND", b""))


def _sff1(d, pedidos, fondo, crudo=False):
    """Read a sprite from an .sff v1 file, as PNG or, with 'crudo', as raw data.

    'pedidos' are the (group, number) pairs to try in order. With 'fondo', the biggest sprite is used if none
    exists. Raw data is (width, height, axis x, axis y, pixels, palette).
    """
    cabeceras, paletas, pal = [], [], None
    pos = struct.unpack_from("<I", d, 24)[0]
    total = struct.unpack_from("<I", d, 20)[0]
    while 0 < pos <= len(d) - 32 and len(cabeceras) < total:
        sig, largo, ejex, ejey, g, n, enlace, misma = struct.unpack_from("<IIhhHHHB", d, pos)
        ini = pos + 32
        fin = min(len(d), sig if sig > ini else len(d))  # 'largo' (the length) is not always right
        if largo and not misma and fin - ini > 896:
            pal = fin - 768
        cabeceras.append((g, n, ini, fin, largo, enlace, ejex, ejey))
        paletas.append(pal)
        if sig <= pos:
            break
        pos = sig

    def medidas(i):
        """Return the (width, height) written in the PCX header of a sprite."""
        ini, largo = cabeceras[i][2], cabeceras[i][4]
        if not largo or ini + 128 > len(d):
            return 0, 0
        x0, y0, x1, y1 = struct.unpack_from("<4H", d, ini + 4)
        return x1 - x0 + 1, y1 - y0 + 1
    for g, n in pedidos:
        i = next((i for i, c in enumerate(cabeceras) if c[:2] == (g, n)), None)
        if i is not None:
            break
    else:
        if not fondo or not cabeceras:
            return None
        # the layer with the most data is the one with the most drawing
        i = max(range(len(cabeceras)), key=lambda i: cabeceras[i][3] - cabeceras[i][2] if cabeceras[i][4] else 0)
    ejes = cabeceras[i][6:]
    for _ in range(20):
        if cabeceras[i][4]:
            break
        i = cabeceras[i][5]
    ancho, alto = medidas(i)
    if not (0 < ancho <= 8192 and 0 < alto <= 8192) or paletas[i] is None:
        return None
    ini, fin = cabeceras[i][2:4]
    pix, rgb = _pcx(d[ini:fin], ancho, alto), d[paletas[i]:paletas[i] + 768]
    return (ancho, alto, *ejes, pix, rgb) if crudo else _png(ancho, alto, 3, pix, _paleta_png(rgb))


def _sff2(d, pedidos, fondo, crudo=False):
    """Read a sprite from an .sff v2 file, as PNG or, with 'crudo', as raw data.

    It takes the same arguments as _sff1; the raw palette is None when the pixels are a PNG with its own colours.
    """
    s_pos, s_num, p_pos, p_num, l_pos, _, t_pos, _ = struct.unpack_from("<8I", d, 36)
    sprites = [struct.unpack_from("<HHHHhhHBBIIHH", d, s_pos + 28 * i) for i in range(s_num)]
    for par in pedidos:
        s = next((s for s in sprites if s[:2] == par), None)
        if s:
            break
    else:
        if not fondo or not sprites:
            return None
        s = max(sprites, key=lambda s: s[10])
    ejes = s[4:6]
    for _ in range(20):
        if s[10]:
            break
        s = sprites[s[6]]
    _, _, ancho, alto, _, _, _, formato, bits, pos, largo, n_pal, marcas = s
    if not (0 < ancho <= 8192 and 0 < alto <= 8192):
        return None
    ini = (t_pos if marcas & 1 else l_pos) + pos
    datos = d[ini:ini + largo]
    paleta = rgb = b""
    if formato in (2, 3, 4, 10) or formato == 0 and bits <= 8:
        for _ in range(20):
            _, _, _, enlace, c_pos, c_largo = struct.unpack_from("<HHHHII", d, p_pos + 16 * n_pal)
            if c_largo:
                break
            n_pal = enlace
        colores = d[l_pos + c_pos:l_pos + c_pos + min(c_largo, 1024)]
        rgb = b"".join(colores[i:i + 3] for i in range(0, len(colores) - 3, 4)).ljust(768, b"\0")
        paleta = _paleta_png(rgb)
    if crudo:
        if formato in (11, 12):
            return ancho, alto, *ejes, datos[4:], None
        if formato == 10:
            png = _leer_png(datos[4:])
            return (*png[:2], *ejes, png[3], rgb) if png and png[2] == 1 else None
        if formato in (2, 3, 4):
            datos = {2: _rle8, 3: _rle5, 4: _lz5}[formato](datos[4:], ancho * alto)
        elif formato or bits > 8:
            return None
        return ancho, alto, *ejes, bytes(datos), rgb
    if formato in (11, 12):
        return bytes(datos[4:])
    if formato == 10:  # PNG whose valid palette is the one in the .sff
        png, res, i = datos[4:], b"\x89PNG\r\n\x1a\n", 8
        while i + 8 <= len(png):
            n = struct.unpack_from(">I", png, i)[0]
            if png[i + 4:i + 8] not in (b"PLTE", b"tRNS"):
                res += png[i:i + 12 + n]
            if png[i + 4:i + 8] == b"IHDR":
                res += paleta
            i += 12 + n
        return bytes(res)
    if formato == 0:
        if bits <= 8:
            return _png(ancho, alto, 3, datos, paleta)
        return _png(ancho, alto, 2 if bits == 24 else 6, datos)
    if formato in (2, 3, 4):
        return _png(ancho, alto, 3, {2: _rle8, 3: _rle5, 4: _lz5}[formato](datos[4:], ancho * alto), paleta)
    return None


def sprite_png(d, pedidos, fondo=False):
    """Return the first (group, number) found in an .sff as PNG, or None.

    With 'fondo', the main layer is used when none of them exists.
    """
    try:
        if d[:11] != b"ElecbyteSpr":
            return None
        return (_sff1 if d[15] == 1 else _sff2)(d, pedidos, fondo)
    except (struct.error, IndexError, ValueError):
        return None  # damaged file: its name is drawn instead


# ---------------------------------------------------------------- character colours
# A character's colours are numbered palettes: .act files named in its .def, or palettes of group 1 inside its .sff
# v2. The engine only recolours the sprites that share the main palette; the others keep their own.

def leer_act(d):
    """Return the 768 RGB bytes of an .act file, which stores its colours backwards."""
    d = d[:768]
    return b"".join(d[i:i + 3] for i in range(len(d) // 3 * 3 - 3, -1, -3)).rjust(768, b"\0")


def _paletas_sff2(d):
    """Return ([(group, number)], [RGB bytes]) of the palettes in an .sff v2, in file order."""
    p_pos, p_num, l_pos = struct.unpack_from("<3I", d, 44)
    filas = [struct.unpack_from("<HHHHII", d, p_pos + 16 * i) for i in range(p_num)]
    rgbs = []
    for f in filas:
        for _ in range(20):
            if f[5] or f[3] >= p_num:
                break
            f = filas[f[3]]  # linked to another palette
        b = d[l_pos + f[4]:l_pos + f[4] + min(f[5], 1024)]
        rgbs.append(b"".join(b[i:i + 3] for i in range(0, len(b) - 3, 4)).ljust(768, b"\0"))
    return [f[:2] for f in filas], rgbs


def _comparte_sff1(d, par):
    """Tell whether a sprite of an .sff v1 uses the main palette, following the engine's own bookkeeping."""
    pos, total = struct.unpack_from("<I", d, 24)[0], struct.unpack_from("<I", d, 20)[0]
    estado, propias, comunes, i = 0, 0, [], 0
    while 0 < pos <= len(d) - 32 and i < total:
        sig, largo, _, _, g, n, enlace, misma = struct.unpack_from("<IIhhHHHB", d, pos)
        if i and (g, n) == (0, 0):
            estado = 2
        elif i and not misma:
            estado = 3 if estado == 2 else 1 if not propias else estado
            propias += 1
        comunes.append(comunes[enlace] if not largo and enlace < i else estado % 2 == 0)
        if (g, n) == par:
            return comunes[i]
        if sig <= pos:
            break
        pos, i = sig, i + 1
    return False


def _comparte_sff2(d, par):
    """Tell whether a sprite of an .sff v2 uses palette 1,1 or, if there is none, that of sprite 0,0."""
    s_pos, s_num = struct.unpack_from("<2I", d, 36)
    sprites = [struct.unpack_from("<HHHHhhHBBIIHH", d, s_pos + 28 * i) for i in range(s_num)]

    def paleta(p):
        """Return the palette index of a sprite, or None if it does not exist."""
        s = next((s for s in sprites if s[:2] == p), None)
        for _ in range(20):
            if not s or s[10] or s[6] >= s_num:
                break
            s = sprites[s[6]]
        return s[11] if s else None
    claves, rgbs = _paletas_sff2(d)
    suya = paleta(par)
    if suya is None or suya >= len(claves):
        return False
    if (1, 1) in claves:
        return suya == len(claves) - 1 - claves[::-1].index((1, 1))
    base = paleta((0, 0))
    return base is not None and base < len(rgbs) and rgbs[suya] == rgbs[base]


def sprite_con_color(d, pedidos, paleta):
    """Return (PNG, whether it was recoloured) of the first sprite found, as the game paints it with a palette."""
    try:
        v1 = d[:11] == b"ElecbyteSpr" and d[15] == 1
        for par in pedidos:
            crudo = (_sff1 if v1 else _sff2)(d, [par], False, True)
            if not crudo:
                continue
            ancho, alto, _, _, pix, rgb = crudo
            if rgb is None:
                return sprite_png(d, [par]), False
            suya = (_comparte_sff1 if v1 else _comparte_sff2)(d, par)
            return _png(ancho, alto, 3, pix, _paleta_png(paleta if suya and paleta else rgb)), bool(suya and paleta)
    except (struct.error, IndexError, ValueError, TypeError, zlib.error):
        pass
    return None, False


def pose(air):
    """Return the (group, number) of the first frame of action 0, the standing pose, or None."""
    dentro = False
    for l in texto(air).splitlines():
        if l.lstrip().startswith("["):
            dentro = bool(re.match(r"\s*\[\s*begin\s+action\s+0+\s*\]", l, re.I))
        m = dentro and re.match(r"\s*(\d+)\s*,\s*(\d+)\s*,", l)
        if m:
            return int(m[1]), int(m[2])
    return None


# ---------------------------------------------------------------- victory quotes
# Lines victory0 to victory99 of [Quotes], in the 'cns' file of a character. Everything after a ; is lost.

CLAVE_FRASE = re.compile(rb"(\s*victory(\d{1,2})\s*=[ \t]*)([^;\r\n]*?)([ \t]*(?:;[^\r\n]*)?[\r\n]*)$", re.I)


def _lineas_de(lineas, seccion):
    """Return the (first, last + 1) line numbers of a section, header included, or None."""
    ini = None
    for i, l in enumerate(lineas):
        sec = nombre_seccion(texto(l))
        if sec is not None:
            if ini is not None:
                return ini, i
            if sec == seccion:
                ini = i
    return (ini, len(lineas)) if ini is not None else None


def leer_frases(datos, seccion):
    """Return {number: text} of the quotes in a section, as the engine reads them."""
    lineas = datos.splitlines(keepends=True)
    donde, res = _lineas_de(lineas, seccion), {}
    for l in lineas[slice(*donde)] if donde else []:
        m = CLAVE_FRASE.match(l)
        if m and int(m[2]) not in res:
            v = m[3]
            v = v[1:-1] if len(v) >= 2 and v[:1] == v[-1:] == b'"' else v
            for codigo in ("utf-8", "cp932", "cp1252"):  # the engine tries the first two
                try:
                    res[int(m[2])] = v.decode(codigo)
                    break
                except UnicodeDecodeError:
                    pass
    return {n: t for n, t in sorted(res.items()) if t}


def escribir_frases(datos, seccion, frases):
    """Return the file with the given quotes, touching only the lines that change.

    The section is created, before the states, if the file has none.
    """
    eol = b"\r\n" if b"\r\n" in datos else b"\n"
    lineas, antes = datos.splitlines(keepends=True), leer_frases(datos, seccion)
    if frases == antes:
        return datos
    if lineas and not lineas[-1].endswith((b"\n", b"\r")):
        lineas[-1] += eol
    if not _lineas_de(lineas, seccion):
        pos = next((i for i, l in enumerate(lineas)
                    if (nombre_seccion(texto(l)) or "").startswith(("statedef", "state "))), len(lineas))
        lineas[pos:pos] = [f"[{seccion.title()}]".encode() + eol, eol]
    ini, fin = _lineas_de(lineas, seccion)
    dentro, vistas = [], set()
    for l in lineas[ini + 1:fin]:
        m = CLAVE_FRASE.match(l)
        n = int(m[2]) if m else None
        if m and n not in vistas:
            vistas.add(n)
            if n in frases and frases[n] != antes.get(n):
                l = m[1] + b'"' + frases[n].encode("utf-8") + b'"' + m[4]
            elif n not in frases and n in antes:
                continue
        dentro.append(l)
    ultima = max((i + 1 for i, l in enumerate(dentro) if CLAVE_FRASE.match(l)), default=0)
    dentro[ultima:ultima] = [f'victory{n} = "{t}"'.encode("utf-8") + eol
                             for n, t in sorted(frases.items()) if n not in vistas]
    return b"".join(lineas[:ini + 1] + dentro + lineas[fin:])


def sin_ajustes(datos):
    """Return a .def or .cns without what the manager may change in it: its default colours and its quotes."""
    lineas, quitar = [], False
    for l in datos.splitlines():
        sec = nombre_seccion(texto(l))
        quitar = sec.split(".")[-1] == "quotes" if sec is not None else quitar
        if l.strip() and not quitar and not re.match(rb"\s*pal\.defaults\s*=", l, re.I):
            lineas.append(l)
    return b"\n".join(lineas)


# ---------------------------------------------------------------- stage previews
# componer() draws a stage from its background layers, and anadir_sprite() adds the picture to the .sff so that
# the game shows it too.

def _leer_png(d):
    """Decode a non-interlaced 8-bit PNG into (width, height, channels, pixels), or None."""
    ancho, alto, bits, tipo, _, _, entrelazado = struct.unpack_from(">IIBBBBB", d, 16)
    canales = {2: 3, 3: 1, 6: 4}.get(tipo)
    if bits != 8 or entrelazado or not canales:
        return None
    datos, i = b"", 8
    while i + 8 <= len(d):
        n = struct.unpack_from(">I", d, i)[0]
        if d[i + 4:i + 8] == b"IDAT":
            datos += d[i + 8:i + 8 + n]
        i += 12 + n
    datos = zlib.decompress(datos)
    fila, sal, previa = ancho * canales, bytearray(), bytearray(ancho * canales)
    for y in range(alto):
        f, r = datos[y * (fila + 1)], bytearray(datos[y * (fila + 1) + 1:(y + 1) * (fila + 1)])
        if f == 1:
            for x in range(canales, fila):
                r[x] = (r[x] + r[x - canales]) & 255
        elif f == 2:
            r = bytearray((a + b) & 255 for a, b in zip(r, previa))
        elif f == 3:
            for x in range(fila):
                r[x] = (r[x] + ((r[x - canales] if x >= canales else 0) + previa[x]) // 2) & 255
        elif f == 4:
            for x in range(fila):
                a, c = (r[x - canales], previa[x - canales]) if x >= canales else (0, 0)
                b = previa[x]
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                r[x] = (r[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        sal += r
        previa = r
    return ancho, alto, canales, bytes(sal)


def _planos(d, par):
    """Return (width, height, axis x, axis y, red, green, blue, mask) of a sprite, or None."""
    try:
        s = (_sff1 if d[15] == 1 else _sff2)(d, (par,), False, True)
        if not s:
            return None
        ancho, alto, ejex, ejey, pix, paleta = s
        if paleta is None:
            png = _leer_png(pix)
            if not png:
                return None
            ancho, alto, canales, pix = png
            r, v, a = (pix[i::canales] for i in range(3))
            opaco = bytes(255 if x > 127 else 0 for x in range(256))
            return ancho, alto, ejex, ejey, r, v, a, pix[3::4].translate(opaco) if canales == 4 else b"\xff" * len(r)
        pix = bytes(pix[:ancho * alto]).ljust(ancho * alto, b"\0")
        tablas = [paleta[i:768:3].ljust(256, b"\0") for i in range(3)]
        return (ancho, alto, ejex, ejey, *(pix.translate(t) for t in tablas), pix.translate(b"\0" + b"\xff" * 255))
    except (struct.error, IndexError, ValueError, zlib.error):
        return None


def _capas(datos, prefijo="bg"):
    """Read the layers of a stage: ([BG sections in order], {action: first frame}).

    'prefijo' is the first word of the sections that are layers.
    """
    capas, acciones, actual, accion = [], {}, None, None
    for linea in texto(datos).splitlines():
        sec = nombre_seccion(linea)
        if sec is not None:
            m = re.match(r"begin\s+action\s+(-?\d+)", sec)
            accion, actual = int(m[1]) if m else None, None
            if re.match(prefijo + r"(\s|$)", sec):
                actual = {}
                capas.append(actual)
            continue
        linea = sin_comentario(linea)
        if actual is not None and "=" in linea:
            k, v = linea.split("=", 1)
            actual.setdefault(k.strip().lower(), v.strip())
        elif accion is not None and accion not in acciones:
            p = [x.strip() for x in linea.split(",")]
            n = _numeros(",".join(p[:4]))
            if len(n) == 4 and n[0] >= 0:
                acciones[accion] = (int(n[0]), int(n[1]), n[2], n[3], p[5].upper() if len(p) > 5 else "")
    return capas, acciones


def _numeros(s):
    """Parse comma-separated numbers, stopping at the first one that is not valid."""
    res = []
    for x in (s or "").split(","):
        try:
            res.append(float(x))
        except ValueError:
            break
    return res


def _dos(s, a=0.0, b=0.0):
    """Return the first two numbers of a text, with defaults for the missing ones."""
    n = _numeros(s)
    return (n[0] if n else a), (n[1] if len(n) > 1 else b)


def componer(datos, d, sff, prefijo="bg", pantalla=None):
    """Draw a stage background as it looks when a match starts.

    To draw a background of a screenpack instead, 'prefijo' is the start of its section names ('selectbg') and
    'pantalla' the (width, height, width of the drawing) of the screen, which is then drawn whole.
    Returns (width, height, RGB pixels), or None if it has no 2D layers to draw.
    """
    info_st = {} if pantalla else d.get("stageinfo", {})
    ancho, alto = pantalla[:2] if pantalla else (int(x) for x in _dos(info_st.get("localcoord"), 320, 240))
    if not (160 <= ancho <= 4096 and 120 <= alto <= 4096):
        return None
    ex, ey = _dos(",".join((info_st.get("xscale") or "1", info_st.get("yscale") or "1")), 1, 1)
    if info_st.get("hires") == "1":
        ex, ey = ex / 2, ey / 2
    # Wide framing (2.4:1, like the stock thumbnails), slightly wider than the screen
    h = int(alto * .83)
    w = int(h * 2.4)
    x0, y0 = (ancho - w) // 2, int(alto * .14)
    if pantalla:
        x0, y0, w, h = 0, 0, ancho, alto
    lienzo = [[bytearray(w) for _ in range(h)] for _ in range(3)]
    tapado = [0] * h
    capas, acciones = _capas(datos, prefijo)
    sprites, pintadas = {}, 0
    capas.sort(key=lambda c: int(_dos(c.get("layerno"))[0]) > 0)
    for c in capas:
        tipo = c.get("type", "normal").lower()
        px, py = _dos(c.get("start"))
        giro, masc = "", c.get("mask") == "1"
        if tipo == "anim":
            a = acciones.get(int(_dos(c.get("actionno"), -1)[0]))
            if not a:
                continue
            par, px, py, giro, masc = a[:2], px + a[2], py + a[3], a[4], True
        elif tipo in ("normal", "parallax"):
            par = tuple(int(x) for x in _dos(c.get("spriteno"), -1))
        else:
            continue
        if par not in sprites:
            sprites[par] = _planos(sff, par)
        if not sprites[par]:
            continue
        sw, sh, ejex, ejey, *planos = sprites[par]
        trans = c.get("trans", "none").lower()
        masc = masc or trans not in ("none", "")
        if not masc:
            planos[3] = b"\xff" * (sw * sh)
        cols = range(sw - 1, -1, -1) if "H" in giro else range(sw)
        filas = range(sh - 1, -1, -1) if "V" in giro else range(sh)
        ejex, ejey = (sw - ejex if "H" in giro else ejex), (sh - ejey if "V" in giro else ejey)
        if (ex, ey) != (1, 1):
            nw, nh = max(1, round(sw * ex)), max(1, round(sh * ey))
            cols, filas = [cols[i * sw // nw] for i in range(nw)], [filas[i * sh // nh] for i in range(nh)]
        nw, nh = len(cols), len(filas)
        izq, arr = round((px - ejex) * ex + ancho / 2) - x0, round((py - ejey) * ey) - y0
        tx, ty = (int(t) for t in _dos(c.get("tile")))
        sx, sy = _dos(c.get("tilespacing"))
        if tipo == "anim" and sx:  # for animations it is the full step
            sx, sy = sx - sw, (sy - sh if sy else 0)
        pasox, pasoy = max(1, round((sw + sx) * ex)), max(1, round((sh + sy) * ey))

        def copias(t, ini, paso, largo, total):
            """Return the positions of a layer's copies along one axis.

            t is its 'tile' value: 1 repeats it without end, other values are a count.
            """
            if t == 1:
                ini -= -(-(ini + largo) // paso) * paso
                return range(ini, total, paso)
            return range(ini, ini + paso * max(1, t), paso)
        xs = [x for x in copias(tx, izq, pasox, nw, w) if x < w and x + nw > 0]
        directo = isinstance(cols, range) and cols.step == 1
        factor = {"add": 1.0, "add1": .5, "addalpha": _dos(c.get("alpha"), 256)[0] / 256}.get(trans)
        for yy in copias(ty, arr, pasoy, nh, h):
            for k in range(max(0, -yy), min(nh, h - yy)):
                ini = filas[k] * sw
                lineas = [p[ini:ini + sw] for p in planos]
                if not directo:
                    lineas = [bytes(l[i] for i in cols) for l in lineas]
                y = yy + k
                for x in xs:
                    a, b = max(0, -x), min(nw, w - x)
                    m = int.from_bytes(lineas[3][a:b], "big")
                    if not m:
                        continue
                    n, pos = b - a, x + a
                    for canal, l in zip(lienzo, lineas):
                        fila = canal[y]
                        if trans in ("none", "") or factor is None and trans != "sub":
                            v = int.from_bytes(l[a:b], "big") & m
                            v |= int.from_bytes(fila[pos:pos + n], "big") & ~m
                            fila[pos:pos + n] = v.to_bytes(n, "big")
                        else:
                            f = -1.0 if trans == "sub" else factor
                            fila[pos:pos + n] = bytes(
                                max(0, min(255, int(o + s * f))) if z else o
                                for o, s, z in zip(fila[pos:pos + n], l[a:b], lineas[3][a:b]))
                    tapado[y] |= m << 8 * (w - pos - n)
        pintadas += 1
    if not pintadas:
        return None
    # If the background does not reach the sides, frame only what the screen shows
    lado = max(0, (w - ancho) // 2)
    medio = [t.to_bytes(w, "big") for t in tapado]
    vacio = sum(f[:lado].count(0) + f[w - lado:].count(0) for f in medio) if lado else 0
    ox = oy = 0
    if lado and vacio > .25 * 2 * lado * h:
        nh = int(ancho / 2.4)
        ox, oy, w, h = lado, h - nh, ancho, nh
    fw = ancho * 3 // 4
    fh = fw * 5 // 12
    if pantalla:
        fw, fh = pantalla[2], max(1, round(pantalla[2] * alto / ancho))
    # Each output pixel is the average of 2 x 2 samples
    xa, xb = ([ox + int((i + f) * w / fw) for i in range(fw)] for f in (.25, .75))
    salida = bytearray(fw * fh * 3)
    for n, canal in enumerate(lienzo):
        for y in range(fh):
            f1, f2 = (canal[oy + int((y + f) * h / fh)] for f in (.25, .75))
            salida[y * fw * 3 + n:(y + 1) * fw * 3:3] = bytes(
                (f1[a] + f1[b] + f2[a] + f2[b]) >> 2 for a, b in zip(xa, xb))
    return (fw, fh, bytes(salida)) if any(salida) else None


def _a_256(rgb):
    """Reduce RGB pixels to (indices, palette) with at most 255 colours (median cut).

    Index 0 stays free because the game draws it as transparent.
    """
    cuenta = {}
    pixeles = list(zip(rgb[0::3], rgb[1::3], rgb[2::3]))
    for p in pixeles:
        cuenta[p] = cuenta.get(p, 0) + 1

    def medir(caja):
        """Return (priority, widest channel, colours) of a box of colours."""
        rangos = [max(c[i] for c in caja) - min(c[i] for c in caja) for i in range(3)]
        eje = rangos.index(max(rangos))
        return rangos[eje] * sum(cuenta[c] for c in caja) ** .5 if len(caja) > 1 else 0, eje, caja
    cajas = [medir(list(cuenta))]
    while len(cajas) < 255:
        i = max(range(len(cajas)), key=lambda i: cajas[i][0])
        valor, eje, caja = cajas[i]
        if not valor:
            break
        caja.sort(key=lambda c: c[eje])
        mitad, suma, corte = sum(cuenta[c] for c in caja) / 2, 0, 1
        for corte, c in enumerate(caja[:-1], 1):
            suma += cuenta[c]
            if suma >= mitad:
                break
        cajas[i:i + 1] = [medir(caja[:corte]), medir(caja[corte:])]
    paleta, indice = bytearray(3), {}
    for n, (_, _, caja) in enumerate(cajas, 1):
        total = sum(cuenta[c] for c in caja)
        paleta += bytes(sum(c[i] * cuenta[c] for c in caja) // total for i in range(3))
        indice.update((c, n) for c in caja)
    return bytes(indice[p] for p in pixeles), bytes(paleta.ljust(768, b"\0"))


def _a_pcx(ancho, alto, pix, paleta):
    """Encode 8-bit indexed pixels as a PCX file with its palette."""
    bpl = ancho + ancho % 2
    sal = bytearray(struct.pack("<BBBB4H2H", 10, 5, 1, 8, 0, 0, ancho - 1, alto - 1, ancho, alto))
    sal += bytes(49) + b"\x01" + struct.pack("<HH", bpl, 1)
    sal += bytes(128 - len(sal))
    for y in range(alto):
        fila, i = pix[y * ancho:(y + 1) * ancho].ljust(bpl, b"\0"), 0
        while i < bpl:
            n = 1
            while n < 63 and i + n < bpl and fila[i + n] == fila[i]:
                n += 1
            if n > 1 or fila[i] >= 0xC0:
                sal.append(0xC0 | n)
            sal.append(fila[i])
            i += n
    return bytes(sal) + b"\x0c" + paleta


def anadir_sprite(d, par, ancho, alto, rgb):
    """Return the same .sff with one more sprite at the end; existing ones are untouched."""
    if d[15] == 1:
        total, pos = struct.unpack_from("<I", d, 20)[0], struct.unpack_from("<I", d, 24)[0]
        for _ in range(total - 1):
            pos = struct.unpack_from("<I", d, pos)[0]
        sig, largo = struct.unpack_from("<II", d, pos)
        # The engine measures a sprite up to the next one, so the new one goes right where the last ends
        fin = sig if pos + 32 < sig <= len(d) else min(len(d), pos + 32 + largo)
        pcx = _a_pcx(ancho, alto, *_a_256(rgb))
        res = bytearray(d[:fin])
        struct.pack_into("<I", res, pos, fin)
        struct.pack_into("<II", res, 16, struct.unpack_from("<I", d, 16)[0] + 1, total + 1)
        cab = struct.pack("<IIhhHHHB", fin + 32 + len(pcx), len(pcx), 0, 0, *par, 0, 0)
        return bytes(res + cab.ljust(32, b"\0") + pcx)
    s_pos, s_num, _, _, l_pos, l_largo, t_pos, t_largo = struct.unpack_from("<8I", d, 36)
    png = _png(ancho, alto, 2, rgb)
    datos = struct.pack("<I", len(rgb)) + png
    en_t = 0 < t_pos <= len(d)
    base = t_pos if en_t else l_pos
    res = bytearray(d) + datos
    nueva = struct.pack("<HHHHhhHBBIIHH", *par, ancho, alto, 0, 0, 0, 11, 24, len(d) - base, len(datos), 0, int(en_t))
    fin_datos, tabla = len(res), len(res)
    res += d[s_pos:s_pos + 28 * s_num] + nueva
    struct.pack_into("<II", res, 36, tabla, s_num + 1)
    struct.pack_into("<I", res, 64 if en_t else 56, fin_datos - base)
    return bytes(res)


# ---------------------------------------------------------------- songs
# es_audio() looks inside a file, because downloads are sometimes web pages named .mp3. pausar_propia() is what
# makes extra music always play.

def _trama_mp3(d, i):
    """Return the length of the MP3 frame that starts at i, or 0 if there is none."""
    if i + 4 > len(d) or d[i] != 0xFF or d[i + 1] & 0xE6 != 0xE2 or d[i + 1] & 0x18 == 8:
        return 0
    v1, rate, hz = d[i + 1] & 0x18 == 0x18, d[i + 2] >> 4, d[i + 2] >> 2 & 3
    if rate in (0, 15) or hz == 3:
        return 0
    kbps = ((32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320) if v1 else
            (8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160))[rate - 1]
    frec = (44100, 48000, 32000)[hz] >> {0x18: 0, 0x10: 1, 0: 2}[d[i + 1] & 0x18]
    return (144 if v1 else 72) * kbps * 1000 // frec + (d[i + 2] >> 1 & 1)


def es_audio(p):
    """Tell whether a file really holds the audio its extension claims."""
    ext = p.suffix.lower()
    with open(p, "rb") as f:
        d = f.read(2048)
        if ext == ".mp3":
            ini = 0
            while d[:3] == b"ID3" and len(d) >= 10:  # tags and cover come before the sound
                ini += 10 + sum((b & 127) << 7 * (3 - n) for n, b in enumerate(d[6:10])) + 10 * (d[5] >> 4 & 1)
                f.seek(ini)
                d = f.read(2048)
            f.seek(ini)
            d = f.read(1 << 17)
            i = d.find(b"\xff")
            while i >= 0:
                j = i
                for _ in range(3):  # three frames in a row: not a coincidence
                    largo = _trama_mp3(d, j)
                    if not largo:
                        break
                    j += largo
                else:
                    return True
                i = d.find(b"\xff", i + 1)
            return False
    if ext == ".wav":
        return d[:4] == b"RIFF" and d[8:12] == b"WAVE"
    inicio = {".ogg": b"OggS", ".flac": b"fLaC", ".mid": b"MThd", ".midi": b"MThd", ".it": b"IMPM",
              ".xm": b"Extended Module"}.get(ext)
    if inicio:
        return d.startswith(inicio)
    return d[44:48] == b"SCRM" if ext == ".s3m" else len(d) > 1084 and not d.lstrip().startswith(b"<")


PAUSADA = b";sin musica propia: "
NOMBRE_MALO = re.compile(r"[,;#]")  # the game cannot read a song with these in its name
CLAVE_MUSICA = re.compile(r"(^|\.)(bgm|bgmusic|music)$")  # parameters that name songs


def pausar_propia(datos, pausar):
    """Disable (or enable again) the settings of a stage's own, empty music.

    The game draws lots between the stage's own music and the extra one, and even an empty or volume line counts as
    a song. Without this, the extra music only plays sometimes.
    """
    lineas, dentro = datos.splitlines(keepends=True), False
    for i, l in enumerate(lineas):
        sec = nombre_seccion(texto(l))
        if sec is not None:
            dentro = sec == "music"
        elif l.startswith(PAUSADA):
            if not pausar:
                lineas[i] = l[len(PAUSADA):]
        elif pausar and dentro and re.match(rb"\s*(bg[a-z]*|music)(\.[a-z]+)?\s*=", l, re.I):
            lineas[i] = PAUSADA + l
    return b"".join(lineas)


# ---------------------------------------------------------------- archives
# Extraction of .zip, .7z and .rar into temporary folders. Their contents are untrusted: nothing may end up
# outside the folder, and NO_COPIAR lists what is never installed.

COMPRIMIDOS = {".zip", ".7z", ".rar"}
DOCUMENTOS = {".txt", ".md", ".htm", ".html", ".pdf", ".doc", ".docx", ".rtf", ".nfo"}  # never make a difference
EDITABLES = (".def", ".cns", ".const", ".st")  # files of a character where the manager changes something
NO_COPIAR = {".exe", ".bat", ".com", ".scr", ".pif", ".vbs", ".js", ".ps1", ".lnk", ".msi", ".dll", ".url"}


def limpiar_nombre(s, prohibidos=r'<>:"/\|?*,;#='):
    """Return a file or folder name that both Windows and the game accept."""
    s = re.sub(rf"[{re.escape(prohibidos)}\x00-\x1f]", " ", s)
    return re.sub(r"\s+", " ", s).strip(" .")


class ErrorDanado(ErrorGestor):
    """An archive that is cut short or broken, but may still hold usable files."""


class ErrorClave(ErrorGestor):
    """An archive that needs a password, or a different one from the one given."""


def descomprimir(ruta, destino, parcial=False, clave=""):
    """Extract a .zip, .7z or .rar file into an empty folder.

    Anything that would point outside that folder is deleted. A damaged archive raises ErrorDanado, unless 'parcial'
    asks for the files that can be read; those that come out broken are deleted. If 'clave' doesn't open it,
    ErrorClave is raised, and the folder may hold useless files.
    """
    with open(ruta, "rb") as f:
        firma = f.read(512)
    if firma.lstrip()[:1] == b"<":
        raise ErrorGestor(tr("{} no es un archivo comprimido, es una página web. Vuelve a descargarlo.", ruta.name))
    hecho = False
    falta = ErrorClave(tr("{} tiene contraseña.", ruta.name))
    if firma[:2] == b"PK":
        try:
            with zipfile.ZipFile(ruta) as z:
                protegido = any(x.flag_bits & 1 for x in z.infolist())
                if not protegido:
                    z.extractall(destino)
                    hecho = True
        except NotImplementedError:  # compression method unknown to Python
            pass
        except (RuntimeError, zipfile.BadZipFile, zlib.error, EOFError, ValueError):
            raise ErrorGestor(tr("No se puede abrir {}: está dañado.", ruta.name)) from None
        if not hecho and protegido and not clave:
            raise falta
    elif firma[:4] not in (b"Rar!", b"7z\xbc\xaf"):
        raise ErrorGestor(tr("No se puede abrir {}: está dañado o no es un comprimido.", ruta.name))
    if not hecho:
        sitios = [shutil.which("7z")] + [os.path.join(os.environ.get(v, ""), "7-Zip", "7z.exe")
                                         for v in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)")]
        siete = next((s for s in sitios if s and os.path.isfile(s)), None)
        tar = os.path.join(os.environ.get("SystemRoot", ""), "System32", "tar.exe")
        if siete:
            # Without -p it reads the password from its input, where other programs can't see it
            orden = [siete, "x", "-y", *([] if clave else ["-p"]), "-bd", "-sccUTF-8", f"-o{destino}", "--", str(ruta)]
        elif os.path.isfile(tar):
            orden = [tar, "-xf", str(ruta), *(["--passphrase", clave] if clave else []), "-C", str(destino)]
        else:
            raise ErrorGestor(tr("Para abrir {} hace falta tener instalado 7-Zip.", ruta.name))
        r = subprocess.run(orden, input=f"{clave}\n".encode(), capture_output=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        salida = (r.stdout + r.stderr).decode("utf-8", "replace")
        if r.returncode and ("Wrong password" if siete else "Incorrect passphrase") in salida:
            raise falta
        if r.returncode and siete:
            # Each broken file is named in a line like "ERROR: Data Error : folder/file"
            rotos = re.findall(r"(?m)^ERROR: .*? : (.+?)\r?$", salida)
            if not parcial or not any(p.is_file() for p in destino.rglob("*")):
                raise ErrorDanado(tr("{} está dañado o le falta una parte. Vuelve a descargarlo.", ruta.name))
            for x in rotos:
                if (destino / x).is_file():
                    (destino / x).unlink()
        elif r.returncode and "encrypt" in salida.lower():
            raise ErrorGestor(tr("{} tiene contraseña, y para abrirlo hace falta tener instalado 7-Zip.", ruta.name))
        elif r.returncode:
            raise ErrorGestor(tr("No se puede abrir {}: está dañado o tiene contraseña.", ruta.name) + "\n\n"
                              + tr("Con 7-Zip instalado se abren más formatos."))
    # Nothing extracted may point outside the folder
    base = destino.resolve()
    for p in list(destino.rglob("*")):
        if p.is_symlink() or not p.resolve().is_relative_to(base):
            p.unlink(missing_ok=True)


def abrir_comprimido(ruta, destino, parcial=False, claves=None, pedir=None):
    """Extract an archive into an empty folder, asking for its password if it has one.

    'claves' are the passwords already known, tried before asking; the one that works is added to them. 'pedir' is
    called with the file name and whether the last one was wrong; it returns another, or raises ErrorGestor to give up.
    """
    claves = [] if claves is None else claves

    def probar(varias):
        """Try some passwords, leaving the folder empty after each that fails, and return whether one worked."""
        for clave in varias:
            try:
                descomprimir(ruta, destino, parcial, clave)
            except ErrorClave:
                for p in list(destino.iterdir()):
                    shutil.rmtree(p) if p.is_dir() else p.unlink()
                continue
            if clave and clave not in claves:
                claves.append(clave)
            return True
        return False
    hecho, mala = probar(["", *claves]), False
    while not hecho:
        if not pedir:
            raise ErrorClave(tr("{} tiene contraseña.", ruta.name))
        clave = pedir(ruta.name, mala)
        # Pasting often adds a space at the end
        hecho, mala = probar([x for x in dict.fromkeys((clave, clave.strip())) if x]), True


def extraer(rutas, destino, sirve, parcial=False, claves=None, pedir=None):
    """Extract several archives, each into its own folder, and return the folders.

    If an archive only holds other archives, those are extracted too. 'sirve' tells whether a file is of the kind
    being looked for, 'parcial' is explained in descomprimir(), and 'claves' and 'pedir' in abrir_comprimido().
    """
    claves = [] if claves is None else claves
    carpetas = []
    for i, ruta in enumerate(rutas):
        c = destino / str(i) / (limpiar_nombre(ruta.stem) or "x")
        c.mkdir(parents=True)
        abrir_comprimido(ruta, c, parcial, claves, pedir)
        if not any(sirve(p) for p in c.rglob("*")):
            for p in [p for p in c.rglob("*") if p.suffix.lower() in COMPRIMIDOS and p.is_file()]:
                d = p.with_name(p.stem + "~")
                d.mkdir()
                abrir_comprimido(p, d, False, claves, pedir)
        carpetas.append(c)
    return carpetas


def tamano(n):
    """Return a size in bytes as a short readable text."""
    return f"{n / 1024 ** 2:.1f} MB" if n >= 100 * 1024 else f"{n / 1024:.0f} KB"


def cuerpo_audio(p):
    """Return (start, length) of the sound in a file, leaving out the title and cover tags of an .mp3."""
    fin = p.stat().st_size
    if p.suffix.lower() != ".mp3":
        return 0, fin
    ini = 0
    with open(p, "rb") as f:
        d = f.read(10)
        while d[:3] == b"ID3" and len(d) == 10:
            ini += 10 + sum((b & 127) << 7 * (3 - n) for n, b in enumerate(d[6:])) + 10 * (d[5] >> 4 & 1)
            f.seek(ini)
            d = f.read(10)
        if fin - ini > 128:
            f.seek(fin - 128)
            if f.read(3) == b"TAG":
                fin -= 128
    return ini, max(0, fin - ini)


def mismas_canciones(rutas):
    """Return the groups of files, in the given order, that hold exactly the same sound."""
    por_largo, grupos = {}, {}
    for p in rutas:
        ini, largo = cuerpo_audio(p)
        if largo:
            por_largo.setdefault((p.suffix.lower(), largo), []).append((p, ini))
    for k, suyas in por_largo.items():
        if len(suyas) > 1:  # only these need to be read whole
            for p, ini in suyas:
                with open(p, "rb") as f:
                    f.seek(ini)
                    huella = hashlib.sha256(f.read(k[1])).digest()
                grupos.setdefault((k, huella), []).append(p)
    return [g for g in grupos.values() if len(g) > 1]


def huella_sff(d):
    """Return a hash of the drawings in an .sff, leaving out group 9000, where previews are kept.

    So a stage is still recognised after adding a preview to it.
    """
    h = hashlib.sha256()
    try:
        if d[15] == 1:
            total, pos = struct.unpack_from("<I", d, 20)[0], struct.unpack_from("<I", d, 24)[0]
            for _ in range(total):
                sig, largo, *resto = struct.unpack_from("<IIhhHHHB", d, pos)
                fin = sig if pos + 32 < sig <= len(d) else min(len(d), pos + 32 + largo)
                if resto[2] != 9000:
                    h.update(repr(resto).encode() + d[pos + 32:fin])
                if sig <= pos:
                    break
                pos = sig
        else:
            s_pos, s_num, p_pos, p_num, l_pos, _, t_pos, _ = struct.unpack_from("<8I", d, 36)
            for i in range(s_num):
                *resto, pos, largo, pal, marcas = struct.unpack_from("<HHHHhhHBBIIHH", d, s_pos + 28 * i)
                if resto[0] != 9000:
                    ini = (t_pos if marcas & 1 else l_pos) + pos
                    h.update(repr((resto, pal)).encode() + d[ini:ini + largo])
            for i in range(p_num):
                *resto, pos, largo = struct.unpack_from("<HHHHII", d, p_pos + 16 * i)
                h.update(repr(resto).encode() + d[l_pos + pos:l_pos + pos + largo])
    except (struct.error, IndexError):
        return hashlib.sha256(d).digest()
    return h.digest()


def iguales(a, b):
    """Tell whether two files have the same content."""
    return a.stat().st_size == b.stat().st_size and a.read_bytes() == b.read_bytes()


# ---------------------------------------------------------------- plugins
# The game calls them modules: Lua code, with or without states (.zss) and pictures. Each one is a folder in
# external/mods, or a loose .lua there.

def rutas_plugin(t):
    """Return the paths inside external/mods that a text names, normalised and without that folder."""
    hay = re.findall(r"""external[/\\]+mods[/\\]+([^"'<>|:*?,;()\[\]\r\n]+)""", t, re.I)
    return [norm(x) for x in hay + re.findall(r"external\.mods\.(\w+)", t, re.I)]


def leer_codigo(archivos):
    """Return the text of the files of a plugin that can name others: code and settings."""
    return "\n".join(texto(p.read_bytes()) for p in archivos if p.suffix.lower() in (
        ".lua", ".zss", ".cns", ".st", ".def", ".ini", ".json"))


def peligros(codigo):
    """Return the orders in some Lua code that can reach other things in the computer."""
    return sorted({re.sub(r"\s", "", x) for x in re.findall(
        r"\b(?:os\s*\.\s*(?:execute|remove|rename)|io\s*\.\s*popen|package\s*\.\s*loadlib)\b", codigo)})


def leeme(archivos):
    """Return the file with the author's instructions, or None."""
    notas = [p for p in archivos if p.suffix.lower() in (".txt", ".md")]
    return next((p for p in notas if re.search(r"read.?me|l[eé]+me|instru|install", p.stem, re.I)),
                notas[0] if len(notas) == 1 else None)


# ---------------------------------------------------------------- versions of the game
# The releases, and which files are the original ones, are asked to GitHub. Nothing about the user is sent.

def version_de(datos):
    """Return (commit, date as YYYYMMDD) of an Ikemen_GO.exe, or (None, None) if it doesn't say."""
    commit = re.search(rb"vcs\.revision=([0-9a-f]{40})", datos)
    fecha = re.search(rb"vcs\.time=(\d{4})-(\d\d)-(\d\d)", datos)
    return (commit[1].decode(), b"".join(fecha.groups()).decode()) if commit and fecha else (None, None)


def slots_viejos(lua):
    """Tell from main.lua whether that version of the game writes the slots as v1.0.0."""
    return b"slot%s*=%s*{" in lua


def nombre_git(datos):
    """Return the name git gives to the contents of a file."""
    return hashlib.sha1(b"blob %d\0" % len(datos) + datos).hexdigest()


def huellas(datos):
    """Return the names a file can have in git: as it is, and with the line endings it uses inside."""
    return {nombre_git(datos), nombre_git(datos.replace(b"\r\n", b"\n"))}


def nombre_version(x):
    """Return the name of a version to show it: nightlies need their date, as they are all called the same."""
    if not x["commit"]:
        return tr("versión desconocida")
    fecha = "{2}/{1}/{0}".format(x["fecha"][:4], x["fecha"][4:6], x["fecha"][6:])
    return tr("nightly del {}", fecha) if x["nombre"] == "nightly" else x["nombre"]


def bloque(ruta, rutas):
    """Return the part of the game a file belongs to; its files only work together, so they are changed all or none.

    'rutas' are the files of that version, needed to recognise the folders of screenpacks.
    """
    p = ruta.split("/")
    if len(p) > 2 and (p[0] == "chars" or p[0] == "data" and f"data/{p[1]}/system.def" in rutas):
        return "/".join(p[:2])
    if p[0] == "stages" and len(p) > 1:
        return "stages/" + p[1].split(".")[0]
    return "data" if p[0] == "font" else p[0]


class NoEsta(ErrorGestor):
    """What was asked for is not on GitHub."""


def pedir(url, metodo="GET"):
    """Ask for an address of GitHub and return the response, or raise ErrorGestor saying why it can't be."""
    try:
        return urllib.request.urlopen(urllib.request.Request(
            url, method=metodo, headers={"User-Agent": "gestor-ikemen-go"}), timeout=20)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise NoEsta(tr("GitHub ha respondido con un error ({}).", e.code)) from None
        raise ErrorGestor(tr("GitHub no admite más consultas por ahora. Prueba dentro de una hora.")
                          if e.code in (403, 429) else tr("GitHub ha respondido con un error ({}).", e.code)) from None
    except (OSError, http.client.HTTPException):
        raise ErrorGestor(tr("No se puede conectar con GitHub. Comprueba tu conexión a internet.")) from None


def consultar(ruta):
    """Return the answer of GitHub's API about a repository, already parsed."""
    try:
        with pedir("https://api.github.com/repos/" + ruta) as f:
            return json.loads(f.read())
    except (OSError, ValueError, http.client.HTTPException):
        raise ErrorGestor(tr("No se puede conectar con GitHub. Comprueba tu conexión a internet.")) from None


def versiones_publicadas():
    """Return the versions on GitHub that the manager can install, newest first.

    Each one is a dict with name, commit, date, address, size and SHA-256 of its file, and its web page. Those before
    v1.0.0 are left out: their settings and their screenpacks are of another kind.
    """
    commits = {x["name"]: x["commit"]["sha"] for x in consultar(f"{PROYECTO}/tags?per_page=100")}
    res = []
    for x in consultar(f"{PROYECTO}/releases?per_page=50"):
        nombre, m = x["tag_name"], re.match(r"v(\d+)\.", x["tag_name"])
        zips = [a for a in x["assets"] if a["name"].endswith("windows.zip")
                and (a.get("digest") or "").startswith("sha256:")]
        if zips and nombre in commits and (nombre == "nightly" or m and int(m[1]) >= 1):
            a = zips[0]
            res.append({"nombre": nombre, "commit": commits[nombre], "fecha": x["published_at"][:10].replace("-", ""),
                        "url": a["browser_download_url"], "archivo": a["name"], "bytes": a["size"],
                        "sha256": a["digest"][7:], "web": x["html_url"]})
    return sorted(res, key=lambda x: x["fecha"], reverse=True)


def novedades(de, a):
    """Return (changes it adds, changes it lacks, [what's new], [what's fixed]) of a commit compared to another."""
    d = consultar(f"{PROYECTO}/compare/{de}...{a}?per_page=100")
    listas = {"feat": [], "fix": []}
    for x in d["commits"] + [y for n in range(2, min(5, -(-d["ahead_by"] // 100)) + 1)
                             for y in consultar(f"{PROYECTO}/compare/{de}...{a}?per_page=100&page={n}")["commits"]]:
        m = re.match(r"(feat|fix)(?:\((.*?)\))?!?:\s*(.+)", x["commit"]["message"])
        if m and (m[2] or "").lower() not in ("web", "android", "ios", "macos", "linux"):
            listas[m[1]].insert(0, m[3])
    return d["ahead_by"], d["behind_by"], listas["feat"], listas["fix"]


# ---------------------------------------------------------------- disk
# Gestor is the only class that reads and writes the game folder, and it knows nothing about the window. Every
# write goes through _guardar(), _guardar_varios() or instalar(), which keep what deshacer() needs.

# ---------------------------------------------------------------- screenpacks
# A screenpack (the engine calls it "motif") is a system.def with its pictures, fonts and life bars. These
# functions only work on values; Gestor reads and writes the files.

def ocupa(nodo):
    """Tell whether an entry or slot of [Characters] takes up a cell on the select screen."""
    return nodo.activa and not (isinstance(nodo, Entrada) and nodo.leer("exclude") == "1")


def rejilla(si):
    """Return (rows, columns, {(column, row) that is skipped}) from the values of [Select Info]."""
    filas, columnas = max(1, entero(si.get("rows")) or 2), max(1, entero(si.get("columns")) or 5)
    saltar = {(int(m[1]), int(m[2])) for k, v in si.items()
              for m in [re.fullmatch(r"cell\.(\d+)-(\d+)\.skip", k)] if m and v.strip() == "1"}
    saltar = {c for c in saltar if c[0] < columnas and c[1] < filas}
    return filas, columnas, set() if len(saltar) >= filas * columnas else saltar


def huecos_de_lista(datos, si):
    """Return the cells {(column, row)} that a screenpack's own select.def leaves empty on purpose.

    Authors fill the cells behind the big portraits with names that are not characters, such as 'empty', '-/' or
    '== BLANK. PORTRAIT AREA =='. Those at the end of the list don't count: they are just room for more characters. If
    the system.def already says which cells are skipped, be it the author or the manager, there is nothing to work out.
    """
    filas, columnas, saltar = rejilla(si)
    if saltar:
        return set()
    nombres = [(n.entradas()[0] if isinstance(n, Slot) else n).decl.strip().lower()
               for n in SelectDef(datos).visibles("characters") if ocupa(n)]
    veces = Counter(nombres)
    vacias = [x in ("dummyslot", "skipslot") or veces[x] > 1 and bool(NOMBRE_HUECO.fullmatch(x)) for x in nombres]
    while vacias and vacias[-1]:
        vacias.pop()
    celdas = ((c, f) for f in range(filas) for c in range(columnas))
    return {celda for celda, vacia in zip(celdas, vacias) if vacia}


def filas_vistas(si, alto):
    """Return how many rows of the grid can be seen on a screen of the given height; some screenpacks have more."""
    alto_celda, sep = _dos(si.get("cell.size"), 27, 27)[1], (_numeros(si.get("cell.spacing")) or [2])[:2][-1]
    y = _dos(si.get("pos"), 90, 170)[1] + alto_celda / 2
    return max(1, sum(y + f * (alto_celda + sep) < alto for f in range(rejilla(si)[0])))


def poner_claves(datos, seccion, valores):
    """Return a .def or .ini with some values of a section changed; every other byte stays the same.

    'valores' is {lowercase key: new value, or None to remove its line}. As in the engine, the first line with a
    key is the one that counts. Keys that are missing are added at the top of the section.
    """
    lineas, faltan, actual, cabecera, salida = datos.splitlines(keepends=True), dict(valores), None, None, []
    for cruda in lineas:
        linea = cruda.decode("latin-1")  # one character per byte, whatever the real encoding is
        sec = nombre_seccion(linea.removeprefix("\xef\xbb\xbf"))
        if sec is not None:
            actual = sec
            if sec == seccion and cabecera is None:
                cabecera = len(salida) + 1
        elif actual == seccion:
            m = re.match(r"(\s*([^=;]+?)\s*=[ \t]*)([^;\r\n]*?)([ \t]*(?:;[^\r\n]*)?[\r\n]*)$", linea, re.S)
            k = m and m[2].lower()
            if k in faltan:
                v = faltan.pop(k)
                if v is None:
                    continue
                cruda = (m[1] + v.encode("utf-8").decode("latin-1") + m[4]).encode("latin-1")
        salida.append(cruda)
    faltan = {k: v for k, v in faltan.items() if v is not None}
    if faltan:
        eol = b"\r\n" if b"\r\n" in datos else b"\n"
        if cabecera is None:
            if salida and not salida[-1].endswith((b"\n", b"\r")):
                salida[-1] += eol
            salida.append(b"[" + seccion.encode() + b"]" + eol)
            cabecera = len(salida)
        elif not salida[cabecera - 1].endswith((b"\n", b"\r")):
            salida[cabecera - 1] += eol
        salida[cabecera:cabecera] = [f"{k} = {v}".encode("utf-8") + eol for k, v in faltan.items()]
    return b"".join(salida)


def claves_huecos(huecos):
    """Return the [Select Info] values that make the game skip some cells."""
    return {f"cell.{c}-{f}.skip": "1" for f, c in sorted((f, c) for c, f in huecos)}


def parrilla_para(si, pantalla, cuantos):
    """Work out a grid with smaller cells that takes up the same space and holds more characters.

    'si' are the values of [Select Info] and 'pantalla' the (width, height) of the screenpack's screen. Returns
    (rows, columns, {key: value to write}), or None if it can't be done or the cells would be too small to see.
    """
    filas, (_, columnas, saltar) = filas_vistas(si, pantalla[1]), rejilla(si)
    cw, ch = _dos(si.get("cell.size"), 27, 27)
    sep = _numeros(si.get("cell.spacing")) or [2.0]
    sx, sy = sep[0], sep[:2][-1]
    if cw < 2 or ch < 2 or any(re.match(r"cell\.[\d*]+-[\d*]+\.(?!skip$)", k) for k in si):
        return None  # a list instead of a grid, or cells placed one by one
    total_w, total_h = columnas * (cw + sx), filas * (ch + sy)

    def tapadas(cols, fils, w, h, f):
        """Return the cells of the new grid that fall on a skipped cell of the old one."""
        def toca(i, lado, sep, paso):
            """Return which old columns (or rows) a new one covers, leaving out a thin edge."""
            a = i * (lado + sep * f)
            return range(int((a + lado * .15) / paso), int((a + lado * .85) / paso) + 1)
        return {(c, y) for y in range(fils) for c in range(cols) if saltar and any(
            (i, j) in saltar for i in toca(c, w, sx, cw + sx) for j in toca(y, h, sy, ch + sy))}
    for w in range(int(cw) - 1, 0, -1):
        if w * 1280 / pantalla[0] < 12:
            return None
        f = w / cw
        h = max(1, round(ch * f))
        cols, fils = int(total_w / (w + sx * f) + 1e-6), int(total_h / (h + sy * f) + 1e-6)
        huecos = tapadas(cols, fils, w, h, f) if cols * fils >= cuantos else set()
        if cols * fils - len(huecos) >= cuantos:
            break
    else:
        return None

    def por(k, defecto=""):
        """Return the numbers of a setting multiplied by the reduction."""
        return ", ".join(f"{round(n * f, 4):g}" for n in _numeros(si.get(k) or defecto))
    claves = {"rows": str(fils), "columns": str(cols), "cell.size": f"{w}, {h}",
              "cell.spacing": f"{round(sx * f, 3):g}, {round(sy * f, 3):g}",
              **{k: None for k in si if re.fullmatch(r"cell\.\d+-\d+\.skip", k)}, **claves_huecos(huecos)}
    for k in [k for k in si if re.fullmatch(r"p\d+\.cursor\.startcell", k)]:  # 'row, column' where a cursor starts
        y, x = _dos(si[k], 0, 0)
        y, x = y * (ch + sy) / (h + sy * f), x * (cw + sx) / (w + sx * f)
        libres = [(r, c) for r in range(fils) for c in range(cols) if (c, r) not in huecos]
        claves[k] = "{},{}".format(*min(libres, key=lambda p: (p[0] - y) ** 2 + (p[1] - x) ** 2))
    partes = ["portrait", "cell.bg", "cell.random"]
    partes += [f"p{n}.cursor.{e}" for n in range(1, 9) for e in ("active", "done")
               if n < 3 or any(k.startswith(f"p{n}.cursor.{e}") for k in si)]
    for p in partes:
        claves[p + ".scale"] = por(p + ".scale", "1, 1")
        if _numeros(si.get(p + ".offset")):
            claves[p + ".offset"] = por(p + ".offset")
    return fils, cols, claves


def leer_colocacion(modelo):
    """Return how the characters are placed: one list of paths per cell, in order."""
    return [[e.decl for e in (n.entradas() if isinstance(n, Slot) else [n])] for n in modelo.visibles("characters")
            if isinstance(n, (Slot, Entrada))]


def poner_colocacion(modelo, guardada):
    """Place the characters as in a list from leer_colocacion().

    Those not in the list go at the end, before a closing 'randomselect'; those that are gone are left out. Only
    their place changes, never their settings nor whether they are enabled.
    """
    nodos = modelo.nodos("characters")
    visibles = [n for n in nodos if not isinstance(n, Texto)]
    libres, de_slot = {}, {}
    for n in visibles:
        for e in (n.entradas() if isinstance(n, Slot) else [n]):
            libres.setdefault(norm(e.decl), []).append(e)
            if isinstance(n, Slot):
                de_slot[id(e)] = n
    orden, notas = [], {id(n): [h for h in n.hijos if isinstance(h, Texto)] for n in visibles if isinstance(n, Slot)}

    def casilla(entradas):
        """Add a cell with some entries, reusing their slot if it already holds just those."""
        viejo = de_slot.get(id(entradas[0]))
        if viejo and [id(e) for e in viejo.entradas()] == [id(e) for e in entradas]:
            notas.pop(id(viejo), None)
            orden.append(viejo)
            return
        if len(entradas) == 1:
            entradas[0].sangria = ""
            orden.append(entradas[0])
            return
        slot = Slot("", "", modelo.eol)
        slot.hijos = (notas.pop(id(viejo), []) if viejo else []) + entradas
        for e in entradas:
            e.sangria = "    "
        orden.append(slot)
    for nombres in guardada:
        suyas = [libres[norm(x)].pop(0) for x in nombres if libres.get(norm(x))]
        if suyas:
            casilla(suyas)
    quedan = {id(e) for x in libres.values() for e in x}
    corte = len(orden)
    while corte and isinstance(orden[corte - 1], Entrada) and orden[corte - 1].especial:
        corte -= 1
    final = orden[corte:]
    del orden[corte:]
    for n in visibles:
        nuevas = [e for e in (n.entradas() if isinstance(n, Slot) else [n]) if id(e) in quedan]
        if nuevas:
            casilla(nuevas)
    orden += final + [x for sueltas in notas.values() for x in sueltas]  # no comment is lost
    # Comments between characters stay where they are; the characters are dealt out among the gaps
    salida, ultimo = [], 0
    for n in nodos:
        if isinstance(n, Texto):
            salida.append(n)
        elif orden:
            salida.append(orden.pop(0))
            ultimo = len(salida)
    salida[ultimo:ultimo] = orden
    nodos[:] = salida


def agrupar_para(modelo, casillas):
    """Group characters in slots until they fit in a number of cells, keeping their order.

    Characters that share a folder go together first. If that is not enough, neighbours are joined: the first cells
    get as few characters as possible and the last ones, one more.
    """
    def sueltos():
        """Return the nodes that take up a cell and can go in a slot."""
        return [n for n in modelo.visibles("characters")
                if ocupa(n) and not (isinstance(n, Entrada) and n.especial)]
    fijos = sum(ocupa(n) for n in modelo.visibles("characters")) - len(sueltos())
    casillas -= fijos
    if casillas < 1:
        raise ErrorGestor(tr("No hay casillas suficientes para agrupar a los personajes."))
    sobran, carpetas = len(sueltos()) - casillas, {}
    for n in sueltos():
        if sobran < 1:
            return
        decl = (n.entradas()[0] if isinstance(n, Slot) else n).decl
        k = norm(decl).removeprefix("chars/").split("/")[0]
        if "/" in norm(decl).removeprefix("chars/") and k in carpetas:
            modelo.juntar("characters", n, carpetas[k])
            sobran -= 1
        else:
            carpetas[k] = n if isinstance(n, Entrada) else n.entradas()[0]
    nodos = sueltos()
    if len(nodos) <= casillas:
        return
    base, resto = divmod(len(nodos), casillas)
    i = 0
    for c in range(casillas):
        grupo = nodos[i:i + base + (c >= casillas - resto)]
        i += len(grupo)
        primero = grupo[0].entradas()[0] if isinstance(grupo[0], Slot) else grupo[0]
        for n in grupo[1:]:
            modelo.juntar("characters", n, primero)


class Gestor:
    """Everything the manager does on disk, independent of the window."""

    def __init__(self, raiz):
        """Open an Ikemen GO folder; raise ErrorGestor if it has no select.def."""
        self.raiz = Path(raiz)
        self.select = self.raiz / "data" / "select.def"
        if not self.select.is_file():
            raise ErrorGestor(tr("No encuentro {}\n\nEl gestor tiene que estar en la carpeta de Ikemen GO.",
                                 self.select))
        self._cache, self._imagenes = {}, {}
        self._version, self._oficiales = None, {}  # the second one holds what CONSULTAS does
        try:
            antes = json.loads((self.raiz / VERSIONES / CONSULTAS).read_text(encoding="utf-8"))
            self._oficiales = {k: v if isinstance(v, bool) else {n: set(h) for n, h in v.items()}
                               for k, v in antes.items()}
        except (OSError, ValueError, AttributeError, TypeError):
            pass  # not there yet, or damaged: it will be asked again
        self.recargar()
        self.escanear()

    def recargar(self):
        """Read select.def from disk again, dropping unsaved changes."""
        lua = self.raiz / "external" / "script" / "main.lua"
        self.modelo = SelectDef(self.select.read_bytes(), lua.is_file() and slots_viejos(lua.read_bytes()))

    def rel(self, ruta):
        """Return a path relative to the game folder, with forward slashes."""
        return Path(ruta).relative_to(self.raiz).as_posix()

    def _leer(self, ruta):
        """Return a parsed .def, cached until the file changes; {} if it cannot be read."""
        try:
            st = ruta.stat()
            marca = (st.st_mtime_ns, st.st_size)
            if self._cache.get(ruta, (None,))[0] != marca:
                self._cache[ruta] = (marca, leer_def(ruta.read_bytes()))
            return self._cache[ruta][1]
        except OSError:
            return {}

    def _leer_zip(self, ruta):
        """Return ({path/inside.def: contents}, names of all its files) for a zip."""
        try:
            marca = (ruta.stat().st_mtime_ns, ruta.stat().st_size)
            if self._cache.get(ruta, (None,))[0] != marca:
                defs, base = {}, self.rel(ruta)
                with zipfile.ZipFile(ruta) as z:
                    for i in z.infolist():
                        if i.filename.lower().endswith(".def") and i.file_size < 5_000_000:
                            defs[f"{base}/{i.filename}"] = leer_def(z.read(i))
                    nombres = {norm(f"{base}/{n}") for n in z.namelist()}
                self._cache[ruta] = (marca, (defs, nombres))
            return self._cache[ruta][1]
        except (OSError, zipfile.BadZipFile, RuntimeError, NotImplementedError):
            return {}, set()

    def _zip_de(self, ruta):
        """Return the zip that a path goes through, or None if it is a loose file."""
        corte = ruta.lower().find(".zip/")
        return self.raiz / ruta[:corte + 4] if corte >= 0 else None

    def _defs(self, carpeta, valido):
        """Return the valid .def files of a folder as (path, contents).

        Subfolders are only searched when the folder itself has none.
        """
        try:
            hijos = sorted(carpeta.iterdir(), key=lambda p: p.name.lower())
        except OSError:
            return []
        res = []
        for p in hijos:
            if p.suffix.lower() == ".def" and p.is_file():
                d = self._leer(p)
                if valido(d):
                    res.append((self.rel(p), d))
        if not res:
            for p in hijos:
                if p.is_dir():
                    res += self._defs(p, valido)
        return res

    def _defs_zip(self, ruta, valido):
        """Return the valid .def files inside a zip as (path, contents)."""
        return [(r, d) for r, d in self._leer_zip(ruta)[0].items() if valido(d)]

    def escanear(self):
        """Read the characters, stages and songs that are on disk."""
        self._vistos = {}  # lookups since the last scan
        self.motif = self._leer_motif()
        self.chars_disco, self.stages_disco = [], []
        activo = norm(self.ruta_motif())
        self.packs_disco = [(r, self._leer(p)) for p in sorted((self.raiz / "data").rglob("*.def"))
                            for r in [self.rel(p)] if p.name.lower() == "system.def" or norm(r) == activo]
        base = self.raiz / "chars"
        for p in sorted(base.iterdir(), key=lambda p: p.name.lower()) if base.is_dir() else []:
            if p.is_dir():
                self.chars_disco.append(self._defs(p, es_personaje))
            elif p.suffix.lower() == ".zip":
                self.chars_disco.append(self._defs_zip(p, es_personaje))
        for carpeta, dirs, ficheros in os.walk(self.raiz / "stages"):
            dirs.sort(key=str.lower)
            for f in sorted(ficheros, key=str.lower):
                p = Path(carpeta) / f
                if p.suffix.lower() == ".def":
                    d = self._leer(p)
                    self.stages_disco += [(self.rel(p), d)] if es_stage(d) else []
                elif p.suffix.lower() == ".zip":
                    self.stages_disco += self._defs_zip(p, es_stage)
        self.canciones = sorted((self.rel(p) for p in (self.raiz / "sound").rglob("*")
                                 if p.suffix.lower() in AUDIO and p.is_file()), key=str.lower)
        self.canciones_malas = {c: m for c in self.canciones for m in [self.fallo_cancion(self.raiz / c)] if m}
        self.canciones_bien = [c for c in self.canciones if c not in self.canciones_malas]

    # ---- images
    # Results are kept in _imagenes, with the file's date and size in the key, so a changed file is read again.

    def ruta_motif(self):
        """Return the system.def the game uses, found the way the engine does."""
        v = self._leer(self.raiz / "save" / "config.ini").get("config", {}).get("motif", "")
        v = v.strip('" ').replace("\\", "/") or "data/system.def"
        opciones = ([v, f"data/{v}"] if v.lower().endswith(".def") else []) + [f"data/{v}/system.def"]
        return next((os.path.normpath(r).replace("\\", "/") for r in opciones if (self.raiz / r).is_file()), v)

    def _leer_motif(self):
        """Read the grid size, skipped cells and icons of the active screenpack."""
        ruta = self.ruta_motif()
        d = self._leer(self.raiz / ruta)
        si, sff = d.get("select info", {}), d.get("files", {}).get("spr", "")

        def par(k):
            """Return a 'group, number' setting as a tuple, or None if it is not valid."""
            n = [entero(x) for x in si.get(k, "").split(",")]
            return tuple(n) if len(n) == 2 and None not in n and n[0] >= 0 else None
        filas, columnas, saltar = rejilla(si)
        return {"filas": filas, "columnas": columnas, "saltar": saltar,
                "retrato": par("portrait.spr") or (9000, 0),
                "vista": par("stage.portrait.spr") or (9000, 1),
                "fondo": self._sprite(ruta, sff, (par("cell.bg.spr"),)) if par("cell.bg.spr") else None,
                "azar": self._sprite(ruta, sff, (par("cell.random.spr"),)) if par("cell.random.spr") else None}

    def _sprite(self, ruta_def, nombre, pedidos, fondo=False):
        """Return a sprite of the .sff a .def points to as PNG, or None. Results are cached."""
        nombre = nombre.strip('" ').replace("\\", "/")
        if not nombre:
            return None
        ruta_def = ruta_def.replace("\\", "/")
        carpeta, z = ruta_def.rsplit("/", 1)[0], self._zip_de(ruta_def)
        try:
            p = next((p for b in (carpeta, "", "data") for p in [self.raiz / b / nombre] if p.is_file()), None)
            archivo = p or z
            if not archivo:
                return None
            st = archivo.stat()
            k = (archivo, nombre, st.st_mtime_ns, st.st_size, pedidos, fondo)
            if k not in self._imagenes:
                self._imagenes[k] = None
                if p and st.st_size:
                    with open(p, "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as d:
                        self._imagenes[k] = sprite_png(d, pedidos, fondo)
                elif z and not p:
                    dentro = norm(os.path.normpath(f"{carpeta}/{nombre}"))
                    with zipfile.ZipFile(z) as f:
                        for n in f.namelist():
                            if norm(f"{self.rel(z)}/{n}") == dentro:
                                self._imagenes[k] = sprite_png(f.read(n), pedidos, fondo)
            return self._imagenes[k]
        except (OSError, ValueError, RuntimeError, NotImplementedError, zipfile.BadZipFile):
            return None

    def imagen(self, decl, base, pedidos, fondo=False):
        """Return the portrait of a character or the thumbnail of a stage as PNG, or None.

        With 'fondo', a stage without thumbnail gets one drawn from its layers.
        """
        ruta, d = self.localizar(decl, base)
        if not ruta:
            return None
        nombre = d.get("files", {}).get("sprite") or d.get("bgdef", {}).get("spr") or ""
        png = self._sprite(ruta, nombre, tuple(pedidos))
        if not png and fondo:
            vista = self.vista_previa(ruta, d)
            png = _png(*vista[:2], 2, vista[2]) if vista else self._sprite(ruta, nombre, tuple(pedidos), True)
        return png

    def _sff_de(self, ruta, d):
        """Return the path of a loose (not zipped) stage's .sff, or None."""
        nombre = d.get("bgdef", {}).get("spr", "").strip('" ').replace("\\", "/")
        if not nombre or self._zip_de(ruta):
            return None
        return next((p for b in (ruta.rsplit("/", 1)[0], "", "data")
                     for p in [self.raiz / b / nombre] if p.is_file()), None)

    def vista_previa(self, ruta, d):
        """Return the (width, height, RGB) preview drawn from a stage's layers, or None."""
        p = self._sff_de(ruta, d)
        try:
            if not p or not p.stat().st_size:
                return None
            f_def = self.raiz / ruta
            k = ("vista", ruta, f_def.stat().st_mtime_ns, p.stat().st_mtime_ns, p.stat().st_size)
            if k not in self._imagenes:
                self._imagenes[k] = None
                sff = p.read_bytes()
                if sff[:11] == b"ElecbyteSpr":
                    self._imagenes[k] = componer(f_def.read_bytes(), d, sff)
            return self._imagenes[k]
        except (OSError, struct.error, IndexError, ValueError, OverflowError, MemoryError):
            return None

    def stages_sin_vista(self):
        """Return the loose stages whose .sff lacks the thumbnail the screenpack asks for.

        Each one is (path, parsed .def).
        """
        res, vistos = [], set()
        for ruta, d in self.stages_disco:
            p = self._sff_de(ruta, d)
            if p and p.resolve() not in vistos and not self._sprite(ruta, d["bgdef"]["spr"], (self.motif["vista"],)):
                vistos.add(p.resolve())
                res.append((ruta, d))
        return res

    def guardar_vistas(self, elegidos):
        """Add the preview to the .sff of each chosen stage: all of them or none."""
        cambios, par = [], self.motif["vista"]
        for ruta, d in elegidos:
            vista, p = self.vista_previa(ruta, d), self._sff_de(ruta, d)
            if not vista or not p:
                raise ErrorGestor(tr("No se puede generar la vista previa de {}.", ruta))
            datos = p.read_bytes()
            nuevo = anadir_sprite(datos, par, *vista)
            if not sprite_png(nuevo, (par,)):
                raise ErrorGestor(tr("El archivo {} tiene un formato raro y no lo he tocado.", self.rel(p)))
            cambios.append((p, nuevo))
        nombres = ", ".join(titulo(d, Path(r).stem) for r, d in elegidos)
        self._guardar_varios(cambios, tr("Vistas previas de {} stages: {}", len(cambios), nombres))

    def resolver(self, decl, base):
        """Return the normalised relative paths that an entry may refer to."""
        d = norm(decl)
        if d.endswith(".zip"):
            tronco = d.rsplit("/", 1)[-1][:-4]
            opciones = [f"{d}/{tronco}.def", f"{d}/{tronco}/{tronco}.def"]
        elif d.endswith(".def"):
            opciones = [d]
        else:
            opciones = [f"{d}/{d.rsplit('/', 1)[-1]}.def", f"{d}.def"]
        return [o if o.startswith(base) else base + o for o in opciones] + opciones

    def localizar(self, decl, base):
        """Return (path, parsed .def) of an entry, or (None, {}) if it does not exist.

        The answer is remembered until the next scan.
        """
        if (decl, base) not in self._vistos:
            self._vistos[decl, base] = self._localizar(decl, base)
        return self._vistos[decl, base]

    def _localizar(self, decl, base):
        """Look for an entry on disk, without using what is remembered."""
        for o in self.resolver(decl, base):
            z = self._zip_de(o)
            if z:
                for r, d in self._leer_zip(z)[0].items():
                    if norm(r) == o:
                        return r, d
            elif (self.raiz / o).is_file():
                return o, self._leer(self.raiz / o)
        return None, {}

    def falta(self, ruta, d):
        """Return the essential files that are missing; with any missing, the game won't start."""
        if "files" in d:
            pedidos = [d["files"].get(k) for k in ("sprite", "anim", "cmd", "cns")]
        else:
            pedidos = [d.get("bgdef", {}).get("spr")]
            pedidos += [d.get(s, {}).get(k) for s in ("bgdef", "model") for k in ("model", "environment")]
        z = self._zip_de(ruta)
        en_zip = self._leer_zip(z)[1] if z else set()
        carpeta = ruta.rsplit("/", 1)[0]
        res = []
        for f in pedidos:
            f = (f or "").strip('" ').replace("\\", "/")
            if not f or f in res:
                continue
            en_carpeta = norm(os.path.normpath(f"{carpeta}/{f}"))
            if en_carpeta not in en_zip and not any(
                    (self.raiz / b / f).is_file() for b in (carpeta, "", "data")):
                res.append(f)
        return res

    def problema(self, entrada, seccion):
        """Return a warning about an entry already in select.def, or ''."""
        if entrada.especial:
            return ""
        k = ("problema", entrada.decl, seccion)
        if k not in self._vistos:
            self._vistos[k] = self._problema(entrada, seccion)
        return self._vistos[k]

    def _problema(self, entrada, seccion):
        """Check an entry on disk, without using what is remembered."""
        ruta, d = self.localizar(entrada.decl, "chars/" if seccion == "characters" else "stages/")
        if not ruta:
            return tr("no existe en el disco")
        falta = self.falta(ruta, d)
        return tr("falta {}", ', '.join(falta)) if falta else ""

    # ---- what is missing in select.def
    # escanear() leaves what is on disk in chars_disco and stages_disco; this compares it with the model.

    def _cargados(self, seccion, base):
        """Return every path the entries of a section may refer to."""
        return {r for e in self.modelo.entradas(seccion) for r in self.resolver(mostrar(e.decl), base)}

    @staticmethod
    def _es_principal(ruta):
        """Tell whether a .def is named after the folder or zip that holds it."""
        partes = ruta.lower().split("/")
        return partes[-1] == re.sub(r"\.zip$", "", partes[-2]) + ".def"

    def personajes_nuevos(self):
        """Return the characters on disk that are not in select.def yet.

        Each one is a dict with its path, entry, name, author, note and missing files. Extra .def files of the same
        character are noted as variants.
        """
        cargados, res = self._cargados("characters", "chars/"), []
        for encontrados in self.chars_disco:
            hay_cargado = any(norm(r) in cargados for r, _ in encontrados)
            # The .def named after its folder is the main one
            for n, (ruta, d) in enumerate(sorted(encontrados, key=lambda e: not self._es_principal(e[0]))):
                if norm(ruta) in cargados:
                    continue
                entrada = ruta[len("chars/"):]
                if self._es_principal(ruta) and not self._zip_de(ruta):
                    entrada = entrada.rsplit("/", 1)[0]
                if entrada.startswith("["):  # it would look like a section
                    entrada = "chars/" + entrada
                principal = self._es_principal(ruta) or not hay_cargado and n == 0
                res.append({"ruta": ruta, "entrada": entrada, "autor": info(d, "author"),
                            "nombre": titulo(d, Path(ruta).stem), "nota": "" if principal else "variante",
                            "falta": self.falta(ruta, d)})
        return res

    def stages_nuevos(self):
        """Return the stages on disk that are not in select.def yet, as dicts.

        Those already brought in by a character are noted.
        """
        cargados = self._cargados("extrastages", "stages/")
        por_personaje = {r for e in self.modelo.entradas("characters") if e.activa
                         and e.leer("includestage") != "0"
                         for s in e.stages() for r in self.resolver(s, "stages/")}
        return [{"ruta": r, "entrada": r, "autor": info(d, "author"), "nombre": titulo(d, Path(r).stem),
                 "nota": tr("ya sale por un personaje") if norm(r) in por_personaje else "",
                 "falta": self.falta(r, d)}
                for r, d in self.stages_disco if norm(r) not in cargados]

    def nuevos(self, seccion):
        """Return what is on disk but not in the given section of select.def."""
        return self.personajes_nuevos() if seccion == "characters" else self.stages_nuevos()

    def anadir(self, seccion, elementos):
        """Add elements to the pending list; nothing is written until saving."""
        for e in elementos:
            if re.search(r"[,;]|\}$", e["entrada"]):
                raise ErrorGestor(tr("«{}» tiene una coma, un punto y coma o acaba en llave, y el juego no "
                                     "puede leerlo. Cambia el nombre y pulsa Actualizar.", e['entrada']))
            if e["falta"]:
                raise ErrorGestor(tr("A «{}» le falta {}. Si se añade así, el juego no arranca.",
                                     e['nombre'], ', '.join(e['falta'])))
        return self.modelo.insertar(seccion, [e["entrada"] for e in elementos])

    def tablas_order(self):
        """Return {mode: {order: number of characters}}, built as the game does."""
        tablas = {}
        for e in self.rivales():
            for modo, n in e.orders().items():
                t = tablas.setdefault(modo, {})
                t[n] = t.get(n, 0) + 1
        return tablas

    def rivales(self):
        """Return the characters the game loads and that can be opponents."""
        return [e for e in self.modelo.entradas("characters")
                if e.activa and not e.especial and self.localizar(e.decl, "chars/")[0]]

    def poner_order(self, entradas, k, n):
        """Change the opponent group of several characters.

        'k' is 'order' or 'ordersurvival'; 1 is the default, so it is not written.
        """
        for e in entradas:
            if e.repetido(k):
                raise ErrorGestor(tr("«{}» tiene {} escrito dos veces en select.def. Corrígelo a mano.",
                                     mostrar(e.decl), k))
        for e in entradas:
            if e.orders()["survival" if k == "ordersurvival" else "default"] != n:
                e.poner(k, "" if n == 1 else str(n))

    # ---- stage music
    # A stage's music can be in its own .def (bgmusic) or in select.def (music=, called extra music here).

    def _buscar_cancion(self, valor, carpeta):
        """Return the song in the sound folder that a value points to, or None."""
        exts = "|".join(e[1:] for e in sorted(AUDIO, key=len, reverse=True))
        m = re.match(rf"(.*\.(?:{exts}))(?:\s+[-\d\s]*)?$", mostrar(valor).strip(), re.I)
        nombres = {norm(c): c for c in self.canciones}
        for b in (carpeta, ".", "data"):
            for s in (".", "sound"):
                c = nombres.get(norm(os.path.normpath(f"{b}/{s}/{m[1] if m else valor.strip()}")))
                if c:
                    return c
        return None

    def fallo_cancion(self, p):
        """Return why the game cannot play a music file, or ''."""
        try:
            st = p.stat()
            k = ("audio", p, st.st_mtime_ns, st.st_size)
            if k not in self._imagenes:
                self._imagenes[k] = es_audio(p)
            if not self._imagenes[k]:
                return tr("no es audio de verdad; vuelve a descargarla")
        except OSError:
            return tr("no se puede leer")
        if p.suffix.lower() in (".mid", ".midi"):
            sf = self._leer(self.raiz / "save" / "config.ini").get("sound", {}).get("soundfont", "")
            if not sf or not (self.raiz / sf.replace("\\", "/")).is_file():
                return tr("los MIDI necesitan un SoundFont y no lo tienes")
        return ""

    def musica_param(self, valor, decl, base):
        """Return a music= value written as the game reads it.

        Raises ErrorGestor with the reason if the song would not play.
        """
        exts = "|".join(e[1:] for e in sorted(AUDIO, key=len, reverse=True))
        m = re.match(rf"(.*\.(?:{exts}))((?:\s+-?\d+){{0,3}})$", valor.strip(), re.I)
        if re.search(r"[,;]", valor):
            raise ErrorGestor(tr("El juego no admite comas ni puntos y coma en el nombre de la canción."))
        ruta = self.localizar(decl, base)[0] or ""
        carpeta = ruta.rsplit("/", 1)[0] or "."
        c = self._buscar_cancion(m[1], carpeta) if m else None
        if m and not c and ruta and self._musica_existe(ruta, m[1]):
            c = m[1]  # outside sound, e.g. next to the character
        if not c:
            raise ErrorGestor(tr("Esa canción no existe: elígela de la lista. No se aplica hasta corregirlo."))
        fallo = self._musica_fallo(ruta, c) if ruta else self.canciones_malas.get(c)
        if fallo:
            raise ErrorGestor(tr("«{}» no sonará: {}.", mostrar(c), fallo))
        return " ".join([c, *m[2].split()])

    def _musica_extra(self):
        """Return the music given to stages in select.def: [(stage path, its .def, value)]."""
        res = []
        for e in self.modelo.entradas("extrastages"):
            ruta, d = self.localizar(e.decl, "stages/")
            for p in e.partes[1:]:
                if ruta and re.search(r"(^|\.)(bgm|bgmusic|music)$", (clave(p) or "").lower()):
                    res.append((ruta, d, p.split("=", 1)[1].strip()))
        return res

    def usos_musica(self):
        """Return {song: [stages and screenpacks that use it]}, from their .def or from select.def."""
        usos = {}
        pares = [(r, d, v) for r, d in self.stages_disco for k, x in d.get("music", {}).items()
                 if re.search(r"(^|\.)(bgm|bgmusic|music)$", k) for v in x.split(",")]
        for ruta, d, valor in pares + self._musica_extra():
            c = self._buscar_cancion(valor, ruta.rsplit("/", 1)[0]) if valor.strip() else None
            nombre = titulo(d, Path(ruta).stem)
            if c and nombre not in usos.setdefault(c, []):
                usos[c].append(nombre)
        for c, nombre in self._canciones_packs():
            nombre = tr("Screenpack {}", nombre)
            if nombre not in usos.setdefault(c, []):
                usos[c].append(nombre)
        return usos

    def musica_stages(self):
        """Return the music of each loose stage: its own, the extra one and why it fails."""
        extras = {}
        for ruta, _, v in self._musica_extra():
            c = self._buscar_cancion(v, ruta.rsplit("/", 1)[0])
            fallo = self.canciones_malas.get(c) if c else tr("no existe")
            extras.setdefault(norm(ruta), []).append((f"({fallo}) " if fallo else "") + mostrar(v))
        res = []
        for ruta, d in self.stages_disco:
            if not self._zip_de(ruta):
                m = d.get("music", {})
                musica = m.get("bgmusic") or m.get("bgm") or ""
                res.append({"ruta": ruta, "nombre": titulo(d, Path(ruta).stem),
                            "musica": musica, "extra": extras.get(norm(ruta), []),
                            "fallo": self._musica_fallo(ruta, musica)})
        return res

    def _musica_fallo(self, ruta_stage, musica):
        """Return why the music set (one or several, with commas) won't play, or ''."""
        carpeta = (self.raiz / ruta_stage).parent
        for m in filter(None, (x.strip() for x in musica.split(","))):
            bases = [carpeta, self.raiz, self.raiz / "data"]
            p = next((b / s / m for b in bases for s in ("", "sound") if (b / s / m).is_file()), None)
            fallo = self.fallo_cancion(p) if p else tr("no existe")
            if fallo:
                return fallo
        return ""

    def _musica_existe(self, ruta_stage, musica):
        """Tell whether the files of the music set are on disk."""
        return self._musica_fallo(ruta_stage, musica) != tr("no existe")

    def bucle(self, ruta_stage):
        """Tell whether a stage has loop points (in samples) meant for its previous song."""
        m = leer_def(pausar_propia((self.raiz / ruta_stage).read_bytes(), False)).get("music", {})
        return any(m.get(k, "") not in ("", "0") for k in
                   ("bgmloopstart", "bgmloopend", "bgm.loopstart", "bgm.loopend"))

    def poner_musica(self, rutas, cancion, quitar_bucle=False):
        """Write a song, or nothing, in the bgmusic line of one or several stages, as a single change.

        'quitar_bucle' also clears the loop points. Nothing is written if the song fails in any of them.
        """
        cambios = [(self.raiz / r, nuevo) for r in dict.fromkeys(rutas)
                   for nuevo in [self._con_cancion(r, cancion, quitar_bucle)] if nuevo is not None]
        if len(cambios) == 1:
            p, nuevo = cambios[0]
            self._guardar(p, nuevo, tr("Música de {}: {}", self.rel(p), cancion or tr("ninguna")))
        elif cambios:
            self._guardar_varios(cambios, tr("Música de {} stages: {}", len(cambios), cancion or tr("ninguna")))

    def _con_cancion(self, ruta_stage, cancion, quitar_bucle):
        """Return the .def of a stage with that song in its bgmusic line, or None if nothing changes.

        The line and the [Music] section are created if needed.
        """
        if NOMBRE_MALO.search(cancion):
            raise ErrorGestor(tr("«{}» tiene una coma, un punto y coma o una almohadilla, y el juego no puede "
                                 "leerlo. Cambia el nombre del archivo y pulsa Actualizar.", cancion))
        fallo = self._musica_fallo(ruta_stage, cancion)
        if fallo:
            raise ErrorGestor(tr("«{}» no sonará: {}.", cancion, fallo))
        ruta = self.raiz / ruta_stage
        original, valor = ruta.read_bytes(), cancion.encode("utf-8")
        datos = pausar_propia(original, False)
        eol = b"\r\n" if b"\r\n" in datos else b"\n"
        lineas = datos.splitlines(keepends=True)
        cabecera, dentro, puesto = None, False, False
        for i, l in enumerate(lineas):
            sec = nombre_seccion(texto(l))
            if sec is not None:
                dentro = sec == "music"
                if dentro and cabecera is None:
                    cabecera = i
                continue
            if not dentro:
                continue
            m = re.match(rb"(\s*(?:bgmusic|bgm)\s*=)[^;\r\n]*?(\s*;[^\r\n]*)?(\r\n|\r|\n|$)", l, re.I)
            if m:
                lineas[i] = m.group(1) + (b" " + valor if valor else b"") + (m.group(2) or b"") + m.group(3)
                puesto = True
            elif quitar_bucle:
                m = re.match(rb"(\s*bgm\.?loop(?:start|end)\s*=)[^;\r\n]*?(\s*;[^\r\n]*)?(\r\n|\r|\n|$)", l, re.I)
                if m:
                    lineas[i] = m.group(1) + (m.group(2) or b"") + m.group(3)
        if not puesto:
            nueva = b"bgmusic = " + valor + eol
            if cabecera is not None:
                if not lineas[cabecera].endswith((b"\n", b"\r")):
                    lineas[cabecera] += eol
                lineas.insert(cabecera + 1, nueva)
            else:
                if lineas and not lineas[-1].endswith((b"\n", b"\r")):
                    lineas[-1] += eol
                lineas += [eol, b"[Music]" + eol, nueva]
        nuevo = b"".join(lineas)
        if not cancion and norm(ruta_stage) in self._con_extra(SelectDef(self.modelo.datos)):
            nuevo = pausar_propia(nuevo, True)
        return nuevo if nuevo != original else None

    def archivo_cancion(self, valor, ruta_stage=""):
        """Return the file of the music set (the first one that exists), or None."""
        carpeta = ruta_stage.rsplit("/", 1)[0] if "/" in ruta_stage else "."
        for v in [valor, *valor.split(",")]:
            v = mostrar(v).strip()
            c = self._buscar_cancion(v, carpeta) if v else None
            if c:
                return self.raiz / c
            p = next((self.raiz / b / v for b in (carpeta, ".", "data") if v and (self.raiz / b / v).is_file()), None)
            if p:
                return p
        return None

    def nombre_valido(self, cancion):
        """Return the same sound path without the characters the game cannot read.

        A number is added if that name is already taken.
        """
        *carpetas, nombre = cancion.split("/")
        p = Path(nombre)
        base = "/".join(limpiar_nombre(c) or "x" for c in carpetas)
        tallo, n = limpiar_nombre(p.stem) or "cancion", 1
        nueva = f"{base}/{tallo}{p.suffix}"
        while (self.raiz / nueva).exists():
            n += 1
            nueva = f"{base}/{tallo} ({n}){p.suffix}"
        return nueva

    def arreglar_cancion(self, cancion):
        """Rename a song so the game can read it, and update it wherever it is used."""
        nueva = self.nombre_valido(cancion)
        formas = (cancion, cancion[len("sound/"):], "../" + cancion)
        patron = b"|".join(re.escape(f.encode("utf-8", "surrogateescape")).replace(b"/", rb"[\\/]") for f in formas)
        busca = re.compile(rb"(?im)^((?:;desactivado: )?[^;\r\n]*?\b(?:bgmusic|bgm|music)[ \t]*=[ \t]*)(?:" + patron
                           + rb")(?=[ \t]*(?:[,;}\r\n]|\Z)|[ \t]+-?\d)")
        cambios = []
        sueltos = [r for r, _ in self.stages_disco if not self._zip_de(r)] + [r for r, _ in self.packs_disco]
        for p in [self.select, *(self.raiz / r for r in sueltos)]:
            datos = p.read_bytes()
            nuevo = busca.sub(lambda m: m[1] + nueva.encode("utf-8", "surrogateescape"), datos)
            if nuevo != datos:
                cambios.append((p, nuevo))
        if self.modelo.sucio() and any(p == self.select for p, _ in cambios):
            raise ErrorGestor(tr("select.def usa esta canción y tiene cambios sin guardar. "
                                 "Guárdalos o descártalos antes."))
        (self.raiz / nueva).parent.mkdir(parents=True, exist_ok=True)
        os.rename(self.raiz / cancion, self.raiz / nueva)
        try:
            self._guardar_varios(cambios, tr("Cambiar el nombre de {} a {}", cancion, nueva),
                                 {"renombrado": [cancion, nueva]})
        except OSError:
            os.rename(self.raiz / nueva, self.raiz / cancion)
            raise
        return nueva

    # ---- colours and quotes of a character
    # Both live in the character's own files, so they are written at once, like the music of a stage.

    def _archivo_de(self, ruta_def, nombre):
        """Return the loose file that a .def names, or None if it is missing or zipped."""
        nombre = (nombre or "").strip().strip('"').strip().replace("\\", "/")
        if not nombre or self._zip_de(ruta_def):
            return None
        return next((p for b in (ruta_def.rsplit("/", 1)[0], "", "data")
                     for p in [self.raiz / b / nombre] if p.is_file()), None)

    def _seccion_idioma(self, datos, nombre):
        """Return the name of a section in the game's language if the file has it, or the plain one."""
        idioma = self._leer(self.raiz / "save" / "config.ini").get("config", {}).get("language", "").strip('" ')
        propia = f"{idioma.lower()}.{nombre}"
        return propia if idioma and _lineas_de(datos.splitlines(), propia) else nombre

    def colores(self, decl):
        """Return the colours of a character, or None if there is nothing to choose from.

        It is a dict with its .def, its .sff, {number: RGB palette}, the 'defaults' list and the number the select
        screen shows first ('elegido'): the first default that exists.
        """
        ruta, d = self.localizar(decl, "chars/")
        sff = self._archivo_de(ruta, d.get("files", {}).get("sprite")) if ruta else None
        if not sff:
            return None
        marca = ("colores", ruta, sff.stat().st_mtime_ns, (self.raiz / ruta).stat().st_mtime_ns)
        if marca not in self._vistos:
            self._vistos[marca] = self._colores(ruta, d, sff)
        return self._vistos[marca]

    def _colores(self, ruta, d, sff):
        """Work out what colores() returns, without using what is remembered."""
        paletas, dentro = {}, {}
        try:
            with open(sff, "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m:
                if m[:11] == b"ElecbyteSpr" and m[15] == 2:
                    dentro = dict(zip(*_paletas_sff2(m)))
        except (OSError, ValueError, struct.error, IndexError):
            return None
        for n in range(1, 101):
            valor = d["files"].get(f"pal{n}", "")
            act = self._archivo_de(ruta, valor)
            clave_pal = tuple(entero(x) for x in valor.split(",")) if re.fullmatch(r"\s*\d+\s*,\s*\d+\s*", valor) \
                else (1, n)
            if act:
                paletas[n] = leer_act(act.read_bytes())
            elif clave_pal in dentro:
                paletas[n] = dentro[clave_pal]
        if len(paletas) < 2:
            return None
        defaults = []
        for x in info(d, "pal.defaults").split(","):  # the engine stops at the first space after a number
            x = x.lstrip()
            m = re.match(r"-?\d+", x)
            defaults += [int(m[0])] if m else []
            if re.search(r"\s", x):
                break
        elegido = next((n for n in defaults if n in paletas), min(paletas))
        return {"ruta": ruta, "sff": sff, "paletas": paletas, "defaults": defaults, "elegido": elegido}

    def imagen_color(self, decl, numero, pedidos=None):
        """Return (PNG, whether the colour changes it) of a character in one of its colours.

        'pedidos' are the sprites to try; by default, its standing pose.
        """
        c = self.colores(decl)
        if not c:
            return None, False
        k = ("color", c["ruta"], c["sff"].stat().st_mtime_ns, numero, pedidos)
        if k not in self._imagenes:
            if not pedidos:
                air = self._archivo_de(c["ruta"], self.localizar(decl, "chars/")[1]["files"].get("anim"))
                pies = pose(air.read_bytes()) if air else None
            with open(c["sff"], "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m:
                self._imagenes[k] = sprite_con_color(m, pedidos or [*([pies] if pies else []), (0, 0)],
                                                     c["paletas"].get(numero))
        return self._imagenes[k]

    def poner_color(self, decl, numero):
        """Make a colour the first of pal.defaults, in the character's .def, keeping the others after it."""
        c = self.colores(decl)
        if not c or numero not in c["paletas"]:
            raise ErrorGestor(tr("Ese color ya no está entre los del personaje."))
        ruta = self.raiz / c["ruta"]
        original = ruta.read_bytes()
        valor = ",".join(map(str, [numero, *(n for n in dict.fromkeys(c["defaults"]) if n > 0 and n != numero)]))
        eol = b"\r\n" if b"\r\n" in original else b"\n"
        lineas = original.splitlines(keepends=True)
        ini, fin = _lineas_de(lineas, self._seccion_idioma(original, "info"))
        for i in range(ini + 1, fin):
            m = re.match(rb"(\s*pal\.defaults\s*=[ \t]*)[^;\r\n]*?([ \t]*(?:;[^\r\n]*)?[\r\n]*)$", lineas[i], re.I)
            if m:
                lineas[i] = m[1] + valor.encode() + m[2]
                break
        else:
            ultima = max(i for i in range(ini, fin) if lineas[i].strip())
            if not lineas[ultima].endswith((b"\n", b"\r")):
                lineas[ultima] += eol
            lineas.insert(ultima + 1, b"pal.defaults = " + valor.encode() + eol)
        nuevo = b"".join(lineas)
        if nuevo != original:
            self._guardar(ruta, nuevo, tr("Color de {}: {}", mostrar(decl), numero))

    def frases(self, decl):
        """Return the victory quotes of a character, or None if the file for them can't be edited.

        It is a dict with the 'archivo', the 'seccion', {number: text} and 'por_numero': whether its own code
        picks quotes by number, so that added ones may never show.
        """
        ruta, d = self.localizar(decl, "chars/")
        cns = self._archivo_de(ruta, d.get("files", {}).get("cns")) if ruta else None
        if not cns or (self.raiz / "chars").resolve() not in cns.resolve().parents:
            return None
        datos = cns.read_bytes()
        seccion = self._seccion_idioma(datos, "quotes")
        estados = {self._archivo_de(ruta, v) for k, v in d["files"].items() if re.fullmatch(r"cns|cmd|st\d*", k)}
        por_numero = any(re.search(rb"(?im)^\s*type\s*=\s*victoryquote|^\s*victoryquote\s*\{", p.read_bytes())
                         for p in estados - {None})
        return {"archivo": cns, "seccion": seccion, "frases": leer_frases(datos, seccion), "por_numero": por_numero}

    def guardar_frases(self, decl, frases):
        """Write the victory quotes of a character, given as {number: text}."""
        f = self.frases(decl)
        if not f:
            raise ErrorGestor(tr("No encuentro el archivo de las frases."))
        for n, t in frases.items():
            if re.search(r"[;\r\n]", t):
                raise ErrorGestor(tr("La frase {} tiene un punto y coma o un salto de línea, y el juego la "
                                     "cortaría ahí.", n))
        original = f["archivo"].read_bytes()
        nuevo = escribir_frases(original, f["seccion"], {n: t.strip() for n, t in frases.items() if t.strip()})
        if nuevo != original:
            self._guardar(f["archivo"], nuevo, tr("Frases de {}", mostrar(decl)))

    # ---- installing downloaded packages
    # First analizar() describes what would be copied, then instalar() copies what the user has chosen.

    def _personaje_igual(self, archivos):
        """Return the folder or zip in chars that already has all these files, whatever their names, or None.

        Documents are ignored, and so are the colours and quotes changed from the manager.
        """
        def huella(nombre, leer):
            """Return a hash of a file; its default colours and quotes do not count."""
            d = leer()
            return zlib.crc32(sin_ajustes(d) if nombre.lower().endswith(EDITABLES) else d)

        suyos = [a for a in archivos if a.suffix.lower() not in DOCUMENTOS]
        fijos = [a for a in suyos if not a.name.lower().endswith(EDITABLES)]
        pesos, marcas = {a.stat().st_size for a in fijos}, None
        base = self.raiz / "chars"
        for p in sorted(base.iterdir(), key=lambda p: p.name.lower()) if suyos and base.is_dir() else []:
            try:
                if p.is_dir():
                    hay = [(a.name, a.stat().st_size, a.read_bytes) for a in p.rglob("*") if a.is_file()]
                elif p.suffix.lower() == ".zip":
                    z = zipfile.ZipFile(p)
                    hay = [(i.filename, i.file_size, lambda i=i, z=z: z.read(i)) for i in z.infolist()
                           if not i.is_dir()]
                else:
                    continue
                if not pesos <= {n for _, n, _ in hay}:
                    continue
                marcas = marcas or {huella(a.name, a.read_bytes) for a in suyos}
                if marcas <= {huella(n, leer) for n, peso, leer in hay
                              if peso in pesos or n.lower().endswith(EDITABLES)}:
                    return self.rel(p)
            except (OSError, zipfile.BadZipFile, RuntimeError, NotImplementedError):
                continue
        return None

    def _stage_igual(self, d, buscar):
        """Return the .def of an installed stage that draws the same as the given one, or None.

        Its name, music and preview may differ. 'buscar' gives the file for a path written in the new .def.
        """
        def piezas(d):
            """Return what is drawn by the .def itself, and the paths of its files."""
            resto = {s: v for s, v in d.items() if s not in ("info", "music")}
            refs = []
            for s, k in (("bgdef", "spr"), ("bgdef", "model"), ("bgdef", "environment"),
                         ("model", "model"), ("model", "environment")):
                if s in resto and k in resto[s]:
                    resto[s] = {a: b for a, b in resto[s].items() if a != k}
                    refs.append(ruta_de(d[s][k]))
            return resto, refs

        def ruta_de(ref):
            """Return the path in a .def value, without quotes and with '/'."""
            return ref.split(",")[0].strip().strip('"').strip().replace("\\", "/")

        def huellas(rutas):
            """Return a hash for each file, or None if one is missing."""
            if None in rutas:
                return None
            return [huella_sff(a) if r.suffix.lower() == ".sff" else hashlib.sha256(a).digest()
                    for r in rutas for a in [r.read_bytes()]]

        dibujo, refs = piezas(d)
        nuevas = None
        for ruta, otro in self.stages_disco:
            if self._zip_de(ruta):
                continue
            su_dibujo, sus_refs = piezas(otro)
            if su_dibujo != dibujo or len(sus_refs) != len(refs):
                continue
            nuevas = nuevas or huellas([buscar(x) for x in refs])
            lugares = [next((p for b in (Path(ruta).parent, "", "data") for p in [self.raiz / b / x]
                             if p.is_file()), None) for x in sus_refs]
            if nuevas and nuevas == huellas(lugares):
                return ruta
        return None

    def analizar(self, carpetas):
        """Return the characters and stages in extracted folders, and where each file would go."""
        res, tomados = [], {}
        for c in carpetas:
            archivos = {p.relative_to(c).as_posix().lower(): p for p in sorted(c.rglob("*")) if p.is_file()}
            defs = [(p, leer_def(p.read_bytes())) for p in archivos.values() if p.suffix.lower() == ".def"]
            adjuntos = set()
            for p, d in defs:
                if es_stage(d) and d.get("bgdef") and not es_personaje(d):
                    res.append(self._paquete_stage(c, archivos, p, d, adjuntos, tomados))
            carpetas_p = {}
            for p, d in defs:
                if es_personaje(d) and p.parent not in adjuntos:
                    carpetas_p.setdefault(p.parent, []).append((p, d))
            for dir_p, suyos in carpetas_p.items():
                if not any(o in dir_p.parents for o in carpetas_p):
                    res.append(self._paquete_personaje(c, dir_p, suyos, tomados))
        return res

    def _paquete_personaje(self, c, dir_p, suyos, tomados):
        """Describe a downloaded character: destination, notes and files to copy.

        If another character has its name, it gets a folder of its own.
        """
        p, d = min(suyos, key=lambda s: norm(s[0].stem) not in (norm(dir_p.name), norm(dir_p.name.rstrip("~"))))
        nombre = limpiar_nombre(p.stem, r'<>:"/\|?*,;#=[]{}') or "personaje"
        mios = [a for a in sorted(dir_p.rglob("*")) if a.is_file() and a.suffix.lower() not in NO_COPIAR]
        falta = []
        for k in ("sprite", "anim", "cmd", "cns"):
            f = (d["files"].get(k) or "").strip('" ').replace("\\", "/")
            if f and not any((b / f).is_file() for b in (dir_p, self.raiz, self.raiz / "data")):
                falta.append(f)
        nota, n, libre = "", 1, nombre
        while norm(libre) in tomados or (self.raiz / "chars" / libre).exists():
            previa = self.raiz / "chars" / libre
            if previa.is_dir() and all((previa / a.relative_to(dir_p)).is_file()
                                       and iguales(a, previa / a.relative_to(dir_p)) for a in mios):
                nota = tr("ya lo tienes")
                break
            n += 1
            libre = f"{nombre} ({n})"
            nota = tr("ya hay otro con ese nombre: se instala aparte")
        tomados[norm(libre)] = dir_p
        otro = None if nota == tr("ya lo tienes") else self._personaje_igual(mios)
        if otro:
            nota = tr("ya lo tienes en {}", otro)
        if falta:
            nota = tr("falta {}", ", ".join(falta))
        return {"tipo": "characters", "nombre": titulo(d, p.stem), "autor": info(d, "author"),
                "destino": f"chars/{libre}", "nota": nota, "posible": not falta and nota != tr("ya lo tienes"),
                "marcar": not nota, "copiar": {f"chars/{libre}/{a.relative_to(dir_p).as_posix()}": a for a in mios}}

    def _paquete_stage(self, c, archivos, p, d, adjuntos, tomados):
        """Describe a downloaded stage: destination, notes and files to copy.

        It includes the sprites, models, attached character and music its .def names.
        """
        partes = p.relative_to(c).parts
        bajas = [x.lower() for x in partes[:-1]]
        sub = partes[len(bajas) - bajas[::-1].index("stages"):] if "stages" in bajas else partes[-1:]
        destino = "stages/" + "/".join(sub)
        carpeta, origen = destino.rsplit("/", 1)[0], p.parent.relative_to(c).as_posix()

        def limpia(ref):
            """Return the first path of a .def value, without quotes and with '/'."""
            return (ref or "").split(",")[0].strip().strip('"').strip().replace("\\", "/")

        def buscar(ref):
            """Find a referenced file in the package, even if its folders differ."""
            ref = os.path.normpath(ref).replace("\\", "/").lower()
            directo = os.path.normpath(f"{origen}/{ref}").replace("\\", "/").lower()
            base = ref.rsplit("/", 1)[-1]
            return archivos.get(directo) or archivos.get(ref) or next(
                (a for k, a in archivos.items() if k.endswith("/" + ref)), None) or next(
                (a for k, a in archivos.items() if k.rsplit("/", 1)[-1] == base), None)

        def lugar(ref, raices=("stages", "sound", "chars")):
            """Return where the game will look for it, or None if outside its folders."""
            r = os.path.normpath(ref).replace("\\", "/")
            if r.split("/")[0].lower() not in raices:
                r = os.path.normpath(f"{carpeta}/{r}").replace("\\", "/")
            return r if ":" not in r and r.split("/")[0].lower() in raices else None

        copiar, falta = {destino: p}, []
        pedidos = [limpia(d["bgdef"].get("spr"))]
        pedidos += [limpia(d.get(s, {}).get(k)) for s in ("bgdef", "model") for k in ("model", "environment")]
        for ref in dict.fromkeys(filter(None, pedidos)):
            a, l = buscar(ref), lugar(ref)
            if a and l:
                copiar[l] = a
                if a.suffix.lower() == ".gltf":  # the model points to other files of its own
                    try:
                        g3d = json.loads(a.read_bytes())
                        for x in g3d.get("buffers", []) + g3d.get("images", []):
                            b = buscar(f"{a.parent.relative_to(c).as_posix()}/{x.get('uri', 'data:')}")
                            l2 = lugar(f"{l.rsplit('/', 1)[0]}/{x.get('uri', '')}")
                            if b and l2:
                                copiar[l2] = b
                    except (ValueError, AttributeError):
                        pass
            elif not any((self.raiz / b / ref).is_file() for b in (carpeta, "", "data")):
                falta.append(ref)
        ref = limpia(d.get("info", {}).get("attachedchar") or d.get("stageinfo", {}).get("attachedchar"))
        a, l = (buscar(ref), lugar(ref)) if ref else (None, None)
        if a and l:
            adjuntos.add(a.parent)
            suyos = [a]
            if a.parent == p.parent:  # loose next to the stage: only what its .def names
                nombres = leer_def(a.read_bytes()).get("files", {}).values()
                suyos += [x for n in nombres for x in [a.parent / limpia(n)] if limpia(n) and x.is_file()]
            else:
                suyos = [x for x in a.parent.rglob("*") if x.is_file() and x.suffix.lower() not in NO_COPIAR]
            for x in suyos:
                copiar[f"{l.rsplit('/', 1)[0]}/{x.relative_to(a.parent).as_posix()}"] = x
        m = d.get("music", {})
        canciones = set()
        for k, v in m.items():
            if re.search(r"(^|\.)(bgm|bgmusic|music)$", k):
                for ref in filter(None, map(limpia, v.split(","))):
                    a = buscar(ref)
                    if a and a.suffix.lower() in AUDIO:
                        l = lugar(ref) if "/" in ref else f"sound/{ref}"
                        if l:
                            copiar.setdefault(l, a)
                            canciones.add(l)
        choca = []
        for l, a in list(copiar.items()):
            previo = tomados.get(norm(l)) or (self.raiz / l if (self.raiz / l).exists() else None)
            if previo and not (previo.is_file() and iguales(a, previo)):
                if l in canciones:
                    del copiar[l]
                else:
                    choca.append(l)
        hechos = [l for l in copiar if (self.raiz / l).is_file()]
        nota = (tr("falta {}", ", ".join(falta)) if falta else
                tr("ya tienes otro archivo distinto en {}", choca[0]) if choca else
                tr("ya lo tienes") if len(hechos) == len(copiar) else "")
        posible = not nota
        if posible:
            tomados.update((norm(l), a) for l, a in copiar.items())
        if posible or choca and not falta:
            otro = self._stage_igual(d, buscar)
            if otro:
                nota = tr("ya lo tienes en {}", otro)
        return {"tipo": "extrastages", "nombre": titulo(d, p.stem), "autor": info(d, "author"), "destino": destino,
                "nota": nota, "posible": posible, "marcar": not nota, "copiar": copiar}

    def analizar_canciones(self, archivos):
        """Return the loose or extracted songs, ready to choose where they go.

        'nota' tells whether the same sound is already in the sound folder or earlier in the list.
        """
        res = [{"origen": p, "nombre": limpiar_nombre(p.stem) + p.suffix.lower(), "fallo": self.fallo_cancion(p),
                "nota": ""} for p in archivos if p.suffix.lower() in AUDIO and p.is_file()]
        nuevas = {x["origen"]: x for x in res if not x["fallo"]}
        for grupo in mismas_canciones([*(self.raiz / c for c in self.canciones_bien), *nuevas]):
            primera = grupo[0]
            for p in grupo[1:]:
                if p in nuevas:
                    nuevas[p]["nota"] = tr("es igual que {}", nuevas[primera]["nombre"]) if primera in nuevas else \
                        tr("ya la tienes en {}", mostrar(self.rel(primera)))
        return res

    def destinos_canciones(self, items, sub):
        """Return the final path of each song in sound or a subfolder.

        It is None for a song that is already there.
        """
        partes = [limpiar_nombre(x) for x in re.split(r"[\\/]", sub)]
        carpeta = "/".join(["sound", *filter(None, partes)])
        res, tomados = [], {}
        for x in items:
            p, n, ruta = Path(x["nombre"]), 1, f"{carpeta}/{x['nombre']}"
            while ruta:
                previo = tomados.get(norm(ruta)) or (self.raiz / ruta if (self.raiz / ruta).exists() else None)
                if not previo:
                    tomados[norm(ruta)] = x["origen"]
                    break
                if previo.is_file() and iguales(previo, x["origen"]):
                    ruta = None
                    break
                n += 1
                ruta = f"{carpeta}/{p.stem} ({n}){p.suffix}"
            res.append(ruta)
        return res

    def instalar(self, copiar, descripcion):
        """Copy new files given as {destination: source}.

        Nothing is ever overwritten, and the whole copy can be undone.
        """
        copia = self.raiz / COPIAS / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        hechos = []
        try:
            for l, origen in copiar.items():
                p = self.raiz / l
                if p.exists():
                    if p.is_file() and iguales(p, origen):
                        continue
                    raise ErrorGestor(tr("ya tienes otro archivo distinto en {}", l))
                p.parent.mkdir(parents=True, exist_ok=True)
                hechos.append({"archivo": l, "sha": hashlib.sha256(origen.read_bytes()).hexdigest()})
                shutil.copyfile(origen, p)
            copia.mkdir(parents=True)
            (copia / "info.json").write_text(json.dumps({"cambio": descripcion, "nuevos": hechos},
                                                        ensure_ascii=False, indent=1), encoding="utf-8")
        except (OSError, ErrorGestor):
            self._quitar_nuevos(hechos)
            raise

    def _quitar_nuevos(self, lista):
        """Delete installed files and the folders left empty."""
        for x in lista:
            (self.raiz / x["archivo"]).unlink(missing_ok=True)
        self._quitar_vacias(lista)

    def _quitar_vacias(self, lista):
        """Delete the folders left empty by some installed files that are no longer there."""
        for x in lista:
            for c in list(Path(x["archivo"]).parents)[:-2]:
                if c.as_posix() == PLUGINS:
                    break
                try:
                    (self.raiz / c).rmdir()
                except OSError:
                    break

    # ---- deleting
    # borrables() says what could be deleted and borrar() does it. Nothing is destroyed: files are moved to
    # the backup folder, so deshacer() can bring them back. Active characters and stages are never offered.

    def _usos_archivos(self):
        """Return [(normalised path, who, .def that needs it)] of every file something depends on.

        It covers the game's configuration, the screenpack, and the .def of every character and stage.
        """
        usos = []

        def usar(ref, carpetas, quien, origen=""):
            """Note down every place where a reference may point to."""
            ref = mostrar(ref or "").strip('" ').replace("\\", "/")
            if ref:
                usos.extend((norm(os.path.normpath(f"{c}/{ref}")), quien, norm(origen)) for c in carpetas)

        config = self._leer(self.raiz / "save" / "config.ini")
        juego = tr("la configuración del juego")
        for seccion in config.values():
            for k, base in (("startstage", "stages/"), ("trainingstage", "stages/"), ("trainingchar", "chars/")):
                if seccion.get(k):
                    usos.extend((r, juego, "") for r in self.resolver(seccion[k].strip('" '), base))
        motif = self.ruta_motif()
        for seccion in self._leer(self.raiz / motif).values():
            for k, v in seccion.items():
                if Path(v.strip('" ')).suffix.lower() in AUDIO:
                    usar(v, (motif.rsplit("/", 1)[0], ".", "data", "sound"), tr("tu screenpack"))
        defs = {r: d for grupo in self.chars_disco for r, d in grupo}
        defs.update(self.stages_disco)
        for seccion, base in (("characters", "chars/"), ("extrastages", "stages/")):
            defs.update([self.localizar(e.decl, base) for e in self.modelo.entradas(seccion) if not e.especial])
        for ruta, d in defs.items():
            if not ruta:
                continue
            refs = [*d.get("files", {}).values(), *d.get("arcade", {}).values(), *d.get("model", {}).values()]
            refs += [d.get(s, {}).get(k) for s in ("bgdef", "info", "stageinfo")
                     for k in ("spr", "model", "attachedchar")]
            for ref in refs:
                usar(ref, (ruta.rsplit("/", 1)[0], "."), titulo(d, Path(ruta).stem), ruta)
        return usos

    def _propios_stage(self, ruta, d, usos):
        """Return the files and folders in stages/ that only this stage uses, its .def included."""
        carpeta = ruta.rsplit("/", 1)[0]
        otros = [r for r, _ in self.stages_disco if norm(r) != norm(ruta)]
        if norm(carpeta) != "stages" and not any(norm(r).startswith(norm(carpeta) + "/") for r in otros):
            return [carpeta]
        refs = [d.get(s, {}).get(k) for s in ("bgdef", "model") for k in ("spr", "model", "environment")]
        unidos = [d.get(s, {}).get("attachedchar") for s in ("info", "stageinfo")]
        res = [ruta]
        for i, ref in enumerate(refs + unidos):
            if not ref:
                continue
            ref = ref.strip('" ').replace("\\", "/")
            p = next((p for b in (carpeta, "", "data") for p in [self.raiz / b / ref] if p.is_file()), None)
            if not p:
                continue
            archivos = [p]
            if p.suffix.lower() == ".gltf":  # the model points to other files of its own
                try:
                    g3d = json.loads(p.read_bytes())
                    archivos += [p.parent / x["uri"] for x in g3d.get("buffers", []) + g3d.get("images", [])
                                 if not x.get("uri", "data:").startswith("data:")]
                except (ValueError, AttributeError):
                    pass
            if i >= len(refs) and p.parent != self.raiz / "stages":
                archivos = [p.parent]
            for a in archivos:
                l = os.path.relpath(a, self.raiz).replace("\\", "/")
                n = norm(l)
                ajeno = any((u == n or u.startswith(n + "/")) and o != norm(ruta) for u, _, o in usos)
                if a.exists() and n.startswith("stages/") and l not in res and not ajeno:
                    res.append(l)
        return res

    def borrables(self, seccion):
        """Return what could be deleted from a section ('characters', 'extrastages' or 'songs').

        Each item is a dict with its name, paths, size, .def files, note and whether it is allowed.
        """
        if seccion == "songs":
            return self._canciones_borrables()
        base = "chars/" if seccion == "characters" else "stages/"
        usos, res = self._usos_archivos(), []
        disco = ([x for grupo in self.chars_disco for x in grupo] if seccion == "characters" else self.stages_disco)
        defs = {norm(r): (r, d) for r, d in disco}
        entradas = {}
        for e in self.modelo.entradas(seccion):
            if e.especial:
                continue
            ruta, d = self.localizar(e.decl, base)
            if ruta:
                defs.setdefault(norm(ruta), (ruta, d))
                entradas.setdefault(norm(ruta), []).append(e)
            elif not e.activa:
                res.append({"clave": e.decl, "nombre": mostrar(e.decl), "rutas": [], "defs": [], "decls": [e.decl],
                            "nota": tr("no está en el disco: solo se quita de la lista"), "posible": True})
        # A zip, and the folder of a character, can only be deleted as a whole
        unidades = {}
        for n, (ruta, d) in defs.items():
            z = self._zip_de(ruta)
            clave_u = self.rel(z) if z else ruta.rsplit("/", 1)[0] if seccion == "characters" else ruta
            unidades.setdefault(norm(clave_u), (clave_u, []))[1].append((n, ruta, d))
        for u in sorted(unidades, key=len, reverse=True):
            fuera = next((o for o in unidades if u.startswith(o + "/") and o != "chars"), None)
            if fuera:
                unidades[fuera][1].extend(unidades.pop(u)[1])
        for u, (ruta_u, suyos) in unidades.items():
            suyos.sort(key=lambda x: not self._es_principal(x[1]))
            todas = [e for n, _, _ in suyos for e in entradas.get(n, [])]
            if todas and all(e.activa for e in todas):
                continue
            claves = {n for n, _, _ in suyos}
            nombres = [titulo(d, Path(r).stem) for _, r, d in suyos]
            if seccion == "characters" or self._zip_de(suyos[0][1]):
                rutas = [ruta_u]
            else:
                rutas = self._propios_stage(suyos[0][1], suyos[0][2], usos)
            dentro = [norm(r) for r in rutas]
            activos = [titulo(self.localizar(e.decl, base)[1], e.decl) for e in todas if e.activa]
            quien = next((q for p, q, o in usos if o not in claves
                          and any(p == x or p.startswith(x + "/") for x in dentro)), None)
            dueno = next((e for e in self.modelo.entradas("characters") if seccion != "characters"
                          for s in e.stages() if norm(self.localizar(s, base)[0] or "") in claves), None)
            motivo = ""
            if u == "chars":
                motivo = tr("está suelto en chars: bórralo a mano")
            elif activos:
                motivo = tr("comparte carpeta con {}, que está en el juego", activos[0])
            elif quien:
                motivo = tr("lo usa {}", quien)
            elif dueno:
                motivo = tr("es el stage de {}", titulo(self.localizar(dueno.decl, "chars/")[1], mostrar(dueno.decl)))
            tambien = tr("incluye también: {}", ", ".join(nombres[1:])) if nombres[1:] else ""
            res.append({"clave": u, "nombre": nombres[0], "rutas": rutas, "defs": sorted(claves), "decls": [],
                        "nota": motivo or tambien, "posible": not motivo})
        for x in res:
            x["bytes"] = self._tamano(x["rutas"])
        return sorted(res, key=lambda x: (not x["posible"], x["nombre"].lower()))

    def _tamano(self, rutas):
        """Return the total size in bytes of some files and folders."""
        total = 0
        for r in rutas:
            p = self.raiz / r
            total += sum(x.stat().st_size for x in ([p] if p.is_file() else p.rglob("*")) if x.is_file())
        return total

    def _usuarios_canciones(self):
        """Return {song: [(who uses it, can it be changed?)]}, counting stages and characters."""
        usos = {}

        def usar(valores, ruta, quien, editable):
            """Note down the songs named in some music values."""
            carpeta = ruta.rsplit("/", 1)[0] if "/" in ruta else "."
            for v in valores:
                c = self._buscar_cancion(v, carpeta) if v.strip() else None
                if c and (quien, editable) not in usos.setdefault(c, []):
                    usos[c].append((quien, editable))

        for ruta, d in self.stages_disco:
            for k, v in d.get("music", {}).items():
                if CLAVE_MUSICA.search(k):
                    usar(v.split(","), ruta, titulo(d, Path(ruta).stem), not self._zip_de(ruta))
        for seccion, base in (("characters", "chars/"), ("extrastages", "stages/")):
            for e in self.modelo.entradas(seccion):
                ruta, d = self.localizar(e.decl, base)
                usar([p.split("=", 1)[1] for p in e.partes[1:] if CLAVE_MUSICA.search((clave(p) or "").lower())],
                     ruta or "", titulo(d, mostrar(e.decl)), True)
        return usos

    def _canciones_borrables(self):
        """Return every song as an item of borrables(), with a note of who uses it."""
        usos, res = self._usuarios_canciones(), []
        juego = {p: q for p, q, _ in self._usos_archivos()}
        juego.update((norm(c), tr("el screenpack {}", q)) for c, q in self._canciones_packs())
        for c in self.canciones:
            suyos = usos.get(c, [])
            motivo = tr("lo usa {}", juego[norm(c)]) if norm(c) in juego else \
                "" if all(editable for _, editable in suyos) else tr("lo usa {}", tr("un stage comprimido"))
            nota = tr("la usa: {}", ", ".join(dict.fromkeys(q for q, _ in suyos))) if suyos else ""
            res.append({"clave": c, "nombre": mostrar(c[len("sound/"):]), "rutas": [c], "defs": [], "decls": [],
                        "nota": motivo or nota, "posible": not motivo, "bytes": self._tamano([c]),
                        "usos": len(suyos)})
        return res

    def repetidas(self):
        """Return the groups of songs with the same sound, as lists of borrables() items.

        The first of each group is the best one to keep: needed by the game, with a valid name or most used.
        """
        items = {x["clave"]: x for x in self._canciones_borrables()}
        return [sorted((items[self.rel(p)] for p in grupo),
                       key=lambda x: (x["posible"], bool(NOMBRE_MALO.search(x["clave"])), -x["usos"]))
                for grupo in mismas_canciones([self.raiz / c for c in self.canciones_bien])]

    def borrar_repetidas(self, claves):
        """Delete some copies of songs; whatever used them switches to the copy that stays."""
        self.escanear()
        sustitutas = {}
        for grupo in self.repetidas():
            sobran = [x for x in grupo if x["clave"] in claves]
            quedan = [x["clave"] for x in grupo if x["clave"] not in claves]
            if sobran and not quedan:
                raise ErrorGestor(tr("De cada canción tiene que quedar al menos una copia. Desmarca una de:\n\n{}",
                                     "\n".join(x["nombre"] for x in grupo)))
            buena = next((c for c in quedan if not NOMBRE_MALO.search(c)), None)
            if not buena and any(x["usos"] for x in sobran):
                raise ErrorGestor(tr("El juego no puede leer el nombre de la copia que se queda. Arréglalo antes "
                                     "o quédate con otra:\n\n{}", mostrar(quedan[0])))
            sustitutas.update((x["clave"], buena or quedan[0]) for x in sobran)
        for c in claves:
            if c not in sustitutas:
                raise ErrorGestor(tr("«{}» ya no se puede borrar: {}.", mostrar(c), tr("ha cambiado")))
        self.borrar("songs", claves, sustitutas)

    def borrar(self, seccion, claves, sustitutas=None):
        """Delete the chosen items of borrables() and every mention of them, as a single change.

        'sustitutas' is {song: song to use instead}, so that its mentions change instead of disappearing.
        Everything is checked again first. Raises ErrorGestor if something can't be deleted.
        """
        if self.modelo.sucio() or self.select.read_bytes() != self.modelo.datos:
            raise ErrorGestor(tr("Hay cambios sin guardar. Guárdalos o descártalos antes de borrar."))
        self.escanear()
        hay, elegidos = {x["clave"]: x for x in self.borrables(seccion)}, []
        for k in claves:
            x = hay.get(k)
            if not x or not x["posible"]:
                raise ErrorGestor(tr("«{}» ya no se puede borrar: {}.", mostrar(k),
                                     x["nota"] if x else tr("ha cambiado")))
            elegidos.append(x)
        modelo, cambios = SelectDef(self.modelo.datos, self.modelo.viejo), []
        if seccion == "songs":
            cambios = self._sin_canciones(modelo, {**dict.fromkeys(claves), **(sustitutas or {})})
        else:
            base = "chars/" if seccion == "characters" else "stages/"
            defs, decls = {n for x in elegidos for n in x["defs"]}, {n for x in elegidos for n in x["decls"]}
            modelo.quitar(seccion, [e for e in modelo.entradas(seccion) if not e.especial and not e.activa and (
                e.decl in decls or norm(self.localizar(e.decl, base)[0] or "") in defs)])
        if modelo.sucio():
            cambios.append((self.select, modelo.bytes()))
        rutas = list(dict.fromkeys(r for x in elegidos for r in x["rutas"]))
        nombres = ", ".join(x["nombre"] for x in elegidos[:5]) + ("…" if len(elegidos) > 5 else "")
        self._retirar(rutas, cambios, tr("Borrar {}", nombres))
        self.recargar()
        self.escanear()

    def _sin_canciones(self, modelo, canciones):
        """Take some songs out of a model, and return [(file, contents)] of the stages that change.

        'canciones' is {song: song to use instead, or None to leave it without music}.
        """
        def cambiado(valor, carpeta):
            """Return a music value without those songs: the same, another one, or None to remove it."""
            c = self._buscar_cancion(valor, carpeta) if valor.strip() else None
            if c not in canciones:
                return valor
            if canciones[c] is None:
                return None
            # keep the spaces before, and the volume and loop numbers that may come after
            cola = re.search(r"(?<=\.)[^.\s]+(\s+[-\d][-\d\s]*)?$", valor.rstrip())
            return re.match(r"\s*", valor)[0] + canciones[c] + (cola and cola[1] or "")

        for seccion, base in (("characters", "chars/"), ("extrastages", "stages/")):
            for e in modelo.entradas(seccion):
                ruta = self.localizar(e.decl, base)[0] or ""
                carpeta = ruta.rsplit("/", 1)[0] if "/" in ruta else "."
                partes = []
                for p in e.partes[1:]:
                    if CLAVE_MUSICA.search((clave(p) or "").lower()):
                        nombre, valor = p.split("=", 1)
                        nuevo = cambiado(valor, carpeta)
                        if nuevo is None:
                            continue
                        p = f"{nombre}={nuevo}"
                    partes.append(p)
                e.partes[1:] = partes
        extra, cambios = self._con_extra(modelo), []
        for ruta, _ in self.stages_disco:
            if self._zip_de(ruta):
                continue
            p, carpeta, en_musica = self.raiz / ruta, ruta.rsplit("/", 1)[0], False
            datos = p.read_bytes()
            lineas = datos.splitlines(keepends=True)
            for i, l in enumerate(lineas):
                sec = nombre_seccion(texto(l))
                if sec is not None:
                    en_musica = sec == "music"
                    continue
                m = re.match(rb"(\s*([^;=\r\n]+?)\s*=\s*)([^;\r\n]*?)(\s*(?:;[^\r\n]*)?[\r\n]*)$", l)
                if not en_musica or not m or not CLAVE_MUSICA.search(texto(m[2]).lower()):
                    continue
                valores = m[3].split(b",")
                quedan = [n.encode("utf-8", "surrogateescape") for v in valores
                          for n in [cambiado(v.decode("utf-8", "surrogateescape"), carpeta)] if n is not None]
                if quedan != valores:
                    lineas[i] = m[1] + b",".join(quedan).strip() + m[4]
            nuevo = self._ajustar_propia(b"".join(lineas), norm(ruta) in extra)
            if nuevo != datos:
                cambios.append((p, nuevo))
        return cambios

    def _mover(self, pares):
        """Move files or folders given as [(from, to)]: all of them or none."""
        hechos = []
        try:
            for origen, destino in pares:
                destino.parent.mkdir(parents=True, exist_ok=True)
                try:
                    os.rename(origen, destino)
                except OSError as e:
                    if e.errno != errno.EXDEV:
                        raise
                    shutil.move(origen, destino)  # one of the folders is a link to another drive
                hechos.append((origen, destino))
        except OSError:
            for a, b in reversed(hechos):
                shutil.move(b, a)
            raise

    def _aplicar(self, pares, escritos):
        """Move files given as [(from, to)] and then write [(file, contents)]: everything or nothing."""
        self._mover(pares)
        hechos = []
        try:
            for p, datos in escritos:
                antes = p.read_bytes()
                self._escribir(p, datos)
                hechos.append((p, antes))
        except OSError:
            for p, antes in hechos:
                self._escribir(p, antes)
            self._mover([(b, a) for a, b in reversed(pares)])
            raise

    def _retirar(self, rutas, cambios, descripcion):
        """Move files and folders to a new backup folder and save the related changes."""
        for r in rutas:
            carpeta = (self.raiz / r.split("/")[0]).resolve()
            p = (self.raiz / r).resolve()
            mala = r.split("/")[0].lower() not in ("chars", "stages", "sound", "data")
            if mala or p == carpeta or carpeta not in p.parents or p in self.select.resolve().parents:
                raise ErrorGestor(tr("«{}» ya no se puede borrar: {}.", r, tr("ha cambiado")))
        copia = self.raiz / COPIAS / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        pares = [(self.raiz / r, copia / BORRADO / r) for r in rutas]
        try:
            self._mover(pares)
        except OSError as e:
            shutil.rmtree(copia, ignore_errors=True)  # _mover has already put everything back
            raise ErrorGestor(tr("No se puede borrar {}: otro programa lo está usando. "
                                 "Cierra el juego y prueba otra vez.",
                                 Path(e.filename or rutas[0]).name)) from None
        try:
            self._guardar_varios(cambios, descripcion, {"borrados": rutas}, copia)
        except OSError:
            self._mover([(b, a) for a, b in pares])
            raise

    # ---- plugins
    # When the game saves an address of its network menu, it also writes in config.ini the states of the plugins that
    # are loaded, and then no fight starts if one of those files is missing. So taking a plugin away, be it
    # uninstalling it or undoing its installation, always cleans config.ini too.

    def plugins(self):
        """Return the installed plugins, as dicts.

        They have 'nombre', 'ruta', 'rutas' (what has to be moved to uninstall it), 'ajustes' (the files it has made in
        save/), 'archivos', 'bytes', 'lua' (its .lua), 'carga' (those the game loads), 'sueltos' (states that its code
        doesn't mention), 'comunes' (the keys of config.ini that name it), 'peligros' and 'leeme'.
        """
        base, extras, res = self.raiz / PLUGINS, leer_ajustes(self.raiz).get("plugins", {}), []
        hay = sorted(base.iterdir(), key=lambda p: p.name.lower()) if base.is_dir() else []
        for p in hay:
            if p.is_dir():
                nombre, rutas, archivos = p.name, [p], [a for a in sorted(p.rglob("*")) if a.is_file()]
            elif p.suffix.lower() == ".lua":
                nombre = p.stem.lstrip("-")
                rutas = archivos = [a for a in hay if a.is_file() and a.stem.lstrip("-+").lower() == nombre.lower()]
            else:
                continue
            lua, codigo = [a for a in archivos if a.suffix.lower() == ".lua"], leer_codigo(archivos)
            suyos = {plano(nombre), *(plano(a.stem.lstrip("-")) for a in lua)}
            ajustes = {f"save/{x}" for x in re.findall(r"save[/\\]+([\w .-]+\.\w+)", codigo)
                       if plano(Path(x).stem) in suyos and (self.raiz / "save" / x).is_file()}
            mencionados = leer_codigo([a for a in archivos if a.suffix.lower() not in (".zss", ".cns", ".st")]).lower()
            rutas = [self.rel(a) for a in rutas]
            res.append({
                "nombre": nombre, "ruta": self.rel(p), "ajustes": sorted(ajustes), "archivos": archivos, "lua": lua,
                "rutas": rutas + [x for x in extras.get(self.rel(p), []) if (self.raiz / x).is_file()],
                "bytes": sum(a.stat().st_size for a in archivos),
                "carga": [a for a in lua if not a.name.startswith("-")],
                "sueltos": [a.name for a in archivos if a.suffix.lower() in (".zss", ".cns", ".st")
                            and a.name.lower() not in mencionados],
                "comunes": list(self._comunes(rutas)), "peligros": peligros(codigo), "leeme": leeme(archivos)})
        return res

    def usos_plugin(self, x, quitados=()):
        """Return who else names a plugin: select.def, screenpacks, characters and plugins not in 'quitados'."""
        suyos = {n for r in x["rutas"] if norm(r).startswith(PLUGINS) for n in (Path(norm(r)).name, Path(norm(r)).stem)}

        def nombra(t):
            """Tell whether a text names it, leaving out the comments of .def files."""
            return any(n.split("/")[0] in suyos for n in rutas_plugin(t))
        sin_notas = lambda p: "\n".join(map(sin_comentario, texto(p.read_bytes()).splitlines()))
        res = ["select.def"] if nombra(sin_notas(self.select)) else []
        res += [tr("el screenpack {}", p.parent.name) for p in sorted((self.raiz / "data").glob("**/system.def"))
                if nombra(sin_notas(p))]
        res += [titulo(d, ruta) for grupo in self.chars_disco for ruta, d in grupo
                if nombra("\n".join(v for s in d.values() for v in s.values()))]
        return res + [y["nombre"] for y in self.plugins() if y["ruta"] not in (x["ruta"], *quitados)
                      and nombra(leer_codigo(y["archivos"]))]

    def _comunes(self, rutas):
        """Return the keys of [Common] in config.ini that name files of some plugins: {key: [before, without them]}."""
        suyas = [norm(x) for x in rutas if norm(x).startswith(PLUGINS + "/")]
        res = {}
        for k, v in (self._leer(self.raiz / "save" / "config.ini").get("common", {}) if suyas else {}).items():
            partes = [x.strip() for x in v.split(",")]
            quedan = [x for x in partes if not any(f"{norm(x)}/".startswith(s + "/") for s in suyas)]
            if len(quedan) < len(partes):
                res[k] = [v, ", ".join(quedan)]
        return res

    def _quitar_comunes(self, copia, rutas):
        """Return [(config.ini, contents without some plugins)], noting down in the backup what is taken out."""
        config, comunes = self.raiz / "save" / "config.ini", self._comunes(rutas)
        if not comunes:
            (copia / COMUNES).unlink(missing_ok=True)
            return []
        (copia / COMUNES).write_text(json.dumps(comunes), encoding="utf-8")
        return [(config, poner_claves(config.read_bytes(), "common", {k: v[1] for k, v in comunes.items()}))]

    def _devolver_comunes(self, copia):
        """Return [(config.ini, contents with what _quitar_comunes() took out)], keeping later changes."""
        config = self.raiz / "save" / "config.ini"
        if not (copia / COMUNES).is_file() or not config.is_file():
            return []
        hay, nuevos = self._leer(config).get("common", {}), {}
        for k, (antes, despues) in json.loads((copia / COMUNES).read_text(encoding="utf-8")).items():
            v = hay.get(k, "")
            estan, quedaron = ([x.strip() for x in y.split(",") if x.strip()] for y in (v, despues))
            nuevos[k] = antes if v == despues else ", ".join(estan + [
                x.strip() for x in antes.split(",") if x.strip() not in estan + quedaron])
        return [(config, poner_claves(config.read_bytes(), "common", nuevos))]

    def analizar_plugins(self, carpetas):
        """Return the plugins in extracted folders, and where each file would go."""
        res, tomados = [], set()
        for c in carpetas:
            archivos = {p.relative_to(c).as_posix(): p for p in sorted(c.rglob("*"))
                        if p.is_file() and p.suffix.lower() not in NO_COPIAR}
            dentro = {ruta: m for ruta in archivos if (m := re.match(r"(?i)(.*?/|)external/mods/(.+)", ruta))}
            grupos, extras = {}, {}
            if any(ruta.lower().endswith(".lua") for ruta in dentro):
                for ruta, m in dentro.items():  # it comes with the folders of the game
                    nombre = m[2].split("/")[0] if "/" in m[2] else Path(m[2]).stem.lstrip("-+")
                    grupos.setdefault(nombre, {})[f"{PLUGINS}/{m[2]}"] = archivos[ruta]
                for ruta, p in archivos.items():
                    for base in {m[1] for m in dentro.values()}:
                        suya = ruta[len(base):] if ruta.startswith(base) else ""
                        if re.match(r"(?i)(data|font|sound|chars|stages)/.", suya):
                            extras[suya] = p
            else:
                defs = [(p.parent, leer_def(p.read_bytes())) for p in archivos.values() if p.suffix.lower() == ".def"]
                # The code of characters, screenpacks and the game itself is not a plugin
                ajenas = {d for d, x in defs if es_personaje(x) or x.get("files", {}).get("select")}
                carpetas_l = {p.parent for ruta, p in archivos.items() if p.suffix.lower() == ".lua"
                              and "external/script/" not in "/" + ruta.lower()
                              and not ajenas & {p.parent, *p.parent.parents}}
                for d in sorted(carpetas_l):
                    if not carpetas_l & set(d.parents):
                        nombre, suyos = self._carpeta_plugin(c, d, [p for p in archivos.values() if d in p.parents])
                        for p in archivos.values():  # instructions beside its folder
                            if d != c and p.parent in d.parents and p == leeme([p]) and nombre:
                                suyos.setdefault(f"{PLUGINS}/{nombre}/{p.name}", p)
                        grupos[nombre or d.name] = suyos
            grupos = {n: x for n, x in grupos.items() if any(k.lower().endswith(".lua") for k in x)}
            for nombre, copiar in grupos.items():
                res.append(self._paquete_plugin(nombre, copiar, extras if len(grupos) == 1 else {}, tomados))
        return res

    def _carpeta_plugin(self, c, d, suyos):
        """Return (folder name, {destination: file}) for a plugin that comes alone in a folder.

        Its code has its own path written in it, so that name wins over that of the downloaded folder. The name is None
        if it expects to be loose in external/mods.
        """
        dentro = {norm(p.relative_to(d).as_posix()): p for p in suyos}
        rutas = rutas_plugin(leer_codigo(suyos))
        nombres = [x.split("/")[0] for x in rutas if "/" in x and x.split("/", 1)[1] in dentro]
        if not nombres and any(x in dentro for x in rutas):
            return None, {f"{PLUGINS}/{p.relative_to(d).as_posix()}": p for p in suyos}
        lua = next(p for p in suyos if p.suffix.lower() == ".lua")
        nombre = max(nombres, key=nombres.count) if nombres else lua.stem if d == c else d.name
        nombre = limpiar_nombre(nombre) or "plugin"
        if norm(nombre) == norm(d.name):
            nombre = d.name  # with its capitals
        return nombre, {f"{PLUGINS}/{nombre}/{p.relative_to(d).as_posix()}": p for p in suyos}

    def _paquete_plugin(self, nombre, copiar, extras, tomados):
        """Describe a downloaded plugin: notes and files to copy. 'extras' are its files outside external/mods."""
        ruta = next((f"{PLUGINS}/{nombre}" for x in copiar if x.startswith(f"{PLUGINS}/{nombre}/")),
                    next(x for x in copiar if x.lower().endswith(".lua")))
        todos, codigo = {**copiar, **extras}, leer_codigo(list(copiar.values()))
        destinos = {norm(x) for x in copiar}
        faltan = [x for x in dict.fromkeys(rutas_plugin(codigo)) if re.search(r"\.\w{2,4}$", x)
                  and f"{PLUGINS}/{x}" not in destinos and not (self.raiz / PLUGINS / x).exists()]
        puede, nota = True, ""
        if all((self.raiz / x).is_file() and iguales(self.raiz / x, p) for x, p in todos.items()):
            puede, nota = False, tr("ya lo tienes")
        elif (self.raiz / ruta).exists() or norm(ruta) in tomados:
            puede, nota = False, tr("ya hay otro con ese nombre: desinstálalo antes")
        elif peligros(codigo):
            nota = tr("usa {}: puede tocar otras cosas de tu ordenador", ", ".join(peligros(codigo)))
        elif faltan:
            nota = tr("falta {}", ", ".join(faltan[:3]))
        tomados.add(norm(ruta))
        return {"nombre": nombre, "ruta": ruta, "copiar": todos, "extras": list(extras), "nota": nota, "posible": puede,
                "marcar": not nota, "bytes": sum(p.stat().st_size for p in todos.values())}

    def instalar_plugins(self, xs):
        """Copy some of the plugins of analizar_plugins(), remembering their files outside external/mods."""
        self.instalar({k: p for x in xs for k, p in x["copiar"].items()},
                      tr("Instalar {}", ", ".join(x["nombre"] for x in xs)))
        extras = {x["ruta"]: x["extras"] for x in xs if x["extras"]}
        if extras:
            ajustes = leer_ajustes(self.raiz)
            ajustes["plugins"] = {**ajustes.get("plugins", {}), **extras}
            self._escribir(self.raiz / AJUSTES, json.dumps(ajustes).encode())

    def desinstalar_plugins(self, rutas):
        """Move plugins to a new backup folder, with the settings they made and their lines in config.ini."""
        self._comprobar_cerrado()  # it would write them in config.ini again
        xs = [x for x in self.plugins() if x["ruta"] in rutas]
        if len(xs) < len(rutas):
            raise ErrorGestor(tr("Ese plugin ya no está."))
        for x in xs:
            usos = self.usos_plugin(x, rutas)
            if usos:
                raise ErrorGestor(tr("«{}» hace falta para {}, así que no lo quito.", x["nombre"], ", ".join(usos)))
        mueve = list(dict.fromkeys(y for x in xs for y in x["rutas"] + x["ajustes"]))
        copia = self.raiz / COPIAS / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        copia.mkdir(parents=True)
        try:
            (copia / "info.json").write_text(json.dumps({
                "cambio": tr("Desinstalar {}", ", ".join(x["nombre"] for x in xs)), "varios": [], "borrados": mueve},
                ensure_ascii=False, indent=1), encoding="utf-8")
            self._aplicar([(self.raiz / y, copia / BORRADO / y) for y in mueve], self._quitar_comunes(copia, mueve))
        except OSError as e:  # everything is back in its place
            shutil.rmtree(copia, ignore_errors=True)
            raise ErrorGestor(tr("No se puede borrar {}: otro programa lo está usando. Cierra el juego y prueba otra "
                                 "vez.", Path(e.filename or mueve[0]).name)) from None

    # ---- versions of the game
    # What belongs to the program (MOTOR) is always replaced. The rest of what the game brings is changed only if the
    # user has left it as it came; otherwise it stays, and its whole part of the game with it. The versions that are
    # left go to gestor_versiones/, because GitHub only keeps the last nightly.

    def version(self):
        """Return the installed version as a dict with name, commit and date (None if it can't be known)."""
        exe = self.raiz / "Ikemen_GO.exe"
        if not exe.is_file():
            return {"nombre": None, "commit": None, "fecha": None}
        clave_v = (exe.stat().st_mtime_ns, exe.stat().st_size)
        if not self._version or self._version[0] != clave_v:
            self._version = (clave_v, version_de(exe.read_bytes()))
        commit, fecha = self._version[1]
        nombre = leer_ajustes(self.raiz).get("versiones", {}).get(commit)
        if not nombre:
            suya = [x["nombre"] for x in self.versiones_guardadas() if (commit or "").startswith(x["commit"])]
            nombre = suya[0] if suya else "nightly" if commit else None
        return {"nombre": nombre, "commit": commit, "fecha": fecha}

    def buscar_versiones(self):
        """Return versiones_publicadas(), remembering which commit each stable version is."""
        hay = versiones_publicadas()
        fijas = {x["commit"]: x["nombre"] for x in hay if x["nombre"] != "nightly"}
        if fijas.items() - leer_ajustes(self.raiz).get("versiones", {}).items():
            for commit, nombre in fijas.items():
                ajustes = leer_ajustes(self.raiz)
                ajustes["versiones"] = {**ajustes.get("versiones", {}), commit: nombre}
                self._escribir(self.raiz / AJUSTES, json.dumps(ajustes).encode())
        return hay

    def versiones_guardadas(self):
        """Return the versions kept on disk, newest first."""
        base, res = self.raiz / VERSIONES, []
        for p in base.iterdir() if base.is_dir() else []:
            m = NOMBRE_VERSION.fullmatch(p.name)
            if m and p.is_file():
                res.append({"nombre": m[1], "fecha": m[2], "commit": m[3], "ruta": p, "bytes": p.stat().st_size})
        return sorted(res, key=lambda x: x["fecha"], reverse=True)

    def borrar_version(self, ruta):
        """Delete one of the versions kept on disk for good."""
        if ruta not in [x["ruta"] for x in self.versiones_guardadas()]:
            raise ErrorGestor(tr("Esa versión ya no está guardada."))
        ruta.unlink()

    def descargar_version(self, x, avisar=lambda hecho, total: None):
        """Download one of versiones_publicadas(), check it is intact and keep it; return its path."""
        base = self.raiz / VERSIONES
        base.mkdir(exist_ok=True)
        if shutil.disk_usage(base).free < 5 * x["bytes"]:
            raise ErrorGestor(tr("No hay espacio en el disco: hacen falta {} libres.", tamano(5 * x["bytes"])))
        parte, suma, hecho = base / "descarga.part", hashlib.sha256(), 0
        try:
            with pedir(x["url"]) as f, parte.open("wb") as s:
                while trozo := f.read(1 << 18):
                    s.write(trozo)
                    suma.update(trozo)
                    hecho += len(trozo)
                    avisar(hecho, x["bytes"])
            if suma.hexdigest() != x["sha256"]:
                raise ErrorGestor(tr("La descarga no ha llegado bien, así que no la uso. Prueba otra vez."))
            return self._guardar_zip(parte, x["nombre"])
        except (http.client.HTTPException, TimeoutError, ConnectionError):
            raise ErrorGestor(tr("Se ha cortado la conexión con GitHub. Prueba otra vez.")) from None
        finally:
            parte.unlink(missing_ok=True)

    def _guardar_zip(self, parte, nombre):
        """Give a finished .zip its name in gestor_versiones/, taken from the program inside, and return it."""
        with zipfile.ZipFile(parte) as z:
            commit, fecha = version_de(z.read("Ikemen_GO.exe"))
        if not commit:
            raise ErrorGestor(tr("Ese archivo no dice qué versión de Ikemen GO es."))
        ruta = parte.with_name(f"{nombre}-{fecha}-{commit[:12]}.zip")
        os.replace(parte, ruta)
        return ruta

    def _originales(self):
        """Return {file: git names} with the files the installed version came with, or None if it can't be known.

        They are read from that version if it is kept on disk, or else from the lists of files on GitHub.
        """
        commit = self.version()["commit"]
        if not commit or commit in self._oficiales:
            return self._oficiales.get(commit)
        ruta = next((x["ruta"] for x in self.versiones_guardadas() if commit.startswith(x["commit"])), None)
        res = {}
        if ruta:
            with zipfile.ZipFile(ruta) as z:
                if "originales.json" in z.namelist():
                    res = {k: set(v) for k, v in json.loads(z.read("originales.json")).items()}
                else:
                    res = {i.filename: huellas(z.read(i)) for i in z.infolist() if not i.is_dir()}
        else:
            try:
                # The screenpack has its own repository: what it had when the program was built, and just after
                fecha = consultar(f"{PROYECTO}/commits/{commit}")["commit"]["committer"]["date"]
                hasta = datetime.fromisoformat(fecha.replace("Z", "+00:00")) + timedelta(hours=1)
                arboles = [(f"{PROYECTO}-Screenpack", x["sha"]) for x in consultar(
                    f"{PROYECTO}-Screenpack/commits?per_page=3&until={hasta:%Y-%m-%dT%H:%M:%SZ}")]
                for repo, c in [(PROYECTO, commit), *arboles]:
                    for x in consultar(f"{repo}/git/trees/{c}?recursive=1")["tree"]:
                        if x["type"] == "blob":
                            res.setdefault(x["path"], set()).add(x["sha"])
            except (ErrorGestor, KeyError):
                return None
        self._oficiales[commit] = res
        return res

    def _es_oficial(self, datos):
        """Tell whether a file is from some version of the game, asking GitHub; None if there is no answer."""
        lf = datos.replace(b"\r\n", b"\n")
        for h in [nombre_git(datos)] if b"\0" in datos[:8000] else dict.fromkeys(map(nombre_git, (lf, datos))):
            if h not in self._oficiales:
                try:
                    pedir(f"https://api.github.com/repos/{PROYECTO}/git/blobs/{h}", "HEAD").close()
                    self._oficiales[h] = True
                except NoEsta:
                    self._oficiales[h] = False
                except ErrorGestor:
                    return None
            if self._oficiales[h]:
                return True
        return False

    def _recordar_consultas(self):
        """Keep on disk what GitHub has answered, as it only takes 60 questions an hour."""
        base = self.raiz / VERSIONES
        base.mkdir(exist_ok=True)
        self._escribir(base / CONSULTAS, json.dumps(
            {k: v if isinstance(v, bool) else {n: sorted(h) for n, h in v.items()}
             for k, v in self._oficiales.items()}).encode())

    def plan_version(self, ruta):
        """Return what would change with one of the versions kept on disk, without touching anything.

        The result has 'poner' and 'quitar' (files to replace, add or take away), 'motor' (files of the program the
        user had changed, replaced anyway), 'bloques' (the parts of the game that would stay as they are because
        they are not the original ones: {part: {"rutas": what would change, "tuyos": changed by the user, "viejos":
        from another version, "dudosos": GitHub didn't say}}), 'slots' (whether select.def has to be adapted) and
        'conocidos' (False if it can't be known which files are the original ones).
        """
        orig = self._originales()
        res = {"ruta": ruta, "poner": [], "quitar": [], "motor": [], "bloques": {}, "conocidos": orig is not None}
        orig, distintos, suyos = orig or {}, {}, {}
        with zipfile.ZipFile(ruta) as z:
            nuevos = {i.filename: i for i in z.infolist() if not i.is_dir() and i.filename != "originales.json"}
            if any(n.startswith("/") or ":" in n or ".." in n.split("/") or "\\" in n for n in nuevos):
                raise ErrorGestor(tr("Ese archivo no es una versión de Ikemen GO."))
            for n, i in nuevos.items():
                p, motor = self.raiz / n, MOTOR.fullmatch(n)
                if p.resolve() == self.select.resolve() or n.startswith("save/"):
                    continue  # always the user's
                if not p.is_file():
                    # What the user has deleted doesn't come back, unless the program needs it
                    if motor or n not in orig and (res["conocidos"] or not n.startswith(("chars/", "stages/"))):
                        res["poner"].append(n)
                    continue
                datos = p.read_bytes()
                if len(datos) == i.file_size and zlib.crc32(datos) == i.CRC or huellas(datos) & huellas(z.read(i)):
                    continue
                propio = not huellas(datos) & orig.get(n, set())
                if motor:
                    res["poner"].append(n)
                    if propio and n in orig:
                        res["motor"].append(n)
                else:
                    distintos.setdefault(bloque(n, nuevos), []).append(n)
                    if propio:
                        suyos.setdefault(bloque(n, nuevos), {})[n] = datos
            viejo = slots_viejos(z.read("external/script/main.lua"))
        # Some part may have files of the user only among those that don't change in the new version
        with ThreadPoolExecutor(8) as hilos:
            oficial = dict(zip([n for x in suyos.values() for n in x],
                               hilos.map(self._es_oficial, [d for x in suyos.values() for d in x.values()])))
        self._recordar_consultas()
        for k, rutas in distintos.items():
            if k in suyos:
                res["bloques"][k] = {"rutas": rutas}
                for clase, v in (("tuyos", False), ("viejos", True), ("dudosos", None)):
                    res["bloques"][k][clase] = [n for n in suyos[k] if oficial[n] is v]
            else:
                res["poner"] += rutas
        for n in {*orig, *(self.rel(p) for p in (self.raiz / "lib").glob("*") if p.is_file())} - nuevos.keys():
            p = self.raiz / n
            if MOTOR.fullmatch(n) and p.is_file() and (n.startswith("lib/") or huellas(p.read_bytes()) & orig[n]):
                res["quitar"].append(n)
        res["viejo"], res["slots"] = viejo, viejo != self.modelo.viejo and any(
            isinstance(n, Slot) for s in ("characters", "extrastages") for n in self.modelo.visibles(s))
        return res

    def _guardar_instalada(self):
        """Keep the installed version in gestor_versiones/, unless it is there already or GitHub always has it."""
        v = self.version()
        if not v["commit"] or v["nombre"] != "nightly" or any(v["commit"].startswith(x["commit"])
                                                              for x in self.versiones_guardadas()):
            return
        orig = self._originales() or {}
        base = self.raiz / VERSIONES
        base.mkdir(exist_ok=True)
        parte = base / "copia.part"
        suyos = [p for d in ("lib", "external", "data") for p in (self.raiz / d).rglob("*") if p.is_file()]
        rutas = {n for n in map(self.rel, [*suyos, *(p for p in self.raiz.iterdir() if p.is_file())])
                 if MOTOR.fullmatch(n)}
        rutas |= {n for n, h in orig.items() if not MOTOR.fullmatch(n) and (self.raiz / n).is_file()
                  and huellas((self.raiz / n).read_bytes()) & h}
        try:
            with zipfile.ZipFile(parte, "w", zipfile.ZIP_DEFLATED, compresslevel=3) as z:
                for n in sorted(rutas):
                    z.write(self.raiz / n, n)
                if orig:
                    z.writestr("originales.json", json.dumps({k: sorted(v) for k, v in orig.items()}))
            self._guardar_zip(parte, v["nombre"])
        finally:
            parte.unlink(missing_ok=True)

    def usar_version(self, plan, cambiar=()):
        """Change the version of the game following a plan of plan_version(), as a single change.

        'cambiar' are the keys of plan["bloques"] to replace too.
        """
        if self.modelo.sucio() or self.select.read_bytes() != self.modelo.datos:
            raise ErrorGestor(tr("Hay cambios sin guardar. Guárdalos o descártalos antes."))
        self._comprobar_cerrado()
        antes = self.version()
        self._guardar_instalada()
        poner = plan["poner"] + [n for k in cambiar for n in plan["bloques"][k]["rutas"]]
        copia = self.raiz / COPIAS / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        lista = [{"archivo": n, "antes": self._suma(self.raiz / n), "despues": None} for n in plan["quitar"]]
        try:
            with zipfile.ZipFile(plan["ruta"]) as z:
                for n in poner:
                    p = copia / "despues" / n
                    p.parent.mkdir(parents=True, exist_ok=True)
                    p.write_bytes(z.read(n))
                    lista.append({"archivo": n, "antes": self._suma(self.raiz / n), "despues": self._suma(p)})
                commit, fecha = version_de(z.read("Ikemen_GO.exe"))
            if plan["slots"]:
                modelo = SelectDef(self.modelo.datos, self.modelo.viejo)
                modelo.convertir(plan["viejo"])
                n = self.rel(self.select)
                p = copia / "despues" / n
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(modelo.bytes())
                lista.append({"archivo": n, "antes": self._suma(self.select), "despues": self._suma(p)})
            m = NOMBRE_VERSION.fullmatch(plan["ruta"].name)
            datos = {"cambio": tr("Cambiar Ikemen GO de {} a {}", nombre_version(antes), nombre_version(
                {"nombre": m[1], "fecha": fecha, "commit": commit})), "cambiados": lista}
            copia.mkdir(parents=True, exist_ok=True)
            (copia / "info.json").write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
            (copia / "deshecho").write_text("1")  # until it is done: if the computer stops now, it can be done again
            self._intercambiar(copia, datos, True)
        except (OSError, ErrorGestor, zipfile.BadZipFile):
            if not any(p.is_file() for p in (copia / "antes").rglob("*")):
                shutil.rmtree(copia, ignore_errors=True)
            raise
        (copia / "deshecho").unlink()
        self.recargar()
        self.escanear()

    @staticmethod
    def _suma(ruta):
        """Return the SHA-256 of a file, or None if it doesn't exist."""
        return hashlib.sha256(ruta.read_bytes()).hexdigest() if ruta.is_file() else None

    def abrir_juego(self):
        """Start the game, as double-clicking Ikemen_GO.exe does. It stays open if the manager is closed."""
        exe = self.raiz / "Ikemen_GO.exe"
        if not exe.is_file():
            raise ErrorGestor(tr("No encuentro Ikemen_GO.exe en la carpeta del juego."))
        try:  # it is kept because Python complains about forgotten programs
            self.juego = subprocess.Popen([str(exe)], cwd=self.raiz, stdin=subprocess.DEVNULL,
                                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as e:
            raise ErrorGestor(tr("Windows no deja abrir el juego: {}", (e.strerror or str(e)).replace(
                "%1", exe.name))) from None

    def _comprobar_cerrado(self):
        """Raise ErrorGestor if the game is open: Windows doesn't let anyone write on a running program."""
        try:
            with (self.raiz / "Ikemen_GO.exe").open("r+b"):
                pass
        except FileNotFoundError:
            pass
        except OSError:
            raise ErrorGestor(tr("El juego está abierto. Ciérralo y prueba otra vez.")) from None

    def _intercambiar(self, copia, datos, adelante):
        """Change the version, or go back if 'adelante' is False, swapping files with the backup folder.

        The files of each side wait in its folders 'antes' and 'despues'. The settings of the game go with them,
        because each version writes config.ini again in its own way.
        """
        de, a = ("antes", "despues") if adelante else ("despues", "antes")
        self._comprobar_cerrado()
        for x in datos["cambiados"]:
            if self._suma(self.raiz / x["archivo"]) != x[de] or self._suma(copia / a / x["archivo"]) != x[a]:
                raise ErrorGestor(tr("{} ha cambiado después por otro lado, así que no lo toco.", x["archivo"]))
        config = self.raiz / "save" / "config.ini"
        if config.is_file():
            (copia / f"config-{de}.ini").write_bytes(config.read_bytes())
        suya = copia / f"config-{a}.ini"
        pares = [(self.raiz / x["archivo"], copia / de / x["archivo"]) for x in datos["cambiados"] if x[de]]
        pares += [(copia / a / x["archivo"], self.raiz / x["archivo"]) for x in datos["cambiados"] if x[a]]
        try:
            self._aplicar(pares, [(config, suya.read_bytes())] if config.is_file() and suya.is_file() else [])
        except OSError as e:  # everything is back in its place
            raise ErrorGestor(tr("No se puede cambiar {}: otro programa lo está usando. Cierra el juego y prueba otra "
                                 "vez.", Path(e.filename or "Ikemen_GO.exe").name)) from None
        self._quitar_vacias([x for x in datos["cambiados"] if not x[a]])

    # ---- writing
    # Originals go to gestor_copias/<date>/ with an info.json that deshacer() reads. It has 'archivo' for one
    # file, 'varios' for several, 'nuevos' for installed files,
    # 'renombrado' for a renamed song and 'borrados' for deleted files.
    # deshacer() leaves there what rehacer() needs, and a 'deshecho' file: empty if it was undone by an old version
    # of the manager, which didn't keep it. A change of version has 'cambiados', and its files wait in the folders
    # 'antes' and 'despues'.

    def _con_extra(self, modelo):
        """Return the normalised paths of stages with extra music for the whole match."""
        return {norm(ruta) for e in modelo.entradas("extrastages")
                for ruta in [self.localizar(e.decl, "stages/")[0]]
                if ruta and any("=" in p and (clave(p) or "").lower() in ("music", "bgmusic") and p.split("=",
                                                                                                          1)[1].strip()
                                for p in e.partes[1:])}

    @staticmethod
    def _ajustar_propia(datos, con_extra):
        """Return a stage's .def with its own music disabled if it is empty and there is extra music."""
        activa = pausar_propia(datos, False)
        m = leer_def(activa).get("music", {})
        callada = not (m.get("bgmusic") or m.get("bgm") or m.get("music"))
        return pausar_propia(activa, True) if callada and con_extra else activa

    def _ajustar_propias(self):
        """Return [(file, contents)] of the stages that must change for their extra music.

        Their own empty music is disabled so that the extra one always plays.
        """
        extra, res = self._con_extra(self.modelo), []
        for ruta, _ in self.stages_disco:
            if self._zip_de(ruta):
                continue
            p = self.raiz / ruta
            datos = p.read_bytes()
            nuevo = self._ajustar_propia(datos, norm(ruta) in extra)
            if nuevo != datos:
                res.append((p, nuevo))
        return res

    def guardar_select(self):
        """Save select.def, and the stages it affects, as a single change.

        Raises ErrorGestor if another program has modified it.
        """
        m = self.modelo
        if self.select.read_bytes() != m.datos:
            raise ErrorGestor(tr("select.def ha cambiado por otro lado desde que se abrió aquí, así que no lo "
                                 "sobrescribo.\n\nPulsa Descartar para cargar la versión del disco."))
        nuevo = m.bytes()
        if nuevo != m.datos:
            que = tr("Cambios en select.def del {} a las {}",
                     datetime.now().strftime("%d/%m"), datetime.now().strftime("%H:%M"))
            propias = self._ajustar_propias()
            if propias:
                self._guardar_varios([(self.select, nuevo), *propias], que)
            else:
                self._guardar(self.select, nuevo, que)
            m.guardado(nuevo)

    def _guardar(self, ruta, nuevo, descripcion):
        """Back up the original file and write the new one atomically."""
        marca = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        copia = self.raiz / COPIAS / marca
        copia.mkdir(parents=True)
        (copia / "original.def").write_bytes(ruta.read_bytes())
        (copia / "info.json").write_text(json.dumps({
            "archivo": self.rel(ruta), "cambio": descripcion,
            "sha_despues": hashlib.sha256(nuevo).hexdigest()}, ensure_ascii=False, indent=1),
            encoding="utf-8")
        self._escribir(ruta, nuevo)

    def _guardar_varios(self, cambios, descripcion, extra=None, copia=None):
        """Save several files as a single change that is undone at once.

        If one fails, those already written are restored. 'extra' is added to info.json, and
        'copia' is the backup folder to use if there is one already.
        """
        copia = copia or self.raiz / COPIAS / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        copia.mkdir(parents=True, exist_ok=True)
        lista = []
        for i, (ruta, nuevo) in enumerate(cambios):
            (copia / f"original{i}{ruta.suffix}").write_bytes(ruta.read_bytes())
            lista.append({"archivo": self.rel(ruta), "copia": f"original{i}{ruta.suffix}",
                          "sha_despues": hashlib.sha256(nuevo).hexdigest()})
        hechos = []
        try:
            for (ruta, nuevo), x in zip(cambios, lista):
                self._escribir(ruta, nuevo)
                hechos.append((ruta, copia / x["copia"]))
        except OSError:
            for ruta, original in hechos:
                self._escribir(ruta, original.read_bytes())
            raise
        (copia / "info.json").write_text(json.dumps({"cambio": descripcion, "varios": lista, **(extra or {})},
                                                    ensure_ascii=False, indent=1), encoding="utf-8")

    @staticmethod
    def _escribir(ruta, datos):
        """Write a file through a temporary one, so it is never left half written."""
        ruta = ruta.resolve()  # its name as it is on disk, so upper and lower case are kept
        tmp = ruta.with_name(ruta.name + ".tmp")
        try:
            tmp.write_bytes(datos)
            os.replace(tmp, ruta)
        except OSError:  # another program is using the file, or the disk is full
            tmp.unlink(missing_ok=True)
            raise

    # ---- screenpacks
    # The one in use is the Motif line of save/config.ini. All of them share data/select.def, so switching keeps
    # the characters, stages and settings. What the manager remembers of each one is in its settings file:
    # 'colocaciones' (how the characters were placed with it) and 'parrillas' (the grid it came with).

    def _ajustar(self, clave_a, ruta, valor):
        """Remember something about a screenpack in the settings file."""
        ajustes = leer_ajustes(self.raiz)
        ajustes[clave_a] = {**ajustes.get(clave_a, {}), norm(ruta): valor}
        self._escribir(self.raiz / AJUSTES, json.dumps(ajustes).encode())

    def casillas(self):
        """Return how many cells of the select screen the characters need."""
        return sum(ocupa(n) for n in self.modelo.visibles("characters"))

    @staticmethod
    def _sitios(valor, ruta, motif):
        """Yield where the engine looks for a file named in a .def of a screenpack, in order."""
        for base in (ruta.rpartition("/")[0], motif.rpartition("/")[0], ".", "data"):
            for sub in ("", "font/", "sound/"):
                yield os.path.normpath(f"{base}/{sub}{valor}").replace("\\", "/")

    def _faltan(self, motif, leer, hay):
        """Return the files a screenpack asks for and doesn't have: (essential, others, songs).

        'leer' returns a parsed .def and 'hay' tells whether a path exists, so that it also works for a screenpack
        that is not installed yet. Paths are relative to the game folder.
        """
        graves, otros, musica = [], [], []

        def mirar(d, ruta, esenciales):
            """Check the [Files] of a .def and return where each one is."""
            donde = {}
            for k, v in d.get("files", {}).items():
                v = v.strip('" ').replace("\\", "/")
                if not v or k == "select" or not Path(v).suffix:
                    continue
                donde[k] = next((r for r in self._sitios(v, ruta, motif) if hay(r)), None)
                if not donde[k]:
                    (graves if k in esenciales else otros).append(v)
            return donde
        pelea = mirar(leer(motif), motif, ("spr", "fight")).get("fight")
        if pelea:
            mirar(leer(pelea), pelea, ("sff", "fightfx.sff", "fightfx.air"))
        for k, v in leer(motif).get("music", {}).items():
            if k.endswith(".bgm"):
                musica += [c for v in v.split(",") for c in [v.strip('" ').replace("\\", "/")]
                           if c and not any(hay(r) for r in self._sitios(c, motif, motif))]
        return tuple(list(dict.fromkeys(x)) for x in (graves, otros, musica))

    @staticmethod
    def _caben(d):
        """Return how many characters can be seen in the grid of a parsed system.def."""
        si = d.get("select info", {})
        columnas, saltar = rejilla(si)[1:]
        filas = filas_vistas(si, _dos(info(d, "localcoord"), 320, 240)[1])
        return filas * columnas - sum(f < filas for _, f in saltar)

    def screenpacks(self):
        """Return the installed screenpacks, the one in use first.

        Each one is a dict with its path, name, author, screen size, grid, missing files, 'limite' (all its cells),
        'casillas' (those that can be seen) and 'pendientes' (empty cells that the game doesn't skip yet).
        """
        activo, res = norm(self.ruta_motif()), []
        for ruta, d in self.packs_disco:
            if not d.get("files", {}).get("spr"):
                continue
            d, pendientes = self._con_huecos(ruta, d)
            filas, columnas, saltar = rejilla(d["select info"])
            pantalla = tuple(int(x) for x in _dos(info(d, "localcoord"), 320, 240))
            graves, otros, musica = self._faltan(ruta, lambda r: self._leer(self.raiz / r),
                                         lambda r: (self.raiz / r).is_file())
            res.append({"ruta": ruta, "nombre": info(d, "name") or ruta.split("/")[-2], "autor": info(d, "author"),
                        "pantalla": pantalla,
                        "filas": filas, "columnas": columnas, "saltar": saltar,
                        "casillas": self._caben(d), "pendientes": len(pendientes),
                        "limite": filas * columnas - len(saltar), "graves": graves, "otros": otros,
                        "sin_musica": musica, "activo": norm(ruta) == activo})
        nombres = [x["nombre"].lower() for x in res]
        for x in res:  # variants of a screenpack often have the same name
            if nombres.count(x["nombre"].lower()) > 1:
                x["nombre"] += f" ({x['ruta'].split('/')[-2]})"
        return sorted(res, key=lambda x: not x["activo"])

    def _huecos_pack(self, ruta, si):
        """Return the cells that a screenpack's own list leaves empty and its system.def doesn't skip yet.

        'si' are the values of [Select Info]. With a grid changed by the manager there are none: its list no longer
        matches the cells, and they were already taken into account when changing it.
        """
        antes = leer_ajustes(self.raiz).get("parrillas", {}).get(norm(ruta)) or {}
        if any((si.get(k) or None) != v for k, v in antes.items()):
            return set()
        carpeta = self.raiz / ruta.rpartition("/")[0]
        lista = self._leer(self.raiz / ruta).get("files", {}).get("select", "").strip('" ').replace("\\", "/")
        for p in (carpeta / (lista or "select.def"), carpeta / "select.def"):
            if p.is_file() and p.resolve() != self.select.resolve():
                st = p.stat()
                k = ("huecos", p, st.st_mtime_ns, st.st_size, *rejilla(si)[:2], bool(rejilla(si)[2]))
                if k not in self._imagenes:
                    try:
                        self._imagenes[k] = huecos_de_lista(p.read_bytes(), si)
                    except (ErrorGestor, OSError):  # a list that cannot be read says nothing
                        self._imagenes[k] = set()
                return self._imagenes[k]
        return set()

    def _con_huecos(self, ruta, d):
        """Return a parsed system.def as it will be once its empty cells are skipped, and the values to add."""
        si = d.get("select info", {})
        nuevas = claves_huecos(self._huecos_pack(ruta, si))
        return {**d, "select info": {**si, **nuevas}}, nuevas

    def musica_pack(self, ruta):
        """Return the music of each screen of a screenpack, as dicts in the order of PANTALLAS_MUSICA.

        Each one has its key, the section it is written in, the value, the file it points to (or None) and why it
        will not play, if that is the case.
        """
        d = self._leer(self.raiz / ruta)
        idioma_juego = self._leer(self.raiz / "save" / "config.ini").get("config", {}).get("language", "")
        propia, res = f"{idioma_juego.strip(chr(34) + ' ').lower()}.music", []
        for k in PANTALLAS_MUSICA:
            seccion = propia if k in d.get(propia, {}) else "music"  # as in the engine, the language wins
            valor = d.get(seccion, {}).get(k, "").strip('" ').replace("\\", "/")
            varias = [x.strip() for x in valor.split(",") if x.strip()]  # the game picks one at random
            donde = [next((self.raiz / s for s in self._sitios(x, ruta, ruta) if (self.raiz / s).is_file()), None)
                     for x in varias]
            fallo = next((self.fallo_cancion(p) if p else tr("falta el archivo") for p in donde
                          if not p or self.fallo_cancion(p)), "")
            res.append({"clave": k, "seccion": seccion, "valor": valor, "archivo": next(filter(None, donde), None),
                        "fallo": fallo})
        return res

    def poner_musica_pack(self, ruta, pantalla, cancion):
        """Write a song, or nothing, for a screen of a screenpack.

        The loop points and starting position of the previous song are cleared, since they don't fit another one.
        """
        if NOMBRE_MALO.search(cancion):
            raise ErrorGestor(tr("«{}» tiene una coma, un punto y coma o una almohadilla, y el juego no puede "
                                 "leerlo. Cambia el nombre del archivo y pulsa Actualizar.", cancion))
        fallo = self.fallo_cancion(self.raiz / cancion) if cancion else ""
        if fallo:
            raise ErrorGestor(tr("«{}» no sonará: {}.", cancion, fallo))
        actual = next(x for x in self.musica_pack(ruta) if x["clave"] == pantalla)
        if actual["valor"] == cancion:
            return
        p, d = self.raiz / ruta, self._leer(self.raiz / ruta)
        puestas = d.get(actual["seccion"], {})
        viejas = [f"{pantalla}.{x}" for x in ("loopstart", "loopend", "startposition")]
        claves = {pantalla: cancion, **{k: "" for k in viejas if puestas.get(k)}}
        nombre = info(d, "name") or p.parent.name
        self._guardar(p, poner_claves(p.read_bytes(), actual["seccion"], claves),
                      tr("Música de {} en {}: {}", tr(PANTALLAS_MUSICA[pantalla]), nombre, cancion or tr("ninguna")))
        self.escanear()

    def _canciones_packs(self):
        """Yield (song in the sound folder, screenpack name) for every song used by an installed screenpack."""
        for ruta, d in self.packs_disco:
            for seccion, valores in d.items():
                if seccion.split(".")[-1] != "music":
                    continue
                for v in [x for k, v in valores.items() if k.endswith(".bgm") for x in v.split(",") if x.strip()]:
                    c = self._buscar_cancion(v.strip('" '), ruta.rpartition("/")[0])
                    if c:
                        yield c, info(d, "name") or ruta.split("/")[-2]

    def dibujo_pack(self, ruta, pantalla="selectbg", ancho=480):
        """Draw the background of a screenpack's 'selectbg' or 'titlebg' screen as (width, height, RGB), or None."""
        d = self._leer(self.raiz / ruta)
        nombre = d.get(pantalla + "def", {}).get("spr") or d.get("files", {}).get("spr", "")
        nombre = nombre.strip('" ').replace("\\", "/")
        p = next((self.raiz / r for r in self._sitios(nombre, ruta, ruta) if (self.raiz / r).is_file()), None)
        try:
            if not nombre or not p:
                return None
            k = ("pack", ruta, pantalla, ancho, (self.raiz / ruta).stat().st_mtime_ns, p.stat().st_mtime_ns)
            if k not in self._imagenes:
                self._imagenes[k] = None
                medida = tuple(int(x) for x in _dos(info(d, "localcoord"), 320, 240))
                sff = p.read_bytes()
                if sff[:11] == b"ElecbyteSpr" and 160 <= medida[0] <= 4096 and 120 <= medida[1] <= 4096:
                    self._imagenes[k] = componer((self.raiz / ruta).read_bytes(), d, sff, pantalla,
                                                 (*medida, ancho))
            return self._imagenes[k]
        except (OSError, struct.error, IndexError, ValueError, OverflowError, MemoryError):
            return None

    def opciones_pack(self, ruta):
        """Return the ways of placing the characters that make sense for a screenpack.

        It is a dict with some of: 'igual' (how many don't fit), 'recordar' (True), 'sueltos' (True, as they were
        before grouping them), 'slots' (cells available), 'parrilla' and 'original' ((rows, columns, values)).
        """
        d = self._con_huecos(ruta, self._leer(self.raiz / ruta))[0]
        si = d["select info"]
        caben, hay, ajustes = self._caben(d), self.casillas(), leer_ajustes(self.raiz)
        res = {"igual": max(0, hay - caben)}
        sitios = {}
        for como, k in (("recordar", norm(ruta)), ("sueltos", "*")):
            modelo = SelectDef(self.modelo.datos, self.modelo.viejo)
            poner_colocacion(modelo, ajustes.get("colocaciones", {}).get(k) or [])
            usa = sum(ocupa(n) for n in modelo.visibles("characters"))
            if k in ajustes.get("colocaciones", {}) and modelo.sucio() and modelo.bytes() not in sitios.values() \
                    and (como == "recordar" or hay < usa <= caben):
                sitios[como], res[como] = modelo.bytes(), True
        if hay > caben:
            res["slots"] = caben
            nueva = parrilla_para(si, _dos(info(d, "localcoord"), 320, 240), hay)
            if nueva:
                res["parrilla"] = nueva
        antes = ajustes.get("parrillas", {}).get(norm(ruta))
        if antes and any((si.get(k) or None) != v for k, v in antes.items()):
            f, c, _ = rejilla({**si, **{k: v or "" for k, v in antes.items()}})
            res["original"] = (f, c, antes)
        return res

    def usar_pack(self, ruta, como="igual"):
        """Make the game use a screenpack and place the characters for it, as a single change.

        'como' is one of the keys of opciones_pack(). The placement used so far is remembered for the screenpack
        that is left. With the one already in use it only changes the placement.
        """
        if self.modelo.sucio() or self.select.read_bytes() != self.modelo.datos:
            raise ErrorGestor(tr("Hay cambios sin guardar. Guárdalos o descártalos antes."))
        opciones = self.opciones_pack(ruta)
        if como not in opciones:
            raise ErrorGestor(tr("Esa opción ya no se puede usar con este screenpack."))
        system, config = self.raiz / ruta, self.raiz / "save" / "config.ini"
        if not config.is_file():
            raise ErrorGestor(tr("Falta save/config.ini. Abre el juego una vez para que lo cree."))
        d, claves = self._con_huecos(ruta, self._leer(system))
        datos, viejo = system.read_bytes(), self.ruta_motif()
        cambia = norm(viejo) != norm(ruta)
        nuevo = datos
        # The game would read a list of characters that comes with the screenpack instead of the user's
        lista = d.get("files", {}).get("select", "select.def").strip('" ').replace("\\", "/")
        suya = next((r for r in self._sitios(lista, ruta, ruta) if (self.raiz / r).is_file()), None)
        if not suya or (self.raiz / suya).resolve() != self.select.resolve():
            nuevo = poner_claves(nuevo, "files", {"select": "data/select.def"})
        if como in ("parrilla", "original"):
            suyas = opciones[como][2]
            if como == "parrilla" and "original" not in opciones:
                self._ajustar("parrillas", ruta, {k: d["select info"].get(k) for k in suyas})
            claves = {**claves, **suyas}
        if claves:  # the characters skip the cells left for the portraits
            nuevo = poner_claves(nuevo, "select info", claves)
        modelo = SelectDef(self.modelo.datos, self.modelo.viejo)
        guardadas = leer_ajustes(self.raiz).get("colocaciones", {})
        if como in ("recordar", "sueltos"):
            poner_colocacion(modelo, guardadas[norm(ruta) if como == "recordar" else "*"])
        elif como == "slots":
            agrupar_para(modelo, opciones["slots"])
            if len(leer_colocacion(self.modelo)) >= len(guardadas.get("*", [])):
                self._ajustar("colocaciones", "*", leer_colocacion(self.modelo))
        cambios = ([(system, nuevo)] if nuevo != datos else []) + (
            [(self.select, modelo.bytes())] if modelo.sucio() else [])
        if not cambia and not cambios:
            return
        self._ajustar("colocaciones", viejo, leer_colocacion(self.modelo))
        nombre, extra, antes = info(d, "name") or system.parent.name, None, config.read_bytes()
        if cambia:
            extra = {"motif": {"antes": self._leer(config).get("config", {}).get("motif"), "despues": ruta}}
            self._escribir(config, poner_claves(antes, "config", {"motif": ruta}))
        try:
            self._guardar_varios(cambios, tr("Usar el screenpack {}", nombre) if cambia
                                 else tr("Recolocar los personajes en {}", nombre), extra)
        except OSError:
            self._escribir(config, antes)
            raise
        self.recargar()
        self.escanear()

    def analizar_screenpacks(self, carpetas):
        """Return the screenpacks in extracted folders and where each of their files would go.

        Each one goes to data/<its folder>. Files it takes from the 'font' or 'sound' folders of the download are
        copied inside it, where the engine looks first, so nothing of the game is replaced.
        """
        res, tomados = [], set()
        for c in carpetas:
            archivos = {p.relative_to(c).as_posix().lower(): p for p in sorted(c.rglob("*")) if p.is_file()}
            sistemas = [p for p in archivos.values() if p.name.lower() == "system.def"
                        and leer_def(p.read_bytes()).get("files", {}).get("spr")]
            # A system.def inside the folder of another one is a variant of it, unless that folder is 'data'
            raices = [p.parent for p in sistemas if not any(
                o.parent in p.parent.parents and o.parent != c and o.parent.name.lower() != "data" for o in sistemas)]
            for f in raices:
                res.append(self._paquete_pack(c, archivos, f, [o for o in raices if f in o.parents], tomados))
        return res

    def _paquete_pack(self, c, archivos, f, ajenos, tomados):
        """Describe a downloaded screenpack for analizar_screenpacks().

        'f' is its folder, 'ajenos' the folders of other screenpacks inside it and 'tomados' the names already used.
        """
        sistema = next(p for p in f.iterdir() if p.name.lower() == "system.def")
        d = leer_def(sistema.read_bytes())
        datos = next((x for x in (f, *f.parents) if x.name.lower() == "data" and c in x.parents), None)
        raiz = datos.parent if datos else f if f == c else f.parent
        suyo = f.name if f != c and f.name.lower() != "data" else info(d, "name") or c.name
        nombre = base = limpiar_nombre(suyo, r'<>:"/\|?*,;#=[]{}') or "screenpack"
        propios = [p for p in archivos.values() if f in p.parents and not any(a in p.parents for a in ajenos)]
        programas = [p for p in propios if p.suffix.lower() in PROGRAMAS or p.name.lower() == "mugen.cfg"]
        propios = [p for p in propios if p not in programas]
        igual, n = False, 1
        while (self.raiz / "data" / nombre).exists() or nombre.lower() in tomados:
            donde = self.raiz / "data" / nombre
            # system.def may have been adapted by the manager, so it does not count
            if all((donde / r).is_file() and (r.name.lower() == "system.def" or iguales(donde / r, p))
                   for p in propios for r in [p.relative_to(f)]):
                igual = True
                break
            n += 1
            nombre = f"{base} ({n})"
        tomados.add(nombre.lower())
        destino = f"data/{nombre}"
        copiar = {f"{destino}/{p.relative_to(f).as_posix()}": p for p in propios}
        self._traer_sueltos(archivos, c, raiz, destino, copiar)
        fuentes = {norm(k): p for k, p in copiar.items()}
        graves, otros, musica = self._faltan(
            f"{destino}/{sistema.name}",
            lambda r: leer_def((fuentes.get(norm(r)) or self.raiz / r).read_bytes()),
            lambda r: norm(r) in fuentes or (self.raiz / r).is_file())
        filas, columnas, saltar = rejilla(d.get("select info", {}))
        propia = fuentes.get(norm(f"{destino}/select.def"))
        if propia:
            try:
                saltar |= huecos_de_lista(propia.read_bytes(), d.get("select info", {}))
            except ErrorGestor:
                pass  # a list that cannot be read says nothing
        notas = []
        if igual:
            notas.append(tr("ya lo tienes"))
        if graves:
            notas.append(tr("incompleto, no se puede usar: falta {}", ", ".join(graves)))
        otros += musica
        if otros:
            notas.append(tr("falta {}", ", ".join(otros[:4]) + ("…" if len(otros) > 4 else "")))
        if programas:
            notas.append(tr("no se copian {} programas o ajustes de otro juego", len(programas)))
        return {"nombre": info(d, "name") or nombre, "autor": info(d, "author"), "destino": destino,
                "ruta": f"{destino}/{sistema.name}", "copiar": copiar,
                "parrilla": f"{filas} × {columnas}", "limite": filas * columnas - len(saltar),
                "nota": "; ".join(notas), "posible": not igual and not graves,
                "bytes": sum(p.stat().st_size for p in copiar.values())}

    def _traer_sueltos(self, archivos, c, raiz, destino, copiar):
        """Add to 'copiar' the files that a screenpack's .def files ask for and are outside its folder.

        'archivos' are all the files in the download, which starts at 'c'; 'raiz' is the game folder inside it.
        """
        base = raiz.relative_to(c).as_posix()
        pendientes, hechos = [k for k in copiar if k.lower().endswith(".def")], {norm(k) for k in copiar}
        while pendientes:
            k = pendientes.pop()
            d, origen = leer_def(copiar[k].read_bytes()), copiar[k].parent.relative_to(c).as_posix()
            if "characters" in d:  # a select.def names characters, not files of the screenpack
                continue
            for v in {v.strip('" ').replace("\\", "/") for s in d.values() for v in s.values()}:
                if not re.search(r"[^/]\.\w{2,4}$", v) or ".." in v or ":" in v or v.startswith("/") \
                        or Path(v).suffix.lower() in PROGRAMAS:
                    continue
                if any(norm(r) in hechos for r in self._sitios(v, k, f"{destino}/system.def")):
                    continue
                for de, a in ((origen, k.rpartition("/")[0]), (base, destino), (f"{base}/font", f"{destino}/font"),
                              (f"{base}/data", destino), (f"{base}/sound", f"{destino}/sound")):
                    p = archivos.get(os.path.normpath(f"{de}/{v}").replace("\\", "/").lower())
                    if p:
                        nuevo = os.path.normpath(f"{a}/{v}").replace("\\", "/")
                        copiar[nuevo] = p
                        hechos.add(norm(nuevo))
                        if p.suffix.lower() == ".def":
                            pendientes.append(nuevo)
                        break

    def borrables_packs(self):
        """Return the screenpacks that could be deleted, like borrables()."""
        res, packs = [], self.screenpacks()
        for x in packs:
            carpeta, nota = x["ruta"].rpartition("/")[0], ""
            dentro = norm(carpeta) + "/"
            if carpeta.lower() == "data" or self.select.resolve().is_relative_to((self.raiz / carpeta).resolve()):
                continue
            if any(o["activo"] and norm(o["ruta"]).startswith(dentro) for o in packs):
                nota = tr("lo estás usando")
            for o in packs:  # another screenpack may use its pictures
                if nota or norm(o["ruta"]).startswith(dentro):
                    continue
                for v in self._leer(self.raiz / o["ruta"]).get("files", {}).values():
                    v = v.strip('" ').replace("\\", "/")
                    sitio = next((r for r in self._sitios(v, o["ruta"], o["ruta"])
                                  if v and (self.raiz / r).is_file()), "")
                    if norm(sitio).startswith(dentro):
                        nota = tr("lo necesita {}", o["nombre"])
            res.append({"clave": x["ruta"], "nombre": x["nombre"], "rutas": [carpeta], "nota": nota,
                        "bytes": self._tamano([carpeta]), "posible": not nota})
        return res

    def borrar_packs(self, claves):
        """Move the chosen screenpacks of borrables_packs() to a backup, as a single change."""
        hay = {x["clave"]: x for x in self.borrables_packs()}
        elegidos = [hay.get(k) for k in claves]
        for k, x in zip(claves, elegidos):
            if not x or not x["posible"]:
                raise ErrorGestor(tr("«{}» ya no se puede borrar: {}.", k, x["nota"] if x else tr("ha cambiado")))
        rutas = [x["rutas"][0] for x in elegidos]
        rutas = [r for r in rutas if not any(norm(r).startswith(norm(o) + "/") for o in rutas)]
        self._retirar(rutas, [], tr("Borrar {}", ", ".join(x["nombre"] for x in elegidos)))
        self.escanear()

    # ---- space used by the backups

    def copias(self):
        """Return the backups, newest first, as dicts with folder, date, change, size and state.

        'deshecha' tells if it is undone, and 'rehacible' if it can be done again: only those undone after the last
        change that stands, as any newer change closes the way forward.
        """
        base, res = self.raiz / COPIAS, []
        for c in sorted(base.iterdir(), reverse=True) if base.is_dir() else []:
            m = re.fullmatch(r"(\d{4})(\d\d)(\d\d)-(\d\d)(\d\d)(\d\d)(-\d+)?", c.name)
            if not m or not c.is_dir() or c.is_symlink():
                continue  # not made by the manager
            try:
                cambio = json.loads((c / "info.json").read_text(encoding="utf-8"))["cambio"]
            except (OSError, ValueError, KeyError, TypeError):
                cambio = tr("(copia sin terminar)")
            res.append({"carpeta": c.name, "fecha": f"{m[3]}/{m[2]}/{m[1]} {m[4]}:{m[5]}", "cambio": cambio,
                        "bytes": sum(p.stat().st_size for p in c.rglob("*") if p.is_file()),
                        "deshecha": (c / "deshecho").exists(), "rehacible": False})
        ultimas = list(itertools.takewhile(lambda x: x["deshecha"], res))
        for x in itertools.takewhile(lambda x: (base / x["carpeta"] / "deshecho").stat().st_size, reversed(ultimas)):
            x["rehacible"] = True
        return res

    def borrar_copias(self, carpetas):
        """Delete backups for good and return the space freed.

        Changes are undone from the last one backwards, so a backup can only go together with all the older ones.
        Those already undone can go at any time, but the ones that can be done again only with all the newer ones.
        """
        hay, pedidas, libre = self.copias(), set(carpetas), 0
        utiles = [x["carpeta"] for x in hay if not x["deshecha"]]
        quedan = [c for c in utiles if c not in pedidas]
        if quedan != utiles[:len(quedan)]:
            raise ErrorGestor(tr("Una copia solo se puede borrar junto con todas las anteriores."))
        rehacer = [x["carpeta"] for x in reversed(hay) if x["rehacible"]]
        quedan = [c for c in rehacer if c not in pedidas]
        if quedan != rehacer[:len(quedan)]:
            raise ErrorGestor(tr("Los cambios que se pueden rehacer se borran todos a la vez."))
        for x in reversed(hay):  # oldest first: if something fails, the rest can still be undone
            if x["carpeta"] in pedidas:
                shutil.rmtree(self.raiz / COPIAS / x["carpeta"])
                libre += x["bytes"]
        return libre

    def podar_copias(self, limite=0, cuantas=0):
        """Delete the undone and then the oldest backups until there are few enough; return the space freed.

        'cuantas' is how many to keep and 'limite' the bytes they can take up; 0 means no limit. The space limit
        always keeps the last MINIMO_COPIAS changes. What can be done again is never deleted here: as soon as there is
        a new change it becomes one of the undone.
        """
        hay = [x for x in self.copias() if not x["rehacible"]]
        total, fuera, utiles = sum(x["bytes"] for x in hay), [], [x for x in hay if not x["deshecha"]]
        quedan = len(hay)
        for x in [x for x in reversed(hay) if x["deshecha"]] + utiles[::-1]:
            muchas = 0 < cuantas < quedan
            if not muchas and not (0 < limite < total and (x["deshecha"] or quedan > MINIMO_COPIAS)):
                break
            fuera.append(x["carpeta"])
            total -= x["bytes"]
            quedan -= 1
        return self.borrar_copias(fuera) if fuera else 0

    def ultimo_cambio(self):
        """Return (folder, info) of the last change not undone yet, or (None, None)."""
        base = self.raiz / COPIAS
        for c in sorted(base.iterdir(), reverse=True) if base.is_dir() else []:
            if (c / "info.json").is_file() and not (c / "deshecho").exists():
                return c, json.loads((c / "info.json").read_text(encoding="utf-8"))
        return None, None

    def deshacer(self, copia=None):
        """Undo the last change, whose backup folder can be given if it is known, and return its description.

        Raises ErrorGestor, touching nothing, if the files have changed since.
        """
        copia = copia or self.ultimo_cambio()[0]
        if not copia:
            raise ErrorGestor(tr("No hay ningún cambio que deshacer."))
        datos = json.loads((copia / "info.json").read_text(encoding="utf-8"))
        if "cambiados" in datos:
            self._intercambiar(copia, datos, False)
            (copia / "deshecho").write_text("1")
            return datos["cambio"]
        if "nuevos" in datos:
            hay = [x for x in datos["nuevos"] if (self.raiz / x["archivo"]).exists()]
            de_plugins = [x["archivo"] for x in hay if x["archivo"].startswith(PLUGINS + "/")]
            if de_plugins:
                self._comprobar_cerrado()
            for x in hay:
                if x["archivo"] in de_plugins:
                    continue  # they may keep their settings in their own folder
                if hashlib.sha256((self.raiz / x["archivo"]).read_bytes()).hexdigest() != x["sha"]:
                    raise ErrorGestor(tr("{} ha cambiado desde que se instaló, así que no lo quito.", x["archivo"]))
            self._aplicar([(self.raiz / x["archivo"], copia / BORRADO / x["archivo"]) for x in hay],
                          self._quitar_comunes(copia, de_plugins))
            self._quitar_vacias(hay)
            (copia / "deshecho").write_text("1")
            return datos["cambio"]
        lista = datos["varios"] if "varios" in datos else [dict(datos, copia="original.def")]
        motif, config = datos.get("motif"), self.raiz / "save" / "config.ini"
        if motif and self._leer(config).get("config", {}).get("motif", "") != motif["despues"]:
            raise ErrorGestor(tr("El screenpack se ha cambiado después por otro lado, así que no lo toco."))
        for x in lista:
            ruta = self.raiz / x["archivo"]
            if not ruta.is_file() or hashlib.sha256(ruta.read_bytes()).hexdigest() != x["sha_despues"]:
                raise ErrorGestor(tr("{} se ha modificado después por otro lado, así que no lo toco para no "
                                     "perder esos cambios.\n\nLa copia original está en:\n{}",
                                     x['archivo'], copia / x['copia']))
        vuelven = [(copia / BORRADO / x, self.raiz / x) for x in datos.get("borrados", [])]
        for origen, p in vuelven:
            if p.exists() or not origen.exists():
                raise ErrorGestor(tr("No puedo devolver {}: ya hay otra cosa en su sitio o falta la copia.",
                                     self.rel(p)))
        if "renombrado" in datos:
            vieja, nueva = (self.raiz / x for x in datos["renombrado"])
            if vieja.exists() or not nueva.is_file():
                raise ErrorGestor(tr("No puedo devolver su nombre a {}: la canción ya no está donde la dejé.",
                                     datos["renombrado"][0]))
            vuelven.append((nueva, vieja))
        for i, x in enumerate(lista):  # for rehacer()
            (copia / f"despues{i}").write_bytes((self.raiz / x["archivo"]).read_bytes())
        escritos = [(self.raiz / x["archivo"], (copia / x["copia"]).read_bytes()) for x in lista]
        if motif:  # only that line: the game itself rewrites the rest of the file
            escritos.append((config, poner_claves(config.read_bytes(), "config", {"motif": motif["antes"]})))
        self._aplicar(vuelven, escritos + self._devolver_comunes(copia))
        (copia / "deshecho").write_text("1")
        return datos["cambio"]

    def rehacer(self, copia=None):
        """Do again the last change undone, whose backup folder can be given if it is known; return its description.

        Raises ErrorGestor, touching nothing, if the files are not as they were left when undoing it.
        """
        if not copia:
            hay = [x["carpeta"] for x in self.copias() if x["rehacible"]]
            if not hay:
                raise ErrorGestor(tr("No hay ningún cambio que rehacer."))
            copia = self.raiz / COPIAS / hay[-1]
        datos = json.loads((copia / "info.json").read_text(encoding="utf-8"))
        if "cambiados" in datos:
            self._intercambiar(copia, datos, True)
            (copia / "deshecho").unlink()
            return datos["cambio"]
        motif, config = datos.get("motif"), self.raiz / "save" / "config.ini"
        lista = [] if "nuevos" in datos else datos["varios"] if "varios" in datos else [
            dict(datos, copia="original.def")]
        for x in lista:
            ruta = self.raiz / x["archivo"]
            if not ruta.is_file() or ruta.read_bytes() != (copia / x["copia"]).read_bytes():
                raise ErrorGestor(tr("{} ha cambiado desde que se deshizo, así que no lo toco.", x["archivo"]))
        if motif and self._leer(config).get("config", {}).get("motif") != motif["antes"]:
            raise ErrorGestor(tr("El screenpack se ha cambiado después por otro lado, así que no lo toco."))
        van = [(self.raiz / x, copia / BORRADO / x) for x in datos.get("borrados", [])]
        van += [(p, self.raiz / x["archivo"]) for x in datos.get("nuevos", [])
                for p in [copia / BORRADO / x["archivo"]] if p.exists()]
        if "renombrado" in datos:
            van.append(tuple(self.raiz / x for x in datos["renombrado"]))
        for origen, p in van:
            if p.exists() or not origen.exists():
                raise ErrorGestor(tr("No puedo mover {}: ya hay otra cosa en su sitio o falta el archivo.",
                                     origen.name))
        escritos = [(self.raiz / x["archivo"], (copia / f"despues{i}").read_bytes()) for i, x in enumerate(lista)]
        if motif:
            escritos.append((config, poner_claves(config.read_bytes(), "config", {"motif": motif["despues"]})))
        escritos += self._devolver_comunes(copia) if "nuevos" in datos else self._quitar_comunes(
            copia, datos.get("borrados", []))
        self._aplicar(van, escritos)
        (copia / "deshecho").unlink()
        for i in range(len(lista)):  # they are only needed while it is undone
            (copia / f"despues{i}").unlink()
        return datos["cambio"]

    def pasos(self, carpeta):
        """Return the backups to go through to restore one, in order, and whether they are done again.

        For a change that stands, they are all the newer ones and itself, to be undone. For one that can be done again,
        all those undone before it and itself. There are none if it can't be restored.
        """
        hay = self.copias()
        x = next((x for x in hay if x["carpeta"] == carpeta), None)
        if not x or x["deshecha"] and not x["rehacible"] or not (self.raiz / COPIAS / carpeta / "info.json").is_file():
            return [], False
        if x["rehacible"]:
            return [y for y in reversed(hay) if y["rehacible"] and y["carpeta"] <= carpeta], True
        return [y for y in hay if not y["deshecha"] and y["carpeta"] >= carpeta
                and (self.raiz / COPIAS / y["carpeta"] / "info.json").is_file()], False

    def restaurar(self, carpeta):
        """Leave the game as it was before a change, or after it if it is undone; return how many were gone through.

        If one of the steps can't be taken, those already taken are reverted and ErrorGestor says which one it is.
        """
        pasos, adelante = self.pasos(carpeta)
        if not pasos:
            raise ErrorGestor(tr("Ese cambio ya se deshizo y después hiciste otros, así que no se puede rehacer."))
        ir, volver = (self.rehacer, self.deshacer) if adelante else (self.deshacer, self.rehacer)
        for i, x in enumerate(pasos):
            try:
                ir(self.raiz / COPIAS / x["carpeta"])
            except (ErrorGestor, OSError) as e:
                for y in reversed(pasos[:i]):
                    volver(self.raiz / COPIAS / y["carpeta"])
                raise ErrorGestor(tr("No he cambiado nada, porque no se puede pasar de este cambio:\n\n{} · {}\n\n{}",
                                     x["fecha"], x["cambio"], e)) from None
        return len(pasos)


# ---------------------------------------------------------------- song playback
# A minimal ctypes wrapper around MFPlay. The numbers given to _llamar() are positions in the IMFPMediaPlayer
# method table.

class Reproductor:
    """Plays a song with the player built into Windows (MFPlay)."""

    PARADO, SONANDO, PAUSADO = 1, 2, 3

    class _Valor(ctypes.Structure):
        """The PROPVARIANT structure, which MFPlay uses for positions in time."""

        _fields_ = [("tipo", ctypes.c_ushort), ("_", ctypes.c_ushort * 3), ("n", ctypes.c_longlong),
                    ("_2", ctypes.c_longlong)]

    def __init__(self):
        """Start with no song open."""
        self.p = None

    def _llamar(self, n, *args):
        """Call method n of the IMFPMediaPlayer interface.

        'args' are (type, value) pairs.
        """
        V = ctypes.c_void_p
        tabla = ctypes.cast(ctypes.cast(self.p, ctypes.POINTER(V))[0], ctypes.POINTER(V))
        return ctypes.WINFUNCTYPE(ctypes.c_long, V, *(t for t, _ in args))(tabla[n])(self.p, *(v for _, v in args))

    def abrir(self, ruta, volumen):
        """Start playing a file; return False if Windows cannot handle it."""
        self.cerrar()
        V = ctypes.c_void_p
        try:
            ctypes.WinDLL("ole32").CoInitializeEx(None, 2)
            crear = ctypes.WinDLL("mfplay").MFPCreateMediaPlayer
        except (OSError, AttributeError):  # not Windows, or it lacks the player
            return False
        crear.argtypes = [ctypes.c_wchar_p, ctypes.c_int, ctypes.c_uint, V, V, ctypes.POINTER(V)]
        crear.restype = ctypes.c_long
        p = V()
        if crear(str(ruta), 0, 0, None, None, ctypes.byref(p)) < 0 or not p:
            return False
        self.p = p
        self.volumen(volumen)
        if self._llamar(3) < 0:
            self.cerrar()
            return False
        return True

    def volumen(self, v):
        """Set the volume, from 0 to 1."""
        if self.p:
            self._llamar(20, (ctypes.c_float, v))

    def pausar(self, si):
        """Pause the song, or resume it."""
        if self.p:
            self._llamar(4 if si else 3)

    def estado(self):
        """Return the player state: 0, PARADO, SONANDO or PAUSADO."""
        e = ctypes.c_int()
        if self.p:
            self._llamar(13, (ctypes.POINTER(ctypes.c_int), ctypes.byref(e)))
        return e.value

    def _tiempo(self, n):
        """Return, in seconds, the time given by method n of the player."""
        v = self._Valor()
        if self.p:
            self._llamar(n, (ctypes.c_void_p, (ctypes.c_byte * 16)()),
                         (ctypes.POINTER(self._Valor), ctypes.byref(v)))
        return v.n / 1e7

    def posicion(self):
        """Return the current position in seconds."""
        return self._tiempo(8)

    def duracion(self):
        """Return the length of the song in seconds."""
        return self._tiempo(9)

    def ir(self, segundos):
        """Jump to a position in seconds."""
        if self.p:
            v = self._Valor(tipo=20, n=int(segundos * 1e7))
            self._llamar(7, (ctypes.c_void_p, (ctypes.c_byte * 16)()), (ctypes.POINTER(self._Valor), ctypes.byref(v)))

    def cerrar(self):
        """Shut the player down and release it."""
        if self.p:
            self._llamar(38)
            self._llamar(2)
            self.p = None


# ---------------------------------------------------------------- window
# Everything else lives inside ventana(), so its classes and functions share root, g (the Gestor), px(), estado
# and the tabs. CAMPOS defines the fields of each form.

VISIBLE = ["Visible", "Invisible, pero se puede elegir", "Oculto hasta desbloquearlo",
           "Interrogación hasta desbloquearlo"]
LISTAS = {  # type: {value in select.def: text in the form}; they never hold anything the game can't read
    "ia": {"": "La del juego", "1": "1 (muy fácil)", **{str(n): str(n) for n in range(2, 8)}, "8": "8 (muy difícil)"},
    "rondas": {"": "Las del juego", **{str(n): str(n) for n in range(1, 6)}},
    "visible": {str(n or ""): t for n, t in enumerate(VISIBLE)},
}
CAMPOS = {  # key, label, help, type
    "characters": [
        ("order", "Order de rival",
         "En qué tanda de combates puede tocarte como rival: los de order 1 salen primero, luego los de 2…\n\n"
         "0 = no saldrá nunca de rival (tú sí puedes elegirlo).\n"
         "1 = lo normal.\n\nCuántos combates hay de cada order se decide en la pestaña Order.", "order"),
        ("ordersurvival", "Order en Supervivencia",
         "Lo mismo, pero solo para el modo Supervivencia, que no mira el otro order.\n\n"
         "0 = no saldrá nunca en Supervivencia.\n1 = lo normal.", "order"),
        ("stage", "Stage", "Dónde se pelea cuando es tu rival. Con varios, sale uno al azar.", "stages"),
        ("music", "Música", "La canción que suena cuando es tu rival, en lugar de la del stage.", "musica"),
        ("ai", "Nivel de IA", "Lo difícil que es como rival, siempre igual. «La del juego» usa la dificultad "
         "que tengas puesta en las opciones del juego.", "ia"),
        ("rounds", "Rondas", "Cuántas rondas tienes que ganarle para vencerlo.", "rondas"),
        ("time", "Tiempo", "Segundos que dura cada ronda contra él. Vacío = el del juego.", "tiempo"),
        ("hidden", "Casilla", "Cómo se ve en la pantalla de selección de personajes.", "visible"),
        ("exclude", "Solo como rival, sin casilla",
         "No ocupa sitio en la pantalla de selección, pero puede tocarte como rival.", "si"),
    ],
    "extrastages": [
        ("order", "Order del stage",
         "Los rivales que no tienen un stage propio pelean en uno que tenga su mismo order.\n\n"
         "0 = no se reparte a ninguno de los que salen (tú sí puedes elegirlo).\n1 = lo normal.", "order"),
        ("music", "Música extra", "Una segunda canción, que se guarda en select.def y se suma a la del stage: "
         "el juego elige entre las dos. Lo normal es dejarla vacía.", "musica"),
    ],
}
OTROS = ("otros", "Otros", "Parámetros de select.def que no tienen campo propio, separados por comas. Por ejemplo: "
         "select=/s. Lo normal es no tocarlo.", "otros")
NOMBRE_MODO = {"arcade": "Arcade", "team": "Arcade por equipos", "timeattack": "Contrarreloj",
               "survival": "Supervivencia"}


def valido(tipo, v):
    """Tell whether a form value can be written for its field type."""
    if not v:
        return True
    if tipo in ("order", "tiempo"):
        return entero(v) is not None
    return True


def leer_ajustes(raiz):
    """Return the saved settings, or {} if there are none or they are damaged."""
    try:
        d = json.loads((Path(raiz) / AJUSTES).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def ventana(raiz, g=None, ficha=0, sitio=None):
    """Open the window. Changing the language creates it again with the same Gestor.

    'ficha' is the tab to show and 'sitio' the window geometry.
    """
    global idioma
    import tkinter as tk
    from tkinter import filedialog, font as tkfont, messagebox, ttk

    if sys.platform == "win32":
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass

    if g is None:
        idioma = leer_ajustes(raiz).get("idioma")
        idioma = idioma if idioma in IDIOMAS else idioma_sistema()
    listas = {k: {v: tr(t) for v, t in d.items()} for k, d in LISTAS.items()}
    root = tk.Tk()
    root.title(tr("Gestor Ikemen GO"))
    escala = root.winfo_fpixels("1i") / 96

    def px(n):
        """Scale a size in pixels to the display's DPI."""
        return int(n * escala)

    ancho = min(px(1190), root.winfo_screenwidth() - px(40))
    alto = min(px(880), root.winfo_screenheight() - px(100))
    root.geometry(sitio or f"{ancho}x{alto}")
    root.minsize(min(px(900), ancho), min(px(560), alto))
    ttk.Style().configure("Treeview", rowheight=px(23))
    ttk.Style().configure("Fotos.Treeview", rowheight=px(50))
    ttk.Style().configure("Nota.TLabel", foreground="#666666")
    ttk.Style().configure("Aviso.TLabel", foreground="#b00020")
    ttk.Style().configure("Ayuda.TLabel", foreground="#1a5fb4")

    try:
        g = g or Gestor(raiz)
    except (ErrorGestor, OSError) as e:
        root.withdraw()
        messagebox.showerror(tr("Gestor Ikemen GO"), str(e))
        return

    estado = tk.StringVar()

    def intentar(accion):
        """Run an action; if it fails, show why and return False."""
        try:
            accion()
            return True
        except (ErrorGestor, OSError) as e:
            messagebox.showerror(tr("No se ha podido hacer"), str(e))
            return False

    def guardar_ajuste(k, v):
        """Save one setting, keeping the others."""
        g._escribir(g.raiz / AJUSTES, json.dumps({**leer_ajustes(g.raiz), k: v}).encode())

    def tabla(padre, columnas, arbol=None, **kw):
        """Create a Treeview with scrollbar and return (frame, tree).

        Columns are (id, heading, width, stretch); 'arbol' is the (heading, width) of the tree column.
        """
        marco = ttk.Frame(padre)
        t = ttk.Treeview(marco, columns=[c[0] for c in columnas],
                         show="tree headings" if arbol else "headings", **kw)
        if arbol:
            t.heading("#0", text=arbol[0], anchor="w")
            t.column("#0", width=px(arbol[1]), stretch=True, anchor="w")
        for cid, rotulo, anchura, estira in columnas:
            t.heading(cid, text=rotulo, anchor="w")
            t.column(cid, width=px(anchura), stretch=estira, anchor="w")
        barra = ttk.Scrollbar(marco, command=t.yview)
        t.configure(yscrollcommand=barra.set)
        barra.pack(side="right", fill="y")
        t.pack(side="left", fill="both", expand=True)
        t.tag_configure("gris", foreground="#999999")
        t.tag_configure("mal", foreground="#b00020")
        t.tag_configure("destino", background="#cde6ff")
        return marco, t

    def ayuda(padre, texto_ayuda):
        """Create an (i) that shows a text while the mouse is over it, or after a click."""
        l = ttk.Label(padre, text="ⓘ", style="Ayuda.TLabel", cursor="question_arrow")
        l.texto = texto_ayuda

        def quitar(_=None):
            """Hide the text."""
            if getattr(l, "globo", None):
                l.globo.destroy()
                l.globo = None

        def mostrar_ayuda(_):
            """Show the text next to the (i), without leaving the screen."""
            quitar()
            w = l.globo = tk.Toplevel(l)
            w.overrideredirect(True)
            w.attributes("-topmost", True)
            tk.Label(w, text=texto_ayuda, justify="left", wraplength=px(280), bg="#ffffe6", fg="black", bd=1,
                     relief="solid", padx=px(8), pady=px(6)).pack()
            w.update_idletasks()
            x = min(l.winfo_rootx(), l.winfo_screenwidth() - w.winfo_reqwidth() - px(8))
            y = l.winfo_rooty() + l.winfo_height() + px(4)
            if y + w.winfo_reqheight() > l.winfo_screenheight():
                y = l.winfo_rooty() - w.winfo_reqheight() - px(4)
            w.geometry(f"+{max(0, x)}+{max(0, y)}")
        l.bind("<Enter>", mostrar_ayuda)
        l.bind("<Button-1>", mostrar_ayuda)
        l.bind("<Leave>", quitar)
        l.bind("<Destroy>", quitar)
        return l

    def sin_rueda(w):
        """Keep the mouse wheel from changing a value by accident."""
        w.bind("<MouseWheel>", lambda e: "break")
        return w

    def numerico(padre, v, desde, hasta):
        """Create a number box that only accepts digits (and a minus sign if 'desde' is negative)."""
        patron = rf"{'-?' if desde < 0 else ''}\d{{0,{len(str(hasta))}}}"
        w = ttk.Spinbox(padre, textvariable=v, from_=desde, to=hasta, width=4, validate="key", justify="center",
                        validatecommand=(root.register(lambda t: bool(re.fullmatch(patron, t))), "%P"))
        return sin_rueda(w)

    def buscador(padre, al_cambiar):
        """Create a search box that calls al_cambiar() as you type; return (frame, variable).

        The Esc key and the x button clear it.
        """
        f, v = ttk.Frame(padre), tk.StringVar(padre)
        f.var = v  # Tk does not keep the variable alive by itself
        ttk.Label(f, text=tr("Buscar:")).pack(side="left", padx=(0, px(4)))
        ttk.Button(f, text="✕", width=3, command=lambda: v.set("")).pack(side="right", padx=(px(4), 0))
        f.campo = ttk.Entry(f, textvariable=v)
        f.campo.pack(side="left", fill="x", expand=True)

        def limpiar(_):
            """Clear the text, without passing the key on to the dialog."""
            v.set("")
            return "break"

        f.campo.bind("<Escape>", limpiar)
        v.trace_add("write", lambda *_: al_cambiar())
        return f, v

    pie_general = ttk.Frame(root, padding=px(8))
    pie_general.pack(side="bottom", fill="x")
    ttk.Label(pie_general, textvariable=estado).pack(side="left")

    # ---- song playback, from any tab
    # There is a single Sonido. Whatever shows a play button adds a function to sonido.avisar to be refreshed.

    class Sonido:
        """The playback bar shown at the bottom while a song plays."""

        def __init__(self):
            """Build the bar, hidden until something plays, with the saved volume."""
            self.r, self.archivo, self.avisar, self.vez = Reproductor(), None, [], 0
            try:
                v = min(100, max(0, int(leer_ajustes(g.raiz).get("volumen", 50))))
            except (TypeError, ValueError):
                v = 50
            f = self.marco = ttk.Frame(root, padding=(px(8), px(6), px(8), 0))
            self.b = ttk.Button(f, width=3, command=self.pausa)
            self.b.pack(side="left")
            ttk.Button(f, text="■", width=3, command=self.parar).pack(side="left", padx=px(4))
            self.nombre = ttk.Label(f, font=("Segoe UI", 9, "bold"), width=46)
            self.nombre.pack(side="left", padx=px(6))
            self.vol = tk.DoubleVar(value=v)
            e = ttk.Scale(f, variable=self.vol, from_=0, to=100, length=px(90),
                          command=lambda _: self.r.volumen(self.nivel()))
            e.pack(side="right")
            e.bind("<ButtonRelease-1>", lambda _: intentar(lambda: guardar_ajuste("volumen", round(self.vol.get()))))
            ttk.Label(f, text=tr("Volumen")).pack(side="right", padx=(px(14), px(4)))
            self.reloj = ttk.Label(f, width=12, anchor="e")
            self.reloj.pack(side="right")
            self.pos, self.tirando = tk.DoubleVar(), False
            self.linea = ttk.Scale(f, variable=self.pos, from_=0, to=1)
            self.linea.pack(side="left", fill="x", expand=True)
            self.linea.bind("<ButtonPress-1>", self.saltar)
            self.linea.bind("<B1-Motion>", self.saltar)
            self.linea.bind("<ButtonRelease-1>", self.soltar)

        def nivel(self):
            """Return the volume from 0 to 1, curved so that it sounds even to the ear."""
            return (self.vol.get() / 100) ** 2  # the ear hears an even change

        def es(self, archivo):
            """Tell whether a file is the one playing now."""
            return bool(archivo) and self.archivo == archivo

        def tocar(self, archivo):
            """Play a file, or stop it if it is already playing."""
            if not archivo or self.es(archivo):
                self.parar()
                return
            self.parar()
            fallo = g.fallo_cancion(archivo) if archivo.is_file() else tr("no existe")
            midi = archivo.suffix.lower() in (".mid", ".midi")
            if fallo and not midi:
                messagebox.showerror(tr("Escuchar"), tr("«{}» no sonará: {}.", archivo.name, fallo))
            elif self.r.abrir(archivo, self.nivel()):
                self.archivo, self.inicio, self.sono = archivo, time.monotonic(), False
                self.nombre.config(text="♪ " + archivo.stem)
                self.marco.pack(side="bottom", fill="x", before=fichas)
                self.vez += 1
                self.mirar(self.vez)
            else:
                self.sin_reproductor(archivo)
            self.cambio()

        def sin_reproductor(self, archivo):
            """Offer to open a file Windows cannot play here in the user's music player."""
            if sys.platform == "win32" and messagebox.askyesno(tr("Escuchar"), tr(
                    "Windows no sabe tocar «{}» aquí dentro. ¿Abrirla con tu programa de música?", archivo.name)):
                intentar(lambda: os.startfile(archivo))

        def cambio(self):
            """Refresh the pause button and everything that shows what is playing."""
            self.b.config(text="▶" if self.r.estado() == Reproductor.PAUSADO else "❚❚")
            for a in self.avisar:
                a()

        def mirar(self, vez):
            """Move the clock and notice when the song ends or never starts.

            'vez' identifies the playback, so the timer of an earlier song stops by itself.
            """
            if vez != self.vez or not self.archivo:
                return
            e, dur, pos = self.r.estado(), self.r.duracion(), self.r.posicion()
            self.sono = self.sono or e == Reproductor.SONANDO
            if not self.sono and time.monotonic() - self.inicio > 4:
                archivo = self.archivo
                self.parar()
                self.sin_reproductor(archivo)
                return
            if self.sono and e in (0, Reproductor.PARADO):
                self.parar()
                return
            if not self.tirando:
                self.linea.config(to=max(dur, .1))
                self.pos.set(pos)

            def reloj(x):
                """Format seconds as minutes:seconds."""
                return f"{int(x) // 60}:{int(x) % 60:02}"

            self.reloj.config(text=f"{reloj(self.pos.get())} / {reloj(dur)}")
            root.after(200, lambda: self.mirar(vez))

        def pausa(self):
            """Pause or resume the song."""
            self.r.pausar(self.r.estado() != Reproductor.PAUSADO)
            root.after(60, self.cambio)

        def saltar(self, ev):
            """Drag the position slider to the pointer, without seeking yet."""
            self.tirando = True
            margen = px(8)
            f = (ev.x - margen) / max(1, self.linea.winfo_width() - 2 * margen)
            self.pos.set(min(1, max(0, f)) * float(self.linea.cget("to")))
            return "break"

        def soltar(self, _):
            """Seek to the chosen position when the slider is released."""
            self.r.ir(self.pos.get())
            root.after(250, lambda: setattr(self, "tirando", False))
            return "break"

        def parar(self):
            """Stop the song and hide the bar."""
            sonaba, self.archivo = self.archivo, None
            self.r.cerrar()
            self.marco.pack_forget()
            if sonaba:
                self.cambio()

    def boton_oir(padre, archivo):
        """Create a play/stop button for the song that archivo() returns."""
        b = ttk.Button(padre, width=3, command=lambda: sonido.tocar(archivo()))

        def poner():
            """Update the button's icon and state."""
            a = archivo()
            b.config(text="■" if sonido.es(a) else "▶")
            b.state(["!disabled" if a else "disabled"])
        sonido.avisar.append(poner)
        b.poner = poner
        poner()
        return b

    def con_nombre_valido(cancion, malos=r"[,;#]"):
        """Offer to fix a song name the game cannot read.

        Returns the name to use, or None if it was not fixed. 'malos' is the regex of forbidden characters.
        """
        if not re.search(malos, cancion):
            return cancion
        if cancion not in g.canciones or not messagebox.askyesno(tr("Arreglar el nombre"), tr(
                "El juego no puede leer comas, puntos y coma ni almohadillas en el nombre de una canción:\n\n{}\n\n"
                "¿Cambiar el nombre del archivo a este?\n\n{}", cancion, g.nombre_valido(cancion))):
            return None
        sonido.parar()  # Windows won't rename a file that is playing
        antes, nueva = g.select.read_bytes(), []
        if not intentar(lambda: nueva.append(g.arreglar_cancion(cancion))):
            return None
        if g.select.read_bytes() != antes:
            g.recargar()
            g.escanear()
            pers.pintar()
            stgs.pintar()
        else:
            g.escanear()
        return nueva[0]

    sonido = Sonido()
    fichas = ttk.Notebook(root)
    fichas.pack(fill="both", expand=True, padx=px(8), pady=(px(8), 0))

    # ---- list of what is not loaded yet
    # The bottom half of the Characters and Stages tabs. It only collects ticks; adding is done by the function
    # given to it.

    class Lista:
        """The tickable list of what is on disk but not in the game."""

        def __init__(self, padre, boton, vacio, premarcar, al_anadir):
            """Build the list and its buttons.

            'premarcar' ticks new items by default; 'al_anadir' receives the ticked ones.
            """
            self.vacio, self.premarcar = vacio, premarcar
            self.items, self.marcas = [], {}
            f = self.marco = ttk.Frame(padre)
            cab = ttk.Frame(f)
            cab.pack(fill="x", pady=(px(6), px(4)))
            self.aviso = ttk.Label(cab)
            self.aviso.pack(side="left")
            self.boton = ttk.Button(cab, text=boton, command=lambda: al_anadir(self.marcados()))
            self.boton.pack(side="right")
            ttk.Button(cab, text=tr("Desmarcar todos"), command=lambda: self.todos(False)).pack(side="right",
                                                                                                padx=px(6))
            ttk.Button(cab, text=tr("Marcar todos"), command=lambda: self.todos(True)).pack(side="right")
            ttk.Button(cab, text=tr("Instalar desde archivo…"), command=instalar_paquetes).pack(
                side="right", padx=px(6))
            m, self.t = tabla(f, [("x", "", 34, False), ("n", tr("Nombre"), 260, True), ("a", tr("Autor"), 160, True),
                                  ("e", tr("Se añadirá como"), 380, True)], height=3)
            m.pack(fill="both", expand=True)
            self.t.bind("<Button-1>", self.clic)
            self.t.bind("<space>", lambda e: self.alternar(self.t.selection()))

        def cargar(self, items):
            """Show the given items, keeping the ticks of those already listed."""
            previas = {self.items[int(i)]["ruta"]: v for i, v in self.marcas.items()}
            self.items = items
            self.t.delete(*self.t.get_children())
            self.marcas = {}
            for i, e in enumerate(items):
                self.marcas[str(i)] = not e["falta"] and previas.get(e["ruta"], self.premarcar and not e["nota"])
                nombre = e["nombre"] + (f"  ({e['nota']})" if e["nota"] else "")
                destino = tr("No se puede: falta {}", ', '.join(e['falta'])) if e["falta"] else e["entrada"]
                self.t.insert("", "end", iid=str(i), values=("", nombre, e["autor"], destino),
                              tags=("gris",) if e["falta"] else ())
            self.aviso.config(text=tr("Sin cargar en el juego ({}):", len(items)) if items else self.vacio)
            self.pintar()

        def pintar(self):
            """Redraw the tick boxes and enable the add button if any is ticked."""
            for i, v in self.marcas.items():
                self.t.set(i, "x", "✕" if self.items[int(i)]["falta"] else "☑" if v else "☐")
            self.boton.state(["!disabled" if any(self.marcas.values()) else "disabled"])

        def alternar(self, ids):
            """Toggle the given rows, except those with missing files."""
            for i in ids:
                self.marcas[i] = not self.marcas[i] and not self.items[int(i)]["falta"]
            self.pintar()

        def clic(self, ev):
            """Toggle the row under the pointer."""
            fila = self.t.identify_row(ev.y)
            if fila:
                self.alternar([fila])

        def todos(self, valor):
            """Tick or untick every row; those with a note are only ticked by hand."""
            # Items with a note (variants, etc.) are only ticked by hand
            self.marcas = {i: valor and not self.items[int(i)]["nota"] and not self.items[int(i)]["falta"]
                           for i in self.marcas}
            self.pintar()

        def marcar(self, destinos):
            """Tick what has just been installed, except variants."""
            for i, e in enumerate(self.items):
                if any(norm(e["ruta"] + "/").startswith(norm(x + "/")) for x in destinos):
                    self.marcas[str(i)] = not e["falta"] and not e["nota"]
                    self.t.see(str(i))
            self.pintar()

        def marcados(self):
            """Return the ticked items."""
            return [e for i, e in enumerate(self.items) if self.marcas[str(i)]]

    # ---- form for one or several entries
    # Built from CAMPOS: a row per field with its label, its (i) and a control that can't hold a wrong value. Edits
    # go straight to the model, in cambio(); invalid fields wait in self.malos and block saving. What lives in the
    # files of a character or stage is different and is written at once: a stage's own music, and the menu colour
    # and the victory quotes of a character. Those rows are hidden when there is nothing to edit.

    class Formulario:
        """The form that edits one or several entries at once."""

        def __init__(self, padre, seccion, al_cambiar):
            """Build the fields of a section; 'al_cambiar' is called after each change."""
            self.seccion, self.al_cambiar = seccion, al_cambiar
            self.entradas, self.cargando, self.malos = [], False, set()
            self.claves = {c[0] for c in CAMPOS[seccion]}
            self.base = "chars/" if seccion == "characters" else "stages/"
            f = self.marco = ttk.Frame(padre, padding=(px(10), 0, 0, 0), width=px(310))
            f.pack_propagate(False)  # fixed width even with long texts
            pers = seccion == "characters"
            self.caja = (px(100), px(104)) if pers else (px(296), px(130))
            cab = ttk.Frame(f, height=px(106)) if pers else f
            if pers:  # fixed height: fields stay put when the character changes
                cab.pack_propagate(False)
                cab.pack(fill="x")
            self.imagen = ttk.Label(cab)
            self.imagen.pack(side="right" if pers else "top", anchor="n")
            largo = px(185 if pers else 290)
            self.nombre = ttk.Label(cab, font=("Segoe UI", 11, "bold"), wraplength=largo)
            self.nombre.pack(anchor="w")
            self.nota = ttk.Label(cab, style="Nota.TLabel", wraplength=largo)
            self.nota.pack(anchor="w", pady=(0, px(4)))
            self.propia = None
            self.vars, self.widgets, self.notas, self.textos = {}, {}, {}, {}
            f = self.rejilla = ttk.Frame(f)
            f.pack(fill="x", pady=(px(4), 0))
            f.columnconfigure(1, weight=1)
            self.filas = {}
            if not pers:
                n, _ = self._rotulo(tr("Música"), tr(
                    "La canción del stage. Se guarda al elegirla en su archivo .def. Si eliges un grupo entero, o "
                    "varios stages, se pone en todos."))
                fila = ttk.Frame(f)
                fila.grid(row=n, column=1, sticky="ew", pady=px(2))
                self.propia = tk.StringVar(fila)  # its path, as written in the .def
                boton_oir(fila, lambda: self.sonido_de(self.propia.get())).pack(side="right", padx=(px(4), 0))
                self.b_propia = ttk.Button(fila, command=self.elegir_propia)
                self.b_propia.pack(side="left", fill="x", expand=True)
            if pers:
                self._fila_boton("color", tr("Color en el menú"), tr(
                    "El color con el que sale en la pantalla de selección, que es también el que usa primero cuando es "
                    "tu rival. Se guarda al elegirlo en su archivo .def (pal.defaults)."), self.elegir_color)
            for k, rotulo, texto_ayuda, tipo in [*CAMPOS[seccion], OTROS]:
                v = self.vars[k] = tk.StringVar(f)
                self.widgets[k] = self._campo(k, tr(rotulo), tr(texto_ayuda), tipo, v)
                if tipo != "stages":
                    v.trace_add("write", lambda *_, k=k, tipo=tipo: self.cambio(k, tipo))
                if k == "music" and pers:
                    b = ttk.Button(f, text=tr("Copiar a sus variantes…"), command=self.copiar_a_variantes)
                    self.filas["variantes"] = [b]
                    b.grid(row=f.grid_size()[1], column=1, sticky="ew", pady=px(2))
            if pers:
                self._fila_boton("frases", tr("Frases de victoria"), tr(
                    "Lo que dice al ganar. Están en los archivos del personaje, en [Quotes], y se guardan al "
                    "aceptar."), self.editar_frases)
            self.error = ttk.Label(self.marco, style="Aviso.TLabel", wraplength=px(290))
            self.error.pack(anchor="w", pady=(px(6), 0))

        def _rotulo(self, rotulo, texto_ayuda):
            """Start a row with a label and its (i); return (row number, its widgets)."""
            f = self.rejilla
            n = f.grid_size()[1]
            m = ttk.Frame(f)
            m.grid(row=n, column=0, sticky="w", pady=px(2), padx=(0, px(6)))
            ttk.Label(m, text=rotulo).pack(side="left")
            ayuda(m, texto_ayuda).pack(side="left", padx=(px(3), 0))
            return n, [m]

        def _fila_boton(self, k, rotulo, texto_ayuda, accion):
            """Add a row with a button for something kept in the character's files."""
            n, fila = self._rotulo(rotulo, texto_ayuda)
            b = ttk.Button(self.rejilla, command=accion)
            b.grid(row=n, column=1, sticky="ew", pady=px(2))
            self.filas[k] = [*fila, b]

        def _ver_fila(self, k, texto_boton):
            """Show a row with that text on its button, or hide it if it is None."""
            for w in self.filas[k]:
                w.grid() if texto_boton is not None else w.grid_remove()
            if texto_boton:
                self.filas[k][-1].config(text=texto_boton)

        def _campo(self, k, rotulo, texto_ayuda, tipo, v):
            """Add the row of a select.def field and return its control."""
            f = self.rejilla
            if tipo == "si":
                n = f.grid_size()[1]
                m = ttk.Frame(f)
                m.grid(row=n, column=0, columnspan=2, sticky="w", pady=px(2))
                w = ttk.Checkbutton(m, text=rotulo, variable=v, onvalue="1", offvalue="")
                w.pack(side="left")
                ayuda(m, texto_ayuda).pack(side="left", padx=(px(3), 0))
                return w
            n, _ = self._rotulo(rotulo, texto_ayuda)
            m = ttk.Frame(f)
            m.grid(row=n, column=1, sticky="ew", pady=px(2))
            if tipo in ("order", "tiempo"):
                w = numerico(m, v, *((0, 99) if tipo == "order" else (1, 999)))
                w.pack(side="left")
                w.bind("<FocusOut>", lambda e: self.restaurar(k))
                self.notas[k] = ttk.Label(m, style="Nota.TLabel")
                self.notas[k].pack(side="left", padx=(px(6), 0))
                return w
            if tipo == "stages":
                w = ttk.Button(m, textvariable=v, command=self.elegir_stages)
            elif tipo in listas:
                w = sin_rueda(ttk.Combobox(m, textvariable=v, values=list(listas[tipo].values()), state="readonly"))
                w.bind("<<ComboboxSelected>>", lambda e: w.selection_clear())
            elif tipo == "musica":
                boton_oir(m, lambda: self.sonido_de(v.get())).pack(side="right", padx=(px(4), 0))
                self.textos[k] = tk.StringVar(f)
                w = ttk.Button(m, textvariable=self.textos[k], command=lambda: self.elegir_musica(v))
            else:
                w = ttk.Entry(m, textvariable=v)
            w.pack(side="left", fill="x", expand=True)
            return w

        def sonido_de(self, valor):
            """Return the file behind a music field, or None."""
            if not valor or valor == self.SIN or not self.entradas:
                return None
            ruta = g.localizar(self.entradas[0].decl, self.base)[0] or ""
            return g.archivo_cancion(re.sub(r"(\.\w+)(\s+-?\d+)+$", r"\1", valor.strip()), ruta)

        def arreglar(self, v):
            """Offer to rename a song just picked whose name select.def cannot hold."""
            nueva = con_nombre_valido(v.get(), r"[,;]")
            if nueva and nueva != v.get():
                v.set(nueva)
                pintar_musica()

        @staticmethod
        def _resumen(rutas):
            """Return a short text with the names of the given stages."""
            nombres = [Path(mostrar(r)).stem for r in rutas]
            return ", ".join(nombres[:2]) + (tr(" y {} más",
                                                len(nombres) - 2) if len(nombres) > 2 else "") or tr("Al azar")

        def _leer(self, e, k):
            """Return the value of a field as the form shows it."""
            if k == "otros":
                return e.otros(self.claves)
            if k == "stage":
                return self._resumen(e.stages())
            v = mostrar(e.leer(k) or "")
            tipo = next(c[3] for c in CAMPOS[self.seccion] if c[0] == k)
            if tipo == "order":
                return v or "1"  # what the game assumes
            if k == "hidden" and v == "0":
                v = ""
            if k == "exclude":
                return "1" if v == "1" else ""
            return listas.get(tipo, {}).get(v, v)

        def _comun(self, k):
            """Return (value, whether they differ) of a field among the entries on screen."""
            valores = {self._leer(e, k) for e in self.entradas}
            return (valores.pop(), False) if len(valores) == 1 else ("", bool(valores))

        def restaurar(self, k):
            """Show the value in use again when a number box is left empty."""
            if not self.vars[k].get() and self.entradas:
                self.cargando = True
                self.vars[k].set(self._comun(k)[0])
                self.cargando = False

        def anotar(self):
            """Update what the texts next to the fields say about their values."""
            for k in self.textos:
                v, varios = self.vars[k].get(), self._comun(k)[1]
                nada = tr("La del stage") if self.seccion == "characters" else tr("Ninguna")
                self.textos[k].set(tr("(varios)") if varios else "" if not self.entradas else
                                   cortar("♪ " + re.sub(r"^.*/", "", v), px(110), letra) if v else nada)
            for k, l in self.notas.items():
                v = entero(self.vars[k].get())
                if not self.entradas or self._comun(k)[1]:
                    nota = ""
                elif k == "time":
                    nota = tr("el del juego") if v is None else tr("sin límite") if v < 0 else tr("segundos")
                elif self.seccion == "characters":
                    sale = self._sale(k == "ordersurvival")
                    nota = "" if v is None or sale else tr("no saldrá nunca") if v == 0 else tr("ahora no sale")
                else:
                    nota = "" if v in (None, 1) else tr("no se reparte") if v == 0 else "" if any(
                        e.orders()["default"] == v and not e.stages() for e in g.rivales()) else tr("sin rivales")
                l.config(text=nota)

        def _sale(self, superv):
            """Tell whether any entry on screen can be an opponent, in Survival or in the other modes."""
            try:
                opciones = [o for o in g.modelo.opciones() if ("survival" in o.modo.lower()) == superv]
            except ErrorGestor:
                return True  # without [Options] there is nothing to warn about
            tablas = g.tablas_order()
            modos = [(reparto(o, tablas), orders_que_salen(o, tablas)) for o in opciones]
            return any(e.orders().get(k) in si for e in self.entradas for k, si in modos)

        def cargar(self, entradas, nombre, nota):
            """Show the given entries. Fields whose values differ are left empty."""
            self.entradas, self.cargando, self.malos = entradas, True, set()
            self.nombre.config(text=nombre)
            self.nota.config(text=nota)
            self.error.config(text="")
            png = None
            if len(entradas) == 1:
                pers = self.seccion == "characters"
                png = self._de_sus_archivos(entradas[0].decl) if pers else None
                png = png or g.imagen(entradas[0].decl, self.base, ((9000, 1), (9000, 0)), not pers)
            elif self.seccion == "characters":
                self._ver_fila("color", None)
                self._ver_fila("frases", None)
            self.imagen.config(image=foto(png, *self.caja) or "")
            if self.seccion == "characters":
                self._ver_fila("variantes", tr("Copiar a sus variantes…") if self.slots() else None)
            for k, w in self.widgets.items():
                valor, varios = self._comun(k)
                self.vars[k].set(tr("(varios)") if varios and k == "stage" else valor)
                repetido = k != "otros" and any(e.repetido(k) for e in entradas)
                activo = entradas and not repetido and not (k == "otros" and len(entradas) > 1)
                w.state(["!disabled" if activo else "disabled"])
            musica = self.vars["music"].get()
            if musica:
                try:
                    g.musica_param(musica, entradas[0].decl, self.base)
                except ErrorGestor as e:
                    self.error.config(text=str(e))
            if self.propia:
                self._cargar_propia()
            self.cargando = False
            self.anotar()
            sonido.cambio()

        def _cargar_propia(self):
            """Show the song written in the .def of the stages on screen, or '(varios)' if it is not the same."""
            vistos = [(ruta, d.get("music", {})) for ruta, d in
                      (g.localizar(e.decl, self.base) for e in self.entradas) if ruta]
            self.rutas = [ruta for ruta, _ in vistos if not g._zip_de(ruta)]  # a zipped one cannot be changed
            valores = [m.get("bgmusic") or m.get("bgm") or "" for _, m in vistos]
            # the same song can be written in several ways: compare the files
            canciones = {g.archivo_cancion(mostrar(v), ruta) or v for (ruta, _), v in zip(vistos, valores)}
            varias = len(canciones) > 1
            self.propia.set("" if varias or not vistos else mostrar(valores[0]) or (self.SIN if self.rutas else ""))
            valor = tr("(varios)") if varias else self.propia.get()
            if not varias and valor not in ("", self.SIN):
                valor = cortar("♪ " + Path(valor).stem, px(140), letra)
            self.b_propia.config(text=valor)
            self.b_propia.state(["!disabled" if self.rutas else "disabled"])
            fallo = next((x for (ruta, _), v in zip(vistos, valores) if ruta in self.rutas
                          for x in [g._musica_fallo(ruta, v)] if x), "")
            if fallo:
                self.error.config(text=tr("La música del stage no sonará: {}.", fallo))

        def _de_sus_archivos(self, decl):
            """Update the colour and quotes rows; return the character as the select screen shows it, or None."""
            try:
                c, f = g.colores(decl), g.frases(decl)
                png, cambia = g.imagen_color(decl, c["elegido"]) if c else (None, False)
            except (OSError, ValueError, struct.error):  # unreadable files: nothing to offer
                c = f = png = cambia = None
            self._ver_fila("color", tr("Color {} · Elegir…", c["elegido"]) if c and cambia else None)
            self._ver_fila("frases", None if not f else tr("Crear…") if not f["frases"] else
                           tr("{} · Editar…", len(f["frases"])))
            return png

        SIN = tr("(sin música)")

        def elegir_propia(self):
            """Pick a song and write it in the .def of every stage on screen."""
            actual = self.sonido_de(self.propia.get())
            nueva = elegir_cancion(self.nombre.cget("text"), actual, self.propia.get() != self.SIN)
            if nueva is not None:
                musica_en_def(self.rutas, nueva)

        def elegir_musica(self, v):
            """Pick a song for a music field of select.def."""
            nueva = elegir_cancion(self.nombre.cget("text"), self.sonido_de(v.get()),
                                   any(e.leer("music") for e in self.entradas))
            if nueva is not None:
                v.set(nueva)
                self.arreglar(v)

        def elegir_color(self):
            """Show the character in each of its colours to pick the one of the select screen."""
            decl = self.entradas[0].decl
            c, nombre = g.colores(decl), self.nombre.cget("text")
            numeros = sorted(c["paletas"])
            d = tk.Toplevel(root)
            d.title(tr("Color en el menú: {}", nombre))
            d.transient(root)
            aviso = tr("Pulsa el color con el que quieres que salga. Si es tu rival y tú ya usas ese color, sale con "
                       "otro.")
            if not g.imagen_color(decl, c["elegido"], ((9000, 1),))[1]:
                aviso += " " + tr("Su retrato grande tiene colores propios, así que ese dibujo no cambia.")
            ttk.Label(d, text=aviso, padding=px(8), wraplength=px(760)).pack(anchor="w")
            pie = ttk.Frame(d, padding=px(8))
            pie.pack(side="bottom", fill="x")
            b_ok = ttk.Button(pie, text=tr("Usar este color"), command=lambda: usar())
            gal = Galeria(d, [str(n) for n in numeros], lambda: None, (px(112), px(128), 6), True)
            for i, n in enumerate(numeros):
                gal.marcar(i, n == c["elegido"])

            def usar():
                """Write the ticked colour and close the dialog."""
                n = next(numeros[i] for i, si in gal.marcas.items() if si)
                if intentar(lambda: g.poner_color(decl, n)):
                    d.destroy()
                    self.releer(tr("Guardado en {}: color {}", c["ruta"], n))
            b_ok.pack(side="right")
            ttk.Button(pie, text=tr("Cancelar"), command=d.destroy).pack(side="right", padx=px(6))
            d.grab_set()
            gal.ver(numeros.index(c["elegido"]))
            gal.cargar(lambda i: gal.poner(i, foto(g.imagen_color(decl, numeros[i])[0], gal.aw, gal.ah), "?"))

        @staticmethod
        def releer(mensaje):
            """Refresh the tab after writing in the files of a character."""
            g.escanear()
            pers.pintar()
            actualizar_pie(mensaje)

        def editar_frases(self):
            """Open the editor of victory quotes."""
            decl = self.entradas[0].decl
            f = g.frases(decl)
            frases = dict(f["frases"])
            d = tk.Toplevel(root)
            d.title(tr("Frases de victoria: {}", self.nombre.cget("text")))
            d.transient(root)
            d.geometry(f"{px(760)}x{px(460)}+{root.winfo_rootx() + px(200)}+{root.winfo_rooty() + px(60)}")
            aviso = tr("Al ganar dice una de estas frases.")
            if f["por_numero"]:
                aviso = tr("El código de este personaje elige la frase por su número: cambia las que ya tiene, porque "
                           "las que añadas pueden no salir nunca.")
            ttk.Label(d, text=aviso, padding=px(8), wraplength=px(740)).pack(anchor="w")
            pie = ttk.Frame(d, padding=px(8))
            pie.pack(side="bottom", fill="x")
            abajo = ttk.Frame(d, padding=(px(8), px(8), px(8), 0))
            abajo.pack(side="bottom", fill="x")
            m, t = tabla(d, [("n", tr("Nº"), 50, False), ("f", tr("Frase"), 600, True)], selectmode="browse")
            m.pack(fill="both", expand=True, padx=px(8))
            v = tk.StringVar(d)
            ttk.Label(abajo, text=tr("Frase:")).pack(side="left", padx=(0, px(4)))
            campo = ttk.Entry(abajo, textvariable=v, validate="key",
                              validatecommand=(root.register(lambda x: not re.search(r"[;\r\n]", x)), "%P"))
            campo.pack(side="left", fill="x", expand=True)
            ayuda(abajo, tr("No se puede escribir punto y coma, porque el juego corta la frase ahí. Para cambiar de "
                            "línea escribe \\n.")).pack(side="left", padx=(px(4), 0))

            def elegida():
                """Return the number of the selected quote, or None."""
                return int(t.selection()[0]) if t.selection() else None

            def pintar(n=None):
                """Rebuild the list and select a quote."""
                t.delete(*t.get_children())
                for i, x in sorted(frases.items()):
                    t.insert("", "end", iid=str(i), values=(i, x))
                n = n if n in frases else min(frases, default=None)
                if n is not None:
                    t.selection_set(str(n))
                    t.see(str(n))
                al_elegir()

            def al_elegir(_=None):
                """Show the selected quote in the box."""
                n = elegida()
                campo.state(["!disabled" if n is not None else "disabled"])
                b_quitar.state(["!disabled" if n is not None else "disabled"])
                if v.get() != frases.get(n, ""):
                    v.set(frases.get(n, ""))

            def escribir(*_):
                """Apply what is being typed to the selected quote."""
                n = elegida()
                if n is not None and frases[n] != v.get():
                    frases[n] = v.get()
                    t.set(str(n), "f", v.get())

            def anadir():
                """Add an empty quote with the first free number."""
                n = next((n for n in [*range(1, 100), 0] if n not in frases), None)
                if n is None:
                    messagebox.showinfo(tr("Frases de victoria"), tr("Ya tiene las 100 que admite el juego."))
                    return
                frases[n] = ""
                pintar(n)
                campo.focus_set()

            def quitar():
                """Remove the selected quote; the others keep their number."""
                n = elegida()
                del frases[n]
                pintar(min((x for x in frases if x > n), default=max(frases, default=None)))

            def quedan():
                """Return the quotes that are not empty."""
                return {n: x.strip() for n, x in frases.items() if x.strip()}

            def guardar_cambios():
                """Write the quotes and close the dialog."""
                if intentar(lambda: g.guardar_frases(decl, quedan())):
                    d.destroy()
                    self.releer(tr("Frases guardadas: {}", len(quedan())))

            def salir():
                """Close without saving, after asking if something has changed."""
                if quedan() == {n: x.strip() for n, x in f["frases"].items()} or messagebox.askyesno(
                        tr("Frases de victoria"), tr("¿Salir sin guardar las frases?"), parent=d):
                    d.destroy()
            ttk.Button(pie, text=tr("Añadir frase"), command=anadir).pack(side="left")
            b_quitar = ttk.Button(pie, text=tr("Quitar frase"), command=quitar)
            b_quitar.pack(side="left", padx=px(6))
            ttk.Button(pie, text=tr("Guardar frases"), command=guardar_cambios).pack(side="right")
            ttk.Button(pie, text=tr("Cancelar"), command=salir).pack(side="right", padx=px(6))
            d.protocol("WM_DELETE_WINDOW", salir)
            t.bind("<<TreeviewSelect>>", al_elegir)
            v.trace_add("write", escribir)
            campo.bind("<Return>", lambda e: anadir())
            pintar()
            d.grab_set()

        def slots(self):
            """Return [(main character, its variants)] of the slots on screen; the main one is the first."""
            res = []
            for n in g.modelo.nodos("characters"):
                hijos = [e for e in n.entradas() if not e.especial] if isinstance(n, Slot) else []
                if len(hijos) > 1 and any(e is x for e in hijos for x in self.entradas):
                    res.append((hijos[0], hijos[1:]))
            return res

        def copiar_a_variantes(self):
            """Give the stages and the music of the main character of each slot to its variants."""
            pares = [(p, e) for p, variantes in self.slots() for e in variantes]
            que = {}

            def nombre(e):
                """Return the name of a character."""
                return titulo(g.localizar(e.decl, self.base)[1], mostrar(e.decl))

            def lo_suyo(e):
                """Return the readable stages and music of a character."""
                return (", ".join(Path(mostrar(s)).stem for s in e.stages()) or tr("al azar"),
                        re.sub(r"^.*/", "", mostrar(e.leer("music") or "")) or tr("la del stage"))

            def casillas(arriba, _):
                """Add the boxes to choose what is copied; only what some main character has."""
                for k, rotulo, hay in (("stage", tr("Copiar los stages"), any(p.stages() for p, _ in pares)),
                                       ("music", tr("Copiar la música"), any(p.leer("music") for p, _ in pares))):
                    que[k] = tk.BooleanVar(arriba, hay)
                    b = ttk.Checkbutton(arriba, text=rotulo, variable=que[k])
                    b.state(["!disabled" if hay else "disabled"])
                    b.pack(side="left", padx=(0, px(16)))

            def copiar(ids):
                """Work out every value first, so nothing is changed if one of them is not valid."""
                listo = []

                def preparar():
                    """Collect what each variant will get."""
                    for p, e in (pares[i] for i in ids):
                        cancion = p.leer("music") if que["music"].get() else None
                        if cancion:
                            cancion = g.musica_param(g.musica_param(cancion, p.decl, self.base), e.decl, self.base)
                        listo.append((e, p.stages() if que["stage"].get() else [], cancion))
                if not intentar(preparar):
                    return False
                for e, rutas, cancion in listo:
                    if rutas:
                        e.poner_stages(rutas)
                    if cancion and not e.repetido("music"):
                        e.poner("music", cancion)
                self.al_cambiar()
                pers.seleccion()
                return True
            elegir_de_lista(
                tr("Copiar a sus variantes…"),
                tr("El primero de cada slot es el principal. Sus stages y su música pasan a los que marques; no se "
                   "escribe hasta que guardes."),
                [("v", tr("Variante"), 170, True), ("s", tr("Stage ahora"), 160, True),
                 ("m", tr("Música ahora"), 150, True),
                 ("p", tr("Principal"), 140, True), ("ps", tr("Su stage"), 170, True),
                 ("pm", tr("Su música"), 160, True)],
                [((nombre(e), *lo_suyo(e), nombre(p), *lo_suyo(p)), True, True) for p, e in pares],
                tr("Copiar"), copiar, casillas)

        def cambio(self, k, tipo):
            """Check an edited field and apply it to every entry if it is valid."""
            if self.cargando or not self.entradas:
                return
            v = self.vars[k].get().strip()
            if tipo == "musica":
                sonido.cambio()
            if tipo == "otros":
                malo = bool(re.search(r"[;\r\n]|\}\s*$", v))
            else:
                malo = not valido(tipo, v)
            motivo, valores = tr("Hay un valor que el juego no puede leer; no se aplica hasta corregirlo."), None
            if tipo == "musica" and v:
                try:
                    valores = [g.musica_param(v, e.decl, self.base) for e in self.entradas]
                except ErrorGestor as e:
                    malo, motivo = True, str(e)
            (self.malos.add if malo else self.malos.discard)(k)
            self.error.config(text=motivo if self.malos else "")
            if malo:
                return
            v = next((x for x, t in listas.get(tipo, {}).items() if t == v), v)
            for i, e in enumerate(self.entradas):
                if tipo == "order" and v == "1" and not e.leer(k):
                    continue  # it is what the game assumes: no need to write it
                if tipo == "otros":
                    e.poner_otros(v, self.claves)
                else:
                    e.poner(k, valores[i] if valores else v)
            self.anotar()
            self.al_cambiar()

        def elegir_stages(self):
            """Open a gallery to tick the stages where the character is fought."""
            actuales = {norm(s) for e in self.entradas for s in e.stages()}
            todos = [(r, titulo(d, Path(r).stem)) for r, d in g.stages_disco
                     if not g._zip_de(r) and not re.search(r"[,;=]", r)]
            existen = {norm(r) for r, _ in todos}
            perdidos = {norm(s): s for e in self.entradas for s in e.stages() if norm(s) not in existen}
            todos += [(s, mostrar(s)) for s in perdidos.values()]
            d = tk.Toplevel(root)
            d.title(tr("Stage cuando es tu rival"))
            d.transient(root)
            barra = ttk.Frame(d, padding=(px(8), px(8), px(8), 0))
            barra.pack(fill="x")
            ttk.Label(d,
                      text=tr("Pulsa para marcar uno o varios. Con varios sale uno al azar; sin ninguno, cualquiera."),
                      padding=px(8)).pack(anchor="w")
            pie = ttk.Frame(d, padding=px(8))
            pie.pack(side="bottom", fill="x")
            cuenta = ttk.Label(pie)
            cuenta.pack(side="left")
            rotulo_marcados = tk.StringVar(d)

            def contar():
                """Show how many stages are ticked, here and on the button that shows only those."""
                n = sum(gal.marcas.values())
                rotulo_marcados.set(tr("Marcados ({})", n))
                cuenta.config(text=tr("Ninguno: saldrá cualquiera") if not n else tr("1 marcado") if n == 1 else
                              tr("{} marcados", n))
            gal = Galeria(d, [n for _, n in todos], contar)
            for i, (r, _) in enumerate(todos):
                gal.marcar(i, norm(r) in actuales)

            # It only changes how they are shown: both orders save the same
            puestos = {}
            for e in g.modelo.entradas("extrastages"):
                ruta = g.localizar(e.decl, "stages/")[0] if e.activa and not e.especial else None
                if ruta:
                    puestos.setdefault(norm(ruta), len(puestos))

            def por_nombre(i):
                """Return a sort key that orders names naturally (2 before 10)."""
                return [(not x.isdigit(), int(x) if x.isdigit() else 0, x)
                        for x in re.split(r"(\d+)", todos[i][1].casefold()) if x]

            def ordenar(recordar=False):
                """Sort and search the gallery as chosen, optionally remembering the order."""
                def puesto(i):  # those not in the game go last
                    """Return the stage's place in the game; those not in it go last."""
                    return puestos.get(norm(todos[i][0]), len(puestos)) if orden.get() == "stages" else 0
                # One unticked while only the ticked are shown stays until the next click here, in case it was a mistake
                ver = {"marcados": lambda i: gal.marcas[i], "libres": lambda i: norm(todos[i][0]) not in de_otros}.get(
                    cuales.get(), lambda i: True)
                quedan = [i for i, (r, n) in enumerate(todos) if coincide(busca.get(), n, mostrar(r)) and ver(i)]
                ninguno = cuales.get() == "marcados" and not any(gal.marcas.values())
                gal.ordenar(sorted(quedan, key=lambda i: (puesto(i), por_nombre(i))),
                            tr("No hay ningún stage marcado: saldrá cualquiera.") if ninguno else None)
                if recordar:
                    intentar(lambda: guardar_ajuste("orden_rival", orden.get()))
            orden = tk.StringVar(d, leer_ajustes(g.raiz).get("orden_rival"))
            if orden.get() != "stages":
                orden.set("nombre")
            de_otros = {norm(s) for e in g.modelo.entradas("characters") if e.activa
                        and not any(e is x for x in self.entradas) for s in e.stages()}
            libres = sum(norm(r) not in de_otros for r, _ in todos)
            cuales = tk.StringVar(d, "todos")
            ttk.Label(barra, text=tr("Ver:")).pack(side="left", padx=(0, px(4)))
            for v, rotulo in (("todos", tr("Todos ({})", len(todos))), ("marcados", rotulo_marcados),
                              ("libres", tr("Sin asignar ({})", libres))):
                ttk.Radiobutton(barra, value=v, variable=cuales, style="Toolbutton", command=lambda: ordenar(),
                                **{"textvariable" if rotulo is rotulo_marcados else "text": rotulo}).pack(
                    side="left", padx=(0, px(4)))
            ayuda(barra, tr("Sin asignar: los que no tiene puestos ningún otro personaje del juego.")).pack(side="left")
            ttk.Label(barra, text=tr("Ordenar:")).pack(side="left", padx=(px(16), px(4)))
            for v, rotulo in (("nombre", tr("Por nombre")), ("stages", tr("Como en Stages"))):
                ttk.Radiobutton(barra, text=rotulo, value=v, variable=orden, style="Toolbutton",
                                command=lambda: ordenar(True)).pack(side="left", padx=(0, px(4)))
            caja, busca = buscador(barra, ordenar)
            caja.pack(side="right", fill="x", expand=True, padx=(px(16), 0))
            ordenar()

            def cargar(i):
                """Load the image of one stage."""
                r = todos[i][0]
                if norm(r) in perdidos:
                    gal.poner(i, None, tr("No existe en el disco"))
                else:
                    gal.poner(i, foto(g.imagen(r, "stages/", ((9000, 1), (9000, 0)), True), gal.aw, gal.ah),
                              tr("Sin imagen"))

            def aceptar():
                """Apply the ticked stages to every entry and close the dialog."""
                rutas = [r for i, (r, _) in enumerate(todos) if gal.marcas[i]]
                for e in self.entradas:
                    e.poner_stages(rutas)
                self.vars["stage"].set(self._resumen(rutas))
                d.destroy()
                self.al_cambiar()
            ttk.Button(pie, text=tr("Aceptar"), command=aceptar).pack(side="right")
            ttk.Button(pie, text=tr("Cancelar"), command=d.destroy).pack(side="right", padx=px(6))
            d.grab_set()
            caja.campo.focus_set()
            marcados = [i for i, m in gal.marcas.items() if m]
            if marcados:
                gal.ver(min(marcados, key=lambda i: gal.lugar[i]))
            gal.cargar(cargar)

    class Galeria:
        """Pictures ticked with a click, filling the free space of a dialog: stages, or colours of a character."""

        def __init__(self, ven, nombres, al_marcar, celda=None, unica=False):
            """Draw the empty cells; 'al_marcar' is called after each tick.

            'celda' is (width, height, columns); with 'unica' only one cell can be ticked at a time.
            """
            self.unica = unica
            self.ven, self.nombres, self.al_marcar = ven, nombres, al_marcar
            self.marcas, self.fotos, self.cola = {}, [], []
            self.lugar = list(range(len(nombres)))  # the place where each one is shown
            self.vistos = set(self.lugar)  # those not hidden by the search
            self.aw, self.ah, cols = celda or (px(240), px(100), 3)
            self.fila, self.cols = self.ah + px(40), cols
            ancho, alto = cols * (self.aw + px(16)) + px(40), min(px(560), root.winfo_screenheight() - px(120))
            ven.geometry(f"{ancho}x{alto}+{root.winfo_rootx() + px(120)}+{root.winfo_rooty() + px(40)}")
            cuerpo = ttk.Frame(ven, padding=(px(8), 0))
            cuerpo.pack(fill="both", expand=True)
            c = self.c = tk.Canvas(cuerpo, highlightthickness=0, bg=Parrilla.FONDO)
            b = ttk.Scrollbar(cuerpo, command=c.yview)
            c.configure(yscrollcommand=b.set)
            b.pack(side="right", fill="y")
            c.pack(side="left", fill="both", expand=True)
            c.bind("<MouseWheel>", lambda e: c.yview_scroll(-1 if e.delta > 0 else 1, "units"))
            for i, n in enumerate(nombres):
                x, y = px(8) + i % cols * (self.aw + px(16)), px(8) + i // cols * self.fila
                c.create_rectangle(x - 2, y - 2, x + self.aw + 2, y + self.ah + 2, fill="black",
                                   outline=Parrilla.FONDO, width=px(3), tags=(f"m{i}", f"g{i}"))
                c.create_text(x + self.aw // 2, y + self.ah // 2, text="…", fill="white", width=self.aw - px(20),
                              justify="center", tags=(f"e{i}", f"g{i}"))
                c.create_text(x, y + self.ah + px(8), text=n, anchor="nw", fill="white", width=self.aw,
                              tags=(f"t{i}", f"g{i}"))
                c.tag_bind(f"g{i}", "<Button-1>", lambda e, i=i: self.pulsar(i))
            self.alto = px(8) + -(-len(nombres) // cols) * self.fila
            c.configure(scrollregion=(0, 0, cols * (self.aw + px(16)), self.alto))

        def pulsar(self, i):
            """Toggle the clicked cell or, if only one can be ticked, move the tick to it."""
            if self.unica:
                for j in [j for j, si in self.marcas.items() if si and j != i]:
                    self.marcar(j, False)
            self.marcar(i, self.unica or not self.marcas.get(i))

        def marcar(self, i, si):
            """Tick or untick a cell."""
            self.marcas[i] = si
            self.c.itemconfig(f"m{i}", outline=Parrilla.ELEGIDO if si else Parrilla.FONDO)
            self.c.itemconfig(f"t{i}", text=("●○" if self.unica else "☑☐")[not si] + " " + self.nombres[i])
            self.al_marcar()

        def poner(self, i, im, si_no):
            """Show the image of a cell or, if there is none, a text."""
            if not im:
                self.c.itemconfig(f"e{i}", text=si_no)
                return
            self.fotos.append(im)
            x0, y0, x1, y1 = self.c.coords(f"m{i}")
            self.c.create_image((x0 + x1) // 2, (y0 + y1) // 2, image=im, tags=f"g{i}",
                                state="normal" if i in self.vistos else "hidden")

        def ordenar(self, orden, vacio=None):
            """Rearrange the cells; 'orden' lists the indices as they should be seen.

            Those left out are hidden, but they keep their tick. 'vacio' is what to say if there are none.
            """
            self.vistos = set(orden)
            for i in range(len(self.nombres)):
                self.c.itemconfig(f"g{i}", state="normal" if i in self.vistos else "hidden")
            for puesto, i in enumerate(orden):
                antes, self.lugar[i] = self.lugar[i], puesto
                self.c.move(f"g{i}", (puesto % self.cols - antes % self.cols) * (self.aw + px(16)),
                            (puesto // self.cols - antes // self.cols) * self.fila)
            self.alto = px(8) + -(-len(orden) // self.cols) * self.fila
            self.c.configure(scrollregion=(0, 0, self.cols * (self.aw + px(16)), self.alto))
            self.c.yview_moveto(0)
            self.c.delete("nada")
            if not orden:
                self.c.create_text(px(16), px(16), anchor="nw", fill="white", tags="nada",
                                   text=vacio or tr("Ningún stage coincide."))

        def ver(self, i):
            """Scroll to a cell."""
            self.ven.update_idletasks()
            self.c.yview_moveto((self.lugar[i] // self.cols * self.fila) / max(1, self.alto))

        def cargar(self, accion, al_acabar=None):
            """Call accion(i) little by little, starting with the cells on screen."""
            self.cola = list(range(len(self.nombres)))

            def siguiente():
                """Load one cell and schedule the next, until the dialog is closed."""
                if not self.ven.winfo_exists():
                    return
                if self.cola:
                    y, alto = self.c.canvasy(0), self.c.winfo_height()
                    i = next((i for i in self.cola
                              if i in self.vistos
                              and y - self.fila < self.lugar[i] // self.cols * self.fila < y + alto),
                             self.cola[0])
                    self.cola.remove(i)
                    accion(i)
                    self.ven.after(5, siguiente)
                elif al_acabar:
                    al_acabar()
            self.ven.after(20, siguiente)

    # ---- character grid, as in the screenpack
    # Parrilla draws and handles the mouse, but the selection belongs to the Treeview of its Editor, which is
    # always there even when hidden. Iconos loads the images bit by bit.

    def escalar(png, ancho, alto):
        """Return the largest PhotoImage that fits in the given width and height."""
        im = tk.PhotoImage(data=png)
        w, h = im.width(), im.height()
        mejor = max(((z / s, -z, z, s) for z in range(1, 6) if z == 1 or w * z <= 1500
                     for s in [max(1, -(-w * z // ancho), -(-h * z // alto))]))
        _, _, z, s = mejor
        if z > 1:
            im = im.zoom(z)
        return im.subsample(s) if s > 1 else im

    fotos = {}

    def foto(png, ancho, alto):
        """Return a cached PhotoImage of a PNG that fits in the given size, or None."""
        if not png:
            return None
        k = (hash(png), ancho, alto)
        if k not in fotos:
            try:
                fotos[k] = escalar(png, ancho, alto)
            except tk.TclError:
                fotos[k] = None
        return fotos[k]

    def cubrir(png, ancho, alto):
        """Return a PhotoImage of exactly the given size, cropping what sticks out."""
        k = (hash(png), ancho, alto, "cubrir")
        if k not in fotos:
            fotos[k] = None
            if png:
                try:
                    im = tk.PhotoImage(data=png)
                    w, h = im.width(), im.height()
                    _, z, q = min((z / q, z, q) for z in range(1, 9) for q in range(1, 30)
                                  if w * z // q >= ancho and h * z // q >= alto and (z == 1 or w * z <= 3000))
                    im = im.zoom(z) if z > 1 else im
                    im = im.subsample(q) if q > 1 else im
                    x, y = (im.width() - ancho) // 2, (im.height() - alto) // 2
                    fotos[k] = tk.PhotoImage(width=ancho, height=alto)
                    root.tk.call(fotos[k], "copy", im, "-from", x, y, x + ancho, y + alto, "-to", 0, 0)
                except (tk.TclError, ValueError):
                    fotos[k] = foto(png, ancho, alto)
        return fotos[k]

    def vista_stage(decl):
        """Return the picture of a stage as PNG, drawn from its layers if it has none."""
        return g.imagen(decl, "stages/", (g.motif["vista"], (9000, 1), (9000, 0)), True)

    class Iconos:
        """Images that are read little by little, so the window does not freeze."""

        def __init__(self, leer, al_leer):
            """Take the function that reads an image and the one called after reading some."""
            self.leer, self.al_leer = leer, al_leer
            self.iconos, self.cola = {}, []

        def pedir(self, k):
            """Return an image, or None while it waits to be read."""
            if k not in self.iconos:
                self.iconos[k] = None
                if not self.cola:
                    root.after(1, self.leer_iconos)
                self.cola.append(k)
            return self.iconos[k]

        def leer_iconos(self):
            """Read queued images for a moment and schedule the rest."""
            fin = time.monotonic() + 0.15
            while self.cola and time.monotonic() < fin:
                k = self.cola.pop(0)
                self.iconos[k] = self.leer(k)
            if self.cola:
                root.after(5, self.leer_iconos)
            self.al_leer()

        def olvidar(self):
            """Forget every image, so they are read again."""
            self.iconos.clear()
            self.cola.clear()

    MINI = px(104), px(44)
    sin_foto = tk.PhotoImage(width=MINI[0], height=MINI[1])
    letra, letra_b = tkfont.Font(family="Segoe UI", size=8), tkfont.Font(family="Segoe UI", size=9, weight="bold")
    CARTA = px(186), px(78), px(116)  # width, image height, total height

    def cortar(s, ancho, fuente):
        """Shorten a text with an ellipsis to fit a width in the given font."""
        if fuente.measure(s) <= ancho:
            return s
        while s and fuente.measure(s + "…") > ancho:
            s = s[:-1]
        return s.rstrip() + "…"

    def carta(c, x, y, im, nombre, cancion, fallo="", num="", suena=None):
        """Draw a stage card: its image, name and music.

        'suena' tells whether its song is playing; None means it has nothing to play.
        """
        w, ai, h = CARTA
        c.create_rectangle(x, y, x + w, y + h, fill="#263445", outline="#3a4a5e")
        if im:
            c.create_image(x + w // 2, y + ai // 2, image=im)
        else:
            c.create_text(x + w // 2, y + ai // 2, text=tr("sin imagen"), fill="#7f91a6", font=letra)
        c.create_text(x + px(8), y + ai + px(12), text=cortar(nombre, w - px(16), letra_b), anchor="w",
                      fill="white", font=letra_b)
        linea = f"♪ {Path(mostrar(cancion)).stem}" if cancion else tr("sin música")
        linea = f"♪ {fallo}" if fallo else linea
        c.create_text(x + px(8), y + ai + px(28), text=cortar(linea, w - px(16), letra), anchor="w", font=letra,
                      fill="#ff8a95" if fallo else "#9fc2e8" if cancion else "#7f91a6")
        if num:
            c.create_rectangle(x + px(5), y + px(5), x + px(13) + letra_b.measure(num), y + px(21),
                               fill=Parrilla.FONDO, outline="")
            c.create_text(x + px(9), y + px(13), text=num, anchor="w", fill="white", font=letra_b)
        if suena is not None:
            bx, by, r_ = x + w - px(17), y + px(17), px(11)
            c.create_oval(bx - r_, by - r_, bx + r_, by + r_, fill="#1a73e8" if suena else Parrilla.FONDO,
                          outline="white")
            c.create_text(bx, by, text="■" if suena else "▶", fill="white", font=letra)

    def en_altavoz(dx, dy):
        """Tell whether a point of the card is on its play button."""
        return CARTA[0] - px(31) <= dx <= CARTA[0] - px(3) and px(3) <= dy <= px(31)

    def musica_de(ruta, d):
        """Return (a stage's own music, why it won't play, its file)."""
        m = d.get("music", {})
        v = m.get("bgmusic") or m.get("bgm") or ""
        fallo = g._musica_fallo(ruta, v) if ruta and v else ""
        return v, fallo, None if fallo or not v else g.archivo_cancion(v, ruta)

    class Parrilla(Iconos):
        """The grid of characters, or of stage cards.

        Characters are shown one after another ('seguida'), which is easier to work with, or laid out exactly like the
        screenpack in use, with its rows, columns and gaps.
        """

        FONDO, ELEGIDO, PADRE = "#1b2430", "#ffd23f", "#8ab4f8"

        def __init__(self, padre, editor):
            """Build the main grid, the strip of the open slot and the one of entries without cell."""
            self.ed, self.celdas, self.arrastre, self.destino = editor, {}, None, None
            super().__init__(self.leer_icono, self.dibujar)
            self.fuera = []
            self.sec = editor.seccion
            self.pers = self.sec == "characters"
            self.cols, self.seguida = 4, not self.pers
            self.margen = px(24 if self.pers else 10)
            self.poner_tamano(*((px(51),) * 3 if self.pers else CARTA))  # stages: wide image with the name below
            f = self.marco = ttk.Frame(padre)
            self.info = ttk.Label(f, style="Nota.TLabel")
            self.info.pack(side="bottom", anchor="w", pady=(px(4), 0))
            self.t_fuera = ttk.Label(f, text=tr("Sin casilla (desactivados o solo rivales):") if self.pers
                                     else tr("Desactivados:"))
            self.c_fuera = self.lienzo(f, self.ph)
            self.c_slot = self.lienzo(f, self.ph)
            self.c_slot.pack(side="bottom", fill="x")
            self.t_slot = ttk.Label(f)
            self.t_slot.pack(side="bottom", anchor="w", pady=(px(4), px(2)))
            cuerpo = ttk.Frame(f)
            cuerpo.pack(fill="both", expand=True)
            self.c = self.lienzo(cuerpo, px(120))
            b = ttk.Scrollbar(cuerpo, command=self.c.yview)
            self.bx = ttk.Scrollbar(cuerpo, command=self.c.xview, orient="horizontal")
            self.c.configure(yscrollcommand=b.set, xscrollcommand=self.bx.set)
            b.pack(side="right", fill="y")
            self.c.pack(side="left", fill="both", expand=True)
            self.casilla = self.azar = None
            self.c.bind("<Configure>", self.ajustar)
            self.fantasma = tk.Label(root, bd=px(2), relief="solid", bg=self.FONDO, fg="white")

        def poner_tamano(self, ancho, alto_im, alto):
            """Set the size of a cell and of the image inside it."""
            self.w, self.alto_im, self.h = ancho, alto_im, alto
            hueco = px(1 if self.pers else 10)
            self.pw, self.ph = ancho + hueco, alto + hueco

        def medir(self):
            """Adapt the grid of characters to the chosen view and to the screenpack in use, which may have changed."""
            mot = g.motif
            self.seguida = self.ed.vista.get() == "Parrilla"
            lado = px(51) if self.seguida else max(px(28), min(px(64), px(765) // mot["columnas"]))
            if lado != self.w:
                self.poner_tamano(lado, lado, lado)
                self.olvidar()
                for c in (self.c_slot, self.c_fuera):
                    c.configure(height=self.ph)
            self.cols = self.que_caben(self.c.winfo_width()) if self.seguida else mot["columnas"]
            if self.seguida or self.margen + self.pw * self.cols <= px(825):
                self.bx.pack_forget()
                self.c.xview_moveto(0)
            else:
                self.bx.pack(side="bottom", fill="x", before=self.c)
            self.casilla, self.azar = foto(mot["fondo"], lado, lado), foto(mot["azar"], lado * 3 // 4, lado * 3 // 4)

        def que_caben(self, ancho):
            """Return how many columns fit in a width; before the window is shown there is none to measure."""
            return max(1, ((ancho if ancho > px(100) else px(825)) - self.margen) // self.pw)

        def lienzo(self, padre, alto):
            """Create a canvas that handles the mouse for the grid."""
            c = tk.Canvas(padre, bg=self.FONDO, highlightthickness=0, height=alto, width=px(300))
            c.bind("<ButtonPress-1>", self.coger)
            c.bind("<B1-Motion>", self.arrastrar)
            c.bind("<ButtonRelease-1>", self.soltar)
            c.bind("<Motion>", self.pasar)
            c.bind("<Leave>", lambda e: self.info.config(text=self.AYUDA))
            c.bind("<MouseWheel>", lambda e: (c.yview_scroll if c is self.c else c.xview_scroll)(
                -1 if e.delta > 0 else 1, "units"))
            return c

        AYUDA = (tr("Arrastra al centro de otro para juntarlos en un slot, o a un borde para ponerlo antes o después. "
                    "Ctrl o Mayús: varios."))

        def ajustar(self, ev):
            """Use as many columns as fit in the window, unless they are those of the screenpack."""
            cols = self.que_caben(ev.width)
            if self.seguida and cols != self.cols:
                self.cols = cols
                self.dibujar()

        def icono(self, e):
            """Return the image of an entry, or None if it has none or is not read yet."""
            if e.especial:
                return self.azar if e.decl.lower() == "randomselect" else None
            return self.pedir(e.decl)

        def leer_icono(self, decl):
            """Read the portrait of a character or the picture of a stage."""
            if self.pers:
                return foto(g.imagen(decl, "chars/", (g.motif["retrato"], (9000, 0))), self.w, self.alto_im)
            return cubrir(vista_stage(decl), self.w, self.alto_im)

        # -- drawing

        def celda(self, c, x, y, nodo, elegidos):
            """Draw a cell; 'nodo' is None when it is empty."""
            w, h, medio = self.w, self.h, y + self.alto_im // 2
            if self.casilla:
                c.create_image(x + w // 2, y + h // 2, image=self.casilla)
            else:
                c.create_rectangle(x, y, x + w - 1, y + h - 1, fill="#2b3a4b", outline="#4a5b6e")
            self.celdas[c].append((x, y, nodo))
            if nodo is None:
                return
            e = nodo
            if isinstance(nodo, Slot):
                dentro = nodo.entradas()
                if not dentro:  # empty slot, written by hand
                    c.create_text(x + w // 2, medio, text=tr("Slot ({})", 0), fill="white", font=("Segoe UI", 7))
                    return
                e = next((h for h in dentro if h.activa), dentro[0])
            im = self.icono(e)
            if not self.pers:
                ruta, d = g.localizar(e.decl, self.ed.base)
                v, fallo, archivo = musica_de(ruta, d)
                num = str(self.donde[id(nodo)][0]) if id(nodo) in self.donde else ""
                carta(c, x, y, im, tr("Al azar") if e.especial else titulo(d, Path(mostrar(e.decl)).stem), v, fallo,
                      num, sonido.es(archivo) if archivo else None)
                if archivo:
                    self.canciones[c, x, y] = archivo
            elif im:
                c.create_image(x + w // 2, medio, image=im)
            else:
                c.create_text(x + w // 2, medio, text=mostrar(e.decl).split("/")[-1][:14],
                              fill="white", width=w - px(4), font=("Segoe UI", 7), justify="center")
            if not nodo.activa:
                c.create_rectangle(x, y, x + w, y + h, fill=self.FONDO, stipple="gray50", outline="")
            if isinstance(nodo, Slot):
                ab = y + self.alto_im
                c.create_rectangle(x + w - px(17), ab - px(15), x + w - 1, ab - 1, fill="#1a73e8", outline="white")
                c.create_text(x + w - px(9), ab - px(8), text=str(sum(h.activa for h in nodo.entradas())),
                              fill="white", font=("Segoe UI", 8, "bold"))
            mal = any(g.problema(h, self.sec) for h in (nodo.entradas() if isinstance(nodo, Slot) else [nodo]))
            hijo = isinstance(nodo, Slot) and any(id(h) in elegidos for h in nodo.entradas())
            color = (self.ELEGIDO if id(nodo) in elegidos else self.PADRE if hijo else "#ff4d5e" if mal else None)
            if color:
                c.create_rectangle(x + 1, y + 1, x + w - 2, y + h - 2, outline=color, width=px(3))

        def slot_elegido(self):
            """Return the selected slot, or the one that holds the selection."""
            for n in self.ed.elegidos():
                if isinstance(n, Slot):
                    return n
                padre = self.ed.t.parent(str(id(n)))
                if padre:
                    return self.ed.por_id[padre]
            return None

        def dibujar(self):
            """Redraw the grid and the strips below it."""
            if self.ed.vista.get() == "Lista":
                return  # not on screen: don't draw or read images
            if self.pers:
                self.medir()
            mot, elegidos = g.motif, {id(n) for n in self.ed.elegidos()}
            self.celdas, self.canciones = {c: [] for c in (self.c, self.c_slot, self.c_fuera)}, {}
            for c in self.celdas:
                c.delete("all")
            nodos = [n for n in g.modelo.visibles(self.sec)]
            self.dentro = [n for n in nodos if ocupa(n)]
            fuera = [n for n in nodos if not ocupa(n)]
            cols, hay = self.cols, len(self.dentro)
            # (row, column) of each cell in the game; stages are an endless list, without empty cells
            sitios = [(f + 1, c + 1) for f in range(mot["filas"]) for c in range(mot["columnas"])
                      if (c, f) not in mot["saltar"]] if self.pers else []
            # one after another, a couple of rows with room are enough: there may be hundreds of empty cells
            caben = min(len(sitios), (hay // cols + 2) * cols) if self.seguida else len(sitios)
            self.donde = {id(n): p for n, p in zip(self.dentro, sitios or ((i,) for i in range(1, hay + 1)))}
            abajo = -(-caben // cols) if self.seguida else mot["filas"]  # row where those that don't fit start
            for i in range(max(caben, hay)):
                sobra = self.pers and i >= caben
                if sobra:
                    fila, col = divmod(i - caben, cols)
                    fila += abajo
                elif self.seguida:
                    fila, col = divmod(i, cols)
                else:
                    fila, col = sitios[i][0] - 1, sitios[i][1] - 1
                y = fila * self.ph + (px(24) if sobra else 0)
                if self.pers and self.seguida and col == 0 and not sobra:
                    self.rotulo(y, i + 1)
                if sobra and i == caben:
                    self.c.create_text(self.margen, y - px(12), anchor="w", fill="#ff8a95", font=("Segoe UI", 9),
                                       text=tr("No caben en la parrilla de tu screenpack y no saldrán:"))
                self.celda(self.c, self.margen + col * self.pw, y, self.dentro[i] if i < hay else None, elegidos)
            for fila in range(0 if self.seguida else mot["filas"]):
                self.rotulo(fila * self.ph, fila + 1)
            slot = self.slot_elegido()
            if not self.pers and bool(slot) != bool(self.c_slot.winfo_manager()):  # leaves more room for the images
                if slot:
                    self.c_slot.pack(side="bottom", fill="x", after=self.info)
                    self.t_slot.pack(side="bottom", anchor="w", pady=(px(4), px(2)), after=self.c_slot)
                else:
                    self.c_slot.pack_forget()
                    self.t_slot.pack_forget()
            self.t_slot.config(text=tr("En este slot ({}):", len(slot.entradas())) if slot else
                               tr("Elige una casilla con número para ver su slot."))
            for k, h in enumerate(slot.entradas() if slot else []):
                self.celda(self.c_slot, self.margen + k * self.pw, 0, h, elegidos)
            if bool(fuera) != bool(self.fuera):
                if fuera:
                    self.c_fuera.pack(side="bottom", fill="x", after=self.info)
                    self.t_fuera.pack(side="bottom", anchor="w", pady=(px(4), px(2)), after=self.c_fuera)
                else:
                    self.c_fuera.pack_forget()
                    self.t_fuera.pack_forget()
            self.fuera = fuera
            for k, h in enumerate(fuera):
                self.celda(self.c_fuera, self.margen + k * self.pw, 0, h, elegidos)
            for c in self.celdas:
                caja = c.bbox("all") or (0, 0, 1, 1)
                c.configure(scrollregion=(0, 0, caja[2], caja[3]))

        def rotulo(self, y, numero):
            """Write the number of a row, or of its first cell, on the left margin."""
            self.c.create_text(self.margen // 2, y + self.h // 2, text=str(numero), fill="#9fb0c3",
                               font=("Segoe UI", 8))

        def ver(self, nodo):
            """Scroll the grid to the cell of a node."""
            for x, y, n in self.celdas.get(self.c, []):
                if n is nodo or isinstance(n, Slot) and any(h is nodo for h in n.entradas()):
                    alto = float(self.c.cget("scrollregion").split()[3])
                    arriba = self.c.canvasy(0)
                    if y < arriba or y + self.h > arriba + self.c.winfo_height():
                        self.c.yview_moveto(max(0, y - self.ph) / alto)

        # -- mouse

        def bajo(self, ev):
            """Return what is under the pointer.

            It is (canvas, node or None, horizontal fraction inside the cell, cell corner).
            """
            for c, celdas in self.celdas.items():
                x, y = ev.x_root - c.winfo_rootx(), ev.y_root - c.winfo_rooty()
                if c.winfo_ismapped() and 0 <= x < c.winfo_width() and 0 <= y < c.winfo_height():
                    x, y = c.canvasx(x), c.canvasy(y)
                    for cx, cy, nodo in celdas:
                        if cx <= x < cx + self.pw and cy <= y < cy + self.ph:
                            return c, nodo, (x - cx) / self.pw, (cx, cy)
            return None, None, 0, None

        def nombre(self, n):
            """Return a readable name for an entry or slot."""
            if isinstance(n, Slot):
                return tr("el slot de ") + ", ".join(self.nombre(h) for h in n.entradas())
            if n.especial:
                return tr("Al azar") if n.decl.lower() == "randomselect" else n.decl
            return f"{titulo(g.localizar(n.decl, self.ed.base)[1], mostrar(n.decl))} [{mostrar(n.decl)}]"

        def pasar(self, ev):
            """Describe the cell under the pointer."""
            _, n, _, _ = self.bajo(ev)
            if n is None:
                self.info.config(text=self.AYUDA)
                return
            s = self.nombre(n)
            if id(n) in self.donde:
                s = (tr("En el juego, fila {}, columna {}: ") if self.pers else tr("Casilla {}: ")).format(
                    *self.donde[id(n)]) + s
            if isinstance(n, Entrada) and not n.especial:
                mal = g.problema(n, self.sec)
                s += f", order {mostrar(n.leer('order') or '1')}" + (tr(". Ojo: {}", mal) if mal else "")
            self.info.config(text=s)

        def coger(self, ev):
            """Handle a click: play the song, select, or get ready to drag."""
            c, n, _, caja = self.bajo(ev)
            self.arrastre = self.destino = None
            if c and caja and (c, *caja) in self.canciones and en_altavoz(
                    c.canvasx(ev.x_root - c.winfo_rootx()) - caja[0], c.canvasy(ev.y_root - c.winfo_rooty()) - caja[1]):
                sonido.tocar(self.canciones[(c, *caja)])
                return
            t = self.ed.t
            if n is None:
                if not ev.state & 0x5:
                    t.selection_set(())
                return
            iid = str(id(n))
            if ev.state & 0x4:
                t.selection_toggle(iid)
            elif ev.state & 0x1 and c is self.c and any(x is n for x in self.dentro):
                pos = {id(x): i for i, x in enumerate(self.dentro)}
                a = min([pos[id(x)] for x in self.ed.elegidos() if id(x) in pos] or [pos[id(n)]])
                a, b = sorted((a, pos[id(n)]))
                t.selection_set([str(id(x)) for x in self.dentro[a:b + 1]])
            else:
                t.selection_set(iid)
                if c is not self.c_fuera:
                    self.arrastre = (n, ev.x_root, ev.y_root)

        def arrastrar(self, ev):
            """Move the dragged image, scroll near the edges and mark the target."""
            if not self.arrastre:
                return
            nodo, x0, y0 = self.arrastre
            if not self.fantasma.winfo_ismapped() and abs(ev.x_root - x0) + abs(ev.y_root - y0) < px(7):
                return
            if isinstance(nodo, Slot) and not nodo.entradas():
                return
            e = nodo.entradas()[0] if isinstance(nodo, Slot) else nodo
            im = self.icono(e)
            self.fantasma.config(image=im or "", text="" if im else mostrar(e.decl))
            self.fantasma.place(x=ev.x_root - root.winfo_rootx() + px(12), y=ev.y_root - root.winfo_rooty() + px(12))
            self.fantasma.lift()
            y = ev.y_root - self.c.winfo_rooty()
            if y < px(14):
                self.c.yview_scroll(-1, "units")
            elif self.c.winfo_height() - px(14) < y < self.c.winfo_height():
                self.c.yview_scroll(1, "units")
            self.destino = self.calcular(nodo, ev)
            for c in self.celdas:
                c.delete("destino")
            if not self.destino:
                self.info.config(text=tr("Suéltalo sobre una casilla."))
                return
            c, otro, donde, (x, y) = self.destino
            if donde == "juntar":
                c.create_rectangle(x + 1, y + 1, x + self.w - 2, y + self.h - 2, outline="#39d98a", width=px(4),
                                   tags="destino")
            else:
                x += self.w if donde == "despues" else 0
                c.create_line(x, y, x, y + self.h, fill="#39d98a", width=px(5), tags="destino")
            self.info.config(text=({"juntar": tr("Soltar para juntar en un slot con "), "antes": tr("Soltar antes de "),
                                   "despues": tr("Soltar después de ")}[donde] + self.nombre(otro)).replace(" de el ",
                                                                                                            " del "))

        def calcular(self, nodo, ev):
            """Return where the dragged node would be dropped, or None.

            It is (canvas, target node, 'juntar', 'antes' or 'despues', cell corner).
            """
            c, otro, f, caja = self.bajo(ev)
            if c not in (self.c, self.c_slot) or c is None:
                return None
            if otro is None:  # empty cell: put it at the end
                if c is not self.c or not self.dentro or self.dentro[-1] is nodo:
                    return None
                otro = self.dentro[-1]
                x, y = next((x, y) for x, y, n in self.celdas[c] if n is otro)
                return c, otro, "despues", (x, y)
            if otro is nodo or isinstance(nodo, Slot) and any(h is otro for h in nodo.entradas()):
                return None
            especial = any(isinstance(n, Entrada) and n.especial for n in (nodo, otro))
            if c is self.c and not especial and 0.25 <= f <= 0.75:
                if isinstance(otro, Slot) and any(h is nodo for h in otro.entradas()):
                    return None
                return c, otro, "juntar", caja
            return c, otro, "antes" if f < 0.5 else "despues", caja

        def soltar(self, ev):
            """Drop the dragged node on the marked target."""
            arrastre, destino = self.arrastre, self.destino
            self.arrastre = self.destino = None
            self.fantasma.place_forget()
            if not arrastre or not destino:
                for c in self.celdas:
                    c.delete("destino")
                return
            nodo, (_, otro, donde, _) = arrastre[0], destino
            if donde == "juntar":
                self.ed.estructura(lambda: g.modelo.juntar(self.sec, nodo, otro), [nodo])
            else:
                self.ed.estructura(lambda: g.modelo.mover(self.sec, nodo, otro, donde), [nodo])

    class Tarjetas(Iconos):
        """Stage cards with image and music that share their selection with a list."""

        def __init__(self, padre, t):
            """Build the canvas and follow the selection of the given list."""
            super().__init__(lambda r: cubrir(vista_stage(r), *CARTA[:2]), self.dibujar)
            self.t, self.stages, self.cols, self.celdas = t, [], 3, []
            f = self.marco = ttk.Frame(padre)
            c = self.c = tk.Canvas(f, bg=Parrilla.FONDO, highlightthickness=0, width=px(600))
            b = ttk.Scrollbar(f, command=c.yview)
            c.configure(yscrollcommand=b.set)
            b.pack(side="right", fill="y")
            c.pack(side="left", fill="both", expand=True)
            c.bind("<MouseWheel>", lambda e: c.yview_scroll(-1 if e.delta > 0 else 1, "units"))
            c.bind("<Configure>", lambda e: self.dibujar())
            c.bind("<Button-1>", self.clic)
            t.bind("<<TreeviewSelect>>", lambda e: self.dibujar(), add="+")

        def dibujar(self):
            """Redraw every card."""
            c = self.c
            if not self.marco.winfo_manager():
                return  # not on screen: don't draw or read images
            c.delete("all")
            (w, _, h), hueco, sel = CARTA, px(10), self.t.selection()
            self.cols, self.celdas = max(1, (c.winfo_width() - hueco) // (w + hueco)), []
            for i, s in enumerate(self.stages):
                x, y = hueco + i % self.cols * (w + hueco), hueco + i // self.cols * (h + hueco)
                v, fallo, archivo = musica_de(*g.localizar(s["ruta"], "stages/"))
                carta(c, x, y, self.pedir(s["ruta"]), s["nombre"], v, fallo,
                      suena=sonido.es(archivo) if archivo else None)
                if str(i) in sel:
                    c.create_rectangle(x + 1, y + 1, x + w - 1, y + h - 1, outline=Parrilla.ELEGIDO, width=px(3))
                self.celdas.append((x, y, archivo))
            if not self.stages:
                c.create_text(px(16), px(16), anchor="nw", fill="white", text=tr("Ningún stage coincide."))
            c.configure(scrollregion=(0, 0, 1, hueco + -(-len(self.stages) // self.cols) * (h + hueco)))

        def clic(self, ev):
            """Select the clicked card, or play its song if the button was hit."""
            px_, py_ = self.c.canvasx(ev.x), self.c.canvasy(ev.y)
            for i, (x, y, archivo) in enumerate(self.celdas):
                if 0 <= px_ - x < CARTA[0] and 0 <= py_ - y < CARTA[2]:
                    if archivo and en_altavoz(px_ - x, py_ - y):
                        sonido.tocar(archivo)
                    else:
                        self.t.selection_set(str(i))
                        self.t.see(str(i))

        def ver(self, i):
            """Scroll to a card."""
            if self.celdas:
                self.c.update_idletasks()
                alto = float(self.c.cget("scrollregion").split()[3])
                y, arriba = self.celdas[i][1], self.c.canvasy(0)
                if y < arriba or y + CARTA[2] > arriba + self.c.winfo_height():
                    self.c.yview_moveto(max(0, y - px(10)) / alto)

    # ---- tab with what is in the game and what is missing
    # Editor joins the grid, the list, the form and the list of new items. estructura() is for changes that move
    # nodes; cambiado() for edits that only change their texts.

    class Editor:
        """A tab with what is in the game, its settings and what can be added."""

        def __init__(self, seccion, rotulo, boton, vacio, premarcar, al_anadir):
            """Build the tab of a section; the last arguments are those of its Lista."""
            self.seccion, self.rotulo = seccion, rotulo
            self.base = "chars/" if seccion == "characters" else "stages/"
            self.por_id, self.cerrados, self.arrastre = {}, set(), None
            f = self.marco = ttk.Frame(fichas, padding=px(8))
            fichas.add(f, text=rotulo)
            partes = ttk.PanedWindow(f, orient="vertical")
            partes.pack(fill="both", expand=True)
            arriba = ttk.Frame(partes)
            partes.add(arriba, weight=4)
            self.form = Formulario(arriba, seccion, self.cambiado)
            self.form.marco.pack(side="right", fill="y")
            izq = ttk.Frame(arriba)
            izq.pack(side="left", fill="both", expand=True)
            botones = ttk.Frame(izq)
            botones.pack(side="bottom", fill="x", pady=(px(6), 0))
            self.b = {}
            for k, t, c in (("sube", tr("↑ Subir"), lambda: self.desplazar(-1)),
                            ("baja", tr("↓ Bajar"), lambda: self.desplazar(1)),
                            ("agrupa", tr("Agrupar en slot"), self.agrupar),
                            ("separa", tr("Separar"), self.separar),
                            ("activa", tr("Desactivar"), self.activar)):
                self.b[k] = ttk.Button(botones, text=t, command=c)
                self.b[k].pack(side="left", padx=(0, px(6)))
            ttk.Button(botones, text=tr("Borrar del disco…"), command=lambda: borrar_del_disco(seccion)).pack(
                side="right", padx=(px(6), 0))
            if seccion != "characters":
                ttk.Button(botones, text=tr("Generar vistas previas…"), command=generar_vistas).pack(side="right")
                ttk.Label(botones, text=tr("También puedes arrastrar."), style="Nota.TLabel").pack(side="left")
            if seccion == "characters":
                cols = [("c", tr("Casilla"), 55, False), ("o", tr("Order"), 50, False), ("s", tr("Stage"), 130, True),
                        ("z", tr("Otros ajustes"), 130, True)]
            else:
                cols = [("c", tr("Casilla"), 55, False), ("o", tr("Order"), 50, False), ("s", tr("Archivo"), 200, True),
                        ("z", tr("Otros ajustes"), 110, True)]
            self.minis = None
            if seccion != "characters":
                self.minis = Iconos(lambda d: cubrir(vista_stage(d), *MINI), lambda: self.repasar())
            m, self.t = tabla(izq, cols, arbol=(tr("En el juego"), 250 if seccion == "characters" else 330),
                              selectmode="extended", style="Fotos.Treeview" if self.minis else "Treeview")
            vistas = ("Parrilla", "Como el screenpack", "Lista") if seccion == "characters" else ("Parrilla", "Lista")
            vista = leer_ajustes(g.raiz).get("vista_" + seccion)
            self.vista = tk.StringVar(value=vista if vista in vistas else vistas[0])
            self.parrilla = Parrilla(izq, self)
            barra = ttk.Frame(izq)
            barra.pack(side="top", fill="x", pady=(0, px(6)))
            for v in vistas:
                rotulo = tr(v) if v == "Lista" or seccion == "characters" else tr("Imágenes")
                ttk.Radiobutton(barra, text=rotulo, value=v, variable=self.vista, style="Toolbutton",
                                command=lambda: self.cambiar_vista(m, True)).pack(side="left", padx=(0, px(4)))
            self.cambiar_vista(m)
            self.lista = Lista(partes, boton, vacio, premarcar, al_anadir)
            partes.add(self.lista.marco, weight=1)
            self.t.bind("<<TreeviewSelect>>", lambda e: self.seleccion())
            self.t.bind("<<TreeviewOpen>>", lambda e: self.cerrados.discard(self.t.focus()))
            self.t.bind("<<TreeviewClose>>", lambda e: self.cerrados.add(self.t.focus()))
            self.t.bind("<ButtonPress-1>", self.coger, add="+")
            self.t.bind("<B1-Motion>", self.arrastrar, add="+")
            self.t.bind("<ButtonRelease-1>", self.soltar, add="+")

        # -- drawing

        def cambiar_vista(self, lista, recordar=False):
            """Switch between grid and list; both share the selection of the list."""
            en_parrilla = self.vista.get() != "Lista"
            (lista if en_parrilla else self.parrilla.marco).pack_forget()
            (self.parrilla.marco if en_parrilla else lista).pack(fill="both", expand=True)
            if recordar:
                intentar(lambda: guardar_ajuste("vista_" + self.seccion, self.vista.get()))
                self.repasar()

        def _fila(self, n, casilla):
            """Return the Treeview options of a row, with its thumbnail if it has one."""
            fila = self._textos(n, casilla)
            if self.minis:
                e = n if isinstance(n, Entrada) else next(iter(n.entradas()), None)
                fila["image"] = (e and not e.especial and self.vista.get() == "Lista" and self.minis.pedir(e.decl)
                                 or sin_foto)
                fila["text"] = "  " + fila["text"]
            return fila

        def _textos(self, n, casilla):
            """Return the texts and colour of a row."""
            if isinstance(n, Slot):
                return {"text": tr("Slot ({})", len(n.entradas())), "values": (casilla, "", "", ""),
                        "tags": () if n.activa else ("gris",)}
            if n.especial:
                nombre = {"randomselect": tr("Al azar (randomselect)")}.get(n.decl.lower(), n.decl)
                mal = ""
            else:
                ruta, d = g.localizar(n.decl, self.base)
                nombre, mal = titulo(d, mostrar(n.decl)), g.problema(n, self.seccion)
                if self.seccion == "characters":
                    nombre += f"  [{mostrar(n.decl)}]"
            notas = [nota for nota, si in (("desactivado", not n.activa), ("nuevo", n.nueva), (mal, mal)) if si]
            if notas:
                nombre += f"  ({', '.join(notas)})"
            resto = [p.strip() for p in n.partes[1:] if clave(p) not in (None, "order")]
            if self.seccion == "characters":
                col = ", ".join(Path(mostrar(s)).stem for s in n.stages()) or ("" if n.especial else tr("al azar"))
            else:
                col = mostrar(n.decl)
            order = "" if n.especial else mostrar(n.leer("order") or "1")
            return {"text": nombre, "values": (casilla, order, col, mostrar(", ".join(resto))),
                    "tags": ("gris",) if not n.activa else ("mal",) if mal else ()}

        def _filas(self):
            """Yield (parent row, node, Treeview options) for every row."""
            casilla = 0
            for n in g.modelo.visibles(self.seccion):
                gasta = ocupa(n)
                casilla += gasta
                yield "", n, self._fila(n, str(casilla) if gasta else "—")
                if isinstance(n, Slot):
                    for h in n.entradas():
                        yield str(id(n)), h, self._fila(h, "")

        def repasar(self):
            """Update the texts without touching the selection."""
            for _, n, fila in self._filas():
                self.t.item(str(id(n)), **fila)
            if self.parrilla:
                self.parrilla.dibujar()

        def pintar(self, elegir=None):
            """Rebuild the list, selecting 'elegir' or keeping the selection."""
            if elegir is None:
                elegir = self.elegidos()
            vista = self.t.yview()[0]
            self.t.delete(*self.t.get_children())
            self.por_id = {}
            for padre, n, fila in self._filas():
                iid = str(id(n))
                self.por_id[iid] = n
                self.t.insert(padre, "end", iid=iid, open=iid not in self.cerrados, **fila)
            ids = [str(id(n)) for n in elegir if str(id(n)) in self.por_id]
            self.t.yview_moveto(vista)
            self.t.selection_set(ids)
            if ids:
                self.t.focus(ids[0])
                self.t.see(ids[0])
            self.seleccion()
            if self.parrilla and elegir:
                root.update_idletasks()
                self.parrilla.ver(elegir[0])
            self.lista.cargar(g.nuevos(self.seccion))
            total = sum(e.activa and not e.especial for e in g.modelo.entradas(self.seccion))
            fichas.tab(self.marco, text=f"{self.rotulo} ({total})")

        def elegidos(self):
            """Return the selected nodes."""
            return [self.por_id[i] for i in self.t.selection() if i in self.por_id]

        def seleccion(self):
            """Load the selection into the form and update the buttons."""
            sel = self.elegidos()
            entradas = []
            for n in sel:
                for e in n.entradas() if isinstance(n, Slot) else [n]:
                    if not e.especial and not any(e is x for x in entradas):
                        entradas.append(e)
            if len(entradas) == 1:
                e = entradas[0]
                nombre = titulo(g.localizar(e.decl, self.base)[1], mostrar(e.decl))
                mal = g.problema(e, self.seccion)
                nota = mostrar(e.decl) + (tr("\nOjo: {}", mal) if mal else "")
            elif entradas:
                nombre = tr("{} elegidos", len(entradas))
                nota = tr("Lo que cambies se aplica a todos. Un campo vacío puede tener valores distintos.")
            else:
                nombre, nota = ("", tr("Este elemento no tiene ajustes.")) if sel else \
                    ("", tr("Elige algo de la lista para configurarlo. Con Ctrl o Mayús eliges varios."))
            self.form.cargar(entradas, nombre, nota)
            hay = bool(sel)
            en_slot = any(isinstance(n, Slot) or self.t.parent(str(id(n))) for n in sel)
            for k, si in (("sube", hay), ("baja", hay), ("agrupa", len(entradas) > 1), ("separa", en_slot),
                          ("activa", hay)):
                self.b[k].state(["!disabled" if si else "disabled"])
            if self.parrilla:
                self.parrilla.dibujar()
            self.b["activa"].config(text=tr("Activar") if hay and not any(n.activa for n in sel) else tr("Desactivar"))

        # -- changes

        def cambiado(self):
            """Refresh the tab after an edit in the form."""
            self.repasar()
            actualizar_pie()

        def estructura(self, accion, elegir=None):
            """Run a change to the structure and, if it works, redraw."""
            if intentar(accion):
                self.pintar(elegir)
                actualizar_pie()

        def desplazar(self, paso):
            """Move the selection up (-1) or down (+1)."""
            self.estructura(lambda: g.modelo.desplazar(self.seccion, self.elegidos(), paso))

        def agrupar(self):
            """Group the selection in a slot and select it."""
            hecho = []
            if intentar(lambda: hecho.append(g.modelo.agrupar(self.seccion, self.elegidos()))):
                self.pintar(hecho)
                actualizar_pie()

        def separar(self):
            """Take the selection out of its slot."""
            sel = [e for n in self.elegidos() for e in (n.entradas() if isinstance(n, Slot) else [n])]
            self.estructura(lambda: g.modelo.separar(self.seccion, self.elegidos()), sel)

        def activar(self):
            """Disable the selection, or enable it if all of it was disabled."""
            sel = self.elegidos()
            activa = not any(n.activa for n in sel)
            self.estructura(lambda: g.modelo.activar(self.seccion, sel, activa))
            if activa:
                actualizar_pie()

        # -- dragging

        def coger(self, ev):
            """Get ready to drag the clicked row."""
            fila = self.t.identify_row(ev.y)
            simple = not ev.state & 0x5  # without Shift or Ctrl
            en_flecha = "indicator" in self.t.identify_element(ev.x, ev.y)
            self.arrastre = (fila, ev.y) if fila and simple and not en_flecha else None
            self.destino = None

        def arrastrar(self, ev):
            """Mark where the dragged row would be dropped."""
            if not self.arrastre or abs(ev.y - self.arrastre[1]) < px(6):
                return
            self.marcar(None)
            alto = self.t.winfo_height()
            if ev.y < px(30) or ev.y > alto - px(10):
                self.t.yview_scroll(-1 if ev.y < px(30) else 1, "units")
            fila = self.t.identify_row(ev.y)
            if not fila or fila == self.arrastre[0]:
                return "break"
            _, y, _, h = self.t.bbox(fila)
            arriba = ev.y < y + h / 2
            nodo = self.por_id[fila]
            donde = "antes" if arriba else "dentro" if isinstance(nodo, Slot) else "despues"
            self.marcar((fila, donde))
            estado.set({"antes": tr("Soltar antes de "), "despues": tr("Soltar después de "),
                        "dentro": tr("Soltar dentro de ")}[donde] + self.t.item(fila, "text"))
            return "break"

        def marcar(self, destino):
            """Highlight the target row and remove the previous highlight."""
            if self.destino and self.t.exists(self.destino[0]):
                fila = self.destino[0]
                self.t.item(fila, tags=[x for x in self.t.item(fila, "tags") if x != "destino"])
            self.destino = destino
            if destino:
                self.t.item(destino[0], tags=[*self.t.item(destino[0], "tags"), "destino"])

        def soltar(self, ev):
            """Move the dragged row to the marked target."""
            if self.arrastre and self.destino:
                nodo = self.por_id[self.arrastre[0]]
                fila, donde = self.destino
                self.marcar(None)
                destino = self.por_id[fila]
                self.estructura(lambda: g.modelo.mover(self.seccion, nodo, destino, donde), [nodo])
            self.arrastre = None

    # ---- installing from files
    # Slow work runs in a thread through esperando(). That thread must never touch Tk: to ask for a password it leaves
    # the question in 'dudas', and esperando() shows it.

    claves, dudas = [], []  # passwords that have worked, kept only while the manager is open; and pending questions

    def pedir_clave(nombre, mala):
        """Ask for the password of an archive, from the thread that opens it; raise ErrorGestor if cancelled."""
        duda = {"nombre": nombre, "mala": mala, "clave": None, "lista": threading.Event()}
        dudas.append(duda)
        duda["lista"].wait()
        if duda["clave"] is None:
            raise ErrorGestor("")
        return duda["clave"]

    def dialogo_clave(padre, nombre, mala):
        """Show the dialog where the password of an archive is typed, and return it, or None if cancelled."""
        d, res = tk.Toplevel(padre), []
        d.title(tr("Contraseña"))
        d.transient(padre)
        d.resizable(False, False)
        d.geometry(f"+{root.winfo_rootx() + px(330)}+{root.winfo_rooty() + px(220)}")
        m = ttk.Frame(d, padding=px(16))
        m.pack(fill="both", expand=True)
        ttk.Label(m, text=tr("{} tiene contraseña.", nombre), font=("Segoe UI", 9, "bold"), wraplength=px(420)).pack(
            anchor="w")
        ttk.Label(m, wraplength=px(420), foreground="#b00020" if mala else "", text=tr(
            "Esa contraseña no lo abre. Revisa las mayúsculas y los espacios. Si estás seguro de que es la buena, el "
            "archivo está dañado.") if mala else tr(
            "Escríbela para abrirlo. Suele estar en la página de donde lo descargaste.")).pack(
            anchor="w", pady=(px(6), px(10)))
        v, ver = tk.StringVar(d), tk.BooleanVar(d)
        campo = ttk.Entry(m, textvariable=v, width=48, show="•")
        campo.pack(fill="x")
        ttk.Checkbutton(m, text=tr("Mostrar la contraseña"), variable=ver,
                        command=lambda: campo.config(show="" if ver.get() else "•")).pack(anchor="w", pady=px(6))

        def aceptar(_=None):
            """Keep what has been typed, if anything, and close."""
            if v.get().strip():
                res.append(re.sub(r"[\r\n]", "", v.get()))
                d.destroy()
        b = ttk.Button(m, text=tr("Abrir"), command=aceptar, state="disabled")
        b.pack(side="right")
        ttk.Button(m, text=tr("Cancelar"), command=d.destroy).pack(side="right", padx=px(6))
        v.trace_add("write", lambda *_: b.state(["!disabled" if v.get().strip() else "disabled"]))
        d.bind("<Return>", aceptar)
        d.bind("<Escape>", lambda _: d.destroy())
        d.grab_set()
        campo.focus_set()
        root.wait_window(d)
        return res[0] if res else None

    def esperando(mensaje, accion, progreso=False):
        """Run something slow without freezing the window and return (ok, result).

        With 'progreso' it can be cancelled, and the action gets a function to tell (bytes done, total).
        """
        d = tk.Toplevel(root)
        d.title(tr("Gestor Ikemen GO"))
        d.transient(root)
        d.geometry(f"+{root.winfo_rootx() + px(360)}+{root.winfo_rooty() + px(240)}")
        ttk.Label(d, text=mensaje, padding=px(16)).pack()
        b = ttk.Progressbar(d, mode="determinate" if progreso else "indeterminate", length=px(260))
        b.pack(padx=px(16), pady=(0, px(16)))
        va, res = {"hecho": 0, "total": 1, "fuera": False}, []
        if progreso:
            cuanto = ttk.Label(d)
            cuanto.pack()
            ttk.Button(d, text=tr("Cancelar"), command=lambda: va.update(fuera=True)).pack(pady=px(12))
        else:
            b.start(20)
        d.protocol("WM_DELETE_WINDOW", lambda: va.update(fuera=progreso))
        d.grab_set()

        def avisar(hecho, total):
            """Keep how far it is, and stop it if the user has cancelled."""
            if va["fuera"]:
                raise ErrorGestor("")
            va.update(hecho=hecho, total=total)

        def hilo():
            """Run the action in the thread and keep its result or its error."""
            try:
                res.append((True, accion(avisar) if progreso else accion()))
            except (ErrorGestor, OSError) as e:
                res.append((False, str(e)))
            except Exception as e:  # the waiting dialog must never stay open
                res.append((False, f"{type(e).__name__}: {e}"))
        t = threading.Thread(target=hilo, daemon=True)
        t.start()

        def mirar():
            """Show what the thread asks, and close the waiting dialog once it has finished."""
            if dudas:
                duda = dudas.pop()
                try:
                    duda["clave"] = dialogo_clave(d, duda["nombre"], duda["mala"])
                finally:  # the thread is waiting for it
                    duda["lista"].set()
                d.grab_set()
            if t.is_alive():
                if progreso:
                    b.config(value=100 * va["hecho"] / va["total"])
                    cuanto.config(text=tr("{} de {}", tamano(va["hecho"]), tamano(va["total"])))
                d.after(50, mirar)
            else:
                d.destroy()
        d.after(50, mirar)
        root.wait_window(d)
        bien, r = res[0]
        if not bien and r:
            messagebox.showerror(tr("No se ha podido hacer"), r)
        return bien, r

    def elegir_de_lista(rotulo, aviso, columnas, filas, boton, al_aceptar, extra=None, libre=False):
        """Show a dialog with a tickable list.

        'filas' are (values, ticked, allowed). 'al_aceptar' gets the ticked indices and returns True to close;
        'extra' can add widgets above the list, and 'libre' allows accepting with nothing ticked.
        """
        d = tk.Toplevel(root)
        d.title(rotulo)
        d.transient(root)
        d.geometry(f"{px(1040)}x{px(460)}+{root.winfo_rootx() + px(60)}+{root.winfo_rooty() + px(60)}")
        ttk.Label(d, text=aviso, padding=px(8)).pack(anchor="w")
        pie_d = ttk.Frame(d, padding=px(8))
        pie_d.pack(side="bottom", fill="x")
        arriba = ttk.Frame(d, padding=(px(8), 0, px(8), px(8)))
        if extra:
            arriba.pack(fill="x")
        m, t = tabla(d, [("x", "", 34, False), *columnas])
        m.pack(fill="both", expand=True, padx=px(8))
        marcas = {str(i): marcada and puede for i, (_, marcada, puede) in enumerate(filas)}
        for i, (valores, _, puede) in enumerate(filas):
            t.insert("", "end", iid=str(i), values=("", *valores), tags=() if puede else ("gris",))

        def pintar():
            """Redraw the tick boxes and the accept button."""
            for i, v in marcas.items():
                t.set(i, "x", "✕" if not filas[int(i)][2] else "☑" if v else "☐")
            b_ok.config(text=boton if libre else f"{boton} ({sum(marcas.values())})")
            b_ok.state(["!disabled" if libre or any(marcas.values()) else "disabled"])

        def alternar(ids):
            """Toggle the given rows if they are allowed."""
            for i in ids:
                marcas[i] = not marcas[i] and filas[int(i)][2]
            pintar()
        t.bind("<Button-1>", lambda e: t.identify_row(e.y) and alternar([t.identify_row(e.y)]))
        t.bind("<space>", lambda e: alternar(t.selection()))

        def terminar():
            """Accept the ticked rows, and close the dialog if that works."""
            if al_aceptar([int(i) for i, v in marcas.items() if v]):
                d.destroy()
            else:
                d.grab_set()
        b_ok = ttk.Button(pie_d, command=lambda: terminar())
        b_ok.pack(side="right")
        ttk.Button(pie_d, text=tr("Cancelar"), command=d.destroy).pack(side="right", padx=px(6))
        pintar()
        if extra:
            extra(arriba, t)
        d.grab_set()
        root.wait_window(d)

    def instalar_paquetes():
        """Install characters and stages from .zip, .7z or .rar files."""
        rutas = filedialog.askopenfilenames(parent=root, title=tr("Elige los archivos comprimidos"),
                                            filetypes=[(tr("Comprimidos"), "*.zip *.7z *.rar")])
        if not rutas:
            return
        with tempfile.TemporaryDirectory(prefix="gestor_", ignore_cleanup_errors=True) as tmp:
            bien, items = esperando(tr("Abriendo los archivos…"), lambda: g.analizar(
                extraer([Path(r) for r in rutas], Path(tmp), lambda p: p.suffix.lower() == ".def", claves=claves,
                        pedir=pedir_clave)))
            if not bien:
                return
            if not items:
                messagebox.showinfo(tr("Instalar desde archivo"), tr("No hay ningún personaje ni stage dentro."))
                return
            tipos = {"characters": tr("Personaje"), "extrastages": tr("Stage")}
            hechos = []

            def aceptar(elegidos):
                """Copy the chosen packages and return whether it worked."""
                suyos = [items[i] for i in elegidos]
                copiar = {l: a for x in suyos for l, a in x["copiar"].items()}
                bien, _ = esperando(tr("Instalando…"), lambda: g.instalar(
                    copiar, tr("Instalar {}", ", ".join(x["nombre"] for x in suyos))))
                hechos.extend(suyos if bien else [])
                return bien
            elegir_de_lista(tr("Instalar desde archivo"),
                            tr("Se copia a las carpetas del juego lo que marques. "
                               "Nunca se pisa nada de lo que ya tienes."),
                            [("t", tr("Tipo"), 80, False), ("n", tr("Nombre"), 190, True), ("a", tr("Autor"), 110,
                                                                                            True),
                             ("d", tr("Se copiará a"), 190, True), ("o", tr("Nota"), 330, True)],
                            [((tipos[x["tipo"]], x["nombre"], x["autor"], x["destino"], x["nota"]), x["marcar"],
                              x["posible"]) for x in items], tr("Instalar"), aceptar)
        if hechos:
            refrescar(tr("Instalado. Falta añadirlo al juego: está marcado en la lista de abajo."))
            for ed in (pers, stgs):
                ed.lista.marcar([x["destino"] for x in hechos if x["tipo"] == ed.seccion])
            if not any(x["tipo"] == ("characters" if fichas.select() == str(pers.marco) else "extrastages")
                       for x in hechos):
                fichas.select((pers if hechos[0]["tipo"] == "characters" else stgs).marco)

    def importar_musica():
        """Import songs, loose or inside archives, into sound or a subfolder."""
        audio = " ".join("*" + e for e in sorted(AUDIO))
        rutas = [Path(r) for r in filedialog.askopenfilenames(
            parent=root, title=tr("Elige canciones o archivos comprimidos"),
            filetypes=[(tr("Canciones y comprimidos"), f"{audio} *.zip *.7z *.rar"), (tr("Canciones"), audio),
                       (tr("Comprimidos"), "*.zip *.7z *.rar")])]
        if not rutas:
            return
        compr = [r for r in rutas if r.suffix.lower() in COMPRIMIDOS]

        def es_cancion(p):
            """Tell whether a file has an audio extension."""
            return p.suffix.lower() in AUDIO

        with tempfile.TemporaryDirectory(prefix="gestor_", ignore_cleanup_errors=True) as tmp:
            bien, items = esperando(tr("Abriendo los archivos…"), lambda: g.analizar_canciones(
                [r for r in rutas if es_cancion(r)]
                + [p for c in extraer(compr, Path(tmp), es_cancion, claves=claves, pedir=pedir_clave)
                   for p in sorted(c.rglob("*"))]))
            if not bien:
                return
            if not items:
                messagebox.showinfo(tr("Importar canciones"), tr("No hay ninguna canción dentro."))
                return
            antes = leer_ajustes(g.raiz).get("carpeta_musica")  # '' is sound itself
            antes = antes if isinstance(antes, str) else ""
            donde = tk.StringVar(value="sub" if antes else "raiz")
            carpetas = sorted((p.relative_to(g.raiz / "sound").as_posix() for p in (g.raiz / "sound").rglob("*")
                               if p.is_dir()), key=str.lower)
            propuesta = limpiar_nombre(compr[0].stem) if compr else carpetas[0] if carpetas else ""
            sub = tk.StringVar(value=antes or propuesta)
            hechos = []

            def destinos(quienes):
                """Return where the given songs would be copied with the current choice."""
                return g.destinos_canciones(quienes, sub.get() if donde.get() == "sub" else "")

            def aceptar(elegidos):
                """Copy the chosen songs; return False to keep the dialog open."""
                if donde.get() == "sub" and not limpiar_nombre(sub.get()):
                    messagebox.showerror(tr("Importar canciones"), tr("Escribe el nombre de la subcarpeta."))
                    return False
                suyas = [items[i] for i in elegidos]
                copiar = {l: x["origen"] for l, x in zip(destinos(suyas), suyas) if l}
                if not copiar:
                    messagebox.showinfo(tr("Importar canciones"), tr("Ya tenías todas esas canciones ahí."))
                    return True
                bien, _ = esperando(tr("Instalando…"), lambda: g.instalar(
                    copiar, tr("Importar {} canciones a {}", len(copiar), next(iter(copiar)).rsplit("/", 1)[0])))
                hechos.extend(copiar if bien else [])
                if bien:
                    intentar(lambda: guardar_ajuste("carpeta_musica", sub.get() if donde.get() == "sub" else ""))
                return bien

            def extra(marco, t):
                """Add the destination controls to the dialog."""
                def repintar(*_):
                    """Show where each song would go."""
                    for i, l in enumerate(destinos(items)):
                        t.set(str(i), "d", "" if items[i]["fallo"] else l or tr("ya la tienes ahí"))

                def escrito(*_):
                    """Choose the subfolder option when its name is edited."""
                    donde.set("sub")
                ttk.Label(marco, text=tr("¿Dónde las guardo?"), font=("Segoe UI", 9, "bold")).pack(side="left")
                for v, rotulo in (("raiz", tr("En sound")), ("sub", tr("En la subcarpeta:"))):
                    ttk.Radiobutton(marco, text=rotulo, value=v, variable=donde, command=repintar).pack(
                        side="left", padx=(px(8), 0))
                c = ttk.Combobox(marco, textvariable=sub, values=carpetas, width=28)
                c.pack(side="left", padx=px(6))
                ttk.Label(marco, text=tr("Elige una o escribe un nombre nuevo para crearla."),
                          style="Nota.TLabel").pack(side="left")
                sub.trace_add("write", escrito)
                sub.trace_add("write", repintar)
                repintar()
            elegir_de_lista(tr("Importar canciones"), tr("Marca las que quieras y elige dónde guardarlas."),
                            [("n", tr("Canción"), 300, True), ("d", tr("Se copiará a"), 320, True),
                             ("o", tr("Nota"), 260, True)],
                            [((x["nombre"], "", x["fallo"] or x["nota"]), not x["nota"], not x["fallo"])
                             for x in items],
                            tr("Importar"), aceptar, extra)
        if hechos:
            refrescar(tr("Canciones importadas: {}.", len(hechos)))

    def elegir_cancion(para, actual=None, con_musica=False):
        """Show the songs, with a search box, to pick one for the given stage or character.

        Returns its path, '' for no music, or None if cancelled. 'actual' is the file in use now.
        """
        d = tk.Toplevel(root)
        d.title(f"{tr('Elegir canción')}: {para}")
        d.transient(root)
        d.geometry(f"{px(760)}x{px(560)}+{root.winfo_rootx() + px(200)}+{root.winfo_rooty() + px(40)}")
        res, usos = [], g.usos_musica()
        caja, busca = buscador(d, lambda: pintar())
        caja.pack(fill="x", padx=px(8), pady=px(8))
        abajo = ttk.Frame(d, padding=px(8))
        abajo.pack(side="bottom", fill="x")
        m, t = tabla(d, [("u", tr("La usa"), 240, True)], arbol=(tr("Canción"), 440), selectmode="browse")
        m.pack(fill="both", expand=True, padx=px(8))

        def elegida():
            """Return the selected song, or None."""
            s = t.selection()
            return g.canciones[int(s[0])] if s and s[0].isdigit() else None

        def pintar(marcar=None):
            """List the songs that match the search."""
            llenar_canciones(t, usos, busca.get(), marcar or elegida())
            botones()

        def botones(_=None):
            """Update the buttons for the selected song and what is playing."""
            c = elegida()
            b_oir.config(text=tr("■ Parar") if c and sonido.es(g.raiz / c) else tr("▶ Escuchar"))
            b_oir.state(["!disabled" if c else "disabled"])
            b_usar.state(["!disabled" if c and c not in g.canciones_malas else "disabled"])

        def usar(cancion):
            """Close the dialog with that choice."""
            if cancion is not None and cancion not in g.canciones_malas:
                res.append(cancion)
                d.destroy()

        def al_teclado(_):
            """Go from the search box to the first song found."""
            primera = next((i for p in t.get_children() for i in t.get_children(p)), None)
            if primera:
                t.focus_set()
                t.focus(primera)
                t.selection_set(primera)
            return "break"

        b_usar = ttk.Button(abajo, text=tr("Usar esta canción"), command=lambda: usar(elegida()))
        b_usar.pack(side="right")
        b_nada = ttk.Button(abajo, text=tr("Dejar sin música"), command=lambda: usar(""))
        b_nada.pack(side="right", padx=px(6))
        b_nada.state(["!disabled" if con_musica else "disabled"])
        ttk.Button(abajo, text=tr("Cancelar"), command=d.destroy).pack(side="right")
        b_oir = ttk.Button(abajo, command=lambda: sonido.tocar(g.raiz / elegida()))
        b_oir.pack(side="left")
        ttk.Label(abajo, text=tr("Doble clic: escuchar. Intro: usar."), style="Nota.TLabel").pack(
            side="left", padx=px(8))
        t.bind("<<TreeviewSelect>>", botones)
        t.bind("<Double-1>", lambda e: t.identify_row(e.y).isdigit() and sonido.tocar(g.raiz / elegida()))
        t.bind("<Return>", lambda e: usar(elegida()))
        caja.campo.bind("<Return>", al_teclado)
        caja.campo.bind("<Down>", al_teclado)
        sonido.avisar.append(botones)
        pintar(next((c for c in g.canciones if actual and g.raiz / c == actual), None))
        d.grab_set()
        caja.campo.focus_set()
        root.wait_window(d)
        sonido.avisar.remove(botones)
        return res[0] if res else None

    def confirmar_borrado(rotulo, suyos, lineas):
        """Ask twice before deleting some items; 'lineas' describes each one. Returns True if both say yes."""
        lineas = lineas[:15] + ([tr("\n  … y {} más", len(lineas) - 15).strip("\n")] if len(lineas) > 15 else [])
        if not messagebox.askyesno(rotulo, tr("¿Borrar esto del disco? ({})\n\n{}", tamano(
                sum(x["bytes"] for x in suyos)), "\n".join(lineas)), icon="warning", default="no"):
            return False
        ultima = tr("Última comprobación: se va a borrar «{}» de tus carpetas del juego.\n\n"
                    "¿Seguro que quieres borrarlo?", suyos[0]["nombre"]) if len(suyos) == 1 else tr(
                    "Última comprobación: se van a borrar {} elementos de tus carpetas del juego.\n\n"
                    "¿Seguro que quieres borrarlos?", len(suyos))
        return messagebox.askyesno(rotulo, ultima, icon="warning", default="no")

    def borrar_repetidas():
        """Show the songs that are more than once and delete the extra copies, asking twice."""
        rotulo = tr("Canciones repetidas")
        if g.modelo.sucio():
            messagebox.showinfo(rotulo, tr("Hay cambios sin guardar. Guárdalos o descártalos antes de borrar."))
            return
        g.escanear()
        bien, repes = esperando(tr("Buscando canciones repetidas…"), g.repetidas)
        if not bien:
            return
        if not repes:
            messagebox.showinfo(rotulo, tr("No hay canciones repetidas."))
            return
        items = [x for grupo in repes for x in grupo]
        primeras = {grupo[0]["clave"] for grupo in repes}
        hechos = []

        def aceptar(indices):
            """Check that a copy of each stays and confirm twice; return False to keep the dialog open."""
            suyos = [items[i] for i in indices]
            claves, lineas = {x["clave"] for x in suyos}, []
            for grupo in repes:
                queda = next((x["nombre"] for x in grupo if x["clave"] not in claves), None)
                if queda is None:
                    messagebox.showerror(rotulo, tr(
                        "De cada canción tiene que quedar al menos una copia. Desmarca una de:\n\n{}",
                        "\n".join(x["nombre"] for x in grupo)))
                    return False
                lineas += [f"  •  {x['nombre']}   ({tr('en su lugar: {}', queda)})"
                           for x in grupo if x["clave"] in claves]
            if not confirmar_borrado(rotulo, suyos, lineas):
                return False
            sonido.parar()  # Windows won't move a file that is playing
            if not intentar(lambda: g.borrar_repetidas([x["clave"] for x in suyos])):
                return False
            hechos.extend(suyos)
            return True

        elegir_de_lista(rotulo, tr("Son copias iguales. Marca las que sobran: lo que use una de ellas pasará a "
                                   "usar la que se queda."),
                        [("g", tr("Grupo"), 60, False), ("n", tr("Canción"), 400, True),
                         ("t", tr("Ocupa"), 70, False), ("o", tr("Nota"), 400, True)],
                        [((str(n), x["nombre"], tamano(x["bytes"]), "; ".join(filter(None, (
                            tr("para quedarse") if x["clave"] in primeras else "", x["nota"])))),
                          x["clave"] not in primeras, x["posible"])
                         for n, grupo in enumerate(repes, 1) for x in grupo], tr("Borrar"), aceptar)
        if hechos:
            refrescar(tr("Borrado: {}. Con «Deshacer último cambio» lo recuperas.",
                         ", ".join(x["nombre"] for x in hechos[:3]) + ("…" if len(hechos) > 3 else "")))

    def borrar_del_disco(seccion):
        """Choose what to delete from disk and ask for confirmation twice.

        'seccion' is 'characters', 'extrastages' or 'songs'. What is selected comes already ticked.
        """
        rotulo = tr("Borrar del disco")
        if g.modelo.sucio():
            messagebox.showinfo(rotulo, tr("Hay cambios sin guardar. Guárdalos o descártalos antes de borrar."))
            return
        g.escanear()
        items = g.borrables(seccion)
        if not items:
            messagebox.showinfo(rotulo, tr("No hay ninguna canción.") if seccion == "songs" else tr(
                "No hay nada que se pueda borrar.\n\n"
                "Solo se borra lo que no está en el juego: desactívalo y guarda antes."))
            return
        if seccion == "songs":
            elegidos = {cancion_marcada()}
        else:
            ed = pers if seccion == "characters" else stgs
            elegidos = {x for n in ed.elegidos() for e in (n.entradas() if isinstance(n, Slot) else [n])
                        for x in (e.decl, norm(g.localizar(e.decl, ed.base)[0] or ""))}
        hechos = []

        def aceptar(indices):
            """Confirm twice and delete; return False to keep the dialog open."""
            suyos = [items[i] for i in indices]
            lineas = [f"  •  {x['nombre']}" + (f"   ({x['nota']})" if x["nota"] else "") for x in suyos]
            if not confirmar_borrado(rotulo, suyos, lineas):
                return False
            sonido.parar()  # Windows won't move a file that is playing
            if not intentar(lambda: g.borrar(seccion, [x["clave"] for x in suyos])):
                return False
            hechos.extend(suyos)
            return True

        aviso = tr("Marca las canciones que quieras borrar. Lo que las use se quedará sin esa música.") \
            if seccion == "songs" else tr("Solo sale lo desactivado o sin cargar. Para borrar algo que está en el "
                                          "juego, desactívalo y guarda antes.")
        elegir_de_lista(rotulo, aviso, [("n", tr("Nombre"), 260, True), ("r", tr("Se borrará"), 330, True),
                                        ("t", tr("Ocupa"), 70, False), ("o", tr("Nota"), 300, True)],
                        [((x["nombre"], ", ".join(map(mostrar, x["rutas"])),
                           tamano(x["bytes"]) if x["rutas"] else "", x["nota"]),
                          x["clave"] in elegidos or not elegidos.isdisjoint(x["defs"]), x["posible"])
                         for x in items], tr("Borrar"), aceptar)
        if hechos:
            refrescar(tr("Borrado: {}. Con «Deshacer último cambio» lo recuperas.",
                         ", ".join(x["nombre"] for x in hechos[:3]) + ("…" if len(hechos) > 3 else "")))

    def generar_vistas():
        """Show previews for the stages without one and save the ticked ones."""
        faltan = g.stages_sin_vista()
        if not faltan:
            messagebox.showinfo(tr("Vistas previas"), tr("Todos los stages ya tienen su vista previa."))
            return
        v = tk.Toplevel(root)
        v.title(tr("Generar vistas previas"))
        v.transient(root)
        ttk.Label(v, text=tr("Estos stages no tienen imagen. Pulsa una para marcarla o desmarcarla."),
                  padding=px(8)).pack(anchor="w")
        pie = ttk.Frame(v, padding=px(8))
        pie.pack(side="bottom", fill="x")
        progreso = ttk.Label(pie)
        progreso.pack(side="left")

        def contar():
            """Update the accept button with the number of ticked previews."""
            n = sum(gal.marcas.values())
            b_ok.config(text=tr("Añadir {} al juego", n))
            b_ok.state(["!disabled" if n and not gal.cola else "disabled"])

        def generar(i):
            """Generate the preview of one stage and tick it if it works."""
            hechas = len(faltan) - len(gal.cola)
            progreso.config(text=tr("Generando {} de {}…", hechas, len(faltan)) if gal.cola else "")
            vista = g.vista_previa(*faltan[i])
            gal.poner(i, vista and escalar(_png(*vista[:2], 2, vista[2]), gal.aw, gal.ah),
                      tr("No se puede generar: su fondo no se compone de capas 2D."))
            if vista:
                gal.marcar(i, True)

        def aceptar():
            """Write the ticked previews after confirmation."""
            elegidos = [faltan[i] for i in sorted(gal.marcas) if gal.marcas[i]]
            if messagebox.askyesno(tr("Vistas previas"), tr("¿Añadir la vista previa al .sff de {} stage(s)?\n\nSe "
                                                        "guarda una copia y puedes deshacerlo.", len(elegidos)),
                                   parent=v) \
                    and intentar(lambda: g.guardar_vistas(elegidos)):
                v.destroy()
                refrescar(tr("Vistas previas añadidas: {}. Reinicia el juego para verlas.", len(elegidos)))
        b_ok = ttk.Button(pie, text=tr("Añadir al juego"), command=aceptar)
        b_ok.pack(side="right")
        b_ok.state(["disabled"])
        ttk.Button(pie, text=tr("Cancelar"), command=v.destroy).pack(side="right", padx=px(6))
        gal = Galeria(v, [titulo(d, Path(r).stem) for r, d in faltan], contar)
        v.grab_set()
        gal.cargar(generar, contar)

    def anadir(editor, elegidos):
        """Add the chosen elements to the pending list and select them."""
        hecho = []
        if intentar(lambda: hecho.extend(g.anadir(editor.seccion, elegidos))):
            editor.pintar(hecho)
            actualizar_pie()

    def anadir_personajes(elegidos):
        """Add characters, asking for an extra confirmation first."""
        nombres = "\n".join(f"  •  {e['nombre']}   ({e['entrada']})" for e in elegidos[:20])
        if len(elegidos) > 20:
            nombres += tr("\n  … y {} más", len(elegidos) - 20)
        if messagebox.askyesno(tr("Confirmar personajes"),
                               tr("¿Seguro que quieres añadir al juego {} personaje(s)?\n\n{}", len(elegidos), nombres),
                               icon="warning", default="no"):
            anadir(pers, elegidos)

    pers = Editor("characters", tr("Personajes"), tr("Añadir marcados…"),
                  tr("Todos los personajes de la carpeta chars ya están en la lista."), False, anadir_personajes)
    stgs = Editor("extrastages", tr("Stages"), tr("Añadir marcados"),
                  tr("Todos los stages de la carpeta stages ya están en la lista."), True, lambda e: anadir(stgs, e))

    # ---- Music tab
    # The list t_st holds the selected stage, also for the cards. pintar_musica() rebuilds everything.
    fm = ttk.Frame(fichas, padding=px(8))
    fichas.add(fm, text=tr("Música"))
    pie = ttk.Frame(fm)
    pie.pack(side="bottom", fill="x", pady=(px(8), 0))
    dos = ttk.PanedWindow(fm, orient="horizontal")
    dos.pack(fill="both", expand=True)
    izq, der = ttk.Frame(dos), ttk.Frame(dos)
    dos.add(izq, weight=3)
    dos.add(der, weight=2)
    ttk.Label(izq, text=tr("1. Elige el stage")).pack(anchor="w", pady=(0, px(6)))
    m_st, t_st = tabla(izq, [("m", tr("Música actual"), 250, True)], arbol=(tr("Stage"), 300), selectmode="browse",
                       style="Fotos.Treeview")
    cartas = Tarjetas(izq, t_st)
    minis = Iconos(lambda r: cubrir(vista_stage(r), *MINI), lambda: poner_minis())
    v_musica = leer_ajustes(g.raiz).get("vista_musica")
    v_musica = tk.StringVar(value=v_musica if v_musica in ("Parrilla", "Lista") else "Parrilla")
    barra_m = ttk.Frame(izq)
    barra_m.pack(side="top", fill="x", pady=(0, px(6)))
    filtro = tk.StringVar(value="todos")
    b_filtro = {}
    for v in ("sin", "con", "todos"):
        b_filtro[v] = ttk.Radiobutton(barra_m, value=v, variable=filtro, style="Toolbutton",
                                      command=lambda: pintar_stages())
        b_filtro[v].pack(side="right", padx=(px(4), 0))
    caja_st, busca_st = buscador(izq, lambda: pintar_stages())
    caja_st.pack(side="top", fill="x", padx=(0, px(6)), pady=(0, px(6)))

    def vista_musica(recordar=False):
        """Switch the stages of the Music tab between pictures and list."""
        en_cartas = v_musica.get() == "Parrilla"
        (m_st if en_cartas else cartas.marco).pack_forget()
        (cartas.marco if en_cartas else m_st).pack(fill="both", expand=True, padx=(0, px(6)))
        if recordar:
            intentar(lambda: guardar_ajuste("vista_musica", v_musica.get()))
            poner_minis()
            cartas.dibujar()

    def poner_minis():
        """Put the thumbnails in the list of stages, if it is on screen."""
        if v_musica.get() == "Lista":
            for i, s in enumerate(datos["stages"]):
                t_st.item(str(i), image=minis.pedir(s["ruta"]) or sin_foto)
    for v, rotulo in (("Parrilla", tr("Imágenes")), ("Lista", tr("Lista"))):
        ttk.Radiobutton(barra_m, text=rotulo, value=v, variable=v_musica, style="Toolbutton",
                        command=lambda: vista_musica(True)).pack(side="left", padx=(0, px(4)))
    aviso_son = ttk.Label(der)
    aviso_son.pack(anchor="w", pady=(0, px(6)))
    caja_so, busca_so = buscador(der, lambda: pintar_canciones())
    caja_so.pack(fill="x", pady=(0, px(6)))
    m, t_so = tabla(der, [("u", tr("La usa"), 120, True)], arbol=(tr("Canción"), 330), selectmode="browse")
    m.pack(fill="both", expand=True)
    # 'todos' has every stage and 'stages' those on screen, in the same order as the rows of t_st
    datos = {"todos": [], "stages": [], "canciones": [], "usos": {}}
    vista_musica()

    def stage_sel():
        """Return the stage selected in the Music tab, or None."""
        s = t_st.selection()
        return datos["stages"][int(s[0])] if s else None

    def cancion_sel():
        """Return the selected song if the game can play it, or None."""
        s = t_so.selection()
        c = datos["canciones"][int(s[0])] if s and s[0].isdigit() else None  # groups don't count
        return None if c in g.canciones_malas else c

    def musica_en_def(rutas, cancion):
        """Write a song in the bgmusic line of the .def of one or several stages.

        It offers to fix the song's name and to clear old loop points.
        """
        cancion = con_nombre_valido(cancion)
        if cancion is None:
            stgs.form.cargar(stgs.form.entradas, stgs.form.nombre.cget("text"), stgs.form.nota.cget("text"))
            return
        con_bucle = sum(map(g.bucle, rutas)) if cancion else 0
        quitar = con_bucle > 0 and messagebox.askyesno(tr("Puntos de bucle"), tr(
            "Este stage tiene puntos de bucle ajustados a su canción anterior.\n\n"
            "¿Borrarlos para que la nueva suene entera? (recomendado)") if len(rutas) == 1 else tr(
            "Stages con puntos de bucle ajustados a su canción anterior: {}.\n\n"
            "¿Borrarlos para que la nueva suene entera? (recomendado)", con_bucle))
        bien = intentar(lambda: g.poner_musica(rutas, cancion, quitar))
        g.escanear()
        stgs.pintar()
        pintar_musica()
        donde = rutas[0] if len(rutas) == 1 else tr("{} stages", len(rutas))
        actualizar_pie(tr("Guardado en {}: {}", donde, cancion or tr("sin música")) if bien else None)

    def poner(cancion):
        """Give a song, or none, to the selected stage.

        If the filter then hides the stage, the next one is selected, ready to go on.
        """
        st = stage_sel()
        puesto = datos["stages"].index(st)
        musica_en_def([st["ruta"]], cancion)
        if stage_sel() is None and datos["stages"]:
            i = min(puesto, len(datos["stages"]) - 1)
            t_st.selection_set(str(i))
            t_st.see(str(i))
            cartas.ver(i)
            estado.set(tr("Guardado en {}: {}. Siguiente: {}", st["ruta"], cancion or tr("sin música"),
                          datos["stages"][i]["nombre"]))

    b_poner = ttk.Button(pie, text=tr("Poner esta canción"), command=lambda: poner(cancion_sel()))
    b_poner.pack(side="right")
    b_quitar = ttk.Button(pie, text=tr("Dejar sin música"), command=lambda: poner(""))
    b_quitar.pack(side="right", padx=px(6))
    if sys.platform == "win32":
        ttk.Button(pie, text=tr("Abrir carpeta sound"),
                   command=lambda: intentar(lambda: os.startfile(g.raiz / "sound"))).pack(side="left")

    ttk.Button(pie, text=tr("Importar canciones…"), command=importar_musica).pack(side="left", padx=px(6))
    ttk.Button(pie, text=tr("Borrar canciones…"), command=lambda: borrar_del_disco("songs")).pack(side="left")
    ttk.Button(pie, text=tr("Buscar repetidas…"), command=borrar_repetidas).pack(side="left", padx=px(6))

    def cancion_marcada():
        """Return the selected song, whether or not it plays."""
        s = t_so.selection()
        return datos["canciones"][int(s[0])] if s and s[0].isdigit() else None

    def oir_marcada():
        """Return the file of the selected song, or None."""
        c = cancion_marcada()
        return g.raiz / c if c else None

    def arreglar_marcada():
        """Fix the name of the selected song and refresh the tabs."""
        if con_nombre_valido(cancion_marcada()):
            stgs.pintar()
            pintar_musica()
            actualizar_pie(tr("Nombre arreglado: el juego ya puede leerla."))
    b_arreglar = ttk.Button(pie, text=tr("Arreglar nombre…"), command=arreglar_marcada)
    b_arreglar.pack(side="right")
    b_oir = ttk.Button(pie, command=lambda: sonido.tocar(oir_marcada()))
    b_oir.pack(side="right", padx=px(6))

    def boton_escuchar():
        """Update everything that shows which song is playing."""
        a = oir_marcada()
        b_oir.config(text=tr("■ Parar") if sonido.es(a) else tr("▶ Escuchar"))
        b_oir.state(["!disabled" if a else "disabled"])
        cartas.dibujar()
        if stgs.parrilla:
            stgs.parrilla.dibujar()

    def oir_stage(ev):
        """Play the music of the double-clicked stage."""
        fila = t_st.identify_row(ev.y)
        if fila:
            sonido.tocar(musica_de(*g.localizar(datos["stages"][int(fila)]["ruta"], "stages/"))[2])
    sonido.avisar.append(boton_escuchar)
    t_so.bind("<Double-1>", lambda e: t_so.identify_row(e.y).isdigit() and sonido.tocar(oir_marcada()))
    t_st.bind("<Double-1>", oir_stage)

    def botones_musica(_=None):
        """Enable the buttons that make sense for the selection."""
        st = stage_sel()
        boton_escuchar()
        b_arreglar.state(["!disabled" if NOMBRE_MALO.search(cancion_marcada() or "") else "disabled"])
        b_poner.state(["!disabled" if st and cancion_sel() else "disabled"])
        b_quitar.state(["!disabled" if st and st["musica"] else "disabled"])
    t_st.bind("<<TreeviewSelect>>", botones_musica)
    t_so.bind("<<TreeviewSelect>>", botones_musica)

    def motivo(_):
        """Say at the bottom why the selected song won't play."""
        s = t_so.selection()
        c = datos["canciones"][int(s[0])] if s and s[0].isdigit() else None
        if c in g.canciones_malas:
            estado.set(tr("«{}» no sonará: {}.", c[len("sound/"):], g.canciones_malas[c]))
        elif c and NOMBRE_MALO.search(c):
            estado.set(tr("El juego no puede leer ese nombre. Pulsa «Arreglar nombre…»."))
    t_so.bind("<<TreeviewSelect>>", motivo, add="+")

    def con_musica(s):
        """Tell whether a stage has music that will play, of its own or extra."""
        return bool(s["musica"] and not s["fallo"] or s["extra"])

    def pintar_stages():
        """List the stages that match the search and the filter, keeping the selection."""
        st = stage_sel()
        hay = [s for s in datos["todos"] if coincide(busca_st.get(), s["nombre"], mostrar(s["ruta"]))]
        con = [s for s in hay if con_musica(s)]
        sin = [s for s in hay if not con_musica(s)]
        for v, rotulo, lista in (("todos", tr("Todos ({})"), hay), ("con", tr("Con música ({})"), con),
                                 ("sin", tr("Sin música ({})"), sin)):
            b_filtro[v].config(text=rotulo.format(len(lista)))
        datos["stages"] = {"todos": hay, "con": con, "sin": sin}[filtro.get()]
        t_st.delete(*t_st.get_children())
        for i, s in enumerate(datos["stages"]):
            musica = (s["musica"] or "—") + (f"  ({s['fallo']})" if s["fallo"] else "")
            if s["extra"]:
                musica += "  + extra: " + ", ".join(s["extra"])
            t_st.insert("", "end", iid=str(i), text="  " + s["nombre"], values=(musica,), image=sin_foto,
                        tags=("mal",) if s["fallo"] else ())
            if st and s["ruta"] == st["ruta"]:
                t_st.selection_set(str(i))
                t_st.see(str(i))
        cartas.stages = datos["stages"]
        poner_minis()
        cartas.dibujar()
        if t_st.selection():
            cartas.ver(int(t_st.selection()[0]))
        else:
            cartas.c.yview_moveto(0)
        botones_musica()

    def llenar_canciones(t, usos, busca="", elegida=None):
        """Fill a tree with the songs that match a search, in groups: failing, unused and used.

        Each row is named after the position of its song in g.canciones.
        """
        t.delete(*t.get_children())
        t.tag_configure("mal", foreground="#b00020")
        grupos_c = {"malas": [], "libres": [], "usadas": []}
        for i, c in enumerate(g.canciones):
            if coincide(busca, mostrar(c[len("sound/"):]), *usos.get(c, [])):
                grupos_c["malas" if c in g.canciones_malas else "usadas" if c in usos else "libres"].append((i, c))
        for k, rotulo in (("malas", tr("No suenan ({})")), ("libres", tr("Sin usar ({})")),
                          ("usadas", tr("Ya usadas ({})"))):
            if not grupos_c[k] and (k == "malas" or not g.canciones):
                continue
            mal = ("mal",) if k == "malas" else ()
            t.insert("", "end", iid=k, open=True, text=rotulo.format(len(grupos_c[k])), tags=mal)
            for i, c in grupos_c[k]:
                t.insert(k, "end", iid=str(i), text=("⚠ " if NOMBRE_MALO.search(c) else "") + c[len("sound/"):],
                         values=(", ".join(usos.get(c, [])),), tags=mal)
                if c == elegida:
                    t.selection_set(str(i))
                    t.see(str(i))

    def pintar_canciones():
        """List the songs that match the search, keeping the selection."""
        llenar_canciones(t_so, datos["usos"], busca_so.get(), cancion_marcada())
        botones_musica()

    def pintar_musica():
        """Read the music of every stage again and redraw both lists."""
        so = cancion_marcada()
        datos.update(todos=g.musica_stages(), canciones=g.canciones, usos=g.usos_musica())
        pintar_stages()
        llenar_canciones(t_so, datos["usos"], busca_so.get(), so)
        aviso_son.config(text=tr("2. Elige la canción") if datos["canciones"]
                         else tr("La carpeta sound está vacía: mete ahí tus canciones y pulsa Actualizar"))
        botones_musica()

    # ---- Options tab: matches per order and who is in each one
    # Grupos is the board at the bottom and pintar_opciones() the table at the top. Both edit the same model as
    # the other tabs.

    class Grupos(Iconos):
        """The opponent board: a row per order, whose characters can be dragged."""

        N, PASO, ALTO, CAB = px(52), px(66), px(74), px(215)
        AYUDA = tr("Arrastra un personaje a otra fila para cambiarle el order, o pulsa + para añadir. "
                   "Ctrl: elegir varios.")

        def __init__(self, padre):
            """Build the mode selector, the canvas and the buttons."""
            super().__init__(lambda d: foto(g.imagen(d, "chars/", (g.motif["retrato"], (9000, 0))), self.N, self.N),
                             self.dibujar)
            self.filas, self.celdas, self.elegidos, self.arrastre, self.encima = [], [], [], None, None
            f = self.marco = ttk.Frame(padre)
            barra = ttk.Frame(f)
            barra.pack(fill="x", pady=(0, px(6)))
            self.modo = tk.StringVar(f, "order")
            for v, rotulo in (("order", tr("Arcade, equipos y contrarreloj")), ("ordersurvival", tr("Supervivencia"))):
                ttk.Radiobutton(barra, text=rotulo, value=v, variable=self.modo, style="Toolbutton",
                                command=lambda: self.elegir([])).pack(side="left", padx=(0, px(4)))
            self.aviso = ttk.Label(barra, font=("Segoe UI", 9, "bold"))
            self.aviso.pack(side="right")
            pie = ttk.Frame(f)
            pie.pack(side="bottom", fill="x", pady=(px(6), 0))
            self.info = ttk.Label(pie, style="Nota.TLabel", text=self.AYUDA)
            self.info.pack(side="left")
            self.b_quitar = ttk.Button(pie, text=tr("Quitar: que no salga nunca"), command=lambda: self.mover(0))
            self.b_quitar.pack(side="right")
            self.b_mover = ttk.Button(pie, text=tr("Mover"), command=self.mover_escrito)
            self.b_mover.pack(side="right", padx=px(6))
            self.a_order = tk.StringVar(f, "1")
            numerico(pie, self.a_order, 0, 99).pack(side="right")
            ttk.Label(pie, text=tr("Mover a order:")).pack(side="right", padx=px(4))
            cuerpo = ttk.Frame(f)
            cuerpo.pack(fill="both", expand=True)
            c = self.c = tk.Canvas(cuerpo, bg=Parrilla.FONDO, highlightthickness=0, height=px(200))
            b = ttk.Scrollbar(cuerpo, command=c.yview)
            c.configure(yscrollcommand=b.set)
            b.pack(side="right", fill="y")
            c.pack(side="left", fill="both", expand=True)
            self.fantasma = tk.Label(root, bd=px(2), relief="solid", bg=Parrilla.FONDO, fg="white")
            c.bind("<MouseWheel>", lambda e: c.yview_scroll(-1 if e.delta > 0 else 1, "units"))
            c.bind("<Configure>", lambda e: self.dibujar())
            c.bind("<ButtonPress-1>", self.coger)
            c.bind("<B1-Motion>", self.arrastrar)
            c.bind("<ButtonRelease-1>", self.soltar)
            c.bind("<Motion>", self.pasar)
            c.bind("<Leave>", lambda e: self.info.config(text=self.AYUDA))

        # -- calculations

        def order(self, e):
            """Return the order of a character in the mode on screen."""
            return e.orders()["survival" if self.modo.get() == "ordersurvival" else "default"]

        def modos(self):
            """Return the match options that apply to the mode on screen."""
            superv = self.modo.get() == "ordersurvival"
            return [o for o in g.modelo.opciones() if ("survival" in o.modo.lower()) == superv]

        def calcular(self):
            """Work out the board: (rows, ids of those that appear, total opponents).

            Each row is (order, its characters, [(mode, matches)]).
            """
            tablas, rivales = g.tablas_order(), g.rivales()
            modos = [(o, reparto(o, tablas), orders_que_salen(o, tablas)) for o in self.modos()]
            salen = {id(e) for e in rivales for _, k, si in modos if e.orders().get(k) in si}
            grupos = {}
            for e in rivales:
                grupos.setdefault(self.order(e), []).append(e)
            usados = [i for o, _, _ in modos for i, v in enumerate(o.valores, 1) if v]
            tope = max([1, *usados, *(n for n in grupos if n < 100)])
            orden = [0, *range(1, tope + 2), *sorted(n for n in grupos if n < 0 or n > tope + 1)]
            filas = []
            for n in orden:
                pide = [(tr(NOMBRE_MODO.get(o.modo.lower(), o.modo)), o.valores[n - 1]) for o, _, _ in modos
                        if 0 < n <= len(o.valores) and o.valores[n - 1]]
                filas.append((n, grupos.get(n, []), pide))
            return filas, salen, len(rivales)

        # -- drawing

        def dibujar(self):
            """Redraw the board."""
            if fichas.select() != str(ft):
                return  # not on screen: don't draw or read images
            c = self.c
            c.delete("all")
            try:
                filas, salen, total = self.calcular()
            except ErrorGestor:  # unreadable options; already reported above
                return
            vivos = {id(e) for _, es, _ in filas for e in es}
            self.elegidos = [e for e in self.elegidos if id(e) in vivos]
            marcados = {id(e) for e in self.elegidos}
            nunca = total - len(salen)
            self.aviso.config(text=tr("No salen nunca de rival: {} de {}", nunca, total))
            self.filas, self.celdas, y, ancho = [], [], 0, max(c.winfo_width(), px(400))
            cols = max(1, (ancho - self.CAB - px(8)) // self.PASO)
            for n, es, pide in filas:
                alto = -(-(len(es) + 1) // cols) * self.ALTO + px(8)
                perdidos = n and es and not any(id(e) in salen for e in es)
                fondo = "#3a2630" if n == 0 or perdidos else "#222e3c"
                c.create_rectangle(0, y, ancho, y + alto - px(4), fill=fondo, outline="", tags=f"f{n}")
                c.create_text(px(10), y + px(8), anchor="nw", fill="white", font=("Segoe UI", 10, "bold"),
                              text=tr("No salen nunca (order 0)") if n == 0 else tr("Order {}", n))
                if n == 0:
                    nota = tr("Nunca te tocan de rival. Tú sí puedes elegirlos.")
                elif perdidos:
                    nota = tr("Tampoco salen: ningún modo llega a pedir combates de este order.")
                elif pide:
                    nota = "\n".join(f"{m}: " + (tr("sin límite") if v == -1 else tr("1 combate") if v == 1 else
                                                 tr("{} combates", v)) for m, v in pide)
                else:
                    nota = tr("Libre: ponle combates arriba para usarlo.")
                c.create_text(px(10), y + px(27), anchor="nw", width=self.CAB - px(20), text=nota, font=letra,
                              fill="#ff8a95" if perdidos else "#9fb0c3")
                for i, e in enumerate([*es, None]):
                    x, y1 = self.CAB + i % cols * self.PASO, y + px(4) + i // cols * self.ALTO
                    self.celdas.append((x, y1, e, n))
                    x1 = x + (self.PASO - self.N) // 2
                    if e is None:
                        c.create_rectangle(x1, y1, x1 + self.N, y1 + self.N, outline="#6d8199", dash=(3, 3))
                        c.create_text(x1 + self.N // 2, y1 + self.N // 2, text="+", fill="#9fc2e8",
                                      font=("Segoe UI", 16))
                        continue
                    im = self.pedir(e.decl)
                    c.create_rectangle(x1, y1, x1 + self.N, y1 + self.N, fill="#2b3a4b", outline="#4a5b6e")
                    if im:
                        c.create_image(x1 + self.N // 2, y1 + self.N // 2, image=im)
                    c.create_text(x + self.PASO // 2, y1 + self.N + px(8), fill="white", font=letra,
                                  text=cortar(self.nombre(e), self.PASO - px(4), letra))
                    if id(e) in marcados:
                        c.create_rectangle(x1, y1, x1 + self.N, y1 + self.N, outline=Parrilla.ELEGIDO, width=px(3))
                self.filas.append((y, y + alto, n))
                y += alto
            c.configure(scrollregion=(0, 0, ancho, y))
            for b in (self.b_quitar, self.b_mover):
                b.state(["!disabled" if self.elegidos else "disabled"])

        def nombre(self, e):
            """Return the display name of a character."""
            return titulo(g.localizar(e.decl, "chars/")[1], mostrar(e.decl))

        # -- changes

        def elegir(self, es):
            """Change the selection and redraw."""
            self.elegidos = es
            self.dibujar()

        def mover(self, n, es=None):
            """Move the given characters, or the selection, to an order."""
            es = list(es or self.elegidos)
            if es and intentar(lambda: g.poner_order(es, self.modo.get(), n)):
                self.elegidos = es
                pers.repasar()
                pers.seleccion()
                actualizar_pie()

        def mover_escrito(self):
            """Move the selection to the order typed at the bottom."""
            n = entero(self.a_order.get())
            if n is None or not 0 <= n <= 99:
                messagebox.showerror(tr("Mover a order:"), tr("Escribe un número de 0 a 99."))
            else:
                self.mover(n)

        def anadir(self, n):
            """Open a dialog to bring characters from other orders into this one."""
            otros = sorted((e for e in g.rivales() if self.order(e) != n), key=lambda e: self.nombre(e).casefold())

            def donde(k):
                """Return the readable name of an order."""
                return tr("No salen nunca (order 0)") if k == 0 else tr("Order {}", k)

            elegir_de_lista(donde(n), tr("Marca los personajes que quieras pasar a este grupo."),
                            [("n", tr("Nombre"), 260, True), ("a", tr("Archivo"), 300, True),
                             ("o", tr("Ahora está en"), 200, True)],
                            [((self.nombre(e), mostrar(e.decl), donde(self.order(e))), False, True) for e in otros],
                            tr("Añadir"), lambda ids: self.mover(n, [otros[i] for i in ids]) or True)

        # -- mouse

        def bajo(self, ev):
            """Return (character, order of the row, is it the + cell?) under the pointer."""
            x, y = ev.x_root - self.c.winfo_rootx(), ev.y_root - self.c.winfo_rooty()
            if not (0 <= x < self.c.winfo_width() and 0 <= y < self.c.winfo_height()):
                return None, None, False
            y = self.c.canvasy(y)
            for cx, cy, e, n in self.celdas:
                if cx <= x < cx + self.PASO and cy <= y < cy + self.ALTO:
                    return e, n, e is None
            return None, next((n for a, b, n in self.filas if a <= y < b), None), False

        def pasar(self, ev):
            """Describe what is under the pointer."""
            e, n, mas = self.bajo(ev)
            self.info.config(text=f"{self.nombre(e)} [{mostrar(e.decl)}]" if e else
                             tr("Añadir personajes a este grupo") if mas else self.AYUDA)

        def coger(self, ev):
            """Handle a click: open the + dialog, select, or get ready to drag."""
            e, n, mas = self.bajo(ev)
            self.arrastre = None
            if mas:
                root.after_idle(lambda: self.anadir(n))  # the dialog opens before the button is released
            elif e is None:
                self.elegir([])
            elif ev.state & 0x4:
                self.elegir([x for x in self.elegidos if x is not e] if any(x is e for x in self.elegidos)
                            else [*self.elegidos, e])
            else:
                varios = any(x is e for x in self.elegidos)
                self.arrastre = (e, n, ev.x_root, ev.y_root, varios)
                if not varios:
                    self.elegir([e])

        def arrastrar(self, ev):
            """Move the dragged image, scroll near the edges and mark the target row."""
            if not self.arrastre:
                return
            e, _, x0, y0, _ = self.arrastre
            if not self.fantasma.winfo_manager():
                if abs(ev.x_root - x0) + abs(ev.y_root - y0) < px(7):
                    return
                im, k = self.pedir(e.decl), len(self.elegidos)
                self.fantasma.config(image=im or "", compound="left",
                                     text=f" ×{k}" if k > 1 else "" if im else self.nombre(e))
            self.fantasma.place(x=ev.x_root - root.winfo_rootx() + px(12), y=ev.y_root - root.winfo_rooty() + px(12))
            self.fantasma.lift()
            y = ev.y_root - self.c.winfo_rooty()
            if y < px(18) or y > self.c.winfo_height() - px(18):
                self.c.yview_scroll(-1 if y < px(18) else 1, "units")
            n = self.encima = self.bajo(ev)[1]
            self.c.delete("destino")
            for a, b, k in self.filas:
                if k == n:
                    self.c.create_rectangle(px(2), a + 1, self.c.winfo_width() - px(3), b - px(5), outline="#39d98a",
                                            width=px(3), tags="destino")
            self.info.config(text=self.AYUDA if n is None else tr("Soltar: no saldrá nunca de rival") if n == 0
                             else tr("Soltar para pasarlo a order {}", n))

        def soltar(self, ev):
            """Move the dragged characters to the row under the pointer."""
            arrastre, encima = self.arrastre, self.encima
            movido = bool(self.fantasma.winfo_manager())
            self.arrastre = self.encima = None
            self.fantasma.place_forget()
            self.c.delete("destino")
            self.info.config(text=self.AYUDA)
            if movido and encima is not None:
                self.mover(encima)
            elif arrastre and not movido and arrastre[4]:
                self.elegir([arrastre[0]])  # plain click on one of several

    ft = ttk.Frame(fichas, padding=px(12))
    fichas.add(ft, text=tr("Opciones"))
    fo = ttk.Frame(ft)
    fo.pack(fill="x")
    ttk.Label(ft, text=tr("Quién está en cada order"), font=("Segoe UI", 10, "bold")).pack(
        anchor="w", pady=(px(14), px(4)))
    grupos = Grupos(ft)
    grupos.marco.pack(fill="both", expand=True)
    malas, resumen, conteo = set(), {}, {}

    def pintar_opciones():
        """Rebuild the table with the number of matches per order and mode."""
        for w in fo.winfo_children():
            w.destroy()
        fo.vars = []  # Tk does not keep the variables alive by itself
        malas.clear()
        resumen.clear()
        conteo.clear()
        ttk.Label(fo, text=tr("Cuántos combates juegas contra personajes de cada order. "
                     "−1 es sin límite y 0 es ninguno.")).grid(row=0, column=0, columnspan=40, sticky="w")
        ttk.Label(fo,
                  text=tr("Abajo ves quién está en cada order y puedes cambiarlo. También desde la ficha Personajes."),
                  style="Nota.TLabel").grid(row=1, column=0, columnspan=40, sticky="w", pady=(0, px(4)))
        try:
            opciones = g.modelo.opciones()
        except ErrorGestor as e:
            ttk.Label(fo, text=str(e), style="Aviso.TLabel").grid(row=2, column=0, sticky="w")
            return
        columnas = max([10] + [len(o.valores) for o in opciones])
        ttk.Label(fo, text=tr("Order")).grid(row=2, column=0, sticky="w")
        for c in range(columnas):
            ttk.Label(fo, text=str(c + 1)).grid(row=2, column=c + 1)
        for f, (texto_fila, modo) in enumerate(((tr("Personajes que hay"), "default"),
                                                (tr("Personajes en Supervivencia"), "survival"))):
            ttk.Label(fo, text=texto_fila, style="Nota.TLabel").grid(row=3 + f, column=0, sticky="w")
            for c in range(columnas):
                conteo[modo, c + 1] = ttk.Label(fo, style="Nota.TLabel")
                conteo[modo, c + 1].grid(row=3 + f, column=c + 1)
        for f, o in enumerate(opciones):
            fila = 5 + 2 * f
            ttk.Label(fo, text=tr(NOMBRE_MODO.get(o.modo.lower(), o.modo))).grid(
                row=fila, column=0, sticky="w", padx=(0, px(16)), pady=(px(5), 0))
            for c in range(columnas):
                v = tk.StringVar(value=str(o.valores[c]) if c < len(o.valores) else "0")
                numerico(fo, v, -1, 99).grid(
                    row=fila, column=c + 1, padx=px(2), pady=(px(5), 0))

                def cambio(*_, v=v, o=o, c=c):
                    """Apply an edited number, or remember that it is not valid."""
                    n = entero(v.get())
                    if n is None or n < -1:
                        malas.add((id(o), c))
                    else:
                        malas.discard((id(o), c))
                        if c >= len(o.valores) and n:
                            o.valores += [0] * (c + 1 - len(o.valores))
                        if c < len(o.valores):
                            o.valores[c] = n
                    actualizar_pie()
                v.trace_add("write", cambio)
                fo.vars.append(v)
            resumen[o.modo] = (o, ttk.Label(fo, style="Nota.TLabel"))
            resumen[o.modo][1].grid(row=fila + 1, column=1, columnspan=40, sticky="w")

    def actualizar_resumen():
        """Refresh the board, the character counts and the match summaries."""
        grupos.dibujar()
        if not resumen:
            return
        tablas = g.tablas_order()
        for (modo, order), l in conteo.items():
            l.config(text=str(tablas.get(modo, {}).get(order, 0)))
        for o, l in resumen.values():
            total, avisos = combates(o, tablas)
            l.config(text=f"→ {total}" + (tr(".  En {}.", '; '.join(avisos)) if avisos else ""))

    # ---- Screenpacks tab: switch, install and delete screenpacks
    # The table comes from g.screenpacks(). Anything that changes files ends in refrescar(), like in the other tabs.

    def poner_datos(marco, filas, ancho):
        """Fill a frame with (label, text) pairs, one per row and with the label in bold."""
        for w in marco.winfo_children():
            w.destroy()
        for fila, (rotulo, valor) in enumerate(filas):
            ttk.Label(marco, text=rotulo + ":", font=("Segoe UI", 9, "bold")).grid(
                row=fila, column=0, sticky="nw", padx=(0, px(8)), pady=px(1))
            ttk.Label(marco, text=valor, wraplength=ancho, justify="left").grid(
                row=fila, column=1, sticky="w", pady=px(1))

    class Packs:
        """The list of installed screenpacks with a drawing of the selected one."""

        ANCHO, ALTO = px(440), px(330)

        def __init__(self, padre):
            """Build the table, the drawing and the buttons."""
            self.lista, self.dibujos, self.mirando = [], {}, False
            self.iconos = Iconos(self.leer_icono, self.dibujar)
            ttk.Label(padre, text=tr("El screenpack es el aspecto del juego: menús, pantalla de selección y barras de "
                                     "vida. Tus personajes, stages y opciones son los mismos con todos.")).pack(
                anchor="w", pady=(0, px(8)))
            pie_p = ttk.Frame(padre)
            pie_p.pack(side="bottom", fill="x", pady=(px(8), 0))
            self.b_usar = ttk.Button(pie_p, text=tr("Usar este…"), command=lambda: cambiar_pack(self.elegido()))
            self.b_usar.pack(side="left")
            ttk.Button(pie_p, text=tr("Instalar desde archivo…"), command=instalar_packs).pack(side="left", padx=px(6))
            self.b_borrar = ttk.Button(pie_p, text=tr("Borrar del disco…"), command=borrar_pack)
            self.b_borrar.pack(side="left")
            derecha = ttk.Frame(padre)
            derecha.pack(side="right", fill="y", padx=(px(10), 0))
            self.pantalla = tk.StringVar(value="selectbg")
            arriba = ttk.Frame(derecha)
            arriba.pack(anchor="w")
            for v, rotulo in (("selectbg", tr("Selección de personaje")), ("titlebg", tr("Portada"))):
                ttk.Radiobutton(arriba, text=rotulo, value=v, variable=self.pantalla, command=self.dibujar).pack(
                    side="left", padx=(0, px(10)))
            self.c = tk.Canvas(derecha, width=self.ANCHO, height=self.ALTO, highlightthickness=0, bg="#1b2430")
            self.c.pack(pady=px(4))
            self.detalle = ttk.Frame(derecha)
            self.detalle.pack(anchor="w")
            m, self.t = tabla(padre, [("n", tr("Screenpack"), 190, True), ("a", tr("Autor"), 100, True),
                                      ("p", tr("Pantalla"), 85, False), ("g", tr("Parrilla"), 75, False),
                                      ("l", tr("Límite"), 60, False), ("c", tr("Tus personajes"), 130, True)],
                                selectmode="browse")
            m.pack(side="left", fill="both", expand=True)
            self.t.tag_configure("activo", font=("Segoe UI", 9, "bold"))
            self.t.bind("<<TreeviewSelect>>", lambda e: self.ver())
            self.t.bind("<Double-1>", lambda e: self.t.identify_row(e.y) and cambiar_pack(self.elegido()))

        def elegido(self):
            """Return the selected screenpack, or None."""
            s = self.t.selection()
            return next((x for x in self.lista if s and x["ruta"] == s[0]), None)

        def pintar(self):
            """Fill the table again, keeping the selection."""
            antes, hay = self.elegido(), g.casillas()
            self.lista = g.screenpacks()
            self.t.delete(*self.t.get_children())
            for x in self.lista:
                sobran = hay - x["casillas"]
                caben = tr("no se puede usar") if x["graves"] else tr("caben todos") if sobran <= 0 \
                    else tr("no caben {} de {}", sobran, hay)
                self.t.insert("", "end", iid=x["ruta"], tags=("activo",) if x["activo"] else ("gris",) if x["graves"]
                              else (), values=(("● " if x["activo"] else "") + x["nombre"], x["autor"],
                                               "{} × {}".format(*x["pantalla"]), f"{x['filas']} × {x['columnas']}",
                                               x["limite"], caben))
            rutas = [x["ruta"] for x in self.lista]
            if rutas:
                self.t.selection_set(antes["ruta"] if antes and antes["ruta"] in rutas else rutas[0])
            self.ver()

        def ver(self):
            """Show the details of the selected screenpack and adapt the buttons."""
            x = self.elegido()
            self.b_usar.config(text=tr("Colocar personajes…") if x and x["activo"] else tr("Usar este…"))
            self.b_usar.state(["!disabled" if x and not x["graves"] else "disabled"])
            self.b_borrar.state(["!disabled" if x and not x["activo"] else "disabled"])
            filas = self.datos(x) if x else []
            poner_datos(self.detalle, filas, self.ANCHO - px(125))
            if x:  # the music is always the last row
                ttk.Button(self.detalle, text=tr("Poner o cambiar música…"), command=lambda: musica_del_pack(x)).grid(
                    row=len(filas), column=1, sticky="w", pady=px(2))
            self.dibujar()

        def datos(self, x):
            """Return what to tell about a screenpack as (label, text) pairs."""
            hay, tapadas = g.casillas(), x["limite"] - x["casillas"]
            res = [(tr("Estado"), tr("no se puede usar") if x["graves"] else tr("es el que estás usando")
                    if x["activo"] else tr("instalado")),
                   (tr("Carpeta"), x["ruta"].rpartition("/")[0]),
                   (tr("Límite"), tr("{} casillas. En cada una caben varios personajes si los juntas en un slot.",
                                     x["limite"]))]
            if tapadas:
                res.append((tr("A la vista"), tr("{} casillas. Las otras {} quedan fuera de la pantalla y no cuentan.",
                                                 x["casillas"], tapadas)))
            if x["saltar"]:
                saltan = tr("Tus personajes las saltan.") if not x["pendientes"] else \
                    tr("Ahora tus personajes las ocupan: pulsa Colocar personajes… para arreglarlo.") if x["activo"] \
                    else tr("Al usarlo, tus personajes las saltarán.")
                res.append((tr("Huecos"),
                            tr("{} casillas vacías a propósito, para los retratos.", len(x["saltar"])) + " " + saltan))
            sobran = hay - x["casillas"]
            res.append((tr("Tus personajes"), tr("ocupan {} casillas: no caben {}.", hay, sobran) if sobran > 0
                        else tr("ocupan {} casillas y quedan {} libres.", hay, -sobran)))
            if _dos(g._leer(g.raiz / x["ruta"]).get("select info", {}).get("cell.size"), 27, 27)[0] < 2:
                res.append((tr("Tipo"), tr("una lista en vez de una parrilla: cada fila es un grupo y se pasa de un "
                                           "personaje a otro con izquierda y derecha.")))
            if x["graves"]:
                res.append((tr("Imprescindible"), tr("falta {}", ", ".join(x["graves"]))))
            if x["otros"]:
                res.append((tr("Faltan"), ", ".join(x["otros"][:6]) + ("…" if len(x["otros"]) > 6 else "") + " "
                            + tr("(textos; funciona sin ellos)")))
            musica = g.musica_pack(x["ruta"])
            con, mal = [m for m in musica if m["valor"] and not m["fallo"]], [m for m in musica if m["fallo"]]
            texto_m = tr("{} de {} pantallas tienen canción.", len(con), len(musica))
            if mal:
                texto_m += " " + tr("No suena en: {}.", ", ".join(tr(PANTALLAS_MUSICA[m["clave"]]) for m in mal))
            res.append((tr("Música"), texto_m))
            return res

        def leer_icono(self, k):
            """Read the portrait of a character at the size of the cells in the drawing."""
            decl, lado = k
            return foto(g.imagen(decl, "chars/", (g.motif["retrato"], (9000, 0))), lado, lado)

        def fondo(self, x, pantalla):
            """Return the drawing of a screen, or None while it is being made in a thread."""
            k = (x["ruta"], pantalla)
            if k in self.dibujos or self.mirando:
                return self.dibujos.get(k)
            self.mirando, res = True, []

            def hilo():
                """Draw the screen; it can take a few seconds."""
                try:
                    ancho, alto = x["pantalla"]
                    res.append(g.dibujo_pack(*k, round(min(self.ANCHO, self.ALTO * ancho / alto))))
                finally:
                    res.append(None)
            threading.Thread(target=hilo, daemon=True).start()

            def mirar():
                """Show the drawing once it is ready."""
                if not res:
                    root.after(60, mirar)
                    return
                self.mirando, im = False, res[0]
                self.dibujos[k] = foto(_png(im[0], im[1], 2, im[2]), self.ANCHO, self.ALTO) if im else ""
                self.dibujar()
            root.after(60, mirar)
            return None

        def dibujar(self):
            """Draw the selected screenpack: its background and, on the select screen, the grid and who is in it."""
            x, c = self.elegido(), self.c
            c.delete("all")
            if not x or fichas.select() != str(fs):
                return
            im, pantalla = self.fondo(x, self.pantalla.get()), self.pantalla.get()
            ancho, alto = x["pantalla"]
            f = min(self.ANCHO / ancho, self.ALTO / alto)
            x0, y0 = (self.ANCHO - ancho * f) / 2, (self.ALTO - alto * f) / 2
            if im:
                c.create_image(self.ANCHO // 2, self.ALTO // 2, image=im)
            else:
                c.create_text(self.ANCHO // 2, px(14), fill="#8a98a8",
                              text=tr("Dibujando…") if im is None else tr("No se puede dibujar este fondo."))
            if pantalla != "selectbg":
                return
            si = g._leer(g.raiz / x["ruta"]).get("select info", {})
            (px0, py0), (cw, ch) = _dos(si.get("pos"), 90, 170), _dos(si.get("cell.size"), 27, 27)
            sx = _dos(si.get("cell.spacing"), 2)[0]
            sy = (_numeros(si.get("cell.spacing")) or [2])[-1]
            nodos = [n for n in g.modelo.visibles("characters") if ocupa(n)]
            lado, i = int(cw * f), 0
            for fila in range(min(x["filas"], 60)):
                for col in range(min(x["columnas"], 120)):
                    if (col, fila) in x["saltar"]:
                        continue
                    a, b = x0 + (px0 + col * (cw + sx)) * f, y0 + (py0 + fila * (ch + sy)) * f
                    lleno = i < len(nodos)
                    e = nodos[i] if lleno else None
                    e = next((h for h in e.entradas() if h.activa), None) if isinstance(e, Slot) else e
                    cara = self.iconos.pedir((e.decl, lado)) if e and lado >= 10 and not e.especial else None
                    c.create_rectangle(a, b, a + cw * f, b + ch * f, outline="#ffffff" if lleno else "#7c8896",
                                       fill="#1a73e8" if lleno else "")
                    if cara:
                        c.create_image(a + cw * f / 2, b + ch * f / 2, image=cara)
                    i += 1

        def olvidar(self):
            """Forget the drawings, so they are made again."""
            self.iconos.olvidar()
            if not self.mirando:
                self.dibujos.clear()

    def cambiar_pack(x):
        """Ask how to place the characters and switch to a screenpack."""
        if not x or x["graves"]:
            return
        if g.modelo.sucio():
            messagebox.showinfo(tr("Screenpack"), tr("Hay cambios sin guardar. Guárdalos o descártalos antes."))
            return
        opciones, hay = g.opciones_pack(x["ruta"]), g.casillas()
        no_caben = opciones["igual"]
        textos = {
            "recordar": (tr("Como los tenías con este screenpack"),
                         tr("Recupera el orden y los slots de la última vez. Los personajes nuevos van al final.")),
            "sueltos": (tr("Como estaban antes de agruparlos"),
                        tr("Deshace los slots que se hicieron para que cupieran en otro screenpack.")),
            "slots": (tr("Juntarlos en slots para que quepan todos"),
                      tr("Cada casilla guarda varios personajes y en el juego se pasa de uno a otro. Primero se juntan "
                         "los de la misma carpeta. El aspecto del screenpack no cambia.")),
            "parrilla": (tr("Hacer más casillas, más pequeñas: {} × {}", *opciones.get("parrilla", (0, 0))[:2]),
                         tr("La parrilla ocupa lo mismo y cada personaje tiene su casilla. Cambia el system.def del "
                            "screenpack; luego puedes volver a la original.")),
            "original": (tr("Volver a la parrilla original: {} × {}", *opciones.get("original", (0, 0))[:2]),
                         tr("Quita del system.def las casillas pequeñas que puso el gestor.")),
            "igual": (tr("Dejarlos como están"),
                      tr("{} personajes se quedan sin casilla a la vista. De rivales sí salen.",
                         no_caben) if no_caben else tr("Mismo orden y mismos slots que ahora."))}
        if x["pendientes"]:
            textos["igual"] = (textos["igual"][0], textos["igual"][1] + " " + tr(
                "Se saltan los huecos que el screenpack deja para los retratos."))
        orden = ["recordar", "sueltos", *(["slots", "parrilla"] if no_caben else []), "igual", "original"]
        orden = [k for k in orden if k in opciones]
        if x["activo"] and orden == ["igual"] and not x["pendientes"]:
            messagebox.showinfo(tr("Screenpack"), tr("Con este screenpack caben todos. Para cambiarlos de sitio usa la "
                                                     "ficha Personajes."))
            return
        d = tk.Toplevel(root)
        d.title(tr("Colocar personajes") if x["activo"] else tr("Cambiar de screenpack"))
        d.transient(root)
        d.resizable(False, False)
        d.geometry(f"+{root.winfo_rootx() + px(220)}+{root.winfo_rooty() + px(120)}")
        m = ttk.Frame(d, padding=px(14))
        m.pack()
        ttk.Label(m, text=x["nombre"], font=("Segoe UI", 12, "bold")).pack(anchor="w")
        ttk.Label(m, text=tr("Tiene {} casillas y tus personajes ocupan {}.", x["casillas"], hay)).pack(
            anchor="w", pady=(0, px(8)))
        como = tk.StringVar(value=orden[0])
        for k in orden:
            ttk.Radiobutton(m, text=textos[k][0], value=k, variable=como).pack(anchor="w", pady=(px(6), 0))
            ttk.Label(m, text=textos[k][1], style="Nota.TLabel", wraplength=px(520), justify="left").pack(
                anchor="w", padx=(px(22), 0))
        ttk.Label(m, text=tr("Cierra el juego antes de cambiar. Se guarda copia de todo y se puede deshacer."),
                  wraplength=px(540)).pack(anchor="w", pady=(px(12), px(8)))

        def aceptar():
            """Make the change and close the dialog if it works."""
            if intentar(lambda: g.usar_pack(x["ruta"], como.get())):
                d.destroy()
                refrescar(tr("Listo: {}. Abre el juego para verlo.", x["nombre"]))
            else:
                d.grab_set()
        pie_d = ttk.Frame(m)
        pie_d.pack(fill="x")
        ttk.Button(pie_d, text=tr("Aceptar"), command=aceptar).pack(side="right")
        ttk.Button(pie_d, text=tr("Cancelar"), command=d.destroy).pack(side="right", padx=px(6))
        d.bind("<Escape>", lambda e: d.destroy())
        d.grab_set()
        root.wait_window(d)

    def musica_del_pack(x):
        """Show the music of each screen of a screenpack, to listen to it, set it, change it or remove it."""
        d = tk.Toplevel(root)
        d.title(tr("Música de {}", x["nombre"]))
        d.transient(root)
        d.geometry(f"{px(820)}x{px(400)}+{root.winfo_rootx() + px(160)}+{root.winfo_rooty() + px(100)}")
        ttk.Label(d, text=tr("Elige una pantalla y ponle una canción de tu carpeta sound. Se guarda al momento y se "
                             "puede deshacer."), padding=px(8)).pack(anchor="w")
        abajo = ttk.Frame(d, padding=px(8))
        abajo.pack(side="bottom", fill="x")
        m, t = tabla(d, [("p", tr("Pantalla"), 190, False), ("c", tr("Canción"), 380, True),
                         ("e", tr("Estado"), 170, True)], selectmode="browse")
        m.pack(fill="both", expand=True, padx=px(8))
        filas, cambios = {}, []

        def elegida():
            """Return the selected screen, or None."""
            s = t.selection()
            return filas.get(s[0]) if s else None

        def pintar():
            """Read the music again, keeping the selection; the first time, go to the first one that fails."""
            s = t.selection()
            filas.clear()
            filas.update((f["clave"], f) for f in g.musica_pack(x["ruta"]))
            t.delete(*t.get_children())
            for k, f in filas.items():
                t.insert("", "end", iid=k, tags=("mal",) if f["fallo"] else () if f["valor"] else ("gris",),
                         values=(tr(PANTALLAS_MUSICA[k]), f["valor"] or tr("ninguna"),
                                 f["fallo"] or (tr("suena") if f["valor"] else "")))
            t.selection_set(s[0] if s else next((k for k, f in filas.items() if f["fallo"]), "title.bgm"))
            botones()

        def botones(_=None):
            """Update the buttons for the selected screen and what is playing."""
            f = elegida()
            b_oir.config(text=tr("■ Parar") if f and f["archivo"] and sonido.es(f["archivo"]) else tr("▶ Escuchar"))
            b_oir.state(["!disabled" if f and f["archivo"] else "disabled"])
            b_nada.state(["!disabled" if f and f["valor"] else "disabled"])

        def poner(cancion):
            """Save a song, or '' for none, in the selected screen."""
            if cancion is not None and intentar(lambda: g.poner_musica_pack(x["ruta"], elegida()["clave"], cancion)):
                cambios.append(cancion)
            pintar()

        def elegir():
            """Pick a song for the selected screen."""
            f = elegida()
            if f:
                nueva = elegir_cancion(tr(PANTALLAS_MUSICA[f["clave"]]), f["archivo"], bool(f["valor"]))
                d.grab_set()
                poner(nueva)
        b_oir = ttk.Button(abajo, command=lambda: sonido.tocar(elegida()["archivo"]))
        b_oir.pack(side="left")
        ttk.Button(abajo, text=tr("Cerrar"), command=d.destroy).pack(side="right")
        b_nada = ttk.Button(abajo, text=tr("Dejar sin música"), command=lambda: poner(""))
        b_nada.pack(side="right", padx=px(6))
        ttk.Button(abajo, text=tr("Elegir canción…"), command=elegir).pack(side="right")
        t.bind("<<TreeviewSelect>>", botones)
        t.bind("<Double-1>", lambda e: t.identify_row(e.y) and elegir())
        t.bind("<Return>", lambda e: elegir())
        d.bind("<Escape>", lambda e: d.destroy())
        sonido.avisar.append(botones)
        pintar()
        d.grab_set()
        t.focus_set()
        root.wait_window(d)
        sonido.avisar.remove(botones)
        if cambios:
            refrescar(tr("Música guardada. Reinicia el juego para oírla."))

    def instalar_packs():
        """Install screenpacks from .zip, .7z or .rar files."""
        rotulo = tr("Instalar screenpack")
        rutas = filedialog.askopenfilenames(parent=root, title=tr("Elige los archivos comprimidos"),
                                            filetypes=[(tr("Comprimidos"), "*.zip *.7z *.rar")])
        if not rutas:
            return

        def abrir(parcial, tmp):
            """Extract and look for screenpacks; return the message instead if an archive is damaged."""
            try:
                return g.analizar_screenpacks(extraer([Path(r) for r in rutas], Path(tmp),
                                                      lambda p: p.suffix.lower() == ".def", parcial, claves,
                                                      pedir_clave))
            except ErrorDanado as e:
                return str(e)
        hechos = []
        with tempfile.TemporaryDirectory(prefix="gestor_", ignore_cleanup_errors=True) as tmp:
            bien, items = esperando(tr("Abriendo los archivos…"), lambda: abrir(False, f"{tmp}/1"))
            if bien and isinstance(items, str):
                if not messagebox.askyesno(rotulo, items + "\n\n" + tr(
                        "¿Quieres ver lo que se puede aprovechar? Puede que le falten archivos."),
                        icon="warning", default="no"):
                    return
                bien, items = esperando(tr("Abriendo los archivos…"), lambda: abrir(True, f"{tmp}/2"))
            if not bien:
                return
            if not items or isinstance(items, str):
                messagebox.showinfo(rotulo, items or tr("No hay ningún screenpack dentro (un system.def con su .sff)."))
                return

            def aceptar(elegidos):
                """Copy the chosen screenpacks and return whether it worked."""
                suyos = [items[i] for i in elegidos]
                copiar = {l: a for x in suyos for l, a in x["copiar"].items()}
                bien, _ = esperando(tr("Instalando…"), lambda: g.instalar(
                    copiar, tr("Instalar {}", ", ".join(x["nombre"] for x in suyos))))
                hechos.extend(suyos if bien else [])
                return bien
            elegir_de_lista(rotulo, tr("Cada uno se copia a su propia carpeta dentro de data. "
                                       "Nunca se pisa nada de lo que ya tienes."),
                            [("n", tr("Nombre"), 180, True), ("a", tr("Autor"), 100, True),
                             ("g", tr("Parrilla"), 75, False), ("l", tr("Límite"), 60, False),
                             ("t", tr("Ocupa"), 75, False),
                             ("d", tr("Se copiará a"), 180, True), ("o", tr("Nota"), 360, True)],
                            [((x["nombre"], x["autor"], x["parrilla"], x["limite"], tamano(x["bytes"]), x["destino"],
                               x["nota"]),
                              x["posible"] and len(items) == 1, x["posible"]) for x in items],
                            tr("Instalar"), aceptar)
        if hechos:
            refrescar(tr("Instalado. Para verlo en el juego, elígelo y pulsa «Usar este»."))
            packs.t.selection_set(hechos[0]["ruta"])

    def borrar_pack():
        """Delete the selected screenpack after asking twice."""
        x, rotulo = packs.elegido(), tr("Borrar del disco")
        y = next((b for b in g.borrables_packs() if x and b["clave"] == x["ruta"]), None)
        if not y or not y["posible"]:
            messagebox.showinfo(rotulo, tr("No se puede borrar: {}.", y["nota"] if y else tr("es parte del juego")))
            return
        if confirmar_borrado(rotulo, [y], [f"  •  {y['nombre']}   ({y['rutas'][0]})"]) \
                and intentar(lambda: g.borrar_packs([y["clave"]])):
            refrescar(tr("Borrado: {}. Con «Deshacer último cambio» lo recuperas.", y["nombre"]))

    fs = ttk.Frame(fichas, padding=px(12))
    fichas.add(fs, text=tr("Screenpacks"))
    packs = Packs(fs)

    # ---- Plugins tab: install and uninstall the modules of external/mods

    class Plugins:
        """The installed plugins, what each one brings and its author's instructions."""

        ANCHO = px(440)

        def __init__(self, padre):
            """Build the table, the details and the buttons."""
            self.hay = []
            ttk.Label(padre, wraplength=px(1120), justify="left", text=tr(
                "Los plugins (o módulos) añaden cosas al juego: efectos, estadísticas, modos… El juego los carga solo "
                "al abrirse. Son programas, así que instala solo los que vengan de un sitio del que te fíes.")).pack(
                anchor="w", pady=(0, px(8)))
            pie_p = ttk.Frame(padre)
            pie_p.pack(side="bottom", fill="x", pady=(px(8), 0))
            self.b_quitar = ttk.Button(pie_p, text=tr("Desinstalar…"), command=self.desinstalar)
            self.b_quitar.pack(side="left")
            ttk.Button(pie_p, text=tr("Instalar desde archivo…"), command=self.instalar).pack(side="right")
            derecha = ttk.Frame(padre, width=self.ANCHO)
            derecha.pack(side="right", fill="y", padx=(px(10), 0))
            derecha.pack_propagate(False)
            self.detalle = ttk.Frame(derecha)
            self.detalle.pack(anchor="w", fill="x")
            self.l_notas = ttk.Label(derecha, text=tr("Instrucciones del autor") + ":", font=("Segoe UI", 9, "bold"))
            self.notas = tk.Text(derecha, wrap="word", font=("Segoe UI", 9), relief="flat", bg=root.cget("bg"),
                                 state="disabled", cursor="arrow")
            m, self.t = tabla(padre, [("n", tr("Nombre"), 240, True), ("e", tr("Estado"), 240, True),
                                      ("o", tr("Ocupa"), 80, False)])
            m.pack(side="left", fill="both", expand=True)
            self.t.bind("<<TreeviewSelect>>", lambda e: self.ver())
            self.t.bind("<Delete>", lambda e: self.desinstalar())

        def elegidos(self):
            """Return the selected plugins."""
            return [x for x in self.hay if x["ruta"] in self.t.selection()]

        def pintar(self):
            """Read external/mods again and fill the table, keeping the selection."""
            antes, self.hay = self.t.selection(), g.plugins()
            self.t.delete(*self.t.get_children())
            for x in self.hay:
                self.t.insert("", "end", iid=x["ruta"], tags=() if x["carga"] else ("gris",), values=(
                    x["nombre"], self.estado(x)[0], tamano(x["bytes"])))
            quedan = [r for r in antes if self.t.exists(r)]
            if self.hay:
                self.t.selection_set(quedan or self.hay[0]["ruta"])
            self.ver()

        @staticmethod
        def estado(x):
            """Return whether the game loads a plugin, in a few words and explained."""
            if x["carga"]:
                return tr("se carga con el juego"), tr("el juego lo carga solo al abrirse.")
            if x["lua"]:
                return tr("apagado"), tr("apagado: el juego no carga los archivos que empiezan por un guion ({}).",
                                         x["lua"][0].name)
            return tr("no se carga"), tr("no trae ningún .lua, así que el juego no lo carga.")

        def ver(self):
            """Show what the selected plugin is, or how many are selected."""
            xs = self.elegidos()
            self.b_quitar.state(["!disabled" if xs else "disabled"])
            self.l_notas.pack_forget()
            self.notas.pack_forget()
            if len(xs) != 1:
                poner_datos(self.detalle, [(tr("Elegidos"), str(len(xs)))] if xs else [
                    (tr("Plugins"), tr("no tienes ninguno instalado."))], self.ANCHO - px(125))
                return
            x = xs[0]
            filas = [(tr("Nombre"), x["nombre"]), (tr("Estado"), self.estado(x)[1]), (tr("Carpeta"), x["ruta"]),
                     (tr("Archivos"), ", ".join(a.name for a in x["archivos"][:6]) + (
                         "…" if len(x["archivos"]) > 6 else ""))]
            if x["sueltos"]:
                filas.append((tr("Ojo"), tr("su código no usa {}. Mira si las instrucciones piden apuntarlo en "
                                            "save/config.ini.", ", ".join(x["sueltos"]))))
            elif x["carga"]:
                filas.append(("config.ini", tr("no hay que tocarlo: lo que necesita lo añade su propio código.")))
            if x["ajustes"]:
                filas.append((tr("Ajustes"), tr("los guarda en {}.", ", ".join(x["ajustes"]))))
            if x["peligros"]:
                filas.append((tr("Ojo"), tr("usa {}: puede tocar otras cosas de tu ordenador.",
                                            ", ".join(x["peligros"]))))
            poner_datos(self.detalle, filas, self.ANCHO - px(125))
            if x["leeme"]:
                self.notas.config(state="normal")
                self.notas.delete("1.0", "end")
                self.notas.insert("1.0", texto(x["leeme"].read_bytes()).strip())
                self.notas.config(state="disabled")
                self.l_notas.pack(anchor="w", pady=(px(10), px(4)))
                self.notas.pack(fill="both", expand=True)

        def instalar(self):
            """Install plugins from .zip, .7z or .rar files."""
            rotulo = tr("Instalar plugin")
            rutas = filedialog.askopenfilenames(parent=root, title=tr("Elige los archivos comprimidos"),
                                                filetypes=[(tr("Comprimidos"), "*.zip *.7z *.rar")])
            if not rutas:
                return
            hechos = []
            with tempfile.TemporaryDirectory(prefix="gestor_", ignore_cleanup_errors=True) as tmp:
                bien, items = esperando(tr("Abriendo los archivos…"), lambda: g.analizar_plugins(extraer(
                    [Path(x) for x in rutas], Path(tmp), lambda p: p.suffix.lower() == ".lua", claves=claves,
                    pedir=pedir_clave)))
                if not bien:
                    return
                if not items:
                    messagebox.showinfo(rotulo, tr("No hay ningún plugin dentro (un .lua para external/mods)."))
                    return

                def aceptar(elegidos):
                    """Copy the chosen plugins and return whether it worked."""
                    suyos = [items[i] for i in elegidos]
                    bien, _ = esperando(tr("Instalando…"), lambda: g.instalar_plugins(suyos))
                    hechos.extend(suyos if bien else [])
                    return bien
                elegir_de_lista(rotulo, tr("Cada uno se copia a external/mods. "
                                           "Nunca se pisa nada de lo que ya tienes."),
                                [("n", tr("Nombre"), 200, True), ("a", tr("Archivos"), 75, False),
                                 ("t", tr("Ocupa"), 75, False), ("d", tr("Se copiará a"), 260, True),
                                 ("o", tr("Nota"), 340, True)],
                                [((x["nombre"], len(x["copiar"]), tamano(x["bytes"]), x["ruta"], x["nota"]),
                                  x["marcar"], x["posible"]) for x in items], tr("Instalar"), aceptar)
            if hechos:
                refrescar(tr("Instalado. Abre el juego para verlo."))
                self.t.selection_set([x["ruta"] for x in hechos])

        def desinstalar(self):
            """Uninstall the selected plugins after asking twice."""
            xs, rotulo = self.elegidos(), tr("Desinstalar")
            if not xs:
                return
            nombres = ", ".join(x["nombre"] for x in xs)
            if messagebox.askyesno(rotulo, tr("¿Desinstalar {}?\n\nSe quita su carpeta, lo que haya guardado en save y "
                                              "lo que el juego haya apuntado de él en config.ini.", nombres),
                                   icon="warning", default="no") and messagebox.askyesno(rotulo, tr(
                                       "Última comprobación: {} dejará de funcionar en el juego.\n\n¿Seguro?", nombres),
                                       icon="warning", default="no") \
                    and intentar(lambda: g.desinstalar_plugins([x["ruta"] for x in xs])):
                refrescar(tr("Desinstalado: {}. Con «Deshacer último cambio» lo recuperas.", nombres))

    fg = ttk.Frame(fichas, padding=px(12))
    fichas.add(fg, text=tr("Plugins"))
    plugins_v = Plugins(fg)

    # ---- "Backups" tab: how many are kept, and going back to any of them

    def leer_limites():
        """Return (how many changes to keep, MB they can take up); 0 means no limit."""
        a = leer_ajustes(g.raiz)
        return tuple(max(0, entero(str(a.get(k, d))) or 0) for k, d in (("total_copias", TOTAL_COPIAS),
                                                                       ("limite_copias", 0)))

    def estrenar_total():
        """Ask, only once, before the default total deletes anything; the answer becomes the user's choice."""
        sobran = sum(not x["rehacible"] for x in g.copias()) - TOTAL_COPIAS
        if sobran > 0 and "total_copias" not in leer_ajustes(g.raiz):
            si = messagebox.askyesno(tr("Copias de seguridad"), tr(
                "El gestor guarda los últimos {} cambios, y ahora hay {} más. ¿Borrar las copias más antiguas?\n\nEsos "
                "cambios ya no se podrán deshacer, y lo que borraste del juego en ellos no se podrá recuperar.\n\nSi "
                "dices que no, se guardan todos. Puedes cambiarlo en la pestaña Copias de seguridad.",
                TOTAL_COPIAS, sobran), icon="warning", default="no")
            if intentar(lambda: guardar_ajuste("total_copias", TOTAL_COPIAS if si else 0)):
                podar()
                actualizar_pie()
        preguntando.clear()

    preguntando = []  # the question of estrenar_total that is waiting or on screen, so that there is never another

    def podar():
        """Apply the limits for backups, or ask first if the user hasn't chosen and something would be deleted."""
        cuantas, limite = leer_limites()
        if "total_copias" not in leer_ajustes(g.raiz) and \
                sum(not x["rehacible"] for x in g.copias()) > TOTAL_COPIAS:
            if not preguntando:
                preguntando.append(root.after(200, estrenar_total))
            cuantas = 0
        try:
            return g.podar_copias(limite * 1024 ** 2, cuantas) if cuantas or limite else 0
        except (ErrorGestor, OSError):  # a file in use; it will be tried again next time
            return 0

    class Copias:
        """The list of backups, as a line of time with the present in it, and how many of them to keep."""

        AHORA = "ahora"  # id of the row that marks the present
        TOTALES = {0: tr("Todos"), **{n: tr("Los últimos {}", n) for n in (10, 20, 50, 100, 200, 500)}}
        LIMITES = {0: tr("Sin límite"), 100: "100 MB", 250: "250 MB", 500: "500 MB", 1000: "1 GB", 2000: "2 GB"}

        def __init__(self, padre):
            """Build the settings, the table and the buttons."""
            self.hay = []
            ttk.Label(padre, wraplength=px(1120), justify="left", text=tr(
                "Cada vez que guardas, instalas, importas o borras algo, el gestor guarda aquí lo que había antes. "
                "Elige un cambio para dejar el juego como estaba justo antes de hacerlo.")).pack(anchor="w")
            f = ttk.LabelFrame(padre, text=tr("Cuántas copias guardar"), padding=px(8))
            f.pack(fill="x", pady=px(8))
            self.combos = {}
            for k, rotulo, opciones in (("total_copias", tr("Cambios:"), self.TOTALES),
                                        ("limite_copias", tr("Espacio máximo:"), self.LIMITES)):
                ttk.Label(f, text=rotulo).pack(side="left", padx=(0, px(4)))
                c = self.combos[k] = sin_rueda(ttk.Combobox(f, values=list(opciones.values()), state="readonly",
                                                            width=14))
                c.pack(side="left", padx=(0, px(18)))
                c.bind("<<ComboboxSelected>>", lambda e, k=k, o=opciones: self.poner_ajuste(k, o))
            self.resumen = ttk.Label(f, font=("Segoe UI", 9, "bold"))
            self.resumen.pack(side="left")
            ttk.Label(f, style="Nota.TLabel", text=tr("Al pasarse, se borran solas las más antiguas.")).pack(
                side="right")
            pie_c = ttk.Frame(padre)
            pie_c.pack(side="bottom", fill="x", pady=(px(8), 0))
            self.b_volver = ttk.Button(pie_c, command=self.restaurar)
            self.b_volver.pack(side="left")
            self.b_hechas = ttk.Button(pie_c, command=lambda: self.borrar([x for x in self.hay if x["deshecha"]]))
            self.b_hechas.pack(side="right")
            self.b_viejas = ttk.Button(pie_c, command=lambda: self.borrar(self.viejas()))
            self.b_viejas.pack(side="right", padx=px(6))
            m, self.t = tabla(padre, [("f", tr("Fecha"), 130, False), ("c", tr("Cambio"), 700, True),
                                      ("t", tr("Ocupa"), 80, False), ("e", tr("Estado"), 130, False)],
                              selectmode="browse")
            m.pack(fill="both", expand=True)
            self.t.tag_configure("ahora", font=("Segoe UI", 9, "bold"), background="#dcebff")
            self.t.bind("<<TreeviewSelect>>", self.botones)
            self.t.bind("<Double-1>", lambda e: self.t.identify_row(e.y) and self.elegida() and self.restaurar())

        def elegida(self):
            """Return the selected backup, or None."""
            s = self.t.selection()
            return next((x for x in self.hay if s and x["carpeta"] == s[0]), None)

        def viejas(self):
            """Return the selected backup and all the older ones, or nothing if it can be done again."""
            x = self.elegida()
            return self.hay[self.hay.index(x):] if x and not x["rehacible"] else []

        def pintar(self):
            """Read the backups again, keeping the selection."""
            antes, self.hay = self.t.selection(), g.copias()
            self.t.delete(*self.t.get_children())
            puesto = sum(x["rehacible"] for x in self.hay)
            for i, x in enumerate([*self.hay, None]):
                if i == puesto:
                    self.t.insert("", "end", iid=self.AHORA, tags=("ahora",), values=(
                        "", tr("● Así está el juego ahora"), "", ""))
                if x:
                    self.t.insert("", "end", iid=x["carpeta"], tags=("gris",) if x["deshecha"] else (), values=(
                        x["fecha"], x["cambio"], tamano(x["bytes"]), tr("se puede rehacer") if x["rehacible"] else
                        tr("deshecho") if x["deshecha"] else tr("se puede deshacer")))
            if antes and self.t.exists(antes[0]):
                self.t.selection_set(antes[0])
            self.resumen.config(text=tr("Ahora hay {} y ocupan {}.", len(self.hay),
                                        tamano(sum(x["bytes"] for x in self.hay))))
            for (k, c), opciones, v in zip(self.combos.items(), (self.TOTALES, self.LIMITES), leer_limites()):
                c.current(list(opciones).index(v) if v in opciones else 0)
            self.botones()

        def botones(self, _=None):
            """Say on each button what it would do with the selected backup."""
            x, a, b = self.elegida(), self.viejas(), [x for x in self.hay if x["deshecha"]]
            pasos, adelante = g.pasos(x["carpeta"]) if x else ([], False)
            self.b_volver.config(text=tr("Rehacer hasta este cambio ({})…", len(pasos)) if adelante else
                                 tr("Volver a antes de este cambio ({})…", len(pasos)) if pasos else
                                 tr("Volver a antes de este cambio…"))
            self.b_volver.state(["!disabled" if pasos else "disabled"])
            self.b_viejas.config(text=tr("Borrar esta y las anteriores ({}, {})", len(a),
                                         tamano(sum(y["bytes"] for y in a))) if a else
                                 tr("Borrar esta y las anteriores"))
            self.b_viejas.state(["!disabled" if a else "disabled"])
            self.b_hechas.config(text=tr("Borrar las ya deshechas ({})", len(b)))
            self.b_hechas.state(["!disabled" if b else "disabled"])

        def restaurar(self):
            """Go back to before the selected change, or forward to it, after saying what that means."""
            x = self.elegida()
            pasos, adelante = g.pasos(x["carpeta"]) if x else ([], False)
            if not pasos:
                return
            if g.modelo.sucio():
                messagebox.showinfo(tr("Copias de seguridad"),
                                    tr("Hay cambios sin guardar. Guárdalos o descártalos antes."))
                return
            lista = "\n".join("· " + cortar(y["cambio"], px(420), letra) for y in pasos[:8])
            if len(pasos) > 8:
                lista += "\n" + tr("… y {} más", len(pasos) - 8)
            pregunta = tr("¿Volver a hacer estos cambios ({})?\n\n{}", len(pasos), lista) if adelante else tr(
                "¿Dejar el juego como estaba antes del {}?\n\nSe deshacen estos cambios ({}):\n{}\n\nNo se pierden: "
                "puedes rehacerlos desde aquí mientras no hagas otro cambio nuevo.", x["fecha"], len(pasos), lista)
            if not messagebox.askyesno(tr("Copias de seguridad"), pregunta):
                return
            sonido.parar()  # Windows won't move a file that is playing
            root.config(cursor="watch")  # a hundred changes take a few seconds
            root.update_idletasks()
            bien = intentar(lambda: g.restaurar(x["carpeta"]))
            root.config(cursor="")
            if bien:
                refrescar(tr("Rehechos {} cambios. Reinicia el juego para verlo.", len(pasos)) if adelante else
                          tr("Deshechos {} cambios. Reinicia el juego para verlo.", len(pasos)))
            self.pintar()
            self.t.see(self.AHORA)

        def borrar(self, cuales):
            """Ask twice and delete some backups for good."""
            total = tamano(sum(x["bytes"] for x in cuales))
            util = sum(not x["deshecha"] or x["rehacible"] for x in cuales)
            if messagebox.askyesno(tr("Copias de seguridad"), tr(
                    "¿Borrar {} copias ({})?\n\n{} de esos cambios ya no se podrán deshacer ni rehacer.", len(cuales),
                    total, util), icon="warning", default="no") and messagebox.askyesno(
                    tr("Copias de seguridad"), tr("Última comprobación: estas copias se borran para siempre. Lo que "
                                                  "borraste del juego y esté en ellas tampoco se podrá recuperar.\n\n"
                                                  "¿Seguro?"), icon="warning", default="no"):
                intentar(lambda: g.borrar_copias([x["carpeta"] for x in cuales]))
                actualizar_pie()
                self.pintar()

        def poner_ajuste(self, k, opciones):
            """Save one of the limits and apply it, asking first if it deletes something now."""
            c = self.combos[k]
            nuevo = list(opciones)[c.current()]
            c.selection_clear()
            if k == "total_copias":
                sobra = sum(not x["rehacible"] for x in self.hay) - nuevo
                pregunta = tr("Ahora hay {} más que ese total. ¿Borrar las más antiguas?\n\nEsos cambios ya no se "
                              "podrán deshacer, y lo que borraste del juego en ellos no se podrá recuperar.", sobra)
            else:
                sobra = sum(x["bytes"] for x in self.hay) - nuevo * 1024 ** 2
                pregunta = tr("Ahora ocupan {} más que ese límite. ¿Borrar las más antiguas hasta que quepan?\n\n"
                              "Las de los últimos {} cambios no se borran por el espacio.", tamano(max(0, sobra)),
                              MINIMO_COPIAS)
            if not (nuevo and sobra > 0) or messagebox.askyesno(tr("Copias de seguridad"), pregunta, icon="warning",
                                                                default="no"):
                if intentar(lambda: guardar_ajuste(k, nuevo)):
                    podar()
                    actualizar_pie()
            self.pintar()

    fc = ttk.Frame(fichas, padding=px(12))
    fichas.add(fc, text=tr("Copias de seguridad"))
    copias_v = Copias(fc)

    # ---- "Game version" tab: GitHub is only asked when the user presses the button

    class Versiones:
        """The installed version of Ikemen GO, those kept on disk and those that can be downloaded."""

        ANCHO = px(440)

        def __init__(self, padre):
            """Build the table, the details and the buttons."""
            self.lista, self.publicadas, self.cambios = [], [], {}
            ttk.Label(padre, wraplength=px(1120), justify="left", text=tr(
                "Pon otra versión de Ikemen GO, más nueva o más antigua. Tus personajes, stages, música y ajustes se "
                "quedan como están, y siempre puedes volver a la que tenías.")).pack(anchor="w", pady=(0, px(8)))
            self.titulo = ttk.Label(padre, font=("Segoe UI", 12, "bold"))
            self.titulo.pack(anchor="w", pady=(0, px(8)))
            pie_v = ttk.Frame(padre)
            pie_v.pack(side="bottom", fill="x", pady=(px(8), 0))
            self.b_usar = ttk.Button(pie_v, text=tr("Usar esta versión…"), command=self.usar)
            self.b_usar.pack(side="left")
            self.b_borrar = ttk.Button(pie_v, text=tr("Borrar la guardada…"), command=self.borrar)
            self.b_borrar.pack(side="left", padx=px(6))
            ttk.Button(pie_v, text=tr("Buscar versiones en GitHub"), command=self.buscar).pack(side="right")
            derecha = ttk.Frame(padre, width=self.ANCHO)
            derecha.pack(side="right", fill="y", padx=(px(10), 0))
            derecha.pack_propagate(False)
            self.detalle = ttk.Frame(derecha)
            self.detalle.pack(anchor="w", fill="x")
            self.b_web = ttk.Button(derecha, text=tr("Ver en GitHub"), command=lambda: webbrowser.open(
                self.elegida()["publicada"]["web"]))
            self.nov = tk.Text(derecha, wrap="word", font=("Segoe UI", 9), relief="flat", bg=root.cget("bg"),
                               state="disabled", cursor="arrow")
            self.nov.tag_configure("titulo", font=("Segoe UI", 9, "bold"), spacing1=px(8), spacing3=px(2))
            self.nov.tag_configure("linea", lmargin1=px(6), lmargin2=px(16), spacing3=px(1))
            m, self.t = tabla(padre, [("n", tr("Versión"), 190, True), ("f", tr("Fecha"), 90, False),
                                      ("t", tr("Tipo"), 110, False), ("e", tr("Estado"), 220, True)],
                              selectmode="browse")
            m.pack(side="left", fill="both", expand=True)
            self.t.tag_configure("activo", font=("Segoe UI", 9, "bold"))
            self.t.bind("<<TreeviewSelect>>", lambda e: self.ver())

        def elegida(self):
            """Return the selected version, or None."""
            s = self.t.selection()
            return next((x for x in self.lista if s and x["commit"] == s[0]), None)

        def pintar(self):
            """Join the installed version, the kept ones and the published ones, and fill the table."""
            antes, v, hay = self.t.selection(), g.version(), {}
            for clase, x in [*(("publicada", x) for x in self.publicadas),
                             *(("guardada", x) for x in g.versiones_guardadas()),
                             *([("puesta", v)] if v["commit"] else [])]:
                k = x["commit"][:12]
                hay.setdefault(k, {"commit": k, "nombre": x["nombre"], "fecha": x["fecha"]})[clase] = x
            self.lista = sorted(hay.values(), key=lambda x: x["fecha"], reverse=True)
            self.titulo.config(text=tr("Tienes: {}", nombre_version(v)))
            self.t.delete(*self.t.get_children())
            for x in self.lista:
                f, pub = x["fecha"], x.get("publicada")
                sitio = tr("● la que tienes") if "puesta" in x else tr("guardada en tu disco ({})", tamano(
                    x["guardada"]["bytes"])) if "guardada" in x else tr("se puede descargar ({})", tamano(pub["bytes"]))
                self.t.insert("", "end", iid=x["commit"], tags=("activo",) if "puesta" in x else (), values=(
                    x["nombre"], f"{f[6:]}/{f[4:6]}/{f[:4]}", self.tipo(x)[0], sitio))
            if self.lista:
                self.t.selection_set(antes[0] if antes and self.t.exists(antes[0]) else self.lista[0]["commit"])
            self.ver()

        @staticmethod
        def tipo(x):
            """Return the kind of a version and what that means."""
            if x["nombre"] == "nightly":
                return tr("de desarrollo"), tr("de desarrollo. Sale casi a diario con lo último, y puede traer fallos. "
                                               "GitHub solo conserva la más reciente.")
            if "-" in x["nombre"]:
                return tr("candidata"), tr("candidata a ser la siguiente estable.")
            return tr("estable"), tr("estable. La más probada.")

        def ver(self):
            """Show the details of the selected version."""
            x = self.elegida()
            self.b_usar.state(["!disabled" if x and "puesta" not in x else "disabled"])
            self.b_borrar.state(["!disabled" if x and "guardada" in x and "puesta" not in x else "disabled"])
            self.b_web.pack_forget()
            self.nov.pack_forget()
            filas = []
            if x:
                filas = [(tr("Versión"), nombre_version(x)), (tr("Tipo"), self.tipo(x)[1])]
                mas, menos, nuevo, arreglado = self.cambios.get(x["commit"], (0, 0, [], []))
                if "puesta" in x:
                    filas.append((tr("Estado"), tr("es la que tienes puesta.")))
                elif mas or menos:
                    textos = [tr("trae {} cambios que la tuya no tiene", mas)] * bool(mas) + [
                        tr("le faltan {} cambios de la tuya", menos)] * bool(menos)
                    filas.append((tr("Respecto a la tuya"), ", ".join(textos) + "."))
                if "publicada" not in x and "puesta" not in x and self.publicadas:
                    filas.append((tr("Ojo"),
                                  tr("GitHub ya no la tiene. Si borras la guardada, no podrás recuperarla.")))
                self.escribir([(tr("Nuevo"), nuevo), (tr("Arreglado"), arreglado)])
            elif not self.lista:
                filas = [(tr("Versión"), tr("este juego no dice qué versión es."))]
            poner_datos(self.detalle, filas, self.ANCHO - px(135))
            if x and "publicada" in x:
                self.b_web.pack(anchor="w", pady=px(6))
            if x and any(self.cambios.get(x["commit"], (0, 0, [], []))[2:]):
                self.nov.pack(fill="both", expand=True)

        def escribir(self, partes):
            """Write what's new, as lists under a title. The texts are those of Ikemen GO, in English."""
            self.nov.config(state="normal")
            self.nov.delete("1.0", "end")
            for titulo_p, lineas in partes:
                if lineas:
                    self.nov.insert("end", f"{titulo_p} ({len(lineas)})\n", "titulo")
                    self.nov.insert("end", "".join(f"· {l}\n" for l in lineas), "linea")
            self.nov.config(state="disabled")

        def buscar(self):
            """Ask GitHub which versions there are and what changes in each one."""
            suya = g.version()["commit"]

            def preguntar():
                """Return the versions and {commit: what changes compared to the installed one}."""
                hay, cambios = g.buscar_versiones(), {}
                otras = [x["commit"][:12] for x in [*hay, *g.versiones_guardadas()]]
                for c in dict.fromkeys(otras if suya else []):
                    if not suya.startswith(c):
                        try:
                            cambios[c] = novedades(suya, c)
                        except ErrorGestor:  # it can be used all the same
                            pass
                return hay, cambios
            bien, res = esperando(tr("Preguntando a GitHub qué versiones hay…"), preguntar)
            if bien:
                self.publicadas, self.cambios = res
                self.pintar()
                estado.set(tr("Lista de versiones actualizada."))

        def usar(self):
            """Download the selected version if needed, show what would change and change it."""
            x, rotulo = self.elegida(), tr("Cambiar de versión")
            if not x or "puesta" in x:
                return
            if g.modelo.sucio():
                messagebox.showinfo(rotulo, tr("Hay cambios sin guardar. Guárdalos o descártalos antes."))
                return
            ruta = x.get("guardada", {}).get("ruta")
            if not ruta:
                p = x["publicada"]
                if not messagebox.askyesno(rotulo, tr(
                        "Se va a descargar {} ({}) del GitHub oficial de Ikemen GO.\n\nTodavía no se cambia nada: "
                        "antes verás qué archivos son.\n\n¿Descargarlo?", p["archivo"], tamano(p["bytes"]))):
                    return
                bien, ruta = esperando(tr("Descargando {}…", nombre_version(x)),
                                       lambda avisar: g.descargar_version(p, avisar), True)
                if not bien:
                    return
            bien, plan = esperando(tr("Mirando qué cambiaría en tu juego…"), lambda: g.plan_version(ruta))
            self.pintar()
            if not bien:
                return
            partes = list(plan["bloques"])

            def aceptar(indices):
                """Change the version; return False to keep the dialog open."""
                sonido.parar()
                return esperando(tr("Cambiando de versión…"),
                                 lambda: g.usar_version(plan, [partes[i] for i in indices]))[0]
            elegir_de_lista(
                rotulo, tr("Lo de esta lista no está como vino con tu versión, así que se queda como lo tienes. Marca "
                           "lo que prefieras cambiar por lo de {}.", nombre_version(x)) if partes else tr(
                    "Todo lo demás lo tienes como vino con tu versión."),
                [("n", tr("Nombre"), 300, True), ("r", tr("Archivos"), 110, False),
                 ("o", tr("Por qué es distinto"), 520, True)],
                [((self.parte(k), len(b["rutas"]), self.motivo(b)), False, True)
                 for k, b in plan["bloques"].items()],
                tr("Cambiar a {}", nombre_version(x)), aceptar,
                lambda arriba, _: poner_datos(arriba, self.resumen(x, plan), px(840)), True)
            if not g.version()["commit"].startswith(x["commit"]):
                return
            self.cambios = {}
            refrescar(tr("Listo: ahora tienes {}. Abre el juego para probarla.", nombre_version(x)))

        @staticmethod
        def parte(k):
            """Return the name of a part of the game, as plan_version() calls them."""
            tipo, _, nombre = k.partition("/")
            return tr("Barras de vida, efectos, sonidos y letras") if k == "data" else {
                "data": tr("Screenpack {}", nombre), "stages": tr("Stage {}", nombre),
                "chars": tr("Personaje {}", nombre)}.get(tipo, k)

        @staticmethod
        def motivo(b):
            """Say why a part is not as it came: changed by the user, or from another version."""
            suyos = ", ".join(n.rpartition("/")[2] for n in b["tuyos"][:4]) + ("…" if len(b["tuyos"]) > 4 else "")
            viejos = tr("el resto viene de otra versión oficial") if suyos else tr("viene de otra versión oficial")
            return "; ".join(filter(None, [
                tr("lo has cambiado tú: {}", suyos) if suyos else "", viejos if b["viejos"] else "",
                tr("no se ha podido comprobar de dónde viene") if b["dudosos"] else ""]))

        @staticmethod
        def resumen(x, plan):
            """Return what the change does as (label, text) pairs."""
            del_motor = sum(bool(MOTOR.fullmatch(n)) for n in plan["poner"])
            res = [(tr("Programa"), tr("se cambian {} archivos: el juego, sus librerías, sus scripts y sus reglas "
                                       "comunes.", del_motor))]
            if len(plan["poner"]) > del_motor:
                res.append((tr("Contenido de serie"), tr("se actualizan {} archivos que tienes como vinieron.",
                                                         len(plan["poner"]) - del_motor)))
            res.append((tr("No se toca"), tr("tus personajes, stages, música, ajustes y los demás screenpacks.")))
            if g.plugins():
                res.append((tr("Plugins"), tr("se quedan, pero alguno puede no funcionar en otra versión.")))
            if plan["slots"]:
                vieja = tr("select.def se adapta, porque {} los escribe de otra forma. Los stages agrupados saldrán "
                           "sueltos en el juego; el gestor guarda los grupos para cuando vuelvas.", nombre_version(x))
                res.append((tr("Slots"), vieja if plan["viejo"] else tr("select.def se adapta a cómo los escribe {}.",
                                                                        nombre_version(x))))
            if plan["motor"]:
                res.append((tr("Ojo"), tr("habías cambiado {}, y tienen que ser de la misma versión que el juego. Los "
                                          "tuyos se guardan en la copia.", ", ".join(plan["motor"][:5]))))
            if not plan["conocidos"]:
                res.append((tr("Ojo"), tr("no se puede saber qué archivos son los originales, así que todo lo que sea "
                                          "distinto se queda como está.")))
            res.append((tr("Para volver"), tr("se guarda copia de todo: «Deshacer último cambio», o elegir aquí la "
                                              "versión que tenías.")))
            return res

        def borrar(self):
            """Ask twice and delete a version kept on disk."""
            x, rotulo = self.elegida(), tr("Borrar versión guardada")
            unica = x["nombre"] == "nightly" and "publicada" not in x
            if messagebox.askyesno(rotulo, tr("¿Borrar {} de tu disco ({})?", nombre_version(x), tamano(
                    x["guardada"]["bytes"])), icon="warning", default="no") and messagebox.askyesno(rotulo, tr(
                        "Última comprobación: GitHub no conserva las nightly antiguas, así que no podrás volver a esta "
                        "versión.\n\n¿Seguro?") if unica else tr("Podrás descargarla otra vez desde aquí.\n\n¿Seguro?"),
                        icon="warning", default="no"):
                intentar(lambda: g.borrar_version(x["guardada"]["ruta"]))
                self.pintar()

    fv = ttk.Frame(fichas, padding=px(12))
    fichas.add(fv, text=tr("Versión del juego"))
    versiones_v = Versiones(fv)

    def cambio_ficha(_):
        """Refresh the tab that has just been opened."""
        if fichas.select() == str(fs):
            packs.pintar()
        if fichas.select() == str(fg):
            plugins_v.pintar()
        if fichas.select() == str(fc):
            copias_v.pintar()
        if fichas.select() == str(fv):
            versiones_v.pintar()
        if fichas.select() == str(fm):
            pintar_musica()  # select.def can set music too
        grupos.dibujar()
    fichas.bind("<<NotebookTabChanged>>", cambio_ficha)

    # ---- bottom bar
    # After any change call actualizar_pie(); after changing files on disk, refrescar().

    visto = [None]  # the last change when the backups were last checked

    def actualizar_pie(mensaje=None):
        """Update the bottom buttons and the status message."""
        sucio = g.modelo.sucio()
        b_guardar.state(["!disabled" if sucio else "disabled"])
        b_descartar.state(["!disabled" if sucio else "disabled"])
        ultimo = g.ultimo_cambio()[0]
        if ultimo != visto[0]:  # there is a new backup: others may have to go
            visto[0] = ultimo
            podar()
        b_deshacer.state(["!disabled" if not sucio and ultimo else "disabled"])
        if fichas.select() == str(fg):
            plugins_v.pintar()
        if fichas.select() == str(fv):
            versiones_v.pintar()
        if fichas.select() == str(fc):
            copias_v.pintar()
        actualizar_resumen()
        estado.set(mensaje or (tr("Hay cambios sin guardar en select.def.") if sucio else ""))

    def refrescar(mensaje=None):
        """Read the folders again, keeping unsaved changes."""
        if not g.modelo.sucio():
            g.recargar()
        g.escanear()
        pers.parrilla.olvidar()
        grupos.olvidar()
        stgs.parrilla.olvidar()
        stgs.minis.olvidar()
        minis.olvidar()
        cartas.olvidar()
        pers.pintar()
        stgs.pintar()
        pintar_musica()
        pintar_opciones()
        packs.olvidar()
        packs.pintar()
        actualizar_pie(mensaje)

    def guardar():
        """Save select.def; return False if it could not be saved."""
        if pers.form.malos or stgs.form.malos or malas:
            messagebox.showerror(tr("No se ha guardado"), tr("Hay algún valor que el juego no puede leer. "
                                    "Corrígelo en la ficha y vuelve a guardar."))
            return False
        if not intentar(g.guardar_select):
            return False
        pers.pintar()
        stgs.pintar()
        actualizar_pie(tr("Guardado. Reinicia el juego para ver los cambios."))
        return True

    def descartar():
        """Drop the unsaved changes after confirmation."""
        if messagebox.askyesno(tr("Descartar"), tr("¿Descartar todos los cambios sin guardar de select.def?"),
                               icon="warning", default="no") and intentar(g.recargar):
            refrescar(tr("Cambios descartados."))

    def deshacer():
        """Undo the last saved change after confirmation."""
        _, d = g.ultimo_cambio()
        sonido.parar()
        if d and messagebox.askyesno(tr("Deshacer"), tr("¿Deshacer este cambio?\n\n{}", d['cambio'])) \
                and intentar(g.deshacer):
            refrescar(tr("Deshecho: {}", d['cambio']))

    def abrir():
        """Open the game, offering to save first, because it only reads the files when it starts."""
        rotulo = tr("Abrir Ikemen")
        if g.modelo.sucio():
            r = messagebox.askyesnocancel(rotulo, tr("Hay cambios sin guardar, y el juego no los verá.\n\n"
                                                     "¿Guardarlos antes de abrirlo?"))
            if r is None or r and not guardar():
                return
        try:
            g._comprobar_cerrado()
        except ErrorGestor:
            if not messagebox.askyesno(rotulo, tr("El juego ya está abierto. Para ver los cambios, ciérralo y ábrelo "
                                                  "de nuevo.\n\n¿Abrir otra ventana de todas formas?"), default="no"):
                return
        sonido.parar()
        if intentar(g.abrir_juego):
            estado.set(tr("Abriendo el juego… Puede tardar unos segundos."))

    def cerrar():
        """Close the window, offering to save pending changes."""
        if g.modelo.sucio():
            r = messagebox.askyesnocancel(tr("Cambios sin guardar"), tr("¿Guardar los cambios antes de salir?"))
            if r is None or r and not guardar():
                return
        sonido.parar()
        root.destroy()

    relanzar = []

    def cambiar_idioma(_):
        """Save the chosen language and reopen the window with it."""
        global idioma
        nuevo = list(IDIOMAS)[c_idioma.current()]
        c_idioma.selection_clear()
        if nuevo == idioma:
            return
        if pers.form.malos or stgs.form.malos or malas:  # half-typed values would be lost
            c_idioma.current(list(IDIOMAS).index(idioma))
            messagebox.showerror(tr("No se ha podido hacer"), tr("Hay algún valor que el juego no puede leer. "
                                    "Corrígelo en la ficha y vuelve a guardar."))
            return
        if intentar(lambda: guardar_ajuste("idioma", nuevo)):
            idioma = nuevo
            sonido.parar()
            estado_ventana = root.state()
            relanzar.append((fichas.index("current"), root.geometry() if estado_ventana == "normal" else None))
            root.destroy()
        else:
            c_idioma.current(list(IDIOMAS).index(idioma))

    c_idioma = ttk.Combobox(pie_general, values=list(IDIOMAS.values()), state="readonly", width=9)
    c_idioma.current(list(IDIOMAS).index(idioma))
    c_idioma.pack(side="left", padx=(0, px(10)), before=pie_general.winfo_children()[0])
    c_idioma.bind("<<ComboboxSelected>>", cambiar_idioma)
    c_idioma.bind("<MouseWheel>", lambda e: "break")

    # Coloured, so that it stands out from the rest; ttk buttons can't have another background on Windows
    tk.Button(pie_general, text="▶ " + tr("Abrir Ikemen"), command=abrir, font=("Segoe UI", 9, "bold"), bg="#0078d7",
              fg="white", activebackground="#005a9e", activeforeground="white", relief="flat", padx=px(10),
              cursor="hand2").pack(side="right", padx=(px(12), 0))
    b_guardar = ttk.Button(pie_general, text=tr("Guardar"), command=guardar)
    b_guardar.pack(side="right")
    b_descartar = ttk.Button(pie_general, text=tr("Descartar"), command=descartar)
    b_descartar.pack(side="right", padx=px(6))
    b_deshacer = ttk.Button(pie_general, text=tr("Deshacer último cambio"), command=deshacer)
    b_deshacer.pack(side="right")
    ttk.Button(pie_general, text=tr("Actualizar"), command=lambda: refrescar(tr("Lista actualizada."))).pack(
        side="right", padx=px(6))
    root.protocol("WM_DELETE_WINDOW", cerrar)
    root.bind("<Control-s>", lambda e: g.modelo.sucio() and guardar())
    refrescar()
    fichas.select(ficha)
    root.mainloop()
    if relanzar:
        ventana(raiz, g, *relanzar[0])


if __name__ == "__main__":
    ventana(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parent)
