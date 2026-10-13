import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AdminCitasPage } from "./AdminCitas";
import { DisponibilidadPage } from "./Disponibilidad";
import { ProfesionalCitasPage } from "./ProfesionalCitas";
import { ReservarCitaPage } from "./ReservarCita";

type JsonHandler = () => Promise<unknown>;

function apiResponse(body: unknown, status = 200): { ok: boolean; status: number; json: JsonHandler } {
  return { ok: status < 400, status, json: () => Promise.resolve(body) };
}

const CITA_RESERVADA = {
  id: 41,
  paciente_id: 9,
  professional_id: 10,
  specialty_id: 1,
  fecha: "2026-10-06",
  hora_inicio: "09:00",
  hora_fin: "09:30",
  estado: "reservada",
  is_active: true,
  paciente: "Luis Quispe",
  paciente_phone: "988777666",
  profesional: "María López",
  profesional_email: "maria@prof.com",
  specialty_name: "Medicina General",
  dia: "Martes",
};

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

const SPECIALTIES = [{ id: 1, nombre: "Medicina General", is_active: true }];

describe("ProfesionalCitasPage — HU-13 / CA-13.1 (actualiza el estado de su cita)", () => {
  const fetchMock = vi.fn();

  beforeEach(() => {
    fetchMock.mockReset();
    vi.stubGlobal("fetch", fetchMock);
  });

  it("marca la cita asignada como «Atendida» (CA-13.1)", async () => {
    fetchMock
      .mockResolvedValueOnce(apiResponse([CITA_RESERVADA]))
      .mockResolvedValueOnce(apiResponse({ message: "Estado de la cita actualizado.", id: 41, estado: "atendida" }))
      .mockResolvedValueOnce(apiResponse([{ ...CITA_RESERVADA, estado: "atendida" }]));

    render(<ProfesionalCitasPage />);

    const boton = await screen.findByRole("button", { name: "Atendida" });
    fireEvent.click(boton);

    await waitFor(() => {
      const patchCall = fetchMock.mock.calls.find(
        (call) => (call[1] as { method?: string } | undefined)?.method === "PATCH",
      );
      expect(patchCall).toBeDefined();
      expect(String(patchCall![0])).toContain("/api/appointments/41");
      expect(String((patchCall![1] as { body?: string }).body)).toContain("atendida");
    });
  });

  it("muestra la información del paciente en el detalle de su cita (HU-25 / CA-25.1)", async () => {
    fetchMock
      .mockResolvedValueOnce(apiResponse([CITA_RESERVADA]))
      .mockResolvedValueOnce(apiResponse(CITA_RESERVADA));

    render(<ProfesionalCitasPage />);

    const boton = await screen.findByRole("button", { name: "Ver detalle" });
    fireEvent.click(boton);

    const detalleCard = await screen.findByRole("status");
    expect(within(detalleCard).getByText(/Luis Quispe/)).toBeInTheDocument();
    expect(within(detalleCard).getByText(/988777666/)).toBeInTheDocument();
  });
});

describe("AdminCitasPage — HU-36 / CA-36.1 (detalle de una cita)", () => {
  const fetchMock = vi.fn();

  beforeEach(() => {
    fetchMock.mockReset();
    vi.stubGlobal("fetch", fetchMock);
  });

  it("muestra el detalle de la cita seleccionada (CA-36.1)", async () => {
    fetchMock
      .mockResolvedValueOnce(apiResponse([CITA_RESERVADA]))
      .mockResolvedValueOnce(apiResponse(CITA_RESERVADA));

    render(<AdminCitasPage />);

    const boton = await screen.findByRole("button", { name: "Ver detalle" });
    fireEvent.click(boton);

    const detalleCard = await screen.findByRole("status");
    expect(within(detalleCard).getByText(/Luis Quispe/)).toBeInTheDocument();
    expect(within(detalleCard).getByText(/María López/)).toBeInTheDocument();
    expect(within(detalleCard).getByText(/Medicina General/)).toBeInTheDocument();
  });
});

describe("DisponibilidadPage — HU-17 / CA-17.1 (ficha del profesional)", () => {
  const fetchMock = vi.fn();

  beforeEach(() => {
    fetchMock.mockReset();
    vi.stubGlobal("fetch", fetchMock);
  });

  it("muestra la ficha del profesional seleccionado (CA-17.1/CA-17.3)", async () => {
    fetchMock
      .mockResolvedValueOnce(apiResponse(SPECIALTIES))
      .mockResolvedValueOnce(apiResponse([PROFESSIONAL]))
      .mockResolvedValueOnce(apiResponse([]))
      .mockResolvedValueOnce(apiResponse(PROFESSIONAL));

    render(<DisponibilidadPage />);

    const especialidad = await screen.findByLabelText("Especialidad");
    fireEvent.change(especialidad, { target: { value: "1" } });

    const profesional = await screen.findByLabelText("Profesional");
    fireEvent.change(profesional, { target: { value: "10" } });

    expect(await screen.findByText("Ficha del profesional")).toBeInTheDocument();
    expect(screen.getByText(/maria@prof.com/)).toBeInTheDocument();
  });

  it("informa cuando no hay profesionales para la especialidad (HU-16 / CA-16.2)", async () => {
    fetchMock
      .mockResolvedValueOnce(apiResponse(SPECIALTIES))
      .mockResolvedValueOnce(apiResponse([]));

    render(<DisponibilidadPage />);

    const especialidad = await screen.findByLabelText("Especialidad");
    fireEvent.change(especialidad, { target: { value: "1" } });

    expect(
      await screen.findByText("No hay profesionales disponibles para la especialidad seleccionada."),
    ).toBeInTheDocument();
  });

  it("informa cuando no existen especialidades registradas (HU-18 / CA-18.2)", async () => {
    fetchMock.mockResolvedValueOnce(apiResponse([]));

    render(<DisponibilidadPage />);

    expect(await screen.findByText("No hay especialidades registradas.")).toBeInTheDocument();
  });
});

describe("ReservarCitaPage — HU-26 / CA-26.3 (fecha no seleccionada)", () => {
  const fetchMock = vi.fn();

  beforeEach(() => {
    fetchMock.mockReset();
    vi.stubGlobal("fetch", fetchMock);
  });

  it("pide seleccionar una fecha antes de consultar la disponibilidad (CA-26.3)", async () => {
    fetchMock
      .mockResolvedValueOnce(apiResponse(SPECIALTIES))
      .mockResolvedValueOnce(apiResponse([PROFESSIONAL]));

    render(<ReservarCitaPage />);

    const especialidad = await screen.findByLabelText("Especialidad");
    fireEvent.change(especialidad, { target: { value: "1" } });

    const profesional = await screen.findByLabelText("Profesional");
    fireEvent.change(profesional, { target: { value: "10" } });

    expect(
      await screen.findByText("Seleccione una fecha para consultar los horarios disponibles."),
    ).toBeInTheDocument();
  });

  it("informa cuando no existen especialidades registradas (HU-18 / CA-18.2)", async () => {
    fetchMock.mockResolvedValueOnce(apiResponse([]));

    render(<ReservarCitaPage />);

    expect(await screen.findByText("No hay especialidades registradas.")).toBeInTheDocument();
  });
});
