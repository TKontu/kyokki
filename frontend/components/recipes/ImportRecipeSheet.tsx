'use client'

/**
 * ImportRecipeSheet (RC7e)
 * Imports a recipe from schema.org JSON-LD or HowToCook Format 1 JSON via
 * POST /api/recipes/import (RC2) with mandatory dry-run preview before saving.
 */

import React, { useId, useState } from 'react'
import { useRouter } from 'next/navigation'
import Badge from '@/components/ui/Badge'
import BottomSheet from '@/components/ui/BottomSheet'
import Button from '@/components/ui/Button'
import {
  fieldErrorClass,
  fieldHintClass,
  fieldInputClass,
  fieldLabelClass,
} from '@/components/ui/formStyles'
import { useImportRecipe } from '@/hooks/useRecipes'
import { useToast } from '@/hooks/useToast'
import { useErrorText } from '@/lib/errorText'
import { formatNumber, useT } from '@/lib/i18n'
import type {
  RecipeImportAction,
  RecipeImportFormat,
  RecipeImportRequest,
  RecipeImportResponse,
} from '@/types/recipe'

export interface ImportRecipeSheetProps {
  open: boolean
  onClose: () => void
}

/**
 * Auto-detect whether parsed JSON looks like HowToCook Format 1 or schema.org JSON-LD.
 * Returns null if the format cannot be inferred.
 */
export function detectImportFormat(parsed: unknown): RecipeImportFormat | null {
  if (Array.isArray(parsed)) {
    const looksJsonLd = parsed.some(
      (item) =>
        typeof item === 'object' &&
        item !== null &&
        ('@type' in item || '@graph' in item || '@context' in item)
    )
    return looksJsonLd ? 'json_ld' : null
  }
  if (typeof parsed !== 'object' || parsed === null) {
    return null
  }
  const obj = parsed as Record<string, unknown>
  if (obj.format === 1 && Array.isArray(obj.ingredients)) {
    return 'howtocook'
  }
  if ('@type' in obj || '@graph' in obj || '@context' in obj) {
    return 'json_ld'
  }
  return null
}

async function readFileAsText(file: File): Promise<string> {
  if (typeof file.text === 'function') {
    return file.text()
  }
  return new Promise<string>((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(typeof reader.result === 'string' ? reader.result : '')
    reader.onerror = () => reject(reader.error ?? new Error('Failed to read file'))
    reader.readAsText(file)
  })
}

function actionBadgeVariant(
  action: RecipeImportAction
): 'success' | 'info' | 'default' | 'warning' {
  switch (action) {
    case 'create':
      return 'success'
    case 'update':
      return 'info'
    case 'unchanged':
      return 'default'
    case 'conflict_edited':
      return 'warning'
  }
}

function actionLabelKey(action: RecipeImportAction): string {
  switch (action) {
    case 'create':
      return 'recipes.importSheet.actionCreate'
    case 'update':
      return 'recipes.importSheet.actionUpdate'
    case 'unchanged':
      return 'recipes.importSheet.actionUnchanged'
    case 'conflict_edited':
      return 'recipes.importSheet.actionConflictEdited'
  }
}

