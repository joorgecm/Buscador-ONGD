import { useRef, useState } from 'react'
import { borrarAlmacen, cargarFuentes } from '../services/api'
import type {
  RespuestaBorrado,
  RespuestaCarga,
  ResumenFuenteCarga,
  SolicitudCarga,
  TotalesAlmacen,
} from '../types'

type Clave = keyof SolicitudCarga

const FUENTES: { clave: Clave; etiqueta: string }[] = [
  { clave: 'cat', etiqueta: 'Catalunya' },
  { clave: 'cv', etiqueta: 'Comunitat Valenciana' },
  { clave: 'can', etiqueta: 'Canarias' },
]

const SIN_SELECCION: SolicitudCarga = { cv: false, cat: false, can: false }

function Totales({ titulo, t }: { titulo: string; t: TotalesAlmacen }) {
  return (
    <p className="text-sm text-slate-600">
      <span className="font-medium">{titulo}:</span> {t.provincias} provincias ·{' '}
      {t.localidades} localidades · {t.entidades} entidades
    </p>
  )
}

function InformeFuente({ r }: { r: ResumenFuenteCarga }) {
  return (
    <section className="border border-slate-200 rounded-lg p-4 space-y-2">
      <h3 className="font-semibold text-slate-800">{r.fuente}</h3>
      <dl className="grid grid-cols-2 sm:grid-cols-5 gap-2 text-sm">
        <div>
          <dt className="text-slate-500">Extraídas</dt>
          <dd className="font-medium">{r.extraidas}</dd>
        </div>
        <div>
          <dt className="text-slate-500">Insertadas</dt>
          <dd className="font-medium text-emerald-700">{r.insertadas}</dd>
        </div>
        <div>
          <dt className="text-slate-500">Duplicadas</dt>
          <dd className="font-medium">{r.omitidas_duplicado_bd}</dd>
        </div>
        <div>
          <dt className="text-slate-500">Errores</dt>
          <dd className="font-medium text-rose-700">{r.errores_total}</dd>
        </div>
        <div>
          <dt className="text-slate-500">Reparaciones</dt>
          <dd className="font-medium text-amber-700">{r.reparaciones_total}</dd>
        </div>
      </dl>

      {r.errores.length > 0 && (
        <details>
          <summary className="cursor-pointer text-sm text-rose-700">
            Ver errores ({r.errores.length})
          </summary>
          <ul className="mt-2 space-y-1 text-xs text-slate-700 max-h-60 overflow-auto">
            {r.errores.map((e, i) => (
              <li key={i}>
                [{e.fila !== null ? `fila ${e.fila}` : 'archivo'}] <b>{e.campo}</b>{' '}
                ({e.tipo}): {e.motivo}
              </li>
            ))}
          </ul>
        </details>
      )}

      {r.reparaciones.length > 0 && (
        <details>
          <summary className="cursor-pointer text-sm text-amber-700">
            Ver reparaciones ({r.reparaciones.length})
          </summary>
          <ul className="mt-2 space-y-1 text-xs text-slate-700 max-h-60 overflow-auto">
            {r.reparaciones.map((p, i) => (
              <li key={i}>
                [{p.fila !== null ? `fila ${p.fila}` : 'archivo'}] <b>{p.campo}</b>:{' '}
                «{p.valor_antes ?? '—'}» → «{p.valor_despues ?? '—'}» ({p.regla})
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  )
}

export default function CargaPage() {
  const [seleccion, setSeleccion] = useState<SolicitudCarga>(SIN_SELECCION)
  const [cargando, setCargando] = useState(false)
  const [borrando, setBorrando] = useState(false)
  const [resultado, setResultado] = useState<RespuestaCarga | null>(null)
  const [borrado, setBorrado] = useState<RespuestaBorrado | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [aviso, setAviso] = useState<string | null>(null)
  const controlador = useRef<AbortController | null>(null)

  const todas = seleccion.cv && seleccion.cat && seleccion.can
  const ninguna = !seleccion.cv && !seleccion.cat && !seleccion.can
  const ocupado = cargando || borrando

  const alternar = (clave: Clave) =>
    setSeleccion((s) => ({ ...s, [clave]: !s[clave] }))

  const alternarTodas = () =>
    setSeleccion(todas ? SIN_SELECCION : { cv: true, cat: true, can: true })

  const cargar = async () => {
    const ctrl = new AbortController()
    controlador.current = ctrl
    setCargando(true)
    setError(null)
    setAviso(null)
    setBorrado(null)
    setResultado(null)
    try {
      setResultado(await cargarFuentes(seleccion, ctrl.signal))
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') {
        setAviso(
          'Carga cancelada en el navegador. El servidor puede haber terminado de cargar; ' +
            'comprueba el estado del almacén volviendo a cargar.',
        )
      } else {
        setError(err instanceof Error ? err.message : 'Error desconocido')
      }
    } finally {
      controlador.current = null
      setCargando(false)
    }
  }

  const cancelar = () => {
    if (cargando) controlador.current?.abort()
    else setSeleccion(SIN_SELECCION)
  }

  const borrar = async () => {
    const confirmado = window.confirm(
      'Se eliminarán todas las provincias, localidades y entidades del almacén. ' +
        'Esta acción no se puede deshacer. ¿Continuar?',
    )
    if (!confirmado) return
    setBorrando(true)
    setError(null)
    setAviso(null)
    setResultado(null)
    try {
      setBorrado(await borrarAlmacen())
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Error desconocido')
    } finally {
      setBorrando(false)
    }
  }

  return (
    <div className="space-y-6">
      <div className="bg-white rounded-xl border border-slate-200 shadow-xs p-6 space-y-4">
        <h2 className="text-lg font-semibold text-slate-800">
          Carga del almacén de datos
        </h2>

        <fieldset disabled={ocupado} className="space-y-2">
          <legend className="sr-only">Fuentes a cargar</legend>
          <label className="flex items-center gap-2 text-sm font-medium">
            <input type="checkbox" checked={todas} onChange={alternarTodas} />
            Seleccionar todas
          </label>
          <div className="pl-6 space-y-2">
            {FUENTES.map(({ clave, etiqueta }) => (
              <label key={clave} className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={seleccion[clave]}
                  onChange={() => alternar(clave)}
                />
                {etiqueta}
              </label>
            ))}
          </div>
        </fieldset>

        <div className="flex flex-wrap gap-3">
          <button
            type="button"
            onClick={cancelar}
            disabled={borrando || (!cargando && ninguna)}
            className="px-4 py-2 text-sm rounded-lg border border-slate-300 bg-white hover:bg-slate-50 disabled:opacity-50 cursor-pointer"
          >
            Cancelar
          </button>
          <button
            type="button"
            onClick={cargar}
            disabled={ocupado || ninguna}
            className="px-4 py-2 text-sm rounded-lg bg-slate-900 text-white hover:bg-slate-700 disabled:opacity-50 cursor-pointer"
          >
            {cargando ? 'Cargando…' : 'Cargar'}
          </button>
          <button
            type="button"
            onClick={borrar}
            disabled={ocupado}
            className="ml-auto px-4 py-2 text-sm rounded-lg border border-rose-300 text-rose-700 bg-white hover:bg-rose-50 disabled:opacity-50 cursor-pointer"
          >
            {borrando ? 'Borrando…' : 'Borrar almacén de datos'}
          </button>
        </div>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 shadow-xs p-6 space-y-4">
        <h2 className="text-lg font-semibold text-slate-800">Resultados de la carga</h2>

        {cargando && (
          <p className="text-sm text-slate-500">
            Cargando… la geocodificación puede tardar varios minutos.
          </p>
        )}
        {error && (
          <p className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-sm text-rose-700">
            {error}
          </p>
        )}
        {aviso && (
          <p className="p-3 rounded-lg bg-amber-50 border border-amber-200 text-sm text-amber-800">
            {aviso}
          </p>
        )}
        {borrado && (
          <div className="p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-sm text-emerald-800">
            <p>
              {borrado.mensaje}
              {borrado.cache_eliminada && ' Caché de geocodificación eliminada.'}
            </p>
            <Totales titulo="Almacén" t={borrado.almacen} />
          </div>
        )}
        {resultado && (
          <div className="space-y-3">
            <Totales titulo="Antes" t={resultado.almacen_antes} />
            <Totales titulo="Después" t={resultado.almacen_despues} />
            {resultado.resumenes.map((r) => (
              <InformeFuente key={r.fuente} r={r} />
            ))}
          </div>
        )}
        {!cargando && !error && !aviso && !borrado && !resultado && (
          <p className="text-sm text-slate-500">Aún no se ha lanzado ninguna carga.</p>
        )}
      </div>
    </div>
  )
}
