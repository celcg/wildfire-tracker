# Plan: riesgo de incendio en Galicia

Actualizado: 2026-12-26.
Estado: decisiones confirmadas; R1 a R4 terminadas en local, sigue R5.
Plan general: [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md).
Sustituye al objetivo de probabilidades, [archivado aquí](docs/archive/viirs-probability/README.md).

## 1. Objetivo

Mostrar, para hoy y mañana, el **nivel de riesgo** de cada una de las 148 zonas
de Galicia y **explicar qué lo causa**: sequedad, viento, humedad, lluvia y
vegetación.

El nivel indica lo favorables que son las condiciones para que un fuego prenda y
se extienda. No dice si habrá un incendio. La web no mostrará probabilidades ni
porcentajes de incendio.

## 2. Decisiones confirmadas (2026-12-26)

| Tema | Decisión |
| --- | --- |
| Qué es el riesgo | Peligro meteorológico; la vegetación acompaña como información |
| Índice | FWI, el índice canadiense que usa EFFIS |
| Niveles | Umbrales fijos de EFFIS |
| Vegetación | Se muestra como información. No cambia el nivel, porque no mejoró al FWI en R4 |
| Horizonte | Hoy y mañana |
| Mapa | Se abre en riesgo; la temperatura pasa a ser una capa secundaria |
| Al pulsar una zona | Nivel y motivos |
| Contexto | Detecciones de satélite y enlace al índice oficial de la Xunta (IRDI) |
| Meteorología | Un punto por zona: 148, en lugar de los 12 actuales |
| Validación | Cálculo contrastado con valores de referencia y prueba con años pasados |
| Si la vegetación no mejora al FWI | Se publica solo el FWI; la vegetación queda como información |
| Modelo anterior | Archivado y documentado, no borrado |

## 3. Cálculo

### 3.1 Niveles

| FWI | Nivel |
| --- | --- |
| Menos de 5,2 | Muy bajo |
| De 5,2 a menos de 11,2 | Bajo |
| De 11,2 a menos de 21,3 | Moderado |
| De 21,3 a menos de 38,0 | Alto |
| De 38,0 a menos de 50,0 | Muy alto |
| 50,0 o más | Extremo |

