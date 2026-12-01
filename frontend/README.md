# IPMS-SEP frontend

React + TypeScript + Tailwind CSS (v3), built with Vite.

## Run (with the backend running on port 8000)

```
npm install
npm run dev
```

Open http://localhost:5173. API calls to `/api` are passed through to the backend.

Use **Working as** in the header to switch between dummy users (stand-in for login).

## Check

```
npm run typecheck
npm test
npm run build
```

## Notes

- **Brand colours** live only in `tailwind.config.js`. The gradient's purple end is a
  placeholder until the official AUMOVIO value is known.
- **Tailwind v3, not v4:** v4's native file scanner is blocked by Windows Application
  Control on the development PC. v3 is pure JavaScript and works under that policy.
- Portfolio filters and sorting are kept in the web address, so a filtered view can be
  bookmarked or shared.

## Where things live

| Path | What |
|---|---|
| `src/api/` | Backend types, fetch wrapper (adds `X-User`), data hooks |
| `src/lib/filters.ts` | Filters ⇄ web address ⇄ API query, sorting |
| `src/lib/labels.ts` | Display labels and date formatting |
| `src/components/` | App shell (header, user picker) and shared UI |
| `src/pages/PortfolioPage.tsx` | Portfolio list |
| `src/pages/InventionDetailPage.tsx` | Read-only invention detail with history |
| `src/pages/wizard/` | 4-step data-entry wizard (Idea, Contributions, Standardization & SEP assessment, ETSI reporting) |
| `src/components/form.tsx` | Shared form fields and buttons |
