/**
 * Pure formatting and grouping helpers for recipe views (RC7).
 */

import type { TranslateParams } from '@/lib/i18n'
import type { RecipeSection } from '@/types/recipe'

type Translate = (key: string, params?: TranslateParams) => string

/** Formats a step's optional min/max timer in seconds into a concise cook-friendly label. */
export function formatTimerRange(
  minSeconds: number | null,
  maxSeconds: number | null,
  t: Translate
): string | null {
  const low = minSeconds ?? maxSeconds
  const high = maxSeconds ?? minSeconds
  if (low === null || high === null) return null

  const useMinutes = low >= 60 && high >= 60 && low % 60 === 0 && high % 60 === 0
  if (useMinutes) {
    const lowMin = low / 60
    const highMin = high / 60
    return lowMin === highMin
      ? t('recipes.timerMinutes', { minutes: lowMin })
      : t('recipes.timerRangeMinutes', { min: lowMin, max: highMin })
  }

  return low === high
    ? t('recipes.timerSeconds', { seconds: low })
    : t('recipes.timerRangeSeconds', { min: low, max: high })
}

export interface SectionGroup<T> {
  section: RecipeSection | null
  items: T[]
}

/**
 * Groups ordered ingredients or steps by their `section_id`.
 * When the recipe has no sections, returns a single group with `section: null`.
 * When sections exist, returns each non-empty section in section order followed by any
 * ungrouped items (also with `section: null`).
 */
export function groupBySection<T extends { section_id: string | null }>(
  items: T[],
  sections: RecipeSection[]
): SectionGroup<T>[] {
  if (sections.length === 0) {
    return items.length > 0 ? [{ section: null, items }] : []
  }

  const bySection = new Map<string, T[]>()
  const ungrouped: T[] = []
  const knownIds = new Set(sections.map((section) => section.id))

  for (const item of items) {
    if (item.section_id && knownIds.has(item.section_id)) {
      const bucket = bySection.get(item.section_id) ?? []
      bucket.push(item)
      bySection.set(item.section_id, bucket)
    } else {
      ungrouped.push(item)
    }
  }

  const groups: SectionGroup<T>[] = []
  for (const section of sections) {
    const bucket = bySection.get(section.id)
    if (bucket && bucket.length > 0) {
      groups.push({ section, items: bucket })
    }
  }
  if (ungrouped.length > 0) {
    groups.push({ section: null, items: ungrouped })
  }
  return groups
}
