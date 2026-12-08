import { Suspense } from "react";
import Workspace from "@/components/Workspace";
// The static export pre-renders only "/"; Django serves that page for every
// other path and the client router reads the real URL.
export function generateStaticParams() {
  return [{ slug: [] }];
}
export default function Page() {
  return (
    <Suspense fallback={<main className="loading">Opening SocietyOS…</main>}>
      <Workspace />
    </Suspense>
  );
}
