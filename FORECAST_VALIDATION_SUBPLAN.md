# Subplan: predicción diaria, contraste y contexto forestal

> **Objetivo sustituido el 2026-12-26.** Ya no se estiman probabilidades. El plan vigente
> es [GALICIA_RISK_PLAN.md](GALICIA_RISK_PLAN.md). Este documento se conserva como registro del
> [experimento archivado](docs/archive/viirs-probability/README.md).

Actualizado: 2026-11-21.
Estado: filtro de etiquetas y generación de candidatos implementados; catálogo real y fuentes por validar.
Rama: `feature/galicia-prediccion`.
Plan padre: [GALICIA_RISK_PLAN.md](GALICIA_RISK_PLAN.md).
Stack y ejecución: [RISK_TECHNOLOGY_AND_DEPLOYMENT_PLAN.md](RISK_TECHNOLOGY_AND_DEPLOYMENT_PLAN.md).
Ese documento concreta tecnologías, pasos locales L1–L4 y publicaciones futuras
P1–P3. Mantiene el contrato y las fases de este subplan; no autoriza despliegues.

## 1. Contrato confirmado y decisiones abiertas

Confirmado por el usuario el 2026-10-10:

- Priorizar exclusivamente el experimento con pronósticos, aunque haya menos
  años. La demostración histórica será una reconstrucción de predicciones;
  el reanálisis existente queda como recurso diagnóstico, no como entregable
  principal ni sustituto del pronóstico.
- Una probabilidad por celda H3 para cada día objetivo.
- Emitir a las 00:00 en `Europe/Madrid`, para el día que acaba de empezar.
  Ejemplo: emisión 10/10 a las 00:00; meteorología anterior del 09/10;
  pronóstico y etiqueta objetivo del 10/10.
- Incorporar meteorología del día anterior y previsión para el día objetivo.
- Añadir contraste con registros oficiales, estudio de focos persistentes o
  mensuales y contexto de montes/bosques.
- Evaluar EGIF, EFFIS, PRTR-España, MFE25 y MeteoGalicia + Open-Meteo antes
  de fijar versiones, proveedores y métodos.
- Admitir observaciones parciales de ayer con indicador de calidad si el método
  queda validado. El mínimo de cobertura se decidirá con evidencia, sin asumir
  que cualquier cantidad de datos permite emitir.
- Excluir de la etiqueta predictiva las detecciones marcadas por la regla
  automática de recurrencia (D6). Conservar la comparación bruta como auditoría.
- Persistencia: 15 días distintos con detección en una ventana móvil de 30 días, sin
  exigir continuidad. Esta precisión sustituye la formulación anterior >15 días.
- Recurrencia: actividad esporádica en cada uno de cuatro meses consecutivos;
  registrar presencia mensual sin exigir actividad diaria.
- Comparar radios de 500 y 1.000 metros y seleccionar uno para el experimento.
- Medir ambos radios desde un centro fijo por foco; no agrupar por cadenas de
  vecinos que puedan extenderse más allá del radio.
- Comparar toda Galicia con variables de bosque/matorral frente a un ámbito
  de celdas con suficiente bosque/matorral; en ambas variantes predecir cualquier
  detección de la celda. Elegir una opción tras evaluarlas; umbral aún pendiente.
- Mantener trabajo local y servicios gratuitos preferidos. Cualquier
  despliegue o escritura cloud exige la autorización directa ya acordada.

Decisiones registradas y aspectos pendientes; no se fijarán valores por defecto
silenciosos. D1–D4 ya tienen una dirección confirmada por el usuario:

| ID | Decisión | Pregunta o alternativas |
| --- | --- | --- |
| D1 | Persistencia | Confirmado: 15 días distintos con detección en una ventana móvil de 30 días. Contar fechas locales únicas; varias detecciones en un día cuentan como un solo día. |
| D2 | Recurrencia | Confirmado: actividad esporádica durante cuatro meses seguidos, con presencia en cada mes. No se ha fijado un máximo de frecuencia para «esporádica». |
| D3 | Misma zona | Confirmado: radio de 500 o 1.000 m desde un centro fijo por foco. Comparar y elegir uno con entrenamiento/validación. Proponer cómo fijar centros y resolver solapes antes de implementar. |
| D4 | Papel de vegetación | Confirmado: toda Galicia frente a celdas con suficiente bosque/matorral; en ambos casos cualquier detección en la celda es positiva. Acordar clases, denominador y umbral de cobertura tras inspeccionar MFE25. |
| D5 | Cobertura mínima para datos parciales | Emisión parcial autorizada condicionada a validación; acordar umbral y comportamiento bajo ese mínimo tras el piloto. |
| D6 | Exclusión de focos recurrentes | Decisión del 2026-11-22: excluir por regla automática. Hasta seleccionar radio, excluir detecciones que integran candidatos con ambos radios. No equivale a confirmar origen industrial. |
| D7 | Fuentes definitivas y partición temporal | Elegir después del piloto de acceso, cobertura, licencias, latencia y procedencia del pronóstico. |

La etiqueta predictiva es cualquier detección VIIRS S-NPP nominal/alta que
permanezca tras aplicar la exclusión automática por recurrencia, incluida
actividad que continúa. D4 cambia la población de celdas. La etiqueta bruta
se conserva como control de auditoría.

## 2. Tiempo: qué podía saberse al emitir

Definir D como fecha local objetivo y E como su medianoche en Europe/Madrid.

- Observaciones anteriores: intervalo local [D-1 00:00, D 00:00).
- Pronóstico: intervalos válidos dentro de [D 00:00, D+1 00:00), procedentes
  de una ejecución disponible antes de E.
- Etiqueta FIRMS: convertir cada instante UTC a Europe/Madrid y agrupar por D.
- Guardar instantes en UTC y fechas objetivo con zona explícita. Un día local
  puede tener 23 o 25 horas; no exigir siempre 24 registros.
- Guardar `run_initialized_at`, `available_at` si está acreditado,
  `retrieved_at`, `valid_at`, `issued_at`, modelo y versión.
  El momento de descarga actual de un archivo no demuestra su disponibilidad
  histórica. Inicialización tampoco equivale a publicación.
- Agregar temperatura máxima, humedad mínima/media, viento máximo y lluvia
  de ayer; agregar las mismas magnitudes pronosticadas para D.
- La lluvia antecedente de siete días, si se conserva, cubre D-7…D-1.
  Exigir calendario completo, contar días válidos y expresar cobertura.

Riesgo a resolver en el piloto: a E la última observación de ayer o su resumen
pueden no estar publicados. No completar con reanálisis posterior ni atrasar
la emisión declarada. Guardar cobertura y latencia; consultar D5 si ocurre.
Un archivo de observaciones revisadas debe identificarse como tal, no como
prueba de lo disponible a medianoche.

Los resultados de reanálisis del código actual no satisfacen este contrato.
La muestra meteorológica de 2025 descargada anteriormente verificó el servicio,
no constituyó entrenamiento ni evaluación de modelos.

## 3. Fuentes específicas y acceso

Fuentes consultadas el 2026-10-10. Evaluación autorizada; elección definitiva
pendiente. Una página/documentación accesible no equivale a un dataset validado.

