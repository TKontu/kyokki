/**
 * useConsumptionLog (H46)
 * The consumption history, read back. Every inventory mutation that moves a quantity writes a
 * row, so those mutations invalidate `consumptionLogKeys.all`.
 */

import { useQuery } from '@tanstack/react-query'
import { useListPollInterval } from '@/hooks/useListPollInterval'
import consumptionLogAPI from '@/lib/api/consumptionLog'
import type {
  ConsumptionLogEntry,
  ConsumptionLogParams,
  ConsumptionSummary,
  WasteStats,
  WasteTrend,
} from '@/types/consumption'

export const consumptionLogKeys = {
  all: ['consumption-log'] as const,
  lists: () => [...consumptionLogKeys.all, 'list'] as const,
  list: (params?: ConsumptionLogParams) => [...consumptionLogKeys.lists(), params] as const,
  summaries: () => [...consumptionLogKeys.all, 'summary'] as const,
  summary: (params?: SummaryParams) => [...consumptionLogKeys.summaries(), params] as const,
  /** Every window of the waste rate: the only part of the history that names categories. */
  wastes: () => [...consumptionLogKeys.all, 'waste'] as const,
  waste: (params?: WasteParams) => [...consumptionLogKeys.wastes(), params] as const,
  wasteTrend: (weeks?: number) => [...consumptionLogKeys.all, 'waste-trend', weeks] as const,
}

export interface SummaryParams {
  since?: string
  until?: string
}

export interface WasteParams {
  since?: string
}

/** A page of the history, newest first; `{ action: ['discard'] }` is the waste. */
export function useConsumptionLog(params?: ConsumptionLogParams) {
  const refetchInterval = useListPollInterval()
  return useQuery<ConsumptionLogEntry[]>({
    queryKey: consumptionLogKeys.list(params),
    queryFn: () => consumptionLogAPI.list(params),
    refetchInterval,
  })
}

/**
 * What a window cost, per action. A count over a month would otherwise mean paging the whole
 * month into the browser to add it up.
 */
export function useConsumptionSummary(params?: SummaryParams) {
  const refetchInterval = useListPollInterval()
  return useQuery<ConsumptionSummary>({
    queryKey: consumptionLogKeys.summary(params),
    queryFn: () => consumptionLogAPI.summary(params),
    refetchInterval,
  })
}

/** The waste rate for a window, plus the categories that waste the most (planner ruling,
 * 2026-10-02). */
export function useWasteStats(params?: WasteParams) {
  const refetchInterval = useListPollInterval()
  return useQuery<WasteStats>({
    queryKey: consumptionLogKeys.waste(params),
    queryFn: () => consumptionLogAPI.waste(params),
    refetchInterval,
  })
}

/** The last 8 ISO weeks' waste rate, oldest first. Ignores the screen's window - the trend
 * always looks back from today. */
export function useWasteTrend(weeks?: number) {
  const refetchInterval = useListPollInterval()
  return useQuery<WasteTrend>({
    queryKey: consumptionLogKeys.wasteTrend(weeks),
    queryFn: () => consumptionLogAPI.wasteTrend(weeks ? { weeks } : undefined),
    refetchInterval,
  })
}
