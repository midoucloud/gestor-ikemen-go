# -*- coding: utf-8 -*-
"""Gestor sencillo para Ikemen GO: personajes, stages, música y opciones.

Doble clic para abrirlo. Solo modifica:
  - data/select.def          (personajes, stages y opciones, al pulsar Guardar)
  - el .def de un stage      (línea bgmusic, al elegir canción; si solo tiene música extra,
                              desactiva su [Music] vacía para que la extra suene siempre)
  - el .sff de un stage      (su vista previa, si no tiene y la generas)
También copia a chars, stages y sound lo que instales desde un archivo, sin pisar nada.
El idioma se elige abajo a la izquierda y se recuerda en gestor_ajustes.json, igual que la vista.
Antes de cada cambio guarda una copia en la carpeta "gestor_copias".
"""
import ctypes
import hashlib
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
import zipfile
import zlib
from datetime import datetime
from pathlib import Path

AUDIO = {".mp3", ".ogg", ".wav", ".flac", ".mid", ".midi", ".mod", ".xm", ".it", ".s3m"}
COPIAS = "gestor_copias"
AJUSTES = "gestor_ajustes.json"  # solo existe si cambias el idioma o la vista
MARCA = ";desactivado: "
ESPECIALES = {"randomselect", "dummyslot", "skipslot"}
MODOS = {"arcade": [6, 1, 1], "team": [4, 1, 1], "timeattack": [6, 1, 1], "survival": [-1]}


# ---------------------------------------------------------------- idioma

IDIOMAS = {"es": "Español", "en": "English"}
idioma = "es"


def tr(s, *datos):
    """Un texto del gestor en el idioma elegido; en el código están en español."""
    if idioma == "en":
        s = EN.get(s, s)
    return s.format(*datos) if datos else s


