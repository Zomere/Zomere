import { describe, it, expect } from 'vitest'
import { checkTeacherScope, normalizeApiPath, PRIVATE_SCOPE_RULES } from '../src/api/privacy'
import { normalizePayload, translateReflectionParams, BACKEND_STATUS_TO_TEACHER } from '../src/api/normalize'

describe('隐私边界：教师端不得读取仅本人可见数据（K4/K5/边界第3条）', () => {
  const privatePaths = [
    '/xuhu/moods', '/xuhu/overview', '/checkins', '/checkins/mine', '/mindful',
    '/echo/mine', '/echo/r1/apply', '/echo/r1/withdraw', '/echo/r1/like', '/echo',
    '/letters/l1', '/quiz/records/mine', '/progress/mine', '/weekly-tasks',
    '/students/s1/notes', '/self-eval/raw', '/api/xuhu/moods',
    'https://api.example.com/api/v1/echo/mine',
  ]
  it.each(privatePaths)('阻断 %s', async (path) => {
    expect(checkTeacherScope(path).blocked).toBe(true)
    expect(checkTeacherScope(path).message).toContain('隐私边界')
  })

  const teacherPaths = [
    '/reflections', '/stats/checkins', '/students/s1/checkins', '/classes',
    '/students', '/homework', '/reports/preview', '/echo/public',
    '/api/v1/reflections', 'https://api.example.com/api/v1/reflections',
  ]
  it.each(teacherPaths)('放行教师端接口 %s', (path) => {
    expect(checkTeacherScope(path).blocked).toBe(false)
  })

  it('路径归一化去掉主机、/api 前缀与查询串', () => {
    expect(normalizeApiPath('https://a.example.com/api/echo/mine?sort=time')).toBe('/echo/mine')
    expect(normalizeApiPath('https://a.example.com/api/v1/echo/mine?sort=time')).toBe('/echo/mine')
    expect(normalizeApiPath('/api/reflections?status=published')).toBe('/reflections')
    expect(PRIVATE_SCOPE_RULES.length).toBeGreaterThanOrEqual(10)
  })
})

describe('回响墙五态对齐（F-4）', () => {
  it('后端状态码转教师端中文状态，保留后端中文标签', () => {
    expect(BACKEND_STATUS_TO_TEACHER.pending_teacher).toBe('待审核')
    expect(BACKEND_STATUS_TO_TEACHER.pending_admin).toBe('已推荐待超管审')
    expect(BACKEND_STATUS_TO_TEACHER.published).toBe('已公开(全校)')
    const raw = {
      list: [
        { id: 'r1', status: 'pending_teacher', statusLabel: '待教师推荐', scopeLabel: '本班可见' },
        { id: 'r2', status: 'pending_admin', statusLabel: '待管理员终审' },
      ],
      total: 2,
    }
    const out = normalizePayload('/reflections', raw) as typeof raw
    expect(out.list[0].status).toBe('待审核')
    expect(out.list[0].statusLabel).toBe('待教师推荐')
    expect(out.list[0].scopeLabel).toBe('本班可见')
    expect(out.list[1].status).toBe('已推荐待超管审')
  })

  it('statusCode 字段同样生效，并补齐 scope / scopeLabel', () => {
    const out = normalizePayload('/reflections', { id: 'r3', statusCode: 'published', scopeLabel: '全校可见' }) as Record<string, unknown>
    expect(out.status).toBe('已公开(全校)')
    expect(out.statusCode).toBe('published')
    expect(out.scope).toBe('全校')
    expect(out.statusLabel).toBe('已公开(全校)')
  })

  it('draft 不进入教师端列表；单条误返时隐藏原文', () => {
    const page = normalizePayload('/reflections', { list: [{ id: 'd', status: 'draft', content: '私人内容' }, { id: 'p', status: 'published' }], total: 2 }) as { list: Record<string, unknown>[] }
    expect(page.list).toHaveLength(1)
    expect(page.list[0].id).toBe('p')
    const one = normalizePayload('/reflections', { id: 'd', status: 'draft', content: '私人内容' }) as Record<string, unknown>
    expect(one.content).toBeUndefined()
    expect(one.status).toBe('未通过')
  })

  it('mock 中文状态原样通过，只补齐缺省中文标签', () => {
    const out = normalizePayload('/reflections', { id: 'r1', status: '待审核', scope: '班级' }) as Record<string, unknown>
    expect(out.status).toBe('待审核')
    expect(out.statusLabel).toBe('待审核')
    expect(out.scopeLabel).toBe('本班可见')
  })

  it('非感悟接口不做任何转换', () => {
    const data = { list: [{ id: 1, status: 'pending_teacher' }] }
    expect(normalizePayload('/students', data)).toBe(data)
  })

  it('真实后端模式下把中文筛选翻译成状态码，无映射时保持原值', () => {
    expect(translateReflectionParams('/reflections', { status: '待审核' })?.status).toBe('pending_teacher')
    expect(translateReflectionParams('/reflections', { status: '已公开(全校)' })?.status).toBe('published')
    expect(translateReflectionParams('/reflections', { status: '已通过(班级)' })?.status).toBe('已通过(班级)')
    expect(translateReflectionParams('/students', { status: '待审核' })).toEqual({ status: '待审核' })
  })
})
