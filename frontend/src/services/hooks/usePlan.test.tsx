import { act, renderHook, waitFor } from '@testing-library/react'
import type { ReactNode } from 'react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { AuthContext } from '#contexts/AuthContext'
import { usePlan } from './usePlan'

const course = {
  id: 12,
  courseCode: 'CMPT 225',
  title: 'Data Structures',
  credits: 3,
}

const makeResponse = (body: unknown, status = 200, headers?: HeadersInit) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json', ...Object.fromEntries(new Headers(headers)) },
  })

describe('usePlan version conflicts', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('surfaces a stale-write conflict, reloads the plan, and uses the new version', async () => {
    let detailReads = 0
    const mutationVersions: string[] = []
    let mutationCount = 0
    let resolveFirstMutation: ((response: Response) => void) | undefined
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      const method = init?.method ?? 'GET'

      if (url === '/api/plans' && method === 'GET') {
        return makeResponse([{ id: 1 }])
      }

      if (url === '/api/plans/1' && method === 'GET') {
        detailReads += 1
        const version = detailReads === 1 ? 1 : 2
        const planCourse = {
          id: 22,
          course,
          year: version === 1 ? 1 : 2,
          season: version === 1 ? 'fall' : 'spring',
        }
        return makeResponse(
          { id: 1, name: 'My plan', version, planCourses: [planCourse] },
          200,
          { ETag: `"${version}"` },
        )
      }

      if (url === '/api/plans/1/courses/22' && method === 'PATCH') {
        mutationCount += 1
        mutationVersions.push(new Headers(init?.headers).get('If-Match') ?? '')
        if (mutationCount === 1) {
          return new Promise<Response>((resolve) => {
            resolveFirstMutation = resolve
          })
        }
        return makeResponse(
          { id: 22, course, year: 3, season: 'summer' },
          200,
          { ETag: '"3"' },
        )
      }

      throw new Error(`Unexpected request: ${method} ${url}`)
    })
    vi.stubGlobal('fetch', fetchMock)

    const wrapper = ({ children }: { children: ReactNode }) => (
      <AuthContext.Provider
        value={{
          currentUser: { userId: '1', email: 'student@sfu.ca', username: 'Student' },
          isLoading: false,
          refreshCurrentUser: async () => {},
          clearCurrentUser: () => {},
        }}
      >
        {children}
      </AuthContext.Provider>
    )
    const { result } = renderHook(() => usePlan(), { wrapper })

    await waitFor(() => expect(result.current.status).toBe('Saved'))
    let firstMove: Promise<void> | undefined
    act(() => {
      firstMove = result.current.moveCourse('year-1-fall', 'year-3-summer', course.id)
    })
    await waitFor(() => expect(result.current.status).toBe('Saving…'))
    expect(resolveFirstMutation).toBeDefined()
    await act(async () => {
      resolveFirstMutation?.(
        makeResponse({ detail: 'Plan was changed elsewhere. Reload it and try again' }, 409),
      )
      await firstMove
    })

    await waitFor(() => {
      expect(result.current.plannedCourses['year-2-spring']).toEqual([course])
    })
    expect(result.current.status).toBe('Plan was changed elsewhere. Reload it and try again')

    await act(async () => {
      await result.current.moveCourse('year-2-spring', 'year-3-summer', course.id)
    })

    expect(mutationVersions).toEqual(['"1"', '"2"'])
    expect(result.current.plannedCourses['year-3-summer']).toEqual([course])
    expect(result.current.status).toBe('Saved')
  })
})
