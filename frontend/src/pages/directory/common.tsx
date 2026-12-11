import { FlaskConical } from "lucide-react";
import type { DirectoryUser } from "../../api/types";
import { Badge } from "../../components/ui";
import { formatDate as formatSharedDate } from "../../lib/format";

export function SimulatorBanner() {
  return (
    <div
      role="note"
      className="flex items-start gap-2 rounded-md border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900"
    >
      <FlaskConical className="mt-0.5 h-4 w-4 shrink-0" />
      <span>
        <strong>Simulator.</strong> These actions change synthetic records in the local IDENTIA
        AI database only. There is no connection to a real Active Directory and no command is
        executed.
      </span>
    </div>
  );
}

/** Enabled/disabled and locked are independent states; show both, always with text. */
export function AccountState({ user }: { user: Pick<DirectoryUser, "ad_account_enabled" | "ad_account_locked"> }) {
  return (
    <span className="inline-flex gap-1">
      <Badge value={user.ad_account_enabled ? "enabled" : "disabled"} />
      {user.ad_account_locked && <Badge value="locked" />}
    </span>
  );
}

/** Directory dates: "Never" when a value is missing (e.g. no last sign-in). */
export function formatDate(value: string | null, empty = "Never") {
  return formatSharedDate(value, empty);
}
