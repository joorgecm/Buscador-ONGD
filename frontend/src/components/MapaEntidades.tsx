import { useEffect, useMemo, useRef, useState } from 'react'
import { Feature, Map as MapaOL, Overlay, View } from 'ol'
import type { FeatureLike } from 'ol/Feature'
import { boundingExtent, getHeight, getWidth } from 'ol/extent'
import { Point } from 'ol/geom'
import TileLayer from 'ol/layer/Tile'
import VectorLayer from 'ol/layer/Vector'
import 'ol/ol.css'
import { fromLonLat } from 'ol/proj'
import Cluster from 'ol/source/Cluster'
import OSM from 'ol/source/OSM'
import VectorSource from 'ol/source/Vector'
import { Circle, Fill, Icon, Stroke, Style, Text } from 'ol/style'
import { listarEntidadesMapa } from '../services/api'
import type { Entidad } from '../types'
import { ETIQUETAS_AMBITO, urlSegura } from '../utils/entidades'

const CENTRO_INICIAL = fromLonLat([-5, 37])
const ZOOM_INICIAL = 5
const ZOOM_MAXIMO = 18
/** Píxeles por debajo de los cuales los pines se agrupan en un círculo con su número. */
const DISTANCIA_AGRUPACION = 36
const SIN_ENTIDADES: Entidad[] = []

const PIN_SVG =
  '<svg xmlns="http://www.w3.org/2000/svg" width="26" height="36" viewBox="0 0 26 36">' +
  '<path d="M13 1C6.4 1 1 6.4 1 13c0 9 12 22 12 22s12-13 12-22C25 6.4 19.6 1 13 1z" ' +
  'fill="#4f46e5" stroke="#fff" stroke-width="2"/><circle cx="13" cy="13" r="4.5" fill="#fff"/></svg>'

const ESTILO_PIN = new Style({
  image: new Icon({
    src: `data:image/svg+xml;utf8,${encodeURIComponent(PIN_SVG)}`,
    // La punta del pin, y no su centro, marca la posición.
    anchor: [0.5, 1],
  }),
})

// Un estilo por tamaño de grupo, para no crearlos de nuevo en cada fotograma.
const estilosGrupo = new Map<number, Style>()

function estiloDe(grupo: FeatureLike): Style {
  const total = (grupo.get('features') as Feature[]).length
  if (total === 1) return ESTILO_PIN
  let estilo = estilosGrupo.get(total)
  if (!estilo) {
    estilo = new Style({
      image: new Circle({
        radius: total < 10 ? 14 : 18,
        fill: new Fill({ color: '#312e81' }),
        stroke: new Stroke({ color: '#fff', width: 2 }),
      }),
      text: new Text({
        text: String(total),
        font: 'bold 12px sans-serif',
        fill: new Fill({ color: '#fff' }),
      }),
    })
    estilosGrupo.set(total, estilo)
  }
  return estilo
}

function crearMarcadores(entidades: Entidad[]): Feature<Point>[] {
  return entidades.flatMap((entidad) => {
    // Sin las dos coordenadas no se puede situar en el mapa.
    if (entidad.longitud === null || entidad.latitud === null) return []
    // La API da WGS84 (EPSG:4326); el mapa trabaja en Web Mercator (EPSG:3857).
    const punto = new Point(fromLonLat([entidad.longitud, entidad.latitud]))
    return [new Feature({ geometry: punto, entidad })]
  })
}

function DatosEntidad({ entidad }: { entidad: Entidad }) {
  const web = urlSegura(entidad)
  return (
    <div className="space-y-1 text-xs text-slate-700 wrap-anywhere">
      <h3 className="pr-6 text-sm font-semibold text-slate-900">{entidad.nombre}</h3>
      <p className="font-medium text-indigo-700">
        {ETIQUETAS_AMBITO[entidad.ambito] ?? entidad.ambito}
      </p>
      {entidad.direccion && <p>{entidad.direccion}</p>}
      <p>
        {entidad.codigo_postal} {entidad.localidad} ({entidad.provincia})
      </p>
      {entidad.contacto && <p>{entidad.contacto}</p>}
      {web && (
        <a href={web} target="_blank" rel="noreferrer" className="text-indigo-700 underline">
          Página web
        </a>
      )}
    </div>
  )
}

