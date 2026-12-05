import { request } from './client'
import { moduleMeta } from '@/data/modules'
import type {
  ActionResult,
  BanScope,
  CandidateRow,
  DeliveryRow,
  EntryRow,
  OverviewResult,
  PageResult,
} from '@/data/types'

export { moduleMeta }

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters)
  query.set('size', '200')
  const items: EntryRow[] = []
  for (let page = 1; ; page++) {
    query.set('page', String(page))
    const response = await request(`/api/${key}?${query}`)
    if (!response.ok) throw new Error('业务数据读取失败')
    const result: PageResult = await response.json()
    items.push(...result.items)
    if (!result.items.length || items.length >= result.total) {
      return { ...result, items, total: items.length }
    }
  }
}

export async function createEntry(
  key: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/${key}`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function runAction(
  key: string,
  id: number,
  action: string,
  values: Record<string, string> = {},
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action, values }),
  })
  return await response.json()
}

/** 宣传送达：按村组 + 令号版本定位待送任务（旧令撤回通知不混入）。 */
export async function listPendingDeliveries(
  params: Record<string, string> = {},
): Promise<{ items: DeliveryRow[]; total: number }> {
  const query = new URLSearchParams(params).toString()
  const response = await request(`/api/propaganda-delivery/pending?${query}`)
  if (!response.ok) throw new Error('待送任务读取失败')
  return await response.json()
}

/** 宣传送达：还在外勤手里的原纸件及其回收责任人。 */
export async function listOldPaper(): Promise<{ items: DeliveryRow[]; total: number }> {
  const response = await request('/api/propaganda-delivery/old-paper')
  if (!response.ok) throw new Error('旧纸件清单读取失败')
  return await response.json()
}

/** 宣传送达：按原令号、执行人、签收日期追查已认领的送达结果。 */
export async function traceDeliveries(
  params: Record<string, string> = {},
): Promise<{ items: DeliveryRow[]; total: number }> {
  const query = new URLSearchParams(params).toString()
  const response = await request(`/api/propaganda-delivery/trace?${query}`)
  if (!response.ok) throw new Error('送达结果追溯失败')
  return await response.json()
}

export async function listCandidates(
  village: string,
  version = '',
): Promise<{ version: string; items: CandidateRow[]; total: number }> {
  const query = new URLSearchParams({ village, version }).toString()
  const response = await request(`/api/propaganda-delivery/candidates?${query}`)
  if (!response.ok) throw new Error('可接手执行人读取失败')
  return await response.json()
}

export async function reissueDelivery(
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request('/api/propaganda-delivery/reissue', {
    method: 'POST',
    body: JSON.stringify(values),
  })
  return await response.json()
}

/** 禁火令换发后向宣传行动交付的生效范围。 */
export async function banScope(banNo: string): Promise<BanScope> {
  const response = await request(`/api/propaganda-delivery/scope/${encodeURIComponent(banNo)}`)
  if (!response.ok) throw new Error('禁火令生效范围读取失败')
  return await response.json()
}

export async function reissueBan(
  id: number,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/fireban_issue/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action: '换发', values }),
  })
  return await response.json()
}

export async function downloadEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<void> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}/export?${query}`)
  if (!response.ok) throw new Error('业务数据导出失败')
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${key}.csv`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function loadOverview(): Promise<OverviewResult> {
  const response = await request('/api/overview')
  if (!response.ok) throw new Error('运营概览读取失败')
  return await response.json()
}
