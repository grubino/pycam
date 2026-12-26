import { describe, expect, it } from "vitest"

import type { TimelineResult, TimelineSegment } from "@/api/types"
import { findSegmentAt, formatTimelineTime, positionAtTime } from "@/three/timelinePlayback"

function segment(
  kind: TimelineSegment["kind"],
  start: number,
  end: number,
  from: [number, number, number],
  to: [number, number, number],
): TimelineSegment {
  return {
    kind,
    start,
    end,
    duration: end - start,
    feedrate: kind === "cut" ? 300 : null,
    tool_id: 1,
    from,
    to,
  }
}

function makeTimeline(): TimelineResult {
  return {
    toolpath: "tp1",
    machine: "m1",
    machine_params: { rapid_feed: 5000, acceleration: 500, tool_change_time: 2 },
    tool: null,
    tools: {},
    safety_height: 8,
    safety_height_source: "derived",
    total_seconds: 6,
    cutting_seconds: 2,
    rapid_seconds: 1,
    dwell_seconds: 1,
    tool_change_seconds: 2,
    tool_changes: 1,
    distance: 22,
    move_count: 2,
    segments: [
      segment("tool_change", 0, 2, [0, 0, 1], [0, 0, 1]),
      segment("cut", 2, 4, [0, 0, 1], [10, 0, 1]),
      segment("rapid", 4, 5, [10, 0, 1], [10, 10, 5]),
      segment("dwell", 5, 6, [10, 10, 5], [10, 10, 5]),
    ],
  }
}

describe("findSegmentAt", () => {
  const timeline = makeTimeline()

  it("finds segments by time including boundaries", () => {
    expect(findSegmentAt(timeline, -1)?.kind).toBe("tool_change")
    expect(findSegmentAt(timeline, 0)?.kind).toBe("tool_change")
    expect(findSegmentAt(timeline, 1.99)?.kind).toBe("tool_change")
    expect(findSegmentAt(timeline, 2)?.kind).toBe("cut")
    expect(findSegmentAt(timeline, 4)?.kind).toBe("rapid")
    expect(findSegmentAt(timeline, 5.5)?.kind).toBe("dwell")
    expect(findSegmentAt(timeline, 6)?.kind).toBe("dwell")
    expect(findSegmentAt(timeline, 99)?.kind).toBe("dwell")
  })

  it("returns null for an empty timeline", () => {
    expect(findSegmentAt({ ...timeline, segments: [] }, 1)).toBeNull()
  })
})

describe("positionAtTime", () => {
  const timeline = makeTimeline()

  it("holds position during tool changes and dwells", () => {
    expect(positionAtTime(timeline, 1)).toEqual([0, 0, 1])
    expect(positionAtTime(timeline, 5.5)).toEqual([10, 10, 5])
  })

  it("interpolates linearly along cutting and rapid segments", () => {
    expect(positionAtTime(timeline, 2)).toEqual([0, 0, 1])
    expect(positionAtTime(timeline, 3)).toEqual([5, 0, 1])
    expect(positionAtTime(timeline, 4)).toEqual([10, 0, 1])
    expect(positionAtTime(timeline, 4.5)).toEqual([10, 5, 3])
    expect(positionAtTime(timeline, 5)).toEqual([10, 10, 5])
    expect(positionAtTime(timeline, 99)).toEqual([10, 10, 5])
  })

  it("returns the origin for an empty timeline", () => {
    expect(positionAtTime({ ...timeline, segments: [] }, 1)).toEqual([0, 0, 0])
  })
})

describe("formatTimelineTime", () => {
  it("formats times as m:ss.s", () => {
    expect(formatTimelineTime(0)).toBe("0:00.0")
    expect(formatTimelineTime(4.32)).toBe("0:04.3")
    expect(formatTimelineTime(65.4)).toBe("1:05.4")
    expect(formatTimelineTime(59.99)).toBe("1:00.0")
    expect(formatTimelineTime(-5)).toBe("0:00.0")
    expect(formatTimelineTime(Number.NaN)).toBe("0:00.0")
  })
})
