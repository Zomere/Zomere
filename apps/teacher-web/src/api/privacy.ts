/**
 * 教师端隐私边界硬门禁
 *
 * 依据《教师端功能与数据需求确认单 V2.0（补充版）》边界事项第 3 条、K4 / K5 / K6：
 * 情绪天气记录、私人笔记、自评原文、学生个人草稿与「我的」类数据仅学生本人可见，
 * 教师端接口不会返回，教师端也不得主动发起请求。
 *
 * 这份清单里 F-1 ~ F-7 的接口都是学生端接口。它们上报服务端是为了跨设备留存，
 * 不代表教师端有读取权限。教师端只看聚合数据（如 /stats/checkins）和审核链（/reflections）。
 *
 * 门禁在请求发出前生效，mock 模式同样生效：即便演示环境误写了调用，也不会把
 * 「仅本人可见」的数据带进教师端页面。
 */

export interface PrivateScopeRule { re: RegExp; label: string }

export const PRIVATE_SCOPE_RULES: PrivateScopeRule[] = [
  { re: /^\/xuhu(\/|$)/, label: '情绪天气记录（K4/K5，仅本人可见）' },
  { re: /^\/checkins(\/|$)/, label: '个人微行动打卡记录（仅本人可见）' },
  { re: /^\/mindful(\/|$)/, label: '正念练习记录（仅本人可见）' },
  { re: /^\/echo\/mine(\/|$)/, label: '我的投稿与草稿（draft 仅本人可见）' },
  { re: /^\/echo\/[^/]+\/(apply|withdraw|like)(\/|$)/, label: '学生端投稿操作' },
  // /echo/public 是已公开列表（可公开读取）；这里只拦学生端「投稿」本身的 POST /echo。
  { re: /^\/echo$/, label: '学生端感悟投稿' },
  { re: /^\/letters(\/|$)/, label: 'NPC 来信正文与收藏（仅本人可见）' },
  { re: /^\/quiz\/records(\/|$)/, label: '个人答题记录（仅本人可见）' },
  { re: /^\/progress\/mine(\/|$)/, label: '个人学习进度（仅本人可见）' },
  { re: /^\/weekly-tasks(\/|$)/, label: '个人每周限时任务（仅本人可见）' },
  { re: /\/(notes|private-notes|self-eval|selfeval|self-assessment|journals)(\/|$)/, label: '私人笔记 / 自评原文' },
  { re: /(^|\/)mine$/i, label: '「我的」类个人数据' },
]

/** 去掉协议/主机、/api 版本前缀与查询串，只保留用于匹配的接口路径。 */
export function normalizeApiPath(url: string): string {
  return url
    .replace(/^https?:\/\/[^/]+/, '')
    .replace(/^\/api(\/v\d+)?/, '')
    .split('?')[0]
    .replace(/\/+$/, '') || '/'
}

export function checkTeacherScope(url: string): { blocked: boolean; message?: string } {
  const path = normalizeApiPath(url)
  const hit = PRIVATE_SCOPE_RULES.find(rule => rule.re.test(path))
  if (!hit) return { blocked: false }
  return {
    blocked: true,
    message: `隐私边界：教师端不得读取「${hit.label}」。该数据仅学生本人可见，请改用教师端聚合接口或审核链接口。`,
  }
}
