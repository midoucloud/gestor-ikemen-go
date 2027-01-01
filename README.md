# Gestor Ikemen GO

**Español** · [English](README.en.md)

Una ventana sencilla para organizar tu [Ikemen GO](https://github.com/ikemen-engine/Ikemen-GO) sin editar archivos a mano: personajes, stages, música y rivales. Es un único archivo de Python y no hay que instalar ninguna librería.

![Pestaña Stages](docs/stages.png)

## Qué puedes hacer

- **Personajes:** ordenarlos en una parrilla, seguidos o igual que en tu screenpack, juntarlos en slots, desactivarlos y elegir su stage, su música o su IA cuando son tu rival.
- **Colores y frases:** ver cada personaje con todos sus colores, elegir con cuál sale en el menú y editar lo que dice al ganar.
- **Stages:** verlos con imagen, ordenarlos, agruparlos y generar la vista previa de los que no la tienen.
- **Instalar desde archivo:** añadir personajes y stages desde `.zip`, `.7z` o `.rar`.
- **Música:** escuchar las canciones, asignarlas a cada stage, importarlas y arreglar los nombres que el juego no puede leer.
- **Combates:** decidir cuántos combates hay de cada `order`, quién está en cada uno y quién no sale nunca.
- **Screenpacks:** instalarlos, verlos dibujados, cambiar de uno a otro y recolocar a los personajes que no quepan.
- **Borrar:** personajes, stages, canciones y screenpacks, con doble confirmación y vuelta atrás.
- **Deshacer:** antes de cada cambio se guarda una copia del original, y puedes volver a cualquier punto anterior.
- **Idioma:** español o inglés.

## Requisitos

| | |
|---|---|
| **Sistema** | Windows 10 u 11. Solo se ha probado en Windows 10. |
| **Python** | 3.10 o posterior, con tkinter (viene incluido). Se ha probado con 3.11. |
| **Ikemen GO** | Ya instalado, con su archivo `data/select.def`. |
| **7-Zip** | Opcional. Hace falta para los `.7z` y se recomienda para los `.rar`. Los `.zip` se abren sin él. |

En Linux y macOS no se ha probado. Escuchar canciones dentro del gestor solo funciona en Windows.

## Instalación

1. Instala Python desde [python.org](https://www.python.org/downloads/windows/), con las opciones que vienen marcadas.
2. Descarga este repositorio: botón verde **Code → Download ZIP**, y descomprímelo.
3. Copia `Gestor Ikemen.pyw` a la carpeta de Ikemen GO, **junto a `Ikemen_GO.exe`**:

   ```
   Ikemen GO/
   ├── Ikemen_GO.exe
   ├── Gestor Ikemen.pyw   ← aquí
   ├── chars/
   ├── data/
   ├── sound/
   └── stages/
   ```

4. Haz doble clic en `Gestor Ikemen.pyw`.

Para **actualizar**, cierra el gestor y sustituye el archivo por el nuevo. Para **desinstalar**, borra el archivo, `gestor_ajustes.json` y la carpeta `gestor_copias`. Si borras esa carpeta, ya no podrás deshacer los cambios.

También puedes abrirlo desde una terminal indicando la carpeta del juego:

```powershell
python "Gestor Ikemen.pyw" "C:\ruta\a\Ikemen GO"
```

## Cómo se usa

Los cambios de personajes, stages y combates quedan pendientes hasta que pulses **Guardar**. La música propia de un stage, el color y las frases de un personaje, las instalaciones, las importaciones y las vistas previas se escriben al confirmarlas. Si tienes el juego abierto, reinícialo para ver los cambios.

### Personajes

![Pestaña Personajes](docs/personajes.png)

- Arriba a la izquierda eliges cómo verlos. **Parrilla** los pone seguidos, sin los huecos del screenpack, y es la más cómoda para configurar. **Como el screenpack** usa sus mismas filas, columnas y huecos. **Lista** es una tabla con los ajustes. Las tres sirven para lo mismo, y el gestor recuerda cuál usas.
- Al pasar el ratón por un personaje, abajo dice en qué fila y columna sale en el juego.
- Arrastra un personaje **al centro** de otro para juntarlos en un slot, o **a un borde** para ponerlo antes o después.
- A la derecha configuras el que elijas. Con Ctrl o Mayús eliges varios. Pasa el ratón por la **ⓘ** de cada campo para ver qué hace.
- **Order de rival** y **Order en Supervivencia** solo admiten números. Con 0 no saldrá nunca de rival, y te avisa también si ningún combate usa ese número.
- **Stage** abre una galería con buscador. **Sin asignar** deja solo los stages que no tiene puestos ningún otro personaje.
- **Copiar a sus variantes…** pasa los stages y la música del primero de un slot, el principal, a los demás. Eliges a cuáles y qué se copia.
- **Color en el menú** enseña al personaje en todos sus colores para elegir con cuál sale en la pantalla de selección. Es también el primero que usa como rival.
- **Frases de victoria** sirve para cambiar, añadir y quitar lo que dice al ganar, o crearlas si no tiene. Algunos personajes eligen la frase por su número desde su código: en ese caso te avisa, porque las añadidas pueden no salir.
- Estas tres opciones solo aparecen cuando se pueden usar. Copiar necesita un slot con más de un personaje, y el color, que tenga varios. El color y las frases no se pueden tocar si el personaje está dentro de un `.zip`.
- Abajo salen los personajes que están en `chars` pero no en el juego. Márcalos y pulsa **Añadir marcados**.

### Instalar desde archivo

En Personajes y en Stages, pulsa **Instalar desde archivo…** y elige uno o varios comprimidos. Verás qué traen y dónde se copiará cada cosa. Nunca se pisa nada de lo que ya tienes.

Instalar solo copia los archivos: después aparecen marcados en la lista de abajo para que los añadas al juego. Si ya tienes ese personaje o stage en otra carpeta o con otro nombre, te avisa y lo deja sin marcar.

### Stages

- Cambia entre **Imágenes** y **Lista** arriba a la izquierda. En las dos puedes arrastrar.
- **Generar vistas previas…** crea la imagen de los stages que no la tienen. Las ves antes de guardarlas, y luego salen también en el juego.
- El botón **Música**, a la derecha, abre la lista de canciones. Busca por texto, escucha con doble clic y elige con Intro. Arriba salen las que nadie usa todavía.
- **Un grupo entero:** si eliges una casilla con número, sin entrar en una variante, la canción se pone en todos los stages del grupo. Si eliges una variante en la fila **En este slot**, cambia solo esa. También vale con varios stages elegidos. **(varios)** quiere decir que no tienen la misma canción. Un solo **Deshacer último cambio** devuelve todo el grupo a como estaba.

### Música

![Pestaña Música](docs/musica.png)

- Elige un stage, elige una canción y pulsa **Poner esta canción**. Se escribe en la línea `bgmusic` del `.def` del stage.
- **Buscar** filtra los stages por nombre o archivo, y las canciones por nombre, carpeta o stage que las usa. No distingue mayúsculas ni tildes, y puedes escribir varias palabras sueltas: `kof96 boss`.
- **Sin música**, **Con música** y **Todos** filtran los stages. Con **Sin música**, al poner una canción pasa solo al siguiente, para configurar varios seguidos.
- El botón ▶ de cada tarjeta toca la canción de ese stage. El doble clic en una canción también la toca.
- **Importar canciones…** admite canciones sueltas o comprimidas, y las guarda en `sound` o en la subcarpeta que elijas. Si escribes un nombre nuevo, la crea. Recuerda tu última elección. Si ya tienes esa canción en otro sitio o con otro nombre, te avisa y la deja sin marcar.
- **Buscar repetidas…** enseña las canciones que están más de una vez, aunque cambien el nombre o las etiquetas del mp3. Marca las copias que sobran: los stages y personajes que las usaban pasan a usar la que se queda. Pide la misma doble confirmación que al borrar, y se puede deshacer.
- Las canciones con ⚠ tienen una coma, un punto y coma o una almohadilla en el nombre, y el juego no las lee. **Arreglar nombre…** lo cambia y actualiza los stages que la usan.
- El grupo **No suenan** reúne los archivos que el juego no puede tocar, por ejemplo una página web descargada con nombre de mp3.

### Opciones: combates y order

![Pestaña Opciones](docs/order.png)

- Arriba decides cuántos combates juegas contra cada `order`. `-1` es sin límite y `0` es ninguno.
- Abajo ves quién está en cada `order`. Arrastra a los personajes de una fila a otra, o pulsa **+** para añadirlos.
- Los de la fila **No salen nunca** no te tocan de rival, pero tú puedes elegirlos.
- Supervivencia tiene su propio reparto, con el botón **Supervivencia**.

### Screenpacks

![Pestaña Screenpacks](docs/screenpacks.png)

Todos los screenpacks usan tus mismos personajes, stages y opciones. Al elegir uno ves su límite de personajes, cuántas casillas quedan libres, lo que le falta y cómo queda la pantalla de selección con los tuyos.

- **Instalar desde archivo…** admite `.zip`, `.7z` y `.rar`. Cada uno va a su propia carpeta dentro de `data`, con sus fuentes y sonidos. No se copian programas ni scripts. Si la descarga está dañada, te avisa y puedes ver lo que se puede aprovechar.
- **Usar este…** cambia el juego a ese screenpack. Cierra el juego antes.
- Si no caben todos los personajes, eliges qué hacer:
  - **Juntarlos en slots:** cada casilla guarda varios. El screenpack no cambia.
  - **Hacer más casillas, más pequeñas:** cambia la parrilla en el `system.def`. Luego puedes volver a la original.
  - **Dejarlos como están:** los que sobran no se pueden elegir, pero salen de rivales.
- **Poner o cambiar música…** enseña qué canción tiene cada pantalla (portada, selección, victoria, opciones…) y marca en rojo las que no suenan. Ahí puedes escucharla, elegir otra de tu carpeta `sound` o dejar la pantalla sin música.
- **Huecos:** algunos screenpacks dejan casillas vacías a propósito, porque encima van los retratos grandes. El gestor las busca en la lista de ejemplo que trae el screenpack y, al usarlo, hace que tus personajes las salten. Tu lista de personajes no cambia, así que los huecos no pasan de un screenpack a otro. Si ya lo estabas usando, pulsa **Colocar personajes…**.
- El gestor recuerda cómo tenías colocados a los personajes en cada screenpack y te ofrece recuperarlo al volver.

### Copias de seguridad

Cada vez que guardas, instalas, importas o borras algo, el gestor guarda lo que había antes. La pestaña enseña todos esos cambios, del más nuevo al más antiguo, y la línea azul marca cómo está el juego ahora.

![Copias de seguridad](docs/copias.png)

- **Volver a antes de este cambio…** deja el juego como estaba justo antes del cambio elegido. Se deshacen ese y todos los posteriores, y antes te los enseña. También vale el doble clic.
- **Rehacer hasta este cambio…** hace el camino contrario. Los cambios deshechos quedan por encima de la línea azul y se pueden rehacer hasta que hagas otro cambio nuevo.
- Si uno de los archivos se ha modificado después con otro programa, el gestor te dice en qué cambio está el problema y no toca nada.
- **Cambios** es el total de copias que se guardan, y **Espacio máximo**, lo que pueden ocupar. Al guardar algo que se pase, se borran solas las más antiguas. El límite de espacio conserva siempre los últimos 20 cambios; el total no. Si no eliges ninguno, no se borra nada.
- **Borrar esta y las anteriores** y **Borrar las ya deshechas** las quitan a mano, con doble confirmación. Lo borrado de ahí no se recupera.

### Borrar

**Borrar del disco…**, en Personajes, Stages y Screenpacks, y **Borrar canciones…**, en Música, enseñan una lista con los archivos y lo que ocupa cada cosa. Te pide confirmación dos veces antes de borrar nada.

- **Personajes y stages:** primero tienen que estar fuera del juego. Pulsa **Desactivar** y **Guardar**. Los que están sin cargar se pueden borrar directamente.
- No deja borrar lo que otra cosa necesita: un stage asignado a un personaje, una carpeta compartida con un personaje activo, o archivos que usan la configuración del juego o el screenpack.
- **Screenpacks:** no se puede borrar el que estás usando ni uno del que dependa otro.
- **Canciones:** se pueden borrar aunque se estén usando. Los stages y personajes que las usaban se quedan sin esa música. Las que usa un screenpack no se pueden borrar hasta que le pongas otra.
- **Deshacer último cambio** lo devuelve todo. Lo borrado espera en `gestor_copias`, así que sigue ocupando espacio hasta que lo borres desde la pestaña **Copias de seguridad**

## Qué archivos toca

| Archivo | Cuándo |
|---|---|
| `data/select.def` | Al pulsar Guardar. Conserva tus comentarios. |
| `save/config.ini` | Al cambiar de screenpack. Solo la línea `Motif`. |
| El `system.def` de un screenpack | Al usarlo, para que lea tu `select.def` y salte los huecos de los retratos, y al cambiar su parrilla o su música. |
| El `.def` de un stage | Al ponerle o quitarle música. |
| El `.def` de un personaje | Al elegir su color en el menú (`pal.defaults`). |
| El `.cns` de un personaje | Al guardar sus frases de victoria (`[Quotes]`). |
| El `.sff` de un stage | Al generar su vista previa. |
| `chars/`, `stages/`, `sound/`, `data/` | Al instalar o importar. Solo añade archivos, nunca pisa los que hay. Al borrar, pasan a `gestor_copias`. |
| El nombre de una canción | Al usar **Arreglar nombre…** |
| `gestor_copias/` | Copias de seguridad para deshacer, y lo borrado. |
| `gestor_ajustes.json` | Idioma, volumen, vistas elegidas, total y límite de las copias, y cómo estaban los personajes y la parrilla en cada screenpack. |

**Deshacer último cambio** devuelve los archivos a como estaban. Si otro programa los ha modificado después, avisa y no los toca.

## Problemas frecuentes

- **"No encuentro … select.def":** el gestor no está en la carpeta de Ikemen GO.
- **Al hacer doble clic no se abre:** Python no está instalado, o los `.pyw` se abren con otro programa. Clic derecho → **Abrir con** → **Python**.
- **Un personaje o stage sale como "falta …":** le falta un archivo imprescindible. El gestor no deja añadirlo, porque el juego no arrancaría.
- **No se abre un comprimido:** puede estar dañado, tener contraseña o necesitar 7-Zip.
- **Un MIDI no suena en el juego:** Ikemen GO necesita un SoundFont, configurado en `save/config.ini`.

## Para modificar el código

[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) (en inglés) explica cómo funciona cada sección, cómo se conectan y dónde hacer cada tipo de cambio.

## Licencia

[MIT](LICENSE). Cubre la herramienta y su documentación, no el contenido de Ikemen GO que se ve en las capturas.

## Créditos

Proyecto no oficial, sin relación con el equipo de Ikemen GO ni con Elecbyte. No incluye personajes, stages ni música. Las capturas muestran contenido que viene con Ikemen GO, de sus respectivos autores: entre ellos Elecbyte, Phantom.of.the.Server, SuperFromND y Ohmga Shironeko.
