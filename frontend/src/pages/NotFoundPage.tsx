import { Link } from "react-router-dom";
import { Compass } from "lucide-react";

export function NotFoundPage() {
  return (
    <div className="rounded-lg border border-dashed border-slate-300 bg-white p-8 text-center">
      <Compass className="mx-auto h-10 w-10 text-slate-400" />
      <h1 className="mt-3 text-xl font-semibold text-slate-900">Page not found</h1>
      <p className="mt-1 text-sm text-slate-600">This address doesn't match any page.</p>
      <Link className="btn-primary mt-4 inline-flex" to="/">
        Go to the dashboard
      </Link>
    </div>
  );
}
