import { useState } from "react"
import { BarChart3, Download, Eye, Loader2, Play } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { FormSection, NumberField, SelectField } from "@/components/fields"
import { cn } from "@/lib/utils"
import { useCamStore } from "@/store/camStore"

export function SimulationPanel({ name }: { name: string }) {
  const doc = useCamStore((state) => state.doc)
  const toolpathList = useCamStore((state) => state.toolpathList)
  const simulation = useCamStore((state) => state.simulations[name])
  const visibleSimulation = useCamStore((state) => state.visibleSimulation)
  const simulating = useCamStore((state) => state.simulating)
  const jobBusy = useCamStore((state) => state.jobBusy)
  const reportingFormat = useCamStore((state) => state.reportingFormat)
  const simulateToolpath = useCamStore((state) => state.simulateToolpath)
  const downloadVerificationReport = useCamStore((state) => state.downloadVerificationReport)
  const showSimulation = useCamStore((state) => state.showSimulation)
  const timelines = useCamStore((state) => state.timelines)
  const timelineMachines = useCamStore((state) => state.timelineMachines)
  const timelineLoadingKey = useCamStore((state) => state.timelineLoadingKey)
  const comparisons = useCamStore((state) => state.comparisons)
  const setTimelineMachine = useCamStore((state) => state.setTimelineMachine)
  const compareTimelines = useCamStore((state) => state.compareTimelines)
  const [stockName, setStockName] = useState("")
  const [tolerance, setTolerance] = useState(0.5)
  const [resolution, setResolution] = useState<number | null>(null)

  const stockNames = Object.keys(doc.stock)
  const effectiveStock = doc.stock[stockName] ? stockName : (stockNames[0] ?? "")
  const hasResult = toolpathList.some((entry) => entry.name === name)
  const canSimulate =
    hasResult && Boolean(effectiveStock) && !simulating && !jobBusy
  const canReport =
    hasResult &&
    Boolean(effectiveStock) &&
    !simulating &&
    !jobBusy &&
    reportingFormat === null
  const selectedStock = doc.stock[effectiveStock]
  const materialName = selectedStock?.material ?? null
  const machineNames = Object.keys(doc.machines)
  const selectedTimelineMachine = timelineMachines[name] ?? null
  const timelineKey = `${name}::${selectedTimelineMachine ?? ""}`
  const timeline = timelines[timelineKey]
  const timelineLoading = timelineLoadingKey === timelineKey
  const comparison = comparisons[name]

  return (
    <>
      <FormSection title="Simulation">
      {stockNames.length === 0 ? (
        <p className="text-xs text-muted-foreground">
          Add a stock definition in the Stock section to simulate material removal.
        </p>
      ) : (
        <>
          <SelectField
            label="Stock"
            value={effectiveStock}
            options={stockNames.map((item) => ({ value: item, label: item }))}
            onChange={setStockName}
            description={materialName ? `Material: ${materialName}` : undefined}
          />
          <NumberField
            label="Verification tolerance (mm)"
            value={tolerance}
            step={0.05}
            onChange={(value) => {
              if (value !== null) setTolerance(Math.max(0, value))
            }}
          />
          <NumberField
            label="Grid resolution (mm, empty = auto)"
            value={resolution}
            step={0.05}
            nullable
            placeholder="auto"
            onChange={(value) => setResolution(value)}
          />
          <Button
            variant="outline"
            size="sm"
            onClick={() => void simulateToolpath(name, effectiveStock, { resolution, tolerance })}
            disabled={!canSimulate}
            title={
              hasResult
                ? "Simulate material removal for this toolpath"
                : "Generate the toolpath first"
            }
          >
            {simulating ? (
              <Loader2 className="animate-spin" data-icon="inline-start" />
            ) : (
              <Play data-icon="inline-start" />
            )}
            Simulate material removal
          </Button>
          {!hasResult ? (
            <p className="text-xs text-muted-foreground">Generate the toolpath first.</p>
          ) : null}
          <div className="flex flex-wrap gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={() =>
                void downloadVerificationReport(
                  name,
                  effectiveStock,
                  { resolution, tolerance },
                  "html",
                )
              }
              disabled={!canReport}
              title="Download a printable HTML verification report (simulation, envelope and timing)"
            >
              {reportingFormat === "html" ? (
                <Loader2 className="animate-spin" data-icon="inline-start" />
              ) : (
                <Download data-icon="inline-start" />
              )}
              HTML report
            </Button>
            <Button
              variant="outline"
              size="sm"
              onClick={() =>
                void downloadVerificationReport(
                  name,
                  effectiveStock,
                  { resolution, tolerance },
                  "json",
                )
              }
              disabled={!canReport}
              title="Download the verification report as JSON"
            >
              {reportingFormat === "json" ? (
                <Loader2 className="animate-spin" data-icon="inline-start" />
              ) : (
                <Download data-icon="inline-start" />
              )}
              JSON report
            </Button>
          </div>
          {simulation ? (
            <div className="flex flex-col gap-2 rounded-lg border p-3 text-xs">
              <div className="flex items-center justify-between gap-2">
                <span className="font-medium">Simulation result</span>
                <div className="flex items-center gap-1">
                  {visibleSimulation === name ? (
                    <Badge variant="secondary">Visible</Badge>
                  ) : null}
                  <Badge variant={simulation.verification.passed ? "default" : "destructive"}>
                    {simulation.verification.passed ? "Verified" : "Review"}
                  </Badge>
                </div>
              </div>
              <p className="text-muted-foreground">
                {simulation.grid.nx}×{simulation.grid.ny} cells ·{" "}
                {simulation.grid.cell_size[0].toFixed(3)} mm/cell
              </p>
              <p className="text-muted-foreground">
                Removed {(simulation.stats.removed_volume / 1000).toFixed(2)} cm³ (
                {simulation.stats.removed_percent.toFixed(1)}%) · surface z{" "}
                {simulation.stats.min_z.toFixed(2)}..{simulation.stats.max_z.toFixed(2)} mm
              </p>
              <p className="text-muted-foreground">
                Gouge {simulation.verification.max_gouge.toFixed(2)} mm (
                {simulation.verification.gouge_samples}) · leftover{" "}
                {simulation.verification.max_leftover.toFixed(2)} mm (
                {simulation.verification.leftover_samples}) · tolerance{" "}
                {simulation.verification.tolerance} mm
              </p>
              {simulation.verification.skipped_models.length > 0 ? (
                <p className="text-muted-foreground">
                  2D models skipped: {simulation.verification.skipped_models.join(", ")}
                </p>
              ) : null}
              {simulation.verification.machine ? (
                <p
                  className={
                    simulation.verification.machine.fits
                      ? "text-muted-foreground"
                      : "text-destructive"
                  }
                >
                  Machine {simulation.verification.machine.machine}:{" "}
                  {simulation.verification.machine.fits
                    ? "fits the work envelope"
                    : simulation.verification.machine.violations
                        .map(
                          (violation) =>
                            `${violation.axis} ${violation.side} +${violation.excess} mm`,
                        )
                        .join(", ")}
                </p>
              ) : null}
              <Button
                variant="outline"
                size="sm"
                onClick={() => showSimulation(name)}
                title="Show this simulation in the viewport"
              >
                <Eye data-icon="inline-start" />
                Show simulation
              </Button>
            </div>
          ) : null}
        </>
      )}
      </FormSection>
      <FormSection title="Timeline & playback">
        {!hasResult ? (
          <p className="text-xs text-muted-foreground">Generate the toolpath first.</p>
        ) : (
          <>
            <SelectField
              label="Timeline machine"
              value={selectedTimelineMachine ?? "__auto__"}
              options={[
                { value: "__auto__", label: "Auto (task machine)" },
                ...machineNames.map((item) => ({ value: item, label: item })),
              ]}
              onChange={(value) =>
                void setTimelineMachine(name, value === "__auto__" ? null : value)
              }
              description="Used for rapid speed, acceleration and tool change time."
            />
            {timeline ? (
              <div className="flex flex-col gap-1 rounded-lg border p-3 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-medium">
                    Estimated {timeline.total_seconds.toFixed(1)} s
                  </span>
                  <Badge variant="secondary">{timeline.machine ?? "default"}</Badge>
                </div>
                <p className="text-muted-foreground">
                  Cutting {timeline.cutting_seconds.toFixed(1)} s · rapid{" "}
                  {timeline.rapid_seconds.toFixed(1)} s · tool change{" "}
                  {timeline.tool_change_seconds.toFixed(1)} s ({timeline.tool_changes})
                </p>
                <p className="text-muted-foreground">
                  Rapid {timeline.machine_params.rapid_feed.toFixed(0)} mm/min ·{" "}
                  {timeline.machine_params.acceleration === null
                    ? "constant speed"
                    : `${timeline.machine_params.acceleration} mm/s²`}{" "}
                  · safety z {timeline.safety_height.toFixed(2)} mm
                </p>
                <p className="text-muted-foreground">
                  Use the playback controls in the viewport to preview the motion.
                </p>
              </div>
            ) : (
              <p className="text-xs text-muted-foreground">
                {timelineLoading ? "Calculating timeline..." : "Loading timeline..."}
              </p>
            )}
            <Button
              variant="outline"
              size="sm"
              onClick={() => void compareTimelines(name)}
              disabled={machineNames.length === 0}
              title="Compare timing and work-envelope fit across machines"
            >
              <BarChart3 data-icon="inline-start" />
              Compare machines
            </Button>
            {machineNames.length === 0 ? (
              <p className="text-xs text-muted-foreground">
                Add machines in the Machines section to compare timings.
              </p>
            ) : null}
            {comparison ? (
              <div className="overflow-x-auto rounded-lg border">
                <table className="w-full text-left text-xs">
                  <thead className="bg-muted/50 text-muted-foreground">
                    <tr>
                      <th className="px-2 py-1.5 font-medium">Machine</th>
                      <th className="px-2 py-1.5 text-right font-medium">Total</th>
                      <th className="px-2 py-1.5 text-right font-medium">Cut</th>
                      <th className="px-2 py-1.5 text-right font-medium">Rapid</th>
                      <th className="px-2 py-1.5 text-right font-medium">Tool</th>
                      <th className="px-2 py-1.5 text-right font-medium">Fits</th>
                    </tr>
                  </thead>
                  <tbody>
                    {comparison.results.map((row) => (
                      <tr
                        key={row.machine}
                        onClick={() => void setTimelineMachine(name, row.machine)}
                        className={cn(
                          "cursor-pointer border-t transition-colors hover:bg-muted/40",
                          timeline?.machine === row.machine && "bg-muted/60",
                        )}
                        title={`${row.machine}: ${row.total_seconds.toFixed(1)} s`}
                      >
                        <td className="px-2 py-1.5 font-medium">{row.machine}</td>
                        <td className="px-2 py-1.5 text-right tabular-nums">
                          {row.total_seconds.toFixed(1)} s
                        </td>
                        <td className="px-2 py-1.5 text-right tabular-nums">
                          {row.cutting_seconds.toFixed(1)} s
                        </td>
                        <td className="px-2 py-1.5 text-right tabular-nums">
                          {row.rapid_seconds.toFixed(1)} s
                        </td>
                        <td className="px-2 py-1.5 text-right tabular-nums">
                          {row.tool_change_seconds.toFixed(0)} s
                        </td>
                        <td className="px-2 py-1.5 text-right">
                          <Badge variant={row.fits ? "secondary" : "destructive"}>
                            {row.fits ? "fits" : "exceeds"}
                          </Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : null}
          </>
        )}
      </FormSection>
    </>
  )
}