function ImportSheetContent({ onClose }: { onClose: () => void }) {
  const { t, language } = useT()
  const router = useRouter()
  const toast = useToast()
  const errorText = useErrorText()

  const previewMutation = useImportRecipe()
  const saveMutation = useImportRecipe()

  const fileInputId = useId()
  const jsonInputId = useId()
  const sourceUrlId = useId()
  const overwriteId = useId()

  const [format, setFormat] = useState<RecipeImportFormat>('json_ld')
  const [jsonText, setJsonText] = useState('')
  const [fileName, setFileName] = useState<string | null>(null)
  const [sourceUrl, setSourceUrl] = useState('')
  const [formError, setFormError] = useState<string | null>(null)
  const [previewResult, setPreviewResult] = useState<RecipeImportResponse | null>(null)
  const [confirmOverwrite, setConfirmOverwrite] = useState(false)

  const applyDetectedFormat = (text: string) => {
    const trimmed = text.trim()
    if (!trimmed) return
    try {
      const parsed: unknown = JSON.parse(trimmed)
      const detected = detectImportFormat(parsed)
      if (detected) {
        setFormat(detected)
      }
    } catch {
      // Ignore parse errors while typing; validated on preview.
    }
  }

  const handleFileChange = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const input = event.target
    const file = input.files?.[0]
    if (!file) return
    setFormError(null)
    try {
      const text = await readFileAsText(file)
      setFileName(file.name)
      setJsonText(text)
      applyDetectedFormat(text)
    } catch {
      setFormError(t('recipes.importSheet.fileReadError'))
    } finally {
      input.value = ''
    }
  }

  const handleJsonChange = (event: React.ChangeEvent<HTMLTextAreaElement>) => {
    const next = event.target.value
    setJsonText(next)
    setFormError(null)
    applyDetectedFormat(next)
  }

  const buildRequest = (dryRun: boolean, force: boolean): RecipeImportRequest | null => {
    const trimmed = jsonText.trim()
    if (!trimmed) {
      setFormError(t('recipes.importSheet.jsonRequired'))
      return null
    }

    let parsed: unknown
    try {
      parsed = JSON.parse(trimmed)
    } catch {
      setFormError(t('recipes.importSheet.invalidJson'))
      return null
    }

    if (typeof parsed !== 'object' || parsed === null) {
      setFormError(t('recipes.importSheet.invalidJson'))
      return null
    }

    const payload: Record<string, unknown> | string = Array.isArray(parsed)
      ? trimmed
      : (parsed as Record<string, unknown>)

    const trimmedUrl = sourceUrl.trim()
    return {
      format,
      payload,
      dry_run: dryRun,
      source_url: trimmedUrl ? trimmedUrl : null,
      force,
    }
  }

  const handlePreview = () => {
    setFormError(null)
    const request = buildRequest(true, false)
    if (!request) return

    previewMutation.mutate(request, {
      onSuccess: (data) => {
        setPreviewResult(data)
        setConfirmOverwrite(false)
      },
      onError: (error) => {
        setFormError(errorText(error, t('recipes.importSheet.previewError')))
      },
    })
  }

  const handleImport = () => {
    if (!previewResult || previewResult.action === 'unchanged') return
    const needsForce = previewResult.action === 'conflict_edited'
    if (needsForce && !confirmOverwrite) return

    setFormError(null)
    const request = buildRequest(false, needsForce)
    if (!request) return

    saveMutation.mutate(request, {
      onSuccess: (data) => {
        const toastKey =
          data.action === 'update'
            ? 'recipes.importSheet.updatedToast'
            : 'recipes.importSheet.importedToast'
        toast.success(t(toastKey, { name: data.preview.name }))
        onClose()
        if (data.recipe) {
          router.push(`/recipes/${data.recipe.id}`)
        }
      },
      onError: (error) => {
        setFormError(errorText(error, t('recipes.importSheet.importError')))
      },
    })
  }

  const handleBackToInput = () => {
    setPreviewResult(null)
    setConfirmOverwrite(false)
    setFormError(null)
  }

  const isBusy = previewMutation.isPending || saveMutation.isPending
  const isConflict = previewResult?.action === 'conflict_edited'
  const isUnchanged = previewResult?.action === 'unchanged'
  const canConfirmImport =
    previewResult !== null && !isUnchanged && !isBusy && (!isConflict || confirmOverwrite)

  const footer = previewResult ? (
    <div className="flex flex-wrap items-center justify-end gap-2">
      <Button type="button" variant="secondary" onClick={handleBackToInput} disabled={isBusy}>
        {t('recipes.importSheet.back')}
      </Button>
      {isUnchanged ? (
        <Button type="button" variant="primary" data-primary onClick={onClose}>
          {t('common.close')}
        </Button>
      ) : (
        <Button
          type="button"
          variant="primary"
          data-primary
          onClick={handleImport}
          disabled={!canConfirmImport}
          loading={saveMutation.isPending}
        >
          {saveMutation.isPending
            ? t('recipes.importSheet.importing')
            : t('recipes.importSheet.importAction')}
        </Button>
      )}
    </div>
  ) : (
    <div className="flex flex-wrap items-center justify-end gap-2">
      <Button type="button" variant="secondary" onClick={onClose} disabled={isBusy}>
        {t('common.cancel')}
      </Button>
      <Button
        type="button"
        variant="primary"
        data-primary
        onClick={handlePreview}
        disabled={isBusy || !jsonText.trim()}
        loading={previewMutation.isPending}
      >
        {previewMutation.isPending
          ? t('recipes.importSheet.previewing')
          : t('recipes.importSheet.preview')}
      </Button>
    </div>
  )

  return (
    <BottomSheet
      open
      onClose={onClose}
      title={t('recipes.importSheet.title')}
      footer={footer}
      closeOnBackdrop={!isBusy}
    >
      {!previewResult ? (
        <div className="space-y-4">
          <div className="space-y-1.5">
            <span className={fieldLabelClass}>{t('recipes.importSheet.formatLabel')}</span>
            <div
              role="group"
              aria-label={t('recipes.importSheet.formatLabel')}
              className="flex flex-wrap gap-2"
            >
              <button
                type="button"
                aria-pressed={format === 'json_ld'}
                onClick={() => setFormat('json_ld')}
                className={[
                  'min-h-[40px] rounded-ui border px-3 py-1.5 text-sm font-medium transition-colors',
                  format === 'json_ld'
                    ? 'border-primary-600 bg-primary-600 text-white dark:border-primary-500 dark:bg-primary-500'
                    : 'border-ui-border bg-white text-ui-text-secondary hover:bg-ui-bg-secondary dark:border-ui-dark-border dark:bg-ui-dark-bg dark:text-ui-dark-text-secondary dark:hover:bg-ui-dark-bg-secondary',
                ].join(' ')}
              >
                {t('recipes.importSheet.formatJsonLd')}
              </button>
              <button
                type="button"
                aria-pressed={format === 'howtocook'}
                onClick={() => setFormat('howtocook')}
                className={[
                  'min-h-[40px] rounded-ui border px-3 py-1.5 text-sm font-medium transition-colors',
                  format === 'howtocook'
                    ? 'border-primary-600 bg-primary-600 text-white dark:border-primary-500 dark:bg-primary-500'
                    : 'border-ui-border bg-white text-ui-text-secondary hover:bg-ui-bg-secondary dark:border-ui-dark-border dark:bg-ui-dark-bg dark:text-ui-dark-text-secondary dark:hover:bg-ui-dark-bg-secondary',
                ].join(' ')}
              >
                {t('recipes.importSheet.formatHowToCook')}
              </button>
            </div>
          </div>

          <div className="space-y-1.5">
            <label htmlFor={fileInputId} className={fieldLabelClass}>
              {t('recipes.importSheet.fileLabel')}
            </label>
            <input
              id={fileInputId}
              type="file"
              accept=".json,application/json"
              onChange={handleFileChange}
              className="block w-full text-sm text-ui-text-secondary file:mr-3 file:min-h-[40px] file:rounded-ui file:border file:border-ui-border file:bg-ui-bg-secondary file:px-3 file:py-1.5 file:text-sm file:font-medium file:text-ui-text hover:file:bg-ui-bg-tertiary dark:text-ui-dark-text-secondary dark:file:border-ui-dark-border dark:file:bg-ui-dark-bg-secondary dark:file:text-ui-dark-text"
            />
            {fileName && (
              <p className={fieldHintClass}>
                {t('recipes.importSheet.fileLoaded', { name: fileName })}
              </p>
            )}
          </div>

          <div className="space-y-1.5">
            <label htmlFor={jsonInputId} className={fieldLabelClass}>
              {t('recipes.importSheet.jsonLabel')}
            </label>
            <textarea
              id={jsonInputId}
              rows={7}
              value={jsonText}
              onChange={handleJsonChange}
              placeholder={t('recipes.importSheet.jsonPlaceholder')}
              className={`${fieldInputClass} font-mono text-xs`}
            />
          </div>

          <div className="space-y-1.5">
            <label htmlFor={sourceUrlId} className={fieldLabelClass}>
              {t('recipes.importSheet.sourceUrlLabel')}
            </label>
            <input
              id={sourceUrlId}
              type="url"
              value={sourceUrl}
              onChange={(event) => setSourceUrl(event.target.value)}
              placeholder={t('recipes.importSheet.sourceUrlPlaceholder')}
              className={fieldInputClass}
            />
            <p className={fieldHintClass}>{t('recipes.importSheet.sourceUrlHint')}</p>
          </div>

          {formError && (
            <div
              role="alert"
              className="rounded-ui border border-error-300 bg-error-50 px-3 py-2 text-sm text-error-800 dark:border-error-700 dark:bg-error-950/40 dark:text-error-200"
            >
              <p className={fieldErrorClass}>{formError}</p>
            </div>
          )}
        </div>
      ) : (
        <div className="space-y-4">
          <div className="rounded-ui border border-ui-border bg-ui-bg-secondary/50 p-3.5 dark:border-ui-dark-border dark:bg-ui-dark-bg-secondary/50">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <h3 className="text-base font-semibold text-ui-text dark:text-ui-dark-text">
                {previewResult.preview.name}
              </h3>
              <Badge variant={actionBadgeVariant(previewResult.action)} size="sm">
                {t(actionLabelKey(previewResult.action))}
              </Badge>
            </div>

            {previewResult.preview.description && (
              <p className="mt-1.5 text-sm text-ui-text-secondary dark:text-ui-dark-text-secondary">
                {previewResult.preview.description}
              </p>
            )}

            <div className="mt-2.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-ui-text-tertiary dark:text-ui-dark-text-tertiary">
              <span>
                {t('recipes.servingsCount', {
                  count: previewResult.preview.servings,
                }).replace(
                  String(previewResult.preview.servings),
                  formatNumber(previewResult.preview.servings, language)
                )}
              </span>
              {previewResult.preview.total_time_minutes !== null && (
                <>
                  <span aria-hidden="true">·</span>
                  <span>
                    {t('recipes.totalTime', {
                      minutes: previewResult.preview.total_time_minutes,
                    })}
                  </span>
                </>
              )}
              {previewResult.preview.active_time_minutes !== null && (
                <>
                  <span aria-hidden="true">·</span>
                  <span>
                    {t('recipes.activeTime', {
                      minutes: previewResult.preview.active_time_minutes,
                    })}
                  </span>
                </>
              )}
              <span aria-hidden="true">·</span>
              <span>
                {t('recipes.ingredientCount', {
                  count: previewResult.preview.ingredients.length,
                })}
              </span>
              <span aria-hidden="true">·</span>
              <span>
                {t('recipes.importSheet.stepCount', {
                  count: previewResult.preview.steps.length,
                })}
              </span>
            </div>

            {previewResult.preview.tags.length > 0 && (
              <div className="mt-2.5 flex flex-wrap gap-1.5">
                {previewResult.preview.tags.map((tag) => (
                  <Badge key={tag} variant="info" size="sm">
                    {tag}
                  </Badge>
                ))}
              </div>
            )}
          </div>

          {isUnchanged && (
            <div className="rounded-ui border border-ui-border bg-ui-bg-secondary px-3.5 py-3 text-sm text-ui-text dark:border-ui-dark-border dark:bg-ui-dark-bg-secondary dark:text-ui-dark-text">
              {t('recipes.importSheet.unchangedMessage')}
            </div>
          )}

          {isConflict && (
            <div className="space-y-2.5 rounded-ui border border-warning-300 bg-warning-50 p-3.5 dark:border-warning-700 dark:bg-warning-950/30">
              <p className="text-sm font-medium text-warning-900 dark:text-warning-100">
                {t('recipes.importSheet.conflictWarning')}
              </p>
              <label
                htmlFor={overwriteId}
                className="flex min-h-[40px] cursor-pointer items-center gap-2.5 text-sm font-medium text-ui-text dark:text-ui-dark-text"
              >
                <input
                  id={overwriteId}
                  type="checkbox"
                  checked={confirmOverwrite}
                  onChange={(event) => setConfirmOverwrite(event.target.checked)}
                  className="h-4 w-4 rounded border-ui-border text-primary-600 focus:ring-primary-500"
                />
                <span>{t('recipes.importSheet.confirmOverwrite')}</span>
              </label>
            </div>
          )}

          {previewResult.unlinked_ingredients.length > 0 && (
            <section className="space-y-2">
              <h4 className="text-sm font-semibold text-ui-text dark:text-ui-dark-text">
                {t('recipes.importSheet.unlinkedHeading', {
                  count: previewResult.unlinked_ingredients.length,
                })}
              </h4>
              <p className="text-xs text-ui-text-secondary dark:text-ui-dark-text-secondary">
                {t('recipes.importSheet.unlinkedHint')}
              </p>
              <ul className="list-disc space-y-1 pl-5 text-sm text-ui-text dark:text-ui-dark-text">
                {previewResult.unlinked_ingredients.map((name, idx) => (
                  <li key={`${name}-${idx}`}>{name}</li>
                ))}
              </ul>
            </section>
          )}

          {previewResult.warnings.length > 0 && (
            <section className="space-y-2">
              <h4 className="text-sm font-semibold text-warning-800 dark:text-warning-200">
                {t('recipes.importSheet.warningsHeading')}
              </h4>
              <ul className="list-disc space-y-1 rounded-ui border border-warning-300 bg-warning-50/70 py-2.5 pl-7 pr-3 text-sm text-warning-900 dark:border-warning-700 dark:bg-warning-950/30 dark:text-warning-100">
                {previewResult.warnings.map((warning, idx) => (
                  <li key={`${warning}-${idx}`}>{warning}</li>
                ))}
              </ul>
            </section>
          )}

          {formError && (
            <div
              role="alert"
              className="rounded-ui border border-error-300 bg-error-50 px-3 py-2 text-sm text-error-800 dark:border-error-700 dark:bg-error-950/40 dark:text-error-200"
            >
              <p className={fieldErrorClass}>{formError}</p>
            </div>
          )}
        </div>
      )}
    </BottomSheet>
  )
}

export function ImportRecipeSheet({ open, onClose }: ImportRecipeSheetProps) {
  if (!open) return null
  return <ImportSheetContent onClose={onClose} />
}

export default ImportRecipeSheet
