# SISTEMA JHORMA

Punto de venta de escritorio para una bodega en Venezuela. Python 3.10+, CustomTkinter, Pillow y SQLite. Ventas, productos, faltantes, clientes, fiados, abonos, reportes, cierre de caja y recuperación del carrito. Los 16 iconos originales están incluidos en `Iconos/` con sus nombres exactos.

La operación diaria es local. Internet sólo se utiliza para consultar la tasa BCV al abrir una nueva jornada; si no está disponible se puede ingresar la tasa manualmente.

## Iniciar en Windows 10

1. Extraiga la carpeta completa en una ubicación donde pueda guardar archivos, por ejemplo Documentos. Conserve `Iconos/` junto al código. Para la versión compilada conserve también `_internal/`.
2. Instale Python 3.11 de 64 bits desde [python.org](https://www.python.org/downloads/windows/), incluyendo pip, Tcl/Tk y el lanzador `py`.
3. Ejecute `instalar_windows.bat` una vez. Descarga las dependencias y verifica la base y los iconos.
4. Abra `iniciar_windows.bat`. Si hay apagones frecuentes, utilice `iniciar_windows_seguro.bat`, que activa el guardado reforzado.
5. Confirme la tasa BCV que se consulta en DolarVzla, o seleccione **Ingreso manual**. Registre sus productos con **F2 → Agregar producto**. La base real comienza vacía.

Para practicar sin alterar datos reales, abra `demo_windows.bat`. Sus productos, clientes y ventas se guardan exclusivamente en `demo/`.

En macOS/Linux con Python y Tk instalados:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```

Opciones:

```bash
python main.py --demo       # Datos de muestra separados
python main.py --durable    # WAL + synchronous=FULL
python main.py --check      # Verificación sin abrir ventanas
```

## Operación con teclado y lector de barras

| Tecla | Acción |
| --- | --- |
| F1 | Vender |
| F2 | Productos, inicialmente sólo consulta |
| F4 | Faltantes y avisos preventivos |
| F5 | Reportes e historial |
| F6 | Cobrar el carrito, desde Vender |
| F9 | Clientes, fiados y abonos |
| F10 | Resumen y cierre de caja |
| Ctrl+L | Volver al campo de búsqueda del módulo |
| Ctrl+N | Nuevo producto en F2 o nuevo cliente en F9 |
| Ctrl+E | Editar producto, cliente seleccionado o cantidad del carrito |
| Ctrl+B | Registrar abono en la lista de fiados |
| Ctrl+Enter | Guardar formulario de producto o confirmar el cobro |
| Enter | Buscar/escanear; aceptar cantidad en su ventana |
| Flecha abajo | Entrar a los resultados de búsqueda |
| Suprimir | Quitar el producto seleccionado del carrito |
| Escape | Cerrar la ventana emergente o volver al carrito |

Configure el lector HID para enviar **Enter** al terminar el código. El foco vuelve al campo de escaneo después de agregar productos, cerrar modales o concretar una venta. No se roba el foco mientras se llenan formularios.

En el cobro, **Ctrl+1/2/3/4** elige efectivo, pago móvil, tarjeta o fiado; **Ctrl+M** alterna la moneda del efectivo; **Enter** agrega el pago escrito; **Ctrl+Enter** abre la confirmación final. El selector de cliente admite teclado y Tab. En la apertura, **Ctrl+M** alterna entre API e ingreso manual y **Ctrl+R** repite la consulta.

En **Productos**, escribir sólo filtra; Enter sobre un código existente pregunta si desea sumar +1, editar o cancelar. El doble clic en una fila consulta el precio. Los productos sin código reciben uno interno al guardar.

En **Vender**, escanee o busque, indique la cantidad y agregue los pagos en **Cobrar venta**. Seleccione un cliente registrado para un fiado. Confirme el resumen final antes de registrar. La venta puede dejar stock cero o negativo; se muestra el aviso correspondiente.

El cierre exige cobrar o cancelar el carrito pendiente. Una jornada cerrada conserva sus reportes y bloquea ventas y abonos hasta el siguiente día. F10 permite reintentar el respaldo de un cierre ya sellado. Al cambiar de día, incluso si la aplicación sigue abierta, se solicita una nueva apertura; las jornadas anteriores abiertas se sellan como **Cambio de día**.

## Dólar BCV diario

Se utiliza el endpoint público sin clave documentado por [DolarVzla](https://www.dolarvzla.com/settings/api):

```text
GET https://rates.dolarvzla.com/bcv/current.json
```

La integración lee `current.usd`, `current.date` y, cuando corresponde, `previous`. Conserva los decimales con `Decimal`; usa HTTPS con validación de certificados, espera máxima de 4 segundos y límite de 128 KiB por respuesta. La consulta se ejecuta fuera del hilo de la interfaz y no envía productos, ventas ni información de clientes.

Reglas de apertura:

- Si ya existe una tasa para la fecha comercial actual, se reutiliza sin otra consulta ni modal.
- Para un día nuevo se consulta la API y se muestra el valor y su fecha de vigencia antes de abrir caja.
- Una tasa futura nunca se anticipa: se intenta utilizar la anterior ya vigente.
- Si la última publicación es anterior a hoy, se muestra su fecha real y se pide confirmar su uso. Esto permite trabajar fines de semana y feriados sin inventar publicaciones.
- Datos de más de 7 días, una respuesta inválida o la ausencia de conexión llevan al ingreso manual. La última tasa guardada se muestra como referencia, sin aplicarla automáticamente a un día nuevo.
- Se guardan fecha comercial, valor, fuente, fecha de vigencia y momento de registro. La tasa de una jornada y las tasas históricas de las ventas no se reescriben.

La fecha comercial se calcula en Venezuela (UTC−04:00), independientemente de la zona horaria configurada en el equipo. El reloj del equipo debe mostrar una fecha y hora correctas.

## Dinero, cantidades y fiados

- Los precios y deudas base se almacenan como **centavos USD enteros**. Las cantidades son **milésimas enteras**, admitiendo fracciones como 0,250 kg. Los montos ingresados admiten dos decimales; la tasa admite hasta ocho.
- Se aceptan punto o coma decimal, sin separadores de miles. Se usa `Decimal` y redondeo comercial `ROUND_HALF_UP`; ningún cálculo monetario usa `float`.
- Cada subtotal se redondea a centavos USD; el total Bs. se convierte con la tasa de la jornada. Los precios del carrito quedan fijados cuando se agregan los productos, aunque luego se edite el catálogo.
- Efectivo acepta USD y Bs.; tarjeta y pago móvil se registran en Bs.; fiado se registra en USD y requiere cliente. Puede combinar hasta 50 partes de pago.
- La liquidación suma los pagos originales en Bs. y calcula el vuelto Bs. directamente. Ejemplo: total $2,50, tasa 911,6243 y efectivo Bs. 2.500,00 → vuelto **Bs. 220,94**. Si se elige entregar USD se informa su importe redondeado a centavos, **$0,24**. Sólo se descuenta del flujo de caja la moneda realmente elegida para entregar el vuelto.
- Un pago electrónico no genera excedentes en efectivo. Cuando una parte es fiada, el redondeo del principal a centavos USD puede producir un ajuste máximo de medio centavo USD: se muestra antes de confirmar y queda auditado en la venta y el cierre.
- Cada fiado vence a los 7 días, aparece en alerta desde el quinto y muestra el saldo Bs. a la tasa actual. Los abonos reducen la deuda USD y conservan el monto, moneda y tasa de su registro. Los abonos se incluyen en el flujo de caja sin contarse nuevamente como ventas.
- Los reportes en Bs. de ventas anteriores usan la tasa histórica de cada venta. El saldo Bs. de fiados pendientes usa la tasa de hoy. Las cuentas del cierre reflejan el flujo registrado por método y moneda, sin asumir un fondo inicial de efectivo.

## Protección de datos y apagones

La conexión activa ejecuta `PRAGMA journal_mode=WAL`, `PRAGMA synchronous=NORMAL`, claves foráneas y espera por bloqueo. Todas las escrituras se realizan dentro de transacciones explícitas con `commit` y `rollback`. Venta, detalle, pagos, fiado, movimiento de stock y limpieza del carrito forman **una sola transacción**. El token único del carrito impide duplicar una venta por doble confirmación o reintento.

El carrito usa `active_cart` y `cart_items`, tablas persistentes de trabajo. No son tablas `TEMP` de SQLite: esas desaparecerían al terminar el proceso. Cada cambio del carrito se guarda inmediatamente. Al reiniciar se pregunta si desea recuperar la venta pendiente, también después de una salida normal con carrito guardado.

**Límite de `NORMAL`:** según [SQLite](https://www.sqlite.org/pragma.html#pragma_synchronous), WAL con `NORMAL` mantiene la consistencia, pero un corte de energía o fallo del sistema puede revertir operaciones recientes ya confirmadas. No equivale a una garantía de persistencia total ante apagones. `iniciar_windows_seguro.bat` o `--durable` activa `FULL`, que sincroniza el WAL en cada transacción. Un UPS y una copia externa de los respaldos complementan esta protección.

Los respaldos se crean con [la API de backup de SQLite](https://docs.python.org/3/library/sqlite3.html#sqlite3.Connection.backup), incorporando los datos del WAL. No se copia únicamente el archivo principal mientras está abierto. Se verifica la integridad, se sincroniza el archivo y luego se publica la copia mediante reemplazo atómico.

- Al iniciar un día: `backups/database-AAAA-MM-DD-apertura.db`.
- Al cerrar: `backups/database-AAAA-MM-DD-cierre-N.db`, incluyendo la jornada ya sellada.
- Los respaldos se verifican en un hilo independiente para mantener activa la interfaz. Un fallo se muestra y permite reintentar; no se anuncia éxito sin una copia verificada.
- No se eliminan respaldos automáticamente. Copie periódicamente `backups/` y `images/` a otro disco; una copia en el mismo disco no protege ante la pérdida física del equipo.
- Sólo se admite una instancia por carpeta de datos mediante un bloqueo del sistema que se libera al terminar el proceso. No depende de borrar archivos de bloqueo después de un apagón.

### Restaurar un respaldo

1. Cierre todas las ventanas de SISTEMA JHORMA.
2. Conserve una copia completa de `database/`, incluyendo cualquier `database.db-wal` o `database.db-shm`. Conserve también `images/`.
3. En la carpeta de trabajo, retire los tres archivos `database.db`, `database.db-wal` y `database.db-shm` después de conservarlos. No deje un WAL antiguo junto a una base restaurada.
4. Copie el respaldo elegido como `database/database.db`. Los respaldos no incluyen las imágenes: restaure también `images/` si es necesario.
5. Ejecute `python main.py --check` y abra el sistema. Si el respaldo contiene un carrito pendiente podrá recuperarlo. Un cierre sellado en el respaldo seguirá sellado.

## Arquitectura y archivos

```text
SISTEMA_JHORMA/
├── main.py                     Entrada, opciones, registro de errores y bloqueo
├── database/
│   ├── connection.py           SQLite, transacciones, WAL, integridad y respaldos
│   ├── schema.sql              Esquema versionado y restricciones
│   └── database.db             Se crea automáticamente, vacío
├── models/
│   ├── products.py             Inventario, búsqueda, códigos internos y faltantes
│   ├── cart.py                 Borrador persistido y precios del carrito
│   ├── rates.py                Cliente HTTPS de DolarVzla y tasas locales
│   ├── customers.py            Clientes y datos de contacto
│   ├── credits.py              Saldos, antigüedad y abonos registrados
│   └── reports.py              Historial, métricas y cuentas del cierre
├── controllers/
│   ├── application.py          Apertura, venta atómica, abonos y sello de caja
│   └── payments.py             Validación y liquidación de pagos mixtos
├── views/
│   ├── app.py                  Ventana principal, atajos, foco y cambio de fecha
│   ├── sales.py                Venta y carrito
│   ├── products.py             Consulta y edición de productos
│   ├── shortages.py            Faltantes y avisos preventivos
│   ├── credits.py              Fiados y clientes
│   ├── checkout.py             Cobro, abonos y detalle de ventas
│   ├── reports.py              Reportes, gráfico y cierre
│   ├── dialogs.py              Modales, formularios, tasa y progreso de respaldo
│   ├── widgets.py              Tablas, buscador, imágenes y caché de iconos
│   └── theme.py                Colores, contraste y tipografía
├── utils/
│   ├── paths.py                Rutas relativas y sys._MEIPASS
│   ├── money.py                Decimal, centavos y cantidades
│   ├── clock.py                Fecha comercial en Venezuela
│   └── instance.py             Exclusión de instancias
├── Iconos/                     Los 16 PNG proporcionados
├── backups/                    Copias automáticas
├── images/products/            Imágenes importadas con nombres internos
├── logs/jhorma.log              Registro rotativo de errores, se crea al iniciar
├── tests/                      Pruebas de negocio y flujo gráfico
├── scripts/                    Datos demo y empaquetado de fuentes
├── Jhorma.spec                  Configuración de PyInstaller
└── *.bat                       Instalación, inicio, demo y compilación en Windows
```

Los módulos se importan desde la raíz. `resource_path()` resuelve los recursos incluidos con `os.path` y `sys._MEIPASS`; los datos modificables permanecen junto al proyecto o al ejecutable. No hay rutas personales ni absolutas incrustadas, ni dependencia del directorio actual de la terminal. La extracción temporal de PyInstaller nunca se usa como destino de las ventas o los respaldos. Véase la [documentación de rutas de PyInstaller](https://pyinstaller.org/en/stable/runtime-information.html).

Las imágenes seleccionadas se copian a `images/products/`; la base guarda su ruta relativa. Los archivos originales se cierran después de leerlos. La caché de iconos es finita y las miniaturas de productos se limitan a 24 entradas.

### Rendimiento previsto

Se usa una conexión SQLite principal, caché SQLite de 4 MiB, índices para código/fecha, búsqueda con espera de 140 ms, límite de 200 productos por búsqueda y tablas nativas `ttk.Treeview`. Sólo permanece montada la vista del módulo activo. El gráfico semanal utiliza un Canvas de Tk, sin pandas, NumPy ni Matplotlib. La interfaz está preparada para 1024×700 o superior.

Estas decisiones reducen memoria y trabajo de dibujo para un equipo con i3 y 4 GB. La prueba de rendimiento en el Windows 10 y lector físicos de destino sigue siendo necesaria; las verificaciones incluidas se ejecutaron en macOS con Python 3.12.

## Comprobaciones

```bash
python -m unittest discover -s tests -v
python -m tests.gui_smoke
python main.py --check
```

La primera orden ejecuta pruebas independientes en bases temporales, sin modificar la base real: transacciones, rollback por fallo inducido, doble confirmación, recuperación tras salida abrupta de un subproceso, stock negativo, tasas, vuelto, revalorización, abonos, respaldos, cierre y reportes. Las pruebas de API usan respuestas controladas y no necesitan internet.

`tests.gui_smoke` requiere una sesión gráfica. Recorre los cinco módulos, envía un código al buscador, acepta el modal de cantidad, verifica el retorno del foco, concreta una venta, registra producto/cliente, abona un fiado, prueba apertura API/manual y genera un respaldo de cierre. Usa su propia carpeta temporal. `--preview` muestra datos de demostración durante un minuto.

## Crear el ejecutable Windows

En Windows ejecute `compilar_windows.bat`. Instala PyInstaller, ejecuta las pruebas de negocio y produce:

```text
dist/SISTEMA JHORMA/SISTEMA JHORMA.exe
```

Distribuya **toda la carpeta** `SISTEMA JHORMA`, incluyendo `_internal/`. La modalidad de carpeta evita descomprimir todas las bibliotecas en cada arranque y facilita el mantenimiento. Los usuarios de esa distribución no necesitan instalar Python.

El ejecutable Windows debe compilarse y probarse en Windows; no se entrega un `.exe` generado en macOS. Para distribuir el código fuente sin bases ni otros archivos de trabajo ejecute `python scripts/pack_source.py`: crea `entrega/SISTEMA_JHORMA_codigo_fuente.zip`.
