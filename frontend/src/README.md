# Frontend conventions

`App.tsx` composes the three module pages, synchronized observation controls and methodology dialog. `components.tsx` contains shared financial metrics, TanStack tables and ECharts wrappers. `api.ts` defines the response envelope and formatting helpers.

Query keys include the historical observation and every applicable filter. Refresh invalidates the Query cache. Backend queries filter timestamps before serialization. UI values are decimal returns until display formatting; null always displays as N/A. Four-hour histories render missing grid values as breaks. Weekly structural histories retain weekly dates.

Use the existing page and chart patterns for future notebook-derived modules; add a backend dataset allowlist entry and a scoped resource before adding frontend navigation. Do not add predictive calculations here.
