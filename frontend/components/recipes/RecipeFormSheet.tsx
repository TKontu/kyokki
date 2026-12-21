'use client'

/**
 * RecipeFormSheet (RC7)
 * Create or edit a recipe: metadata, tags, optional sections, ingredients (amount/unit/optional/note),
 * and steps (with optional timer range and completion criterion).
 */

import React, { useEffect, useId, useState } from 'react'
import BottomSheet from '@/components/ui/BottomSheet'
import Button from '@/components/ui/Button'
import {
  fieldErrorClass,
  fieldHintClass,
  fieldInputClass,
  fieldLabelClass,
} from '@/components/ui/formStyles'
import { useCreateRecipe, useUpdateRecipe } from '@/hooks/useRecipes'
import { useToast } from '@/hooks/useToast'
import { useErrorText } from '@/lib/errorText'
import { unitLabel, useT } from '@/lib/i18n'
import type {
  Recipe,
  RecipeCreate,
  RecipeIngredientIn,
  RecipeSectionIn,
  RecipeStepIn,
  RecipeUnit,
} from '@/types/recipe'

const UNITS: readonly RecipeUnit[] = ['g', 'dl', 'tsp', 'tbsp', 'pcs']

interface IngredientDraft {
  key: string
  id: string | null
  name: string
  amount: string
  unit: string
  note: string
  optional: boolean
  sectionKey: string
}

interface StepDraft {
  key: string
  text: string
  timerMinMinutes: string
  timerMaxMinutes: string
  completionCriterion: string
  sectionKey: string
}

interface SectionDraft {
  key: string
  name: string
}

let draftCounter = 0
function nextKey(prefix: string): string {
  draftCounter += 1
  return `${prefix}-${draftCounter}`
}

function emptyIngredient(): IngredientDraft {
  return {
    key: nextKey('ing'),
    id: null,
    name: '',
    amount: '',
    unit: 'g',
    note: '',
    optional: false,
    sectionKey: '',
  }
}

function emptyStep(): StepDraft {
  return {
    key: nextKey('step'),
    text: '',
    timerMinMinutes: '',
    timerMaxMinutes: '',
    completionCriterion: '',
    sectionKey: '',
  }
}

function parseOptionalPositiveInt(raw: string): number | null {
  const trimmed = raw.trim()
  if (!trimmed) return null
  const value = Number(trimmed)
  if (!Number.isFinite(value) || value < 0) return null
  return Math.round(value)
}

function parseOptionalNumber(raw: string): number | null {
  const trimmed = raw.trim().replace(',', '.')
  if (!trimmed) return null
  const value = Number(trimmed)
  return Number.isFinite(value) ? value : null
}

function secondsToMinutesText(seconds: number | null): string {
  if (seconds === null) return ''
  return String(Math.round((seconds / 60) * 10) / 10)
}

export interface RecipeFormSheetProps {
  open: boolean
  onClose: () => void
  recipe?: Recipe | null
  onSaved?: (recipe: Recipe) => void
}

