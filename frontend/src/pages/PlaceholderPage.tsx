import { Construction } from "lucide-react";

interface PlaceholderPageProps {
  title: string;
  phase: string;
}

export function PlaceholderPage({ title, phase }: PlaceholderPageProps) {
  return (
    <div className="rounded-lg border border-dashed border-slate-300 bg-white p-8 text-center">
      <Construction className="mx-auto h-10 w-10 text-slate-400" />
      <h1 className="mt-3 text-xl font-semibold text-slate-900">{title}</h1>
      <p className="mt-1 text-sm text-slate-600">
        This module is not implemented yet. Planned for <span className="font-medium">{phase}</span>.
      </p>
    </div>
  );
}
