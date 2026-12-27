import type { Ambito, Entidad } from '../types'

/** Texto que ve el usuario para cada ámbito del almacén. */
export const ETIQUETAS_AMBITO: Record<Ambito, string> = {
  MAYORES: 'Mayores',
  DISCAPACIDAD: 'Discapacidad',
  SALUD_MENTAL: 'Salud mental',
  INFANCIA_Y_JUVENTUD: 'Infancia y juventud',
  MUJER: 'Mujer',
  MIGRACION: 'Migración',
  INCLUSION_SOCIAL: 'Inclusión social',
  EDUCACION_Y_FORMACION: 'Educación y formación',
  EMPLEO_E_INSERCION_LABORAL: 'Empleo e inserción laboral',
  SALUD_Y_ATENCION_SOCIOSANITARIA: 'Salud y atención sociosanitaria',
  VOLUNTARIADO_Y_PARTICIPACION_COMUNITARIA: 'Voluntariado y participación',
  CULTURA_Y_DESARROLLO_COMUNITARIO: 'Cultura y desarrollo comunitario',
}

/** Devuelve la web solo si es http(s), para no enlazar esquemas como `javascript:`. */
export function urlSegura(entidad: Entidad): string | null {
  return entidad.url && /^https?:\/\//i.test(entidad.url) ? entidad.url : null
}