/** Mueve la vista para que quepan todos los marcadores; sin marcadores no hace nada. */
function encuadrar(vista: View, marcadores: VectorSource<Feature<Point>>, duration = 0) {
  if (marcadores.isEmpty()) return
  vista.cancelAnimations()
  vista.fit(marcadores.getExtent()!, { padding: [50, 40, 30, 40], maxZoom: 14, duration })
}

/**
 * Mapa (mashup) con todas las entidades del almacén. Es cliente de la API de búsqueda: pide
 * sus propios datos una vez, al abrirse. Si se marca "Ajustar a la búsqueda", muestra solo
 * los `resultados` del formulario (`null` si no hay ninguna búsqueda hecha).
 */
export default function MapaEntidades({ resultados }: { resultados: Entidad[] | null }) {
  const contenedor = useRef<HTMLDivElement>(null)
  const elementoPopup = useRef<HTMLDivElement>(null)
  const popup = useRef<Overlay | null>(null)
  const vistaMapa = useRef<View | null>(null)
  const fuente = useRef<VectorSource<Feature<Point>> | null>(null)

  // Todas las entidades del almacén; `null` mientras se piden.
  const [todas, setTodas] = useState<Entidad[] | null>(null)
  const [ajustar, setAjustar] = useState(false)
  const [visibles, setVisibles] = useState(0)
  const [error, setError] = useState<string | null>(null)
  // Entidades del pin pulsado: puede haber varias en las mismas coordenadas.
  const [seleccion, setSeleccion] = useState<Entidad[]>([])
  const [indice, setIndice] = useState(0)

  const filtrado = ajustar && resultados !== null
  const mostradas = filtrado ? resultados : todas
  const marcadoresMostrados = useMemo(
    () => crearMarcadores(mostradas ?? SIN_ENTIDADES),
    [mostradas],
  )
  const total = mostradas?.length ?? null
  const situadas = marcadoresMostrados.length

  useEffect(() => {
    const marcadores = new VectorSource<Feature<Point>>()
    const agrupados = new Cluster({ distance: DISTANCIA_AGRUPACION, source: marcadores })
    const vista = new View({
      center: CENTRO_INICIAL,
      zoom: ZOOM_INICIAL,
      maxZoom: ZOOM_MAXIMO,
    })
    const overlay = new Overlay({
      element: elementoPopup.current!,
      positioning: 'bottom-center',
      offset: [0, -38],
      // Desplaza el mapa si el popup no cabe entero.
      autoPan: { animation: { duration: 250 }, margin: 16 },
    })
    popup.current = overlay
    vistaMapa.current = vista
    fuente.current = marcadores

    const mapa = new MapaOL({
      target: contenedor.current!,
      layers: [
        new TileLayer({ source: new OSM() }),
        new VectorLayer({ source: agrupados, style: estiloDe }),
      ],
      overlays: [overlay],
      view: vista,
    })

    const contarVisibles = () => {
      const extension = vista.calculateExtent(mapa.getSize())
      setVisibles(marcadores.getFeaturesInExtent(extension).length)
    }
    // Se dispara al terminar cada desplazamiento o cambio de zoom.
    mapa.on('moveend', contarVisibles)

    mapa.on('pointermove', (evento) => {
      if (evento.dragging) return
      const sobrePin = mapa.hasFeatureAtPixel(evento.pixel, { hitTolerance: 3 })
      contenedor.current!.style.cursor = sobrePin ? 'pointer' : ''
    })

    mapa.on('click', (evento) => {
      const grupo = mapa.forEachFeatureAtPixel(evento.pixel, (f) => f, { hitTolerance: 3 })
      if (!grupo) {
        overlay.setPosition(undefined)
        return
      }
      const miembros = grupo.get('features') as Feature<Point>[]
      const extension = boundingExtent(
        miembros.map((m) => m.getGeometry()!.getCoordinates()),
      )
      const mismoSitio = getWidth(extension) < 1 && getHeight(extension) < 1
      if (!mismoSitio && (vista.getZoom() ?? 0) < ZOOM_MAXIMO) {
        // Grupo de entidades separadas: acercarse hasta que se distingan.
        overlay.setPosition(undefined)
        vista.fit(extension, { padding: [60, 60, 60, 60], duration: 400 })
        return
      }
      setSeleccion(miembros.map((m) => m.get('entidad') as Entidad))
      setIndice(0)
      overlay.setPosition((grupo.getGeometry() as Point).getCoordinates())
    })

    const ctrl = new AbortController()
    listarEntidadesMapa(ctrl.signal)
      .then((entidades) => {
        if (!ctrl.signal.aborted) setTodas(entidades)
      })
      .catch((err) => {
        if (ctrl.signal.aborted) return
        setError(err instanceof Error ? err.message : 'No se pudieron pedir las entidades')
      })

    return () => {
      ctrl.abort()
      popup.current = null
      vistaMapa.current = null
      fuente.current = null
      mapa.setTarget(undefined)
      mapa.dispose()
    }
  }, [])

  // Cambia los marcadores al llegar los datos, al buscar o al marcar la casilla.
  useEffect(() => {
    const marcadores = fuente.current
    const vista = vistaMapa.current
    if (!marcadores || !vista) return
    popup.current?.setPosition(undefined)
    marcadores.clear()
    marcadores.addFeatures(marcadoresMostrados)
    encuadrar(vista, marcadores)
    // Tras encuadrar caben todos; si el usuario mueve el mapa, los recuenta `moveend`.
    setVisibles(marcadoresMostrados.length)
  }, [marcadoresMostrados])

  const verTodo = () => {
    popup.current?.setPosition(undefined)
    if (vistaMapa.current && fuente.current) encuadrar(vistaMapa.current, fuente.current, 400)
  }

  // El tamaño del popup cambia con la entidad, así que se recoloca al pintarla.
  useEffect(() => {
    if (popup.current?.getPosition()) popup.current.panIntoView({ margin: 16 })
  }, [seleccion, indice])

  const entidad = seleccion[indice]
  const sinSituar = total === null ? 0 : total - situadas

  return (
    <div className="h-full flex flex-col gap-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-lg font-semibold text-slate-800">Mapa de entidades</h2>
        <p className="text-xs text-slate-500">
          {total === null
            ? !error && 'Cargando entidades…'
            : total === 0
              ? filtrado
                ? 'La búsqueda no tiene entidades que mostrar.'
                : 'El almacén está vacío: carga alguna fuente primero.'
              : `${visibles} de ${situadas} en la vista` +
                (sinSituar > 0 ? ` · ${sinSituar} sin coordenadas` : '')}
        </p>
      </div>
      <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
        <label className="flex items-center gap-2 cursor-pointer">
          <input
            type="checkbox"
            checked={ajustar}
            onChange={(e) => setAjustar(e.target.checked)}
          />
          Ajustar a la búsqueda
        </label>
        <button
          type="button"
          onClick={verTodo}
          disabled={situadas === 0}
          className="px-3 py-1 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 disabled:opacity-50 cursor-pointer"
        >
          Vista general
        </button>
      </div>
      {error && (
        <p className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-sm text-rose-700">
          {error}
        </p>
      )}

      <div
        ref={contenedor}
        role="region"
        aria-label="Mapa de entidades"
        className="relative flex-1 min-h-96 rounded-lg overflow-hidden border border-slate-200"
      />

      {/* OpenLayers mueve este elemento dentro del mapa; React solo pinta su contenido. */}
      <div className="hidden">
        <div
          ref={elementoPopup}
          className="relative w-64 p-3 rounded-lg bg-white border border-slate-300 shadow-lg"
        >
          <button
            type="button"
            aria-label="Cerrar"
            onClick={() => popup.current?.setPosition(undefined)}
            className="absolute top-1 right-1 w-7 h-7 text-slate-500 hover:text-slate-900 cursor-pointer"
          >
            ×
          </button>
          {entidad && <DatosEntidad entidad={entidad} />}
          {seleccion.length > 1 && (
            <div className="mt-2 pt-2 border-t border-slate-200 flex items-center justify-between text-xs">
              <button
                type="button"
                disabled={indice === 0}
                onClick={() => setIndice((i) => i - 1)}
                className="px-2 py-1 rounded border border-slate-300 disabled:opacity-40 cursor-pointer"
              >
                Anterior
              </button>
              <span>
                {indice + 1} de {seleccion.length}
              </span>
              <button
                type="button"
                disabled={indice === seleccion.length - 1}
                onClick={() => setIndice((i) => i + 1)}
                className="px-2 py-1 rounded border border-slate-300 disabled:opacity-40 cursor-pointer"
              >
                Siguiente
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
