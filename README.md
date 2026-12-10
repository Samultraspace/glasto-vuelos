# Rastreador de vuelos · Glastonbury 2027

Revisa todos los días los precios en Google Flights y manda una notificación a Sam y Yara por Pushover.

- **Rutas:** México ⇄ Londres (ida 16, 17 o 18 de junio y regreso el 30) y multidestino México → Manchester / Londres → México.
- **Precio objetivo:** $18,500 MXN por persona. **Fecha límite de compra:** 25 de enero de 2027.
- **Panel:** la página de GitHub Pages de este repositorio (carpeta `docs`).

## Cómo se usa

- **Correrlo a mano:** pestaña *Actions* → *Rastreador de vuelos* → *Run workflow*.
- **Cambiar fechas u objetivo:** edita `config.json` (lápiz ✏️ → *Commit changes*).
- **Pausarlo:** *Actions* → *Rastreador de vuelos* → `···` → *Disable workflow*.

## Secretos necesarios (Settings → Secrets and variables → Actions)

- `SERPAPI_KEY`: clave de serpapi.com
- `PUSHOVER_TOKEN`: API token de la aplicación creada en pushover.net
- `PUSHOVER_USERS`: user keys de Pushover separadas por coma
