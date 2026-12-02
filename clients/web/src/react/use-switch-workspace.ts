/** Going from one workspace to another without signing in again. */

import { useCallback, useState } from "react";

import { useCentralLoginController } from "./provider";

export interface SwitchResult {
  /**
   * True when the switch stopped at a screen of the central login (the
   * workspace must be unlocked, the second factor typed, or the central
   * session ended): show the login, which already sits on that step.
   */
  needsUnlock: boolean;
}

/**
 * Switch to another workspace of the central session.
 *
 * It asks for a new entry pass and redeems it. The previous workspace is
 * logged out (its refresh token revoked) as soon as the new one signs in, so
 * the page never holds two workspaces' tokens.
 */
export function useSwitchWorkspace(): { switchTo(workspaceId: string): Promise<SwitchResult>; switching: boolean } {
  const controller = useCentralLoginController();
  const [switching, setSwitching] = useState(false);

  const switchTo = useCallback(
    async (workspaceId: string): Promise<SwitchResult> => {
      setSwitching(true);
      try {
        if (!controller.getState().workspaces.some((item) => item.id === workspaceId)) {
          await controller.loadWorkspaces();
        }
        if (controller.getState().workspaces.length > 0) await controller.chooseWorkspace(workspaceId);
        return { needsUnlock: controller.getState().step !== "done" };
      } finally {
        setSwitching(false);
      }
    },
    [controller],
  );

  return { switchTo, switching };
}
