# Next CRUD Template

Next.js (App Router) + TypeScript + Tailwind CSS v4 CRUD starter.
Uses Server Components + Server Actions with an in-memory mock DB.

## Getting started

```bash
npm install
npm run dev
```

## Structure

- `src/app/` – routing only (pages, layout, `error.tsx`, `not-found.tsx`)
- `src/features/items/` – feature code: `actions.ts` (Server Actions), `types.ts`, `components/`
- `src/lib/db.ts` – in-memory data store (resets on restart); swap for a real DB keeping the same function signatures

Add new resources as `src/features/<name>/` and keep `src/app` thin.

## Scripts

`dev`, `build`, `start`, `typecheck`
