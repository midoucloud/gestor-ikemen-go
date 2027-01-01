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
- **Plugins:** instalar y desinstalar los módulos que añaden cosas al juego.
- **Borrar:** personajes, stages, canciones y screenpacks, con doble confirmación y vuelta atrás.
- **Deshacer:** antes de cada cambio se guarda una copia del original, y puedes volver a cualquier punto anterior.
- **Versión del juego:** pasar a una versión de Ikemen GO más nueva o más antigua sin perder lo tuyo, y volver a la que tenías.
- **Abrir el juego:** con el botón **Abrir Ikemen**, a la vista en todas las pestañas.
- **Idioma:** español o inglés. De entrada sale en español si tu Windows está en español, y en inglés si está en cualquier otro idioma. Se cambia abajo a la izquierda, y el gestor recuerda el que elijas.

## Requisitos

| | |
|---|---|
| **Sistema** | Windows 10 u 11. Solo se ha probado en Windows 10. |
| **Python** | 3.10 o posterior, con tkinter (viene incluido). Se ha probado con 3.11. |
| **Ikemen GO** | Ya instalado, con su archivo `data/select.def`. |
| **7-Zip** | Opcional. Hace falta para los `.7z` y se recomienda para los `.rar`. Los `.zip` se abren sin él, también con contraseña; los `.rar` y `.7z` con contraseña lo necesitan. |

Solo hace falta conexión a internet para cambiar de versión del juego. En Linux y macOS no se ha probado. Escuchar canciones dentro del gestor solo funciona en Windows.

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

Para **actualizar**, cierra el gestor y sustituye el archivo por el nuevo. Para **desinstalar**, borra el archivo, `gestor_ajustes.json` y las carpetas `gestor_copias` y `gestor_versiones`. Sin la primera ya no podrás deshacer los cambios, y sin la segunda pierdes las versiones del juego guardadas.

También puedes abrirlo desde una terminal indicando la carpeta del juego:

```powershell
python "Gestor Ikemen.pyw" "C:\ruta\a\Ikemen GO"
```

## Cómo se usa

Los cambios de personajes, stages y combates quedan pendientes hasta que pulses **Guardar**. La música propia de un stage, el color y las frases de un personaje, las instalaciones, las importaciones y las vistas previas se escriben al confirmarlas. Si tienes el juego abierto, reinícialo para ver los cambios.

**Abrir Ikemen**, abajo a la derecha, arranca el juego sin salir del gestor. Si hay cambios sin guardar, te ofrece guardarlos antes, y si el juego ya está abierto, te avisa. Puedes cerrar el gestor y el juego sigue abierto.

### Personajes

![Pestaña Personajes](docs/personajes.png)

- Arriba a la izquierda eliges cómo verlos. **Parrilla** los pone seguidos, sin los huecos del screenpack, y es la más cómoda para configurar. **Como el screenpack** usa sus mismas filas, columnas y huecos. **Lista** es una tabla con los ajustes. Las tres sirven para lo mismo, y el gestor recuerda cuál usas.
- Al pasar el ratón por un personaje, abajo dice en qué fila y columna sale en el juego.
- Arrastra un personaje **al centro** de otro para juntarlos en un slot, o **a un borde** para ponerlo antes o después.
- A la derecha configuras el que elijas. Con Ctrl o Mayús eliges varios. Pasa el ratón por la **ⓘ** de cada campo para ver qué hace.
- **Order de rival** y **Order en Supervivencia** solo admiten números. Con 0 no saldrá nunca de rival, y te avisa también si ningún combate usa ese número.
- **Stage** abre una galería con buscador. **Marcados** deja solo los stages elegidos para ese personaje; si desmarcas uno ahí, sigue a la vista hasta que vuelvas a pulsar el botón. **Sin asignar** deja solo los stages que no tiene puestos ningún otro personaje.
- **Copiar a sus variantes…** pasa los stages y la música del primero de un slot, el principal, a los demás. Eliges a cuáles y qué se copia.
- **Color en el menú** enseña al personaje en todos sus colores para elegir con cuál sale en la pantalla de selección. Es también el primero que usa como rival.
- **Frases de victoria** sirve para cambiar, añadir y quitar lo que dice al ganar, o crearlas si no tiene. Algunos personajes eligen la frase por su número desde su código: en ese caso te avisa, porque las añadidas pueden no salir.
- Estas tres opciones solo aparecen cuando se pueden usar. Copiar necesita un slot con más de un personaje, y el color, que tenga varios. El color y las frases no se pueden tocar si el personaje está dentro de un `.zip`.
- Abajo salen los personajes que están en `chars` pero no en el juego. Márcalos y pulsa **Añadir marcados**.

### Instalar desde archivo

En Personajes y en Stages, pulsa **Instalar desde archivo…** y elige uno o varios comprimidos. Verás qué traen y dónde se copiará cada cosa. Nunca se pisa nada de lo que ya tienes.

Si el comprimido tiene contraseña, el gestor te la pide. Vale para personajes, stages, canciones, screenpacks y plugins. Mientras no cierres el gestor, prueba primero con las que ya has escrito, y solo pregunta si ninguna vale. Nunca las guarda en el disco.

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

