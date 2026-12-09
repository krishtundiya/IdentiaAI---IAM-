import { FormEvent, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../../api/client";
import { useApi } from "../../api/useApi";
import type { EmployeeInput } from "../../api/types";
import { Card, ErrorBanner, Loading, PageHeader } from "../../components/ui";
import { ManagerPicker } from "./ManagerPicker";

const EMPTY: EmployeeInput = {
  employee_number: "",
  name: "",
  email: "",
  job_title: "",
  department_id: 0,
  manager_id: null,
  ad_username: "",
};

type Errors = Partial<Record<keyof EmployeeInput, string>>;

export function validate(values: EmployeeInput, isEdit: boolean): Errors {
  const errors: Errors = {};
  if (!values.name.trim()) errors.name = "Name is required.";
  if (!values.job_title.trim()) errors.job_title = "Job title is required.";
  if (!values.department_id) errors.department_id = "Choose a department.";
  if (!isEdit) {
    if (values.employee_number.trim().length < 3)
      errors.employee_number = "At least 3 characters.";
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(values.email)) errors.email = "Enter a valid email.";
    if (!/^[A-Za-z0-9._-]{2,}$/.test(values.ad_username))
      errors.ad_username = "Letters, digits, dot, underscore or dash (min 2).";
  }
  return errors;
}

export function IdentityFormPage() {
  const { id } = useParams();
  const isEdit = id !== undefined;
  const navigate = useNavigate();
  const departments = useApi(() => api.departments(), []);
  const existing = useApi(
    () => (isEdit ? api.employee(Number(id)) : Promise.resolve(null)),
    [id],
  );
  const [values, setValues] = useState<EmployeeInput>(EMPTY);
  const [errors, setErrors] = useState<Errors>({});
  const [serverError, setServerError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (existing.data) {
      const e = existing.data;
      setValues({
        employee_number: e.employee_number,
        name: e.name,
        email: e.email,
        job_title: e.job_title,
        department_id: e.department_id,
        manager_id: e.manager_id,
        ad_username: e.ad_username,
      });
    }
  }, [existing.data]);

  const set = <K extends keyof EmployeeInput>(key: K, value: EmployeeInput[K]) =>
    setValues((v) => ({ ...v, [key]: value }));

  async function submit(ev: FormEvent) {
    ev.preventDefault();
    const found = validate(values, isEdit);
    setErrors(found);
    if (Object.keys(found).length) return;
    setBusy(true);
    setServerError(null);
    try {
      if (isEdit) {
        const { name, job_title, department_id, manager_id } = values;
        await api.updateEmployee(Number(id), { name, job_title, department_id, manager_id });
        navigate(`/identities/${id}`, { state: { flash: "Identity updated." } });
      } else {
        const created = await api.createEmployee(values);
        navigate(`/identities/${created.id}`, { state: { flash: "Identity created." } });
      }
    } catch (e) {
      setServerError(e instanceof Error ? e.message : "Save failed");
    } finally {
      setBusy(false);
    }
  }

  if (isEdit && existing.loading) return <Loading />;
  if (isEdit && existing.error) return <ErrorBanner message={existing.error} />;

  const field = (key: keyof EmployeeInput, label: string, props: object = {}) => (
    <label className="block text-sm">
      <span className="font-medium text-slate-700">{label}</span>
      <input
        className="input mt-1"
        value={String(values[key] ?? "")}
        onChange={(e) => set(key, e.target.value as never)}
        aria-invalid={!!errors[key]}
        {...props}
      />
      {errors[key] && <span className="mt-1 block text-xs text-rose-700">{errors[key]}</span>}
    </label>
  );

  return (
    <div className="space-y-6">
      <PageHeader
        title={isEdit ? `Edit ${existing.data?.name ?? "identity"}` : "New identity"}
        description="All identities are synthetic. Lifecycle state is changed from the identity page."
      />
      <Card className="max-w-3xl">
        <form onSubmit={submit} className="grid gap-4 md:grid-cols-2" noValidate>
          {field("employee_number", "Employee number", { disabled: isEdit })}
          {field("name", "Full name")}
          {field("email", "Email", { disabled: isEdit, type: "email" })}
          {field("ad_username", "AD username", { disabled: isEdit })}
          {field("job_title", "Job title")}
          <label className="block text-sm">
            <span className="font-medium text-slate-700">Department</span>
            <select
              className="input mt-1"
              value={values.department_id || ""}
              onChange={(e) => set("department_id", Number(e.target.value))}
              aria-invalid={!!errors.department_id}
            >
              <option value="">Select…</option>
              {departments.data?.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name}
                </option>
              ))}
            </select>
            {errors.department_id && (
              <span className="mt-1 block text-xs text-rose-700">{errors.department_id}</span>
            )}
          </label>
          <div className="block text-sm md:col-span-2">
            <span className="font-medium text-slate-700">Manager (optional)</span>
            <div className="mt-1">
              <ManagerPicker
                value={values.manager_id}
                initialName={existing.data?.manager_name}
                excludeId={isEdit ? Number(id) : undefined}
                onChange={(m) => set("manager_id", m)}
              />
            </div>
          </div>
          {serverError && (
            <div className="md:col-span-2">
              <ErrorBanner message={serverError} />
            </div>
          )}
          <div className="flex gap-2 md:col-span-2">
            <button type="submit" className="btn-primary" disabled={busy}>
              {busy ? "Saving..." : isEdit ? "Save changes" : "Create identity"}
            </button>
            <Link to={isEdit ? `/identities/${id}` : "/identities"} className="btn-secondary">
              Cancel
            </Link>
          </div>
        </form>
      </Card>
    </div>
  );
}
