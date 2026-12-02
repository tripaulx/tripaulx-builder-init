/** A controller wired to the fake backend, with a clock the test moves. */

import { createTripaulxClient } from "../src/core/client";
import { CentralLoginController } from "../src/core/login";
import { ORIGIN, happyBackend, type FakeServer } from "./fake-server";

export function loginSetup(server: FakeServer = happyBackend(), options: { autoChooseSingle?: boolean } = {}) {
  const clock = { now: 1_000_000 };
  const client = createTripaulxClient({ baseUrl: ORIGIN, fetch: server.fetch });
  const login = new CentralLoginController(client, { ...options, now: () => clock.now });
  return { server, client, login, clock, state: () => login.getState() };
}

/** Run the e-mail and code steps. */
export async function proven(
  setup: ReturnType<typeof loginSetup>,
  opts: { trustDevice?: boolean } = {},
): Promise<void> {
  await setup.login.submitEmail("  jane@example.com ");
  await setup.login.submitCode("123456", opts);
}
