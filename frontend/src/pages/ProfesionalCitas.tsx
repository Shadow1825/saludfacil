import { useCallback, useEffect, useState } from "react";

import { ApiError } from "../api/client";
import {
  ESTADO_LABEL,
  getAppointment,
  listAppointments,
  updateAppointmentEstado,
} from "../api/appointments";
import type { Cita } from "../api/appointments";

export function ProfesionalCitasPage(): JSX.Element {
  const [citas, setCitas] = useState<Cita[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [detalle, setDetalle] = useState<Cita | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setCitas(await listAppointments());
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "No se pudieron cargar sus citas.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function cambiarEstado(cita: Cita, estado: "atendida" | "no_asistio"): Promise<void> {
    setError(null);
    setNotice(null);
    try {
      const result = await updateAppointmentEstado(cita.id, estado);
      setNotice(result.message);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "No se pudo actualizar el estado de la cita.");
    }
  }

  async function verDetalle(cita: Cita): Promise<void> {
    setError(null);
    try {
      setDetalle(await getAppointment(cita.id));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "No se pudo cargar el detalle de la cita.");
    }
  }

  const proximas = citas.filter((c) => c.estado === "reservada");
  const historial = citas.filter((c) => c.estado !== "reservada");

  return (
    <>
      <section aria-labelledby="titulo-profesional-citas">
        <h2 id="titulo-profesional-citas">Mis citas</h2>
        <p>
          Citas asignadas a su atención. Registre si el paciente fue atendido o no
          asistió, y consulte el triaje de cada una en «Triaje de citas».
        </p>
        {error && <p className="error" role="alert">{error}</p>}
        {notice && <p className="notice" role="status">{notice}</p>}

        {loading ? (
          <p>Cargando citas…</p>
        ) : (
          <>
            <h3>Citas próximas</h3>
            {proximas.length === 0 ? (
              <p>No tiene citas próximas asignadas.</p>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th scope="col">Fecha</th>
                      <th scope="col">Paciente</th>
                      <th scope="col">Especialidad</th>
                      <th scope="col">Hora</th>
                      <th scope="col">Estado</th>
                      <th scope="col">
                        <span className="visually-hidden">Acciones</span>
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {proximas.map((c) => (
                      <tr key={c.id}>
                        <td>{c.fecha}</td>
                        <td>{c.paciente}</td>
                        <td>{c.specialty_name}</td>
                        <td>
                          {c.hora_inicio} - {c.hora_fin}
                        </td>
                        <td>{ESTADO_LABEL[c.estado]}</td>
                        <td>
                          <button
                            type="button"
                            className="button button--small"
                            onClick={() => void cambiarEstado(c, "atendida")}
                          >
                            Atendida
                          </button>{" "}
                          <button
                            type="button"
                            className="button button--small"
                            onClick={() => void cambiarEstado(c, "no_asistio")}
                          >
                            No asistió
                          </button>{" "}
                          <button
                            type="button"
                            className="button button--small"
                            onClick={() => void verDetalle(c)}
                          >
                            Ver detalle
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {detalle && (
              <div className="card" role="status" aria-labelledby="titulo-detalle-cita">
                <h3 id="titulo-detalle-cita">Detalle de la cita</h3>
                <p>
                  <strong>Paciente:</strong> {detalle.paciente}
                  {detalle.paciente_phone ? ` · Teléfono: ${detalle.paciente_phone}` : ""}
                </p>
                <p>
                  <strong>Especialidad:</strong> {detalle.specialty_name}
                </p>
                <p>
                  <strong>Fecha:</strong> {detalle.dia} {detalle.fecha} {detalle.hora_inicio} - {detalle.hora_fin}
                </p>
                <p>
                  <strong>Estado:</strong> {ESTADO_LABEL[detalle.estado]}
                </p>
                <button type="button" className="button button--small" onClick={() => setDetalle(null)}>
                  Cerrar detalle
                </button>
              </div>
            )}

            <h3>Historial</h3>
            {historial.length === 0 ? (
              <p>Aún no tiene citas en su historial.</p>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th scope="col">Fecha</th>
                      <th scope="col">Paciente</th>
                      <th scope="col">Especialidad</th>
                      <th scope="col">Hora</th>
                      <th scope="col">Estado</th>
                    </tr>
                  </thead>
                  <tbody>
                    {historial.map((c) => (
                      <tr key={c.id}>
                        <td>{c.fecha}</td>
                        <td>{c.paciente}</td>
                        <td>{c.specialty_name}</td>
                        <td>
                          {c.hora_inicio} - {c.hora_fin}
                        </td>
                        <td>{ESTADO_LABEL[c.estado]}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </>
        )}
      </section>
    </>
  );
}
