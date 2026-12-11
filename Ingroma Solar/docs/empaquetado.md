# Guía de empaquetado (Etapa 12)

Genera el instalador de Windows a partir del código fuente.

## Requisitos

- Windows con Python 3.11+ y el entorno virtual del proyecto instalado con
  los extras `ui` y `build`:

  ```powershell
  pip install -e ".[ui,build]"
  ```

- Para compilar el instalador final (no solo el ejecutable): [Inno Setup 6](https://jrsoftware.org/isinfo.php)
  (gratuito), con `ISCC.exe` en el `PATH`.

## Pasos

```powershell
# Solo el ejecutable (dist\IngromaSolar\IngromaSolar.exe):
.\packaging\build.ps1

# Ejecutable + instalador (requiere Inno Setup):
.\packaging\build.ps1 -Installer
```

Esto corre, en orden:

1. **PyInstaller** (`packaging/ingroma_solar.spec`) empaqueta `ui/app.py`
   junto con todas sus dependencias en modo *onedir* (`dist/IngromaSolar/`).
   El spec incluye explícitamente los datos de `pvlib` (bases CEC/Sandia de
   paneles e inversores de la Etapa 2), que PyInstaller no detecta solo.
2. **Inno Setup** (`packaging/installer.iss`), si se pasó `-Installer`,
   compila `dist/IngromaSolar/` en un instalador único
   (`packaging/dist_installer/IngromaSolar-Setup-<versión>.exe`) con accesos
   directos de menú Inicio/Escritorio y desinstalador.

## Verificación

El ejecutable generado se probó (modo headless, `QT_QPA_PLATFORM=offscreen`)
arrancando sin errores y con los archivos de datos de `pvlib` presentes en
`dist/IngromaSolar/_internal/pvlib/data/`. Antes de distribuir una versión
nueva, conviene:

- Abrir `dist/IngromaSolar/IngromaSolar.exe` en una máquina Windows limpia
  (sin el entorno de desarrollo) y recorrer el flujo completo del
  [manual de usuario](manual_usuario.md).
- Confirmar que la búsqueda de paneles/inversores del catálogo funciona
  (ejercita la carga de los CSV de pvlib empaquetados).
- Confirmar que el asistente rápido lee una factura en foto (PNG/JPG): ejercita el OCR empaquetado.
  El spec incluye los modelos de `rapidocr_onnxruntime` (`.onnx`, unos 13 MB) y las librerías nativas de
  `onnxruntime`; junto con OpenCV (~85 MB), onnxruntime (~66 MB), shapely y pyclipper suman unos 170 MB sin comprimir a la
  carpeta de la aplicación (medido en Linux; el instalador comprimido pesa bastante menos). Si el tamaño importa más
  que leer fotos, se puede instalar sin el OCR (`pip install -e ".[ui]"` y quitar `rapidocr-onnxruntime` de
  `pyproject.toml`): la app sigue leyendo PDF con texto y avisa que falta el reconocimiento para fotos.

## Versión

El número de versión vive en `pyproject.toml` (`[project].version`) y se
referencia también en `packaging/installer.iss`
(`#define MyAppVersion`) — hay que actualizar los dos al lanzar una
versión nueva.

## Actualizaciones

No hay todavía un mecanismo de auto-actualización (ver
[manual de usuario](manual_usuario.md#3-actualizaciones)): cada versión se
distribuye como un instalador nuevo. Queda pendiente para la fase de
comercialización (Etapa 13), cuando haya un servidor propio contra el cual
chequear versiones.
