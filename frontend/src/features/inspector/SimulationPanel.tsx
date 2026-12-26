import { useState } from "react"
import { Eye, Loader2, Play } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { FormSection, NumberField, SelectField } from "@/components/fields"
import { useCamStore } from "@/store/camStore"

export function SimulationPanel({ name }: { name: string }) {
  const doc = useCamStore((state) => state.doc)
  const toolpathList = useCamStore((state) => state.toolpathList)
  const simulation = useCamStore((state) => state.simulations[name])
  const visibleSimulation = useCamStore((state) => state.visibleSimulation)
  const simulating = useCamStore((state) => state.simulating)
  const simulateToolpath = useCamStore((state) => state.simulateToolpath)
  const showSimulation = useCamStore((state) => state.showSimulation)
  const [stockName, setStockName] = useState("")
  const [tolerance, setTolerance] = useState(0.5)
  const [resolution, setResolution] = useState<number | null>(null)

  const stockNames = Object.keys(doc.stock)
  const effectiveStock = doc.stock[stockName] ? stockName : (stockNames[0] ?? "")
  const hasResult = toolpathList.some((entry) => entry.name === name)
  const canSimulate = hasResult && Boolean(effectiveStock) && !simulating
  const selectedStock = doc.stock[effectiveStock]
  const materialName = selectedStock?.material ?? null

  return (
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
  )
}
