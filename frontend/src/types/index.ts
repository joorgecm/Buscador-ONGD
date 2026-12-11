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