### Plugins

Los plugins, que Ikemen GO llama módulos, añaden cosas al juego: efectos, estadísticas, modos nuevos… Van en `external/mods` y el juego los carga solo al abrirse.

![Plugins](docs/plugins.png)

- **Instalar desde archivo…** acepta `.zip`, `.7z` y `.rar`. Coloca cada plugin en la carpeta que espera su código, aunque la descarga se llame de otra forma, y nunca pisa nada de lo que ya tienes.
- **Instrucciones del autor:** si el plugin las trae, se ven a la derecha. Algunos piden pasos que el gestor no hace por ti, como añadir una línea al menú del screenpack.
- **config.ini:** el gestor te dice si el código del plugin ya añade lo que necesita. En ese caso no hay que tocar nada, aunque lo pidan las instrucciones.
- **Desinstalar…** quita su carpeta, los ajustes que haya guardado en `save` y lo que el juego haya apuntado de él en `config.ini`. Si lo borras a mano y queda apuntado ahí, los combates no arrancan. Pide confirmación dos veces y se puede deshacer.
- No deja quitar un plugin que usan `select.def`, un screenpack, un personaje u otro plugin. El juego tiene que estar cerrado.
- **Seguridad:** un plugin es un programa. Instala solo los de sitios de los que te fíes. El gestor avisa de los que pueden ejecutar otros programas o borrar archivos, pero no es un antivirus.
- Al cambiar de versión del juego los plugins se quedan, aunque alguno puede dejar de funcionar.

### Copias de seguridad

Cada vez que guardas, instalas, importas o borras algo, el gestor guarda lo que había antes. La pestaña enseña todos esos cambios, del más nuevo al más antiguo, y la línea azul marca cómo está el juego ahora.

![Copias de seguridad](docs/copias.png)

- **Volver a antes de este cambio…** deja el juego como estaba justo antes del cambio elegido. Se deshacen ese y todos los posteriores, y antes te los enseña. También vale el doble clic.
- **Rehacer hasta este cambio…** hace el camino contrario. Los cambios deshechos quedan por encima de la línea azul y se pueden rehacer hasta que hagas otro cambio nuevo.
- Si uno de los archivos se ha modificado después con otro programa, el gestor te dice en qué cambio está el problema y no toca nada.
- **Cambios** es el total de copias que se guardan, y **Espacio máximo**, lo que pueden ocupar. Al guardar algo que se pase, se borran solas las más antiguas. El límite de espacio conserva siempre los últimos 20 cambios; el total no. De entrada se guardan los últimos 20 cambios, sin límite de espacio. Mientras no hayas elegido un total, el gestor pregunta una vez antes de borrar las que pasen de 20; si dices que no, pasa a guardar **Todos**.
- **Borrar esta y las anteriores** y **Borrar las ya deshechas** las quitan a mano, con doble confirmación. Lo borrado de ahí no se recupera.

### Versión del juego

Para cambiar de versión de Ikemen GO, tanto a una más nueva como a una más antigua.

![Versión del juego](docs/version.png)

