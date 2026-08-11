# web/ — Next.js-Frontend

Next.js 16.2 mit App Router und Turbopack, React 19.2, Tailwind und shadcn/ui.

## Bevor du hier Code schreibst

**Diese Next.js-Version ist nicht die, die du kennst.** 16.x bringt Breaking
Changes bei APIs, Konventionen und Dateistruktur. Der verlässliche Weg ist der
mitgelieferte Guide zur installierten Version, nicht das Gedächtnis und nicht
ein Blogpost:

```
web/node_modules/next/dist/docs/
```

Deprecation-Hinweise dort ernst nehmen. Sie stehen da, weil die alte Form in
dieser Version bereits nicht mehr trägt.

## Befehle

```bash
npm install
npm run codegen   # OpenAPI-Schema und TypeScript-Typen aus den Pydantic-Modellen
npm run build     # bricht bei Schema-Drift ab (scripts/check-drift.sh)
```

Der Dev-Server startet nicht hier, sondern über `scripts/dev.sh` im Repo-Root:
er fährt API und Frontend zusammen hoch. Das Frontend spricht die API
ausschließlich über den `/api/*`-Rewrite, es gibt nur einen Origin.

## Konventionen

- Alle sichtbaren Texte auf Deutsch, nüchtern, ohne Ausrufezeichen und Emoji.
- Fachliche Erklärtexte kommen aus dem Backend, nicht aus dem Frontend.
- Es gibt keinen Lint- und keinen separaten Typecheck-Befehl. Der Gate ist
  `npm run build`, das `tsc` implizit mitführt.

Alle weiteren Details stehen in der Root-README.
