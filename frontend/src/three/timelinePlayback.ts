import type { TimelineResult, TimelineSegment } from "@/api/types"

export type Vec3 = [number, number, number]

/** Find the timeline segment active at ``time`` (clamped to the timeline). */
export function findSegmentAt(
  timeline: TimelineResult,
  time: number,
): TimelineSegment | null {
  const segments = timeline.segments
  if (segments.length === 0) {
    return null
  }
  const clamped = Math.min(Math.max(time, 0), timeline.total_seconds)
  let low = 0
  let high = segments.length - 1
  while (low < high) {
    const middle = Math.floor((low + high) / 2)
    if (clamped < segments[middle].end) {
      high = middle
    } else {
      low = middle + 1
    }
  }
  return segments[low]
}

/** Interpolate the cutter tip position at ``time`` along the timeline. */
export function positionAtTime(timeline: TimelineResult, time: number): Vec3 {
  const segments = timeline.segments
  if (segments.length === 0) {
    return [0, 0, 0]
  }
  const clamped = Math.min(Math.max(time, 0), timeline.total_seconds)
  const segment = findSegmentAt(timeline, clamped) ?? segments[segments.length - 1]
  if (segment.kind === "dwell" || segment.kind === "tool_change") {
    return segment.from
  }
  const duration = segment.end - segment.start
  const progress =
    duration > 0 ? Math.min(1, Math.max(0, (clamped - segment.start) / duration)) : 1
  return [
    segment.from[0] + (segment.to[0] - segment.from[0]) * progress,
    segment.from[1] + (segment.to[1] - segment.from[1]) * progress,
    segment.from[2] + (segment.to[2] - segment.from[2]) * progress,
  ]
}

/** Format seconds as ``m:ss.s`` (e.g. ``0:04.3``). */
export function formatTimelineTime(seconds: number): string {
  const safe = Math.max(0, Number.isFinite(seconds) ? seconds : 0)
  const tenths = Math.round(safe * 10) / 10
  const minutes = Math.floor(tenths / 60)
  const remaining = tenths - minutes * 60
  return `${minutes}:${remaining.toFixed(1).padStart(4, "0")}`
}