| Fuente | Papel propuesto | Acceso y limitación que comprobar |
| --- | --- | --- |
| [FIRMS Area API](https://firms.modaps.eosdis.nasa.gov/api/area/) | Etiqueta satelital S-NPP estándar | Cliente local existente; clave en entorno; disponibilidad por fecha, tipo de fuente si existe y huecos documentados. |
| [EGIF — MITECO](https://www.miteco.gob.es/es/biodiversidad/temas/incendios-forestales/estadisticas-datos.html) | Contraste administrativo principal | Buscador enlazado con exportación Excel/XML; datos consolidados por provincia. Auditar coordenadas, precisión, fechas y cobertura gallega; no garantizar 2025 completo. |
| [EFFIS Data and services](https://forest-fire.emergency.copernicus.eu/applications/data-and-services) | Perímetros y contraste complementario | Descargas actuales y solicitud para determinados históricos. No se enviará una solicitud en nombre del usuario sin su instrucción. Registrar sensores y cobertura: no es una referencia exhaustiva ni necesariamente independiente de VIIRS. |
| [PRTR-España, complejos industriales](https://ca.prtr-es.es/informes/facilitylevel.aspx) | Corroborar proximidad de instalaciones | Consulta/exportación por año, actividad y territorio. Verificar coordenadas y años efectivos; proximidad no confirma el origen del foco y ausencia no lo descarta. |
| [MFE25 Galicia — MITECO](https://www.miteco.gob.es/gl/cartografia-y-sig/ide/descargas/biodiversidad/mfe_galicia.html) | Cobertura forestal y matorral | SHP/GML descargables; ficha consultada indica actualización 31/12/2011. Revisar metadatos provinciales, fecha de referencia y diccionario antes de fijar versión. |
| [MFE25, definición](https://www.miteco.gob.es/es/cartografia-y-sig/ide/descargas/biodiversidad/mfe.html) | Interpretar clases y cobertura | Tipos de uso, cobertura y especies. Diferenciar bosque, otras superficies forestales y uso administrativo del término monte. |
| [CORINE Land Cover 2018](https://land.copernicus.eu/en/products/corine-land-cover/clc2018) | Alternativa/comprobación de usos del suelo | 44 clases, unidad mínima cartografiable de 25 ha. No sustituir MFE25 sin decisión; año de referencia y publicación se validarán por separado. |
| [MeteoGalicia, documentación JSON](https://www.meteogalicia.gal/datosred/infoweb/meteo/docs/rss/NovidadesJSON_es.pdf) | Candidato a observaciones de ayer | Documenta servicios de estaciones diarios/horarios; documento antiguo. Endpoint vigente, archivo histórico, calidad, licencias y latencia todavía sin verificar. |
| [Open-Meteo Single Runs](https://open-meteo.com/en/docs/single-runs-api) | Pronóstico identificado por ejecución | IFS HRES desde marzo de 2024; otros modelos desde abril de 2026 según documentación. La documentación describe parte de IFS como hindcasts: comprobar qué ejecuciones son operativas originales y cuáles reconstrucciones. |
| [Open-Meteo Previous Runs](https://open-meteo.com/en/docs/previous-runs-api) | Alternativa por anticipación fija | Auditar cobertura por modelo y equivalencia al corte local; un desfase nominal no demuestra disponibilidad a E. |
| [Open-Meteo Forecast](https://open-meteo.com/en/docs) | Captura futura de predicciones meteorológicas | Congelar respuesta, modelo y momento de captura; no consultar posteriormente el “último pronóstico” para reconstruir el pasado. |
| [Open-Meteo condiciones](https://open-meteo.com/en/terms) | Encaje gratuito y licencias | Validar cuotas y finalidad antes de lotes; atribución, caché y coste estimado en manifiesto. |

Evaluar solicitudes piloto, sin descargas masivas ni contratación. Guardar URL
de recurso exacto, versión, hash, CRS, licencia/atribución, fechas de cobertura,
campos disponibles, datos faltantes y fecha de comprobación en un registro.
Si EGIF no permite el contraste celda/día, publicar el nivel de agregación
posible y dejar ese criterio abierto, sin inventar precisión.

## 4. Arquitectura propuesta dentro de Wildfire

Reutilizar `ml/`, Parquet, manifiestos y la malla existente. Los nombres nuevos
de módulos y contratos siguientes son propuestas revisables en F0; no indican
código ya construido ni introducen otra plataforma.

```mermaid
flowchart TD
    F[FIRMS original] --> N[Normalización y fechas locales]
    N --> S[Estudio de focos persistentes y recurrentes]
    I[PRTR y usos del suelo] --> S
    N --> L[Etiquetas versionadas por celda y día]
    S --> L
    O[EGIF y EFFIS] --> A[Contraste externo y cobertura]
    L --> A
    V[MFE25 y límite de Galicia] --> C[Fracciones por celda]
    Y[Observaciones de ayer] --> T[Control de disponibilidad a medianoche]
    P[Pronósticos por ejecución] --> T
    C --> X[Variables disponibles al emitir]
    T --> X
    L --> DS[Dataset de entrenamiento]
    X --> DS
    DS --> M[Ajuste y evaluación temporal]
    A --> E[Informe externo de evaluación]
    M --> E
    M --> R[Inferencia local y GeoJSON versionado]
    R --> API[FastAPI lee artefactos]
    API --> UI[React Leaflet y explorador existente]
```

La auditoría oficial evalúa etiquetas y resultados; sus perímetros finales,
duraciones finales y confirmaciones posteriores no son variables predictoras.
La flecha del estudio de focos hacia etiquetas requiere una política aprobada;
la versión bruta se conserva siempre.

| Módulo propuesto | Responsabilidad | Artefacto/clave |
| --- | --- | --- |
| `official_events.py` | Importar EGIF/EFFIS, precisión y cobertura | `official_events.parquet`: fuente + event_id; tiempos y geometría con precisión explícita |
| `thermal_sources.py` | Días únicos, rachas, recurrencia y revisión PRTR | `thermal_sites.parquet` y `site_evidence.parquet`: site_id, evidence_cutoff, rule_version |
| `land_cover.py` | Intersección métrica de clases con Galicia y H3 | `cell_land_cover.parquet`: celda + versión + vigencia |
| `weather_observations.py` | Calidad, cobertura y publicación de ayer | `weather_observations.parquet`: estación/punto + valid_at + revisión |
| `weather_forecasts.py` | Seleccionar una ejecución disponible antes de E | `forecast_runs.parquet`: modelo + run + punto + valid_at |
| `features.py` | Join por emisión y agregados temporales explícitos | `features.parquet`: celda + issued_at + target_date |
| `labels.py`, `dataset.py` existentes | Extender calendario/etiquetas y conservar originales | `label_detection_raw`, etiqueta del experimento, estado, versión; salida distinta del dataset UTC anterior |
| `validation.py` | Emparejar observaciones/eventos y evaluar modelos | `event_matches.parquet`, métricas y casos auditados |

Guardar separadamente `target_timezone`, `label_version`,
`feature_schema_version`, cobertura y hashes. Identificador del punto
meteorológico debe incluir proveedor, coordenadas efectivas y método;
no deduplicar estaciones o píxeles de modelos distintos por cercanía.

Propuesta de variables forestales: fracciones de arbolado, matorral, cultivo,
artificial y superficie no clasificada sobre la parte gallega de cada celda.
La suma y el denominador se validarán. Distancia a industria es evidencia para
auditoría; su inclusión predictiva requiere decisión. Antigüedad de cartografía
y cambios tras incendios deben evaluarse para evitar usar información futura.

## 5. Hitos específicos y criterios de cierre

Todos los hitos nuevos permanecen abiertos. Secuencia:
contrato inicial F0 → piloto F1 → contrato de comparaciones F0 → F2/F3/F4
→ F5 → selección y evaluación F6 → F7 → F8. F1 investiga cobertura sin
necesitar antes D7. F0 fija candidatos y criterios. El radio y el ámbito se
seleccionan con validación, y se congela el catálogo de atribución industrial
antes del test. El trabajo documental puede avanzar con preguntas abiertas.

### F0 — Fijar el experimento

- [x] Registrar las decisiones del usuario para D1–D4: días acumulados,
  cuatro meses, comparación 500/1.000 m y comparación de ámbitos forestales.
- [ ] Cerrar los detalles necesarios para ejecutar D1–D7, apoyados en el
  piloto; registrar candidatos y criterios sin exigir que una comparación
  tenga ganador antes de ejecutarla.
- [ ] Fijar el intervalo local del objetivo, etiqueta, política industrial y
  forestal, disponibilidad de ayer y modelo meteorológico candidato.
- [ ] Registrar qué periodos fueron inspeccionados y reservar test antes de
  explorar etiquetas, recurrencia o rendimiento en ellos.

Entrega: contrato versionado. Cierre: ningún parámetro que cambie el objetivo
o la población queda implícito; las alternativas por comparar están enumeradas
y el protocolo de elección está fijado, aunque todavía no exista un ganador.

### F1 — Piloto verificable de las fuentes

- [ ] Descargar muestra FIRMS autenticada; verificar estándar S-NPP y cobertura.
- [ ] Obtener muestra EGIF de Galicia y comprobar precisión espacial/temporal,
  cobertura por provincia/año y diccionario; probar acceso EFFIS complementario.
- [ ] Comprobar muestra PRTR, metadatos MFE25 y observaciones de MeteoGalicia.
- [ ] Comparar archivo meteorológico por ejecución con corte de medianoche,
  distinguiendo reanálisis, hindcast reconstruido y pronóstico operativo.
- [ ] Medir faltantes, retrasos, volumen y cuotas; presentar proveedor,
  versión, periodo y partición temporal candidatos al usuario.

Entrega: `source_audit.md` y `coverage_matrix.csv`.
Cierre: cada fuente obligatoria tiene muestra válida o limitación documentada;
no se promete backtest operativo si no puede reconstruirse la disponibilidad.

### F2 — Contraste con incendios oficiales

- [ ] Construir correspondencias espacio/tiempo por evento, con tolerancias
  justificadas y aprobadas. Un punto de inicio no es un perímetro completo.
- [ ] Distinguir coincidencia, sin coincidencia y no evaluable por precisión
  o cobertura. Ausencia en EGIF no demuestra ausencia de incendio.
- [ ] Si solo hay fecha de inicio, no inventar los días activos ni convertir
  toda la duración estimada en etiqueta diaria.
- [ ] Evaluar detecciones e incidencias por separado, evitando contar muchos
  píxeles del mismo incendio como confirmaciones independientes.
- [ ] Comparar por tamaño, provincia, época y cobertura del registro.

Entrega: tabla de correspondencias e informe de casos y sesgos.
Cierre: cada afirmación de confirmación tiene referencia y precisión; EFFIS
no se presenta como validación completamente independiente de FIRMS.

### F3 — Estudio de actividad térmica persistente o mensual

- [ ] Comparar sitios con centro fijo y radios de 500 y 1.000 m antes de
  agregar a H3 r5; medir fusiones de focos distintos, fragmentación y
  corroboración externa. Elegir un solo radio sin consultar el test reservado.
  No unir toda una celda por compartir ID.
- [ ] Medir días únicos, duración entre extremos, racha consecutiva,
  meses con detección, huecos y dispersión espacial; no confundir métricas.
- [ ] Evaluar por separado 15 días distintos en una ventana móvil de 30 días y actividad
  esporádica presente en cuatro meses consecutivos, según D1/D2; deduplicar
  detecciones del mismo día. Distribución día/noche y FRP sirven de auditoría.
- [x] Generar exclusiones reproducibles por recurrencia bajo D6 y guardar
  los IDs, la regla aplicada y su disponibilidad. Persistencia también puede
  corresponder a incendios prolongados, rescoldos o quemas vegetales repetidas.
- [ ] Auditar la etiqueta bruta frente a la etiqueta filtrada, contando
  positivos retirados y posibles incendios forestales descartados.
- [ ] Para uso predictivo calcular evidencias solo hasta E; revisar historial
  completo sirve para auditoría posterior, nunca para limpiar el pasado
  utilizando futuras detecciones del test. Fijar reglas con entrenamiento.

Entrega: catálogo de candidatos, lista de exclusiones e informe de sensibilidad.
Cierre: exclusiones reversibles y versionadas, con impacto cuantificado.
Un foco recurrente no excluye una celda completa.

### F4 — Variables forestales y meteorología disponible al emitir

- [ ] Preparar las dos opciones aprobadas en D4: toda Galicia con variables
  forestales y celdas que superen una cobertura de bosque/matorral acordada.
  Conservar cualquier detección como positivo en ambas. Acordar clases,
  denominador, umbral, versión forestal y método de muestreo meteorológico.
- [ ] Calcular fracciones forestales, matorral y restantes usos; comprobar
  costa, solapes, zonas sin cartografía y antigüedad.
- [ ] Agregar ayer y previsión del día objetivo separadamente, con sus
  unidades, cobertura horaria, procedencia y disponibilidad a E.
- [x] Seleccionar el run IFS con margen y cobertura. Comprobar las alternativas
  con los datos de los dos retrasos detectados en el piloto.
- [ ] Implementar D5; verificar días de 23/25 horas, final de mes/año,
  publicación retrasada, estación distante y pronóstico ausente.
- [ ] No sustituir huecos de previsión por tiempo realmente observado después.

Entrega: tablas espaciales y meteorológicas con informe temporal.
Cierre: ninguna entrada del modelo requiere conocer el futuro y todas las
celdas tienen cobertura medida, aunque no todas puedan emitir predicción.

### F5 — Dataset del experimento con pronósticos

- [ ] Elegir periodo y cortes tras F1 y confirmación del usuario; los cortes
  antiguos 2018–2023/2024/2025 no se heredan automáticamente.
- [ ] Integrar fuentes, etiqueta aprobada y variables por emisión.
- [ ] Actualizar esquema, claves, caché por petición completa y manifiestos.
- [ ] Verificar calendario completo, días ausentes, warm-up de antecedentes,
  duplicados, reconciliación y reproducción desde caché.
- [ ] Fijar imputación en entrenamiento y bloquear variables contemporáneas
  observadas, FRP objetivo, confirmaciones posteriores y cartografía futura.

Entrega: dataset y ficha de procedencia reproducibles.
Cierre: pruebas de corte temporal y controles de calidad aprobados antes de ML.

### F6 — Modelos y evaluación reservada

- [ ] Comparar baseline estacional, regresión logística y XGBoost con las
  mismas filas; los dos modelos son candidatos, sin ganador predeterminado.
- [ ] Comparar ayer solo, pronóstico solo, combinación y combinación +
  vegetación, manteniendo la misma etiqueta para medir valor añadido.
- [ ] Evaluar sensibilidad al tratamiento industrial; si cambia la etiqueta,
  informar población y prevalencia en vez de comparar AP directamente.
- [ ] Comparar los dos ámbitos de D4 con los mismos cortes temporales;
  informar cobertura, población, prevalencia y rendimiento en el subconjunto
  común. Elegir un ámbito con validación y congelarlo antes del test; no elegir
  por AP bruta entre poblaciones distintas. Documentar también el radio elegido.
- [ ] Separar episodios largos entre bloques mediante una política temporal
  aprobada, sin usar el test para ajustar umbrales industriales o modelos.
- [ ] AP, Recall@Top10%, Brier/calibración, incertidumbre por bloques y
  desglose forestal/provincial; auditoría oficial separada por evento.
- [ ] Congelar pipeline antes del test y declarar cualquier limitación del
  archivo meteorológico que impida interpretar resultados como operativos.

Entrega: modelo, ficha, tabla reproducible y auditoría externa.
Cierre: resultados honestos aunque no mejoren el baseline; criterio de mejora
se fija antes de evaluar. Una probabilidad requiere calibración comprobada.

### F7 — Integración local con FastAPI y React

- [ ] Precalcular GeoJSON por objetivo/emisión/modelo; servir con módulos de
  riesgo previstos, sin importar ML al servidor público.
- [ ] Proponer contrato con `issued_at`, fecha/zona objetivo, tipo de etiqueta,
  cobertura, versión y estado; acordarlo antes de implementarlo.
- [ ] React Leaflet conserva detecciones actuales y añade la capa predictiva.
  Mostrar bosque/matorral y candidatos recurrentes en auditoría según alcance
  aprobado; explicar diferencia entre detección y confirmación oficial.
- [ ] Si faltan entradas, distinguir ausencia de predicción de riesgo cero.
  Mantener aislamiento del mapa actual y del histórico BigQuery.

Entrega: demo histórica de pronósticos reconstruidos y evaluación enlazada.
Cierre: una fecha visible corresponde a su emisión y artefacto exactos.

### F8 — Operación, al final y con autorización

Implementación técnica en L4 y P2/P3 del plan de tecnología. La demo histórica
puede publicarse previamente mediante P1, también con autorización directa;
no requiere activar la ejecución diaria.

- [ ] Preparar ejecución idempotente a medianoche Europe/Madrid y manejo DST.
- [ ] Definir qué ocurre si la ejecución se retrasa: no incorporar datos
  posteriores a E manteniendo una falsa emisión de las 00:00.
- [ ] Verificar continuidad del instrumento y cobertura futura antes de
  automatizar; no mezclar satélites nuevos sin otra versión y validación.
- [ ] Preparar costes, configuración, publicación atómica y rollback.
- [ ] Pedir autorización directa para cada despliegue o cambio externo.

Entrega: propuesta operativa revisable; ejecución solo tras autorización.

## 6. Brechas del código actual y siguiente paso

Ya existen normalización FIRMS, malla, clientes, panel UTC y escritor Parquet.
Son piezas reutilizables; no completan F1–F7.

Trabajos requeridos: conversión de etiqueta al día local, disponibilidad a E,
pronósticos por ejecución, auditoría oficial, focos recurrentes, vegetación,
claves con emisión y versión, y pruebas de calendario continuo. Los lags actuales
por filas no bastan si hay huecos; el acumulado debe probar fechas exactas y
siete días previos, también al inicio de la partición.

Siguiente paso: realizar F1 con muestras pequeñas y concretar los detalles
pendientes del contrato. Las comparaciones de D3/D4 ya están autorizadas;
sus elecciones finales requieren evidencia de validación. No entrenar ni
descargar todo el archivo antes del contrato acordado.
Este documento cambia el plan, no la configuración ejecutable ni las etiquetas
existentes. No se han descargado aquí nuevos datasets ni contactado proveedores.

## 7. Arquitectura ejecutable y encaje con el código

Diseño propuesto para implementación incremental; los archivos nuevos de esta
sección todavía no existen. Se mantiene el paquete `ml/src/wildfire_risk` y el
entorno ML separado. Primero se completará una muestra reproducible de extremo
a extremo; después se ampliará al periodo elegido.

### 7.1 Límites y puntos de integración

| Capa | Base existente | Cambio previsto y límite |
| --- | --- | --- |
| Configuración | `ml/config/experiment.toml`, `sources.toml`, `settings.py` | Versionar contrato local, fuentes, cortes, candidatos y selección final; conservar identificable la configuración UTC anterior. No activar proveedores aún no auditados. |
| Ingesta | `firms_client.py`, `firms_archive.py`, `boundary_source.py`, `manifests.py` | Reutilizar transporte, validación y hashes. Añadir adaptadores de observaciones, pronósticos y archivos oficiales; cada fuente conserva su disponibilidad y revisión. |
| Geografía y etiquetas | `h3_grid.py`, `labels.py` | Conservar H3 r5; migrar fechas a Europe/Madrid y distinguir cero detecciones de archivo ausente. Añadir centros fijos y fracciones forestales sin cambiar el significado de H3. |
| Dataset | `dataset.py`, nuevo `features.py` | Separar variables disponibles al emitir de etiquetas posteriores. Reindexar calendarios antes de antecedentes; unir por celda, emisión y versión. |
| Experimento | Nuevos `train.py`, `evaluate.py`, `predict.py` | Una transformación compartida para entrenamiento e inferencia; modelos y preprocesamiento congelados. Notebooks solo para explorar y presentar resultados. |
| Ejecución local | Nuevo `cli.py` | Comandos por etapa y reanudación desde artefactos validados; sin servidor de tareas, base de datos adicional ni plataforma MLOps para la demo. |
| API | `backend/main.py`; nuevos `risk_models.py`, `risk_repository.py`, `risk_routes.py` | Leer artefactos; registrar ruta con protección existente. No entrenar ni llamar a FIRMS/meteorología durante una petición de riesgo. |
| Interfaz | `App.jsx`, `ControlDeck.jsx`, `FireMap.jsx`, `DataExplorer.jsx` | Añadir cliente `riskApi.js`, hook `useRiskData.js` y componente `RiskLayer.jsx`. Reutilizar mapa, controles y selección accesible. |

El `weather_client.py` actual obtiene reanálisis: se conserva como diagnóstico,
sin cambiarle silenciosamente el significado. La ingesta `/internal/ingest` y
BigQuery continúan siendo el histórico de observaciones de la aplicación;
no suministran por sí solos el histórico meteorológico ni las etiquetas del
experimento. Las rutas `/fires`, `/stats` y `/incidents` mantienen sus contratos.

### 7.2 Flujo y almacenamiento local

```text
ml/config/                  contrato y referencias de fuentes versionados
ml/data/raw/<fuente>/        respuestas originales + manifiesto de descarga
ml/data/processed/<version>/ malla, detecciones, sitios, clima y vegetación
ml/data/datasets/<id>/       filas por celda/emisión + etiquetas y particiones
ml/artifacts/<run_id>/       modelo, transformaciones, métricas y ficha
ml/artifacts/risk/<release>/ catálogo y GeoJSON que puede leer FastAPI
```

`ml/data/` y `ml/artifacts/` ya están ignorados en Git. Versionar en el repositorio
el protocolo, contratos, pruebas sintéticas y resúmenes pequeños; guardar junto
al artefacto los manifiestos de ejecución y hashes. No incorporar claves ni URLs
que las contengan a manifiestos o logs.

Cada etapa produce primero un temporal, valida esquema/conteos/hashes y publica
el resultado completo. Una interrupción conserva la versión anterior. La caché
se identifica por fuente, producto/modelo, región/puntos, variables, unidades,
periodo, ejecución meteorológica y versión de transformación; no basta con
identificar un archivo por fecha.

El `run_id` referencia commit, configuración, fuentes, versiones de dependencias
y semilla. Cambiar radio, máscara forestal o política industrial crea otro
experimento; los resultados previos permanecen trazables.

### 7.3 Contratos mínimos entre etapas

| Tabla/artefacto | Identidad y campos relevantes | Control de aceptación |
| --- | --- | --- |
| Detecciones | `detection_id`, instante UTC, fecha local, H3, confianza, fuente | Deduplicación y reconciliación con filas originales; no contar píxeles como incendios independientes. |
| Sitios | `site_id`, centro, radio, fecha de fijación, versión de regla | Toda asignación dentro del radio del centro fijo; solapes resueltos de forma determinista, sin usar posiciones futuras. |
| Evidencia temporal | Sitio, fecha de corte, días únicos en 30 días, presencia por mes, cobertura histórica | Varias detecciones del mismo día cuentan una vez; historial incompleto produce evidencia insuficiente, no ausencia demostrada. |
| Cobertura forestal | H3, versión cartográfica, superficie conocida, fracción bosque/matorral | Fracciones válidas, sin doble conteo; sin cartografía no equivale a no forestal. |
| Clima por emisión | Punto/celda, emisión, variable, tiempo válido, disponibilidad, modelo/run, cobertura | Entrada disponible al corte; variable/unidad y revisión explícitas; falta de pronóstico no se rellena con observaciones futuras. |
| Panel final | H3, emisión, fecha objetivo, versión, estado de etiqueta y elegibilidad | Una fila por clave; etiquetas faltantes separadas de cero; cobertura y exclusiones cuantificadas. |
| Predicción | H3, emisión, fecha objetivo, modelo, probabilidad, calidad, motivo de ausencia | Probabilidad finita entre 0 y 1 o nula con motivo; nunca convertir ausencia de datos en riesgo cero. |

Para una emisión al inicio de D, el ejemplo de ventana causal de persistencia
es D-30…D-1, contado por fechas locales y limitado además por disponibilidad.
Los cuatro meses consecutivos necesitan una historia suficiente y una convención
explícita sobre el mes parcial. Propuesta pendiente: usar cuatro meses naturales
cerrados para la versión disponible al emitir; la auditoría posterior puede
mostrar meses parciales, claramente identificados. No imponer un máximo de
actividad para «esporádica» sin acordarlo.

Dos vistas de sitios: evidencia disponible al emitir y auditoría retrospectiva.
Los hallazgos posteriores pueden explicar resultados, pero no modificar
silenciosamente las decisiones simuladas de fechas anteriores. Los centros se
fijan con información disponible entonces. El generador piloto ordena por
disponibilidad, observación e ID. La primera detección sin centro cercano
ancla un foco. La siguiente se asigna al centro más próximo dentro del radio;
en caso de empate gana el centro creado antes. Compara ambas variantes por
separado en metros (ETRS89 / UTM 29N). Un foco se propone cuando supera
cualquiera de las dos reglas. El recuento mensual usa presencia y conserva el
recuento de días para la revisión, sin fijar un tope para «esporádica».

### 7.4 Servicio y demo: contrato propuesto

- `GET /api/v1/risk?date=YYYY-MM-DD`: conservar la ruta planteada; `date` es
  fecha objetivo en Europe/Madrid. El repositorio selecciona la versión publicada
  explícitamente en el catálogo, sin buscar arbitrariamente el último archivo.
- `GET /api/v1/risk/catalog`: propuesta de listado de fechas disponibles,
  versión y resumen de cobertura para que el selector no adivine fechas.
- `FeatureCollection` con metadatos `issued_at`, `generated_at`, `target_date`,
  `target_timezone`, modelo, etiqueta y versión. En la demo `issued_at` es el
  corte histórico simulado; `generated_at` es la generación real del artefacto.
  Mostrar que se trata de una reconstrucción, no de una emisión histórica real.
- Cada hexágono devuelve ID, probabilidad y estado/calidad; las celdas fuera
  del ámbito seleccionado se distinguen de las celdas elegibles sin datos.
- Propuesta de errores: 422 para fecha inválida, 404 para fecha no publicada,
  503 para artefacto publicado pero inaccesible/inválido. Nunca responder con
  otra fecha como si fuera la solicitada.
- Reutilizar cliente anónimo, App Check, rate limit y CORS del proyecto.
  Validar rutas mediante catálogo y fecha tipada; no aceptar paths del cliente.
  Dejar el contrato acordado antes de implementar rutas o caché nueva.

En `App.jsx`, separar fecha de riesgo de la ventana `days` de observaciones.
Cargar riesgo al seleccionar esa capa; cancelar respuestas antiguas al cambiar
fecha. La caché de riesgo incluye fecha y versión. `DataExplorer` ofrece las
mismas celdas y selección que el mapa; leyenda, calidad y texto explican qué se
predice. Una fecha histórica puede seguir disponible sin ser un dato «viejo»
por haber transcurrido dos horas: no reutilizar sin adaptación el TTL de incendios.

## 8. Fases de ejecución, pasos y puertas de salida

Estas fases descomponen F0–F8; no constituyen otra hoja de ruta independiente.
Cada paso se implementará con un cambio pequeño, sus pruebas necesarias y una
actualización de estado. Estimación de esfuerzo tras el piloto, sin prometer
que la cobertura de datos encaje en cuatro semanas.

| Fase y dependencia | Pasos concretos | Entrega y puerta de salida |
| --- | --- | --- |
| A. Viabilidad y protocolo — F0/F1 | A.1 inventariar configuración/código; A.2 pilotar pronósticos y observaciones al corte; A.3 comprobar FIRMS y muestras oficiales/cartográficas; A.4 presentar fuentes, años y limitaciones; A.5 reservar test y registrar criterios de elección. | Auditoría de fuentes y contrato inicial. No pasar al entrenamiento si no puede distinguirse pronóstico operativo de reconstrucción posterior. |
| B. Base reproducible — A, F5 parcial | B.1 versionar configuración local; B.2 normalizar tiempo/cobertura/manifiestos; B.3 preparar CLI por etapas; B.4 completar una muestra FIRMS → etiqueta local → clima → Parquet. | Una ejecución pequeña repetible desde caché, con calendario y claves validados. Ningún modelo requerido todavía. |
| C. Auditoría y territorio — B, F2/F3/F4 | C.1 importar eventos y cobertura; C.2 fijar protocolo de centros; C.3 generar candidatos 500/1.000 m; C.4 calcular 15/30 días y cuatro meses; C.5 corroborar PRTR/eventos; C.6 intersectar MFE25; C.7 proponer umbral forestal y producir ambas poblaciones. | Catálogos de evidencia, fracciones y reporte comparativo; excluir solo detecciones corroboradas, sin eliminar celdas completas. |
| D. Dataset del experimento — A/B/C, F4/F5 | D.1 construir clima observado/pronosticado por emisión; D.2 validar política de datos parciales; D.3 ensamblar variantes aprobadas; D.4 congelar esquemas y particiones; D.5 ampliar al periodo acordado y auditar descartes. | Dataset versionado, cobertura y ficha; mismas reglas temporales y transformaciones para evaluación e inferencia. |
| E. Selección y evaluación — D, F6 | E.1 baseline estacional y logístico; E.2 comparar radios con evidencia espacial; E.3 auditar el impacto del filtro industrial y comparar ámbitos; E.4 probar aporte de pronóstico/vegetación; E.5 comparar XGBoost; E.6 calibrar, congelar y abrir test una vez. | Un radio, un ámbito y una política industrial versionada, modelo y resultados reproducibles. Publicar también un resultado negativo frente al baseline. |
| F. Demo integrada local — E, F7 | F.1 exportar una fecha y catálogo; F.2 validar contrato en FastAPI; F.3 añadir capa/fecha/explorador; F.4 comprobar navegación, errores y aislamiento; F.5 ampliar catálogo y redactar ficha de demo. | Recorrido local desde fecha elegida hasta predicción, fuentes y evaluación. Sin despliegue. |
| G. Preparación operativa — F, F8 | G.1 ejecutar manualmente la inferencia diaria local; G.2 probar faltantes, retrasos y reejecución; G.3 preparar configuración, costes y rollback; G.4 pedir autorización directa; G.5 solo tras autorización desplegar y comprobar. | Propuesta concreta revisable antes de cualquier despliegue. Hasta la autorización, los pasos cloud permanecen pendientes. |

Ruta crítica: viabilidad del pronóstico → contrato → muestra temporal completa
→ dataset → evaluación → demo. Dentro de C se pueden preparar registros oficiales
y cartografía sin esperar al modelo; no implica crear agentes ni infraestructura
de ejecución paralela.

### 8.1 Protocolo de comparación sin explorar todas las combinaciones

1. Fijar antes del entrenamiento candidatos, criterios y presupuesto de pruebas.
   Usar los mismos cortes y registrar las fechas que ya se inspeccionaron.
2. Comparar los radios con corroboración y errores de agrupación; no escoger
   uno únicamente porque elimine más positivos o mejore la métrica del modelo.
3. Comparar política bruta frente a focos corroborados. Mantener un informe
   separado cuando cambie la etiqueta; nunca elegir por AP entre targets distintos.
4. Comparar toda Galicia frente a celdas forestales con la misma definición de
   positivo. Informar tanto el subconjunto común como la cobertura que se pierde.
   El umbral forestal se propone con cartografía y se acuerda antes de medir test.
5. Evaluar ayer/pronóstico/combinación/vegetación con una población y etiqueta
   fijas. Ajustar imputación, hiperparámetros y calibración sin acceder al test.
6. Separar bloques de ajuste, selección y calibración dentro del periodo de
   desarrollo; si faltan años, proponer validación temporal por bloques y declarar
   la incertidumbre. No usar el mismo bloque para calibrar y declarar rendimiento
   final sin una evaluación posterior reservada.
7. Definir Recall@Top10% por día: seleccionar el 10% de celdas elegibles, fijar
   redondeo/desempates y tratamiento de días sin positivos. Publicar AP, Brier,
   cobertura y métricas por bloques; no cambiar denominadores sin indicarlo.

### 8.2 Comprobaciones que desbloquean cada entrega

| Área | Casos mínimos que deben demostrar comportamiento |
| --- | --- |
| Calendario y causalidad | Conversión UTC/local, 23/25 horas, hueco de un día, frontera de 30 días, run publicado después del corte, observaciones revisadas. |
| Sitios | Duplicados intradía, 14/15 días, actividad en 3/4 meses, dos focos próximos, cadena de vecinos, detección fuera del radio, centro que no cambia con datos futuros. |
| Cobertura y etiquetas | Archivo ausente frente a cero detecciones; mismo positivo en población general/forestal; celdas mixtas y superficie desconocida; exclusión reversible por detección. |
| Dataset y modelo | Uniones sin multiplicar filas, antecedentes exactos, particiones separadas, imputación ajustada solo en train, misma transformación en inferencia, probabilidades válidas. |
| API y frontend | Fecha inválida/ausente, artefacto corrupto, protección de rutas, cambio rápido de fecha, riesgo nulo frente a cero, selección por teclado y mapa actual funcional. |
| Reproducción | Reejecución sin consumir red cuando la caché es válida; interrupción sin publicar artefactos parciales; manifiestos sin secretos y resultados trazables. |

Aplicar `TESTING.md`: pruebas específicas al subsistema modificado; no ejecutar
la suite completa por cambios documentales. Las pruebas automatizadas no consumen
cuota NASA ni escriben en cloud. Los pilotos reales son ejecuciones separadas.

### 8.3 Próximas entregas, por orden

- [ ] A.1/A.2: auditar capacidad del archivo meteorológico para reconstruir el
  corte de medianoche y cobertura de observaciones, con muestras pequeñas.
- [ ] A.3/A.4: presentar matriz de fuentes, fechas comunes y limitaciones;
  proponer proveedor y partición temporal para decisión del usuario.
- [ ] C.2/C.6, preparación de contrato: presentar regla de centros/solapes,
  interpretación del mes parcial y candidatos de cobertura forestal basados
  en datos, sin exigir al usuario elegir umbrales arbitrarios ahora.
- [ ] B.1/B.4: implementar la primera muestra completa con contrato aprobado;
  mantener todos los hitos posteriores abiertos hasta su verificación.

## Implementación local de predicción

1. **Cerrar el filtro industrial antes de entrenar.** Conservar FIRMS S-NPP SP
   original. Generar candidatos con 15 días locales distintos en una ventana
   móvil de 30 días o presencia en cuatro meses consecutivos. Para cada centro
   fijo, comparar 500 y 1.000 m mediante distancia métrica y revisión de
   solapes. Elegir el radio con entrenamiento/validación. Mientras tanto,
   aplicar la política D6 y versionar los IDs, la regla y su fecha de
   disponibilidad. Auditar el tipo FIRMS si está disponible. Una celda mixta sigue
   siendo positiva si conserva una detección aceptada. Archivo faltante
   significa etiqueta desconocida; cero significa que, con datos disponibles,
   no queda una detección elegible. Conservar los recuentos antes/después.
2. **Verificar las fuentes a la hora de emisión.** Pilotar observaciones de
   MeteoGalicia y un modelo explícito de Open-Meteo Single Runs. El archivo
   recupera ejecuciones por inicialización UTC; esa hora no demuestra la
   disponibilidad histórica. Guardar la hora verificable de disponibilidad
   o validar un margen conservador con evidencia y declararlo como
   aproximación. Si el corte no se puede respaldar, el ejemplo queda fuera
   del backtest operativo. Verificar cobertura, licencia y coste antes de
   fijar un proveedor. Usar D-1 local y el pronóstico de D disponible a
   las 00:00 Europe/Madrid, con días de 23/25 horas y control de cobertura
   de las observaciones parciales. ERA5 sirve para diagnóstico.
3. **Construir un único pipeline local por lotes en `ml/`.** Conservar
   fuentes crudas y manifestarlas con versión, cobertura y hash. Reutilizar
   Pandas, PyArrow/Parquet y H3 r5. Preparar por separado catálogo industrial,
   etiquetas filtradas, meteorología por emisión y fracción MFE25 por celda.
   Alinear por `issued_at_utc, target_date, h3_cell`, con fechas objetivo
   locales. Ejecutar la misma transformación en backtest e inferencia.
   Cachear por fuente, modelo, ejecución y punto meteorológico. Si varias
   celdas comparten un punto, recuperar la serie una vez. Guardar cobertura
   y procedencia junto a las variables. No introducir una plataforma de
   variables, una base nueva ni un servicio de inferencia interactiva.
4. **Entrenar solo con un contrato verificado.** Usar bloques cronológicos
   según los años realmente disponibles y reservar el último bloque como
   test. Congelar la regla industrial y las fuentes antes de abrirlo. Para
   cada emisión, admitir solo evidencia ya disponible al corte. Empezar por
   baseline estacional y regresión logística; probar XGBoost si la muestra
   permite comparar. Comparar toda Galicia y la variante bosque/matorral en
   validación. Reportar positivos, cobertura, PR-AUC, Recall@Top10%,
   calibración y sensibilidad antes/después de exclusión. La comparación
   con datos brutos queda como diagnóstico. Si no hay suficientes positivos
   para un test útil, documentar el límite y aplazar la evaluación final.
5. **Entregar una demo histórica reproducible.** Generar GeoJSON local por
   fecha a partir de un manifiesto con fuente, corte, modelo y calidad.
   Usar FastAPI como lector y añadir la capa al mapa existente. La inferencia
   ocurre en el proceso por lotes. Si se aprueba más adelante una operación
   diaria, reutilizar el mismo comando en un job para publicar artefactos
   versionados. La demo y el sistema diario tienen propuestas de publicación
   separadas, sujetas a autorización.

Primera pieza implementada: `build_label_panel` acepta el catálogo revisado
con `detection_id, status, evidence_ref, available_at` y un corte con zona.
Aplica únicamente registros `industrial_supported` disponibles a ese corte.
El modo legado sin catálogo sigue sirviendo para reproducir el panel base.
Quedan por construir el catálogo de Galicia, el calendario local, las fuentes
operativas, las variables por emisión y el entrenamiento.

Fuentes del piloto: [descripción VIIRS de NASA FIRMS](https://firms.modaps.eosdis.nasa.gov/content/descriptions/FIRMS_VIIRS_Firehotspots.html),
[inventario PRTR-España](https://prtr-es.es/Data/images/Ayudainventariodeinstalaciones.pdf)
y [Open-Meteo Single Runs](https://open-meteo.com/en/docs/single-runs-api).

### Piloto industrial retrospectivo · 2026-11-21

- **Entrada.** FIRMS `VIIRS_SNPP_SP`, del 1 de junio al 30 de septiembre de
  2024. Se descargaron 25 tramos y quedaron 204 detecciones nominales/altas
  tras normalizar y recortar al límite GISCO ES11. Se utilizó la hora de
  adquisición del archivo como disponibilidad conservadora. El piloto
  no demuestra qué se conocía a medianoche en 2024.
- **Resultado.** Un mismo candidato por ambos radios en A Coruña, con
  26 detecciones en 21 días locales, un máximo de 8 días en una ventana de 30
  y presencia en los cuatro meses. El resultado no permite elegir un radio.
- **Evidencia.** En el CSV original, 24 miembros tienen `type=2` (otra fuente
  terrestre estática) y 2 tienen `type=0` (posible fuego de vegetación),
  según [FIRMS](https://firms.modaps.eosdis.nasa.gov/content/descriptions/FIRMS_VIIRS_Firehotspots.html).
  El inventario ZIP de [PRTR](https://en.prtr-es.miteco.gob.es/informes/descargas.aspx)
  incluye códigos y direcciones, pero el XML descargado no incluye coordenadas.
  La [ficha PRTR del complejo 1526](https://eu.prtr-es.miteco.gob.es/informes/fichacomplejo.aspx?Id_Complejo=1356)
  aporta coordenadas de instalaciones de combustión a unos 1.029 m del centro.
  Esa distancia corresponde a los puntos de la ficha, no al límite de la planta
  ni a la ubicación verificada de la fuente de calor.
- **Decisión.** Mantener el foco como candidato en revisión y excluir cero
  detecciones del entrenamiento con este piloto. Para cerrar la atribución
  se necesita la geometría o localización de la fuente y revisar el posible
  solapamiento con incendios documentados. Los dos tipos de FIRMS se revisarán
  por separado, sin aplicar la misma atribución a todo el foco.
- **Artefactos locales.** `ml/data/industrial-pilot/` contiene los CSV de
  origen, el ZIP de PRTR, las detecciones normalizadas y los candidatos Parquet.

### Cambio de política · 2026-11-22

La revisión individual deja de ser un requisito. Se excluyen los IDs de las
detecciones que pertenezcan a candidatos con ambos radios hasta seleccionar
uno. Los candidatos cumplen 15 días distintos en 30 o presencia en cuatro
meses consecutivos. Se conserva la fuente original y se anota
`thermal_rule_excluded` en el catálogo. La regla puede retirar actividad de
vegetación. Se medirá su efecto comparando las etiquetas brutas y filtradas.
Esta decisión sustituye los requisitos anteriores de corroboración individual.

En el piloto se retiraron las 26 detecciones del foco, incluidas las dos con
`type=0`. El catálogo y la muestra filtrada están en
`ml/data/industrial-pilot/`. La disponibilidad se fijó al adquirir el
archivo, así que esta exclusión retrospectiva no se aplica a una simulación
operativa de 2024.

### Piloto de disponibilidad meteorológica · 2026-11-22

**Día objetivo en Galicia.** Consultamos Open-Meteo Single Runs para Santiago
(42.88, −8.54) y Ourense (42.34, −7.86), con el modelo explícito `ecmwf_ifs`,
la ejecución de las 12:00 UTC de D−1 y 48 horas de horizonte. Las cuatro
variables solicitadas (temperatura, humedad relativa, precipitación y viento)
tuvieron valores para todas las marcas horarias evaluadas en ambos puntos:

| Día objetivo local | Horas verificadas por punto y variable |
| --- | ---: |
| 2024-03-31 | 23 de 23 |
| 2024-06-15 | 24 de 24 |
| 2024-10-27 | 25 de 25 |
| 2025-08-15 | 24 de 24 |
| 2026-04-10 | 24 de 24 |
| 2026-11-20 | 24 de 24 |

Se comprobó cobertura de valores, no agregados diarios. Para precipitación,
la validación de intervalos debe considerar que el valor corresponde a la
hora precedente y comprobar también la marca del extremo final.
[Open-Meteo Single Runs](https://open-meteo.com/en/docs/single-runs-api).

**Disponibilidad del pronóstico.** El endpoint de metadatos del modelo
(`/data/ecmwf_ifs/static/meta.json`) devolvió para la ejecución del 22/11/2026
12:00 UTC una disponibilidad de 18:52:53 UTC. Incluso con el margen de diez
minutos recomendado por el proveedor, esa ejecución precedía al corte de
23:00 UTC para el 23/11. Es una observación de una ejecución actual, distinta
de las seis anteriores. Las respuestas históricas no incluyen su primera
publicación; una comprobación del prefijo de archivos S3 de 2025 tampoco
aportó ese dato. La hora de inicialización, el horario de origen y una muestra
actual de latencia no prueban la disponibilidad de cada ejecución anterior.
[Metadatos de Open-Meteo](https://open-meteo.com/en/docs/model-updates).

**Observaciones.** La consulta reciente de MeteoGalicia devolvió 155 estaciones.
Con `numHoras=48`, Mabegondo (10045) y Santiago-EOAS (10124) devolvieron
48 marcas consecutivas por estación, del 20/11/2026 20:00 al 22/11/2026
19:00 UTC, con códigos de validación por medida. La respuesta incluye hora
de lectura, no primera publicación ni todas las versiones de la medida.
Consultar 48 h ahora no reconstruye la respuesta que existía a medianoche.
[Servicio horario de MeteoGalicia](https://www.meteogalicia.gal/datosred/infoweb/meteo/docs/rss/JSON_EstacionHorarios_es.pdf).

**Conclusión F1.** Conservar IFS de 12:00 UTC como candidato. Marcar por
separado cobertura histórica, hora de publicación comprobada y disponibilidad
desconocida. Los resultados justifican auditar más fechas desde marzo de 2024,
pero todavía no fijar el split cronológico. Siguiente paso: buscar evidencia
histórica de publicación o medir prospectivamente a qué hora llegan las
ejecuciones y lecturas. Si solo se puede validar un margen conservador, un
backtest basado en ese margen debe etiquetarse como aproximación. No
sustituir las observaciones disponibles a E con valores corregidos después.

Respuestas y manifiestos con URL, timestamp y SHA-256 en
`ml/data/weather-pilot/report.json` y
`ml/data/weather-pilot/availability-report.json` (datos locales ignorados).

#### Contraste por ejecución y primera captura prospectiva

El [archivo público de Open-Meteo en AWS](https://github.com/open-meteo/open-data)
publica `data_run/<modelo>/YYYY/MM/DD/hhmmZ/meta.json` y documenta tres meses
de retención. Se consultaron nueve ejecuciones IFS de las 12:00 UTC. Las seis
muestras del 15 de septiembre al 22 de noviembre de 2026 devolvieron metadatos
con la referencia correcta y cabecera `Last-Modified` entre 18:49 y 19:07 UTC
del día del run, siempre antes del corte correspondiente. Es evidencia de
publicación del objeto de metadatos en AWS, no la hora exacta de disponibilidad
de cada variable en Single Runs. Las muestras de junio de 2024, agosto de
2025 y 15 de agosto de 2026 devolvieron 404 por esta vía. Guardamos respuestas
y manifiesto en `ml/data/weather-pilot/run-metadata/`.

Para el día objetivo 23/11/2026, la captura del 22/11 a las 19:27 UTC
(20:27 Galicia) encontró 21 de 24 marcas horarias del día anterior en ambas
estaciones. Es una cota inferior antes del corte, no una medida de cobertura
al cierre ni un recuento por variable validada. En ese momento se recuperó
también la ejecución IFS candidata con 24 de 24 horas para las cuatro
variables en los dos puntos. En precipitación se comprobaron los intervalos
que terminan dentro del día objetivo o en su extremo final.

`weather_capture.py` registra y conserva cada respuesta con hora de recepción,
fecha del servidor y SHA-256. Repetir cerca de las 00:00 en varios días
permitirá medir cuántas lecturas llegan a tiempo y si cambian después del
corte. El objetivo sigue siendo cuantificar la disponibilidad de las
observaciones. El muestreo reciente de IFS no habilita un backtest de 2024–2025.

#### Auditoría de las 90 ejecuciones recientes · 2026-11-27

Se auditaron los metadatos de las 12:00 UTC del 30/08 al 27/11 de 2026.
Los 90 archivos incluyeron la referencia, las variables de origen y las
marcas que cubren el día objetivo, incluida la marca final de precipitación.
En 88 casos la fecha de modificación del objeto de AWS precedió al corte
con al menos diez minutos de margen (35,47 minutos en el caso más ajustado).
Los metadatos de las ejecuciones del 22/09 y 17/10 llegaron después del corte.
En ambos casos la ejecución de las 06:00 UTC del mismo día tenía los
metadatos completos más de nueve horas antes. Así, hubo una opción por fecha
en los 90 días a nivel de metadatos. La fecha de un objeto no verifica los
valores de cada punto ni su disponibilidad por todos los canales.

Regla candidata para el pipeline: pedir la ejecución de las 12:00 de D−1
y usar la de las 06:00, luego 00:00, si falta cobertura o disponibilidad a
tiempo. Registrar la ejecución elegida y no emitir si ninguna pasa. Usar la
misma selección en validación y en emisión. Los registros y cabeceras
auditadas están en `ml/data/weather-pilot/run-audit-2026-11-27/`.

El comando de captura ahora separa horas con lecturas originales válidas,
interpoladas, provisionales, inutilizables y ausentes por variable.
Al reevaluar la captura del 22/11 a las 20:27 de Galicia, temperatura
máxima horaria, humedad media, precipitación y racha tenían originales
válidos en 21 de 24 horas en ambas estaciones. Racha y viento medio son
variables distintas. Este resultado no fija un umbral operativo.
Las consultas de MeteoGalicia del 27/11 cerca del corte agotaron el tiempo
de espera, incluso al consultar las estaciones por separado. Se guardaron
los fallos en `ml/data/weather-pilot/live/2026-11-28/`. Esa fecha sigue
sin una medición de la cobertura al corte.

#### Selector IFS verificado · 2026-11-28

`weather_forecasts.select_ifs_run` prueba 12:00, 06:00 y 00:00 UTC de D−1.
Descarta ejecuciones sin evidencia, con menos de diez minutos de margen,
con horas duplicadas o con series incompletas en cualquiera de los puntos.
Valida el extremo final del día para lluvia acumulada y distingue 23, 24
y 25 horas. Devuelve la ejecución elegida y los motivos de descarte.
Si no queda ninguna ejecución apta, el resultado carece de pronóstico.

Con metadatos de AWS y respuestas reales de Single Runs para Santiago y
Ourense, eligió el run de las 06:00 para los objetivos 23/09 y 18/10 y el
de las 12:00 para el 27/11/2026. Los tres payloads pasaron la comprobación de
cobertura y valores. El replay conserva respuestas y huellas en
`ml/data/weather-pilot/run-audit-2026-11-27/selection-replay/`.
La disponibilidad de cada run se acredita al nivel del objeto de AWS.
La descarga posterior verifica su contenido y no demuestra cuándo estuvo
disponible ese mismo payload en Single Runs.

#### Demo local de extremo a extremo · 2026-12-02

- FIRMS reportó que S-NPP estándar termina el 31/08/2026 en la consulta del
  02/12. Apenas se solapa con la evidencia pública reciente de IFS. La
  consulta histórica diaria de MeteoGalicia no respondió durante el piloto.
- Open-Meteo entregó pronósticos completos del 01/06 al 21/07/2024 para doce
  puntos de referencia asignados por proximidad a las 148 celdas H3 de
  Galicia. El proveedor limitó las siguientes consultas con HTTP 429. El
  descargador detiene nuevas peticiones ante ese límite y reutiliza su caché
  local al continuar. No se asigna un cero a los días sin pronóstico.
- La demo retrospectiva une esos pronósticos y el calendario con las
  detecciones filtradas del piloto. Se preservan 7.548 filas celda/día; 7.400
  sirven para el ajuste y la evaluación. Se excluye el 01/06 del ajuste
  porque el archivo FIRMS empieza a medianoche UTC. Hay tres positivos en
  entrenamiento, uno en validación y uno en prueba. El periodo de prueba
  abarca el 11–21/07/2024, con 148 predicciones por fecha.
- Se generaron un baseline estacional, una regresión logística, métricas y
  GeoJSON. Ambos modelos obtuvieron Recall@Top10% de cero en prueba. Con
  un solo positivo de prueba estas métricas no sirven para seleccionar
  modelo ni afirmar calibración. La exclusión industrial se construyó
  retrospectivamente. La demo no tiene observaciones de ayer, cobertura
  forestal ni evidencia de publicación de IFS a las 00:00 de 2024.
- FastAPI sirve artefactos precalculados al activar
  `WILDFIRE_LOCAL_RISK_DEMO_DIR` en local. Vite muestra la demo en
  `/risk-demo` durante desarrollo. Los artefactos llevan la marca
  `retrospective_exploratory` y la interfaz la explica. No se habilita
  la ruta en Cloud Run.

F6/F7 siguen abiertos para la versión operativa. Para ampliarla, reanudar
la descarga después de la cuota, comprobar suficientes días positivos en
periodos no solapados y validar los días de solape de FIRMS estándar con
pronósticos de publicación comprobada. Mantener el experimento retrospectivo
separado hasta resolver la disponibilidad histórica de las observaciones.

#### Ampliación del piloto retrospectivo · junio–septiembre de 2024

Se completaron los 122 días de pronóstico tras reanudar la descarga desde
caché. El panel tiene 18.056 filas y 17.908 son evaluables después de dejar
fuera el primer día local incompleto del archivo de detecciones.

| Bloque | Periodo local | Celdas/día positivas | Días positivos |
| --- | --- | ---: | ---: |
| Entrenamiento | Junio–julio (sin el 01/06) | 6 | 4 |
| Validación | Agosto | 11 | 9 |
| Prueba | Septiembre | 20 | 8 |

En septiembre, la precisión media (AP) fue 0,00559 para el baseline
estacional y 0,00512 para la logística con pronóstico. El Recall@Top10% diario
fue 10,14% y 1,00%, respectivamente. Se promedian los empates en el límite del
10% para evitar que el código de la celda determine el resultado.
El modelo con meteorología no mejora el baseline en este bloque. Se sirven
30 fechas de septiembre, con 148 predicciones por fecha. Persisten los límites
del experimento retrospectivo, incluido el filtrado de recurrencia retrospectivo.

Para bosque y matorral, la descarga del MFE25 de Galicia pasa por un formulario
interactivo. Como alternativa oficial comprobamos el servicio de
[Foto Fija 2021](https://iepnb.gob.es/catalogo/en/dataset/da0f2cb4-bc7f-4f0e-866b-cd3e9456d5b7).
Recuperamos 63 polígonos en una muestra en Santiago con clase de uso e
información de formación de matorral. Queda por documentar la agrupación de
clases y calcular las fracciones sobre Galicia. Fuente: © Ministerio para la
Transición Ecológica y el Reto Demográfico. No se usaron aún en los modelos.

#### Previsión de fechas nuevas y cobertura forestal · 2026-12-02

La vista local prioriza la próxima fecha y deja la evaluación histórica como
evidencia offline. Para el 03/12/2026 se generó una vista de 148 celdas con
IFS de las 06:00 UTC del 02/12. Los metadatos de ese run estaban publicados
a las 12:37:36 UTC. La vista colorea la temperatura máxima y muestra humedad
mínima, lluvia y viento por celda. La logística de verano produce puntuaciones
casi nulas al extrapolar a diciembre. Se conserva el cálculo experimental,
pero no se presenta al visitante como riesgo de incendio. La actualización
local se ejecuta con el comando documentado, sin programador.

El cálculo forestal usa la Foto Fija 2021 de MITECO y mide áreas en ETRS89 /
UTM 29N dentro de la parte gallega de cada celda. Como regla piloto, cuenta
arbolado y arbolado ralo en bosque y cuenta desarbolado en matorral solo
cuando el atributo de formación lo indica. Informa la fracción desconocida
para que una descarga parcial no se confunda con ausencia de bosque. La
muestra de Santiago de 63 polígonos cubre solo el 6,68% de una celda.
Una segunda muestra paginó tres celdas completas. Recuperó 4.999 polígonos
de forma acumulada, comprobó los recuentos e IDs de cada consulta y obtuvo
entre 99,42% y 100% de cobertura cartografiada por celda. En esas tres celdas
la fracción de bosque fue de 51,68% a 66,08%, y la de matorral de 2,72% a
5,98%. El manifiesto y Parquet están en `ml/data/historical-demo/forest-pilot/`.
Falta completar Galicia y comparar con/sin la variable. La muestra no fija
un umbral forestal.

#### Cobertura forestal de Galicia y comparación

Se calcularon las 148 celdas con la Foto Fija 2021 de MITECO. El proceso
reutilizó tres celdas y verificó 284 páginas nuevas del WFS. En 143 celdas
se cartografió al menos el 95% de su superficie recortada. Entre ellas, 120
superan el umbral exploratorio de 50% de bosque o matorral. Cinco celdas
quedaron fuera de la evaluación por cobertura de área, no por fallo de
descarga ni por ausencia de vegetación. La tabla conserva esa fracción.

En cada ámbito se ajustaron dos regresiones con idénticas filas y cortes,
una con calendario y pronóstico y la otra con dos fracciones forestales
adicionales. Recall@Top10% diario, promediando empates:

| Ámbito | Validación sin → con bosque | Prueba sin → con bosque |
| --- | ---: | ---: |
| Galicia con cobertura suficiente (143 celdas) | 28,31% → 18,18% | 3,00% → 5,00% |
| Ámbito forestal de ejemplo (120 celdas) | 8,33% → 0,00% | 2,74% → 15,00% |

La precisión media de prueba en el primer ámbito bajó de 0,00530 a 0,00508.
En el segundo solo hay cuatro positivos de entrenamiento en tres días.
No se selecciona una variante ni un umbral: el cambio mejora la prueba en
recuperación, pero empeora la validación en ambos ámbitos. Es un análisis
retrospectivo con una capa de referencia 2021 consultada después de 2024,
no una demostración de disponibilidad cartográfica en la fecha de emisión.

Tabla de celdas: `ml/data/historical-demo/forest-galicia/cell-cover.parquet`.
Métricas y hashes de entrada: `ml/artifacts/historical-demo/forest-comparison.json`.
Fuente: © Ministerio para la Transición Ecológica y el Reto Demográfico.

#### Histórico ampliado y evaluación retrospectiva · 2026-12-03

FIRMS VIIRS Suomi NPP Standard Processing cubre del 31/03/2024 al
31/12/2025 en fecha local, en 129 descargas verificadas. La tabla oficial
de NASA identifica 19 fechas UTC con interrupciones que afectan a 24 días
locales. En esos días la etiqueta queda nula. Esta corrección sustituye
los recuentos de cobertura del piloto de 2024. Cero representa que no
consta una detección aceptada en los datos disponibles, sin demostrar
cobertura completa del satélite. El panel tiene 94.868 filas para 148
celdas y 641 días. De los 617 días con etiqueta, 115 tienen algún
positivo. Hay 380 celdas/día positivas tras excluir 168 detecciones
recurrentes por acuerdo entre radios. Es un filtro exploratorio y puede
retirar actividad persistente de otro origen.

Se recuperaron 365 días completos de IFS archivado de las 12:00 UTC del
día anterior en 12 puntos representativos. El cruce con las etiquetas
deja 347 días y 51.356 filas para la evaluación. Se amplió el entrenamiento
a invierno, conservando el orden cronológico:

| Bloque | Ventanas con pronóstico | Días evaluados | Celdas/día positivas | Días positivos |
| --- | --- | ---: | ---: | ---: |
| Entrenamiento | Jun–sep 2024 y dic 2024–feb 2025 | 194 | 42 | 26 |
| Validación | Mar–abr 2025 | 61 | 14 | 12 |
| Prueba | Jul–sep 2025 | 92 | 292 | 50 |

| Modelo | AP validación | Recall@Top10% validación | AP prueba | Recall@Top10% prueba | Brier prueba |
| --- | ---: | ---: | ---: | ---: | ---: |
| Estacional | 0,00159 | 10,14% | 0,02012 | 10,14% | 0,02133 |
| Logística con calendario e IFS | 0,00229 | 8,48% | 0,05917 | 29,49% | 0,02117 |

Agosto concentra 238 de los 292 positivos de prueba. En las mismas filas
para cada comparación, añadir las dos fracciones forestales reduce
Recall@Top10% en validación y prueba. En prueba pasa de 29,95% a 22,95%
en las 143 celdas con cobertura utilizable, y de 25,66% a 20,07% en las
120 celdas del ámbito forestal exploratorio. Se conserva la capa para
análisis. El experimento no selecciona el umbral forestal ni acredita
calibración operativa.

Artefactos locales en `ml/data/expanded-history/` y
`ml/artifacts/expanded-evaluation/`. La evaluación usa pronósticos
archivados y filtrado de recurrencia en retrospectiva. Sigue faltando
demostrar la hora de publicación de esos runs, incorporar las
observaciones de ayer disponibles a medianoche y evaluar en más
temporadas antes de usar probabilidades en la vista de fechas nuevas.

### Validación de invierno y operación local · 2026-12-07

El corte para el día D es la medianoche de Galicia. El extractor de
MeteoGalicia valida el hash y la hora de recepción de cada captura de D−1,
conserva solo lecturas originales válidas y registra la cobertura parcial.
El archivo disponible contiene una captura usable en dos estaciones, con
21 de 24 horas por estación. Cuatro capturas fallidas o no utilizables quedan
registradas. Falta un archivo histórico de observaciones con disponibilidad
demostrada al corte, así como una asignación de estaciones que cubra Galicia.

La prueba retrospectiva reserva diciembre de 2024 a febrero de 2025
(90 días, 13.320 pares celda-día y cinco positivos). Average Precision:
0,000487 estacional, 0,000925 solo pronóstico y 0,001844 pronóstico más
calendario. El mejor Recall@Top10% de las variantes fue 0,20. El tamaño de
la muestra positiva y la disponibilidad histórica sin verificar impiden
validar una probabilidad operativa con observaciones. Los informes locales
son `expanded-evaluation/winter-holdout.json` y
`expanded-evaluation/observations-coverage.json`, bajo `ml/artifacts`.

El proceso diario local captura a las 23:55, genera la meteorología del día
a las 00:01 y actualiza la vista previa de mañana a las 18:30. Los archivos
generados automáticamente llevan el alcance `weather_only`; la interfaz
omite la capa de probabilidad. El rediseño y la previsión siguen en la rama
separada. Producción conserva el mapa satelital con su cadencia de dos horas.