EN = {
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
    "{} ha cambiado desde que se instaló, así que no lo borro.": "{} has changed since it was installed, so it won't be deleted.",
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
    "Guardar en:": "Save in:",
    "Subcarpeta:": "Subfolder:",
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
    "El archivo {} tiene un formato raro y no lo he tocado.": "The file {} has an unusual format and was left untouched.",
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
    "Order: vacío = 1, 0 = no sale de rival": "Order: empty = 1, 0 = never an opponent",
    "Order en Supervivencia: vacío = 1, 0 = no sale": "Order in Survival: empty = 1, 0 = never",
    "Stage cuando es tu rival": "Stage when it's your opponent",
    "Música cuando es tu rival": "Music when it's your opponent",
    "Nivel de IA fijo, de 1 a 8": "Fixed AI level, 1 to 8",
    "Rondas para ganarle": "Rounds needed to beat it",
    "Tiempo por ronda (segundos)": "Time per round (seconds)",
    "En la pantalla de selección": "On the select screen",
    "Solo como rival, sin casilla propia": "Opponent only, without its own cell",
    "Order, para rivales sin stage fijo": "Order, for opponents without a fixed stage",
    "Música extra, se suma a la del stage": "Extra music, added to the stage's own",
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
    "Música del stage (en su .def, se guarda al elegirla)": "Stage music (in its .def, saved when picked)",
    "Otros parámetros, separados por comas": "Other parameters, separated by commas",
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
    "No caben en la parrilla de tu screenpack y no saldrán:": "They don't fit in your screenpack's grid and won't show:",
    "En este slot ({}):": "In this slot ({}):",
    "Elige una casilla con número para ver su slot.": "Select a cell with a number to see its slot.",
    "el slot de ": "the slot of ",
    "Fila {}, columna {}: ": "Row {}, column {}: ",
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


# ---------------------------------------------------------------- lectura .def

def texto(datos):
    """Decodifica solo para mostrar o comparar; los archivos se editan en bytes."""
    if datos.startswith(b"\xef\xbb\xbf"):
        datos = datos[3:]
    try:
        return datos.decode("utf-8")
    except UnicodeDecodeError:
        return datos.decode("cp1252", "replace")


def mostrar(s):
    """Texto leído con surrogateescape, en una forma que se pueda pintar."""
    return texto(s.encode("utf-8", "surrogateescape"))


def sin_comentario(linea):
    return linea.split(";", 1)[0].strip()


def nombre_seccion(linea):
    m = re.match(r"\s*\[\s*([^\]]*?)\s*\]", linea)
    return m.group(1).lower() if m else None


def leer_def(datos):
    """{seccion: {clave: valor}}; gana la primera aparición, como en el motor."""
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
    f = d.get("files", {})
    return bool(f.get("sprite")) and any(f.get(k) for k in ("cmd", "cns", "anim"))


def es_stage(d):
    return "stageinfo" in d or "bgdef" in d


def info(d, clave):
    return d.get("info", {}).get(clave, "").strip('"').strip()


def titulo(d, alternativa):
    return info(d, "displayname") or info(d, "name") or alternativa


def norm(ruta):
    return re.sub(r"/+", "/", ruta.replace("\\", "/")).strip("/ ").lower()


def entero(s):
    return int(s) if s is not None and re.fullmatch(r"\s*-?\d+\s*", s) else None


class ErrorGestor(Exception):
    pass


# ---------------------------------------------------------------- select.def
# El archivo se convierte en nodos. Lo que no se toca sale idéntico, byte a byte.

def clave(parte):
    return parte.split("=", 1)[0].strip() if "=" in parte else None


def trocear(cuerpo):
    """Separa por comas como el juego: 'unlock' llega hasta el final y 'select' admite comas."""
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
    """Comentario o línea en blanco: se queda donde está."""

    def __init__(self, linea, eol):
        self.linea, self.eol = linea, eol

    def lineas(self):
        return [(self.linea, self.eol)]


class Entrada:
    """Un personaje o stage con sus parámetros (o randomselect y similares)."""

    def __init__(self, cuerpo, sangria="", cola="", eol="", activa=True, nueva=False):
        self.partes, self.sangria, self.cola, self.eol = trocear(cuerpo), sangria, cola, eol
        self.activa, self.nueva = activa, nueva

    def lineas(self):
        return [(self.sangria + ("" if self.activa else MARCA) + ",".join(self.partes) + self.cola, self.eol)]

    @property
    def decl(self):
        return self.partes[0].strip()

    @property
    def especial(self):
        return self.decl.lower() in ESPECIALES

    def _indices(self, k):
        return [i for i, p in enumerate(self.partes) if i and clave(p) == k]

    def repetido(self, k):
        return len(self._indices(k)) > 1

    def leer(self, k):
        i = self._indices(k)
        return self.partes[i[0]].split("=", 1)[1].strip() if len(i) == 1 else None

    def _insertar(self, nuevas, pos=None):
        while len(self.partes) > 1 and not self.partes[-1].strip():  # coma final suelta
            self.partes.pop()
        if pos is None:
            pos = len(self.partes) - (clave(self.partes[-1]) == "unlock" and len(self.partes) > 1)
        self.partes[pos:pos] = [" " + n.strip() for n in nuevas]

    def poner(self, k, valor):
        """Cambia, añade o (con valor vacío) quita un parámetro sin tocar los demás."""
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
        p = self.partes[i].strip().lower()
        return i > 0 and "=" not in p and p.endswith(".def")

    def stages(self):
        return [self.partes[i].strip() for i in range(len(self.partes)) if self._es_stage(i)]

    def poner_stages(self, rutas):
        if [norm(r) for r in rutas] == [norm(r) for r in self.stages()]:
            return
        self.partes = [p for i, p in enumerate(self.partes)
                       if not self._es_stage(i) and not (i and p.strip().lower() == "random")]
        self._insertar(rutas or ["random"], 1)

    def _es_otro(self, i, conocidos):
        p = self.partes[i].strip()
        if not i or not p or p.lower() == "random" or self._es_stage(i):
            return False
        k = clave(p)
        return k not in conocidos or self.repetido(k)

    def otros(self, conocidos):
        return ", ".join(p.strip() for i, p in enumerate(self.partes) if self._es_otro(i, conocidos))

    def poner_otros(self, s, conocidos):
        if s.strip() == self.otros(conocidos):
            return
        self.partes = [p for i, p in enumerate(self.partes) if not self._es_otro(i, conocidos)]
        self._insertar([p for p in trocear("x," + s)[1:] if p.strip()])

    def orders(self):
        """{modo: order} tal como lo reparte el juego; Supervivencia no usa 'order'."""
        res = {"default": 1, "survival": 1}
        for p in self.partes[1:]:
            k = clave(p) or ""
            n = entero(p.split("=", 1)[1]) if k.startswith("order") else None
            if n is not None:
                res[k[5:] or "default"] = n
        return res


class Slot:
    """Varias entradas en una sola casilla."""

    def __init__(self, sangria="", cola="", eol=""):
        self.sangria, self.cola, self.eol = sangria, cola, eol
        self.hijos, self.cierre = [], (sangria, "", eol)
        self.original = self.firma = None

    def entradas(self):
        return [h for h in self.hijos if isinstance(h, Entrada)]

    @property
    def activa(self):
        return any(e.activa for e in self.entradas())

    def _firma(self):
        return [l for h in self.hijos for l in h.lineas()]

    def sellar(self, lineas):
        self.original, self.firma = lineas, self._firma()

    def lineas(self):
        if self.original and self._firma() == self.firma:
            return self.original
        marca = "" if self.activa else MARCA
        sangria, cola, eol = self.cierre
        return ([(f"{self.sangria}{marca}slot {{{self.cola}", self.eol)] + self._firma()
                + [(f"{sangria}{marca}}}{cola}", eol)])


class Opcion:
    """Línea '<modo>.maxmatches = ...' de [Options]."""

    def __init__(self, linea, eol, m=None, modo=None):
        self.linea, self.eol, self.nueva = linea, eol, m is None
        if m:
            self.antes, self.modo, self.igual, self.despues = m[1], m[2], m[3], m[5]
            self.valores = [entero(v) or 0 for v in m[4].split(",")]
        else:
            self.antes, self.modo, self.igual, self.despues = "", modo, ".maxmatches = ", ""
            self.valores = (MODOS[modo] + [0] * 10)[:10]
        self.de_serie = list(self.valores)

    def lineas(self):
        if self.valores == self.de_serie:
            return [] if self.nueva else [(self.linea, self.eol)]
        return [(self.antes + self.modo + self.igual + ",".join(map(str, self.valores)) + self.despues, self.eol)]


def partir(linea):
    """sangría, activa, cuerpo, cola (espacios y comentario finales)."""
    m = re.match(r"(\s*);\s*desactivado:\s?(.*)$", linea, re.I | re.S)
    sangria, resto = m.groups() if m else re.match(r"(\s*)(.*)$", linea, re.S).groups()
    cuerpo = resto.split(";", 1)[0].rstrip()
    return sangria, not m, cuerpo, resto[len(cuerpo):]


def leer_nodos(lineas):
    nodos, slot, crudas = [], None, []
    for linea, eol in lineas:
        sangria, activa, cuerpo, cola = partir(linea)
        m = None if slot else re.match(r"slot\s*\{\s*(.*)$", cuerpo, re.I | re.S)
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
    if slot:  # sin cerrar: las líneas sueltas del final no son del slot
        sueltas = []
        while slot.hijos and isinstance(slot.hijos[-1], Texto):
            sueltas.insert(0, slot.hijos.pop())
            crudas.pop()
        slot.sellar(crudas)
        nodos += sueltas
    return nodos


class SelectDef:
    def __init__(self, datos):
        self.datos = datos
        self.eol = "\r\n" if b"\r\n" in datos else "\n"
        self.bloques = []  # [nombre de sección o None, nodos]
        nombre, lineas = None, []

        def cerrar():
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
        lineas = [l for _, nodos in self.bloques for n in nodos for l in n.lineas()]
        res = "".join(t + (eol or (self.eol if i < len(lineas) - 1 else ""))
                      for i, (t, eol) in enumerate(lineas))
        return res.encode("utf-8", "surrogateescape")

    def sucio(self):
        return self.bytes() != self.datos

    def nodos(self, seccion):
        for nombre, nodos in self.bloques:
            if nombre == seccion:
                return nodos
        raise ErrorGestor(tr("select.def no tiene la sección [{}].", seccion))

    def visibles(self, seccion):
        return [n for n in self.nodos(seccion) if not isinstance(n, Texto)]

    def entradas(self, seccion):
        """Todas las entradas, también dentro de slots y en secciones por idioma."""
        for nombre, nodos in self.bloques:
            if nombre and nombre.split(".")[-1] == seccion:
                for n in nodos:
                    yield from (n.entradas() if isinstance(n, Slot) else [n] if isinstance(n, Entrada) else [])

    # ---- cambios de estructura

    def _lugar(self, seccion, nodo):
        """(lista que lo contiene, slot o None)"""
        nodos = self.nodos(seccion)
        for n in nodos:
            if n is nodo:
                return nodos, None
            if isinstance(n, Slot) and any(h is nodo for h in n.hijos):
                return n.hijos, n
        raise ErrorGestor(tr("Ese elemento ya no está en la lista."))

    @staticmethod
    def _pos(lista, nodo):
        return next(i for i, n in enumerate(lista) if n is nodo)

    def _raices(self, seccion, elegidos):
        """Quita los hijos cuyo slot también está elegido y ordena como en el archivo."""
        ids, res = {id(n) for n in elegidos}, []
        for n in self.visibles(seccion):
            if id(n) in ids:
                res.append(n)
            elif isinstance(n, Slot):
                res += [h for h in n.entradas() if id(h) in ids]
        return res

    def insertar(self, seccion, decls):
        """Al final, pero antes de los 'randomselect' que cierran la lista."""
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
        """Sube (-1) o baja (+1) una posición; los comentarios no se mueven."""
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
        """Un slot con menos de dos entradas deja de ser slot."""
        nodos = self.nodos(seccion)
        for s in tocados:
            if len(s.entradas()) < 2 and any(n is s for n in nodos):
                i = self._pos(nodos, s)
                for e in s.entradas():
                    e.sangria = s.sangria
                nodos[i:i + 1] = s.hijos

    def _sacar(self, seccion, nodo):
        lista, slot = self._lugar(seccion, nodo)
        del lista[self._pos(lista, nodo)]
        return [slot] if slot else []

    def mover(self, seccion, nodo, destino, donde):
        """Coloca un nodo 'antes', 'despues' o 'dentro' (al principio de un slot)."""
        if nodo is destino or isinstance(nodo, Slot) and any(h is destino for h in nodo.hijos):
            return
        libre = isinstance(nodo, Entrada) and not nodo.especial  # puede entrar en un slot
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
        """Mete un nodo (o todo lo de un slot) en el slot de destino, creándolo si hace falta."""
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

    def activar(self, seccion, elegidos, activa):
        """Lo añadido y aún sin guardar se quita del todo; el resto queda comentado."""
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
        """Última línea de cada modo; los que falten salen con el valor de serie del juego."""
        nodos = self.nodos("options")
        ya = {n.modo.lower(): n for n in nodos if isinstance(n, Opcion)}
        for modo in MODOS:
            if modo not in ya:
                pos = max((i + 1 for i, n in enumerate(nodos) if isinstance(n, Opcion)), default=0)
                ya[modo] = Opcion("", self.eol, modo=modo)
                nodos.insert(pos, ya[modo])
        return [ya[m] for m in MODOS] + [o for m, o in ya.items() if m not in MODOS]

    def guardado(self, datos):
        self.datos = datos
        for seccion in ("characters", "extrastages"):
            for e in self.entradas(seccion):
                e.nueva = False


def reparto(opcion, tablas):
    """De qué reparto de order (default, survival…) saca los rivales un modo."""
    modo = opcion.modo.lower().split(".")[-1]
    claves = ["arcade" if modo == "team" else modo, "survival" if "survival" in modo else "arcade"]
    return next((k for k in claves if tablas.get(k)), "default")


def orders_que_salen(opcion, tablas):
    """Los order de los que ese modo llega a sacar rivales; tras uno sin límite (-1) ya no hay más."""
    tabla, res = tablas.get(reparto(opcion, tablas), {}), set()
    for order, pide in enumerate(opcion.valores, 1):
        if pide and pide >= -1 and tabla.get(order):
            res.add(order)
            if pide == -1:
                break
    return res


def combates(opcion, tablas):
    """Cuántos combates salen de verdad. tablas: {modo: {order: nº de personajes}}"""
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


# ---------------------------------------------------------------- imágenes .sff

def _rle8(d, total):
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
    bpl = struct.unpack_from("<H", d, 66)[0]
    if d[2] != 1:
        p = bytearray(d[128:128 + bpl * alto])
    else:
        p, i, total = bytearray(), 128, bpl * alto
        while len(p) < total and i < len(d):
            c = d[i]
            i += 1
            if c >= 0xC0 and i < len(d):
                # una repetición no pasa de una línea a la siguiente
                p += d[i:i + 1] * min(c & 0x3F, bpl - len(p) % bpl)
                i += 1
            else:
                p.append(c)
    return b"".join(bytes(p[y * bpl:y * bpl + ancho]).ljust(ancho, b"\0") for y in range(alto))


def _trozo(tipo, d):
    return struct.pack(">I", len(d)) + tipo + d + struct.pack(">I", zlib.crc32(tipo + d))


def _paleta_png(rgb):
    return _trozo(b"PLTE", rgb) + _trozo(b"tRNS", b"\0")  # el color 0 es transparente


def _png(ancho, alto, tipo, pixeles, paleta=b""):
    """PNG de 8 bits: tipo 3 indexado, 2 RGB, 6 RGBA."""
    fila = ancho * {3: 1, 2: 3, 6: 4}[tipo]
    datos = b"".join(b"\0" + bytes(pixeles[y * fila:(y + 1) * fila]).ljust(fila, b"\0") for y in range(alto))
    return (b"\x89PNG\r\n\x1a\n" + _trozo(b"IHDR", struct.pack(">IIBBBBB", ancho, alto, 8, tipo, 0, 0, 0))
            + paleta + _trozo(b"IDAT", zlib.compress(datos, 1)) + _trozo(b"IEND", b""))


def _sff1(d, pedidos, fondo, crudo=False):
    cabeceras, paletas, pal = [], [], None
    pos = struct.unpack_from("<I", d, 24)[0]
    total = struct.unpack_from("<I", d, 20)[0]
    while 0 < pos <= len(d) - 32 and len(cabeceras) < total:
        sig, largo, ejex, ejey, g, n, enlace, misma = struct.unpack_from("<IIhhHHHB", d, pos)
        ini = pos + 32
        fin = min(len(d), sig if sig > ini else len(d))  # 'largo' no siempre es fiable
        if largo and not misma and fin - ini > 896:
            pal = fin - 768
        cabeceras.append((g, n, ini, fin, largo, enlace, ejex, ejey))
        paletas.append(pal)
        if sig <= pos:
            break
        pos = sig

    def medidas(i):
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
        # la capa con más datos es la que tiene más dibujo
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
    if formato == 10:  # PNG cuya paleta buena es la del .sff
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
    """PNG del primer (grupo, número) que haya en un .sff; con fondo, si no hay ninguno, la capa principal."""
    try:
        if d[:11] != b"ElecbyteSpr":
            return None
        return (_sff1 if d[15] == 1 else _sff2)(d, pedidos, fondo)
    except (struct.error, IndexError, ValueError):
        return None  # archivo dañado: se pinta el nombre


# ---------------------------------------------------------------- vista previa de stages

def _leer_png(d):
    """(ancho, alto, canales, píxeles) de un PNG de 8 bits sin entrelazar, o None."""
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
    """(ancho, alto, eje x, eje y, rojo, verde, azul, máscara) de un sprite, o None."""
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


def _capas(datos):
    """([secciones BG en orden], {acción: primer fotograma}) de un stage."""
    capas, acciones, actual, accion = [], {}, None, None
    for linea in texto(datos).splitlines():
        sec = nombre_seccion(linea)
        if sec is not None:
            m = re.match(r"begin\s+action\s+(-?\d+)", sec)
            accion, actual = int(m[1]) if m else None, None
            if re.match(r"bg(\s|$)", sec):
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
    res = []
    for x in (s or "").split(","):
        try:
            res.append(float(x))
        except ValueError:
            break
    return res


def _dos(s, a=0.0, b=0.0):
    n = _numeros(s)
    return (n[0] if n else a), (n[1] if len(n) > 1 else b)


def componer(datos, d, sff):
    """(ancho, alto, píxeles RGB) con el fondo de un stage tal como se ve al empezar, o None."""
    info_st = d.get("stageinfo", {})
    ancho, alto = (int(x) for x in _dos(info_st.get("localcoord"), 320, 240))
    if not (160 <= ancho <= 4096 and 120 <= alto <= 4096):
        return None
    ex, ey = _dos(",".join((info_st.get("xscale") or "1", info_st.get("yscale") or "1")), 1, 1)
    if info_st.get("hires") == "1":
        ex, ey = ex / 2, ey / 2
    # Encuadre apaisado (2,4:1, como las miniaturas de serie), algo más ancho que la pantalla
    h = int(alto * .83)
    w = int(h * 2.4)
    x0, y0 = (ancho - w) // 2, int(alto * .14)
    lienzo = [[bytearray(w) for _ in range(h)] for _ in range(3)]
    tapado = [0] * h
    capas, acciones = _capas(datos)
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
        if tipo == "anim" and sx:  # en las animaciones es el paso completo
            sx, sy = sx - sw, (sy - sh if sy else 0)
        pasox, pasoy = max(1, round((sw + sx) * ex)), max(1, round((sh + sy) * ey))

        def copias(t, ini, paso, largo, total):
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
    # Si el fondo no llega a los lados, se encuadra solo lo que se ve en pantalla
    lado = max(0, (w - ancho) // 2)
    medio = [t.to_bytes(w, "big") for t in tapado]
    vacio = sum(f[:lado].count(0) + f[w - lado:].count(0) for f in medio) if lado else 0
    ox = oy = 0
    if lado and vacio > .25 * 2 * lado * h:
        nh = int(ancho / 2.4)
        ox, oy, w, h = lado, h - nh, ancho, nh
    fw = ancho * 3 // 4
    fh = fw * 5 // 12
    # Cada píxel de salida es la media de 2 x 2 muestras
    xa, xb = ([ox + int((i + f) * w / fw) for i in range(fw)] for f in (.25, .75))
    salida = bytearray(fw * fh * 3)
    for n, canal in enumerate(lienzo):
        for y in range(fh):
            f1, f2 = (canal[oy + int((y + f) * h / fh)] for f in (.25, .75))
            salida[y * fw * 3 + n:(y + 1) * fw * 3:3] = bytes(
                (f1[a] + f1[b] + f2[a] + f2[b]) >> 2 for a, b in zip(xa, xb))
    return (fw, fh, bytes(salida)) if any(salida) else None


def _a_256(rgb):
    """(índices, paleta) con 255 colores; el 0 queda libre porque el juego lo hace transparente."""
    cuenta = {}
    pixeles = list(zip(rgb[0::3], rgb[1::3], rgb[2::3]))
    for p in pixeles:
        cuenta[p] = cuenta.get(p, 0) + 1

    def medir(caja):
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
    """El mismo .sff con un sprite más al final; los que ya había no se tocan."""
    if d[15] == 1:
        total, pos = struct.unpack_from("<I", d, 20)[0], struct.unpack_from("<I", d, 24)[0]
        for _ in range(total - 1):
            pos = struct.unpack_from("<I", d, pos)[0]
        sig, largo = struct.unpack_from("<II", d, pos)
        # El motor mide el último sprite hasta el siguiente: el nuevo va justo donde acaba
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


# ---------------------------------------------------------------- canciones

def _trama_mp3(d, i):
    """Largo de la trama MP3 que empieza en i, o 0 si ahí no hay ninguna."""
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
    """¿Lo que hay dentro del archivo es de verdad el audio que dice su extensión?"""
    ext = p.suffix.lower()
    with open(p, "rb") as f:
        d = f.read(2048)
        if ext == ".mp3":
            ini = 0
            while d[:3] == b"ID3" and len(d) >= 10:  # etiquetas y carátula van antes del sonido
                ini += 10 + sum((b & 127) << 7 * (3 - n) for n, b in enumerate(d[6:10])) + 10 * (d[5] >> 4 & 1)
                f.seek(ini)
                d = f.read(2048)
            f.seek(ini)
            d = f.read(1 << 17)
            i = d.find(b"\xff")
            while i >= 0:
                j = i
                for _ in range(3):  # tres tramas seguidas: no es casualidad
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


def pausar_propia(datos, pausar):
    """Desactiva (o reactiva) los ajustes de la música propia, vacía, de un stage.

    El juego sortea entre la propia y la extra, y cuenta como canción hasta una línea
    vacía o de volumen: sin esto, la música extra suena solo a veces.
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


# ---------------------------------------------------------------- archivos comprimidos

COMPRIMIDOS = {".zip", ".7z", ".rar"}
NO_COPIAR = {".exe", ".bat", ".com", ".scr", ".pif", ".vbs", ".js", ".ps1", ".lnk", ".msi", ".dll", ".url"}


def limpiar_nombre(s, prohibidos=r'<>:"/\|?*,;#='):
    """Un nombre de archivo o carpeta que admitan Windows y el juego."""
    s = re.sub(rf"[{re.escape(prohibidos)}\x00-\x1f]", " ", s)
    return re.sub(r"\s+", " ", s).strip(" .")


def descomprimir(ruta, destino):
    """Extrae un .zip, .7z o .rar en una carpeta vacía."""
    with open(ruta, "rb") as f:
        firma = f.read(512)
    if firma.lstrip()[:1] == b"<":
        raise ErrorGestor(tr("{} no es un archivo comprimido, es una página web. Vuelve a descargarlo.", ruta.name))
    hecho = False
    if firma[:2] == b"PK":
        try:
            with zipfile.ZipFile(ruta) as z:
                z.extractall(destino)
            hecho = True
        except NotImplementedError:  # compresión que Python no conoce
            pass
        except (RuntimeError, zipfile.BadZipFile, zlib.error, EOFError, ValueError):
            raise ErrorGestor(tr("No se puede abrir {}: está dañado o tiene contraseña.", ruta.name)) from None
    elif firma[:4] not in (b"Rar!", b"7z\xbc\xaf"):
        raise ErrorGestor(tr("No se puede abrir {}: está dañado o tiene contraseña.", ruta.name))
    if not hecho:
        sitios = [shutil.which("7z")] + [os.path.join(os.environ.get(v, ""), "7-Zip", "7z.exe")
                                         for v in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)")]
        siete = next((s for s in sitios if s and os.path.isfile(s)), None)
        tar = os.path.join(os.environ.get("SystemRoot", ""), "System32", "tar.exe")
        if siete:
            orden = [siete, "x", "-y", "-p", "-bd", f"-o{destino}", "--", str(ruta)]
        elif os.path.isfile(tar):
            orden = [tar, "-xf", str(ruta), "-C", str(destino)]
        else:
            raise ErrorGestor(tr("Para abrir {} hace falta tener instalado 7-Zip.", ruta.name))
        r = subprocess.run(orden, stdin=subprocess.DEVNULL, capture_output=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode:
            raise ErrorGestor(tr("No se puede abrir {}: está dañado o tiene contraseña.", ruta.name)
                              + ("" if siete else "\n\n" + tr("Con 7-Zip instalado se abren más formatos.")))
    # Nada de lo extraído puede apuntar fuera de la carpeta
    base = destino.resolve()
    for p in list(destino.rglob("*")):
        if p.is_symlink() or not p.resolve().is_relative_to(base):
            p.unlink(missing_ok=True)


def extraer(rutas, destino, sirve):
    """Extrae varios comprimidos, cada uno en su carpeta; si solo traen otros comprimidos, también esos."""
    carpetas = []
    for i, ruta in enumerate(rutas):
        c = destino / str(i) / (limpiar_nombre(ruta.stem) or "x")
        c.mkdir(parents=True)
        descomprimir(ruta, c)
        if not any(sirve(p) for p in c.rglob("*")):
            for p in [p for p in c.rglob("*") if p.suffix.lower() in COMPRIMIDOS and p.is_file()]:
                d = p.with_name(p.stem + "~")
                d.mkdir()
                descomprimir(p, d)
        carpetas.append(c)
    return carpetas


def iguales(a, b):
    return a.stat().st_size == b.stat().st_size and a.read_bytes() == b.read_bytes()


# ---------------------------------------------------------------- disco

class Gestor:
    def __init__(self, raiz):
        self.raiz = Path(raiz)
        self.select = self.raiz / "data" / "select.def"
        if not self.select.is_file():
            raise ErrorGestor(tr("No encuentro {}\n\nEl gestor tiene que estar en la carpeta de Ikemen GO.",
                                 self.select))
        self._cache, self._imagenes = {}, {}
        self.recargar()
        self.escanear()

    def recargar(self):
        self.modelo = SelectDef(self.select.read_bytes())

    def rel(self, ruta):
        return Path(ruta).relative_to(self.raiz).as_posix()

    def _leer(self, ruta):
        try:
            st = ruta.stat()
            marca = (st.st_mtime_ns, st.st_size)
            if self._cache.get(ruta, (None,))[0] != marca:
                self._cache[ruta] = (marca, leer_def(ruta.read_bytes()))
            return self._cache[ruta][1]
        except OSError:
            return {}

    def _leer_zip(self, ruta):
        """{ruta/dentro.def: contenido} de un zip, y los nombres de todo lo que trae."""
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
        corte = ruta.lower().find(".zip/")
        return self.raiz / ruta[:corte + 4] if corte >= 0 else None

    def _defs(self, carpeta, valido):
        """.def válidos de una carpeta; solo baja de nivel si arriba no hay ninguno."""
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
        return [(r, d) for r, d in self._leer_zip(ruta)[0].items() if valido(d)]

    def escanear(self):
        """Lee del disco personajes, stages y canciones."""
        self._vistos = {}  # lo consultado desde el último escaneo
        self.motif = self._leer_motif()
        self.chars_disco, self.stages_disco = [], []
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

    # ---- imágenes

    def _leer_motif(self):
        """Parrilla e iconos del screenpack activo."""
        ruta = self._leer(self.raiz / "save" / "config.ini").get("config", {}).get("motif", "") or "data/system.def"
        d = self._leer(self.raiz / ruta.replace("\\", "/"))
        si, sff = d.get("select info", {}), d.get("files", {}).get("spr", "")

        def par(k):
            n = [entero(x) for x in si.get(k, "").split(",")]
            return tuple(n) if len(n) == 2 and None not in n and n[0] >= 0 else None
        saltar = {(int(m[1]), int(m[2])) for k, v in si.items()
                  for m in [re.fullmatch(r"cell\.(\d+)-(\d+)\.skip", k)] if m and v.strip() == "1"}
        filas, columnas = max(1, entero(si.get("rows")) or 2), max(1, entero(si.get("columns")) or 5)
        if len([c for c in saltar if c[0] < columnas and c[1] < filas]) >= filas * columnas:
            saltar = set()
        return {"filas": filas, "columnas": columnas, "saltar": saltar,
                "retrato": par("portrait.spr") or (9000, 0),
                "vista": par("stage.portrait.spr") or (9000, 1),
                "fondo": self._sprite(ruta, sff, (par("cell.bg.spr"),)) if par("cell.bg.spr") else None,
                "azar": self._sprite(ruta, sff, (par("cell.random.spr"),)) if par("cell.random.spr") else None}

    def _sprite(self, ruta_def, nombre, pedidos, fondo=False):
        """PNG de un sprite del .sff al que apunta un .def, o None."""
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
        """Retrato de un personaje o miniatura de un stage."""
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
        """Ruta del .sff de un stage suelto (no en zip), o None."""
        nombre = d.get("bgdef", {}).get("spr", "").strip('" ').replace("\\", "/")
        if not nombre or self._zip_de(ruta):
            return None
        return next((p for b in (ruta.rsplit("/", 1)[0], "", "data")
                     for p in [self.raiz / b / nombre] if p.is_file()), None)

    def vista_previa(self, ruta, d):
        """(ancho, alto, RGB) compuesto con las capas del stage, o None si no se puede."""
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
        """[(ruta, .def)] de los stages sueltos cuyo .sff no trae la miniatura que pide el screenpack."""
        res, vistos = [], set()
        for ruta, d in self.stages_disco:
            p = self._sff_de(ruta, d)
            if p and p.resolve() not in vistos and not self._sprite(ruta, d["bgdef"]["spr"], (self.motif["vista"],)):
                vistos.add(p.resolve())
                res.append((ruta, d))
        return res

    def guardar_vistas(self, elegidos):
        """Mete la vista previa en el .sff de cada stage; todos o ninguno."""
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
        """Rutas relativas (normalizadas) que puede designar una entrada."""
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
        """(ruta, contenido) del .def de una entrada, o (None, {}) si no existe."""
        if (decl, base) not in self._vistos:
            self._vistos[decl, base] = self._localizar(decl, base)
        return self._vistos[decl, base]

    def _localizar(self, decl, base):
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
        """Archivos imprescindibles que no están. Si falta alguno, el juego ni arranca."""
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
        """Aviso sobre una entrada que ya está en select.def, o ''."""
        if entrada.especial:
            return ""
        k = ("problema", entrada.decl, seccion)
        if k not in self._vistos:
            self._vistos[k] = self._problema(entrada, seccion)
        return self._vistos[k]

    def _problema(self, entrada, seccion):
        ruta, d = self.localizar(entrada.decl, "chars/" if seccion == "characters" else "stages/")
        if not ruta:
            return tr("no existe en el disco")
        falta = self.falta(ruta, d)
        return tr("falta {}", ', '.join(falta)) if falta else ""

    # ---- lo que falta en select.def

    def _cargados(self, seccion, base):
        return {r for e in self.modelo.entradas(seccion) for r in self.resolver(mostrar(e.decl), base)}

    @staticmethod
    def _es_principal(ruta):
        partes = ruta.lower().split("/")
        return partes[-1] == re.sub(r"\.zip$", "", partes[-2]) + ".def"

    def personajes_nuevos(self):
        cargados, res = self._cargados("characters", "chars/"), []
        for encontrados in self.chars_disco:
            hay_cargado = any(norm(r) in cargados for r, _ in encontrados)
            # El .def que se llama como su carpeta es el principal
            for n, (ruta, d) in enumerate(sorted(encontrados, key=lambda e: not self._es_principal(e[0]))):
                if norm(ruta) in cargados:
                    continue
                entrada = ruta[len("chars/"):]
                if self._es_principal(ruta) and not self._zip_de(ruta):
                    entrada = entrada.rsplit("/", 1)[0]
                if entrada.startswith("["):  # parecería una sección
                    entrada = "chars/" + entrada
                principal = self._es_principal(ruta) or not hay_cargado and n == 0
                res.append({"ruta": ruta, "entrada": entrada, "autor": info(d, "author"),
                            "nombre": titulo(d, Path(ruta).stem), "nota": "" if principal else "variante",
                            "falta": self.falta(ruta, d)})
        return res

    def stages_nuevos(self):
        cargados = self._cargados("extrastages", "stages/")
        por_personaje = {r for e in self.modelo.entradas("characters") if e.activa
                         and e.leer("includestage") != "0"
                         for s in e.stages() for r in self.resolver(s, "stages/")}
        return [{"ruta": r, "entrada": r, "autor": info(d, "author"), "nombre": titulo(d, Path(r).stem),
                 "nota": tr("ya sale por un personaje") if norm(r) in por_personaje else "",
                 "falta": self.falta(r, d)}
                for r, d in self.stages_disco if norm(r) not in cargados]

    def nuevos(self, seccion):
        return self.personajes_nuevos() if seccion == "characters" else self.stages_nuevos()

    def anadir(self, seccion, elementos):
        """Añade a la lista pendiente; no se escribe hasta guardar."""
        for e in elementos:
            if re.search(r"[,;]|\}$", e["entrada"]):
                raise ErrorGestor(tr("«{}» tiene una coma, un punto y coma o acaba en llave, y el juego no "
                                     "puede leerlo. Cambia el nombre y pulsa Actualizar.", e['entrada']))
            if e["falta"]:
                raise ErrorGestor(tr("A «{}» le falta {}. Si se añade así, el juego no arranca.",
                                     e['nombre'], ', '.join(e['falta'])))
        return self.modelo.insertar(seccion, [e["entrada"] for e in elementos])

    def tablas_order(self):
        """{modo: {order: cuántos personajes}}, como las monta el juego."""
        tablas = {}
        for e in self.rivales():
            for modo, n in e.orders().items():
                t = tablas.setdefault(modo, {})
                t[n] = t.get(n, 0) + 1
        return tablas

    def rivales(self):
        """Los personajes que el juego carga y que pueden tocar de rival."""
        return [e for e in self.modelo.entradas("characters")
                if e.activa and not e.especial and self.localizar(e.decl, "chars/")[0]]

    def poner_order(self, entradas, k, n):
        """Cambia el grupo de rivales de varios personajes; 1 es el de serie y no hace falta escribirlo."""
        for e in entradas:
            if e.repetido(k):
                raise ErrorGestor(tr("«{}» tiene {} escrito dos veces en select.def. Corrígelo a mano.",
                                     mostrar(e.decl), k))
        for e in entradas:
            if e.orders()["survival" if k == "ordersurvival" else "default"] != n:
                e.poner(k, "" if n == 1 else str(n))

    # ---- música de los stages

    def _buscar_cancion(self, valor, carpeta):
        """La canción de sound a la que apunta un valor, o None."""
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
        """Por qué el juego no puede tocar un archivo de música, o ''."""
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
        """Un valor de music= escrito como lo lee el juego, o ErrorGestor con el motivo."""
        exts = "|".join(e[1:] for e in sorted(AUDIO, key=len, reverse=True))
        m = re.match(rf"(.*\.(?:{exts}))((?:\s+-?\d+){{0,3}})$", valor.strip(), re.I)
        if re.search(r"[,;]", valor):
            raise ErrorGestor(tr("El juego no admite comas ni puntos y coma en el nombre de la canción."))
        ruta = self.localizar(decl, base)[0] or ""
        carpeta = ruta.rsplit("/", 1)[0] or "."
        c = self._buscar_cancion(m[1], carpeta) if m else None
        if m and not c and ruta and self._musica_existe(ruta, m[1]):
            c = m[1]  # está fuera de sound, por ejemplo junto al personaje
        if not c:
            raise ErrorGestor(tr("Esa canción no existe: elígela de la lista. No se aplica hasta corregirlo."))
        fallo = self._musica_fallo(ruta, c) if ruta else self.canciones_malas.get(c)
        if fallo:
            raise ErrorGestor(tr("«{}» no sonará: {}.", mostrar(c), fallo))
        return " ".join([c, *m[2].split()])

    def _musica_extra(self):
        """[(ruta del stage, su .def, valor)] de la música puesta a los stages en select.def."""
        res = []
        for e in self.modelo.entradas("extrastages"):
            ruta, d = self.localizar(e.decl, "stages/")
            for p in e.partes[1:]:
                if ruta and re.search(r"(^|\.)(bgm|bgmusic|music)$", (clave(p) or "").lower()):
                    res.append((ruta, d, p.split("=", 1)[1].strip()))
        return res

    def usos_musica(self):
        """{canción: [stages que la usan]}, en su .def o en select.def."""
        usos = {}
        pares = [(r, d, v) for r, d in self.stages_disco for k, x in d.get("music", {}).items()
                 if re.search(r"(^|\.)(bgm|bgmusic|music)$", k) for v in x.split(",")]
        for ruta, d, valor in pares + self._musica_extra():
            c = self._buscar_cancion(valor, ruta.rsplit("/", 1)[0]) if valor.strip() else None
            nombre = titulo(d, Path(ruta).stem)
            if c and nombre not in usos.setdefault(c, []):
                usos[c].append(nombre)
        return usos

    def musica_stages(self):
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
        """Por qué no sonará la música puesta (una o varias, con comas), o ''."""
        carpeta = (self.raiz / ruta_stage).parent
        for m in filter(None, (x.strip() for x in musica.split(","))):
            bases = [carpeta, self.raiz, self.raiz / "data"]
            p = next((b / s / m for b in bases for s in ("", "sound") if (b / s / m).is_file()), None)
            fallo = self.fallo_cancion(p) if p else tr("no existe")
            if fallo:
                return fallo
        return ""

    def _musica_existe(self, ruta_stage, musica):
        return self._musica_fallo(ruta_stage, musica) != tr("no existe")

    def bucle(self, ruta_stage):
        """¿Tiene puntos de bucle (en muestras) pensados para la canción anterior?"""
        m = leer_def(pausar_propia((self.raiz / ruta_stage).read_bytes(), False)).get("music", {})
        return any(m.get(k, "") not in ("", "0") for k in
                   ("bgmloopstart", "bgmloopend", "bgm.loopstart", "bgm.loopend"))

    def poner_musica(self, ruta_stage, cancion, quitar_bucle=False):
        if re.search(r"[,;#]", cancion):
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
        if nuevo != original:
            self._guardar(ruta, nuevo, tr("Música de {}: {}", ruta_stage, cancion or tr('ninguna')))

    def archivo_cancion(self, valor, ruta_stage=""):
        """El archivo de una música puesta (si son varias, la primera que exista), o None."""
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
        """La misma ruta de sound sin los caracteres que el juego no lee."""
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
        """Cambia el nombre de una canción por uno que el juego lea, y lo actualiza donde se usa."""
        nueva = self.nombre_valido(cancion)
        formas = (cancion, cancion[len("sound/"):], "../" + cancion)
        patron = b"|".join(re.escape(f.encode("utf-8", "surrogateescape")).replace(b"/", rb"[\\/]") for f in formas)
        busca = re.compile(rb"(?im)^((?:;desactivado: )?[^;\r\n]*?\b(?:bgmusic|bgm|music)[ \t]*=[ \t]*)(?:" + patron
                           + rb")(?=[ \t]*(?:[,;}\r\n]|\Z)|[ \t]+-?\d)")
        cambios = []
        for p in [self.select, *(self.raiz / r for r, _ in self.stages_disco if not self._zip_de(r))]:
            datos = p.read_bytes()
            nuevo = busca.sub(lambda m: m[1] + nueva.encode("utf-8", "surrogateescape"), datos)
            if nuevo != datos:
                cambios.append((p, nuevo))
        if self.modelo.sucio() and any(p == self.select for p, _ in cambios):
            raise ErrorGestor(tr("select.def usa esta canción y tiene cambios sin guardar. Guárdalos o descártalos antes."))
        (self.raiz / nueva).parent.mkdir(parents=True, exist_ok=True)
        os.rename(self.raiz / cancion, self.raiz / nueva)
        try:
            self._guardar_varios(cambios, tr("Cambiar el nombre de {} a {}", cancion, nueva),
                                 {"renombrado": [cancion, nueva]})
        except OSError:
            os.rename(self.raiz / nueva, self.raiz / cancion)
            raise
        return nueva

    # ---- instalar paquetes descargados

    def analizar(self, carpetas):
        """Personajes y stages que hay en unas carpetas ya extraídas, y dónde iría cada archivo."""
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
        if falta:
            nota = tr("falta {}", ", ".join(falta))
        return {"tipo": "characters", "nombre": titulo(d, p.stem), "autor": info(d, "author"),
                "destino": f"chars/{libre}", "nota": nota, "posible": not falta and nota != tr("ya lo tienes"),
                "marcar": not nota, "copiar": {f"chars/{libre}/{a.relative_to(dir_p).as_posix()}": a for a in mios}}

    def _paquete_stage(self, c, archivos, p, d, adjuntos, tomados):
        partes = p.relative_to(c).parts
        bajas = [x.lower() for x in partes[:-1]]
        sub = partes[len(bajas) - bajas[::-1].index("stages"):] if "stages" in bajas else partes[-1:]
        destino = "stages/" + "/".join(sub)
        carpeta, origen = destino.rsplit("/", 1)[0], p.parent.relative_to(c).as_posix()

        def limpia(ref):
            return (ref or "").split(",")[0].strip().strip('"').strip().replace("\\", "/")

        def buscar(ref):
            ref = os.path.normpath(ref).replace("\\", "/").lower()
            directo = os.path.normpath(f"{origen}/{ref}").replace("\\", "/").lower()
            base = ref.rsplit("/", 1)[-1]
            return archivos.get(directo) or archivos.get(ref) or next(
                (a for k, a in archivos.items() if k.endswith("/" + ref)), None) or next(
                (a for k, a in archivos.items() if k.rsplit("/", 1)[-1] == base), None)

        def lugar(ref, raices=("stages", "sound", "chars")):
            """Dónde lo buscará el juego, sin salir de sus carpetas."""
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
                if a.suffix.lower() == ".gltf":  # el modelo apunta a otros archivos suyos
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
            if a.parent == p.parent:  # todo suelto junto al stage: solo lo que nombra su .def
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
        if not nota:
            tomados.update((norm(l), a) for l, a in copiar.items())
        return {"tipo": "extrastages", "nombre": titulo(d, p.stem), "autor": info(d, "author"), "destino": destino,
                "nota": nota, "posible": not nota, "marcar": not nota, "copiar": copiar}

    def analizar_canciones(self, archivos):
        """Canciones sueltas o extraídas, listas para elegir dónde van."""
        return [{"origen": p, "nombre": limpiar_nombre(p.stem) + p.suffix.lower(), "fallo": self.fallo_cancion(p)}
                for p in archivos if p.suffix.lower() in AUDIO and p.is_file()]

    def destinos_canciones(self, items, sub):
        """[ruta final de cada canción en sound o en una subcarpeta, o None si ya está ahí]."""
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
        """Copia archivos nuevos {destino: origen}. No pisa nada; se puede deshacer."""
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
        for x in lista:
            p = self.raiz / x["archivo"]
            p.unlink(missing_ok=True)
            for c in list(p.relative_to(self.raiz).parents)[:-2]:  # carpetas que se quedan vacías
                try:
                    (self.raiz / c).rmdir()
                except OSError:
                    break

    # ---- escritura

    def _con_extra(self, modelo):
        """Stages (rutas normalizadas) que tienen música extra para todo el combate."""
        return {norm(ruta) for e in modelo.entradas("extrastages")
                for ruta in [self.localizar(e.decl, "stages/")[0]]
                if ruta and any("=" in p and (clave(p) or "").lower() in ("music", "bgmusic") and p.split("=", 1)[1].strip()
                                for p in e.partes[1:])}

    def _ajustar_propias(self):
        """[(archivo, contenido)] de los stages que cambian para que su música extra suene siempre."""
        extra, res = self._con_extra(self.modelo), []
        for ruta, _ in self.stages_disco:
            if self._zip_de(ruta):
                continue
            p = self.raiz / ruta
            datos = p.read_bytes()
            activa = pausar_propia(datos, False)
            m = leer_def(activa).get("music", {})
            callada = not (m.get("bgmusic") or m.get("bgm") or m.get("music"))
            nuevo = pausar_propia(activa, True) if callada and norm(ruta) in extra else activa
            if nuevo != datos:
                res.append((p, nuevo))
        return res

    def guardar_select(self):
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
        """Copia de seguridad del original y escritura atómica."""
        marca = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        copia = self.raiz / COPIAS / marca
        copia.mkdir(parents=True)
        (copia / "original.def").write_bytes(ruta.read_bytes())
        (copia / "info.json").write_text(json.dumps({
            "archivo": self.rel(ruta), "cambio": descripcion,
            "sha_despues": hashlib.sha256(nuevo).hexdigest()}, ensure_ascii=False, indent=1),
            encoding="utf-8")
        self._escribir(ruta, nuevo)

    def _guardar_varios(self, cambios, descripcion, extra=None):
        """Como _guardar, con varios archivos en un solo cambio que se deshace de una vez."""
        copia = self.raiz / COPIAS / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        copia.mkdir(parents=True)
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
        tmp = ruta.with_name(ruta.name + ".tmp")
        tmp.write_bytes(datos)
        os.replace(tmp, ruta)

    def ultimo_cambio(self):
        base = self.raiz / COPIAS
        for c in sorted(base.iterdir(), reverse=True) if base.is_dir() else []:
            if (c / "info.json").is_file() and not (c / "deshecho").exists():
                return c, json.loads((c / "info.json").read_text(encoding="utf-8"))
        return None, None

    def deshacer(self):
        copia, datos = self.ultimo_cambio()
        if not copia:
            raise ErrorGestor(tr("No hay ningún cambio que deshacer."))
        if "nuevos" in datos:
            for x in datos["nuevos"]:
                p = self.raiz / x["archivo"]
                if p.exists() and hashlib.sha256(p.read_bytes()).hexdigest() != x["sha"]:
                    raise ErrorGestor(tr("{} ha cambiado desde que se instaló, así que no lo borro.", x["archivo"]))
            self._quitar_nuevos(datos["nuevos"])
            (copia / "deshecho").touch()
            return datos["cambio"]
        lista = datos["varios"] if "varios" in datos else [dict(datos, copia="original.def")]
        for x in lista:
            ruta = self.raiz / x["archivo"]
            if not ruta.is_file() or hashlib.sha256(ruta.read_bytes()).hexdigest() != x["sha_despues"]:
                raise ErrorGestor(tr("{} se ha modificado después por otro lado, así que no lo toco para no "
                                     "perder esos cambios.\n\nLa copia original está en:\n{}",
                                     x['archivo'], copia / x['copia']))
        if "renombrado" in datos:
            vieja, nueva = (self.raiz / x for x in datos["renombrado"])
            if vieja.exists() or not nueva.is_file():
                raise ErrorGestor(tr("No puedo devolver su nombre a {}: la canción ya no está donde la dejé.",
                                     datos["renombrado"][0]))
            vieja.parent.mkdir(parents=True, exist_ok=True)
            os.rename(nueva, vieja)
        for x in lista:
            self._escribir(self.raiz / x["archivo"], (copia / x["copia"]).read_bytes())
        (copia / "deshecho").touch()
        return datos["cambio"]


# ---------------------------------------------------------------- escuchar canciones

class Reproductor:
    """Toca una canción con el reproductor que trae Windows (MFPlay)."""
    PARADO, SONANDO, PAUSADO = 1, 2, 3

    class _Valor(ctypes.Structure):  # PROPVARIANT
        _fields_ = [("tipo", ctypes.c_ushort), ("_", ctypes.c_ushort * 3), ("n", ctypes.c_longlong),
                    ("_2", ctypes.c_longlong)]

    def __init__(self):
        self.p = None

    def _llamar(self, n, *args):
        """Llama al método n de IMFPMediaPlayer; args: pares (tipo, valor)."""
        V = ctypes.c_void_p
        tabla = ctypes.cast(ctypes.cast(self.p, ctypes.POINTER(V))[0], ctypes.POINTER(V))
        return ctypes.WINFUNCTYPE(ctypes.c_long, V, *(t for t, _ in args))(tabla[n])(self.p, *(v for _, v in args))

    def abrir(self, ruta, volumen):
        """Empieza a tocar. Devuelve False si Windows no sabe con ese archivo."""
        self.cerrar()
        V = ctypes.c_void_p
        try:
            ctypes.WinDLL("ole32").CoInitializeEx(None, 2)
            crear = ctypes.WinDLL("mfplay").MFPCreateMediaPlayer
        except (OSError, AttributeError):  # no es Windows, o no trae el reproductor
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
        if self.p:
            self._llamar(20, (ctypes.c_float, v))

    def pausar(self, si):
        if self.p:
            self._llamar(4 if si else 3)

    def estado(self):
        e = ctypes.c_int()
        if self.p:
            self._llamar(13, (ctypes.POINTER(ctypes.c_int), ctypes.byref(e)))
        return e.value

    def _tiempo(self, n):
        v = self._Valor()
        if self.p:
            self._llamar(n, (ctypes.c_void_p, (ctypes.c_byte * 16)()),
                         (ctypes.POINTER(self._Valor), ctypes.byref(v)))
        return v.n / 1e7

    def posicion(self):
        return self._tiempo(8)

    def duracion(self):
        return self._tiempo(9)

    def ir(self, segundos):
        if self.p:
            v = self._Valor(tipo=20, n=int(segundos * 1e7))
            self._llamar(7, (ctypes.c_void_p, (ctypes.c_byte * 16)()), (ctypes.POINTER(self._Valor), ctypes.byref(v)))

    def cerrar(self):
        if self.p:
            self._llamar(38)
            self._llamar(2)
            self.p = None


# ---------------------------------------------------------------- ventana

VISIBLE = ["Visible", "Invisible, pero se puede elegir", "Oculto hasta desbloquearlo",
           "Interrogación hasta desbloquearlo"]
CAMPOS = {  # clave, rótulo, tipo
    "characters": [
        ("order", "Order: vacío = 1, 0 = no sale de rival", "numero"),
        ("ordersurvival", "Order en Supervivencia: vacío = 1, 0 = no sale", "numero"),
        ("stage", "Stage cuando es tu rival", "stages"),
        ("music", "Música cuando es tu rival", "musica"),
        ("ai", "Nivel de IA fijo, de 1 a 8", "ia"),
        ("rounds", "Rondas para ganarle", "numero"),
        ("time", "Tiempo por ronda (segundos)", "numero"),
        ("hidden", "En la pantalla de selección", "visible"),
        ("exclude", "Solo como rival, sin casilla propia", "si"),
    ],
    "extrastages": [
        ("order", "Order, para rivales sin stage fijo", "numero"),
        ("music", "Música extra, se suma a la del stage", "musica"),
    ],
}
NOMBRE_MODO = {"arcade": "Arcade", "team": "Arcade por equipos", "timeattack": "Contrarreloj",
               "survival": "Supervivencia"}


def valido(tipo, v):
    if not v:
        return True
    if tipo == "numero":
        return entero(v) is not None
    if tipo == "ia":
        return entero(v) in range(1, 9)
    return True


def leer_ajustes(raiz):
    try:
        d = json.loads((Path(raiz) / AJUSTES).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def ventana(raiz, g=None, ficha=0, sitio=None):
    """Abre la ventana; al cambiar de idioma se vuelve a crear con el mismo Gestor."""
    global idioma
    import tkinter as tk
    from tkinter import filedialog, font as tkfont, messagebox, ttk

    if sys.platform == "win32":
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass

    if g is None:
        idioma = leer_ajustes(raiz).get("idioma")
        idioma = idioma if idioma in IDIOMAS else "es"
    visible = [tr(v) for v in VISIBLE]
    root = tk.Tk()
    root.title(tr("Gestor Ikemen GO"))
    escala = root.winfo_fpixels("1i") / 96
    px = lambda n: int(n * escala)
    ancho = min(px(1190), root.winfo_screenwidth() - px(40))
    alto = min(px(880), root.winfo_screenheight() - px(100))
    root.geometry(sitio or f"{ancho}x{alto}")
    root.minsize(min(px(900), ancho), min(px(560), alto))
    ttk.Style().configure("Treeview", rowheight=px(23))
    ttk.Style().configure("Fotos.Treeview", rowheight=px(50))
    ttk.Style().configure("Nota.TLabel", foreground="#666666")
    ttk.Style().configure("Aviso.TLabel", foreground="#b00020")

    try:
        g = g or Gestor(raiz)
    except (ErrorGestor, OSError) as e:
        root.withdraw()
        messagebox.showerror(tr("Gestor Ikemen GO"), str(e))
        return

    estado = tk.StringVar()

    def intentar(accion):
        """Ejecuta algo; si falla muestra el motivo y devuelve False."""
        try:
            accion()
            return True
        except (ErrorGestor, OSError) as e:
            messagebox.showerror(tr("No se ha podido hacer"), str(e))
            return False

    def guardar_ajuste(k, v):
        g._escribir(g.raiz / AJUSTES, json.dumps({**leer_ajustes(g.raiz), k: v}).encode())

    def tabla(padre, columnas, arbol=None, **kw):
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

    pie_general = ttk.Frame(root, padding=px(8))
    pie_general.pack(side="bottom", fill="x")
    ttk.Label(pie_general, textvariable=estado).pack(side="left")

    # ---- escuchar canciones, desde cualquier ficha

    class Sonido:
        """La barra de abajo mientras suena algo."""

        def __init__(self):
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
            return (self.vol.get() / 100) ** 2  # así el oído nota el cambio parejo

        def es(self, archivo):
            return bool(archivo) and self.archivo == archivo

        def tocar(self, archivo):
            """Toca un archivo; si ya es el que suena, lo para."""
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
            if sys.platform == "win32" and messagebox.askyesno(tr("Escuchar"), tr(
                    "Windows no sabe tocar «{}» aquí dentro. ¿Abrirla con tu programa de música?", archivo.name)):
                intentar(lambda: os.startfile(archivo))

        def cambio(self):
            self.b.config(text="▶" if self.r.estado() == Reproductor.PAUSADO else "❚❚")
            for a in self.avisar:
                a()

        def mirar(self, vez):
            """Mueve el reloj y se da cuenta de cuándo acaba."""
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
            t = lambda x: f"{int(x) // 60}:{int(x) % 60:02}"
            self.reloj.config(text=f"{t(self.pos.get())} / {t(dur)}")
            root.after(200, lambda: self.mirar(vez))

        def pausa(self):
            self.r.pausar(self.r.estado() != Reproductor.PAUSADO)
            root.after(60, self.cambio)

        def saltar(self, ev):
            self.tirando = True
            margen = px(8)
            f = (ev.x - margen) / max(1, self.linea.winfo_width() - 2 * margen)
            self.pos.set(min(1, max(0, f)) * float(self.linea.cget("to")))
            return "break"

        def soltar(self, _):
            self.r.ir(self.pos.get())
            root.after(250, lambda: setattr(self, "tirando", False))
            return "break"

        def parar(self):
            sonaba, self.archivo = self.archivo, None
            self.r.cerrar()
            self.marco.pack_forget()
            if sonaba:
                self.cambio()

    def boton_oir(padre, archivo):
        """Botón ▶ / ■ para la canción que devuelva archivo()."""
        b = ttk.Button(padre, width=3, command=lambda: sonido.tocar(archivo()))

        def poner():
            a = archivo()
            b.config(text="■" if sonido.es(a) else "▶")
            b.state(["!disabled" if a else "disabled"])
        sonido.avisar.append(poner)
        b.poner = poner
        poner()
        return b

    def con_nombre_valido(cancion, malos=r"[,;#]"):
        """Si el juego no puede leer ese nombre, ofrece arreglarlo. Devuelve el que vale, o None."""
        if not re.search(malos, cancion):
            return cancion
        if cancion not in g.canciones or not messagebox.askyesno(tr("Arreglar el nombre"), tr(
                "El juego no puede leer comas, puntos y coma ni almohadillas en el nombre de una canción:\n\n{}\n\n"
                "¿Cambiar el nombre del archivo a este?\n\n{}", cancion, g.nombre_valido(cancion))):
            return None
        sonido.parar()  # mientras suena, Windows no deja cambiarle el nombre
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

    # ---- lista de lo que falta por cargar

    class Lista:
        def __init__(self, padre, boton, vacio, premarcar, al_anadir):
            self.vacio, self.premarcar = vacio, premarcar
            self.items, self.marcas = [], {}
            f = self.marco = ttk.Frame(padre)
            cab = ttk.Frame(f)
            cab.pack(fill="x", pady=(px(6), px(4)))
            self.aviso = ttk.Label(cab)
            self.aviso.pack(side="left")
            self.boton = ttk.Button(cab, text=boton, command=lambda: al_anadir(self.marcados()))
            self.boton.pack(side="right")
            ttk.Button(cab, text=tr("Desmarcar todos"), command=lambda: self.todos(False)).pack(side="right", padx=px(6))
            ttk.Button(cab, text=tr("Marcar todos"), command=lambda: self.todos(True)).pack(side="right")
            ttk.Button(cab, text=tr("Instalar desde archivo…"), command=instalar_paquetes).pack(
                side="right", padx=px(6))
            m, self.t = tabla(f, [("x", "", 34, False), ("n", tr("Nombre"), 260, True), ("a", tr("Autor"), 160, True),
                                  ("e", tr("Se añadirá como"), 380, True)], height=3)
            m.pack(fill="both", expand=True)
            self.t.bind("<Button-1>", self.clic)
            self.t.bind("<space>", lambda e: self.alternar(self.t.selection()))

        def cargar(self, items):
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
            for i, v in self.marcas.items():
                self.t.set(i, "x", "✕" if self.items[int(i)]["falta"] else "☑" if v else "☐")
            self.boton.state(["!disabled" if any(self.marcas.values()) else "disabled"])

        def alternar(self, ids):
            for i in ids:
                self.marcas[i] = not self.marcas[i] and not self.items[int(i)]["falta"]
            self.pintar()

        def clic(self, ev):
            fila = self.t.identify_row(ev.y)
            if fila:
                self.alternar([fila])

        def todos(self, valor):
            # Lo que lleva nota (variantes, etc.) se marca solo a mano
            self.marcas = {i: valor and not self.items[int(i)]["nota"] and not self.items[int(i)]["falta"]
                           for i in self.marcas}
            self.pintar()

        def marcar(self, destinos):
            """Deja marcado lo recién instalado (las variantes, no)."""
            for i, e in enumerate(self.items):
                if any(norm(e["ruta"] + "/").startswith(norm(x + "/")) for x in destinos):
                    self.marcas[str(i)] = not e["falta"] and not e["nota"]
                    self.t.see(str(i))
            self.pintar()

        def marcados(self):
            return [e for i, e in enumerate(self.items) if self.marcas[str(i)]]

    # ---- formulario de una o varias entradas

    class Formulario:
        def __init__(self, padre, seccion, al_cambiar):
            self.seccion, self.al_cambiar = seccion, al_cambiar
            self.entradas, self.cargando, self.malos = [], False, set()
            self.claves = {c[0] for c in CAMPOS[seccion]}
            self.base = "chars/" if seccion == "characters" else "stages/"
            f = self.marco = ttk.Frame(padre, padding=(px(10), 0, 0, 0), width=px(310))
            f.pack_propagate(False)  # ancho fijo aunque haya textos largos
            pers = seccion == "characters"
            self.caja = (px(100), px(104)) if pers else (px(296), px(130))
            cab = ttk.Frame(f, height=px(106)) if pers else f
            if pers:  # alto fijo: los campos no bailan al cambiar de personaje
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
            if not pers:
                ttk.Label(f, text=tr("Música del stage (en su .def, se guarda al elegirla)")).pack(anchor="w")
                fila = ttk.Frame(f)
                fila.pack(fill="x")
                self.propia = ttk.Combobox(fila, state="readonly")
                boton_oir(fila, lambda: self.sonido_de(self.propia.get())).pack(side="right", padx=(px(4), 0))
                self.propia.pack(side="left", fill="x", expand=True)
                self.propia.bind("<<ComboboxSelected>>", self.poner_propia)
                self.propia.bind("<MouseWheel>", lambda e: "break")  # que la rueda no cambie la canción
            self.vars, self.widgets, self.combos = {}, {}, []
            f0 = f
            for k, rotulo, tipo in CAMPOS[seccion] + [("otros", tr("Otros parámetros, separados por comas"), "otros")]:
                v, f = tk.StringVar(), f0
                self.vars[k] = v
                if tipo == "si":
                    w = ttk.Checkbutton(f, text=tr(rotulo), variable=v, onvalue="1", offvalue="")
                else:
                    ttk.Label(f, text=tr(rotulo)).pack(anchor="w", pady=(px(5), 0))
                    if tipo == "stages":
                        w = ttk.Button(f, textvariable=v, command=self.elegir_stages)
                    elif tipo == "ia":
                        w = ttk.Combobox(f, textvariable=v, values=["", *"12345678"])
                    elif tipo == "visible":
                        w = ttk.Combobox(f, textvariable=v, values=visible, state="readonly")
                    elif tipo == "musica":
                        f = ttk.Frame(f0)
                        f.pack(fill="x")
                        boton_oir(f, lambda v=v: self.sonido_de(v.get())).pack(side="right", padx=(px(4), 0))
                        w = ttk.Combobox(f, textvariable=v)
                        w.bind("<<ComboboxSelected>>", lambda e, v=v: self.arreglar(v))
                        w.bind("<MouseWheel>", lambda e: "break")
                        self.combos.append(w)
                    else:
                        w = ttk.Entry(f, textvariable=v)
                w.pack(fill="x", pady=(px(6) if tipo == "si" else 0, 0))
                self.widgets[k] = w
                if tipo != "stages":
                    v.trace_add("write", lambda *_, k=k, tipo=tipo: self.cambio(k, tipo))
            f = f0
            self.error = ttk.Label(f, style="Aviso.TLabel", wraplength=px(290))
            self.error.pack(anchor="w", pady=(px(6), 0))

        def sonido_de(self, valor):
            """El archivo que hay detrás de una casilla de música, o None."""
            if not valor or valor == self.SIN or not self.entradas:
                return None
            ruta = g.localizar(self.entradas[0].decl, self.base)[0] or ""
            return g.archivo_cancion(re.sub(r"(\.\w+)(\s+-?\d+)+$", r"\1", valor.strip()), ruta)

        def arreglar(self, v):
            """Al elegir una canción con un nombre que no vale para select.def, ofrece cambiarlo."""
            nueva = con_nombre_valido(v.get(), r"[,;]")
            if nueva and nueva != v.get():
                for c in self.combos:
                    c.config(values=["", *g.canciones_bien])
                v.set(nueva)
                pintar_musica()

        @staticmethod
        def _resumen(rutas):
            nombres = [Path(mostrar(r)).stem for r in rutas]
            return ", ".join(nombres[:2]) + (tr(" y {} más", len(nombres) - 2) if len(nombres) > 2 else "") or tr("Al azar")

        def _leer(self, e, k):
            if k == "otros":
                return e.otros(self.claves)
            if k == "stage":
                return self._resumen(e.stages())
            v = mostrar(e.leer(k) or "")
            if k == "hidden":
                n = entero(v) or 0
                return visible[n] if 0 <= n < 4 else v
            if k == "exclude":
                return "1" if v == "1" else ""
            return v

        def cargar(self, entradas, nombre, nota):
            self.entradas, self.cargando, self.malos = entradas, True, set()
            self.nombre.config(text=nombre)
            self.nota.config(text=nota)
            self.error.config(text="")
            png = None
            if len(entradas) == 1:
                pers = self.seccion == "characters"
                png = g.imagen(entradas[0].decl, "chars/" if pers else "stages/", ((9000, 1), (9000, 0)), not pers)
            self.imagen.config(image=foto(png, *self.caja) or "")
            for c in self.combos:
                c.config(values=["", *g.canciones_bien])
            for k, w in self.widgets.items():
                valores = {self._leer(e, k) for e in entradas}
                self.vars[k].set(valores.pop() if len(valores) == 1 else "")
                if k == "stage" and len(entradas) > 1 and valores:
                    self.vars[k].set(tr("(varios)"))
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
                ruta, d = g.localizar(entradas[0].decl, self.base) if len(entradas) == 1 else (None, {})
                self.ruta = ruta if ruta and not g._zip_de(ruta) else None
                m = d.get("music", {}) if ruta else {}
                self.propia.config(values=[self.SIN, *g.canciones_bien])
                self.propia.set(mostrar(m.get("bgmusic") or m.get("bgm") or "") or (self.SIN if self.ruta else ""))
                self.propia.state(["!disabled" if self.ruta else "disabled"])
                fallo = self.ruta and g._musica_fallo(ruta, m.get("bgmusic") or m.get("bgm") or "")
                if fallo:
                    self.error.config(text=tr("La música del stage no sonará: {}.", fallo))
            self.cargando = False
            sonido.cambio()

        SIN = tr("(sin música)")

        def poner_propia(self, _):
            v = self.propia.get()
            self.propia.selection_clear()
            musica_en_def(self.ruta, "" if v == self.SIN else v)

        def cambio(self, k, tipo):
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
            if tipo == "visible":
                v = str(visible.index(v) or "") if v in visible else v
            for i, e in enumerate(self.entradas):
                if tipo == "otros":
                    e.poner_otros(v, self.claves)
                else:
                    e.poner(k, valores[i] if valores else v)
            self.al_cambiar()

        def elegir_stages(self):
            """Galería con la imagen de cada stage para marcar los del rival."""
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
            ttk.Label(d, text=tr("Pulsa para marcar uno o varios. Con varios sale uno al azar; sin ninguno, cualquiera."),
                      padding=px(8)).pack(anchor="w")
            pie = ttk.Frame(d, padding=px(8))
            pie.pack(side="bottom", fill="x")
            cuenta = ttk.Label(pie)
            cuenta.pack(side="left")

            def contar():
                n = sum(gal.marcas.values())
                cuenta.config(text=tr("Ninguno: saldrá cualquiera") if not n else tr("1 marcado") if n == 1 else
                              tr("{} marcados", n))
            gal = Galeria(d, [n for _, n in todos], contar)
            for i, (r, _) in enumerate(todos):
                gal.marcar(i, norm(r) in actuales)

            # Solo cambia cómo se ven: lo que se guarda es lo mismo con los dos órdenes
            puestos = {}
            for e in g.modelo.entradas("extrastages"):
                ruta = g.localizar(e.decl, "stages/")[0] if e.activa and not e.especial else None
                if ruta:
                    puestos.setdefault(norm(ruta), len(puestos))

            def por_nombre(i):
                return [(not x.isdigit(), int(x) if x.isdigit() else 0, x)
                        for x in re.split(r"(\d+)", todos[i][1].casefold()) if x]

            def ordenar(recordar=False):
                def puesto(i):  # los que no están en el juego, al final
                    return puestos.get(norm(todos[i][0]), len(puestos)) if orden.get() == "stages" else 0
                gal.ordenar(sorted(range(len(todos)), key=lambda i: (puesto(i), por_nombre(i))))
                if recordar:
                    intentar(lambda: guardar_ajuste("orden_rival", orden.get()))
            orden = tk.StringVar(d, leer_ajustes(g.raiz).get("orden_rival"))
            if orden.get() != "stages":
                orden.set("nombre")
            ttk.Label(barra, text=tr("Ordenar:")).pack(side="left", padx=(0, px(4)))
            for v, rotulo in (("nombre", tr("Por nombre")), ("stages", tr("Como en Stages"))):
                ttk.Radiobutton(barra, text=rotulo, value=v, variable=orden, style="Toolbutton",
                                command=lambda: ordenar(True)).pack(side="left", padx=(0, px(4)))
            ordenar()

            def cargar(i):
                r = todos[i][0]
                if norm(r) in perdidos:
                    gal.poner(i, None, tr("No existe en el disco"))
                else:
                    gal.poner(i, foto(g.imagen(r, "stages/", ((9000, 1), (9000, 0)), True), gal.aw, gal.ah),
                              tr("Sin imagen"))

            def aceptar():
                rutas = [r for i, (r, _) in enumerate(todos) if gal.marcas[i]]
                for e in self.entradas:
                    e.poner_stages(rutas)
                self.vars["stage"].set(self._resumen(rutas))
                d.destroy()
                self.al_cambiar()
            ttk.Button(pie, text=tr("Aceptar"), command=aceptar).pack(side="right")
            ttk.Button(pie, text=tr("Cancelar"), command=d.destroy).pack(side="right", padx=px(6))
            d.grab_set()
            marcados = [i for i, m in gal.marcas.items() if m]
            if marcados:
                gal.ver(min(marcados, key=lambda i: gal.lugar[i]))
            gal.cargar(cargar)

    class Galeria:
        """Miniaturas de stages que se marcan con un clic. Ocupa el hueco que deja libre su ventana."""

        def __init__(self, ven, nombres, al_marcar):
            self.ven, self.nombres, self.al_marcar = ven, nombres, al_marcar
            self.marcas, self.fotos, self.cola = {}, [], []
            self.lugar = list(range(len(nombres)))  # en qué puesto se ve cada uno
            self.aw, self.ah, cols = px(240), px(100), 3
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
                c.tag_bind(f"g{i}", "<Button-1>", lambda e, i=i: i in self.marcas and self.marcar(i, not self.marcas[i]))
            self.alto = px(8) + -(-len(nombres) // cols) * self.fila
            c.configure(scrollregion=(0, 0, cols * (self.aw + px(16)), self.alto))

        def marcar(self, i, si):
            self.marcas[i] = si
            self.c.itemconfig(f"m{i}", outline=Parrilla.ELEGIDO if si else Parrilla.FONDO)
            self.c.itemconfig(f"t{i}", text=("☑ " if si else "☐ ") + self.nombres[i])
            self.al_marcar()

        def poner(self, i, im, si_no):
            """Pone la imagen de una casilla o, si no hay, un texto."""
            if not im:
                self.c.itemconfig(f"e{i}", text=si_no)
                return
            self.fotos.append(im)
            x0, y0, x1, y1 = self.c.coords(f"m{i}")
            self.c.create_image((x0 + x1) // 2, (y0 + y1) // 2, image=im, tags=f"g{i}")

        def ordenar(self, orden):
            """Recoloca las casillas; orden es la lista de índices tal como deben verse."""
            for puesto, i in enumerate(orden):
                antes, self.lugar[i] = self.lugar[i], puesto
                self.c.move(f"g{i}", (puesto % self.cols - antes % self.cols) * (self.aw + px(16)),
                            (puesto // self.cols - antes // self.cols) * self.fila)
            self.c.yview_moveto(0)

        def ver(self, i):
            self.ven.update_idletasks()
            self.c.yview_moveto((self.lugar[i] // self.cols * self.fila) / max(1, self.alto))

        def cargar(self, accion, al_acabar=None):
            """Llama a accion(i) poco a poco, empezando por lo que está a la vista."""
            self.cola = list(range(len(self.nombres)))

            def siguiente():
                if not self.ven.winfo_exists():
                    return
                if self.cola:
                    y, alto = self.c.canvasy(0), self.c.winfo_height()
                    i = next((i for i in self.cola if y - self.fila < self.lugar[i] // self.cols * self.fila < y + alto),
                             self.cola[0])
                    self.cola.remove(i)
                    accion(i)
                    self.ven.after(5, siguiente)
                elif al_acabar:
                    al_acabar()
            self.ven.after(20, siguiente)

    # ---- parrilla de personajes, como en el screenpack

    def escalar(png, ancho, alto):
        """PhotoImage lo más grande posible dentro de ancho x alto."""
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
        """PhotoImage de ancho x alto exactos, recortando lo que sobre por los lados."""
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
        return g.imagen(decl, "stages/", (g.motif["vista"], (9000, 1), (9000, 0)), True)

    class Iconos:
        """Imágenes que se leen poco a poco, para no bloquear la ventana."""

        def __init__(self, leer, al_leer):
            self.leer, self.al_leer = leer, al_leer
            self.iconos, self.cola = {}, []

        def pedir(self, k):
            if k not in self.iconos:
                self.iconos[k] = None
                if not self.cola:
                    root.after(1, self.leer_iconos)
                self.cola.append(k)
            return self.iconos[k]

        def leer_iconos(self):
            fin = time.monotonic() + 0.15
            while self.cola and time.monotonic() < fin:
                k = self.cola.pop(0)
                self.iconos[k] = self.leer(k)
            if self.cola:
                root.after(5, self.leer_iconos)
            self.al_leer()

        def olvidar(self):
            self.iconos.clear()
            self.cola.clear()

    MINI = px(104), px(44)
    sin_foto = tk.PhotoImage(width=MINI[0], height=MINI[1])
    letra, letra_b = tkfont.Font(family="Segoe UI", size=8), tkfont.Font(family="Segoe UI", size=9, weight="bold")
    CARTA = px(186), px(78), px(116)  # ancho, alto de la imagen, alto total

    def cortar(s, ancho, fuente):
        if fuente.measure(s) <= ancho:
            return s
        while s and fuente.measure(s + "…") > ancho:
            s = s[:-1]
        return s.rstrip() + "…"

    def carta(c, x, y, im, nombre, cancion, fallo="", num="", suena=None):
        """Dibuja un stage: su imagen, su nombre y su música. suena: None si no hay nada que escuchar."""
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
            c.create_oval(bx - r_, by - r_, bx + r_, by + r_, fill="#1a73e8" if suena else Parrilla.FONDO, outline="white")
            c.create_text(bx, by, text="■" if suena else "▶", fill="white", font=letra)

    def en_altavoz(dx, dy):
        """¿Ese punto de la tarjeta es su botón de escuchar?"""
        return CARTA[0] - px(31) <= dx <= CARTA[0] - px(3) and px(3) <= dy <= px(31)

    def musica_de(ruta, d):
        """(música propia de un stage, por qué no suena, su archivo)."""
        m = d.get("music", {})
        v = m.get("bgmusic") or m.get("bgm") or ""
        fallo = g._musica_fallo(ruta, v) if ruta and v else ""
        return v, fallo, None if fallo or not v else g.archivo_cancion(v, ruta)

    class Parrilla(Iconos):
        FONDO, ELEGIDO, PADRE = "#1b2430", "#ffd23f", "#8ab4f8"

        def __init__(self, padre, editor):
            self.ed, self.celdas, self.arrastre, self.destino = editor, {}, None, None
            super().__init__(self.leer_icono, self.dibujar)
            self.fuera = []
            mot, self.sec = g.motif, editor.seccion
            self.pers = self.sec == "characters"
            if self.pers:
                self.w = self.h = max(px(28), min(px(64), px(765) // mot["columnas"]))
            else:  # imagen apaisada y nombre debajo
                self.w, _, self.h = CARTA
            self.alto_im = self.h if self.pers else CARTA[1]
            self.cols = mot["columnas"] if self.pers else 4
            self.pw, self.ph = self.w + px(1 if self.pers else 10), self.h + px(1 if self.pers else 10)
            self.margen = px(24 if self.pers else 10)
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
            bx = ttk.Scrollbar(cuerpo, command=self.c.xview, orient="horizontal")
            self.c.configure(yscrollcommand=b.set, xscrollcommand=bx.set)
            b.pack(side="right", fill="y")
            if self.pers and self.margen + self.pw * self.cols > px(825):
                bx.pack(side="bottom", fill="x")
            self.c.pack(side="left", fill="both", expand=True)
            self.casilla = foto(mot["fondo"], self.w, self.h) if self.pers else None
            self.azar = foto(mot["azar"], self.h * 3 // 4, self.h * 3 // 4)
            if not self.pers:
                self.c.bind("<Configure>", self.ajustar)
            self.fantasma = tk.Label(root, bd=px(2), relief="solid", bg=self.FONDO, fg="white")

        def lienzo(self, padre, alto):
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
            """Los stages ocupan las columnas que quepan."""
            cols = max(1, (ev.width - self.margen) // self.pw)
            if cols != self.cols:
                self.cols = cols
                self.dibujar()

        def icono(self, e):
            if e.especial:
                return self.azar if e.decl.lower() == "randomselect" else None
            return self.pedir(e.decl)

        def leer_icono(self, decl):
            if self.pers:
                return foto(g.imagen(decl, "chars/", (g.motif["retrato"], (9000, 0))), self.w, self.alto_im)
            return cubrir(vista_stage(decl), self.w, self.alto_im)

        # -- dibujo

        def celda(self, c, x, y, nodo, elegidos):
            """Dibuja una casilla; nodo es None si está vacía."""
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
                if not dentro:  # slot vacío, escrito a mano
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
            for n in self.ed.elegidos():
                if isinstance(n, Slot):
                    return n
                padre = self.ed.t.parent(str(id(n)))
                if padre:
                    return self.ed.por_id[padre]
            return None

        def dibujar(self):
            if self.ed.vista.get() != "Parrilla":
                return  # no se ve: ni se pinta ni se leen imágenes
            mot, elegidos = g.motif, {id(n) for n in self.ed.elegidos()}
            self.celdas, self.canciones = {c: [] for c in (self.c, self.c_slot, self.c_fuera)}, {}
            for c in self.celdas:
                c.delete("all")
            nodos = [n for n in g.modelo.visibles(self.sec)]
            self.dentro = [n for n in nodos if self.ed.ocupa(n)]
            fuera = [n for n in nodos if not self.ed.ocupa(n)]
            quedan, i, cols = list(self.dentro), 0, self.cols
            # Los stages son una lista sin límite: no hay casillas vacías
            caben = mot["filas"] * cols if self.pers else 0
            self.donde = {}
            while i < caben or quedan:
                fila, col = divmod(i, cols)
                y = fila * self.ph + (px(24) if i >= caben and self.pers else 0)
                if col == 0 and self.pers:
                    self.c.create_text(self.margen // 2, y + self.h // 2, text=str(fila + 1), fill="#9fb0c3",
                                       font=("Segoe UI", 8))
                    if i == caben:
                        self.c.create_text(self.margen, y - px(12), anchor="w", fill="#ff8a95", font=("Segoe UI", 9),
                                           text=tr("No caben en la parrilla de tu screenpack y no saldrán:"))
                if not self.pers or (col, fila) not in mot["saltar"]:
                    nodo = quedan.pop(0) if quedan else None
                    if nodo is not None:
                        self.donde[id(nodo)] = (fila + 1, col + 1) if self.pers else (i + 1,)
                    self.celda(self.c, self.margen + col * self.pw, y, nodo, elegidos)
                i += 1
            slot = self.slot_elegido()
            if not self.pers and bool(slot) != bool(self.c_slot.winfo_manager()):  # deja más sitio a las imágenes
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

        def ver(self, nodo):
            """Desplaza la parrilla hasta una casilla."""
            for x, y, n in self.celdas.get(self.c, []):
                if n is nodo or isinstance(n, Slot) and any(h is nodo for h in n.entradas()):
                    alto = float(self.c.cget("scrollregion").split()[3])
                    arriba = self.c.canvasy(0)
                    if y < arriba or y + self.h > arriba + self.c.winfo_height():
                        self.c.yview_moveto(max(0, y - self.ph) / alto)

        # -- ratón

        def bajo(self, ev):
            """(lienzo, nodo o None, fracción horizontal dentro de la casilla) bajo el puntero."""
            for c, celdas in self.celdas.items():
                x, y = ev.x_root - c.winfo_rootx(), ev.y_root - c.winfo_rooty()
                if c.winfo_ismapped() and 0 <= x < c.winfo_width() and 0 <= y < c.winfo_height():
                    x, y = c.canvasx(x), c.canvasy(y)
                    for cx, cy, nodo in celdas:
                        if cx <= x < cx + self.pw and cy <= y < cy + self.ph:
                            return c, nodo, (x - cx) / self.pw, (cx, cy)
            return None, None, 0, None

        def nombre(self, n):
            if isinstance(n, Slot):
                return tr("el slot de ") + ", ".join(self.nombre(h) for h in n.entradas())
            if n.especial:
                return tr("Al azar") if n.decl.lower() == "randomselect" else n.decl
            return f"{titulo(g.localizar(n.decl, self.ed.base)[1], mostrar(n.decl))} [{mostrar(n.decl)}]"

        def pasar(self, ev):
            _, n, _, _ = self.bajo(ev)
            if n is None:
                self.info.config(text=self.AYUDA)
                return
            s = self.nombre(n)
            if id(n) in self.donde:
                s = (tr("Fila {}, columna {}: ") if self.pers else tr("Casilla {}: ")).format(*self.donde[id(n)]) + s
            if isinstance(n, Entrada) and not n.especial:
                mal = g.problema(n, self.sec)
                s += f", order {mostrar(n.leer('order') or '1')}" + (tr(". Ojo: {}", mal) if mal else "")
            self.info.config(text=s)

        def coger(self, ev):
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
                                   "despues": tr("Soltar después de ")}[donde] + self.nombre(otro)).replace(" de el ", " del "))

        def calcular(self, nodo, ev):
            c, otro, f, caja = self.bajo(ev)
            if c not in (self.c, self.c_slot) or c is None:
                return None
            if otro is None:  # casilla vacía: al final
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
        """Stages con su imagen y su música; comparte la selección con una lista."""

        def __init__(self, padre, t):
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
            c = self.c
            if not self.marco.winfo_manager():
                return  # no se ve: ni se pinta ni se leen imágenes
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
            c.configure(scrollregion=(0, 0, 1, hueco + -(-len(self.stages) // self.cols) * (h + hueco)))

        def clic(self, ev):
            px_, py_ = self.c.canvasx(ev.x), self.c.canvasy(ev.y)
            for i, (x, y, archivo) in enumerate(self.celdas):
                if 0 <= px_ - x < CARTA[0] and 0 <= py_ - y < CARTA[2]:
                    if archivo and en_altavoz(px_ - x, py_ - y):
                        sonido.tocar(archivo)
                    else:
                        self.t.selection_set(str(i))
                        self.t.see(str(i))

        def ver(self, i):
            if self.celdas:
                self.c.update_idletasks()
                alto = float(self.c.cget("scrollregion").split()[3])
                y, arriba = self.celdas[i][1], self.c.canvasy(0)
                if y < arriba or y + CARTA[2] > arriba + self.c.winfo_height():
                    self.c.yview_moveto(max(0, y - px(10)) / alto)

    # ---- ficha con lo que está en el juego y lo que falta

    class Editor:
        def __init__(self, seccion, rotulo, boton, vacio, premarcar, al_anadir):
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
            vistas = ("Parrilla", "Lista")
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

        # -- pintar

        def cambiar_vista(self, lista, recordar=False):
            """Parrilla y lista comparten selección: la parrilla usa la de la lista."""
            en_parrilla = self.vista.get() == "Parrilla"
            (lista if en_parrilla else self.parrilla.marco).pack_forget()
            (self.parrilla.marco if en_parrilla else lista).pack(fill="both", expand=True)
            if recordar:
                intentar(lambda: guardar_ajuste("vista_" + self.seccion, self.vista.get()))
                self.repasar()

        @staticmethod
        def ocupa(n):
            return n.activa and not (isinstance(n, Entrada) and n.leer("exclude") == "1")

        def _fila(self, n, casilla):
            fila = self._textos(n, casilla)
            if self.minis:
                e = n if isinstance(n, Entrada) else next(iter(n.entradas()), None)
                fila["image"] = (e and not e.especial and self.vista.get() == "Lista" and self.minis.pedir(e.decl)
                                 or sin_foto)
                fila["text"] = "  " + fila["text"]
            return fila

        def _textos(self, n, casilla):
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
            casilla = 0
            for n in g.modelo.visibles(self.seccion):
                ocupa = self.ocupa(n)
                casilla += ocupa
                yield "", n, self._fila(n, str(casilla) if ocupa else "—")
                if isinstance(n, Slot):
                    for h in n.entradas():
                        yield str(id(n)), h, self._fila(h, "")

        def repasar(self):
            """Actualiza los textos sin tocar la selección."""
            for _, n, fila in self._filas():
                self.t.item(str(id(n)), **fila)
            if self.parrilla:
                self.parrilla.dibujar()

        def pintar(self, elegir=None):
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
            return [self.por_id[i] for i in self.t.selection() if i in self.por_id]

        def seleccion(self):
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

        # -- cambios

        def cambiado(self):
            self.repasar()
            actualizar_pie()

        def estructura(self, accion, elegir=None):
            if intentar(accion):
                self.pintar(elegir)
                actualizar_pie()

        def desplazar(self, paso):
            self.estructura(lambda: g.modelo.desplazar(self.seccion, self.elegidos(), paso))

        def agrupar(self):
            hecho = []
            if intentar(lambda: hecho.append(g.modelo.agrupar(self.seccion, self.elegidos()))):
                self.pintar(hecho)
                actualizar_pie()

        def separar(self):
            sel = [e for n in self.elegidos() for e in (n.entradas() if isinstance(n, Slot) else [n])]
            self.estructura(lambda: g.modelo.separar(self.seccion, self.elegidos()), sel)

        def activar(self):
            sel = self.elegidos()
            activa = not any(n.activa for n in sel)
            self.estructura(lambda: g.modelo.activar(self.seccion, sel, activa))
            if activa:
                actualizar_pie()

        # -- arrastrar

        def coger(self, ev):
            fila = self.t.identify_row(ev.y)
            simple = not ev.state & 0x5  # sin Mayús ni Ctrl
            en_flecha = "indicator" in self.t.identify_element(ev.x, ev.y)
            self.arrastre = (fila, ev.y) if fila and simple and not en_flecha else None
            self.destino = None

        def arrastrar(self, ev):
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
            if self.destino and self.t.exists(self.destino[0]):
                fila = self.destino[0]
                self.t.item(fila, tags=[x for x in self.t.item(fila, "tags") if x != "destino"])
            self.destino = destino
            if destino:
                self.t.item(destino[0], tags=[*self.t.item(destino[0], "tags"), "destino"])

        def soltar(self, ev):
            if self.arrastre and self.destino:
                nodo = self.por_id[self.arrastre[0]]
                fila, donde = self.destino
                self.marcar(None)
                destino = self.por_id[fila]
                self.estructura(lambda: g.modelo.mover(self.seccion, nodo, destino, donde), [nodo])
            self.arrastre = None

    # ---- instalar desde archivos

    def esperando(mensaje, accion):
        """Hace algo largo sin congelar la ventana y devuelve (bien, resultado)."""
        d = tk.Toplevel(root)
        d.title(tr("Gestor Ikemen GO"))
        d.transient(root)
        d.geometry(f"+{root.winfo_rootx() + px(360)}+{root.winfo_rooty() + px(240)}")
        ttk.Label(d, text=mensaje, padding=px(16)).pack()
        b = ttk.Progressbar(d, mode="indeterminate", length=px(260))
        b.pack(padx=px(16), pady=(0, px(16)))
        b.start(20)
        d.protocol("WM_DELETE_WINDOW", lambda: None)
        d.grab_set()
        res = []

        def hilo():
            try:
                res.append((True, accion()))
            except (ErrorGestor, OSError) as e:
                res.append((False, str(e)))
            except Exception as e:  # que la ventana de espera no se quede abierta para siempre
                res.append((False, f"{type(e).__name__}: {e}"))
        t = threading.Thread(target=hilo, daemon=True)
        t.start()

        def mirar():
            if t.is_alive():
                d.after(50, mirar)
            else:
                d.destroy()
        d.after(50, mirar)
        root.wait_window(d)
        bien, r = res[0]
        if not bien:
            messagebox.showerror(tr("No se ha podido hacer"), r)
        return bien, r

    def elegir_de_lista(rotulo, aviso, columnas, filas, boton, al_aceptar, extra=None):
        """Diálogo con una lista para marcar. filas: [(valores, marcada, se puede)]."""
        d = tk.Toplevel(root)
        d.title(rotulo)
        d.transient(root)
        d.geometry(f"{px(1040)}x{px(460)}+{root.winfo_rootx() + px(60)}+{root.winfo_rooty() + px(60)}")
        ttk.Label(d, text=aviso, padding=px(8)).pack(anchor="w")
        pie_d = ttk.Frame(d, padding=px(8))
        pie_d.pack(side="bottom", fill="x")
        m, t = tabla(d, [("x", "", 34, False), *columnas])
        m.pack(fill="both", expand=True, padx=px(8))
        marcas = {str(i): marcada and puede for i, (_, marcada, puede) in enumerate(filas)}
        for i, (valores, _, puede) in enumerate(filas):
            t.insert("", "end", iid=str(i), values=("", *valores), tags=() if puede else ("gris",))

        def pintar():
            for i, v in marcas.items():
                t.set(i, "x", "✕" if not filas[int(i)][2] else "☑" if v else "☐")
            b_ok.config(text=f"{boton} ({sum(marcas.values())})")
            b_ok.state(["!disabled" if any(marcas.values()) else "disabled"])

        def alternar(ids):
            for i in ids:
                marcas[i] = not marcas[i] and filas[int(i)][2]
            pintar()
        t.bind("<Button-1>", lambda e: t.identify_row(e.y) and alternar([t.identify_row(e.y)]))
        t.bind("<space>", lambda e: alternar(t.selection()))

        def terminar():
            if al_aceptar([int(i) for i, v in marcas.items() if v]):
                d.destroy()
            else:
                d.grab_set()
        b_ok = ttk.Button(pie_d, command=lambda: terminar())
        b_ok.pack(side="right")
        ttk.Button(pie_d, text=tr("Cancelar"), command=d.destroy).pack(side="right", padx=px(6))
        pintar()
        if extra:
            extra(pie_d, t)
        d.grab_set()
        root.wait_window(d)

    def instalar_paquetes():
        """Personajes y stages desde .zip, .7z o .rar."""
        rutas = filedialog.askopenfilenames(parent=root, title=tr("Elige los archivos comprimidos"),
                                            filetypes=[(tr("Comprimidos"), "*.zip *.7z *.rar")])
        if not rutas:
            return
        with tempfile.TemporaryDirectory(prefix="gestor_", ignore_cleanup_errors=True) as tmp:
            bien, items = esperando(tr("Abriendo los archivos…"), lambda: g.analizar(
                extraer([Path(r) for r in rutas], Path(tmp), lambda p: p.suffix.lower() == ".def")))
            if not bien:
                return
            if not items:
                messagebox.showinfo(tr("Instalar desde archivo"), tr("No hay ningún personaje ni stage dentro."))
                return
            tipos = {"characters": tr("Personaje"), "extrastages": tr("Stage")}
            hechos = []

            def aceptar(elegidos):
                suyos = [items[i] for i in elegidos]
                copiar = {l: a for x in suyos for l, a in x["copiar"].items()}
                bien, _ = esperando(tr("Instalando…"), lambda: g.instalar(
                    copiar, tr("Instalar {}", ", ".join(x["nombre"] for x in suyos))))
                hechos.extend(suyos if bien else [])
                return bien
            elegir_de_lista(tr("Instalar desde archivo"),
                            tr("Se copia a las carpetas del juego lo que marques. Nunca se pisa nada de lo que ya tienes."),
                            [("t", tr("Tipo"), 80, False), ("n", tr("Nombre"), 190, True), ("a", tr("Autor"), 110, True),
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
        """Canciones sueltas o dentro de comprimidos, a sound o a una subcarpeta."""
        audio = " ".join("*" + e for e in sorted(AUDIO))
        rutas = [Path(r) for r in filedialog.askopenfilenames(
            parent=root, title=tr("Elige canciones o archivos comprimidos"),
            filetypes=[(tr("Canciones y comprimidos"), f"{audio} *.zip *.7z *.rar"), (tr("Canciones"), audio),
                       (tr("Comprimidos"), "*.zip *.7z *.rar")])]
        if not rutas:
            return
        compr = [r for r in rutas if r.suffix.lower() in COMPRIMIDOS]
        es_cancion = lambda p: p.suffix.lower() in AUDIO
        with tempfile.TemporaryDirectory(prefix="gestor_", ignore_cleanup_errors=True) as tmp:
            bien, items = esperando(tr("Abriendo los archivos…"), lambda: g.analizar_canciones(
                [r for r in rutas if es_cancion(r)]
                + [p for c in extraer(compr, Path(tmp), es_cancion) for p in sorted(c.rglob("*"))]))
            if not bien:
                return
            if not items:
                messagebox.showinfo(tr("Importar canciones"), tr("No hay ninguna canción dentro."))
                return
            donde = tk.StringVar(value="raiz")
            carpetas = sorted((p.relative_to(g.raiz / "sound").as_posix() for p in (g.raiz / "sound").rglob("*")
                               if p.is_dir()), key=str.lower)
            sub = tk.StringVar(value=limpiar_nombre(compr[0].stem) if compr else carpetas[0] if carpetas else "")
            hechos = []
            destinos = lambda quienes: g.destinos_canciones(quienes, sub.get() if donde.get() == "sub" else "")

            def aceptar(elegidos):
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
                return bien

            def extra(marco, t):
                def repintar(*_):
                    for i, l in enumerate(destinos(items)):
                        t.set(str(i), "d", "" if items[i]["fallo"] else l or tr("ya la tienes ahí"))

                def escrito(*_):
                    donde.set("sub")
                ttk.Label(marco, text=tr("Guardar en:")).pack(side="left")
                for v, rotulo in (("raiz", "sound"), ("sub", tr("Subcarpeta:"))):
                    ttk.Radiobutton(marco, text=rotulo, value=v, variable=donde, command=repintar).pack(
                        side="left", padx=(px(8), 0))
                c = ttk.Combobox(marco, textvariable=sub, values=carpetas, width=28)
                c.pack(side="left", padx=px(6))
                sub.trace_add("write", escrito)
                sub.trace_add("write", repintar)
                repintar()
            elegir_de_lista(tr("Importar canciones"), tr("Marca las que quieras y elige dónde guardarlas."),
                            [("n", tr("Canción"), 300, True), ("d", tr("Se copiará a"), 320, True),
                             ("o", tr("Nota"), 260, True)],
                            [((x["nombre"], "", x["fallo"]), True, not x["fallo"]) for x in items],
                            tr("Importar"), aceptar, extra)
        if hechos:
            refrescar(tr("Canciones importadas: {}.", len(hechos)))

    def generar_vistas():
        """Enseña las vistas previas de los stages que no tienen y guarda las marcadas."""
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
            n = sum(gal.marcas.values())
            b_ok.config(text=tr("Añadir {} al juego", n))
            b_ok.state(["!disabled" if n and not gal.cola else "disabled"])

        def generar(i):
            hechas = len(faltan) - len(gal.cola)
            progreso.config(text=tr("Generando {} de {}…", hechas, len(faltan)) if gal.cola else "")
            vista = g.vista_previa(*faltan[i])
            gal.poner(i, vista and escalar(_png(*vista[:2], 2, vista[2]), gal.aw, gal.ah),
                      tr("No se puede generar: su fondo no se compone de capas 2D."))
            if vista:
                gal.marcar(i, True)

        def aceptar():
            elegidos = [faltan[i] for i in sorted(gal.marcas) if gal.marcas[i]]
            if messagebox.askyesno(tr("Vistas previas"), tr("¿Añadir la vista previa al .sff de {} stage(s)?\n\nSe "
                                                        "guarda una copia y puedes deshacerlo.", len(elegidos)), parent=v) \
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
        hecho = []
        if intentar(lambda: hecho.extend(g.anadir(editor.seccion, elegidos))):
            editor.pintar(hecho)
            actualizar_pie()

    def anadir_personajes(elegidos):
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

    # ---- ficha de música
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

    def vista_musica(recordar=False):
        en_cartas = v_musica.get() == "Parrilla"
        (m_st if en_cartas else cartas.marco).pack_forget()
        (cartas.marco if en_cartas else m_st).pack(fill="both", expand=True, padx=(0, px(6)))
        if recordar:
            intentar(lambda: guardar_ajuste("vista_musica", v_musica.get()))
            poner_minis()
            cartas.dibujar()

    def poner_minis():
        if v_musica.get() == "Lista":
            for i, s in enumerate(datos["stages"]):
                t_st.item(str(i), image=minis.pedir(s["ruta"]) or sin_foto)
    for v, rotulo in (("Parrilla", tr("Imágenes")), ("Lista", tr("Lista"))):
        ttk.Radiobutton(barra_m, text=rotulo, value=v, variable=v_musica, style="Toolbutton",
                        command=lambda: vista_musica(True)).pack(side="left", padx=(0, px(4)))
    aviso_son = ttk.Label(der)
    aviso_son.pack(anchor="w", pady=(0, px(6)))
    m, t_so = tabla(der, [("u", tr("La usa"), 120, True)], arbol=(tr("Canción"), 330), selectmode="browse")
    m.pack(fill="both", expand=True)
    datos = {"stages": [], "canciones": []}
    vista_musica()

    def stage_sel():
        s = t_st.selection()
        return datos["stages"][int(s[0])] if s else None

    def cancion_sel():
        s = t_so.selection()
        c = datos["canciones"][int(s[0])] if s and s[0].isdigit() else None  # los grupos no cuentan
        return None if c in g.canciones_malas else c

    def musica_en_def(ruta, cancion):
        """Escribe la canción en la línea bgmusic del .def del stage."""
        cancion = con_nombre_valido(cancion)
        if cancion is None:
            stgs.form.cargar(stgs.form.entradas, stgs.form.nombre.cget("text"), stgs.form.nota.cget("text"))
            return
        quitar = bool(cancion) and g.bucle(ruta) and messagebox.askyesno(
            tr("Puntos de bucle"), tr("Este stage tiene puntos de bucle ajustados a su canción anterior.\n\n"
               "¿Borrarlos para que la nueva suene entera? (recomendado)"))
        bien = intentar(lambda: g.poner_musica(ruta, cancion, quitar))
        g.escanear()
        stgs.pintar()
        pintar_musica()
        actualizar_pie(tr("Guardado en {}: {}", ruta, cancion or tr('sin música')) if bien else None)

    def poner(cancion):
        musica_en_def(stage_sel()["ruta"], cancion)

    b_poner = ttk.Button(pie, text=tr("Poner esta canción"), command=lambda: poner(cancion_sel()))
    b_poner.pack(side="right")
    b_quitar = ttk.Button(pie, text=tr("Dejar sin música"), command=lambda: poner(""))
    b_quitar.pack(side="right", padx=px(6))
    if sys.platform == "win32":
        ttk.Button(pie, text=tr("Abrir carpeta sound"),
                   command=lambda: intentar(lambda: os.startfile(g.raiz / "sound"))).pack(side="left")

    ttk.Button(pie, text=tr("Importar canciones…"), command=importar_musica).pack(side="left", padx=px(6))

    def cancion_marcada():
        """La canción elegida en la lista, suene o no."""
        s = t_so.selection()
        return datos["canciones"][int(s[0])] if s and s[0].isdigit() else None

    def oir_marcada():
        c = cancion_marcada()
        return g.raiz / c if c else None

    def arreglar_marcada():
        if con_nombre_valido(cancion_marcada()):
            stgs.pintar()
            pintar_musica()
            actualizar_pie(tr("Nombre arreglado: el juego ya puede leerla."))
    b_arreglar = ttk.Button(pie, text=tr("Arreglar nombre…"), command=arreglar_marcada)
    b_arreglar.pack(side="right")
    b_oir = ttk.Button(pie, command=lambda: sonido.tocar(oir_marcada()))
    b_oir.pack(side="right", padx=px(6))

    def boton_escuchar():
        a = oir_marcada()
        b_oir.config(text=tr("■ Parar") if sonido.es(a) else tr("▶ Escuchar"))
        b_oir.state(["!disabled" if a else "disabled"])
        cartas.dibujar()
        if stgs.parrilla:
            stgs.parrilla.dibujar()

    def oir_stage(ev):
        fila = t_st.identify_row(ev.y)
        if fila:
            sonido.tocar(musica_de(*g.localizar(datos["stages"][int(fila)]["ruta"], "stages/"))[2])
    sonido.avisar.append(boton_escuchar)
    t_so.bind("<Double-1>", lambda e: t_so.identify_row(e.y).isdigit() and sonido.tocar(oir_marcada()))
    t_st.bind("<Double-1>", oir_stage)

    def botones_musica(_=None):
        st = stage_sel()
        boton_escuchar()
        b_arreglar.state(["!disabled" if re.search(r"[,;#]", cancion_marcada() or "") else "disabled"])
        b_poner.state(["!disabled" if st and cancion_sel() else "disabled"])
        b_quitar.state(["!disabled" if st and st["musica"] else "disabled"])
    t_st.bind("<<TreeviewSelect>>", botones_musica)
    t_so.bind("<<TreeviewSelect>>", botones_musica)

    def motivo(_):
        """Al pulsar una canción que no suena, dice abajo por qué."""
        s = t_so.selection()
        c = datos["canciones"][int(s[0])] if s and s[0].isdigit() else None
        if c in g.canciones_malas:
            estado.set(tr("«{}» no sonará: {}.", c[len("sound/"):], g.canciones_malas[c]))
        elif c and re.search(r"[,;#]", c):
            estado.set(tr("El juego no puede leer ese nombre. Pulsa «Arreglar nombre…»."))
    t_so.bind("<<TreeviewSelect>>", motivo, add="+")

    def pintar_musica():
        st, so = stage_sel(), cancion_sel()
        datos["stages"], datos["canciones"] = g.musica_stages(), g.canciones
        t_st.delete(*t_st.get_children())
        t_so.delete(*t_so.get_children())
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
        usos = g.usos_musica()
        if datos["canciones"]:
            buenas = g.canciones_bien
            usadas = sum(c in usos for c in buenas)
            t_so.insert("", "end", iid="libres", open=True, text=tr("Sin usar ({})", len(buenas) - usadas))
            t_so.insert("", "end", iid="usadas", open=True, text=tr("Ya usadas ({})", usadas))
            if g.canciones_malas:
                t_so.insert("", 0, iid="malas", open=True, tags=("mal",),
                            text=tr("No suenan ({})", len(g.canciones_malas)))
        for i, c in enumerate(datos["canciones"]):
            mala = c in g.canciones_malas
            t_so.insert("malas" if mala else "usadas" if c in usos else "libres", "end", iid=str(i),
                        text=("⚠ " if re.search(r"[,;#]", c) else "") + c[len("sound/"):], values=(", ".join(usos.get(c, [])),), tags=("mal",) if mala else ())
            if c == so:
                t_so.selection_set(str(i))
                t_so.see(str(i))
        for t in (t_st, t_so):
            t.tag_configure("mal", foreground="#b00020")
        aviso_son.config(text=tr("2. Elige la canción") if datos["canciones"]
                         else tr("La carpeta sound está vacía: mete ahí tus canciones y pulsa Actualizar"))
        botones_musica()

    # ---- ficha de opciones: combates de cada order y quién está en cada uno

    class Grupos(Iconos):
        """Una fila por order con sus personajes, que se arrastran de una a otra."""
        N, PASO, ALTO, CAB = px(52), px(66), px(74), px(215)
        AYUDA = tr("Arrastra un personaje a otra fila para cambiarle el order, o pulsa + para añadir. Ctrl: elegir varios.")

        def __init__(self, padre):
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
            ttk.Spinbox(pie, textvariable=self.a_order, from_=0, to=99, width=4).pack(side="right")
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

        # -- cuentas

        def order(self, e):
            return e.orders()["survival" if self.modo.get() == "ordersurvival" else "default"]

        def modos(self):
            """Las opciones de combates que tocan a lo que se está viendo."""
            superv = self.modo.get() == "ordersurvival"
            return [o for o in g.modelo.opciones() if ("survival" in o.modo.lower()) == superv]

        def calcular(self):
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

        # -- dibujo

        def dibujar(self):
            if fichas.select() != str(ft):
                return  # no se ve: ni se pinta ni se leen imágenes
            c = self.c
            c.delete("all")
            try:
                filas, salen, total = self.calcular()
            except ErrorGestor:  # las opciones no se entienden; ya se avisa arriba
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
            return titulo(g.localizar(e.decl, "chars/")[1], mostrar(e.decl))

        # -- cambios

        def elegir(self, es):
            self.elegidos = es
            self.dibujar()

        def mover(self, n, es=None):
            es = list(es or self.elegidos)
            if es and intentar(lambda: g.poner_order(es, self.modo.get(), n)):
                self.elegidos = es
                pers.repasar()
                pers.seleccion()
                actualizar_pie()

        def mover_escrito(self):
            n = entero(self.a_order.get())
            if n is None or not 0 <= n <= 99:
                messagebox.showerror(tr("Mover a order:"), tr("Escribe un número de 0 a 99."))
            else:
                self.mover(n)

        def anadir(self, n):
            otros = sorted((e for e in g.rivales() if self.order(e) != n), key=lambda e: self.nombre(e).casefold())
            donde = lambda k: tr("No salen nunca (order 0)") if k == 0 else tr("Order {}", k)
            elegir_de_lista(donde(n), tr("Marca los personajes que quieras pasar a este grupo."),
                            [("n", tr("Nombre"), 260, True), ("a", tr("Archivo"), 300, True),
                             ("o", tr("Ahora está en"), 200, True)],
                            [((self.nombre(e), mostrar(e.decl), donde(self.order(e))), False, True) for e in otros],
                            tr("Añadir"), lambda ids: self.mover(n, [otros[i] for i in ids]) or True)

        # -- ratón

        def bajo(self, ev):
            """(personaje, order de la fila, ¿es el +?) bajo el puntero."""
            x, y = ev.x_root - self.c.winfo_rootx(), ev.y_root - self.c.winfo_rooty()
            if not (0 <= x < self.c.winfo_width() and 0 <= y < self.c.winfo_height()):
                return None, None, False
            y = self.c.canvasy(y)
            for cx, cy, e, n in self.celdas:
                if cx <= x < cx + self.PASO and cy <= y < cy + self.ALTO:
                    return e, n, e is None
            return None, next((n for a, b, n in self.filas if a <= y < b), None), False

        def pasar(self, ev):
            e, n, mas = self.bajo(ev)
            self.info.config(text=f"{self.nombre(e)} [{mostrar(e.decl)}]" if e else
                             tr("Añadir personajes a este grupo") if mas else self.AYUDA)

        def coger(self, ev):
            e, n, mas = self.bajo(ev)
            self.arrastre = None
            if mas:
                root.after_idle(lambda: self.anadir(n))  # al soltar el botón ya está abierto el diálogo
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
            if not self.arrastre:
                return
            e, _, x0, y0, _ = self.arrastre
            if not self.fantasma.winfo_manager():
                if abs(ev.x_root - x0) + abs(ev.y_root - y0) < px(7):
                    return
                im, k = self.pedir(e.decl), len(self.elegidos)
                self.fantasma.config(image=im or "", compound="left", text=f" ×{k}" if k > 1 else "" if im else self.nombre(e))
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
            arrastre, encima = self.arrastre, self.encima
            movido = bool(self.fantasma.winfo_manager())
            self.arrastre = self.encima = None
            self.fantasma.place_forget()
            self.c.delete("destino")
            self.info.config(text=self.AYUDA)
            if movido and encima is not None:
                self.mover(encima)
            elif arrastre and not movido and arrastre[4]:
                self.elegir([arrastre[0]])  # clic sin arrastrar sobre uno de varios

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
        for w in fo.winfo_children():
            w.destroy()
        fo.vars = []  # Tk no conserva las variables por sí solo
        malas.clear()
        resumen.clear()
        conteo.clear()
        ttk.Label(fo, text=tr("Cuántos combates juegas contra personajes de cada order. "
                     "−1 es sin límite y 0 es ninguno.")).grid(row=0, column=0, columnspan=40, sticky="w")
        ttk.Label(fo, text=tr("Abajo ves quién está en cada order y puedes cambiarlo. También desde la ficha Personajes."),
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
                ttk.Spinbox(fo, textvariable=v, from_=-1, to=99, width=4).grid(
                    row=fila, column=c + 1, padx=px(2), pady=(px(5), 0))

                def cambio(*_, v=v, o=o, c=c):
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
        grupos.dibujar()
        if not resumen:
            return
        tablas = g.tablas_order()
        for (modo, order), l in conteo.items():
            l.config(text=str(tablas.get(modo, {}).get(order, 0)))
        for o, l in resumen.values():
            total, avisos = combates(o, tablas)
            l.config(text=f"→ {total}" + (tr(".  En {}.", '; '.join(avisos)) if avisos else ""))

    def cambio_ficha(_):
        if fichas.select() == str(fm):
            pintar_musica()  # select.def también pone música
        grupos.dibujar()
    fichas.bind("<<NotebookTabChanged>>", cambio_ficha)

    # ---- barra inferior

    def actualizar_pie(mensaje=None):
        sucio = g.modelo.sucio()
        b_guardar.state(["!disabled" if sucio else "disabled"])
        b_descartar.state(["!disabled" if sucio else "disabled"])
        b_deshacer.state(["!disabled" if not sucio and g.ultimo_cambio()[0] else "disabled"])
        actualizar_resumen()
        estado.set(mensaje or (tr("Hay cambios sin guardar en select.def.") if sucio else ""))

    def refrescar(mensaje=None):
        """Vuelve a mirar las carpetas; lo que esté sin guardar se conserva."""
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
        actualizar_pie(mensaje)

    def guardar():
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
        if messagebox.askyesno(tr("Descartar"), tr("¿Descartar todos los cambios sin guardar de select.def?"),
                               icon="warning", default="no") and intentar(g.recargar):
            refrescar(tr("Cambios descartados."))

    def deshacer():
        _, d = g.ultimo_cambio()
        sonido.parar()
        if d and messagebox.askyesno(tr("Deshacer"), tr("¿Deshacer este cambio?\n\n{}", d['cambio'])) \
                and intentar(g.deshacer):
            refrescar(tr("Deshecho: {}", d['cambio']))

    def cerrar():
        if g.modelo.sucio():
            r = messagebox.askyesnocancel(tr("Cambios sin guardar"), tr("¿Guardar los cambios antes de salir?"))
            if r is None or r and not guardar():
                return
        sonido.parar()
        root.destroy()

    relanzar = []

    def cambiar_idioma(_):
        global idioma
        nuevo = list(IDIOMAS)[c_idioma.current()]
        c_idioma.selection_clear()
        if nuevo == idioma:
            return
        if pers.form.malos or stgs.form.malos or malas:  # se perdería lo que está a medio escribir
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
