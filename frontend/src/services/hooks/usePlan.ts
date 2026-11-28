import { useState } from 'react'
import { useAuth } from '#contexts/AuthContext'
import { ApiError } from '#services/apiClient'
import { getErrorMessage } from '#services/errors'
import { addPlanCourse, loadPlanOrGuest, movePlanCourse, removePlanCourse } from '#services/plans'
import type { Course } from '#types/Course'
import type { Plan, PlanCourse, Season } from '#types/Plan'
import { useRequest } from './useRequest'

// "year-2-fall" <-> { year: 2, season: "fall" }, the key format the planner already uses
const parseTermKey = (key: string) => {
  const [, year, season] = key.split('-')
  return { year: Number(year), season: season as Season }
}
const toTermKey = (pc: PlanCourse) => `year-${pc.year}-${pc.season}`

export function usePlan() {
  const { currentUser } = useAuth()
  // The key changes on login/logout, so the plan reloads automatically
  const { data: plan, error: loadError, setData, retry } = useRequest(
    `plan-${currentUser?.email ?? 'guest'}`,
    loadPlanOrGuest,
  )
  const [guestCourses, setGuestCourses] = useState<PlanCourse[]>([])
  const [saveError, setSaveError] = useState<string>()
  const [pendingSaves, setPendingSaves] = useState(0)

  const isGuest = plan === null
  const planCourses = isGuest ? guestCourses : plan?.planCourses ?? []

  // Same shape App/Planner already use: { "year-1-fall": Course[] }
  const plannedCourses: Record<string, Course[]> = {}
  for (const pc of planCourses) (plannedCourses[toTermKey(pc)] ??= []).push(pc.course)

  const findPlanCourse = (courseId: number) => planCourses.find((pc) => pc.course.id === courseId)
  const setPlanCourses = (update: (cs: PlanCourse[]) => PlanCourse[], version?: number) =>
    isGuest
      ? setGuestCourses(update)
      : setData((p) => p && {
          ...p,
          ...(version === undefined ? {} : { version }),
          planCourses: update(p.planCourses),
        })

  const run = async (action: (currentPlan: Plan | null) => Promise<void>) => {
    if (plan === undefined) return // still loading
    setSaveError(undefined)
    if (plan !== null) setPendingSaves((count) => count + 1)
    try {
      await action(plan)
    } catch (err) {
      setSaveError(getErrorMessage(err))
      if (err instanceof ApiError && err.status === 409) retry()
    } finally {
      if (plan !== null) setPendingSaves((count) => Math.max(0, count - 1))
    }
  }

  const addCourse = (course: Course, termKey: string) =>
    run(async (currentPlan) => {
      if (findPlanCourse(course.id)) return
      const { year, season } = parseTermKey(termKey)
      const result = currentPlan === null
        ? { planCourse: { id: -Date.now(), course, year, season }, version: undefined }
        : await addPlanCourse(currentPlan.id, course.id, year, season, currentPlan.version)
      setPlanCourses((cs) => [...cs, result.planCourse], result.version)
    })

  const removeCourse = (_termKey: string, courseId: number) =>
    run(async (currentPlan) => {
      const pc = findPlanCourse(courseId)
      if (!pc) return
      const result = currentPlan === null
        ? undefined
        : await removePlanCourse(currentPlan.id, pc.id, currentPlan.version)
      setPlanCourses((cs) => cs.filter((c) => c.id !== pc.id), result?.version)
    })

  const moveCourse = (_fromTerm: string, toTerm: string, courseId: number) =>
    run(async (currentPlan) => {
      const pc = findPlanCourse(courseId)
      if (!pc) return
      const { year, season } = parseTermKey(toTerm)
      const result = currentPlan === null
        ? { planCourse: { ...pc, year, season }, version: undefined }
        : await movePlanCourse(currentPlan.id, pc.id, year, season, currentPlan.version)
      setPlanCourses((cs) => cs.map((c) => (c.id === pc.id ? result.planCourse : c)), result.version)
    })

  const status = isGuest
    ? 'Guest · sign in to save'
    : loadError ?? saveError ?? (plan === undefined ? 'Loading…' : pendingSaves > 0 ? 'Saving…' : 'Saved')

  return { plannedCourses, isCoursePlanned: (id: number) => !!findPlanCourse(id), addCourse, removeCourse, moveCourse, status }
}