# Experimento archivado: probabilidad de detección VIIRS

Archivado el 2026-12-26. Este experimento intentó estimar la probabilidad de que
un satélite detectase actividad térmica en cada zona y día de Galicia. No se
publicará. El plan vigente muestra **niveles de riesgo** y está en
[GALICIA_RISK_PLAN.md](../../../GALICIA_RISK_PLAN.md).

## Por qué se deja

- Una detección de satélite no equivale a un incendio. Incluye quemas y otras
  fuentes de calor, y puede faltar por nubes o por la hora de paso.
- La prueba de invierno tenía cinco casos positivos: muy pocos para validar.
- No se pudo demostrar a qué hora estaban disponibles los datos históricos.
- Las variables de vegetación no mejoraron el modelo de forma estable.

## Qué se conserva

| Pieza | Uso a partir de ahora |
| --- | --- |
| Malla H3 de 148 zonas y límite de Galicia | Se reutilizan en el índice de riesgo |
| Cobertura forestal y de matorral (MFE) | Ajuste limitado por vegetación |
| Historial de detecciones VIIRS | Comprobar el índice; nunca como probabilidad |
| Cliente meteorológico y publicador diario | Se amplían para calcular el FWI |
| Código de modelos y evaluación en `ml/src/wildfire_risk/` | Se conserva como referencia; no se publica |

## Documentos

- [Plan original](GALICIA_RISK_PLAN.md)
- [Subplan de validación y resultados](../../../FORECAST_VALIDATION_SUBPLAN.md)
- [Subplan de datos](../../../DATA_ENGINEERING_SUBPLAN.md)
- [Tecnologías y despliegue](../../../RISK_TECHNOLOGY_AND_DEPLOYMENT_PLAN.md)
