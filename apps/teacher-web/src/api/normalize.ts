/**
 * 回响墙（F-4）状态对齐层
 *
 * 学生端 /api/echo 的投稿是五态：draft / pending_teacher / pending_admin / published / rejected，
 * 响应里带 statusLabel、scopeLabel 两个现成中文标签。
 * 教师端审核链沿用《需求确认单 V2.0》G 类的中文状态（含「班级通过」这一中间态），
 * 因此这里只在 API 边界做归一化：后端状态码 → 教师端中文状态，页面代码保持不变。
 *
 * 两种模式都可用：mock 返回中文状态时原样通过；真实后端返回状态码时自动转换。
 */
import type { EchoStatusCode, Params, Reflection } from '@/types'

export const BACKEND_STATUS_TO_TEACHER: Record<EchoStatusCode, Reflection['status']> = {
  draft: '待审核',            // 实际由 normalizePayload 直接过滤，不进入教师端
  pending_teacher: '待审核',       // 教师「待推荐 / 待审核」队列
  pending_admin: '已推荐待超管审', // 管理员终审队列
  published: '已公开(全校)',
  rejected: '未通过',
}

/** 教师端筛选下拉（中文）→ 后端状态码。仅真实后端模式下翻译。 */
export const TEACHER_FILTER_TO_BACKEND: Record<string, EchoStatusCode> = {
  '待审核': 'pending_teacher',
  '已推荐待超管审': 'pending_admin',
  '已公开(全校)': 'published',
  '未通过': 'rejected',
  '已下架': 'rejected',
}

const STATUS_CODES = Object.keys(BACKEND_STATUS_TO_TEACHER) as EchoStatusCode[]
const isStatusCode = (v: unknown): v is EchoStatusCode =>
  typeof v === 'string' && (STATUS_CODES as string[]).includes(v)

function normalizeReflection(raw: Record<string, unknown>): Record<string, unknown> {
  const r = { ...raw }
  const code = (r.statusCode ?? (isStatusCode(r.status) ? r.status : undefined)) as EchoStatusCode | undefined

  // draft 仅本人可见：即使后端误返，也不把原文交给教师端页面。
  if (code === 'draft') {
    return {
      ...r,
      statusCode: 'draft',
      status: '未通过',
      statusLabel: '仅本人可见（未申请公开）',
      title: '内容未申请公开，不进入教师端',
      content: undefined,
    }
  }
  if (code) {
    r.statusCode = code
    r.status = BACKEND_STATUS_TO_TEACHER[code]
  }
  if (!r.scope && typeof r.scopeLabel === 'string') {
    r.scope = r.scopeLabel.includes('全校') ? '全校' : '班级'
  }
  // 后端给定中文标签优先，未给定时用教师端已归一化的中文状态兜底。
  r.statusLabel = r.statusLabel ?? r.status
  r.scopeLabel = r.scopeLabel ?? (r.scope === '全校' ? '全校可见' : '本班可见')
  return r
}

const isDraft = (v: unknown): boolean =>
  !!v && typeof v === 'object' && ((v as Record<string, unknown>).statusCode === 'draft' || (v as Record<string, unknown>).status === 'draft')

function visit(value: unknown): unknown {
  if (Array.isArray(value)) return value.filter(v => !isDraft(v)).map(visit)
  if (value && typeof value === 'object') {
    const obj = value as Record<string, unknown>
    if (Array.isArray(obj.list)) return { ...obj, list: obj.list.filter(v => !isDraft(v)).map(visit) }
    if ('status' in obj || 'statusCode' in obj) return normalizeReflection(obj)
  }
  return value
}

/** 仅对感悟 / 回响墙接口生效，避免影响其它响应结构。 */
export function normalizePayload<T>(url: string, data: T): T {
  if (!/\/(reflections|echo)(\/|\?|$)/.test(url)) return data
  return visit(data) as T
}

/** 真实后端模式下，把教师端中文 status 筛选翻译成 /api/echo 的状态码。 */
export function translateReflectionParams(url: string, params?: Params): Params | undefined {
  if (!params || !/^\/reflections(\?|$)/.test(url)) return params
  const status = params.status
  if (typeof status === 'string' && TEACHER_FILTER_TO_BACKEND[status]) {
    return { ...params, status: TEACHER_FILTER_TO_BACKEND[status] }
  }
  return params
}