export function RecipeFormSheet({ open, onClose, recipe, onSaved }: RecipeFormSheetProps) {
  const { t, language } = useT()
  const toast = useToast()
  const errorText = useErrorText()
  const createMutation = useCreateRecipe()
  const updateMutation = useUpdateRecipe()
  const isEditing = Boolean(recipe)

  const nameId = useId()
  const descId = useId()
  const servingsId = useId()
  const totalTimeId = useId()
  const activeTimeId = useId()
  const difficultyId = useId()
  const tagsId = useId()

  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [servings, setServings] = useState('4')
  const [totalTime, setTotalTime] = useState('')
  const [activeTime, setActiveTime] = useState('')
  const [difficulty, setDifficulty] = useState('')
  const [tagsText, setTagsText] = useState('')
  const [sections, setSections] = useState<SectionDraft[]>([])
  const [ingredients, setIngredients] = useState<IngredientDraft[]>([emptyIngredient()])
  const [steps, setSteps] = useState<StepDraft[]>([emptyStep()])
  const [formError, setFormError] = useState<string | null>(null)

  useEffect(() => {
    if (!open) return
    setFormError(null)
    if (recipe) {
      const nextSections: SectionDraft[] = recipe.sections.map((section) => ({
        key: nextKey('sec'),
        name: section.name,
      }))
      const sectionKeyById = new Map(
        recipe.sections.map((section, idx) => [section.id, nextSections[idx].key])
      )
      setName(recipe.name)
      setDescription(recipe.description ?? '')
      setServings(String(recipe.servings))
      setTotalTime(recipe.total_time_minutes !== null ? String(recipe.total_time_minutes) : '')
      setActiveTime(recipe.active_time_minutes !== null ? String(recipe.active_time_minutes) : '')
      setDifficulty(recipe.difficulty ?? '')
      setTagsText(recipe.tags.join(', '))
      setSections(nextSections)
      setIngredients(
        recipe.ingredients.length > 0
          ? recipe.ingredients.map((ing) => ({
              key: nextKey('ing'),
              id: ing.id,
              name: ing.name,
              amount: ing.amount !== null ? String(ing.amount) : '',
              unit: ing.unit ?? 'g',
              note: ing.note ?? '',
              optional: ing.optional,
              sectionKey: ing.section_id ? (sectionKeyById.get(ing.section_id) ?? '') : '',
            }))
          : [emptyIngredient()]
      )
      setSteps(
        recipe.steps.length > 0
          ? recipe.steps.map((step) => ({
              key: nextKey('step'),
              text: step.text,
              timerMinMinutes: secondsToMinutesText(step.timer_min_seconds),
              timerMaxMinutes: secondsToMinutesText(step.timer_max_seconds),
              completionCriterion: step.completion_criterion ?? '',
              sectionKey: step.section_id ? (sectionKeyById.get(step.section_id) ?? '') : '',
            }))
          : [emptyStep()]
      )
    } else {
      setName('')
      setDescription('')
      setServings('4')
      setTotalTime('')
      setActiveTime('')
      setDifficulty('')
      setTagsText('')
      setSections([])
      setIngredients([emptyIngredient()])
      setSteps([emptyStep()])
    }
  }, [open, recipe])

  const isPending = createMutation.isPending || updateMutation.isPending

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault()
    setFormError(null)

    const trimmedName = name.trim()
    if (!trimmedName) {
      setFormError(t('recipes.form.nameRequired'))
      return
    }

    const parsedServings = parseOptionalNumber(servings)
    if (parsedServings === null || parsedServings <= 0) {
      setFormError(t('recipes.form.servingsInvalid'))
      return
    }

    const builtSections: RecipeSectionIn[] = []
    const sectionRemap = new Map<string, number>()
    sections.forEach((sec) => {
      const clean = sec.name.trim()
      if (clean) {
        sectionRemap.set(sec.key, builtSections.length)
        builtSections.push({ name: clean, order: builtSections.length })
      }
    })

    const builtIngredients: RecipeIngredientIn[] = []
    for (const row of ingredients) {
      const cleanName = row.name.trim()
      if (!cleanName) continue
      const parsedAmount = parseOptionalNumber(row.amount)
      const cleanUnit = row.unit.trim() || null
      if (parsedAmount !== null && !cleanUnit) {
        setFormError(t('recipes.form.ingredientUnitRequired'))
        return
      }
      const mappedSection =
        row.sectionKey !== '' ? sectionRemap.get(row.sectionKey) : undefined

      const item: RecipeIngredientIn = {
        name: cleanName,
        order: builtIngredients.length,
        optional: row.optional,
      }
      if (row.id) item.id = row.id
      if (parsedAmount !== null && parsedAmount > 0) {
        item.amount = parsedAmount
        item.unit = cleanUnit
      }
      if (row.note.trim()) item.note = row.note.trim()
      if (mappedSection !== undefined) item.section_index = mappedSection
      builtIngredients.push(item)
    }

    const builtSteps: RecipeStepIn[] = []
    for (const row of steps) {
      const cleanText = row.text.trim()
      if (!cleanText) continue
      const minMin = parseOptionalNumber(row.timerMinMinutes)
      const maxMin = parseOptionalNumber(row.timerMaxMinutes)
      const timerMinSeconds = minMin !== null && minMin >= 0 ? Math.round(minMin * 60) : null
      const timerMaxSeconds = maxMin !== null && maxMin >= 0 ? Math.round(maxMin * 60) : null
      if (
        timerMinSeconds !== null &&
        timerMaxSeconds !== null &&
        timerMaxSeconds < timerMinSeconds
      ) {
        setFormError(t('recipes.form.timerRangeInvalid'))
        return
      }
      const mappedSection =
        row.sectionKey !== '' ? sectionRemap.get(row.sectionKey) : undefined

      const step: RecipeStepIn = {
        text: cleanText,
        order: builtSteps.length,
      }
      if (timerMinSeconds !== null) step.timer_min_seconds = timerMinSeconds
      if (timerMaxSeconds !== null) step.timer_max_seconds = timerMaxSeconds
      if (row.completionCriterion.trim()) {
        step.completion_criterion = row.completionCriterion.trim()
      }
      if (mappedSection !== undefined) step.section_index = mappedSection
      builtSteps.push(step)
    }

    const tags = tagsText
      .split(',')
      .map((tag) => tag.trim())
      .filter((tag) => tag.length > 0)

    const payload: RecipeCreate = {
      name: trimmedName,
      description: description.trim() || null,
      servings: parsedServings,
      total_time_minutes: parseOptionalPositiveInt(totalTime),
      active_time_minutes: parseOptionalPositiveInt(activeTime),
      difficulty: difficulty.trim() || null,
      tags,
      language: recipe?.language ?? language,
      sections: builtSections,
      ingredients: builtIngredients,
      steps: builtSteps,
    }

    try {
      const saved = recipe
        ? await updateMutation.mutateAsync({ id: recipe.id, data: payload })
        : await createMutation.mutateAsync(payload)
      toast.success(t(recipe ? 'recipes.form.updatedToast' : 'recipes.form.createdToast'))
      onSaved?.(saved)
      onClose()
    } catch (error) {
      toast.error(errorText(error, t('recipes.form.saveError')))
    }
  }

  return (
    <BottomSheet
      open={open}
      onClose={onClose}
      title={t(isEditing ? 'recipes.form.editTitle' : 'recipes.form.createTitle')}
    >
      <form onSubmit={handleSubmit} className="space-y-5">
        {formError && (
          <p role="alert" className={fieldErrorClass}>
            {formError}
          </p>
        )}

        <div>
          <label htmlFor={nameId} className={fieldLabelClass}>
            {t('recipes.form.nameLabel')}
          </label>
          <input
            id={nameId}
            type="text"
            value={name}
            onChange={(event) => setName(event.target.value)}
            placeholder={t('recipes.form.namePlaceholder')}
            className={`mt-1 ${fieldInputClass}`}
            required
          />
        </div>

        <div>
          <label htmlFor={descId} className={fieldLabelClass}>
            {t('recipes.form.descriptionLabel')}
          </label>
          <textarea
            id={descId}
            rows={2}
            value={description}
            onChange={(event) => setDescription(event.target.value)}
            placeholder={t('recipes.form.descriptionPlaceholder')}
            className={`mt-1 py-2 ${fieldInputClass}`}
          />
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div>
            <label htmlFor={servingsId} className={fieldLabelClass}>
              {t('recipes.form.servingsLabel')}
            </label>
            <input
              id={servingsId}
              type="number"
              min="0.5"
              step="any"
              value={servings}
              onChange={(event) => setServings(event.target.value)}
              className={`mt-1 ${fieldInputClass}`}
              required
            />
          </div>
          <div>
            <label htmlFor={totalTimeId} className={fieldLabelClass}>
              {t('recipes.form.totalTimeLabel')}
            </label>
            <input
              id={totalTimeId}
              type="number"
              min="0"
              step="1"
              value={totalTime}
              onChange={(event) => setTotalTime(event.target.value)}
              className={`mt-1 ${fieldInputClass}`}
            />
          </div>
          <div>
            <label htmlFor={activeTimeId} className={fieldLabelClass}>
              {t('recipes.form.activeTimeLabel')}
            </label>
            <input
              id={activeTimeId}
              type="number"
              min="0"
              step="1"
              value={activeTime}
              onChange={(event) => setActiveTime(event.target.value)}
              className={`mt-1 ${fieldInputClass}`}
            />
          </div>
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <label htmlFor={difficultyId} className={fieldLabelClass}>
              {t('recipes.form.difficultyLabel')}
            </label>
            <input
              id={difficultyId}
              type="text"
              value={difficulty}
              onChange={(event) => setDifficulty(event.target.value)}
              placeholder={t('recipes.form.difficultyPlaceholder')}
              className={`mt-1 ${fieldInputClass}`}
            />
          </div>
          <div>
            <label htmlFor={tagsId} className={fieldLabelClass}>
              {t('recipes.form.tagsLabel')}
            </label>
            <input
              id={tagsId}
              type="text"
              value={tagsText}
              onChange={(event) => setTagsText(event.target.value)}
              placeholder={t('recipes.form.tagsPlaceholder')}
              className={`mt-1 ${fieldInputClass}`}
            />
            <p className={fieldHintClass}>{t('recipes.form.tagsHint')}</p>
          </div>
        </div>

        {/* Sections */}
        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-ui-text dark:text-ui-dark-text">
              {t('recipes.form.sectionsHeading')}
            </h3>
            <Button
              type="button"
              variant="secondary"
              size="sm"
              onClick={() => setSections((prev) => [...prev, { key: nextKey('sec'), name: '' }])}
            >
              {t('recipes.form.addSection')}
            </Button>
          </div>
          {sections.map((section, idx) => (
            <div key={section.key} className="flex items-center gap-2">
              <input
                type="text"
                value={section.name}
                onChange={(event) =>
                  setSections((prev) =>
                    prev.map((row, i) => (i === idx ? { ...row, name: event.target.value } : row))
                  )
                }
                placeholder={t('recipes.form.sectionPlaceholder')}
                className={fieldInputClass}
              />
              <Button
                type="button"
                variant="ghost"
                size="sm"
                aria-label={t('recipes.form.removeSection')}
                onClick={() => {
                  const removedKey = section.key
                  setSections((prev) => prev.filter((row) => row.key !== removedKey))
                  setIngredients((prev) =>
                    prev.map((item) =>
                      item.sectionKey === removedKey ? { ...item, sectionKey: '' } : item
                    )
                  )
                  setSteps((prev) =>
                    prev.map((item) =>
                      item.sectionKey === removedKey ? { ...item, sectionKey: '' } : item
                    )
                  )
                }}
              >
                ×
              </Button>
            </div>
          ))}
        </div>

        {/* Ingredients */}
        <div className="space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-ui-text dark:text-ui-dark-text">
              {t('recipes.form.ingredientsHeading')}
            </h3>
            <Button
              type="button"
              variant="secondary"
              size="sm"
              onClick={() => setIngredients((prev) => [...prev, emptyIngredient()])}
            >
              {t('recipes.form.addIngredient')}
            </Button>
          </div>

          {ingredients.map((row, idx) => (
            <div
              key={row.key}
              className="space-y-2 rounded-ui border border-ui-border p-3 dark:border-ui-dark-border"
            >
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-12">
                <input
                  type="text"
                  value={row.name}
                  onChange={(event) =>
                    setIngredients((prev) =>
                      prev.map((item, i) =>
                        i === idx ? { ...item, name: event.target.value } : item
                      )
                    )
                  }
                  placeholder={t('recipes.form.ingredientNamePlaceholder')}
                  className={`sm:col-span-6 ${fieldInputClass}`}
                />
                <input
                  type="number"
                  min="0"
                  step="any"
                  value={row.amount}
                  onChange={(event) =>
                    setIngredients((prev) =>
                      prev.map((item, i) =>
                        i === idx ? { ...item, amount: event.target.value } : item
                      )
                    )
                  }
                  placeholder={t('recipes.form.ingredientAmountPlaceholder')}
                  className={`sm:col-span-3 ${fieldInputClass}`}
                />
                <select
                  aria-label={t('recipes.form.ingredientUnitLabel')}
                  value={row.unit}
                  onChange={(event) =>
                    setIngredients((prev) =>
                      prev.map((item, i) =>
                        i === idx ? { ...item, unit: event.target.value } : item
                      )
                    )
                  }
                  className={`sm:col-span-3 ${fieldInputClass}`}
                >
                  {UNITS.map((unit) => (
                    <option key={unit} value={unit}>
                      {unitLabel(unit, t)}
                    </option>
                  ))}
                </select>
              </div>
              <div className="flex flex-wrap items-center gap-3">
                <input
                  type="text"
                  value={row.note}
                  onChange={(event) =>
                    setIngredients((prev) =>
                      prev.map((item, i) =>
                        i === idx ? { ...item, note: event.target.value } : item
                      )
                    )
                  }
                  placeholder={t('recipes.form.ingredientNotePlaceholder')}
                  className={`min-w-[140px] flex-1 ${fieldInputClass}`}
                />
                {sections.length > 0 && (
                  <select
                    aria-label={t('recipes.form.sectionsHeading')}
                    value={row.sectionKey}
                    onChange={(event) =>
                      setIngredients((prev) =>
                        prev.map((item, i) =>
                          i === idx ? { ...item, sectionKey: event.target.value } : item
                        )
                      )
                    }
                    className={`w-auto ${fieldInputClass}`}
                  >
                    <option value="">{t('recipes.form.sectionNone')}</option>
                    {sections.map((section, sIdx) => (
                      <option key={section.key} value={section.key}>
                        {section.name || String(sIdx + 1)}
                      </option>
                    ))}
                  </select>
                )}
                <label className="inline-flex min-h-touch items-center gap-2 text-sm text-ui-text-secondary dark:text-ui-dark-text-secondary">
                  <input
                    type="checkbox"
                    checked={row.optional}
                    onChange={(event) =>
                      setIngredients((prev) =>
                        prev.map((item, i) =>
                          i === idx ? { ...item, optional: event.target.checked } : item
                        )
                      )
                    }
                    className="h-4 w-4"
                  />
                  {t('recipes.form.ingredientOptional')}
                </label>
                {ingredients.length > 1 && (
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    aria-label={t('recipes.form.removeIngredient')}
                    onClick={() => setIngredients((prev) => prev.filter((_, i) => i !== idx))}
                  >
                    ×
                  </Button>
                )}
              </div>
            </div>
          ))}
        </div>

        {/* Steps */}
        <div className="space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-ui-text dark:text-ui-dark-text">
              {t('recipes.form.stepsHeading')}
            </h3>
            <Button
              type="button"
              variant="secondary"
              size="sm"
              onClick={() => setSteps((prev) => [...prev, emptyStep()])}
            >
              {t('recipes.form.addStep')}
            </Button>
          </div>

          {steps.map((row, idx) => (
            <div
              key={row.key}
              className="space-y-2 rounded-ui border border-ui-border p-3 dark:border-ui-dark-border"
            >
              <div className="flex items-start gap-2">
                <span className="mt-2.5 text-sm font-semibold text-ui-text-secondary dark:text-ui-dark-text-secondary">
                  {idx + 1}.
                </span>
                <textarea
                  rows={2}
                  value={row.text}
                  onChange={(event) =>
                    setSteps((prev) =>
                      prev.map((item, i) =>
                        i === idx ? { ...item, text: event.target.value } : item
                      )
                    )
                  }
                  placeholder={t('recipes.form.stepTextPlaceholder')}
                  className={`flex-1 py-2 ${fieldInputClass}`}
                />
                {steps.length > 1 && (
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    aria-label={t('recipes.form.removeStep')}
                    onClick={() => setSteps((prev) => prev.filter((_, i) => i !== idx))}
                  >
                    ×
                  </Button>
                )}
              </div>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                <input
                  type="number"
                  min="0"
                  step="any"
                  value={row.timerMinMinutes}
                  onChange={(event) =>
                    setSteps((prev) =>
                      prev.map((item, i) =>
                        i === idx ? { ...item, timerMinMinutes: event.target.value } : item
                      )
                    )
                  }
                  placeholder={t('recipes.form.stepTimerMinPlaceholder')}
                  className={fieldInputClass}
                />
                <input
                  type="number"
                  min="0"
                  step="any"
                  value={row.timerMaxMinutes}
                  onChange={(event) =>
                    setSteps((prev) =>
                      prev.map((item, i) =>
                        i === idx ? { ...item, timerMaxMinutes: event.target.value } : item
                      )
                    )
                  }
                  placeholder={t('recipes.form.stepTimerMaxPlaceholder')}
                  className={fieldInputClass}
                />
                <input
                  type="text"
                  value={row.completionCriterion}
                  onChange={(event) =>
                    setSteps((prev) =>
                      prev.map((item, i) =>
                        i === idx ? { ...item, completionCriterion: event.target.value } : item
                      )
                    )
                  }
                  placeholder={t('recipes.form.stepCriterionPlaceholder')}
                  className={fieldInputClass}
                />
              </div>
              {sections.length > 0 && (
                <select
                  aria-label={t('recipes.form.sectionsHeading')}
                  value={row.sectionKey}
                  onChange={(event) =>
                    setSteps((prev) =>
                      prev.map((item, i) =>
                        i === idx ? { ...item, sectionKey: event.target.value } : item
                      )
                    )
                  }
                  className={`w-auto ${fieldInputClass}`}
                >
                  <option value="">{t('recipes.form.sectionNone')}</option>
                  {sections.map((section, sIdx) => (
                    <option key={section.key} value={section.key}>
                      {section.name || String(sIdx + 1)}
                    </option>
                  ))}
                </select>
              )}
            </div>
          ))}
        </div>

        <div className="flex justify-end gap-2 pt-2">
          <Button type="button" variant="secondary" onClick={onClose} disabled={isPending}>
            {t('recipes.detail.cancel')}
          </Button>
          <Button type="submit" variant="primary" loading={isPending}>
            {t(isPending ? 'recipes.form.saving' : 'recipes.form.save')}
          </Button>
        </div>
      </form>
    </BottomSheet>
  )
}
