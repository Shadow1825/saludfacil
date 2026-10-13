import { fireEvent, render, screen } from "@testing-library/react";
import { BrowserRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "../auth/AuthContext";
import { AdminProfessionalsPage } from "./AdminProfessionals";
import { AdminSchedulesPage } from "./AdminSchedules";
import { AdminSpecialtiesPage } from "./AdminSpecialties";
import { RegisterPage } from "./AuthPages";

type JsonHandler = () => Promise<unknown>;

function apiResponse(body: unknown, status = 200): { ok: boolean; status: number; json: JsonHandler } {
  return { ok: status < 400, status, json: () => Promise.resolve(body) };
}

function renderRegister(): void {
  render(
    <AuthProvider>
      <BrowserRouter>
        <RegisterPage />
      </BrowserRouter>
    </AuthProvider>,
  );
}

const PROFESSIONAL = {
  id: 10,
  user_id: 3,
  specialty_id: 1,
  specialty_name: "Medicina General",
  first_name: "María",
  last_name: "López",
  email: "maria@prof.com",
  is_active: true,
};

describe("Registro de paciente — HU-01 / CA-01.2 (alertas en campos faltantes)", () => {
  const fetchMock = vi.fn();

  beforeEach(() => {
    fetchMock.mockReset();
    vi.stubGlobal("fetch", fetchMock);
  });

  it("señala cada campo obligatorio vacío al intentar registrar (CA-01.2)", async () => {
    renderRegister();

    fireEvent.click(screen.getByRole("button", { name: "Registrarse" }));

    expect(await screen.findByText("El nombre es obligatorio.")).toBeInTheDocument();
    expect(screen.getByText("El apellido es obligatorio.")).toBeInTheDocument();
    expect(screen.getByText("El DNI es obligatorio.")).toBeInTheDocument();
    expect(screen.getByText("El correo electrónico es obligatorio.")).toBeInTheDocument();
    expect(screen.getByText("El teléfono es obligatorio.")).toBeInTheDocument();
    expect(screen.getByText("La contraseña es obligatoria.")).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("marca con aria-invalid el campo señalado (CA-01.2)", async () => {
    renderRegister();

    fireEvent.click(screen.getByRole("button", { name: "Registrarse" }));

    const dni = await screen.findByLabelText("DNI (8 dígitos)");
    expect(dni).toHaveAttribute("aria-invalid", "true");
    expect(dni).toHaveAttribute("aria-describedby", "dni-error");
  });
});

describe("Gestión admin de especialidades — HU-22 / CA-22.2 (señala el campo vacío)", () => {
  const fetchMock = vi.fn();

  beforeEach(() => {
    fetchMock.mockReset();
    vi.stubGlobal("fetch", fetchMock);
  });

  it("señala el nombre vacío y no registra (CA-22.2)", async () => {
    fetchMock.mockResolvedValue(apiResponse([]));

    render(<AdminSpecialtiesPage />);

    fireEvent.click(await screen.findByRole("button", { name: "Registrar especialidad" }));

    expect(await screen.findByText("El nombre de la especialidad es obligatorio.")).toBeInTheDocument();
  });
});

describe("Gestión admin de profesionales — HU-20 / CA-20.2 (señala el campo vacío)", () => {
  const fetchMock = vi.fn();

  beforeEach(() => {
    fetchMock.mockReset();
    vi.stubGlobal("fetch", fetchMock);
  });

  it("señala los campos obligatorios vacíos (CA-20.2)", async () => {
    fetchMock.mockResolvedValue(apiResponse([]));

    render(<AdminProfessionalsPage />);

    fireEvent.click(await screen.findByRole("button", { name: "Registrar profesional" }));

    expect(await screen.findByText("El nombre es obligatorio.")).toBeInTheDocument();
    expect(screen.getByText("El DNI es obligatorio.")).toBeInTheDocument();
    expect(screen.getByText("La contraseña es obligatoria.")).toBeInTheDocument();
    expect(screen.getByText("Seleccione una especialidad.")).toBeInTheDocument();
  });
});

describe("Gestión admin de horarios — HU-24 / CA-24.2 (señala el dato vacío)", () => {
  const fetchMock = vi.fn();

  beforeEach(() => {
    fetchMock.mockReset();
    vi.stubGlobal("fetch", fetchMock);
  });

  it("señala el día y las horas vacías (CA-24.2)", async () => {
    fetchMock
      .mockResolvedValueOnce(apiResponse([PROFESSIONAL]))
      .mockResolvedValueOnce(apiResponse([]));

    render(<AdminSchedulesPage />);

    fireEvent.click(await screen.findByRole("button", { name: "Agregar horario" }));

    expect(await screen.findByText("Seleccione un día.")).toBeInTheDocument();
    expect(screen.getByText("Indique la hora de inicio.")).toBeInTheDocument();
    expect(screen.getByText("Indique la hora de fin.")).toBeInTheDocument();
  });
});