1. **Buscar versiones en GitHub** pregunta qué versiones hay en el [GitHub oficial](https://github.com/ikemen-engine/Ikemen-GO/releases). Al elegir una ves qué trae de nuevo y qué arregla respecto a la tuya, en inglés, como lo publican sus autores.
2. **Usar esta versión…** la descarga, comprueba que ha llegado bien y te enseña qué va a cambiar. Hasta que no lo aceptes, tu juego no se toca.

- **Qué cambia:** el programa, sus librerías, sus scripts y sus reglas comunes. También lo que venía con el juego y sigue como vino.
- **Qué no cambia:** tus personajes, stages, música, ajustes y los demás screenpacks. Si has modificado algo de serie, como el screenpack `ikemen1`, se queda como lo tienes. Sale en una lista por si prefieres el de la versión nueva.
- **Volver atrás:** con **Deshacer último cambio**, desde **Copias de seguridad** o eligiendo otra vez la que tenías, que se queda guardada en tu disco. Al deshacer vuelven también los ajustes que tenías en ese momento.
- **Espacio:** cada versión guardada ocupa entre 50 y 70 MB, y cada cambio deja además una copia de lo sustituido. **Borrar la guardada…** quita las que no quieras.
- **Nightly:** es la versión de desarrollo. GitHub solo conserva la última, así que las anteriores solo las tendrás si están guardadas en tu disco.
- **v1.0.0:** escribe los slots de otra forma, y el gestor adapta `select.def` a la ida y a la vuelta. No sabe agrupar stages: salen sueltos en el juego, pero el gestor recuerda los grupos.
- Las versiones anteriores a la v1.0.0 no se ofrecen, porque sus ajustes y sus screenpacks son de otro tipo.
- Cierra el juego antes de cambiar. GitHub admite 60 consultas por hora; si se agotan, el gestor te avisa.

#### Cómo se comparan las versiones

**Qué trae cada una.** El programa lleva escrito dentro de qué punto exacto del código salió. El gestor lee el tuyo y le pide a GitHub la diferencia con el de la otra versión:

- **Trae N cambios que la tuya no tiene:** lo que ganas al cambiar.
- **Le faltan N cambios de la tuya:** lo que pierdes. Una versión puede tener las dos cosas. La v1.0.0, por ejemplo, tiene 146 cambios que no están en la nightly del 31/12/2026, y le faltan 1024 de los suyos.
- **Nuevo** y **Arreglado:** los cambios que sus autores marcan así. Suman menos que el total porque no salen los cambios internos ni los marcados para la web, Linux, macOS, Android o iOS.

**Qué cambia en tu juego.** El gestor compara cada archivo en tres sitios: como vino con tu versión, como lo tienes ahora y como viene en la otra.

| El archivo… | Qué hace |
|---|---|
| es igual en la otra versión | Nada. Si solo cambian los saltos de línea, cuenta como igual. |
| es del programa | Lo cambia siempre, porque todo el programa tiene que ser de la misma versión. Si lo habías modificado, te avisa y el tuyo queda en la copia. |
| es de serie y está como vino | Lo cambia por el de la otra versión. |
| es de serie, pero no está como vino | Se queda como lo tienes y sale en la lista, con el motivo: **lo has cambiado tú** o **viene de otra versión oficial**. |
| solo viene en la otra versión | Lo añade. |
| es de serie y lo borraste | No vuelve, salvo que sea del programa. |
| es del programa, pero la otra versión no lo usa | Lo quita y queda en la copia. |
| no venía con el juego | Ni lo mira: es tuyo. |

- **Por partes:** si has cambiado un archivo de un screenpack, se queda el screenpack entero, porque sus archivos solo funcionan juntos. Pasa lo mismo con cada personaje, con cada stage y con el conjunto de barras de vida, efectos, sonidos y letras.
- **Nunca se sustituyen** `data/select.def` ni la carpeta `save`. En `select.def` solo se adapta la forma de escribir los slots.
- **Sin conexión:** si tu versión no está guardada en el disco y GitHub no responde, no se puede saber qué archivos son los originales. El gestor te lo dice y deja como está todo lo que sea distinto, menos el programa.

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
| `save/config.ini` | Al cambiar de screenpack, solo la línea `Motif`. Al quitar un plugin, lo que lo nombra en `[Common]`. Al deshacer un cambio de versión, vuelve el que había. |
| `Ikemen_GO.exe`, `lib/`, `external/`, `data/`, `font/` y lo demás que trae el juego | Al cambiar de versión. Lo que has modificado tú se queda, salvo que lo marques. |
| El `system.def` de un screenpack | Al usarlo, para que lea tu `select.def` y salte los huecos de los retratos, y al cambiar su parrilla o su música. |
| El `.def` de un stage | Al ponerle o quitarle música. |
| El `.def` de un personaje | Al elegir su color en el menú (`pal.defaults`). |
| El `.cns` de un personaje | Al guardar sus frases de victoria (`[Quotes]`). |
| El `.sff` de un stage | Al generar su vista previa. |
| `chars/`, `stages/`, `sound/`, `data/` | Al instalar o importar. Solo añade archivos, nunca pisa los que hay. Al borrar, pasan a `gestor_copias`. |
| El nombre de una canción | Al usar **Arreglar nombre…** |
| `external/mods/` | Al instalar o desinstalar plugins. |
| `gestor_copias/` | Copias de seguridad para deshacer, y lo borrado. |
| `gestor_versiones/` | Las versiones del juego guardadas y lo que ha respondido GitHub, para no preguntarlo dos veces. |
| `gestor_ajustes.json` | Idioma, volumen, vistas elegidas, total y límite de las copias, y cómo estaban los personajes y la parrilla en cada screenpack. |

**Deshacer último cambio** devuelve los archivos a como estaban. Si otro programa los ha modificado después, avisa y no los toca.

## Problemas frecuentes

- **"No encuentro … select.def":** el gestor no está en la carpeta de Ikemen GO.
- **Al hacer doble clic no se abre:** Python no está instalado, o los `.pyw` se abren con otro programa. Clic derecho → **Abrir con** → **Python**.
- **Un personaje o stage sale como "falta …":** le falta un archivo imprescindible. El gestor no deja añadirlo, porque el juego no arrancaría.
- **No se abre un comprimido:** puede estar dañado o necesitar 7-Zip. Si no acepta una contraseña que sabes que es buena, el archivo está dañado: vuelve a descargarlo.
- **Un MIDI no suena en el juego:** Ikemen GO necesita un SoundFont, configurado en `save/config.ini`.

## Para modificar el código

[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) (en inglés) explica cómo funciona cada sección, cómo se conectan y dónde hacer cada tipo de cambio.

## Licencia

[MIT](LICENSE). Cubre la herramienta y su documentación, no el contenido de Ikemen GO que se ve en las capturas.

## Créditos

Proyecto no oficial, sin relación con el equipo de Ikemen GO ni con Elecbyte. No incluye personajes, stages ni música. Las capturas muestran contenido que viene con Ikemen GO, de sus respectivos autores: entre ellos Elecbyte, Phantom.of.the.Server, SuperFromND y Ohmga Shironeko.
