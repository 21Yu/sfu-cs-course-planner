import type { Plan, PlanCourse, Season } from '#types/Plan'
import { ApiError, apiRequest, apiRequestWithEtag } from './apiClient'

const getVersion = (etag: string | null) => {
  const match = /^"?(\d+)"?$/.exec(etag ?? '')
  if (!match) throw new ApiError('The server returned an invalid plan version.', 502)
  return Number(match[1])
}

const versionHeaders = (version: number) => ({ 'If-Match': `"${version}"` })

export async function loadOrCreatePlan(signal: AbortSignal): Promise<Plan> {
    const plans = await apiRequest<{ id: number}[]>(`/plans`, { signal})
    return plans.length > 0
    ? apiRequest<Plan>(`/plans/${plans[0].id}`, { signal })
    : apiRequest<Plan>('/plans', { method: 'POST', body: JSON.stringify({ name: 'My plan' }) })
}

export async function addPlanCourse(planId: number, courseId: number, year: number, season: Season, version: number) {
  const response = await apiRequestWithEtag<PlanCourse>(`/plans/${planId}/courses`, {
    method: 'POST',
    headers: versionHeaders(version),
    body: JSON.stringify({ courseId, year, season }),
  })
  return { planCourse: response.data, version: getVersion(response.etag) }
}

export async function loadPlanOrGuest(signal: AbortSignal): Promise<Plan | null> {
  try {
    return await loadOrCreatePlan(signal)
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) return null
    throw err
  }
}

export async function movePlanCourse(planId: number, planCourseId: number, year: number, season: Season, version: number) {
  const response = await apiRequestWithEtag<PlanCourse>(`/plans/${planId}/courses/${planCourseId}`, {
    method: 'PATCH',
    headers: versionHeaders(version),
    body: JSON.stringify({ year, season }),
  })
  return { planCourse: response.data, version: getVersion(response.etag) }
}

export async function removePlanCourse(planId: number, planCourseId: number, version: number) {
  const response = await apiRequestWithEtag<void>(`/plans/${planId}/courses/${planCourseId}`, {
    method: 'DELETE',
    headers: versionHeaders(version),
  })
  return { version: getVersion(response.etag) }
}