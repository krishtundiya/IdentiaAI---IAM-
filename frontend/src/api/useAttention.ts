import { useCallback, useEffect, useState } from "react";
import { api } from "./client";
import { useAuth } from "../auth/AuthContext";

export interface AttentionItem {
  id: string;
  count: number;
  label: string;
  to: string;
}

/**
 * Things waiting for the signed-in user, read from the same API endpoints the pages
 * use. Nothing is stored or invented: each entry is a live count, and a failed lookup
 * is simply left out.
 */
export function useAttention() {
  const { user, can } = useAuth();
  const [items, setItems] = useState<AttentionItem[]>([]);
  const [loading, setLoading] = useState(false);

  const refresh = useCallback(async () => {
    if (!user) return;
    setLoading(true);
    const checks: Promise<AttentionItem | null>[] = [];
    const safe = (p: Promise<AttentionItem>) => p.catch(() => null);

    if (can("request:approve")) {
      checks.push(
        safe(
          api.accessRequests({ scope: "approvals", limit: 1 }).then((r) => ({
            id: "approvals",
            count: r.total,
            label: r.total === 1 ? "access request awaits your decision" : "access requests await your decision",
            to: "/requests?tab=approvals",
          })),
        ),
      );
    }
    if (can("certification:review")) {
      checks.push(
        safe(
          api.myReviewItems().then((rows) => ({
            id: "reviews",
            count: rows.length,
            label: rows.length === 1 ? "access review item is assigned to you" : "access review items are assigned to you",
            to: "/governance",
          })),
        ),
      );
    }
    if (can("workflow:manage")) {
      checks.push(
        safe(
          api.workflows({ status: "failed", limit: 1 }).then((r) => ({
            id: "failed-workflows",
            count: r.total,
            label: r.total === 1 ? "lifecycle workflow has failed" : "lifecycle workflows have failed",
            to: "/workflows?status=failed",
          })),
        ),
      );
    }
    if (can("ticket:process")) {
      checks.push(
        safe(
          api.tickets({ status: "open", limit: 1 }).then((r) => ({
            id: "open-tickets",
            count: r.total,
            label: r.total === 1 ? "ticket is open and not yet started" : "tickets are open and not yet started",
            to: "/tickets?status=open",
          })),
        ),
      );
    }
    if (!can("request:approve")) {
      checks.push(
        safe(
          api.accessRequests({ scope: "mine", status: "pending", limit: 1 }).then((r) => ({
            id: "my-pending",
            count: r.total,
            label: r.total === 1 ? "of your access requests is waiting for approval" : "of your access requests are waiting for approval",
            to: "/requests",
          })),
        ),
      );
    }
    const results = await Promise.all(checks);
    setItems(results.filter((x): x is AttentionItem => !!x && x.count > 0));
    setLoading(false);
    // `can` is derived from user.role, so the user is the real dependency.
  }, [user]);

  useEffect(() => {
    void refresh();
    const timer = window.setInterval(() => void refresh(), 60_000);
    return () => window.clearInterval(timer);
  }, [refresh]);

  return { items, total: items.reduce((s, i) => s + i.count, 0), loading, refresh };
}
