/**
 * Read the data a Django template hands to an island.
 *
 * In the template: `{{ data|json_script:"greeting-data" }}` (Django escapes it
 * safely); here: `readBootstrap<Greeting>("greeting-data")`. Data scripts are
 * not executed, so they need no CSP nonce.
 */
export function readBootstrap<T>(id: string): T | null {
  const element = document.getElementById(id);
  if (!element?.textContent) return null;
  try {
    return JSON.parse(element.textContent) as T;
  } catch {
    return null;
  }
}

/** Run `mount` for every element matching `selector` once the page is ready. */
export function onReady(selector: string, mount: (element: HTMLElement) => void): void {
  const run = () => document.querySelectorAll<HTMLElement>(selector).forEach(mount);
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", run, { once: true });
  } else {
    run();
  }
}
