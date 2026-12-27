import type {
  Entidad,
  FiltrosBusqueda,
  HealthResponse,
  RespuestaBorrado,
  RespuestaCancelacion,
  RespuestaCarga,
  SolicitudCarga,
} from '../types'

/**
 * Comprueba la conexión con el back-end FastAPI a través del endpoint /health.
 * En desarrollo, Vite redirige /health hacia http://127.0.0.1:8000/health.
 */
export async function checkBackendHealth(): Promise<HealthResponse> {
  const response = await fetch('/health', {
    headers: {
      Accept: 'application/json',
    },
  })

  if (!response.ok) {
    throw new Error(`Error HTTP: ${response.status}`)
  }

  return response.json() as Promise<HealthResponse>
}

async function leerError(response: Response): Promise<string> {
  try {
    const cuerpo = await response.json()
    const detalle = cuerpo?.detail
    if (typeof detalle === 'string') return detalle
    if (Array.isArray(detalle) && detalle[0]?.msg) return String(detalle[0].msg)
  } catch {
    // la respuesta no era JSON
  }
  return `Error HTTP: ${response.status}`
}

/** Lanza la carga de las fuentes marcadas (POST /carga). */
export async function cargarFuentes(
  solicitud: SolicitudCarga,
  signal?: AbortSignal,
): Promise<RespuestaCarga> {
  const response = await fetch('/carga', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    body: JSON.stringify(solicitud),
    signal,
  })
  if (!response.ok) throw new Error(await leerError(response))
  return response.json() as Promise<RespuestaCarga>
}

/** Vacía el almacén de datos (DELETE /almacen). */
export async function borrarAlmacen(): Promise<RespuestaBorrado> {
  const response = await fetch('/almacen', {
    method: 'DELETE',
    headers: { Accept: 'application/json' },
  })
  if (!response.ok) throw new Error(await leerError(response))
  return response.json() as Promise<RespuestaBorrado>
}

/**
 * Para la carga en curso en el servidor (POST /carga/cancelar).
 * Responde cuando el servidor ha soltado la carga, así que después se puede relanzar.
 */
export async function cancelarCarga(): Promise<RespuestaCancelacion> {
  const response = await fetch('/carga/cancelar', {
    method: 'POST',
    headers: { Accept: 'application/json' },
  })
  if (!response.ok) throw new Error(await leerError(response))
  return response.json() as Promise<RespuestaCancelacion>
}

/** Busca entidades con los filtros del formulario (GET /entidades). */
export async function buscarEntidades(
  filtros: FiltrosBusqueda,
  signal?: AbortSignal,
): Promise<Entidad[]> {
  const parametros = new URLSearchParams()
  for (const [clave, valor] of Object.entries(filtros)) {
    if (valor.trim()) parametros.set(clave, valor.trim())
  }
  const response = await fetch(`/entidades?${parametros}`, {
    headers: { Accept: 'application/json' },
    signal,
  })
  if (!response.ok) throw new Error(await leerError(response))
  return response.json() as Promise<Entidad[]>
}

/** Pide todas las entidades para dibujarlas en el mapa (GET /entidades/mapa). */
export async function listarEntidadesMapa(signal?: AbortSignal): Promise<Entidad[]> {
  const response = await fetch('/entidades/mapa', {
    headers: { Accept: 'application/json' },
    signal,
  })
  if (!response.ok) throw new Error(await leerError(response))
  return response.json() as Promise<Entidad[]>
}