Los umbrales son los [publicados por Climate-ADAPT](https://climate-adapt.eea.europa.eu/en/metadata/indicators/fire-weather-index-days-with-high-fire-danger-2011-2099?set_language=en)
para las clases europeas. EFFIS menciona además «muy extremo» en su mapa actual;
aquí queda dentro de «Extremo».

### 3.2 Entradas del FWI

El FWI se calcula cada día con los valores del mediodía y arrastra la sequedad de
los días anteriores. Por cada zona hacen falta:

- temperatura, humedad y viento a 10 m a las 12:00 UTC, cerca del mediodía solar
  de Galicia;
- lluvia de las 24 horas anteriores;
- el estado de sequedad del día previo (códigos FFMC, DMC y DC).

Dos errores que las pruebas deben impedir:

- El FWI usa el viento en **km/h**; el código actual lo pide en m/s.
- Los resúmenes actuales guardan máximos y mínimos del día. No sirven como
  valores del mediodía: hay que usar los datos horarios.

**Sequedad acumulada.** Se recalcula en cada actualización con 120 días de
meteorología previa, sin guardar estado entre ejecuciones. Un fallo de un día no
deja huella en los siguientes. R2 comparó distintos periodos en 480 casos de
verano: con 90 días el nivel cambiaba en el 0,6 % y con 120 en ninguno.

### 3.3 Vegetación

**No se aplica al nivel publicado**: no superó la prueba de R4. Se conserva aquí lo
que se probó.

Se usa la parte de cada zona cubierta por bosque y matorral según el Mapa Forestal
de España. Tabla aprobada el 2027-01-01, **antes** de compararla con detecciones:

| Bosque y matorral | Efecto | Zonas |
| --- | --- | ---: |
| Menos del 50 % | Baja un nivel | 22 |
| Del 50 % al 80 % | No cambia | 84 |
| Más del 80 % | Sube un nivel | 38 |
| No se puede saber | Se mantiene el nivel del FWI y se indica | 4 |

En esas cuatro zonas falta cartografía suficiente para cambiar el tramo. Los
cortes son una decisión del proyecto, no un estándar oficial. El resultado nunca
sale de la escala.

## 4. Datos y coste

[Open-Meteo gratuito](https://open-meteo.com/en/terms) permite, para uso no
comercial, menos de 10.000 llamadas al día, 5.000 por hora y 600 por minuto.

| Uso | Peso |
| --- | --- |
| Una actualización: 148 puntos, 120 días previos, hoy y mañana | 520 (medido) |
| Un año de histórico para validar | unas 1.550, repartidas en lotes (estimado) |

Open-Meteo indica el coste en la cabecera `X-RateLimit-Cost`. El 2026-12-26 se
comprobó que cada punto cuenta por separado y que el peso crece con los días
pedidos. Dos actualizaciones no caben en el mismo minuto: el límite es de 600.
**Si una necesidad nueva no cabe en la cuota gratuita, se pregunta antes de seguir.**

El almacenamiento sigue en el bucket privado actual. La previsión de Galicia
tiene un máximo propio de 200 lecturas al día y se consulta cada 30 minutos.

## 5. Fases

### R1. Meteorología de 148 puntos

- [x] Comprobar la cuota con una petición pequeña y luego con las 148 zonas.
- [x] Obtener datos horarios y extraer los valores del mediodía y la lluvia.
- [x] Rechazar datos incompletos, fechas equivocadas y unidades inesperadas.

Hecho el 2026-12-26 en `noon_weather.py`: 148 zonas completas y sin huecos.
Todavía no se usa en la web.

Cierre: 148 zonas completas para hoy y mañana, dentro de la cuota.

### R2. Cálculo del FWI

- [x] Implementar los seis componentes a partir de las
  [ecuaciones oficiales de 1985](https://climatelibrary.ecc.gov.nt.ca/dataset/c36897fc-7ee0-44ea-9e8a-3b2147911139/resource/a4df620a-52bc-4a78-afed-2e6a8dd226d4/download/fwi_equation_19973.pdf).
- [x] Contrastar con el conjunto de prueba estándar que distribuye
  [cffdrs](https://cran.r-project.org/web/packages/cffdrs/refman/cffdrs.html),
  comprobando antes que ambos siguen la misma versión de las ecuaciones.
- [x] Medir la influencia del valor inicial de sequedad.
- [x] Probar los límites exactos de cada nivel.

Hecho el 2026-12-28 en `fire_weather.py`. Coinciden los 294 valores del ejemplo
impreso en el informe de 1985. `cffdrs` usa una constante algo más precisa y su FWI
difiere como máximo en 0,25 en ese ejemplo. Todavía no se usa en la web.

Cierre: coincide con los valores de referencia dentro del redondeo publicado.

### R3. Vegetación

- [x] Revisar el reparto de cobertura y fijar los cortes de la tabla.
- [x] Aplicar el ajuste y guardar los dos niveles: FWI solo y FWI con vegetación.

Hecho el 2027-01-01 en `risk_level.py` y `ml/config/galicia-vegetation.json`.

Cierre: tabla escrita y con fecha antes de empezar R4.

### R4. Prueba con años pasados

Reglas fijadas el 2027-01-01, antes de ver los resultados:

- **Datos:** 148 zonas; del 31 de marzo al 31 de diciembre de 2024 y todo 2025.
  Las detecciones disponibles empiezan en esa fecha de 2024. Una zona y un día
  cuentan una vez, aunque haya varias detecciones.
- **El FWI pasa** si en los dos años la parte de detecciones en nivel «Alto» o
  superior es al menos 1,5 veces la parte del tiempo pasada en esos niveles.
- **La vegetación pasa** si, señalando el mismo 10 % de días y zonas, recoge más
  detecciones que el FWI solo en los dos años; si no recoge menos al señalar cada
  día el 10 % de las zonas; y si la mejora conjunta sigue siendo mayor que cero en
  un intervalo del 95 % calculado por semanas.
- Se informa por separado de junio a septiembre y del resto del año.

- [x] Ejecutar la prueba con `risk_validation.py`.

**Resultado del 2027-01-01: el FWI pasa y la vegetación no. Se publica solo el FWI.**

| FWI, nivel «Alto» o superior | 2024 (desde el 31 de marzo) | 2025 |
| --- | ---: | ---: |
| Días y zonas con detección | 58 | 322 |
| Parte del tiempo en esos niveles | 6,4 % | 11,1 % |
| Parte de las detecciones en esos niveles | 39,7 % | 76,4 % |
| Relación (mínimo exigido: 1,5) | 6,2 | 6,9 |

Agosto de 2025 reúne 238 de las 322 detecciones de ese año. Sin ese mes, la
relación de 2025 es 6,6.

| Detecciones recogidas señalando el 10 % | FWI solo | Con vegetación |
| --- | ---: | ---: |
| 2024 | 48,3 % | 46,6 % |
| 2025 | 73,0 % | 74,2 % |
| Los dos años juntos | 72,4 % | 70,3 % |
| Cada día, los dos años | 26,1 % | 25,8 % |

Límites que la web debe contar:

- Fuera de junio a septiembre el FWI casi nunca llega a «Alto». De las 48
  detecciones de esos meses, solo 2 estaban en nivel alto. Un nivel bajo en
  invierno no descarta quemas ni incendios.
- Parte del acierto se debe a la época del año: distingue mejor los días
  peligrosos que la zona concreta dentro de un mismo día.
- Son detecciones de satélite, no incendios confirmados, y 2024 tiene pocas.

Si la vegetación no pasa, se publica solo el FWI. Si el FWI tampoco pasa, no se
publica y se consulta. Las cifras sirven para comprobar el índice y no se
presentan como probabilidad.

### R5. Archivo y servidor

- [ ] Publicar por zona: FWI, nivel, motivos, vegetación, hora de
  cálculo y versión. Usar un `forecast_scope` nuevo.
- [ ] Mantener el rechazo de cualquier campo `probability`.
- [ ] Decidir si la previsión de mañana se recalcula al convertirse en la de hoy.
  Hoy los archivos por fecha no se pueden sustituir.
- [ ] Mantener la vista de temperatura mientras no haya archivo de riesgo.

Cierre: un archivo incompleto o no válido nunca sustituye al último correcto.

### R6. Mapa

- [ ] Abrir en riesgo, con selector de hoy y mañana y leyenda de seis niveles
  que no dependa solo del color.
- [ ] Al pulsar una zona, mostrar el nivel, los motivos en palabras sencillas y
  la cubierta de bosque y matorral como dato informativo.
- [ ] Mostrar detecciones y enlace al IRDI, con el aviso de que esta web no es
  una fuente oficial.
- [ ] Textos en español, gallego e inglés; teclado y móvil.

Cierre: pruebas en móvil y escritorio, incluidos fallos de carga y datos antiguos.

### R7. Publicación

- [ ] Preparar la actualización diaria y revisar el coste.
- [ ] **Pedir autorización directa** antes de cualquier despliegue o cambio en
  Google Cloud o Firebase.

## 6. Límites que la web debe explicar

- El FWI mide condiciones meteorológicas. No conoce causas humanas, quemas
  autorizadas ni medios de extinción.
- Cada zona tiene unos 250 km² y un solo punto meteorológico: puede haber
  diferencias grandes dentro de ella, sobre todo por relieve.
- Es una previsión y puede fallar.
- Para decidir sobre quemas o trabajos en el monte manda el índice oficial.

## 7. Fuera de alcance

Probabilidades, predicción de incendios concretos, propagación, alertas y más de
dos días de previsión.
