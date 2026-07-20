import type { Metadata } from "next";

import { VideoAnalysen } from "./analysen";

export const metadata: Metadata = { title: "Video-Analyse" };

export default function VideoAnalysePage() {
  return (
    <>
      <h1 className="text-heading-page">Video-Analyse</h1>
      <p className="mt-s1 text-meta text-text-muted">
        Analysen aus eigenem Videomaterial
      </p>
      <VideoAnalysen />
    </>
  );
}
