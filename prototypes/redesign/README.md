# Prototipo de rediseño UX/UI de cupii

Prototipo **independiente** y navegable de alta fidelidad con tres direcciones artísticas, la versión actual (capturas reales) y la propuesta recomendada. No toca la app (`apps/mobile`), ni la API, ni la base de datos, y **no tiene dependencias**.

## Ejecutar

```bash
cd prototypes/redesign
npm run dev          # → http://127.0.0.1:5180
```

Requisitos: Node ≥ 18. Sin `npm install`, sin backend y sin cuentas. Otro puerto: `PORT=5181 npm run dev`.

`npm run build` genera `dist/` autocontenido (copia las fotos de demo) para abrirlo con cualquier servidor estático, p. ej. `python3 -m http.server -d dist 5180`.

## Qué hay

- **Barra superior:** dirección (Actual · A Sobremesa · B Verbena ★ · C Nocturna; teclas 1–4) y vista (Prototipo · Actual vs. nueva · 3 direcciones · Sistema · Documento).
- **Barra lateral:** las 14 pantallas por flujo (Acceso, Cupido, Encontrar pareja, Tú); «nueva» = no existe en la app actual.
- **Panel derecho:** ficha de cada pantalla (problemas, cambios, motivo, composición y componentes).
- Interacción: arrastrar tarjetas (Cupido y «Para ti»), ← → para votar, toques por zonas en la galería, hojas de perfil, avisos con deshacer, revelación del match, rompehielos y envío en el chat.

El documento completo de la propuesta es [PROPUESTA.md](PROPUESTA.md) (también visible dentro del prototipo).

## Estructura

| Archivo | Contenido |
|---|---|
| `index.html` | Lienzo del prototipo |
| `src/app.js` | Estado por teléfono, navegación, gestos, animaciones y vistas |
| `src/screens.js` | Las 14 pantallas (HTML por dirección) |
| `src/directions.js` | Tokens de las tres direcciones (única fuente) |
| `src/notes.js` | Fichas de diseño y mapeo con las capturas actuales |
| `src/data.js` | Identidades ficticias de la demo |
| `src/icons.js` | Iconos de trazo, símbolo «¡Flechazo!» y wordmark |
| `src/styles.css` | Lienzo, componentes y personalidad de cada dirección |
| `assets/current/` | Capturas reales de la app actual (demo web, 390 px) |
| `assets/fonts/` | Fraunces, Instrument Sans, Bricolage Grotesque, Plus Jakarta Sans, Unbounded y Manrope (OFL, Google Fonts) |
| `server.mjs` / `build.mjs` | Servidor estático y empaquetado, sin dependencias |

Las fotos son las sintéticas de `apps/mobile/assets/demo-photos` (identidades ficticias; licencia del modelo pendiente de confirmar: **no usar fuera de desarrollo**).
