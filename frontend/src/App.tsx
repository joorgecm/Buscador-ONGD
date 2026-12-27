import { useEffect, useState } from 'react'
import { checkBackendHealth } from './services/api'
import { BusquedaPage, CargaPage } from './pages'
import type { HealthResponse } from './types'

type Pantalla = 'carga' | 'busqueda'

const PANTALLAS: { clave: Pantalla; etiqueta: string }[] = [
  { clave: 'carga', etiqueta: 'Carga' },
  { clave: 'busqueda', etiqueta: 'Búsqueda' },
]

function App() {
  const [pantalla, setPantalla] = useState<Pantalla>('carga')
  const [health, setHealth] = useState<HealthResponse | null>(null)
  const [loading, setLoading] = useState<boolean>(true)
  const [error, setError] = useState<string | null>(null)

  const handleRetry = async () => {
    setLoading(true)
    setError(null)
    try {
      const data = await checkBackendHealth()
      setHealth(data)
    } catch (err) {
      setHealth(null)
      setError(
        err instanceof Error
          ? err.message
          : 'No se pudo conectar con el servidor FastAPI'
      )
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    let active = true
    checkBackendHealth()
      .then((data) => {
        if (active) {
          setHealth(data)
          setError(null)
          setLoading(false)
        }
      })
      .catch((err) => {
        if (active) {
          setHealth(null)
          setError(
            err instanceof Error
              ? err.message
              : 'No se pudo conectar con el servidor FastAPI'
          )
          setLoading(false)
        }
      })
    return () => {
      active = false
    }
  }, [])

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 flex flex-col">
      <header className="bg-white border-b border-slate-200 px-6 py-4">
        <div className="max-w-6xl mx-auto flex flex-wrap gap-4 items-center justify-between">
          <div>
            <h1 className="text-xl font-bold text-slate-900">
              Buscador de ONGD (IEI)
            </h1>
            <p className="text-sm text-slate-500">
              Comunitat Valenciana · Catalunya · Canarias
            </p>
          </div>

          <nav className="flex gap-1" aria-label="Pantallas">
            {PANTALLAS.map(({ clave, etiqueta }) => (
              <button
                key={clave}
                type="button"
                onClick={() => setPantalla(clave)}
                aria-current={pantalla === clave ? 'page' : undefined}
                className={`px-4 py-2 text-sm font-medium rounded-lg cursor-pointer ${
                  pantalla === clave
                    ? 'bg-slate-900 text-white'
                    : 'text-slate-600 hover:bg-slate-100'
                }`}
              >
                {etiqueta}
              </button>
            ))}
          </nav>

          <div className="flex items-center gap-3">
            <span
              title={error ?? undefined}
              className={`inline-flex items-center gap-2 px-3 py-1 rounded-full text-xs font-medium border ${
                loading
                  ? 'bg-amber-50 text-amber-700 border-amber-200'
                  : health?.status === 'ok'
                    ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                    : 'bg-rose-50 text-rose-700 border-rose-200'
              }`}
            >
              <span
                className={`h-2 w-2 rounded-full ${
                  loading
                    ? 'bg-amber-500 animate-pulse'
                    : health?.status === 'ok'
                      ? 'bg-emerald-500'
                      : 'bg-rose-500'
                }`}
              />
              {loading
                ? 'Comprobando API...'
                : health?.status === 'ok'
                  ? 'API Conectada'
                  : 'API Desconectada'}
            </span>

            <button
              type="button"
              onClick={handleRetry}
              disabled={loading}
              className="px-3 py-1.5 text-xs font-medium rounded-lg border border-slate-300 bg-white text-slate-700 hover:bg-slate-50 disabled:opacity-50 transition-colors cursor-pointer"
            >
              Reintentar
            </button>
          </div>
        </div>
      </header>

      <main className="flex-1 max-w-6xl w-full mx-auto p-6">
        {/* Solo se oculta: si se desmontara, se perdería el estado de una carga en curso. */}
        <div hidden={pantalla !== 'carga'}>
          <CargaPage onIrABusqueda={() => setPantalla('busqueda')} />
        </div>
        {/* Se monta cada vez que se abre, así el mapa pide los datos recién cargados. */}
        {pantalla === 'busqueda' && <BusquedaPage />}
      </main>
    </div>
  )
}

export default App
