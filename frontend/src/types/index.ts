export interface HealthResponse {
  status: string
  service: string
  version: string
}

export type Fuente = 'CV' | 'CAT' | 'CAN'

export interface SolicitudCarga {
  cv: boolean
  cat: boolean
  can: boolean
  /** Abrir Chrome visible para ver el scraper Selenium en directo. */
  ver_navegador?: boolean
}

export interface ErrorExtraccion {
  fuente: Fuente
  fila: number | null
  campo: string
  tipo: string
  motivo: string
}

export interface Reparacion {
  fuente: Fuente
  fila: number | null
  campo: string
  valor_antes: string | null
  valor_despues: string | null
  regla: string
}

export interface ResumenFuenteCarga {
  fuente: Fuente
  extraidas: number
  insertadas: number
  omitidas_duplicado_bd: number
  errores_total: number
  errores_por_tipo: Record<string, number>
  reparaciones_total: number
  errores: ErrorExtraccion[]
  reparaciones: Reparacion[]
}

export interface TotalesAlmacen {
  provincias: number
  localidades: number
  entidades: number
}

export interface RespuestaCarga {
  resumenes: ResumenFuenteCarga[]
  almacen_antes: TotalesAlmacen
  almacen_despues: TotalesAlmacen
}

export interface RespuestaBorrado {
  mensaje: string
  almacen: TotalesAlmacen
}

export interface RespuestaCancelacion {
  cancelada: boolean
  detenida: boolean
  mensaje: string
}

export type Ambito =
  | 'MAYORES'
  | 'DISCAPACIDAD'
  | 'SALUD_MENTAL'
  | 'INFANCIA_Y_JUVENTUD'
  | 'MUJER'
  | 'MIGRACION'
  | 'INCLUSION_SOCIAL'
  | 'EDUCACION_Y_FORMACION'
  | 'EMPLEO_E_INSERCION_LABORAL'
  | 'SALUD_Y_ATENCION_SOCIOSANITARIA'
  | 'VOLUNTARIADO_Y_PARTICIPACION_COMUNITARIA'
  | 'CULTURA_Y_DESARROLLO_COMUNITARIO'

/** Entidad tal como la devuelve la API de búsqueda. */
export interface Entidad {
  cod_entidad: number
  nombre: string
  ambito: Ambito
  direccion: string | null
  codigo_postal: string | null
  /** Coordenadas WGS84; nulas si no se pudieron obtener. */
  longitud: number | null
  latitud: number | null
  contacto: string | null
  url: string | null
  localidad: string
  codigo_provincia: string
  provincia: string
}

/** Filtros del formulario; los que quedan vacíos no se envían. */
export interface FiltrosBusqueda {
  localidad: string
  codigo_postal: string
  provincia: string
  ambito: Ambito | ''
}
