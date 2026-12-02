/** The React context of the kit: one client and one central login per app. */

import { type ReactNode, createContext, useContext, useState } from "react";

import type { TripaulxClient } from "../core/client";
import { CentralLoginController, type CentralLoginOptions } from "../core/login";

interface TripaulxContextValue {
  client: TripaulxClient;
  login: CentralLoginController;
}

const TripaulxContext = createContext<TripaulxContextValue | null>(null);

export interface TripaulxProviderProps {
  client: TripaulxClient;
  /** Options of the central login state machine. */
  loginOptions?: CentralLoginOptions;
  children?: ReactNode;
}

export function TripaulxProvider({ client, loginOptions, children }: TripaulxProviderProps) {
  const [value] = useState<TripaulxContextValue>(() => ({
    client,
    login: new CentralLoginController(client, loginOptions),
  }));
  return <TripaulxContext.Provider value={value}>{children}</TripaulxContext.Provider>;
}

function useTripaulxContext(): TripaulxContextValue {
  const value = useContext(TripaulxContext);
  if (!value) throw new Error("Wrap the app in <TripaulxProvider client={...}>.");
  return value;
}

/** The client given to the provider. */
export function useTripaulxClient(): TripaulxClient {
  return useTripaulxContext().client;
}

/** The central login state machine shared by the hooks. */
export function useCentralLoginController(): CentralLoginController {
  return useTripaulxContext().login;
}
