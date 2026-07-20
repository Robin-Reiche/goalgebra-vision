/**
 * Streaming-Weiterleitung des Video-Uploads an die FastAPI.
 *
 * Warum dieser Handler existiert, obwohl AD-8 den `/api/*`-Rewrite als Weg
 * vorschreibt: Next 16.2.10 klont den Request-Body im externen Rewrite-Pfad
 * und puffert ihn im Speicher (`resolve-routes.js` haengt den clonableBody
 * an, `router-server.js` schickt ihn durch `cloneBodyStream()`). Ohne
 * Konfiguration kappt das bei 10 MiB — still, nur ein console.warn, der
 * Client bekommt keinen Fehler und die FastAPI einen abgeschnittenen
 * Multipart-Body. Mit hochgesetztem `proxyClientMaxBodySize` laeuft es
 * durch, kostet aber gemessene 7,25 GB RSS fuer eine 6,69-GB-Datei.
 *
 * Ein Route Handler liegt vor dem Rewrite (Filesystem-Routing gewinnt gegen
 * afterFiles-Rewrites) und reicht den Body als Stream weiter. Gemessen an
 * derselben 6,69-GB-Datei, RSS-Zuwachs des next-server:
 *
 *   Rewrite mit proxyClientMaxBodySize 9gb   ~6300 MB
 *   Route Handler mit fetch + duplex "half"  ~6765 MB
 *   Route Handler mit node:http + pipe          6 MB
 *
 * Eigener Pfad `/api/vision/upload` statt `/api/vision/analyses`, weil ein
 * Route Handler den ganzen Pfad uebernimmt: nur POST zu definieren wuerde
 * die GET-Liste desselben Pfads mit 405 beantworten statt sie an den
 * Rewrite durchzureichen. So bleibt jeder andere Vision-Aufruf unveraendert
 * auf dem regulaeren Weg. Der Ziel-Endpunkt der API bleibt
 * `POST /api/vision/analyses`, der OpenAPI-Vertrag aendert sich nicht.
 *
 * AD-8 bleibt inhaltlich gewahrt: der Browser spricht weiterhin genau einen
 * Origin (den Next-Port), es gibt kein CORS und keine zweite Basis-URL im
 * Client-Bundle. Abweichend ist nur der Transportmechanismus fuer diesen
 * einen Pfad.
 */

import http from "node:http";
import { Readable, pipeline } from "node:stream";

// Dieselbe Quelle wie next.config.ts und die Server-Komponenten.
const API_BASE = process.env.SQUADVECTOR_API_BASE ?? "http://localhost:8000";

// Node-Runtime ist Pflicht: die Edge-Runtime erreicht die lokale FastAPI nicht.
export const runtime = "nodejs";

/**
 * Reicht den Request-Body mit Node's http-Client weiter.
 *
 * Bewusst NICHT `fetch` mit `duplex: "half"`: gemessen puffert undici den
 * Body dabei vollstaendig (7671 MB RSS fuer eine 6,69-GB-Datei). Ein
 * `pipe()` auf einen Node-Socket haelt dagegen nur die Chunks im Flug.
 */
function streameWeiter(request: Request): Promise<Response> {
  const ziel = new URL(`${API_BASE}/api/vision/analyses`);
  return new Promise((erfuellen, ablehnen) => {
    const anfrage = http.request(
      {
        hostname: ziel.hostname,
        port: ziel.port,
        path: ziel.pathname,
        method: "POST",
        headers: {
          "content-type": request.headers.get("content-type") ?? "",
          // Laenge durchreichen, wo bekannt: sonst chunked, das kann
          // Starlette beim Multipart-Parsen teurer werden.
          ...(request.headers.get("content-length")
            ? { "content-length": request.headers.get("content-length") as string }
            : {}),
        },
      },
      (antwort) => {
        erfuellen(
          new Response(Readable.toWeb(antwort) as ReadableStream, {
            status: antwort.statusCode ?? 502,
            headers: {
              "content-type": antwort.headers["content-type"] ?? "application/json",
            },
          })
        );
      }
    );
    anfrage.on("error", ablehnen);
    // Bricht der Client mitten im Upload ab, raeumt das den Upstream-Socket
    // ab, statt die FastAPI eine abgeschnittene Datei schreiben zu lassen.
    const beiAbbruch = () => anfrage.destroy();
    request.signal.addEventListener("abort", beiAbbruch, { once: true });
    // Web-Stream in einen Node-Stream und direkt in den Socket pipen.
    // `pipeline` statt `pipe`, weil nur pipeline die ausgehende Anfrage bei
    // einem Fehler der Quelle mit zerstoert.
    pipeline(Readable.fromWeb(request.body as never), anfrage, (fehler) => {
      request.signal.removeEventListener("abort", beiAbbruch);
      if (fehler) {
        ablehnen(fehler);
      }
    });
  });
}

export async function POST(request: Request): Promise<Response> {
  if (request.body === null) {
    return Response.json(
      {
        type: "about:blank",
        title: "Ungültige Anfrage",
        status: 422,
        detail: "Die Anfrage trägt keine Datei.",
        instance: "/api/vision/upload",
      },
      { status: 422, headers: { "content-type": "application/problem+json" } }
    );
  }

  let antwort: Response;
  try {
    antwort = await streameWeiter(request);
  } catch (error) {
    // Die API ist waehrend des Uploads weggebrochen: gleiches Fehlerbild wie
    // fetchApi (use-data.ts), damit das Frontend nichts Neues lernen muss.
    console.error("[vision-upload] Weiterleitung fehlgeschlagen:", error);
    return Response.json(
      {
        type: "about:blank",
        title: "Serverfehler",
        status: 502,
        detail: `API nicht erreichbar: ${
          error instanceof Error ? error.message : "unbekannter Fehler"
        }`,
        instance: "/api/vision/upload",
      },
      { status: 502, headers: { "content-type": "application/problem+json" } }
    );
  }

  // Antwort unveraendert durchreichen (problem+json inklusive Status).
  return new Response(antwort.body, {
    status: antwort.status,
    headers: {
      "content-type":
        antwort.headers.get("content-type") ?? "application/json",
    },
  });
}
