/**
 * Example island: React takes over one element the server already rendered.
 *
 * Template:
 *   {% vite_entry "src/islands/greeting.tsx" %}
 *   <div data-island="greeting" data-name="{{ name }}">{{ name }}</div>
 *
 * The server's HTML stays readable for crawlers and agents; the island adds
 * the interaction. Larger data goes through json_script (see lib/bootstrap).
 */
import { StrictMode, useState } from "react";
import { createRoot } from "react-dom/client";

import { onReady } from "@/lib/bootstrap";

function Greeting({ name }: { name: string }) {
  const [count, setCount] = useState(0);
  return (
    <button
      type="button"
      className="rounded-lg bg-brand px-4 py-2 text-brand-contrast"
      onClick={() => setCount(count + 1)}
    >
      {name} · {count}
    </button>
  );
}

onReady('[data-island="greeting"]', (element) => {
  createRoot(element).render(
    <StrictMode>
      <Greeting name={element.dataset.name ?? ""} />
    </StrictMode>,
  );
});
