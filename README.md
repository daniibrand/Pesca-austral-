# Pesca Austral

App de pronóstico de pesca de mar para Río Gallegos y Punta Loyola (Santa Cruz).
Se instala desde el navegador del celular ("Agregar a pantalla de inicio") y funciona sin señal.

- **Mareas:** tablas oficiales del Servicio de Hidrografía Naval (SHN), puertos Punta Loyola y Muelle El Turbio.
  Se actualizan solas con GitHub Actions (`.github/workflows/mareas.yml`) los días 1, 10 y 20 de cada mes:
  baja el mes actual y los dos siguientes y los guarda en `data/mareas.json`.
- **Sol, luna y períodos solunares:** se calculan en el teléfono (SunCalc).
- **Clima:** Open-Meteo (gratuito); sin señal muestra el último pronóstico descargado.

Las mareas son orientativas para pesca. Para navegación usar siempre las tablas oficiales del SHN.
