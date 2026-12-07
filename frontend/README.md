# Frontend

Vite + React + TypeScript + Tailwind CSS v4 + shadcn/ui (ver ADR-002).

## Comandos

Desde la raíz del repositorio (recomendado):

- `make install`: instala dependencias de Python y del frontend (`npm ci`).
- `make openapi`: regenera el snapshot `docs/api/openapi.json` y los tipos `src/api/schema.d.ts`.
- `make frontend-check`: `check:api`, `typecheck`, `test` y `build`.
- `make check`: lint y pytest del backend más `frontend-check`.

Desde `frontend/`:

- `npm ci`: instala exactamente las versiones de `package-lock.json`.
- `npm run dev`: servidor de desarrollo en `http://localhost:5173`.
- `npm run build`: `tsc -b` y `vite build` (genera `dist/`).
- `npm run typecheck`: `tsc --noEmit` sobre `src/`.
- `npm run test`: Vitest con jsdom y Testing Library.
- `npm run gen:api`: regenera `src/api/schema.d.ts` desde `../docs/api/openapi.json`.
- `npm run check:api`: falla si `schema.d.ts` no coincide con el snapshot OpenAPI (deriva).

## Proxy de desarrollo

`vite.config.ts` reenvía `/api` al backend. Por defecto apunta a `http://localhost:8000`;
para cambiarlo, define `FINRAG_API_URL` (por ejemplo `FINRAG_API_URL=http://localhost:8001 npm run dev`).
El cliente usa rutas relativas `/api/...`, así que funciona igual cuando lo sirva FastAPI.

## Notas

- `src/api/schema.d.ts` se genera: no lo edites a mano.
- `src/components/ui/` contiene componentes de shadcn/ui; solo `button` está añadido.
- `src/index.css` incluye el tema de shadcn/ui inlineado (`shadcn eject`), sin dependencia en runtime del paquete `shadcn`.
