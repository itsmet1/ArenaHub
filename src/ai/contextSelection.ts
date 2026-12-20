import type { AIChatRequest, AIContextCategory, AIContextSelection } from '@/lib/api'

export function buildAIContextSelection(
  categories: readonly AIContextCategory[],
  organizationIds: readonly number[] = [],
): AIContextSelection | undefined {
  const ids = [...organizationIds]
  if (ids.length > 4) {
    throw new RangeError('AI context supports at most four organization IDs')
  }
  if (
    ids.some((id) => !Number.isSafeInteger(id) || id < 1) ||
    new Set(ids).size !== ids.length
  ) {
    throw new TypeError('Organization IDs must be positive, unique integers')
  }
  if (ids.length && !categories.includes('organization_profiles')) {
    throw new TypeError('Organization IDs require the organization_profiles category')
  }
  if (!categories.length) return undefined

  return {
    categories: [...categories],
    ...(ids.length ? { organization_ids: ids } : {}),
  }
}

export function buildAIChatRequest(
  message: string,
  categories: readonly AIContextCategory[],
  organizationIds: readonly number[] = [],
): AIChatRequest {
  const context = buildAIContextSelection(categories, organizationIds)
  return context ? { message, context } : { message }
}
