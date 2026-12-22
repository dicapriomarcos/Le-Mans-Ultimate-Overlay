# Le Mans Ultimate Overlays

Suite ultraligera de overlays en tiempo real para **Le Mans Ultimate (LMU)** con estética oficial FIA WEC / LMU (`Bahnschrift`, paleta carbón/rojo WEC y colores reales por categoría).

Lee directamente la memoria compartida nativa **`LMU_Data`** (sin peticiones HTTP/REST, sin hooks de DirectX ni teclado, <0.25% CPU) para mantener el máximo rendimiento en pista.

## Widgets incluidos
1. **Banderas (Amarilla adelante / Azul atrás)**:
   - Fondo sólido **amarillo** cuando hay bandera amarilla adelante con clase del coche, puesto (`P#`), metros y segundos; desaparece al instante al pasar el incidente.
   - Fondo sólido **azul** en el mismo espacio cuando se acerca tráfico más rápido / bandera azul por detrás.
2. **Mejor Vuelta Personal (PB) + Delta en vivo**:
   - Guarda automáticamente tu **PB** y curva de 20m por cada combinación de **coche + circuito** (`config/personal_bests.json`).
   - Muestra Delta en vivo suavizado con barra verde/roja, tiempo estimado (`EST`) y última vuelta (`ULT`).
3. **Asistente de Frenado (`PREPARE` → `BRAKE!`)**:
   - Aprende tus puntos y presión de frenada de tu mejor vuelta y te avisa justo antes de cada frenada (`PREPARE` → `BRAKE!`), ocultándose en rectas y al pisar el freno.

## Controles
- **`Alt + O`**: activa/desactiva el **Modo Prueba / Posicionar** en cualquier momento para arrastrar y colocar cada widget (las posiciones se guardan automáticamente).
- **Icono en la bandeja del sistema (System Tray)**: clic derecho para activar/desactivar individualmente cada widget, borrar el PB actual o cerrar la app.
- **Ocultado automático**: todos los widgets desaparecen automáticamente cuando no estás conduciendo en pista (`mInRealtime = False`).

## Instalación rápida (Windows)
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

Para abrir directamente en modo prueba/posicionar:
```powershell
.\.venv\Scripts\python.exe main.py --preview
```

## Tests
```powershell
.\.venv\Scripts\python.exe -m pytest -v
```
