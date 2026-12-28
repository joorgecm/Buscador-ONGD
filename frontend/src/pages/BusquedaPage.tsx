import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { MapaEntidades } from '../components'
import { buscarEntidades } from '../services/api'
import type { Ambito, Entidad, FiltrosBusqueda } from '../types'
import { ETIQUETAS_AMBITO, urlSegura } from '../utils/entidades'

const SIN_FILTROS: FiltrosBusqueda = {
  localidad: '',
  codigo_postal: '',
  provincia: '',
  ambito: '',
}

const ESTILO_CAMPO =
  'w-full px-3 py-2 text-sm rounded-lg border border-slate-300 bg-white ' +
  'focus:outline-2 focus:outline-indigo-600'

function TablaResultados({ entidades }: { entidades: Entidad[] }) {
  return (
    <div className="overflow-auto max-h-96 border border-slate-200 rounded-lg">
      <table className="w-full text-sm text-left">
        <thead className="sticky top-0 bg-slate-100 text-slate-600">
          <tr>
            <th className="px-3 py-2 font-medium">Nombre</th>
            <th className="px-3 py-2 font-medium">Tipo</th>
            <th className="px-3 py-2 font-medium">Dirección</th>
            <th className="px-3 py-2 font-medium">Localidad</th>
            <th className="px-3 py-2 font-medium">Contacto</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-200">
          {entidades.map((e) => {
            const web = urlSegura(e)
            return (
              <tr key={e.cod_entidad} className="align-top">
                <td className="px-3 py-2 font-medium text-slate-800">{e.nombre}</td>
                <td className="px-3 py-2">{ETIQUETAS_AMBITO[e.ambito] ?? e.ambito}</td>
                <td className="px-3 py-2">{e.direccion ?? '—'}</td>
                <td className="px-3 py-2">
                  {e.codigo_postal} {e.localidad}
                  <span className="block text-xs text-slate-500">{e.provincia}</span>
                </td>
                <td className="px-3 py-2 wrap-anywhere">
                  {e.contacto ?? (web ? null : '—')}
                  {web && (
                    <a
                      href={web}
                      target="_blank"
                      rel="noreferrer"
                      className="block text-indigo-700 underline"
                    >
                      Página web
                    </a>
                  )}
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

/**
 * Pantalla de búsqueda. Buscar cambia la tabla de resultados; el mapa muestra todas las
 * entidades del almacén salvo que se marque "Ajustar a la búsqueda".
 */
export default function BusquedaPage() {
  const [filtros, setFiltros] = useState<FiltrosBusqueda>(SIN_FILTROS)
  const [resultados, setResultados] = useState<Entidad[] | null>(null)
  const [buscando, setBuscando] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const controlador = useRef<AbortController | null>(null)

  // Al salir de la pantalla se corta la búsqueda pendiente.
  useEffect(() => () => controlador.current?.abort(), [])

  const cambiar = (campo: keyof FiltrosBusqueda, valor: string) =>
    setFiltros((f) => ({ ...f, [campo]: valor }))

  const buscar = async (evento: FormEvent) => {
    evento.preventDefault()
    const ctrl = new AbortController()
    controlador.current = ctrl
    setBuscando(true)
    setError(null)
    try {
      const entidades = await buscarEntidades(filtros, ctrl.signal)
      if (!ctrl.signal.aborted) setResultados(entidades)
    } catch (err) {
      if (!ctrl.signal.aborted) {
        setResultados(null)
        setError(err instanceof Error ? err.message : 'Error desconocido')
      }
    } finally {
      if (!ctrl.signal.aborted) setBuscando(false)
    }
  }

  /** Corta la búsqueda en curso y deja la pantalla como al principio. */
  const cancelar = () => {
    controlador.current?.abort()
    setBuscando(false)
    setFiltros(SIN_FILTROS)
    setResultados(null)
    setError(null)
  }

  return (
    <div className="space-y-6">
      <div className="grid gap-6 lg:grid-cols-3">
        <form
          onSubmit={buscar}
          className="bg-white rounded-xl border border-slate-200 shadow-xs p-6 space-y-4"
        >
          <h2 className="text-lg font-semibold text-slate-800">Buscar entidades</h2>

          <label className="block space-y-1 text-sm">
            <span className="font-medium">Localidad</span>
            <input
              type="text"
              maxLength={150}
              value={filtros.localidad}
              onChange={(e) => cambiar('localidad', e.target.value)}
              className={ESTILO_CAMPO}
            />
          </label>

          <label className="block space-y-1 text-sm">
            <span className="font-medium">Código postal</span>
            <input
              type="text"
              inputMode="numeric"
              pattern="[0-9]{5}"
              maxLength={5}
              title="Cinco cifras, por ejemplo 46001"
              value={filtros.codigo_postal}
              onChange={(e) => cambiar('codigo_postal', e.target.value)}
              className={ESTILO_CAMPO}
            />
          </label>

          <label className="block space-y-1 text-sm">
            <span className="font-medium">Provincia</span>
            <input
              type="text"
              maxLength={100}
              value={filtros.provincia}
              onChange={(e) => cambiar('provincia', e.target.value)}
              className={ESTILO_CAMPO}
            />
          </label>

          <label className="block space-y-1 text-sm">
            <span className="font-medium">Tipo</span>
            <select
              value={filtros.ambito}
              onChange={(e) => cambiar('ambito', e.target.value)}
              className={ESTILO_CAMPO}
            >
              <option value="">Todos</option>
              {(Object.keys(ETIQUETAS_AMBITO) as Ambito[]).map((ambito) => (
                <option key={ambito} value={ambito}>
                  {ETIQUETAS_AMBITO[ambito]}
                </option>
              ))}
            </select>
          </label>

          <div className="flex gap-3">
            <button
              type="button"
              onClick={cancelar}
              className="px-4 py-2 text-sm rounded-lg border border-slate-300 bg-white hover:bg-slate-50 cursor-pointer"
            >
              Limpiar
            </button>
            <button
              type="submit"
              disabled={buscando}
              className="px-4 py-2 text-sm rounded-lg bg-slate-900 text-white hover:bg-slate-700 disabled:opacity-50 cursor-pointer"
            >
              {buscando ? 'Buscando…' : 'Buscar'}
            </button>
          </div>
        </form>

        <div className="lg:col-span-2 bg-white rounded-xl border border-slate-200 shadow-xs p-6">
          <MapaEntidades resultados={resultados} />
        </div>
      </div>

      <section
        aria-live="polite"
        className="bg-white rounded-xl border border-slate-200 shadow-xs p-6 space-y-4"
      >
        <h2 className="text-lg font-semibold text-slate-800">
          Resultados de la búsqueda{resultados && ` (${resultados.length})`}
        </h2>
        {error && (
          <p className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-sm text-rose-700">
            {error}
          </p>
        )}
        {resultados && resultados.length > 0 && <TablaResultados entidades={resultados} />}
        {resultados?.length === 0 && (
          <p className="text-sm text-slate-500">Ninguna entidad coincide con la búsqueda.</p>
        )}
        {!resultados && !error && (
          <p className="text-sm text-slate-500">
            Rellena los filtros que quieras y pulsa Buscar. Sin filtros salen todas.
          </p>
        )}
      </section>
    </div>
  )
}
