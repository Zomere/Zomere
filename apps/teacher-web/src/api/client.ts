import axios, { AxiosError } from 'axios'
import { ElMessage } from 'element-plus'
import type { Params } from '@/types'
import { checkTeacherScope } from './privacy'
import { normalizePayload, translateReflectionParams } from './normalize'

export const isMock = import.meta.env.VITE_USE_MOCK === 'true'
export const client = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '/api',
  timeout: 15000,
})

// 后端统一响应包裹为 { code, msg|message, data }，code !== 0 视为业务失败。
// 业务错误带上 code 抛出，供调用方按码分发处理（如 1003 名册校验不通过）。
export class ApiError extends Error {
  constructor(public readonly code: number, message: string) {
    super(message)
    this.name = 'ApiError'
  }
}

// 错误码兜底文案：后端返回 msg/message 时以后端为准，未返回时按码提示。
// 1003 来自后端接口文档 4.1 的实名校验规范（学生端），同一网关下教师端可复用。
const ERROR_MESSAGES: Record<number, string> = {
  401: '登录已失效，请重新登录',
  403: '当前账号无权执行此操作',
  404: '请求的数据不存在或已被删除',
  409: '数据状态已变化，请刷新后重试',
  1003: '学号或姓名与班级名册不一致，请联系教务核对',
}
const fallbackMessage = (code: number, server?: string): string =>
  server || ERROR_MESSAGES[code] || '请求失败，请稍后重试'

// 演示模式挂内存 mock 适配器；将 VITE_USE_MOCK 置为 false 即自动改走真实 HTTP，
// 业务代码（各 view / store）无需改动。懒加载保证真机包不会把演示数据载入内存。
// 注意：这里只在「启动时按开关」挂载，真实后端模式下请求失败绝不回退到本地 mock，
// 否则会出现「页面照常可用、数据一条没进服务端」的静默失效（对应清单 F-10 所述风险）。
if (isMock) {
  client.defaults.adapter = async (config) => (await import('@/mock/adapter')).mockAdapter(config)
}

client.interceptors.request.use(config => {
  // F-10 等价防护：真实后端模式下，127.0.0.1/localhost 会被浏览器解析成访问者自己的设备，
  // 上线后必然取不到数据。这里直接 fail-fast，不让请求发出去。
  const base = config.baseURL || client.defaults.baseURL || ''
  if (!isMock && /^https?:\/\/(127\.0\.0\.1|localhost)(:\d+)?(\/|$)/i.test(base)) {
    return Promise.reject(new ApiError(-1, '接口地址不能指向 127.0.0.1 / localhost：浏览器会把它解析为访问者自己的设备。请在 .env.production 配置线上网关地址，或改用同源 /api 由网关转发。'))
  }
  const token = sessionStorage.getItem('qg-token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

client.interceptors.response.use(
  response => {
    const payload = response.data
    const rawCode = payload && typeof payload === 'object' && 'code' in payload ? Number(payload.code) : 0
    if (Number.isFinite(rawCode) && rawCode !== 0) {
      const code = rawCode
      const message = fallbackMessage(code, payload.msg || payload.message)
      ElMessage.error(message)
      return Promise.reject(new ApiError(code, message))
    }
    return response
  },
  (error: AxiosError<{ code?: number; msg?: string; message?: string }>) => {
    if (error instanceof ApiError) return Promise.reject(error)
    const status = error.response?.status
    if (status === 401) {
      sessionStorage.removeItem('qg-token')
      window.dispatchEvent(new Event('qg-unauthorized'))
    }
    const body = error.response?.data
    const code = Number(body?.code ?? status ?? 0)
    const message = !error.response
      ? '网络连接失败，请检查后端服务地址与代理配置'
      : fallbackMessage(code, body?.msg || body?.message || error.message)
    ElMessage.error(message)
    return Promise.reject(new ApiError(code, message))
  }
)

// 隐私边界：教师端调用任何「仅本人可见」的学生端接口，在发出请求前直接拒绝。
function guard(url: string): void {
  const hit = checkTeacherScope(url)
  if (hit.blocked) throw new ApiError(403, hit.message!)
}
// 真实后端模式下才做筛选值翻译；mock 模式保持中文状态，既有页面与验收脚本不受影响。
function query(url: string, params?: Params): Params | undefined {
  return isMock ? params : translateReflectionParams(url, params)
}

export const api = {
  async get<T>(url: string, params?: Params): Promise<T> {
    guard(url)
    const data = (await client.get<{code:number;data:T}>(url, { params: query(url, params) })).data.data
    return normalizePayload(url, data)
  },
  async post<T>(url: string, body: unknown = {}): Promise<T> {
    guard(url)
    const data = (await client.post<{code:number;data:T}>(url, body)).data.data
    return normalizePayload(url, data)
  },
  async put<T>(url: string, body: unknown = {}): Promise<T> {
    guard(url)
    const data = (await client.put<{code:number;data:T}>(url, body)).data.data
    return normalizePayload(url, data)
  },
  async del<T>(url: string): Promise<T> {
    guard(url)
    const data = (await client.delete<{code:number;data:T}>(url)).data.data
    return normalizePayload(url, data)
  }
}
