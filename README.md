# SpainCIV: España como juego de estrategia, con datos reales

**En línea: [avirgili.github.io/spainciv](https://avirgili.github.io/spainciv/)**

![España dibujada como un mapa de estrategia 4X: terreno en hexágonos, ríos, comunidades autónomas, Canarias en un recuadro y las ciudades con sus estandartes](docs/images/hero.jpg)

SpainCIV dibuja la **España real** como el mapa de un juego de estrategia por turnos. No es un juego, es un
visor: el terreno sale de datos de relieve y de usos del suelo, y las ciudades tienen estandartes con su
población y su economía. También hay carreteras, puertos, aeropuertos, bases militares, maravillas, rutas
comerciales, lentes de colores y un consejo de asesores para explorar los datos. Cada número viene de una fuente
pública, que se puede consultar en el **Almanaque** de la aplicación.

Es una web estática: módulos de JavaScript y Canvas 2D, sin frameworks, sin npm y sin paso de compilación. Los
datos los prepara un pequeño programa en Python que solo usa la biblioteca estándar y descarga ficheros públicos
que no piden claves.

<table>
  <tr>
    <td><img src="docs/images/madrid.jpg" alt="El centro de la Península: la meseta de cultivos, el Sistema Central, Madrid, Valladolid, Zaragoza y Valencia con sus carreteras y vías de tren"></td>
    <td><img src="docs/images/barcelona.jpg" alt="Cataluña y Aragón de cerca: los Pirineos nevados, los bosques prelitorales, Barcelona, Terrassa y Zaragoza"></td>
  </tr>
  <tr>
    <td><img src="docs/images/lente-renta.jpg" alt="La lente de renta: cada provincia coloreada por la renta de sus hogares"></td>
    <td><img src="docs/images/rutas.jpg" alt="Las rutas comerciales: arcos entre las comunidades que más mercancías se mueven por carretera"></td>
  </tr>
</table>

## Qué tiene

- **El mapa.** La Península, Baleares, Ceuta y Melilla en hexágonos de 7 km de lado, y Canarias en un recuadro con
  su propia proyección. El terreno, todo dibujado con código, muestra cultivos, bosques, montes, sierras nevadas,
  marismas y ciudades. También hay ríos y los límites de las comunidades autónomas y las provincias.
- **Ciudades.** Los 154 municipios de 50.000 habitantes o más y todas las capitales de provincia y autonómicas.
  Crecen en el mapa de aldea a ciudad de varios hexágonos.
- **Rendimientos.** La barra superior y los estandartes muestran Comida, Producción, Oro, Ciencia y Cultura. El Oro
  es el PIB; los demás son trabajadores por sector. Cada ciudad recibe los datos de su provincia según su parte de
  la población (es una estimación).
- **Paro, renta y vivienda.** El paro de cada provincia (EPA), la renta de los hogares de cada municipio, el
  alquiler mediano, el esfuerzo que supone el alquiler y el valor de una vivienda tipo.
- **Infraestructuras.** Autovías, carreteras principales y ferrocarril, los principales puertos (por toneladas) y
  los aeropuertos (por pasajeros). Se activan y desactivan desde el menú **Mapa**.
- **Militar.** Las bases, acuartelamientos y campos de maniobras de las Fuerzas Armadas, con un dibujo por ejército
  y los grandes campos de tiro como terreno restringido.
- **Maravillas.** Los Parques Nacionales y los bienes Patrimonio de la Humanidad de España.
- **Rutas comerciales.** Las 30 mayores corrientes de mercancías por carretera entre comunidades, dibujadas como
  arcos de caravana.
- **Lentes.** Colorean el mapa por densidad, crecimiento, renta, paro, PIB por habitante, alquiler, valor de la
  vivienda, bosque, cultivo y suelo urbano. La leyenda es un histograma y explica sus límites.
- **Ficha de ciudad.** Haz clic en una ciudad para ver su población, economía, empleo por sector, vivienda y
  ciudades parecidas.
- **Asesores.** Paneles de Energía y recursos, Economía, Población, Prosperidad y vivienda, Conocimiento,
  Territorio, Defensa, Comercio y Cultura, conectados con el mapa en los dos sentidos. El **Explorador** convierte
  cualquier columna de comunidades, provincias o ciudades en una tabla y un gráfico de dispersión.
- **Compartir y moverse.** Cada vista tiene su enlace. Busca con `/` y pulsa `?` para ver la ayuda del teclado.
  Funciona en el móvil.

## Cómo ponerlo en marcha

Necesitas [uv](https://docs.astral.sh/uv/), que se descarga él solo un Python adecuado (3.11 o más). No hay que
instalar nada más.

```bash
uv run python -m pipeline serve        # http://127.0.0.1:8765
```

Los datos ya construidos (`web/data/`, unos 2 MB) vienen incluidos, así que no hace falta nada más. La carpeta
`web/` es una web estática que se puede subir a cualquier alojamiento (GitHub Pages, Netlify…).

Para volver a generar los datos desde los organismos que los publican:

```bash
uv run python -m pipeline all          # descargar (con caché) → procesar → construir web/data/*.json → comprobar
```

El país se elige en `pipeline/core/region.py`: `CIV_REGION=spain` (el valor por defecto) o `usa`.

## Cómo funciona

```
pipeline/
  core/       piezas comunes: descargas con caché y registro de procedencia, proyección, rejilla de hexágonos
  sources/    un módulo por fuente de datos: fetch() descarga, process() → data/interim/<id>.json
  build/      constructores que llevan los datos al mapa de hexágonos → web/data/*.json
              (los de España acaban en _es.py)
  check.py    comprueba web/data y escribe un informe de calidad de los datos
tests/        pruebas (solo biblioteca estándar)
web/
  js/         la aplicación: cámara, hexágonos, dibujo del mapa (render/), paneles (ui/),
              extensiones (ext/: ficha de ciudad, asesores, capas del mapa)
  data/       los JSON que carga el navegador
docs/         DATA_CONTRACTS.md: la forma de cada fichero de web/data
```

Los datos siempre siguen el camino **fuente → interim → constructor → web/data**:

- Las **fuentes** no saben nada de hexágonos ni de la interfaz: convierten los ficheros de cada organismo en JSON
  ordenado.
- Los **constructores** colocan esos datos en la rejilla de hexágonos. Declaran lo que necesitan (`REQUIRES`) y lo
  que producen (`PRODUCES`), y se ejecutan en orden.
- **`catalog`** escribe `sources.json`, la bibliografía del Almanaque, con la dirección, la fecha y la huella de
  cada fichero descargado.

### Órdenes

```bash
uv run python -m pipeline list                        # fuentes y constructores
uv run python -m pipeline fetch [fuente …]            # descargar (con caché; --force para volver a bajar)
uv run python -m pipeline process [fuente …]          # ficheros → data/interim/<fuente>.json
uv run python -m pipeline build [constructor …]       # interim → web/data
uv run python -m pipeline check                       # comprobar web/data
uv run python -m pipeline all [--offline]             # todo seguido
uv run python -m pipeline serve [--port 8765]         # servir web/
uv run python -m pipeline package                     # spainciv.zip: la web para subir, con el código dentro
uv run python -m unittest discover -s tests           # pruebas
```

## Fuentes de datos

Todas son públicas y ninguna pide clave. El Almanaque de la aplicación da los ficheros exactos, sus direcciones y
sus limitaciones.

| Fuente | Organismo | Para qué |
|---|---|---|
| Límites NUTS 2024 y municipios LAU | Eurostat GISCO | Tierra y mar, comunidades y provincias, población de las ciudades |
| Nomenclátor GeoNames | GeoNames | Posición de las ciudades |
| Cuentas económicas regionales | Eurostat | Oro (PIB), trabajadores por sector |
| Encuesta de Población Activa | INE | Paro |
| Atlas de Distribución de Renta de los Hogares | INE | Renta |
| SERPAVI y Valor Tasado de Vivienda | Ministerio de Vivienda y Agenda Urbana | Alquiler y valor de la vivienda |
| Encuesta Permanente de Transporte de Mercancías por Carretera | Ministerio de Transportes | Rutas comerciales |
| CORINE Land Cover 2018 | Copernicus / AEMA, servido por el IGN | Tipo de terreno |
| ETOPO1 | NOAA | Relieve y profundidad del mar |
| Natural Earth 1:10m | Natural Earth | Países vecinos, ríos, lagos, carreteras y ferrocarril |
| Puertos y aeropuertos | Eurostat (Puertos del Estado y AENA); OurAirports | Puertos y aeropuertos |
| Instalaciones militares | OpenStreetMap | Capa militar |
| Patrimonio de la Humanidad y Parques Nacionales | Wikidata | Maravillas |

### Cómo leer el mapa

El mapa está hecho para que sea divertido, pero los números son reales, así que conviene saber dónde acaba la
metáfora del juego:

- **Los rendimientos son nombres para cifras reales.** El Oro es el PIB; la Comida, la Producción, la Ciencia y la
  Cultura son trabajadores por sector.
- **Las posiciones son esquemáticas.** Cada hexágono mide unos 130 km². Las carreteras y el tren son un dibujo
  simplificado, no un mapa exacto.
- **Lo que falta, falta:** un dato que no existe queda vacío, nunca a cero.
- **Las selecciones siguen reglas, no opiniones.** Las maravillas, las bases y las rutas comerciales se eligen con
  reglas que están escritas en los propios ficheros de datos y que la aplicación muestra.

## Origen y créditos

SpainCIV es una adaptación a España de **usaciv**, de Pablo Mayrgundter
([pablo-mayrgundter.github.io/usaciv](https://pablo-mayrgundter.github.io/usaciv/)), que a su vez parte del original
de Andrej Karpathy ([karpathy.ai/usaciv](https://karpathy.ai/usaciv)). El código de Estados Unidos sigue en el
proyecto y se puede construir con `CIV_REGION=usa`.

Adaptación a España: **Albert Virgili Moreno** ([github.com/avirgili](https://github.com/avirgili)).

El código tiene licencia MIT (ver [LICENSE](LICENSE)). La licencia cubre el código, no los datos: cada fuente
tiene sus propias condiciones, que se citan en el Almanaque. Los datos de OpenStreetMap son © de sus colaboradores,
con licencia ODbL.

El aspecto está inspirado en los juegos de estrategia 4X, pero todos los dibujos, iconos y texturas son originales
y están hechos con código. Este proyecto no tiene relación con ninguna editorial de videojuegos.
