import { Suspense } from "react";
import Workspace from "@/components/Workspace";
export default function Page() {
  return (
    <Suspense fallback={<main className="loading">Opening SocietyOS…</main>}>
      <Workspace />
    </Suspense>
  );
}
