/** 工作台的记录、分页结果与操作回执。 */

export type EntryRow = {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  [field: string]: string | number | boolean
}

export type ModuleMeta = {
  key: string
  name: string
  entity: string
  desc: string
  fields: string[]
  statuses: string[]
  actions: string[]
  actionTargets: Record<string, string>
  hold?: { action: string; source: string; match_field: string; source_status: string; message: string } | null
  metrics: string[]
}

export type PageResult = {
  items: EntryRow[]
  total: number
  page: number
  size: number
}

export type ActionResult = {
  ok: boolean
  message: string
  entry?: EntryRow | null
  duplicate?: boolean
}

export type DeliveryRow = EntryRow & {
  "村组": string
  "令号": string
  "版本": string
  "任务编号": string
  "执行人": string
  "原件状态": string
  "原件回收人"?: string
  "签收日期"?: string
  "有效送达"?: boolean
  "可派单"?: boolean
  "不可派单原因"?: string
  "原件在外勤"?: boolean
  "旧令仍有效"?: boolean
  "处理原因"?: string
  "待处理"?: string
}

export type CandidateRow = {
  "执行人": string
  "可接手": boolean
  "已在该版本在途": boolean
  "手上有旧纸件": boolean
  "接手前需处理": string
}

export type BanScope = {
  "令号": string
  "版本": string
  "发布区域": string
  "覆盖村组": string[]
  "生效时间": string
  "截止时间": string
  "status": string
  "仍可传达": boolean
}

export type OverviewResult = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}
