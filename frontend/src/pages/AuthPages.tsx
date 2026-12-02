import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { ApiError } from "../api/client";
import { SkipLink } from "../components/SkipLink";
import { useAuth } from "../auth/AuthContext";

export function LoginPage(): JSX.Element {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function handleSubmit(event: React.FormEvent): Promise<void> {
    event.preventDefault();
    setError(null);
    if (!email.trim() || !password) {
      setError("Ingrese su correo electrónico y contraseña.");
      return;
    }
    setBusy(true);
    try {
      await login({ email: email.trim(), password });
      navigate("/", { replace: true });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "No se pudo iniciar sesión.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <SkipLink />
      <main id="main" className="content auth" role="main" tabIndex={-1}>
        <section className="card card--narrow" aria-labelledby="titulo-login">
        <h1 id="titulo-login">Iniciar sesión</h1>
        <p>
          Acceda a SaludFácil con su correo electrónico y contraseña.
        </p>

        <form onSubmit={handleSubmit} noValidate>
          <div className="field">
            <label htmlFor="email">Correo electrónico</label>
            <input
              id="email"
              type="email"
              autoComplete="email"
              required
              value={email}
              onChange={(event) => setEmail(event.target.value)}
            />
          </div>

          <div className="field">
            <label htmlFor="password">Contraseña</label>
            <input
              id="password"
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
          </div>

          {error !== null && (
            <p className="error" role="alert">
              {error}
            </p>
          )}

          <button type="submit" className="button button--primary" disabled={busy}>
            {busy ? "Ingresando…" : "Ingresar"}
          </button>
        </form>

        <p className="auth-links">
          ¿No tiene una cuenta? <Link to="/registro">Regístrese aquí</Link>
        </p>
      </section>
      </main>
    </>
  );
}

export function RegisterPage(): JSX.Element {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [values, setValues] = useState({
    first_name: "",
    last_name: "",
    dni: "",
    email: "",
    phone: "",
    password: "",
  });
  const [error, setError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);

  function update(field: keyof typeof values, value: string): void {
    setValues((prev) => ({ ...prev, [field]: value }));
    setFieldErrors((prev) => {
      if (!prev[field]) return prev;
      const next = { ...prev };
      delete next[field];
      return next;
    });
  }

  function validate(): Record<string, string> {
    const errs: Record<string, string> = {};
    if (!values.first_name.trim()) errs.first_name = "El nombre es obligatorio.";
    if (!values.last_name.trim()) errs.last_name = "El apellido es obligatorio.";
    if (!values.dni.trim()) errs.dni = "El DNI es obligatorio.";
    else if (!/^\d{8}$/.test(values.dni.trim())) errs.dni = "El DNI debe contener exactamente 8 dígitos.";
    if (!values.email.trim()) errs.email = "El correo electrónico es obligatorio.";
    if (!values.phone.trim()) errs.phone = "El teléfono es obligatorio.";
    if (!values.password) errs.password = "La contraseña es obligatoria.";
    else if (values.password.length < 8) errs.password = "La contraseña debe tener al menos 8 caracteres.";
    return errs;
  }

  async function handleSubmit(event: React.FormEvent): Promise<void> {
    event.preventDefault();
    setError(null);
    const errs = validate();
    setFieldErrors(errs);
    if (Object.keys(errs).length > 0) {
      setError("Revise los campos señalados.");
      return;
    }
    setBusy(true);
    try {
      await register(values);
      navigate("/", { replace: true });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "No se pudo completar el registro.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <SkipLink />
      <main id="main" className="content auth" role="main" tabIndex={-1}>
        <section className="card card--narrow" aria-labelledby="titulo-registro">
        <h1 id="titulo-registro">Crear cuenta de paciente</h1>
        <p>Complete el formulario para registrarse en SaludFácil.</p>

        <form onSubmit={handleSubmit} noValidate>
          <div className="field">
            <label htmlFor="first_name">Nombres</label>
            <input
              id="first_name"
              autoComplete="given-name"
              required
              aria-invalid={fieldErrors.first_name ? true : undefined}
              aria-describedby={fieldErrors.first_name ? "first_name-error" : undefined}
              value={values.first_name}
              onChange={(event) => update("first_name", event.target.value)}
            />
            {fieldErrors.first_name && (
              <small className="error" id="first_name-error" role="alert">
                {fieldErrors.first_name}
              </small>
            )}
          </div>

          <div className="field">
            <label htmlFor="last_name">Apellidos</label>
            <input
              id="last_name"
              autoComplete="family-name"
              required
              aria-invalid={fieldErrors.last_name ? true : undefined}
              aria-describedby={fieldErrors.last_name ? "last_name-error" : undefined}
              value={values.last_name}
              onChange={(event) => update("last_name", event.target.value)}
            />
            {fieldErrors.last_name && (
              <small className="error" id="last_name-error" role="alert">
                {fieldErrors.last_name}
              </small>
            )}
          </div>

          <div className="field">
            <label htmlFor="dni">DNI (8 dígitos)</label>
            <input
              id="dni"
              inputMode="numeric"
              maxLength={8}
              autoComplete="off"
              required
              aria-invalid={fieldErrors.dni ? true : undefined}
              aria-describedby={fieldErrors.dni ? "dni-error" : undefined}
              value={values.dni}
              onChange={(event) => update("dni", event.target.value)}
            />
            {fieldErrors.dni && (
              <small className="error" id="dni-error" role="alert">
                {fieldErrors.dni}
              </small>
            )}
          </div>

          <div className="field">
            <label htmlFor="email">Correo electrónico</label>
            <input
              id="email"
              type="email"
              autoComplete="email"
              required
              aria-invalid={fieldErrors.email ? true : undefined}
              aria-describedby={fieldErrors.email ? "email-error" : undefined}
              value={values.email}
              onChange={(event) => update("email", event.target.value)}
            />
            {fieldErrors.email && (
              <small className="error" id="email-error" role="alert">
                {fieldErrors.email}
              </small>
            )}
          </div>

          <div className="field">
            <label htmlFor="phone">Teléfono</label>
            <input
              id="phone"
              type="tel"
              inputMode="tel"
              autoComplete="tel"
              required
              aria-invalid={fieldErrors.phone ? true : undefined}
              aria-describedby={fieldErrors.phone ? "phone-error" : undefined}
              value={values.phone}
              onChange={(event) => update("phone", event.target.value)}
            />
            {fieldErrors.phone && (
              <small className="error" id="phone-error" role="alert">
                {fieldErrors.phone}
              </small>
            )}
          </div>

          <div className="field">
            <label htmlFor="password">Contraseña (mínimo 8 caracteres)</label>
            <input
              id="password"
              type="password"
              autoComplete="new-password"
              required
              minLength={8}
              aria-invalid={fieldErrors.password ? true : undefined}
              aria-describedby={fieldErrors.password ? "password-error" : undefined}
              value={values.password}
              onChange={(event) => update("password", event.target.value)}
            />
            {fieldErrors.password && (
              <small className="error" id="password-error" role="alert">
                {fieldErrors.password}
              </small>
            )}
          </div>

          {error !== null && (
            <p className="error" role="alert">
              {error}
            </p>
          )}

          <button type="submit" className="button button--primary" disabled={busy}>
            {busy ? "Registrando…" : "Registrarse"}
          </button>
        </form>

        <p className="auth-links">
          ¿Ya tiene una cuenta? <Link to="/login">Inicie sesión</Link>
        </p>
      </section>
      </main>
    </>
  );
}